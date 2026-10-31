"""Generic MIME decoding and stable, read-only mbox snapshots."""

from contextlib import contextmanager
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
import hashlib
import html
import mailbox
from pathlib import Path
import re
import shutil
import tempfile
import unicodedata
import uuid

from bs4 import BeautifulSoup

from .storage import PRIVATE, file_sha256, private_dir, read_json, sha256, utcnow, write_json, write_private
from .urls import tracking_url


def normalized_label(text):
    text = html.unescape(unicodedata.normalize("NFKC", text))
    text = re.sub(r"[*_`]", "", text).replace("’", "'").replace("‘", "'")
    return " ".join(text.casefold().split())


def plain_link_map(text):
    """Read explicit Markdown links in an alternate MIME part, without guessing."""
    matches = {}
    for match in re.finditer(r"\[([^\]\n]+)\]\((https?://)", text, re.I):
        start, cursor, depth = match.start(2), match.start(2), 1
        while cursor < len(text) and depth:
            char = text[cursor]
            if char in "\r\n":
                break
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    break
            cursor += 1
        if depth == 0:
            value = text[start:cursor].strip()
            if not re.search(r"\s", value):
                matches.setdefault(normalized_label(match.group(1)), set()).add(value)
    return matches


def message_identity(message, body):
    external = str(message.get("Message-ID", "")).strip()
    if external:
        seed = external
        basis = "message_id"
    else:
        # Excludes mutable delivery/Thunderbird status headers and mailbox offsets.
        seed = sha256((str(message.get("From", "")) + "\n" + str(message.get("Date", "")) + "\n" + str(message.get("Subject", "")) + "\n" + body).encode())
        basis = "content_fallback"
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "daily-briefing:message:" + seed)), basis


def identify_source(sender, text, sources):
    candidates = [s for s in sources if sender in s["sender_addresses"]]
    if len(candidates) == 1:
        return candidates[0]["id"]
    if len(candidates) > 1:
        # Edition identity is a body heading, not a sender/category assumption.
        # Ignore edition names in footer cross-promotions and body commentary.
        lines = {line.strip() for line in [line for line in text.splitlines() if line.strip()][:40]}
        matches = [s for s in candidates if s["name"] in lines]
        # General TLDR also appears in footers/logos; prefer the specific edition.
        specific = [s for s in matches if s["name"] != "TLDR"]
        if len(specific) == 1:
            return specific[0]["id"]
        if len(matches) == 1:
            return matches[0]["id"]
    return None


def normalize_message(raw, sources):
    message = BytesParser(policy=policy.default).parsebytes(raw)
    part = message.get_body(preferencelist=("html", "plain"))
    if part is None:
        raise ValueError("No downloaded HTML/plain MIME body is available.")
    try:
        body = part.get_content()
    except (LookupError, UnicodeError):
        body = part.get_payload(decode=True).decode("utf-8", errors="replace")
    links = []
    if part.get_content_type() == "text/html":
        soup = BeautifulSoup(body, "html.parser")
        for tag in soup(["script", "style", "head"]):
            tag.decompose()
        for anchor in soup.find_all("a", href=True):
            label = " ".join(anchor.get_text(" ", strip=True).split())
            heading = anchor.find(re.compile(r"^h[1-6]$"))
            aid = f"L{len(links) + 1}"
            block = anchor.find_parent(["p", "li", "td", "section", "div"])
            context = " ".join((block or anchor).get_text(" ", strip=True).split())
            links.append({"anchor_id": aid, "text": label, "url": anchor["href"], "context": context[:1600], "heading_text": " ".join(heading.get_text(" ", strip=True).split()) if heading else None})
            anchor.replace_with(label + " [" + aid + "]")
        text = soup.get_text("\n", strip=True)
    else:
        text = body
        inserts = []
        for match in re.finditer(r"https?://[^\s<>]+", text):
            value = match.group(0).rstrip(".,;)")
            aid = f"L{len(links) + 1}"
            links.append({"anchor_id": aid, "text": value, "url": value, "context": text[max(0, match.start()-120):match.end()+120]})
            inserts.append((match.start()+len(value), " ["+aid+"]"))
        for offset, marker in reversed(inserts):
            text = text[:offset]+marker+text[offset:]
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    text = "\n".join(line for line in text.splitlines() if line.strip())
    text = re.sub(r"[^\S\n]+", " ", text)
    sender = parseaddr(str(message.get("From", "")))[1].lower()
    identity, basis = message_identity(message, text)
    plain_part = message.get_body(preferencelist=("plain",))
    try:
        plain = plain_part.get_content() if plain_part is not None else ""
    except (LookupError, UnicodeError):
        plain = ""
    alternatives = plain_link_map(plain)
    for link in links:
        options = alternatives.get(normalized_label(link["text"]), set())
        if tracking_url(link["url"]) and len(options) == 1:
            alternate = next(iter(options))
            if alternate != link["url"]:
                link["alternative"] = {"url": alternate, "basis": "plain_text_mime", "record_id": identity, "source_sha256": sha256(raw), "locator": "text/plain Markdown link with unique exact normalized label: " + link["text"]}
    online = set(re.findall(r"(?:view (?:this|the) post online|read (?:this|the) post online):\s*(https?://[^\s<>]+)", plain, re.I))
    publication_copy = next(iter(online)) if len(online) == 1 else None
    try:
        sent_at = parsedate_to_datetime(str(message.get("Date", ""))).isoformat()
    except (ValueError, TypeError):
        sent_at = None
    return {"id": identity, "identity_basis": basis, "source_id": identify_source(sender, text, sources), "sender_address": sender, "subject": str(message.get("Subject", "")), "sent_at": sent_at, "body_text": text, "plain_text_body": plain, "links": links, "raw_sha256": sha256(raw), "published_copy_url": publication_copy}


def file_signature(path):
    value = path.stat()
    return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns)


@contextmanager
def stable_mailbox_copy(source, directory, attempts=3):
    """Copy a quiet generation without locking or writing Thunderbird's store."""
    source = Path(source).expanduser()
    private_dir(directory)
    for _ in range(attempts):
        fd, name = tempfile.mkstemp(prefix=".mbox-", dir=directory)
        import os
        os.close(fd)
        destination = Path(name)
        try:
            before = file_signature(source)
            with source.open("rb") as src, destination.open("wb") as dst:
                shutil.copyfileobj(src, dst, length=1024*1024)
            after = file_signature(source)
            if before != after or destination.stat().st_size != before[2]:
                continue
            yield destination, {"source_signature_before": list(before), "source_signature_after_copy": list(after), "copy_sha256": file_sha256(destination), "source_open_mode": "rb", "reader_writes_to_source": False}
            return
        finally:
            destination.unlink(missing_ok=True)
    raise RuntimeError("Mailbox changed during all snapshot attempts; retry after Thunderbird synchronization settles.")


def inspect_mailbox(source, manifest, sources):
    """Locate evaluation messages by persistent identity, even after compaction."""
    out = private_dir(PRIVATE / "phase2/mailbox-check")
    wanted = {f["id"]: f for f in manifest["fixtures"]}
    found = {}
    with stable_mailbox_copy(source, out) as (snapshot, evidence):
        box = mailbox.mbox(snapshot, create=False)
        try:
            for key in box.iterkeys():
                with box.get_file(key) as handle:
                    raw = handle.read()
                headers = BytesParser(policy=policy.default).parsebytes(raw, headersonly=True)
                try:
                    deleted = bool(int(headers.get("X-Mozilla-Status", "0"), 16) & 0x0008)
                except ValueError:
                    deleted = False
                if deleted:
                    continue
                external = str(headers.get("Message-ID", "")).strip()
                if not external:
                    continue
                identity = str(uuid.uuid5(uuid.NAMESPACE_URL, "daily-briefing:message:" + external))
                if identity not in wanted:
                    continue
                normalized = normalize_message(raw, sources)
                fixture = wanted[identity]
                write_private(out / (fixture["key"] + ".eml"), raw)
                write_json(out / (fixture["key"] + ".json"), normalized)
                found[identity] = {"key": fixture["key"], "source_id": normalized["source_id"], "source_matches": normalized["source_id"] == fixture["source_id"], "raw_matches_initial_fixture": sha256(raw) == fixture["raw_sha256"], "note": "Delivery/Thunderbird headers can change raw hashes; identity is independent of mailbox offsets."}
        finally:
            box.close()
    report = {"checked_at": utcnow(), "snapshot": evidence, "found": list(found.values()), "missing_ids": sorted(set(wanted)-set(found)), "note": "The temporary whole-mailbox copy was deleted. Only selected evaluation messages were retained. Concurrent later Thunderbird changes are independent of this reader."}
    write_json(out / "report.json", report)
    return report

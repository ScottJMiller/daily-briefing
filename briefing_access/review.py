"""Human source/link reviews for the fixed evaluation set, with no model calls."""

from collections import Counter, defaultdict
from datetime import datetime
import html
import os
from pathlib import Path
import re
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup

from .fetch import Reader
from .amendments import load_amendments, apply_access_review
from .reading_rules import annotate_access,apply_item_rules
from .mail import normalize_message, normalized_label
from .storage import PRIVATE, ROOT, private_dir, read_json, relative, sha256, utcnow, write_json, write_private
from .urls import action_url, clean_url, direct_destination, medium_url, tracking_url


def escaped(value):
    value = html.escape(str(value or ""), quote=False).replace("\n", " ")
    return re.sub(r"([\\`\[\]*_|])", r"\\\1", value)


def web_link(url, label="open"):
    if not url or urlsplit(url).scheme not in {"http", "https"}:
        return "—"
    safe = quote(url, safe=":/?#[]@!$&'()*+,;=%~-._")
    return f"[{escaped(label)}](<{safe}>)"


def local_link(path, label, directory):
    target = ROOT / path if not Path(path).is_absolute() else Path(path)
    return f"[{escaped(label)}](<{quote(os.path.relpath(target, directory), safe='/._-')}>)"


def text_fence(text):
    longest = max((len(s) for s in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return fence + "text\n" + text + "\n" + fence


def context_for(text, anchors, before=200, after=600):
    starts = [text.find("[" + a + "]") for a in anchors]
    starts = [p for p in starts if p >= 0]
    if not starts:
        return "No inline link marker was available; inspect the original MIME message."
    begin = text.rfind("\n", 0, max(0, min(starts)-before)) + 1
    end = text.find("\n", min(len(text)-1, max(starts)+after))
    return text[begin:end if end >= 0 else len(text)]


def title_overlap(label, title):
    if not title:
        return None
    ignored = {"the", "and", "for", "with", "how", "from", "this", "that", "your", "what", "its", "into", "article"}
    words = lambda s: {w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w)>2 and w not in ignored}
    left, right = words(label), words(title)
    return round(len(left & right) / min(len(left), len(right)), 3) if left and right else None


def check_inputs(manifest, inventory, sources):
    if {f["fixture_key"] for f in inventory["fixtures"]} != {f["key"] for f in manifest["fixtures"]}:
        raise ValueError("Review inventory does not cover exactly the manifest fixtures.")
    normalized = {}
    specs = {f["fixture_key"]: f for f in inventory["fixtures"]}
    for fixture in manifest["fixtures"]:
        raw = (ROOT / fixture["raw_path"]).read_bytes()
        original_copy = (ROOT / fixture["normalized_path"]).read_bytes()
        if sha256(raw) != fixture["raw_sha256"] or sha256(original_copy) != fixture["normalized_sha256"]:
            raise ValueError("An original phase-1 input changed: " + fixture["key"])
        actual = normalize_message(raw, sources)
        previous = read_json(ROOT / fixture["normalized_path"])
        if actual["id"] != fixture["id"] or actual["source_id"] != fixture["source_id"]:
            raise ValueError("Message/source identification differs from the reference: " + fixture["key"])
        if [(l["anchor_id"],l["text"],l["url"]) for l in actual["links"]] != [(l["anchor_id"],l["text"],l["url"]) for l in previous["links"]]:
            raise ValueError("Generic link extraction differs from the initial inspection: " + fixture["key"])
        spec = specs[fixture["key"]]
        if spec["raw_sha256"] != fixture["raw_sha256"] or spec["fixture_id"] != fixture["id"]:
            raise ValueError("Inventory is not bound to this original input.")
        allowed = {l["anchor_id"] for l in actual["links"]}
        assigned = []
        for item in spec["items"]:
            if not set(item["anchor_ids"]) <= allowed:
                raise ValueError("Inventory has nonexistent anchors: " + fixture["key"])
            assigned.extend(item["anchor_ids"])
        if len(assigned) != len(set(assigned)) or set(assigned) & set(fixture["must_not_promote_as_editorial"]):
            raise ValueError("Inventory has overlapping or excluded item anchors.")
        actual["inventory_items"] = spec["items"]
        normalized[fixture["key"]] = actual
    return normalized


def build_review(*, fetch=False, workers=4, force=False, max_links=0, medium_only=False, corrections_only=False, policy_only=False):
    if policy_only and fetch:
        raise ValueError('Policy-only regeneration cannot fetch sources.')
    manifest = read_json(ROOT / "evaluation/manifest.json")
    sources = read_json(ROOT / "config/sources.json")["sources"]
    inventory_path = PRIVATE / "phase2/inventory.json"
    if not inventory_path.exists():
        raise ValueError("Missing reviewed evaluation inventory; see docs/phase2.md.")
    inventory = read_json(inventory_path)
    normalized = check_inputs(manifest, inventory, sources)
    amendments = load_amendments()
    for key, message in normalized.items():
        write_json(PRIVATE / "phase2/normalized" / (key + ".json"), message)
    reader = Reader(force=force)
    alternatives = {}
    publication_copies = []
    titles = {}
    for fixture in manifest["fixtures"]:
        message = normalized[fixture["key"]]
        for link in message["links"]:
            if link.get("heading_text"):
                titles[link["url"]] = link["heading_text"]
            if link.get("alternative"):
                alternatives[link["url"]] = {**link["alternative"], "source_path":fixture["raw_path"]}
        copy_url = message.get("published_copy_url")
        if not copy_url:
            continue
        cached = reader.cache_path(copy_url)
        copy = reader.fetch(copy_url) if fetch and not medium_only and not corrections_only else (read_json(cached) if cached.exists() else None)
        if not copy:
            continue
        copy.setdefault("destination_evidence",None)
        publication_copies.append(copy)
        if copy["status"] not in {"full_text","excerpt_only"} or not copy["html_path"]:
            continue
        soup = BeautifulSoup((ROOT/copy["html_path"]).read_bytes(),"html.parser")
        mapped = defaultdict(set)
        from urllib.parse import urljoin
        for anchor in soup.find_all("a",href=True):
            label = normalized_label(anchor.get_text(" ",strip=True))
            url = urljoin(copy["resolved_url"] or copy_url,anchor["href"])
            if label and url.startswith(("http://","https://")):
                mapped[label].add(url)
        for link in message["links"]:
            choices = mapped.get(normalized_label(link["text"]),set())
            if tracking_url(link["url"]) and link["url"] not in alternatives and len(choices)==1:
                alternative = next(iter(choices))
                if alternative!=link["url"]:
                    alternatives[link["url"]] = {"url":alternative,"basis":"published_copy","record_id":copy["id"],"source_path":copy["html_path"],"source_sha256":copy["html_sha256"],"locator":"Unique exact normalized link label in the email-provided published copy: "+link["text"]}
    write_json(PRIVATE/"phase2/copy-results.json",{"schema_version":"1.0.0","generated_at":utcnow(),"results":publication_copies})
    urls = []
    for fixture in manifest["fixtures"]:
        actual = normalized[fixture["key"]]
        by_anchor = {l["anchor_id"]: l for l in actual["links"]}
        for item in actual["inventory_items"]:
            if item["kind"] != "embedded":
                urls.extend(by_anchor[a]["url"] for a in item["anchor_ids"])
    from urllib.parse import urljoin
    for related in amendments.get("related",[]):
        message=normalized[related["fixture_key"]]
        parent=next(l for l in message["links"] if l["anchor_id"]==related["parent_anchor"])
        capture=reader.cached_result(parent["url"])
        if not capture or not capture["html_path"]:
            raise ValueError("Missing parent capture for a reviewed supporting link.")
        soup=BeautifulSoup((ROOT/capture["html_path"]).read_bytes(),"html.parser")
        targets={clean_url(urljoin(capture["resolved_url"] or capture["direct_url"],a["href"])) for a in soup.select('a[href]')}
        if clean_url(related["url"]) not in targets:
            raise ValueError("Reviewed supporting link does not occur in its captured parent page.")
        urls.append(related["url"])
    unique_urls = list(dict.fromkeys(urls))
    candidates = [u for u in unique_urls if medium_url(u)] if medium_only else unique_urls
    excluded_retries={l["url"] for message in normalized.values() for i in message["inventory_items"] if i["details"].get("retry_policy")=="do_not_retry" for l in message["links"] if l["anchor_id"] in i["anchor_ids"]}
    candidates=[u for u in candidates if u not in excluded_retries]
    retry_urls=amendments.get("retry_urls",[]) if corrections_only else []
    if corrections_only:
        def needs_retry(url):
            cached=reader.cached_result(url)
            return not cached or (url in retry_urls and (force or not cached.get('retry_from') or (cached['status']=='fetch_failed' and 'read_boundary_failure' in cached['flags'] and cached.get('capture_limit_bytes',0)<12*1024*1024)))
        candidates=[u for u in candidates if needs_retry(u)]
    selected = candidates[:max_links] if max_links else candidates
    if fetch:
        def progress(done, total, result):
            if done % 20 == 0 or done == total:
                print(f"Access outcomes: {done}/{total}; latest={result['status']}", flush=True)
        access = reader.fetch_many([u for u in selected if u not in retry_urls], workers=workers, progress=progress,alternatives=alternatives,titles=titles)
        retry_reader=Reader(max_bytes=12*1024*1024)
        for n,url in enumerate([u for u in selected if u in retry_urls],1):
            access[url]=retry_reader.retry_curl(url)
            print(f"Reviewed curl retry {n}: {access[url]['status']}",flush=True)
    else:
        access = {}
    # Rendering offline reuses cache only. Missing work is visibly pending.
    for url in unique_urls:
        if url in access:
            continue
        cached = reader.cached_result(url)
        if cached:
            access[url] = cached
        else:
            direct, how = direct_destination(url)
            access[url] = reader._base(url, direct, how)
    if not policy_only:
        access={url:apply_access_review(reader.reextract(result),amendments,reader) for url,result in access.items()}
    access={url:annotate_access(result) for url,result in access.items()}
    apply_item_rules(normalized,access)
    return render_review(manifest, normalized, access, reader.medium_status)


def render_review(manifest, normalized, access, medium_status):
    directory = private_dir(PRIVATE / "review")
    notes = private_dir(PRIVATE / "review-notes")
    source_names = {s["id"]:s["name"] for s in read_json(ROOT / "config/sources.json")["sources"]}
    generated = utcnow()
    generated_display = datetime.fromisoformat(generated).astimezone(ZoneInfo("America/New_York")).strftime("%Y-%m-%d %H:%M %Z")
    for result in access.values():
        result.setdefault("destination_evidence",None)
        if result["resolved_url"] and tracking_url(result["resolved_url"]) and "unresolved_tracking_wrapper" not in result["flags"]:
            result["flags"].append("unresolved_tracking_wrapper")
            result["reason"] += " The tracking wrapper did not establish an article destination."
    reports = []
    all_items = []
    quoted_destinations = set()
    amendments=load_amendments()
    from .artifacts import write_artifacts
    artifact_paths=write_artifacts(normalized,access,private=PRIVATE)
    for fixture in manifest["fixtures"]:
        key = fixture["key"]
        message = normalized[key]
        by_anchor = {l["anchor_id"]:l for l in message["links"]}
        note_path = notes / (key + ".md")
        if not note_path.exists():
            write_private(note_path, f"# Review notes: {key}\n\nStatus: pending\n\nRecord corrections by item ID or source anchor. This file is never overwritten by report generation.\n\n")
        local_date = datetime.fromisoformat(fixture["sent_at"]).astimezone(ZoneInfo("America/New_York")).strftime("%Y-%m-%d %H:%M %Z")
        lines = [f"# {escaped(source_names[fixture['source_id']])} — {escaped(key)}", "", f"**Subject:** {escaped(fixture['subject'])}  ", f"**Sent:** {local_date}  ", f"**Fixture ID:** `{fixture['id']}`  ", f"**Review generated:** {generated_display}", "", "[All 16 reviews](index.md) · " + local_link(fixture["raw_path"], "Original email", directory) + " · " + local_link(fixture["normalized_path"], "Original normalized JSON", directory) + " · " + local_link(relative(note_path), "Your correction notes", directory), "", "This is a provisional source/link inspection, not a generated article summary or daily briefing. Labels come from phase-1 reference annotations and agent inspection of the original emails. Destination metadata and access outcomes are measured separately. Grouped anchor URLs may still lead to different pages; inspect any flagged differences.", "", "## Quick item index", "", "| Item | Provisional email label | Access outcomes |", "| --- | --- | --- |"]
        for number, item in enumerate(message["inventory_items"], 1):
            statuses = sorted({access[by_anchor[a]["url"]]["status"] for a in item["anchor_ids"]}) if item["kind"]!="embedded" else ["embedded newsletter content"]
            preferred_url=item['details'].get('preferred_url') or (by_anchor[item['details']['preferred_anchor']]['url'] if item['details'].get('preferred_anchor') else None)
            if preferred_url and preferred_url in access:statuses=[access[preferred_url]['status']]
            lines.append(f"| [{number:02d}](#item-{item['item_id']}) | {escaped(item['title'])} | {', '.join(statuses)} |")
        lines += ["", "## Items to inspect", ""]
        item_reports = []
        assigned = {}
        for number, item in enumerate(message["inventory_items"], 1):
            anchors = item["anchor_ids"]
            for anchor in anchors:
                assigned[anchor] = item["item_id"]
            candidates = [by_anchor[a] for a in anchors]
            outcomes = [access[c["url"]] for c in candidates] if item["kind"] != "embedded" else []
            item_results = {"item_id":item["item_id"], "kind":item["kind"], "title":item["title"], "anchor_ids":anchors, "origin":item["origin"], "access_ids":[r["id"] for r in outcomes], "statuses":[r["status"] for r in outcomes], "destination_titles":list(dict.fromkeys(r["title"] for r in outcomes if r["title"])), "flags":[]}
            related=[access[url] for url in item['details'].get('related_urls',[]) if url in access]
            item_results['related_access_ids']=[r['id'] for r in related]
            item_results['content_kind']=item['details'].get('content_kind') or next((r['content_kind'] for r in outcomes if r.get('content_kind')),'unknown')
            item_results['editorial_action']=item['details'].get('editorial_action','include')
            item_results['suggested_category']=item['details'].get('suggested_category')
            item_results['summary_scope']=item['details'].get('summary_scope')
            preferred=item['details'].get('preferred_anchor')
            preferred_url=item['details'].get('preferred_url') or (by_anchor[preferred]['url'] if preferred else None)
            if preferred_url and preferred_url in access:
                preferred_result=access[preferred_url]
                item_results['preferred_access_id']=preferred_result['id']
            lines += [f"<a id=\"item-{item['item_id']}\"></a>", "", f"### {number:02d}. {escaped(item['title'])}", "", f"**Kind:** {item_results['content_kind'] if item['kind']=='article' and item_results['content_kind']!='unknown' else item['kind']} · **Item ID:** `{item['item_id']}` · **Anchors:** {', '.join(anchors)}  ", f"**Email author:** {escaped(item.get('email_author') or 'not annotated; inspect source context')}  ", f"**Inventory basis:** {item['origin']}", ""]
            lines += [f"**Content format:** {item_results['content_kind']} · **Category:** {item_results['suggested_category'] or 'not yet classified'} · **Briefing decision:** {item_results['editorial_action']}",'']
            if item_results['summary_scope']:
                lines += ['**Summary evidence policy:** '+item_results['summary_scope']+' — retain the email coverage and saved link; do not pursue the paywall.','']
            if preferred_url and preferred_url in access:lines += ['**Preferred source:** '+web_link(preferred_result['canonical_url'] or preferred_result['resolved_url'] or preferred_result['direct_url'])+'','']
            if item['item_id'] in artifact_paths:
                lines += ['**Combined source artifact:** '+local_link(artifact_paths[item['item_id']],'event details / paper abstract and PDF',directory),'']
            for anchor in item['details'].get('resource_anchors',[]):
                resource=by_anchor[anchor]
                target=(resource.get('alternative') or {}).get('url') or resource['url']
                lines += ['**Resource link (not fetched as an article):** '+web_link(target,resource['text']),'']
            if item['details'].get('email_description'):lines += ['**Email description:** '+escaped(item['details']['email_description']),'']
            if item["kind"] == "embedded":
                details = item["details"]
                text = message["body_text"]
                start = text.find(details.get("body_start", ""))
                end = text.find(details.get("body_end", ""), start+1)
                snippet = text[start:end if end>=0 else None] if start>=0 else context_for(text, anchors)
                lines += ["**Access:** embedded newsletter content. Reference/chat links below were not invoked. Commands and prompts are displayed as source text only.", "", text_fence(snippet), ""]
            else:
                lines += ["| Anchor | Original newsletter link | Extracted/direct destination | Last reached URL | Access |", "| --- | --- | --- | --- | --- |"]
                for candidate, result in zip(candidates, outcomes):
                    resolved = web_link(result["resolved_url"], urlsplit(result["resolved_url"]).hostname or "open") if result["resolved_url"] else "not established"
                    if result["resolved_url"] and tracking_url(result["resolved_url"]):
                        resolved += " (tracking wrapper; article destination unknown)"
                    direct = web_link(result["direct_url"], urlsplit(result["direct_url"]).hostname or "open") if not tracking_url(result["direct_url"]) else "opaque wrapper; use original link"
                    lines.append(f"| {candidate['anchor_id']} | {web_link(candidate['url'],'original')} | {direct} | {resolved} | {result['status']} |")
                lines.append("")
                established = {clean_url(r["canonical_url"] or r["resolved_url"]) for r in outcomes if r["resolved_url"] and r["status"] in {"full_text","excerpt_only"}}
                if len(established)>1 and not preferred_url:
                    item_results["flags"].append("grouped_links_have_distinct_destinations")
                    lines += ["**Check:** grouped links led to distinct destinations. They may be supporting references rather than duplicate article links.", ""]
                for result in {r["id"]:r for r in outcomes}.values():
                    overlap = title_overlap(item["title"],result["title"])
                    if overlap is not None and overlap<0.25 and result["status"] in {"full_text","excerpt_only"}:
                        item_results["flags"].append("destination_title_needs_check")
                    lines += [f"**{result['status']}** — {escaped(result['reason'])}  ", f"**Page title:** {escaped(result['title'] or 'not verified')}  ", f"**Page author(s):** {escaped(', '.join(result['authors']) or 'not verified')}  ", f"**Attempted:** {result['attempted_at'] or 'no per-article request; pending/deferred'} · **HTTP:** {result['http_status'] or '—'} · **Extracted words:** {result['word_count']}  "]
                    if result.get("transport") and result["attempted_at"]:
                        lines.append("**HTTP client:** " + result["transport"])
                    if result.get("fallback_from"):
                        prior = result["fallback_from"]
                        lines.append("**Fallback after requests failure:** " + local_link(prior["record_path"], "inspect the preserved primary attempt", directory) + f" · SHA-256 `{prior['record_sha256']}`")
                    if result.get("rss"):
                        rss = result["rss"]
                        lines += ["**Medium RSS:** " + web_link(rss["feed_url"],"author feed") + f" · Match: `{rss['match']}` · Returned: `{rss['content_field']}`"]
                        if rss["feed_record_path"]:
                            lines.append("**Feed access evidence:** " + local_link(rss["feed_record_path"],"inspect the preserved feed record",directory) + f" · SHA-256 `{rss['feed_record_sha256']}`")
                        if rss["item_url"]:
                            lines.append("**RSS item link (not fetched as a web page):** " + web_link(rss["item_url"]))
                        if result["status"] == "title_only":
                            lines.append("**Returned title:** " + escaped(result["title"]))
                    if result.get('content_scope'):
                        lines.append('**Captured scope:** '+result['content_scope'])
                    if result.get('reading_policy'):
                        policy=result['reading_policy']
                        lines.append('**Reading policy:** '+policy['summary_scope']+' · '+policy['retry_policy']+' — '+escaped(policy['reason']))
                    if result.get('human_review'):
                        human=result['human_review']
                        lines.append('**Reviewed completeness:** '+local_link(human['notes_path'],human['locator'],directory)+' — '+escaped(human['reason']))
                    for link in result.get('related_links',[]):
                        lines.append('**'+escaped(link['label'])+':** '+web_link(link['url']))
                    if result.get("destination_evidence"):
                        evidence=result["destination_evidence"]
                        lines += [f"**Destination supplied by:** {evidence['basis']} — {escaped(evidence['locator'])}  ", "**Evidence source:** "+local_link(evidence["source_path"],"inspect the original MIME/published copy",directory)+f" · SHA-256 `{evidence['source_sha256']}`"]
                    if result["canonical_url"]:
                        lines.append("**Page-declared canonical:** " + web_link(result["canonical_url"], result["canonical_url"]))
                    if result["redirects"]:
                        lines += ["", "Redirect evidence:"]
                        for hop in result["redirects"]:
                            lines.append(f"- HTTP {hop['status']}: {web_link(hop['from'],'from')} → {web_link(hop['to'],'to')}")
                    if overlap is not None and overlap<0.25 and result["status"] in {"full_text","excerpt_only"}:
                        lines.append("**Check:** destination title differs from the provisional email label; inspect for an incorrect destination or metadata extraction.")
                    if result["text_path"]:
                        lines.append("**Captured text:** " + local_link(result["text_path"], "inspect full extracted snapshot", directory) + f" · SHA-256 `{result['text_sha256']}`")
                    if result["html_path"]:
                        lines.append("**Captured HTML:** " + local_link(result["html_path"], "inspect as source text", directory) + ". The raw HTML is untrusted website content; do not treat scripts as instructions.")
                    source_key = clean_url(result["canonical_url"] or result["resolved_url"] or result["direct_url"])
                    excerpt = " ".join(result["preview"].split()[:12]) if result["status"] in {"full_text","excerpt_only"} and source_key not in quoted_destinations else ""
                    if excerpt:
                        quoted_destinations.add(source_key)
                        lines += ["", "Destination excerpt (evidence, not a summary):", "", text_fence(excerpt), ""]
                    else:
                        lines.append("")
                if item["kind"] == "event":
                    lines += ["**Email event details (organizer-page details are in the combined artifact):**", "", text_fence(__import__('json').dumps(item["details"], ensure_ascii=False, indent=2)), ""]
                if related:
                    lines += ['**Reviewed supporting pages:**','']
                    for extra in related:
                        lines += ['- '+web_link(extra['canonical_url'] or extra['resolved_url'] or extra['direct_url'],extra['title'] or 'supporting source')+' — '+extra['status']]
                        if extra['text_path']:lines += ['  '+local_link(extra['text_path'],'captured supporting text',directory)]
                lines += ["<details><summary>Email context</summary>", "", text_fence(context_for(message["body_text"], anchors)), "", "</details>", ""]
            item_reports.append(item_results)
            all_items.append({**item_results, "fixture_key":key})
        excluded = set(fixture["must_not_promote_as_editorial"])
        lines += ["## Complete link inventory", "", "Assigned links point to an item above. Excluded links were not fetched as articles; unclassified links remain visible for your review. Exclusions and embedded prompts use non-clickable original URL text to avoid accidentally invoking account actions or prefilled prompts.", "", "<details><summary>Inspect every link, including exclusions and unclassified entries</summary>", "", "| Anchor | Email link label | Disposition | Original URL |", "| --- | --- | --- | --- |"]
        for link in message["links"]:
            if any(link['anchor_id'] in i['details'].get('resource_anchors',[]) for i in message['inventory_items']):
                disposition='resource link — not fetched as an article'
                target=web_link((link.get('alternative') or {}).get('url') or link['url'],'resource')
            elif link["anchor_id"] in assigned:
                item_id = assigned[link["anchor_id"]]
                item = next(i for i in message["inventory_items"] if i["item_id"]==item_id)
                disposition = item["kind"] + " item " + item_id[:8]
                target = web_link(link["url"], "original") if item["kind"]!="embedded" else "`" + escaped(link["url"]).replace("`","%60") + "`"
            else:
                disposition = "excluded from editorial stories" if link["anchor_id"] in excluded else "unclassified — inspect context"
                target = "`" + escaped(link["url"]).replace("`","%60") + "`"
            lines.append(f"| {link['anchor_id']} | {escaped(link['text'] or '(image/empty label)')} | {disposition} | {target} |")
        lines += ["", "</details>", "", "## Original email text", "", "<details><summary>Inspect the complete extracted email body</summary>", "", text_fence(message["body_text"]), "", "</details>", ""]
        if message.get("plain_text_body"):
            lines += ["<details><summary>Inspect the plain-text MIME alternative and its supplied URLs</summary>", "", text_fence(message["plain_text_body"]), "", "</details>", ""]
        lines += ["## Reference checks", ""]
        lines.extend("- " + escaped(c) for c in fixture["review_checks"])
        write_private(directory / (key + ".md"), "\n".join(lines)+"\n")
        statuses = Counter(r["status"] for item in item_reports if item["kind"]!="embedded" for r in [access[by_anchor[a]["url"]] for a in item["anchor_ids"]])
        report = {"fixture_key":key,"fixture_id":fixture["id"],"source_id":fixture["source_id"],"raw_sha256":fixture["raw_sha256"],"normalized_sha256":fixture["normalized_sha256"],"review_path":relative(directory/(key+".md")),"notes_path":relative(note_path),"item_count":len(item_reports),"items":item_reports,"access_counts":dict(statuses),"unclassified_anchor_ids":[l["anchor_id"] for l in message["links"] if l["anchor_id"] not in assigned and l["anchor_id"] not in excluded]}
        reports.append(report)
    counts = Counter(r["status"] for r in access.values())
    transports = Counter(r.get("transport", r["method"]) for r in access.values() if r["attempted_at"])
    human_status='corrections_applied' if amendments.get('changes') else 'pending'
    lines = ["# Phase 2 — Source and link review", "", f"Generated: {generated_display}. **Human review: {human_status}. Cloud/local model comparison has not started.**", "", "There are 16 email reviews. Start with the per-email documents below and put corrections in the separate notes files; regenerating reports preserves your notes. Article labels are provisional and no article summaries are generated here. The 59 exhaustive editorial groups are all represented; additional items come from agent inspection, not a new publication-specific parser.", "", "## Coverage", "", f"- {len(all_items)} provisional items, including {sum(i['kind']=='embedded' for i in all_items)} embedded techniques/prompts.", f"- {len(access)} unique source URLs accounted for, including reviewed supporting pages; aliases can share article content once destinations are confirmed.", "- Access outcomes by unique URL: " + ", ".join(f"{k}: {v}" for k,v in sorted(counts.items())), "- `pending` is unattempted/deferred work, not successful access. `full_text` can describe a complete short post, model card, release note, or abstract landing page; captured scope is shown separately. A resolved URL or a page title alone does not demonstrate a complete read.", ""]
    if amendments.get('changes'):
        lines += ['**Review corrections:** '+local_link(PRIVATE/'phase2/corrections-applied.md','detailed implementation report',directory),'','Medium results were explicitly accepted in chat. Original notes are preserved, including their earlier pending labels. Corrections and accepted reading scopes are recorded separately.','',local_link(PRIVATE/'source-artifacts/index.md','Event and paper source artifacts',directory),'']
    lines += ['**Global reading rules:** Paywalled articles remain eligible for newsletter-only summaries; known paywall publishers and observed gates are not retried. The requests-to-curl_cffi fallback applies to every sender. arXiv items retain abstracts and PDF links.','']
    rss_counts = Counter(r["rss"]["content_field"] for r in access.values() if r.get("rss"))
    if rss_counts:
        lines += ["## Medium RSS", "", "Medium articles use the author RSS feed: match the email headline, return content:encoded as full_text, otherwise return p.medium-feed-snippet, otherwise return only the title. The post ID guards against selecting a different article with the same headline. Each author feed is fetched once per run. RSS full_text names the supplied field under the user policy; it does not verify paid web-page completeness or membership.", "", "RSS outcomes: " + ", ".join(f"{k}: {v}" for k,v in sorted(rss_counts.items())) + ".", ""]
    if medium_status:
        lines += ["## Earlier Medium browser access", "", escaped(medium_status.get("message",medium_status.get("status"))), "", "Browser authentication and member-only access remain unverified. The RSS workflow is independent of this earlier block and uses no exported cookies or browser session.", ""]
    lines += ["## HTTP retrieval", "", "The reader uses requests first, with one curl_cffi Chrome-impersonation fallback after eligible network/security/server failures. Both clients use the same GET-only, redirect-validation, size, and time limits; neither runs page JavaScript. Earlier primary attempts are preserved with hashes and linked from each fallback result.", "", "Final attempted client counts: " + ", ".join(f"{name}: {count}" for name,count in sorted(transports.items())) + ". Deferred URLs are excluded.", ""]
    blocked_wrappers = sum("unresolved_tracking_wrapper" in r["flags"] for r in access.values())
    supplied_alternatives = sum(r.get("destination_evidence") is not None for r in access.values())
    lines += ["## Destination provenance and access limits", "", f"- {supplied_alternatives} source URLs use an explicit destination supplied by the email's plain-text MIME alternative or its explicitly linked published copy. Only unique exact normalized link-label matches are used; each has source/hash evidence.", "- A matching label in the alternate MIME part does not prove that an encrypted HTML tracker hides the identical destination. Alternate destinations may be a newsletter archive/copy rather than the primary publisher; inspect their provenance and content.", f"- {blocked_wrappers} newsletter tracking URLs did not establish an article destination. These are visibly marked as opaque/unresolved, rather than presented as working direct links.", "- Some publisher pages also returned security blocks after a destination was resolved. A known destination and a successful full-text read are reported separately.", "- Where your usual browser works, you can record a verified destination in the correction notes. The reader follows literal destinations and redirects; it does not guess an article URL from its headline or solve interactive challenges.", ""]
    mailbox_report = PRIVATE / "phase2/mailbox-check/report.json"
    if mailbox_report.exists():
        checked = read_json(mailbox_report)
        lines += [f"Live-mailbox check: {len(checked['found'])}/16 selected message identities found; {len(checked['missing_ids'])} missing. The source was opened read-only; only selected message snapshots were retained.", ""]
    lines += ["## Per-email documents", "", "| Newsletter/email | Items | Access outcomes (anchor URLs) | Notes |", "| --- | --- | --- | --- |"]
    for report in reports:
        lines.append(f"| [{report['fixture_key']}]({report['fixture_key']}.md) | {report['item_count']} | {escaped(', '.join(f'{k}: {v}' for k,v in sorted(report['access_counts'].items())))} | {local_link(report['notes_path'],'corrections',directory)} |")
    flagged = [item for item in all_items if "destination_title_needs_check" in item["flags"]]
    lines += ["", "## Destination/title checks to start with", "", "These are low-overlap title checks, not proven incorrect links. Some are legitimate aliases or a publisher choosing a different title.", "", "| Email item | Captured page title(s) |", "| --- | --- |"]
    for item in flagged:
        lines.append(f"| [{escaped(item['title'])}]({item['fixture_key']}.md#item-{item['item_id']}) | {escaped('; '.join(item['destination_titles']))} |")
    lines += ["", "## Cross-email reference checks", "", "These are human-review expectations from the seed evaluation, not proof of identical destination URLs:", ""]
    for check in manifest["cross_fixture_checks"]:
        lines += ["- **"+escaped(check["label"])+"**: "+escaped(check["expectation"])]
    clusters = defaultdict(list)
    for url,result in access.items():
        if result["status"] in {"full_text","excerpt_only"} and (result["canonical_url"] or result["resolved_url"]):
            clusters[clean_url(result["canonical_url"] or result["resolved_url"])].append(url)
    aliases = {url: originals for url,originals in clusters.items() if len(originals)>1}
    lines += ["", f"Observed shared destination clusters: {len(aliases)}. Failed/unresolved wrappers are not merged by guesswork.", "", "## Review checklist", "", "- Check titles/authors against the email and destination, especially truncated Medium headlines.", "- Open destinations and inspect captured text for wrong pages, reading gates, partial extraction, or missing code/tables.", "- Inspect grouped links for distinct references rather than assumed duplicates.", "- Check excluded and unclassified links for useful items that were missed.", "- Check event times/recording availability and commercial disclosures.", "- Record corrections in the notes files. Tell the agent when the package is reviewed; acceptance is never inferred from elapsed time.", "", "Content snapshots are not frozen for model comparison until your review/corrections are complete. No scheduled job, registration, calendar write, model call, or newsletter command was run by this workflow."]
    write_private(directory / "index.md", "\n".join(lines)+"\n")
    from importlib.metadata import version
    environment = {name:version(name) for name in ("beautifulsoup4","requests","curl_cffi","defusedxml","trafilatura","playwright")}
    report = {"schema_version":"1.0.0","generated_at":generated,"human_review_status":human_status,"model_comparison_started":False,"manifest_sha256":sha256((ROOT/"evaluation/manifest.json").read_bytes()),"inventory_sha256":sha256((PRIVATE/"phase2/inventory.json").read_bytes()),"amendments_sha256":sha256((PRIVATE/'phase2/review-amendments.json').read_bytes()) if (PRIVATE/'phase2/review-amendments.json').exists() else None,"fixtures":reports,"unique_url_counts":dict(counts),"unique_url_count":len(access),"access_record_ids":sorted({r['id'] for r in access.values()}),"medium_status":medium_status.get("status","not_verified"),"shared_destination_clusters":aliases,"reader_environment":environment}
    report['reading_rules_sha256']=sha256((ROOT/'config/reading-rules.json').read_bytes())
    write_json(PRIVATE / "phase2/review-report.json", report)
    write_json(PRIVATE / "phase2/access-results.json", {"schema_version":"1.0.0","generated_at":generated,"results":list(access.values())})
    return report

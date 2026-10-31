#!/usr/bin/env python3
"""Offline validation of phase-1 contracts, references, and private fixtures."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
import hashlib
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    raise SystemExit("Install requirements-phase1.txt in this Python environment first.")


ROOT = Path(__file__).resolve().parents[1]
COLLECTIONS = (
    "sources", "messages", "articles", "topics", "events", "relationships",
    "notes", "runs", "editions",
)


class ContractError(ValueError):
    """A shape, reference, state, or fixture-integrity requirement failed."""


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_shape(document, schema, label: str) -> None:
    Draft202012Validator.check_schema(schema)
    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(document))
    if errors:
        details = [f"{label}: {'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in errors]
        raise ContractError("\n".join(details))


def validate_bundle(bundle, schema, label: str = "bundle") -> None:
    """Validate a self-contained bundle without opening mail or external URLs."""
    validate_shape(bundle, schema, label)
    errors = []

    def require(condition, message):
        if not condition:
            errors.append(f"{label}: {message}")

    by_type = {kind: {r["id"]: r for r in bundle.get(kind, [])} for kind in COLLECTIONS}
    records = {}
    for kind in COLLECTIONS:
        for record in bundle.get(kind, []):
            rid = record["id"]
            require(rid not in records, f"duplicate record ID {rid}")
            records[rid] = (kind, record)
            require(timestamp(record["updated_at"]) >= timestamp(record["created_at"]), f"{rid}: updated_at precedes created_at")

    reference_types = {
        "source_id": {"sources"}, "record_id": set(COLLECTIONS),
        "source_message_ids": {"messages"}, "selected_message_ids": {"messages"},
        "completed_message_ids": {"messages"}, "article_ids": {"articles"},
        "event_ids": {"events"}, "run_id": {"runs"},
        "item_ids": {"articles", "topics"}, "target_ids": set(COLLECTIONS),
        "subject_id": set(COLLECTIONS), "object_id": set(COLLECTIONS),
    }

    def check_references(node, owner):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in reference_types and value is not None:
                    values = value if isinstance(value, list) else [value]
                    for target in values:
                        entry = records.get(target)
                        require(entry is not None, f"{owner}: dangling {key} {target}")
                        if entry:
                            require(entry[0] in reference_types[key], f"{owner}: {key} has wrong record type {entry[0]}")
                check_references(value, owner)
        elif isinstance(node, list):
            for item in node:
                check_references(item, owner)

    for rid, (kind, record) in records.items():
        check_references(record, rid)
        if kind == "messages":
            source = by_type["sources"].get(record["source_id"])
            if source:
                require(record["sender_address"] in source["sender_addresses"], f"{rid}: sender is not registered for its source")
            require((record["received_at"] is None) == (record["received_at_basis"] == "unknown"), f"{rid}: receipt timestamp/basis disagree")
        elif kind == "articles":
            for discovery in record["discovery"]:
                target = records.get(discovery["record_id"])
                if target:
                    require(target[0] in {"messages", "articles"}, f"{rid}: discovery must refer to a message or article")
                    if target[0] == "messages":
                        require(discovery["source_id"] == target[1]["source_id"], f"{rid}: discovery source disagrees with its message")
            retrieval = record["retrieval"]
            if retrieval["attempted_at"] and retrieval["retrieved_at"]:
                require(timestamp(retrieval["retrieved_at"]) >= timestamp(retrieval["attempted_at"]), f"{rid}: retrieval time precedes attempt")
            if record["deep_dive"]["status"] == "completed":
                require(bool(record["deep_dive"]["output_paths"]) and record["deep_dive"]["summary"] is not None, f"{rid}: completed deep dive lacks output or summary")
        elif kind == "events":
            start, end = record["starts_at"], record["ends_at"]
            require(end is None or start is not None, f"{rid}: event end exists without start")
            if start and end:
                require(timestamp(end) > timestamp(start), f"{rid}: event end must follow start")
            if record["calendar_export_path"]:
                require(start is not None and record["schedule_status"] not in {"unknown", "cancelled"}, f"{rid}: calendar export lacks a usable schedule")
        elif kind == "relationships":
            require(record["subject_id"] != record["object_id"], f"{rid}: self relationship")
            if record["predicate"] == "about" and record["object_id"] in records:
                require(records[record["object_id"]][0] == "topics", f"{rid}: about must target a topic")
            if record["predicate"] == "recording_of":
                if record["subject_id"] in records:
                    require(records[record["subject_id"]][0] == "articles", f"{rid}: recording_of subject must be an article/resource")
                if record["object_id"] in records:
                    require(records[record["object_id"]][0] == "events", f"{rid}: recording_of must target an event")
        elif kind == "runs":
            require(set(record["completed_message_ids"]) <= set(record["selected_message_ids"]), f"{rid}: completed messages were not selected")
            finished = record["finished_at"]
            require((record["status"] == "running") == (finished is None), f"{rid}: run status/finish time disagree")
            if finished:
                require(timestamp(finished) >= timestamp(record["started_at"]), f"{rid}: run ends before it starts")
            if record["status"] == "succeeded":
                require(not record["errors"], f"{rid}: successful run has errors")
                require(set(record["completed_message_ids"]) == set(record["selected_message_ids"]), f"{rid}: successful run leaves selected messages incomplete")
            if record["status"] in {"partial", "failed"}:
                require(bool(record["errors"]), f"{rid}: failed/partial run lacks an explanation")
        elif kind == "editions":
            categories = [s["category"] for s in record["sections"]]
            require(len(categories) == len(set(categories)), f"{rid}: duplicate edition sections")
            items = [item for section in record["sections"] for item in section["item_ids"]]
            require(len(items) == len(set(items)), f"{rid}: item repeated in edition sections")

    if errors:
        raise ContractError("\n".join(errors))


def validate_evaluation(root: Path, manifest, registry, require_private: bool) -> tuple[int, int]:
    """Check annotation consistency and original/normalized snapshot integrity."""
    errors, missing = [], []
    sources = {s["id"]: s for s in registry["sources"]}
    fixtures = manifest["fixtures"]

    def require(condition, message):
        if not condition:
            errors.append("evaluation: " + message)

    senders = Counter(f["sender_address"] for f in fixtures)
    require(len(fixtures) == 16 and len(senders) == 8 and all(n == 2 for n in senders.values()), "expected 16 messages, exactly two per sender")
    require(len(sources) == 9, "expected nine newsletter identities")
    require(set(senders) == {address for s in sources.values() for address in s["sender_addresses"]}, "fixture senders disagree with the source registry")
    require(len({f["id"] for f in fixtures}) == len(fixtures), "duplicate fixture IDs")
    require(len({f["key"] for f in fixtures}) == len(fixtures), "duplicate fixture keys")
    by_key = {f["key"]: f for f in fixtures}
    full = [f for f in fixtures if f["annotation_scope"] == "exhaustive_editorial_links"]
    total = sum(len(f["article_groups"]) for f in full)
    require(len(full) == 5 and total == 59, "expected five exhaustive fixtures containing 59 article groups")
    require({sources[f["source_id"]]["name"] for f in full if f["source_id"] in sources} == {"KDnuggets", "Towards Data Science", "Medium Daily Digest"}, "full-reading annotation sources disagree")
    for fixture in fixtures:
        key = fixture["key"]
        source = sources.get(fixture["source_id"])
        require(source is not None, f"{key}: unknown source")
        if source:
            require(fixture["sender_address"] in source["sender_addresses"], f"{key}: source sender mismatch")
        valid_anchors = {f"L{i}" for i in range(1, fixture["link_count"] + 1)}
        seen = set()
        for group in fixture["article_groups"] + fixture["event_groups"]:
            anchors = set(group["anchor_ids"])
            require(anchors <= valid_anchors, f"{key}: group has unknown anchors")
            require(not (seen & anchors), f"{key}: an anchor belongs to more than one content group")
            seen.update(anchors)
            if "expected_starts_at" in group:
                require(timestamp(group["expected_starts_at"]).astimezone(ZoneInfo(manifest["timezone"])) == timestamp(group["expected_local_start"]), f"{key}: wrong event start conversion")
                require(timestamp(group["expected_ends_at"]).astimezone(ZoneInfo(manifest["timezone"])) == timestamp(group["expected_local_end"]), f"{key}: wrong event end conversion")
                # Equality checks instants; explicitly check local offset/clock wording as well.
                require(timestamp(group["expected_starts_at"]).astimezone(ZoneInfo(manifest["timezone"])).isoformat() == group["expected_local_start"], f"{key}: wrong local event clock/offset")
                require(timestamp(group["expected_ends_at"]).astimezone(ZoneInfo(manifest["timezone"])).isoformat() == group["expected_local_end"], f"{key}: wrong local event end clock/offset")
        excluded = set(fixture["must_not_promote_as_editorial"])
        require(excluded <= valid_anchors and not (seen & excluded), f"{key}: invalid/conflicting excluded anchors")
        paths = {}
        for kind in ("raw", "normalized"):
            path = root / fixture[kind + "_path"]
            require(path.resolve().is_relative_to((root / "evaluation/private").resolve()), f"{key}: private path escapes fixture directory")
            paths[kind] = path
            if not path.is_file():
                missing.append(fixture[kind + "_path"])
            else:
                require(digest(path) == fixture[kind + "_sha256"], f"{key}: {kind} checksum mismatch")
        if not all(path.is_file() for path in paths.values()):
            continue
        raw = BytesParser(policy=policy.default).parsebytes(paths["raw"].read_bytes())
        copy = load_json(paths["normalized"])
        require(copy["id"] == fixture["id"] and copy["source_id"] == fixture["source_id"], f"{key}: normalized identity mismatch")
        require(str(raw["Subject"]) == fixture["subject"] == copy["subject"], f"{key}: subject mismatch")
        require(parseaddr(str(raw["From"]))[1].lower() == fixture["sender_address"] == copy["sender_address"], f"{key}: sender mismatch")
        require(parsedate_to_datetime(str(raw["Date"])) == timestamp(fixture["sent_at"]), f"{key}: sent timestamp mismatch")
        require(str(raw["Message-ID"]).strip() == copy["external_message_id"], f"{key}: private external identity mismatch")
        links = copy["links"]
        require([l["anchor_id"] for l in links] == [f"L{i}" for i in range(1, fixture["link_count"] + 1)], f"{key}: noncontiguous normalized link IDs")
        require(bool(copy["body_text"].strip()), f"{key}: empty normalized body")
        for anchor in seen:
            require(f"[{anchor}]" in copy["body_text"], f"{key}: annotated anchor absent from normalized body")
        for group in fixture["article_groups"]:
            if "expected_author" in group:
                require(group["expected_author"] in copy["body_text"], f"{key}: annotated author not found in email")
    for check in manifest["cross_fixture_checks"]:
        for member in check["members"]:
            fixture = by_key.get(member["fixture_key"])
            require(fixture is not None, "cross-fixture check names an unknown fixture")
            if fixture:
                require(member["anchor_id"] in {f"L{i}" for i in range(1, fixture["link_count"] + 1)}, "cross-fixture check names an unknown anchor")
    tldr = by_key.get("tldr-2026-10-28")
    tldr_ai = by_key.get("tldr-ai-2026-10-28")
    require(tldr and tldr_ai and tldr["source_id"] != tldr_ai["source_id"] and tldr["sender_address"] == tldr_ai["sender_address"], "TLDR editions need distinct identities and the same sender")
    if missing and require_private:
        errors.append(f"evaluation: missing {len(missing)} private fixture files; this checkout does not contain the complete evaluation set")
    if errors:
        raise ContractError("\n".join(errors))
    return len(missing), total


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-private", action="store_true", help="Fail unless all 16 original/normalized email pairs are present.")
    args = parser.parse_args(argv)
    try:
        schema = load_json(ROOT / "schemas/library.schema.json")
        registry = load_json(ROOT / "config/sources.json")
        example = load_json(ROOT / "examples/library.json")
        manifest = load_json(ROOT / "evaluation/manifest.json")
        validate_bundle(registry, schema, "source registry")
        validate_bundle(example, schema, "examples")
        validate_shape(manifest, load_json(ROOT / "schemas/evaluation.schema.json"), "manifest")
        missing, groups = validate_evaluation(ROOT, manifest, registry, args.require_private)
        message_bundle_path = ROOT / "evaluation/private/message-records.json"
        if message_bundle_path.exists():
            message_bundle = load_json(message_bundle_path)
            validate_bundle(message_bundle, schema, "private message bundle")
            message_records = {m["id"]: m for m in message_bundle["messages"]}
            if set(message_records) != {f["id"] for f in manifest["fixtures"]}:
                raise ContractError("private message bundle does not contain the 16 fixture identities")
            for fixture in manifest["fixtures"]:
                record = message_records[fixture["id"]]
                for field in ("source_id", "subject", "sender_address", "sent_at", "raw_path", "raw_sha256", "normalized_path", "normalized_sha256"):
                    if record[field] != fixture[field]:
                        raise ContractError(f"private message bundle disagrees with manifest: {fixture['key']} / {field}")
        elif args.require_private:
            raise ContractError("missing private message-records.json evaluation bundle")
        event = example["events"][0]
        local_start = timestamp(event["starts_at"]).astimezone(ZoneInfo("America/New_York")).isoformat()
        local_end = timestamp(event["ends_at"]).astimezone(ZoneInfo("America/New_York")).isoformat()
        if (local_start, local_end) != ("2026-10-29T06:00:00-04:00", "2026-10-29T07:00:00-04:00"):
            raise ContractError("LangChain example has incorrect New York times")
        print("PASS: library/evaluation schemas, source registry, examples, references, and state invariants")
        print(f"PASS: 16 fixtures / 8 senders / 9 newsletter identities / {groups} exhaustive editorial groups")
        if missing:
            print(f"LIMIT: {missing} private fixture files absent; validated portable contracts and annotations only")
        else:
            print("PASS: all 16 private EML/normalized pairs match checksums, headers, authors, and anchor references")
        print("PASS: LangChain email schedule converts to October 29, 06:00–07:00 EDT")
        print("NOT CHECKED HERE: source access or model quality; use validate_phase2.py for the source-review package")
        return 0
    except (ContractError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

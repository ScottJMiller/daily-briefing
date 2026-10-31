#!/usr/bin/env python3
"""Offline integrity/coverage check of the generated human review package."""

from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from validate_phase1 import ContractError, validate_shape
from briefing_access.review import check_inputs
from briefing_access.storage import PRIVATE, file_sha256, read_json, sha256
from briefing_access.medium import author_feed, select_article
from briefing_access.amendments import load_amendments
from briefing_access.reading_rules import paywall_reason


def validate_package():
    schema = read_json(ROOT / "schemas/source-access.schema.json")
    validate_shape(read_json(ROOT/'config/reading-rules.json'),read_json(ROOT/'schemas/reading-rules.schema.json'),'global reading rules')
    manifest = read_json(ROOT / "evaluation/manifest.json")
    inventory = read_json(PRIVATE / "phase2/inventory.json")
    report = read_json(PRIVATE / "phase2/review-report.json")
    access = read_json(PRIVATE / "phase2/access-results.json")
    copies = read_json(PRIVATE / "phase2/copy-results.json")
    if report.get('reading_rules_sha256') != file_sha256(ROOT/'config/reading-rules.json'):
        raise ContractError('Review report does not match the global reading rules.')
    amendments=load_amendments()
    amendments_path=PRIVATE/'phase2/review-amendments.json'
    if amendments_path.exists() and report.get('amendments_sha256') != file_sha256(amendments_path):
        raise ContractError('Review report does not match the applied human amendments.')
    for name, data, kind in (("inventory",inventory,"inventory"),("review report",report,"review_report"),("access results",access,"access_results"),("publication copies",copies,"access_results")):
        validate_shape(data, {"$ref":"#/$defs/"+kind,"$defs":schema["$defs"]}, name)
    normalized = check_inputs(manifest, inventory, read_json(ROOT / "config/sources.json")["sources"])
    if report["manifest_sha256"] != file_sha256(ROOT/"evaluation/manifest.json") or report["inventory_sha256"] != file_sha256(PRIVATE/"phase2/inventory.json"):
        raise ContractError("Review package does not match the frozen input manifest/inventory hashes.")
    expected = {f["key"]:f for f in manifest["fixtures"]}
    found = {f["fixture_key"]:f for f in report["fixtures"]}
    if set(found) != set(expected):
        raise ContractError("Review documents do not cover exactly the 16 original email fixtures.")
    by_access = {r["id"]:r for r in access["results"]}
    counts = Counter(r["status"] for r in access["results"])
    if dict(counts) != report["unique_url_counts"] or len(access["results"]) != report["unique_url_count"]:
        raise ContractError("Access counts disagree with captured results.")
    if set(by_access) != set(report["access_record_ids"]):
        raise ContractError("Review report and access result identities disagree.")
    captures = access["results"]+copies["results"]
    feeds = {}
    for result in access["results"]:
        rss = result.get("rss")
        if not rss:
            continue
        if result["method"] != "medium_rss":
            raise ContractError("RSS evidence requires the Medium RSS retrieval method.")
        if rss["content_field"] != {"full_text":"content_encoded","excerpt_only":"medium_feed_snippet","title_only":"title_only"}.get(result["status"]):
            raise ContractError("RSS returned field and reading scope disagree.")
        if bool(rss["feed_record_path"]) != bool(rss["feed_record_sha256"]):
            raise ContractError("RSS feed record path/hash must be present together.")
        if not rss["feed_record_path"]:
            if rss["match"] != "unsupported_url" or result["status"] != "title_only":
                raise ContractError("RSS result without a feed must explicitly return only its source title.")
            continue
        path = (ROOT/rss["feed_record_path"]).resolve()
        if not path.is_relative_to(PRIVATE.resolve()) or not path.is_file() or file_sha256(path) != rss["feed_record_sha256"]:
            raise ContractError("RSS lacks intact private feed-access evidence.")
        feed = read_json(path)
        validate_shape(feed, {"$ref":"#/$defs/access", "$defs":schema["$defs"]}, "Medium feed access")
        if feed["original_url"] != rss["feed_url"] or rss["feed_url"] != author_feed(result["direct_url"]) or feed["attempted_at"] != result["attempted_at"] or feed["http_status"] != result["http_status"]:
            raise ContractError("Medium article and feed provenance disagree.")
        if "medium_rss_feed" in feed["flags"]:
            chosen = select_article((ROOT/feed["html_path"]).read_bytes(),result["direct_url"],rss["requested_title"])
            if any(chosen[k] != rss[k] for k in ("match","content_field","item_url")) or chosen["title"] != result["title"]:
                raise ContractError("Medium result disagrees with its captured RSS item.")
            if chosen["text"] and sha256(chosen["text"].encode()) != result["text_sha256"]:
                raise ContractError("Medium extracted text differs from its captured RSS field.")
        elif rss["match"] != "feed_unavailable" or result["status"] != "title_only":
            raise ContractError("An unreadable feed cannot claim an article read.")
        feeds[str(path)] = feed
    captures += list(feeds.values())
    seen=set()
    for result in captures:
        if result in access['results'] and paywall_reason(result['original_url'],result) and result.get('reading_policy',{}).get('summary_scope')!='newsletter_only':
            raise ContractError('A paywalled source lacks its newsletter-only policy.')
        for reference in ('fallback_from','retry_from'):
            if not result.get(reference):continue
            prior=result[reference]
            path=(ROOT/prior['record_path']).resolve()
            if not path.is_relative_to(PRIVATE.resolve()) or not path.is_file() or file_sha256(path)!=prior['record_sha256']:
                raise ContractError('HTTP retry lacks intact prior-attempt evidence.')
            primary=read_json(path)
            validate_shape(primary,{'$ref':'#/$defs/access','$defs':schema['$defs']},'prior HTTP attempt')
            if primary['id']!=result['id'] or primary['original_url']!=result['original_url'] or primary['direct_url']!=result['direct_url'] or result.get('transport')!='curl_cffi_chrome':
                raise ContractError('Retry and prior attempt have inconsistent provenance.')
            if reference=='fallback_from' and (primary.get('transport')!='requests' or primary['status']!='fetch_failed' or primary.get('fallback_from')):
                raise ContractError('Automatic fallback must follow an ordinary requests failure.')
            if prior['record_sha256'] not in seen:
                seen.add(prior['record_sha256']);captures.append(primary)
    for result in captures:
        for kind in ("html","text"):
            path, digest = result[kind+"_path"], result[kind+"_sha256"]
            if bool(path) != bool(digest):
                raise ContractError("Snapshot path/hash must be present together.")
            if path:
                actual = (ROOT/path).resolve()
                if not actual.is_relative_to(PRIVATE.resolve()) or not actual.is_file() or file_sha256(actual) != digest:
                    raise ContractError("Missing, out-of-directory, or modified source snapshot.")
        if result["status"]=="pending" and result["attempted_at"] is not None:
            raise ContractError("Unattempted/deferred access cannot claim a request timestamp.")
        human=result.get('human_review')
        if human:
            source=(ROOT/human['notes_path']).resolve()
            if not source.is_relative_to(PRIVATE.resolve()) or file_sha256(source)!=human['notes_sha256'] or human['notes_sha256']!=amendments.get('notes',{}).get(human['notes_path']):
                raise ContractError('Human completeness decision lacks intact note provenance.')
        evidence=result.get("destination_evidence")
        if evidence:
            source=(ROOT/evidence["source_path"]).resolve()
            if not source.is_relative_to(PRIVATE.resolve()) or not source.is_file() or file_sha256(source)!=evidence["source_sha256"]:
                raise ContractError("Alternate destination lacks intact private source/hash evidence.")
            if evidence["basis"]=="plain_text_mime" and evidence["record_id"] not in {f["id"] for f in manifest["fixtures"]}:
                raise ContractError("Plain-text destination evidence does not identify a fixture message.")
            if evidence["basis"]=="published_copy" and evidence["record_id"] not in {c["id"] for c in copies["results"]}:
                raise ContractError("Published-copy destination evidence does not identify a captured copy.")
    exhaustive = 0
    for key, fixture in expected.items():
        review = found[key]
        if review["fixture_id"] != fixture["id"] or review["raw_sha256"] != fixture["raw_sha256"] or review["normalized_sha256"] != fixture["normalized_sha256"]:
            raise ContractError("Review provenance disagrees with original fixture: "+key)
        if review["item_count"] != len(review["items"]):
            raise ContractError("Item counts disagree: "+key)
        if not (ROOT/review["review_path"]).is_file() or not (ROOT/review["notes_path"]).is_file():
            raise ContractError("Review document/correction sidecar is missing: "+key)
        groups = {frozenset(i["anchor_ids"]):i for i in review["items"]}
        for group in fixture["article_groups"]:
            actual = groups.get(frozenset(group["anchor_ids"]))
            if not actual or actual["kind"]!="article" or actual["origin"]!="phase1_reference":
                raise ContractError("An annotated editorial group was omitted or silently regrouped: "+key)
            if fixture["annotation_scope"]=="exhaustive_editorial_links":
                exhaustive += 1
        for item in review["items"]:
            for aid in item.get('related_access_ids',[]):
                if aid not in by_access:
                    raise ContractError('Reviewed supporting page lacks captured access evidence.')
            if item.get('preferred_access_id') and item['preferred_access_id'] not in item['access_ids']+item.get('related_access_ids',[]):
                raise ContractError('Preferred source is not linked to this reviewed item.')
            policy_sources=[by_access[aid] for aid in ([item['preferred_access_id']] if item.get('preferred_access_id') else item['access_ids'])]
            if policy_sources and all(r.get('reading_policy',{}).get('summary_scope')=='newsletter_only' for r in policy_sources):
                if item.get('summary_scope')!='newsletter_only' or item.get('editorial_action')!='include':
                    raise ContractError('A paywall must not discard the newsletter story.')
            if item["kind"] == "embedded":
                if item["access_ids"] or item["statuses"]:
                    raise ContractError("An embedded prompt must not claim external source reading.")
            else:
                if len(item["access_ids"]) != len(item["anchor_ids"]) or len(item["statuses"]) != len(item["access_ids"]):
                    raise ContractError("Each item anchor needs explicit access accounting.")
                for aid, status in zip(item["access_ids"],item["statuses"]):
                    if aid not in by_access or by_access[aid]["status"] != status:
                        raise ContractError("An item references missing or inconsistent access evidence.")
        body = (ROOT/review["review_path"]).read_text()
        for link in normalized[key]["links"]:
            if f"| {link['anchor_id']} |" not in body:
                raise ContractError("The complete link inventory omitted an anchor: "+key)
        for item in review["items"]:
            if f'id="item-{item["item_id"]}"' not in body:
                raise ContractError("Review item navigation anchor missing: "+key)
    if exhaustive != 59:
        raise ContractError("Expected 59 exhaustive editorial groups.")
    artifact_index=PRIVATE/'source-artifacts/index.json'
    if artifact_index.exists():
        for artifact in read_json(artifact_index)['records']:
            path=(ROOT/artifact['path']).resolve()
            if not path.is_relative_to(PRIVATE.resolve()) or file_sha256(path)!=artifact['sha256'] or not set(artifact['access_ids'])<=set(by_access):
                raise ContractError('Combined event/paper artifact lacks intact captured evidence.')
            if artifact['kind']=='paper':
                sources=[by_access[aid] for aid in artifact['access_ids']]
                if not any(r.get('content_scope')=='abstract' and r['text_path'] for r in sources) or not any(link['relation']=='pdf' for r in sources for link in r.get('related_links',[])):
                    raise ContractError('A paper artifact must retain its abstract and PDF link.')
    print("PASS: source-access schemas, immutable inputs, capture hashes, and 16 human-readable review documents")
    print("PASS: all 59 exhaustive editorial groups and every original link have review/outcome accounting")
    print("Access outcomes by unique URL: "+", ".join(f"{k}={v}" for k,v in sorted(counts.items())))
    print("PHASE-2 REFERENCE STATUS: "+report['human_review_status']+"; Phase-3 comparison status is tracked separately")


def main():
    try:
        validate_package()
        return 0
    except (ContractError, OSError, ValueError, KeyError, TypeError) as exc:
        print("FAIL: "+str(exc),file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())

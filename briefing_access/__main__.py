"""Phase-2 source-access commands; the full briefing CLI is a later phase."""

import argparse

from .storage import ROOT, read_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    mailbox = commands.add_parser("check-mailbox", help="Read a stable mbox snapshot and locate the 16 fixture messages by identity.")
    mailbox.add_argument("--mailbox", required=True, help="Thunderbird mbox path; opened read-only.")
    review = commands.add_parser("review", help="Generate the 16 source/link review documents and combined index.")
    review.add_argument("--fetch", action="store_true", help="Make bounded GET-only requests; otherwise render from existing cache only.")
    review.add_argument("--refresh", action="store_true", help="Retry cached outcomes; immutable content snapshots are preserved.")
    review.add_argument("--workers", type=int, default=4, choices=range(1,9))
    review.add_argument("--max-links", type=int, default=0, help="Optional retrieval limit for a diagnostic run; remaining work stays pending.")
    review.add_argument("--medium-only", action="store_true", help="Fetch only Medium RSS items; reuse other sources and published copies from cache.")
    review.add_argument("--corrections-only", action="store_true", help="Fetch new reviewed sources and explicitly retry the links named in review amendments.")
    review.add_argument("--policy-only", action="store_true", help="Update policy labels and render reports without fetching or re-extracting captured text.")
    commands.add_parser("medium-login", help="Open ordinary Chrome for manual sign-in using the dedicated Medium profile.")
    medium = commands.add_parser("medium-check", help="Capture a Medium article through the dedicated signed-in profile; no clicks or submissions.")
    medium.add_argument("--url", action="append", default=[], help="Medium article URL; repeat to verify multiple pages.")
    medium.add_argument("--all-fixtures", action="store_true", help="Read the 30 Medium article cards in the fixed evaluation set.")
    medium.add_argument("--headed", action="store_true", help="Show the reading browser; sign-in itself uses medium-login.")
    args = parser.parse_args()
    if args.command == "check-mailbox":
        from .mail import inspect_mailbox
        report = inspect_mailbox(args.mailbox, read_json(ROOT/"evaluation/manifest.json"), read_json(ROOT/"config/sources.json")["sources"])
        print(f"Read-only mailbox check: {len(report['found'])}/16 identities located; {len(report['missing_ids'])} missing.")
        return 0 if not report["missing_ids"] else 1
    if args.command == "medium-login":
        from .browser import login
        login()
        return 0
    if args.command == "medium-check":
        import re
        from urllib.parse import urlsplit
        from playwright.sync_api import sync_playwright
        from .browser import launch_context
        from .fetch import Reader
        from .storage import PRIVATE,utcnow,write_json
        from .urls import direct_destination,medium_url
        urls=list(args.url)
        if args.all_fixtures:
            manifest=read_json(ROOT/"evaluation/manifest.json")
            for fixture in manifest["fixtures"]:
                if fixture["sender_address"]!="noreply@medium.com":
                    continue
                normalized=read_json(ROOT/fixture["normalized_path"])
                links={l["anchor_id"]:l["url"] for l in normalized["links"]}
                urls.extend(links[g["anchor_ids"][0]] for g in fixture["article_groups"])
        if not urls:
            parser.error("medium-check requires --url or --all-fixtures")
        if any(not medium_url(url) or not re.search(r"(?:-[a-f0-9]{12}|/p/[a-f0-9]{12})/?$",urlsplit(url).path) for url in urls):
            parser.error("medium-check accepts Medium article URLs only")
        reader=Reader()
        try:
            with sync_playwright() as playwright:
                context=launch_context(playwright,headed=args.headed)
                try:
                    for url in dict.fromkeys(urls):
                        result=reader.browser_fetch(url,context)
                        print(f"Medium capture: {result['status']}; {result['word_count']} extracted words; human completeness check required.")
                        blocked="site_security_block" in result["flags"]
                        write_json(PRIVATE/"phase2/medium-access.json",{
                            "checked_at":utcnow(),"status":"blocked_by_site_security" if blocked else "article_capture_"+result["status"],
                            "authentication_verified":False,"membership_access_verified":False,
                            "evidence_source":"dedicated_browser_article_capture","access_record_id":result["id"],
                            "message":result["reason"],
                            "note":"This records article access evidence, not account/membership inspection. Confirm actual member-only completeness during human review.",
                        })
                        if blocked:
                            print("Stopped the batch after a site-security block; remaining articles are deferred.")
                            break
                finally:
                    context.close()
        except Exception as exc:
            print("Medium browser unavailable (close the dedicated login window before checking): "+type(exc).__name__)
            return 1
        return 0
    if args.max_links<0:
        parser.error("--max-links must be nonnegative")
    from .review import build_review
    if args.medium_only and args.corrections_only:
        parser.error("--medium-only and --corrections-only cannot be combined")
    if args.policy_only and (args.fetch or args.refresh):
        parser.error('--policy-only cannot be combined with --fetch or --refresh')
    report = build_review(fetch=args.fetch,workers=args.workers,force=args.refresh,max_links=args.max_links,medium_only=args.medium_only,corrections_only=args.corrections_only,policy_only=args.policy_only)
    print("Review package: evaluation/private/review/index.md")
    print(f"{len(report['fixtures'])} email reviews; {report['unique_url_count']} unique URLs; human review: {report['human_review_status']}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

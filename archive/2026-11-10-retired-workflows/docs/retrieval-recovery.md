# Retrieval recovery

The November 3 [audit](retrieval-errors-2026-11-03.md) identified four source-access
failures and two local pipeline defects. The shared reader now handles their causes
separately. Normal source-quality, Medium RSS, known-paywall and arXiv rules remain.

## Automatic reads

All senders use `requests` first. Eligible transport/HTTP failures and empty HTTP
200 extractions can receive one `curl_cffi` Chrome-impersonation attempt. A different
HTTP client does not execute JavaScript. Explicit human challenges and Proton Drive
shared-file viewers are classified without repetitive transport retries.

A public rendered fallback is enabled only for Nature `/articles/` pages and the
TK landing page. It can use a destination actually observed in earlier redirects,
even if the next HTTP client fails at the newsletter's tracking wrapper. Prior
attempt records, hashes and redirect evidence are preserved. It does not guess an
opaque tracking target.

Each render starts fresh headless Chrome, without a persistent login profile. It
permits GET/HEAD public requests, validates navigation and DNS boundaries, limits
top-level navigation to the selected public page (plus Nature's identity transit),
and blocks forms/POSTs, account actions, downloads, PDF links, media, fonts,
service workers and WebSockets. Dialogs/popups are dismissed. A challenge or login
page is not accepted as article text. There is no interactive challenge completion.

Bounds: nine document navigations, 512 permitted network requests, up to 29 seconds
in the production reader, 4 MiB source/rendered HTML, and a 16 MiB supporting-resource
budget. Oversized resources are discarded; optional resources may be stopped at a
limit without discarding already readable public prose. The extractor still checks
the resulting text, article structure and gates. TK is a limited public-description
excerpt, not access to the writing app's private account content.

Source HTML, text, earlier HTTP attempts and browser metrics are retained privately.
Cached captures are upgraded with current diagnostics and newly supported recovery;
an already attempted terminal browser failure is not rendered repeatedly from cache.
The shared request limit/cooldown rules still bound explicit fresh attempts.

## Outcomes and retries

Every saved capture has `access_outcome`: cause, retryability, next action and policy
version. Causes distinguish network/server/rate-limit errors, missing pages, redirect
loops, JavaScript shells, human challenges, shared files, unsupported formats, gates,
unsafe targets and capture limits. Empty historical event URLs are labeled no-link
newsletter evidence, rather than a failed web request.

Transient network, HTTP 429 and server failures retain the three-cycle/24-hour
automatic retry policy. Each reading task has its own retry state. An email with
both a held task and a transient failure can still retry the latter; the held task
is skipped. Explicit `briefing run --retry` bypasses automatic holds, while the model
client continues to protect unknown charged requests from duplicate delivery.

A challenge, unsupported shared file or permanent missing source completes once
honest newsletter-only notes are saved. Its reading depth/access status stays
limited; completing the task never means the full article was read. These limits
appear in the run report's `retrieval.limitations` and the reading index. Medium
title-only RSS and video-description limits retain their accepted scope.

Local schema/privacy/policy failures remain unfinished, with a review hold and
specific next action. They do not repeatedly spend network retry cycles. Run reports
include held mail; `briefing status` exposes retry holds. Fix the issue or supply a
source, then explicitly retry. Source-task errors are reported once per item.

## Supply a local source

Use an existing article's full ID or unambiguous eight-character prefix:

```bash
.venv/bin/briefing import-source <article-id> --file /path/to/source.pdf
.venv/bin/briefing import-source <article-id> --file /path/to/source.txt --scope full_text
```

Default scope is `excerpt`. Choose `--scope full_text` explicitly only when the file
represents the complete intended source. UTF-8 TXT/Markdown and PDFs are supported.
The import copies the original into private project storage, extracts bounded text,
records both hashes, resets affected task holds and queues those tasks. It does not
fetch a URL, invoke Luna, generate an edition or change audio. The next reading run
uses the supplied evidence, including when `--retry` is selected. Original article
notes remain valid until the new notes are accepted. A portable library export
includes both the supplied file and extracted text with relative asset paths.

Limits: 16 MiB input and 1 MiB extracted UTF-8 text. PDFs require Poppler's
`pdftotext`; full-text PDF imports also require `pdfinfo` to verify at most 200 pages.
PDF text extraction stops at page 200, with a 20-second CPU/runtime bound, 512 MiB
address-space limit and 1 MiB output-file limit. No OCR, password guessing, browser
share decryption or automatic document download is performed. Supply extracted text
when those tools cannot read an authorized document.

This is the recovery path for the Proton manifesto if its underlying text is wanted.
Keeping its newsletter summary and saved link is also a completed scoped outcome.

## Maintenance checks

```bash
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/check_retrieval_repairs.py
```

The live check uses isolated private storage and no paid model calls. Add `--case tk`
or `--case nature` to bound it to one site. The separate
`scripts/repair_retrieval_work.py` previews only unfinished messages from the audited
run; `--apply` performs their bounded reading/inventory retries under the $12 ledger.
It backs up the database and records a private repair report, while preserving all
published editions and audio. It does not scan new mail or rerun an entire day.

The applied repair completed all six audited messages for **$0.013320875** in Luna
usage. Its private report is
`data/briefing/repairs/3e626bb1-4101-406d-a45d-44002ca9fa18/report.json`.
The complete offline suite passed 256 tests; targeted regressions additionally
cover verified original-email paths in destination evidence. Earlier-phase source
validators and the frozen Phase-3 baseline check passed. Original published run
reports retain their historical partial status; repaired library work is available
to subsequent briefings.

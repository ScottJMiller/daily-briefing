# Phase 2 — Source access and human link review

**Phase 2 is complete and explicitly accepted as of October 30, 2026.** User corrections and Medium RSS results are accepted. The AI Report will use [email-first, selective-link reading](editorial-policy.md#the-ai-report-email-first-selective-links). Existing captures are retained; this decision needs no new extraction or fetch. The subsequent cloud/local evaluation is documented in [Phase-3 results](phase3-results.md); its model outputs are separate from this accepted source package. Earlier browser/cookie security blocks remain historical diagnostics; authentication is not required for the RSS workflow.

## Start reviewing

Open [the combined review index](../evaluation/private/review/index.md). It links to one document per sampled email, 16 total. Each document provides:

- A quick item index and links to its original EML, unchanged phase-1 normalized JSON, and a separate correction-notes file.
- Provisional email titles/authors, source anchor IDs, original context, explicit article/event/embedded-item labels, and inventory provenance.
- Clickable original, decoded/direct, and last-reached URLs. Opaque tracking wrappers are clearly distinguished from confirmed article destinations.
- Redirect evidence, actual access outcomes, captured page metadata, short destination excerpts, source snapshot links, and completeness/title-mismatch checks.
- The HTTP client used, with a hashed copy of the earlier `requests` failure whenever a `curl_cffi` fallback was used.
- Explicit destination evidence from plain-text MIME alternatives where a unique exact normalized link label matches. The original HTML tracking URL remains visible; alternate formats can intentionally link to an archive/copy rather than the identical primary publisher.
- Every original link, including exclusions and unclassified links, plus the complete extracted email text in expandable sections.

The original inventory contained 226 provisional items and 271 newsletter URLs. After the reviewed story merges and source additions, it contains 224 items (six embedded techniques/prompts) and accounts for 274 source URLs, including two reviewed supporting pages. All 59 exhaustive phase-1 editorial groups are included. The additional selections were made by agent inspection of the source emails and are stored as explicit evaluation annotations. This is **not** an independent benchmark of automatic editorial discovery or a resurrection of publication-specific HTML parsers. Phase 3 will implement model-driven editorial selection for new messages.

The index highlights low-overlap destination titles and grouped links that may actually be different supporting sources. These are review prompts, not automatic proof that a link is wrong. Reference annotations can themselves need correction; preserve the original fixture/manifest and record a reviewed amendment rather than silently changing the baseline. The decoded plain-text MIME alternative is included in each review when available, so you can inspect where alternate destinations came from.

Put corrections in `evaluation/private/review-notes/<fixture-key>.md`, referring to an item ID or `L` anchor. These files are created only if absent and are never regenerated. You can also report corrections in chat. A working URL from your ordinary browser can be recorded there when a tracker/publisher blocks the reader. The reader follows literal links and redirects; it does not guess destinations from headlines or solve interactive challenges.

## Installed components and commands

Use the project virtual environment from the project root:

```bash
.venv/bin/python -m pip install -r requirements-phase2.txt

# Offline: regenerate Markdown from the current inventory and existing cache.
.venv/bin/python -m briefing_access review

# Follow eligible source links with bounded GET-only requests, then regenerate.
.venv/bin/python -m briefing_access review --fetch --workers 4

# Explicitly retry cached outcomes when an access problem has been addressed.
.venv/bin/python -m briefing_access review --fetch --refresh --workers 4

# Optional diagnostic pass capped at five primary source URLs.
# Explicitly email-linked publication copies may also be checked for evidence.
.venv/bin/python -m briefing_access review --fetch --max-links 5

# Verify that the sampled identities can still be located in live Thunderbird mail.
.venv/bin/python -m briefing_access check-mailbox \
  --mailbox "$HOME/.thunderbird/pwbp4k35.default-esr/ImapMail/imap.gmail.com/Daily Briefing"
```

These are phase-2 source-access commands. They do not generate summaries, call model APIs, fetch Gmail/IMAP, register for events, write calendar entries, or install a scheduled job. The full `briefing` application remains phase-4 work.

HTTP retrieval uses ordinary `requests` first. A failed fetch caused by HTTP 403/429/5xx, a detected site-security challenge, or a request-library network error gets one fresh attempt using `curl_cffi` with `impersonate="chrome"`. The fallback uses Chrome-like protocol characteristics and headers, without launching a browser or executing JavaScript. Both attempts validate each redirect and enforce the same per-attempt limits (nine requests, four MiB of decoded response content, and a bounded retrieval deadline). Login/paywall outcomes, 404 responses, unsupported formats, and read-boundary failures do not trigger it. This is a transport retry, not proof of complete article access.

Each fallback retains a content-addressed primary-attempt JSON record under `phase2/access/attempts/`, including its original HTML/text snapshot references. The final result records `transport` and a hashed `fallback_from` reference; the review links to both. Failed caches created before this fallback was available are eligible for an upgrade on the next `--fetch`. Once the fallback has been tried, cached outcomes are reused unless `--refresh` is requested. A full refresh can change earlier successful results because sites and network conditions change; the evaluation rerun retains the preceding report package under `phase2/runs/` for comparison.

Private `phase2/inventory.json` is an input asset for the fixed evaluation set and must remain available with the private original emails. It is hash-bound to those originals. It is intentionally not a production parser/configuration. On a checkout without private input assets, obtain the user's local evaluation data rather than fabricate it. Regeneration has no dependency on temporary one-off capture/annotation scripts.

## Medium author RSS workflow

For a link such as `https://medium.com/@nsaqibsaleem/opencode-2-0-turned-your-coding-agent-into-a-daemon-4663135862c4`, fetch `https://medium.com/feed/@nsaqibsaleem` instead of the article web page. No cookies or browser profile are used.

1. Match the separate email headline against the RSS item title. Generic MIME extraction now retains an anchor's heading separately from its subtitle. Normalize typography/case/spacing; an explicitly ellipsized headline can match a unique title prefix. A known post ID must also agree. Do not use fuzzy similarity or choose a different article with the same title.
2. If no title matches, return only the original email headline (`title_only`). Current author feeds have limited history; absence does not establish that the article never existed. Ambiguous matches also return only the title.
3. If the matched item supplies nonempty `content:encoded`, return that HTML as readable text and label it `full_text`, as requested. Preserve paragraphs, code, and tables without generic article-extraction heuristics. This field-based scope applies even to short posts; it does not independently establish paid web-page completeness.
4. Otherwise return only the contents of that item's `p.medium-feed-snippet` from its description as `excerpt_only`.
5. If neither field supplies text, return only the title. An unavailable/malformed feed also returns the source title, with a distinct `feed_unavailable` diagnostic and the underlying access failure; it is never reported as a searched-but-absent article.

Each author feed is fetched once per reader/run, including concurrent force-refresh operations. Across runs, caches are reused unless refreshed. Feed retrieval uses the same bounded requests/curl_cffi transport; XML is parsed with DTD/entity expansion disabled. Author handles must be explicit in `medium.com/@handle/<article>` URLs. Unsupported publication/custom-domain URLs return only the available source title instead of guessing a user handle. For a URL-only API call without an email headline, an exact post ID can locate the entry.

RSS article records use `method: medium_rss`. Their `rss` object records the requested headline, feed URL, match basis, selected field, item link, and a hashed immutable feed-access record. That feed record points to a hashed `.xml.txt` snapshot and any primary/fallback HTTP evidence. The article's captured text contains only the selected article body, snippet, or title. The last reached URL is the **feed**; the RSS item's article URL is shown separately and is not represented as a fetched web page.

```bash
# Refresh just the 30 Medium cards, preserving other source captures.
.venv/bin/python -m briefing_access review --fetch --refresh --medium-only --workers 4

# Offline regeneration uses the current RSS captures ahead of old browser/HTTP data.
.venv/bin/python -m briefing_access review
```

The October 30 evaluation found **five content:encoded bodies, eight snippets, and 17 title-only results**, across 26 author feeds. Of the title-only results, 16 had no matching title in the current feed; one author feed returned HTTP 404. The example OpenCode article was not present in the current author feed, so its output is only its email headline.

The former `medium-login` and `medium-check` commands remain optional manual diagnostics. Their profile and the earlier cookie test are not consulted by RSS retrieval, and successful browser captures do not override the selected RSS policy. Membership/access verification is no longer a phase-2 acceptance requirement for this workflow.

## Access outcomes and current limitations

Current reviewed run (October 30, 2026), by 274 unique source URLs:

| Outcome | Count | Interpretation |
| --- | ---: | --- |
| `full_text` | 215 | Complete captured source text, including short posts, model cards, releases, abstract pages, explicitly reviewed small tools, and the five accepted RSS encoded bodies. Scope is shown separately. |
| `excerpt_only` | 31 | Description/landing-page excerpts, including eight accepted Medium snippets. |
| `fetch_failed` | 2 | The cached Bloomberg page (HTTP 403) and a separate SEC filing exceeding its ordinary capture budget. Paywall stories remain eligible for newsletter-only summaries. |
| `login_required` | 3 | A reading gate or authorization requirement was observed. |
| `title_only` | 23 | The 17 accepted Medium title-only results plus six identified videos without a usable captured description. |

The October 29 requests-only baseline had 81 full-text captures, 60 excerpts, and 97 failures. After adding the `curl_cffi` fallback and rerunning the same sample, 79 failed URLs became full-text captures and seven became excerpts. No other access-status changes occurred. In that run, the 241 attempted original URLs ended with 193 `requests` results and 48 `curl_cffi_chrome` results; the then-deferred 30 Medium URLs were excluded from those client counts. The October 30 RSS run replaces those deferrals with the outcomes above and leaves other source captures unchanged. There are now zero unresolved tracking wrappers. Known destinations and complete article reads remain separate findings.

Seventy-five source URLs use destinations literally supplied in plain-text MIME parts. All six explicitly linked published copies are now readable: the fallback recovered both AI Report copies, supplying 40 additional exact-label destination mappings. This lets ordinary `requests` retrieve many articles directly without revisiting their original trackers. Both AI Report emails now have content for every selected source URL: 47 full-text captures and six excerpts across the two emails. Copy captures are supplementary evidence and are not included in the 271-original-URL totals.

The specific Meta Muse Spark example resolves through its source-supplied published-copy destination to `https://huggingface.co/blog/meta-muse-spark-open`, with HTTP 200 and 4,319 extracted words in this run. It still needs human completeness review. The preserved before/after reports and machine-readable comparison are in [the October 29 rerun archive](../evaluation/private/phase2/runs/curl-fallback-20261029T213305Z/comparison.json). All 16 separate correction-note files retained their original hashes. None of these results verifies Medium authentication or starts model comparison.

For ordinary web pages, HTTP status, content structure, paywall/security markers, and title-overlap checks are heuristics. They can need correction, especially for unusual layouts, quoted gate messages, videos, papers/abstracts, and dynamically rendered material. PDF and other binary content are not parsed by this HTML/text reader and get explicit unsupported-content outcomes. No unsupported content is called a completed full-text read.

## Read-only and reproducibility boundaries

- The live mailbox is opened `rb`. A temporary stable whole-mailbox copy is made without taking a Thunderbird lock; inode/size/mtime checks detect concurrent synchronization/compaction. It is removed after only the selected 16 message snapshots are retained. `.msf` is never edited or used as message content.
- Messages are matched by persistent Message-ID-derived identities, not offsets. Generic MIME decoding handles HTML/plain alternatives. Missing-ID decoding has a content-based fallback independent of mutable Thunderbird status headers. Shared-sender edition identification can remain unknown instead of guessing.
- Newsletter bodies are untrusted text. Prompts/commands remain fenced source content. No HTML script from an email is executed.
- Retrieval uses HTTP GET only, bounded size/time/redirects, and validates every destination. Account-changing URLs, non-HTTP schemes, credential-bearing URLs, local/private addresses, and unexpected ports are rejected. Explicit HTML redirect links/meta refresh can be followed; their scripts are never evaluated by the HTTP reader.
- Medium uses author RSS by default. The retained optional authenticated browser diagnostic is limited to Medium articles, does not click or submit forms, blocks non-GET/HEAD requests and service workers, and does not accept downloads. Manual login is a separate user interaction.
- Known tracking parameters are removed conservatively. Signed/access/unknown query parameters and fragments are retained. Opaque encrypted tracking tokens are not decoded by guesswork.
- Plain-text companion links are matched only by a unique exact normalized label. Ambiguous labels are not automatically mapped. An explicitly linked published copy can supply the same kind of literal link evidence if accessible; no headline-to-URL guessing is performed. Source paths, message/capture IDs, hashes, and locators identify the evidence.
- Captured HTML is stored as `.html.txt` so inspecting it as a local text file does not automatically render active scripts. Content-addressed text/HTML snapshots have SHA-256 hashes. Original phase-1 fixtures are unchanged.
- Raw originals, personalized links, review artifacts, profile data, and user notes remain private/git-ignored. Review notes are independent of regenerated outputs.
- The user accepted the reviewed evidence on October 30, 2026. A versioned comparison bundle will freeze its files/hashes before the first Phase-3 model run; that technical preparation has not occurred yet. Historical generated reports and notes keep their earlier review labels. Retrieval evidence and model-quality evaluation are separate.

## Applied human review notes

[The detailed corrections report](../evaluation/private/phase2/corrections-applied.md) maps requests to their implementation. Medium's existing 30 results are accepted and unchanged. `phase2/review-amendments.json` records original note hashes, per-source completeness decisions, explicit curl retries, supporting sources, and inventory edits; it is bound to the current inventory hash. Original emails, original normalized fixtures, the public manifest, and user note files are unchanged. Before/after inventories and reports are archived privately.

```bash
# Read/re-extract saved captures, apply recorded review decisions, regenerate artifacts.
.venv/bin/python -m briefing_access review

# Fetch newly reviewed sources and execute outstanding explicit curl retries only.
.venv/bin/python -m briefing_access review --fetch --corrections-only

# Explicitly repeat those reviewed curl retries.
.venv/bin/python -m briefing_access review --fetch --corrections-only --refresh
```

The explicit reviewer-requested retry path can use curl even after HTTP 200 when article content was missing or incomplete. It preserves the preceding attempt as a hashed `retry_from` record. The bounded capture allowance for these targeted retries is 12 MiB, sufficient for Liquid AI's approximately 8.3 MiB HTML; ordinary reads remain at 4 MiB. Completed retries are reused unless explicitly refreshed. Items marked `retry_policy: do_not_retry` are excluded even from ordinary full fetch runs.

Source-format extraction reads complete short posts, Hugging Face model cards, GitHub release bodies, paper abstracts, video metadata/descriptions, and primary blog sections. Explicit completeness overrides are restricted to captured text and record the user's note/hash, original machine status, and rationale. The reviewed primary thread stops at its supplied final sentence. Existing content-addressed snapshots remain available; extraction upgrades do not overwrite their bytes.

[Event and paper artifacts](../evaluation/private/source-artifacts/index.md) combine captured details with email context and retain evidence links/hashes. Stable artifact IDs group repeated discoveries. The current set contains ten event documents and four abstract/PDF documents. Registration/replay links are retained without submissions or calendar writes; paper PDFs are linked without claiming a PDF read.

## Global policy clarification

[config/reading-rules.json](../config/reading-rules.json) is shared across senders. Reuters, WSJ, Bloomberg, and their subdomains are not fetched for article text. Other observed reading gates are not retried, including through the explicit curl retry path or --refresh. If a tracking redirect reveals a known paywall host, stop before requesting that publisher. Keep the email's story eligible with `summary_scope: newsletter_only`; do not equate an inaccessible article with an unwanted story. The two previously omitted TLDR paywall stories are restored under this rule. Advertisements designated omit remain omitted.

The requests/curl_cffi fallback remains global, including Medium feeds. The arXiv abstract-and-PDF rule is also global and already satisfied by the four current paper artifacts. These directives do not require revisiting extraction.

```bash
# Regenerate only policy metadata and document views; no network or extraction.
.venv/bin/python -m briefing_access review --policy-only
```

The policy-only clarification preserved all 274 capture outcomes, text/HTML hashes, and attempt timestamps. It annotated four newsletter stories for email-only summaries and made zero network requests. Actual summaries are still phase-3 work. Global policy supersedes the earlier paywall-omission interpretation recorded in the historical corrections report.

## Validation

```bash
.venv/bin/python scripts/validate_phase1.py --require-private
.venv/bin/python scripts/validate_phase2.py
.venv/bin/python -m unittest discover -s tests
```

The phase-2 validator checks schema-conforming inventory/access/review artifacts, original hashes, captured hashes (including primary-attempt evidence for fallbacks and RSS feed/item provenance), all 16 review documents/notes, all 59 exhaustive editorial groups, complete original-link inventories, and consistent access IDs/statuses. Both validators run offline and do not change source data. Tests exercise MIME/identity/edition handling, unstable snapshot rejection, both clients' redirect and read boundaries, fallback/cache behavior, access-depth honesty, cache/snapshot integrity, and note preservation. They do not prove universal site access or replace the human review.

Relevant implementation references: [curl_cffi requests compatibility and browser impersonation](https://curl-cffi.readthedocs.io/en/latest/quick_start.html), [Playwright persistent contexts](https://playwright.dev/python/docs/api/class-browsertype#browser-type-launch-persistent-context), [Trafilatura extraction](https://trafilatura.readthedocs.io/en/latest/corefunctions.html).

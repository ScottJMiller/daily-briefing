# Retrieval investigation — November 3, 2026

Run: `0bdc8558-96ac-4105-9bdb-0927cbabe5a6`. The original audit and mitigation
strategy are below. The subsequent repairs are implemented; see the
[operating guide](retrieval-recovery.md) and implementation notes at the end.
Some failures were retries of emails from October 31–November 2, rather than new
November 3 arrivals.

## What failed

The seven reported error lines represent **six distinct problems**: four source
retrieval failures and two local pipeline failures. The privacy failure appears
twice, once against the item and once against its parent email.

| Case | Category and evidence | Recommended handling |
| --- | --- | --- |
| TabPFN / Nature | Redirect loop through Nature's identity-cookie service. The normal reader stopped at HTTP 302. A fresh, unauthenticated Chrome probe loaded the public article; the existing extractor recovered 12,415 words, starting with the abstract. | Bounded rendered-page fallback for this public article host. Extract article/abstract content, retain the rendered snapshot, and preserve the normal evidence checks. No PDF reading or paywall bypass is implied. |
| TK writing app | HTTP 200 JavaScript shell, without readable product text. A fresh browser probe exposed the public landing page; extraction recovered a 403-word excerpt. | Rendered-page fallback, labeled as a public product-description excerpt. The app's private/account content was not read. |
| Reddit video-generation prompt | HTTP 200 shell with essentially no text. The browser probe displayed “Prove your humanity,” rather than the post. The current challenge-marker list misses that wording. | Recognize and report a human-verification block. Keep scoped newsletter/title notes and the saved link; allow manual supplied text. Do not repeatedly fetch the same challenge or automate its completion. |
| Proton CTO manifesto | HTTP 200 JavaScript shell. Rendering opened a Proton Drive viewer titled as a PDF but did not yield the PDF's contents. | Newsletter-only fallback now. A manually imported local PDF is the simplest recovery. Automated share/download/PDF reading would be a separate document-reading capability, with its own provenance and access boundaries. |
| Agents communicating across runtimes | Source retrieval succeeded with full text. Code examples containing placeholder URLs such as `https://<relay>/phone/` escape the URL mapper but trigger the final privacy guard. No Luna request is sent for that failed task. | Fix placeholder URL sanitization and add regression cases; retain the final privacy guard. Reuse the captured source, then retry the reading task. |
| “Turn data into decisions that matter” | Commercial Georgetown degree-program promotion. Both model attempts recognized it as promotional, but the exhaustive-editorial validator demands a read task for every article-shaped item. There were no required editorial article links in this email. | Represent commercial promotions explicitly and restrict exhaustive reading to editorial items. Retain useful webinars/events as eligible event records. Retry inventory after the policy/schema fix; do not force an advertisement fetch to satisfy validation. |

## Why curl_cffi did not resolve these cases

The shared reader already makes `curl_cffi` available across senders. Automatic
fallback currently covers selected HTTP errors and transport/security flags, but
not successful HTTP 200 responses with empty JavaScript shells. Redirect loops
are classified as read-boundary failures and also bypass the fallback. Changing
the HTTP transport alone would not execute JavaScript, extract a shared PDF, or
fix either local validation problem.

## Outcomes that should not be treated as retrieval errors

The run's items reference 61 distinct saved access records: 41 full-text, 11
excerpt-only, four fetch-failed, four title-only, and one pending record. These
are saved evidence records, including reused captures, not 61 fresh requests.
The final recorded transports are 47 requests and 14 curl_cffi.

Three title-only outcomes are the accepted Medium RSS behavior when an article
is absent from its author's current feed. The fourth is a YouTube title whose
description/transcript was unavailable; video playback was not read. These
limits should remain explicit rather than be counted as broken full-text reads.

The pending record belongs to VapiCon, an embedded newsletter event created on
November 2. It contains an empty URL and no attempt timestamp. It is a retained
historical empty-event-URL artifact, not another failed November 3 web request.
It should be labeled as newsletter-only/no link in diagnostics; the existing
empty-event-URL fix should prevent new instances.

Known paywalls remain newsletter-only by policy. Medium author RSS and arXiv
abstract-plus-PDF-link behavior remain unchanged.

## Mitigation order

1. Fix the placeholder-URL mapper and commercial-promotion policy conflict.
   These are deterministic local defects; repeated fetching or more model
   attempts cannot repair them.
2. Detect HTTP 200 JavaScript shells and additional challenge wording. Introduce
   a bounded public rendered-page fallback for demonstrated recoverable cases,
   initially Nature and TK. Keep host, redirect, size, timeout and evidence
   boundaries; never accept a challenge page as article text.
3. Give every failure a cause, recoverability and next action: transient network
   errors may receive bounded backoff; JavaScript-only pages need rendering;
   challenges need manual access; unsupported shared files need supplied text
   or a document reader; local validation defects need a code/policy fix.
4. Deduplicate item/email error reporting and distinguish completed scoped
   fallback from unfinished reading. One inaccessible optional source should
   not hide the useful material from its parent newsletter.
5. Add manual local document/text import before considering a general encrypted
   share/PDF reader. Keep Reddit challenge handling manual.

Automatic runs already force a fresh fetch for eligible retried work, subject
to a 24-hour mail-level cooldown and a three-cycle bound. The proposed change
is to make retries cause-aware, so permanent/access/policy failures do not spend
those cycles on identical attempts.

## Evidence and limits

The private run report is `exports/2026-11-03/revision-1/run-report.json`.
Isolated browser results and rendered snapshots are in
`data/briefing/retrieval-audit-2026-11-03/`. The browser used a fresh profile,
with no login, challenge interaction or document download. Existing production
captures, the daily run and audio were not replaced. No paid model calls were
made for this investigation. Tracking URLs and private share material are
deliberately absent from this report.

## Implemented repairs

- Placeholder URL examples are mapped before the final privacy guard. The guard
  remains enabled; captured full text can be reused for the reading retry.
- Production inventory has an explicit omitted promotion kind. Required editorial
  links remain mandatory, and useful sponsored webinars remain eligible events.
- HTTP 200 empty extractions can receive the shared curl_cffi fallback. Human
  challenges and shared-document viewers receive explicit terminal access outcomes.
- Nature article pages and TK's public landing page have a fresh, unauthenticated
  browser fallback with request, redirect, byte and time limits. Redirect targets
  observed before a transport fallback are preserved as evidence. Browser snapshots
  and earlier attempt records remain content-addressed.
- Transient retrieval failures keep their bounded retries. Permanent access limits
  complete as scoped newsletter notes, with limitations in the run report and reading
  index. Pipeline errors receive an explicit review hold instead of spending network
  retry cycles. Item/email error duplication is removed.
- `briefing import-source` accepts explicit local PDF/text evidence, preserves its
  original and extracted hashes, and queues affected reading tasks without a paid
  call. Supplied evidence is reused even during a forced retry.

Live production-reader checks recovered Nature's 12,415-word article and TK's
403-word public-description excerpt. Reddit challenges remain manual; Proton's
shared PDF remains newsletter-only unless a local document/text is supplied. These
are accepted access limits, with no challenge automation or encrypted-share reader.

The six affected email tasks were subsequently retried and all completed. Nature,
TK and the agent-runtime article now have source-based reading notes; Reddit and
Proton retain explicit newsletter-only scope; the Georgetown promotion is omitted.
Luna reading/inventory retries cost **$0.013320875**. Published editions and audio
were not regenerated. Two later arrivals remain queued for ordinary processing.

Destination evidence was also enriched with verified original-email paths where
older normalization had retained only record IDs and hashes. Source bytes and
reading notes were preserved, with earlier depth metadata saved privately.
Repaired active access records pass the extended source-access schema.

# Phase 3 execution

Phase 3 was explicitly accepted October 31, 2026. The user selected Luna and authorized [Phase 4](phase4.md). [Results](phase3-results.md) preserve the original measurements and review limitations. The agreed [testing procedure](phase3-testing.md) starts with a 16-item pilot and a human review checkpoint. Completing model calls does not establish factual accuracy or select a production default. Phases 1–2 and their source snapshots remain unchanged.

## Frozen comparison inputs

`evaluation/private/phase3/baselines/phase2-accepted-2026-10-30-v2/manifest.json` pins the original 16 emails, original normalized copies, accepted Phase-2 normalized/inventory/access files, every used text/HTML capture, policy/schema/configuration versions, and all 224 model packets by SHA-256. It records separate current hashes for Phase-2 normalized files, which include reviewed inventory metadata; the review report's normalized hash refers to the original Phase-1 copy. The retained `v1` baseline/run outputs document preliminary context handling; `v2` is the current comparison.

Only `packets/*.json`, `system.txt`, and `result-schema.json` are inference inputs. Reference annotations, scoring expectations, user corrections, exact URLs and account details are kept separately. Model packets replace URLs with stable opaque references and redact email addresses, account handles and long opaque tokens. Models do not receive cookies, credentials, Message-ID headers, browser profiles, or review answers. Known personalized URLs remain in the local-only source package for provenance.

The sixteen preselected cases cover all eight sender addresses and nine newsletter identities. They include two versions of Genie 4 coverage, an embedded technique, repository, video description, paywall coverage, failed access, arXiv abstract, live and on-demand invitations, an ijson tutorial, Medium encoded body/snippet/title-only cases, and AI Report routine news versus selected technical reading. AI Report routine coverage receives email text only; a frozen explicit selection supplies useful technical captures. All previous captures remain reference evidence.

The entire accepted 224-item inventory is frozen, including editorial omissions. A pilot only processes its 16 selected items. The full run now accounts for 223 included items and one omission; the separate blind inventory test accounts for all 59 exhaustive editorial groups.

## Inference and context

The local profile is Qwen3.5 9B Q4_K_M through the isolated project Vulkan server, with thinking off, 16K context, eight CPU threads and one request in flight. Verify both the API-reported model digest and the separate on-disk manifest hash before running. No automatic cloud or CPU fallback is enabled.

GPT-6 Luna uses the Responses API, low reasoning, schema-constrained output and `store: false`. The optional Sol reference uses ordinary signed-in `codex exec`, an isolated working directory, ignored user configuration, read-only sandbox, disabled browsing/shell/apps/plugins/delegation, and structured output. It does not proxy subscription tokens to an API endpoint. CLI overhead and shared subscription allowance differ from API billing and are recorded separately. See [official non-interactive usage](https://learn.chatgpt.com/docs/non-interactive-mode) and [structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs).

The first run used very conservative UTF-8 byte bounds. Its article splitting caused unnecessary inference and a factual error: a partial-note limitation incorrectly said the complete Cloudflare capture ended during its quality discussion. Both complete cloud preliminary pilots and the interrupted local preliminary attempt are retained, without rewriting their answers.

The revised comparison uses Qwen's [official tokenizer](https://huggingface.co/Qwen/Qwen3.5-9B/blob/21eca8a083a2121a92fba681f4a7c72cf20ff1a7/tokenizer.json), pinned by revision and SHA-256 in configuration, with conservative allowances for schema, chat-template tokens and bounded output. Observed local prompt counts are checked against that bound. All 16 pilot items now fit in a single request each. The shared prompt explicitly distinguishes a source chunk boundary from an incomplete capture. All candidates rerun on the revised prompt/context plan; earlier results remain available. Genuinely long inputs still split losslessly and identically for all engines, process every part and reduce notes with original evidence IDs. No characters/4 estimate is treated as a context guarantee and no source is silently truncated.

The result contract validates identity, exact scope, citation membership, title-only handling, separate event records, timezone-aware intervals and on-demand schedule restrictions. These checks do not prove that a claim is supported. Paper outputs retain the complete supplied abstract and saved PDF link in local review documents, without marking the PDF read.

## Credentials and spending

Set `OPENAI_API_KEY` in the environment or project `.env`; `.env.example` contains no credential. Do not paste keys into chat or commit them. ChatGPT login is checked through `codex login status`, without reading or repurposing its credential file.

The SQLite ledger reserves an upper cost before every API call. It enforces **$1 total evaluation allowance within $5 per UTC calendar month**, across retries and concurrent processes sharing this project ledger. It does not account for unrelated usage in other applications or taxes. Ambiguous network failures retain their maximum reservation. Successful usage releases unused reservation. Pricing is pinned to the current [Luna model page](https://developers.openai.com/api/docs/models/gpt-6-luna); charges are estimated conservatively from measured usage, treating input at the cache-write ceiling and including billed reasoning output. Provider invoices remain the final billing record. No hosted search tools, subscription upgrades or paid Sol fallback are enabled.

## Running and reviewing

```bash
.venv/bin/python -m pip install -r requirements-phase3.txt
.venv/bin/python -m briefing_eval freeze
.venv/bin/python -m briefing_eval verify
.venv/bin/python scripts/local_model_probe.py serve --backend vulkan
# In another terminal:
.venv/bin/python -m briefing_eval preflight
.venv/bin/python -m briefing_eval run --engine local
.venv/bin/python -m briefing_eval run --engine luna
.venv/bin/python -m briefing_eval run --engine reference
.venv/bin/python -m briefing_eval compare --runs <local-run> <luna-run> <reference-run>
.venv/bin/python -m briefing_eval preview --runs <local-run> <luna-run> <reference-run>
```

The server command runs in the foreground and should be stopped when testing finishes. The system Ollama service is independent. The evaluation runner unloads its model after a run. Each engine processes one item/request at a time; cloud and local candidates may run independently during the pilot, so resource measurements describe the observed desktop and concurrent pilot workload.

Per-run `review.md` includes readable notes and saved source/PDF links. `pilot-review/index.md` presents A/B/C outputs with model order varied per case; `answer-key.json` holds model identities and measurements separately. Per-run `scores.json` is intentionally left for human review; regeneration preserves it. Record the five rubric scores, unsupported claims, material omissions, review time and reviewer. Title-only records require honest-access review rather than summary scores. A model-generated score is not a human score.

Readable source documents accompany each blind case, alongside the exact JSON packet. `mechanical-audit.json` flags unfinished tasks, unobserved generated titles, event-instant/mode mismatches and unusually long prose for review; it does not score factual grounding. All API charges, including preliminary outputs and retries, appear in the shared `pilot-review/budget.json` ledger summary.

Each result has raw answers, actual provider responses/usage where supplied, model/settings, exact prompt/input/config hashes and elapsed time. Results remain unrevised first-run evidence. SQLite checkpoints commit task completion and result atomically. Interrupted/failed work remains unfinished; `--resume <run-id>` permits at most two attempts and refuses changed input/prompt/runner versions. Personal saved state and notes live in a separate table and are not overwritten by generated work.

After factual and usefulness review, add top-level `reviewer_kind: "human"` and a reviewer name to the relevant run's score sheet, fill the scores and structural errors, and explicitly confirm `honest_access_accounting` for title-only records. The acceptance command binds the scores and outputs to their hashes:

```bash
.venv/bin/python -m briefing_eval accept --accepted-pilot <pilot-run>
.venv/bin/python -m briefing_eval run --engine luna --selection full --accepted-pilot <luna-pilot-run>
```

Acceptance requires all pilot records, no structural errors, grounding/substance at least 3 for every scored summary, and an average of at least 3 in every dimension. It cannot be inferred from JSON validity. The user explicitly approved pilot usability qualitatively and requested that time/money drive the decision. A hash-bound `human-review.json` records that feedback and permits expansion without inventing numerical scores. The same gate still requires all 16 validated outputs. This allowed Luna to advance; local retained four failed tasks. Full-run human numerical scoring is not claimed.

## Expanded evaluation and remaining production work

The `preview` command produces a validated `library-preview.json`, exact-depth companion `library-depth.json` and isolated `library-preview.sqlite` per candidate. This explicitly maps RSS bodies to HTTP-captured full text with the RSS method/reason preserved in the companion, RSS title-only to unavailable with no summary, and abstract/video descriptions to excerpt/partial reading. Exact original source-access records, per-claim citations, PDF links, model generation provenance and original scopes remain in the companion. Email-first AI Report items do not borrow a historical full-article read; their linked research remains pending. Complete embedded techniques can be completed newsletter reads. No original schema or input is rewritten.

The library adapter validates before committing, merges only confirmed canonical destinations while retaining IDs/discoveries, preserves different URLs as separate reporting, keeps topic members on merge, and preserves user notes, queue/deep-dive state and event registration/intent. Tests exercise actual interrupted transactions and invalid completions. These are unreviewed candidate evaluation libraries, not an accepted production library; model-driven topic decisions, live editorial behavior and complete coverage remain unproven.

Luna completed the full library, both repeated pilots, the archived October 28 briefing, agent source checks, blind editorial/cached tests, three new live emails and topic/event persistence tests. See the results for actual failures, source-review scope and unscored human metrics. The production collection/library state machine remains Phase 4; scheduled robustness testing remains Phase 6.

Additional offline commands are `dossier --runs <full-run>`, `cached-editorial`, `revalidate` and `results`. Network commands `editorial`, `editorial-stability`, `holdout`, `holdout-review`, `ai-report-selection`, and `synthesize --runs <full-run>` use the same bounded ledger. `holdout-review` reuses existing captures; only the initial holdout command performs separate live reads. Synthesis caches responses on rerun, preserves topic IDs and exports the library, Markdown briefing, narration text and cited-paper appendix. Raw results remain in their original directories.

The agreed Afternoon Briefing design starts processing at 10:30 AM New York time, checks stragglers between emails, carries forward previous-evening material and does not wait for noon publications. Configuration records the design; no scheduler or production job is installed in Phase 3.

Offline checks:

```bash
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/validate_phase1.py --require-private
.venv/bin/python scripts/validate_phase2.py
```

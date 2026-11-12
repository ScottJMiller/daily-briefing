# Project history and retirement summary

## Evolution through November 10, 2026

The project began as an email-ingestion and newsletter-summary program. The original defective pipeline was replaced with read-only Thunderbird collection, source-link evaluation and explicit access provenance. Sixteen representative emails established sender recognition, tracking-link handling, Medium author RSS behavior, paywall policy and paper/event metadata.

Cloud/local infrastructure tests selected a 9B local comparison and Luna for production summarization. Later phases added a CLI, source reading notes, an editor, history-aware selection, scheduling, event export and audio. Audio experiments included OpenAI and Google Chirp 3: HD, with pause markup and alternating voices. A local terminal-style browser gained light/dark themes, fonts, voice auditions, synchronized narration and archive views.

Forensic reviews found that repeated summary/editor transformations could omit material or introduce unwanted qualifications. A simplified discovery pipeline improved coverage, but direct narration still proved less effective for the user's retention than NotebookLM's two-host conversation.

On November 10 the production workflow changed to **raw newsletter/article captures → shared source library → daily source pack → manual NotebookLM podcast**. AI summaries, narration editing, automatic TTS and the browser were retired. The 10:30 America/New_York schedule remains. BBG integration subsequently validated 449 articles and 642 references across 172 articles while preserving existing source IDs and article bodies. Hosting and Logseq remain deferred.

## Cleanup performed November 10

[archive/2026-11-10-retired-workflows/](archive/2026-11-10-retired-workflows/) contains retired runtime modules, browser assets/fonts and licenses, model/audio configuration, phase-specific dependency files, evaluation contracts/examples and earlier documentation. It also keeps snapshots of the shared files that were simplified during cleanup. The [archive manifest](archive/2026-11-10-retired-workflows/manifest.json) records original paths and SHA-256 hashes. Those files are outside application packaging and current tests; they are not maintained as an executable alternate workflow.

Obsolete model/editor/history/TTS/browser test files, font experiments, trial scripts and phase validators were **deleted**, with their paths/hashes recorded in the manifest. Their source is not duplicated in the archive. Before removal, tests relevant to today's collection, URL handling, HTTP fallback, access boundaries and extraction were carried forward into clearly named current test files. The older suite last passed 339 tests before the BBG identity addition; the focused BBG/source-workflow suite then passed 12 tests. Current verification is documented in [tests/README.md](tests/README.md).

The active CLI exposes source capture, offline build, search, inspection, personal notes, verification and daily scheduling. Mail state retains its existing SQLite file and all historical records, but no longer imports the retired evaluation/model stack. Model pricing, voice selection and audio-budget knobs have been removed from active defaults. One requirements file replaces the phase-specific dependency lists.

Seven abandoned synthetic `data/phase4-test-*` directories were deleted. Retired smoke-test/browser-verification outputs were moved to git-ignored `archive/private/retired-trials-2026-11-10/`. Credentials and installed tool/model environments were left in place.

Private originals, snapshots, older exports/audio, forensic reports, notes, spend ledgers and installed local-model/tool data remain at existing paths. Some are original evidence still indexed by the active library; others preserve historical records or separately installed tools. Moving them would break saved provenance or local tool paths. The project-level archive therefore concerns retired application files and disposable trial outputs; it does not relocate or discard the user's source history or installed model environment.

Cleanup verification: **84 current offline tests passed**. The version 0.7.0 wheel builds with only the 21 source modules in the two active packages; archived/evaluation/model/UI files and former Google/audio dependencies are excluded. All 1,263 catalog documents / 1,711 versions pass integrity checks. Historical collection records/settings and every file in today's source-pack revisions were compared with their pre-verification hashes and remained unchanged. Daily unit definitions validate with systemd, and the live worker still skips today's superseded run.

## Historical findings worth retaining

On November 12 a new read-only **local-file** library browser was added, separate from the retired served/audio UI. It explores the shared email/BBG source library, preserves access/version/provenance visibility, shows run progress and source-pack outputs, and provides SQLite queries with CSV export and an offline schema diagram. Data remains in private generated snapshots; no server or cloud model is used.

On November 12 the daily timer gained a readiness check: at 10:30 and 11:30 it requires same-day mail from at least two of TLDR, The Code and AlphaSignal. At 12:30 it processes any eligible pending newsletter mail, including backlog, or skips an empty queue. The checks use fixed New York times; a completed/started run suppresses later triggers that day. State/report output records present/missing newsletters and the next check. The installation handoff releases the collection lock before systemd can start a persistent catch-up. All 96 current offline tests pass.

- Preserve original sources and explicit access scope; do not summarize unseen content.
- Do not confuse repeated newsletter coverage with independent corroboration.
- Exact deduplication is safe; topical similarity alone is insufficient.
- Preserve original article wording, quantities, code, diagrams and reference lists.
- Keep personal notes separate from publisher claims and generated interpretations.
- Prefer fewer transformations and observable provenance over elaborate editorial stages.

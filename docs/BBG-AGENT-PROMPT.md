# Agent task: BBG reference preservation and source-library export

Status: **completed and integration verified November 10, 2026**. The exchange contains 449 articles and 642 references across 172 articles. Article bodies and existing Daily Briefing source IDs were preserved; the source library is updated. Today's source pack was left unchanged at the user's request. The task below remains as the implementation contract.

Work in `/home/scottjmiller/Documents/code/byte-byte-go_comp/`. Inspect its own instructions first. The existing email-to-archive pipeline works very well: preserve its article bodies, cleanup, stable IDs, page URLs, styles and update workflow. Do not modify Daily Briefing, publish a site, add schedules or change hosting/authentication.

## Changes

1. Extract structured **References** from original email HTML before cleanup removes the section or unwraps hyperlinks. Some emails have none. Preserve numbers/labels, original anchor URLs and visible destination URLs. Prefer an explicit visible URL without a request; decode explicit redirect parameters when safe. Keep opaque unresolved redirects rather than guessing. Optional redirect resolution must be bounded, cached, offline-compatible and exclude account/action URLs. Do not crawl cited articles.
2. Render references at each article’s end, keeping inline `[1]`, `[2]` markers. Keep the non-reference article body unchanged. Existing identity depends on cleaned content: append reference rendering **after the existing identity/hash input** so restored references do not change archived IDs/URLs. Preserve original Message-ID separately when available.
3. Generate atomic UTF-8 `site/source-library.json` alongside `site/search-index.js`, without changing or executing the existing JS format:

```json
{
  "schema_version": "bbg-source-library-1",
  "generated_at": "2026-11-10T15:30:00+00:00",
  "search_index_sha256": "HASH_OF_EXACT_SEARCH_INDEX_JS_BYTES",
  "articles": [{
    "id": "EXISTING_BBG_ID",
    "title": "Original title",
    "date": "2026-11-09",
    "url": "articles/EXISTING_BBG_ID.html",
    "original_message_id": "<original-id-if-available>",
    "original_post_url": "https://blog.bytebytego.com/p/original-if-known",
    "scope": "email_article",
    "text": "Preserved source text, no AI rewriting",
    "text_sha256": "HASH_OF_UTF8_TEXT",
    "assets": [{"path": "assets/existing.png", "sha256": "HASH_OF_BYTES", "caption": "Original caption"}],
    "references": [{
      "number": "1",
      "label": "Original reference label",
      "original_url": "https://substack.com/redirect/ORIGINAL",
      "url": "https://example.org/explicit-visible-or-original-url",
      "resolved_url": null,
      "destination_basis": "visible_reference_url"
    }]
  }]
}
```

Omit unavailable optional fields or use null. Never manufacture dates, authors, post URLs, reference numbers or destinations. Preview-only material uses `scope: "excerpt"`. Asset paths must remain inside the archive. Keep text separate from metadata/reference lists. Exclude credentials and user account links.

Daily Briefing already reads the HTML/index and imports diagrams read-only. Its exchange adapter consumes references and optional message/post identities when schema and exact index hash match; otherwise it reports the stale exchange and falls back. The existing rendered article body remains authoritative for wording. Exported text/assets also prepare the contract for future consumers. Write both exports in the same completed build and expose freshness clearly.

## Verification and delivery

- November 9 LinkedIn AI code-review email: restore all four references, including arXiv; keep inline markers.
- October 28 Uber MCP gateway article: retain descriptive labels and opaque original redirects without guessed destinations.
- Preview and no-reference fixtures: no invented references or promotion to full text.
- Incremental update and full rebuild: existing IDs/URLs/non-reference body unchanged; code indentation, tables, diagrams and captions retained.
- Test deterministic export, missing references, stale/malformed exchange, offline operation and path containment. Original Thunderbird mbox and `.msf` remain unchanged.
- Document schema, update command, freshness and unresolved links. No new scheduler, hosting or Logseq work.

Finish with changed files, validation results, before/after examples and limits.

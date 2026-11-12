# Local SQL engine

`sql-engine.js` embeds the unmodified sql.js **1.13.0** `dist/sql-asm.js` release as the `window.SQL_ENGINE` string. The application runs that source inside a Blob Web Worker, which works from `file://` without fetching a WebAssembly binary or contacting a CDN.

- Upstream: https://github.com/sql-js/sql.js/tree/v1.13.0
- Download: https://cdn.jsdelivr.net/npm/sql.js@1.13.0/dist/sql-asm.js
- License: MIT, retained in `sql.js-LICENSE` (includes third-party notices).

The SQL worker loads a private relational snapshot into memory, enables SQLite `query_only`, accepts a single SELECT/WITH subquery, and bounds returned rows. The parent terminates the worker after ten seconds or on cancellation. No write operation reaches the actual catalog.

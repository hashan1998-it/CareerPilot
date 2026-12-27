# Security and privacy
Localhost only, strict allowed origins/hosts, protect state-changing requests from cross-origin abuse. Store secrets in OS credential store or official CLI auth, never Git. Exclude data, logs, exports and .env from Git. Sanitize HTML and filenames, limit uploads, validate MIME/content, prevent traversal and SSRF (block private/link-local targets and redirects for URL imports). Treat external content as hostile prompt input. No shell interpolation, no broad agent permissions. Redact logs and minimize external CV data. Backups local, user-controlled; document disk encryption recommendation. Confirm destructive restore and data deletion. No telemetry by default. Never send applications automatically.

Separate development and runtime permissions. Do not copy Claude Code authentication into runtime configuration or forward its environment wholesale to Codex. Keep runtime tasks outside the source tree and prevent access to unrelated files; verify effective sandbox boundaries in Phase 00.

## Review before Release 1 (2026-12-27)
Done by Claude Code, which also wrote the code. No independent review has taken place.

| Risk | What protects against it | Checked by |
|---|---|---|
| Other devices or websites reach the app | Fixed binding to 127.0.0.1, host and origin checks, no CORS | Tests, and the listening address of a fresh install |
| Hostile adverts | Shown as text, strict content security policy, only http and https links | Browser test with a script in an advert |
| Hostile uploads | Type by content, limits for size, pages, pixels and unpacked size; files are not stored | Tests |
| Requests to other addresses | Only six approved hosts, HTTPS, no redirects; pasted addresses are never fetched | Tests, code review |
| Files outside the app's folders | No paths in requests; backups only by a name from the list | Tests |
| Instructions hidden in adverts or answers | Codex without tools, a run is stopped at the first tool call, answers checked against the data | Tests and real trials |
| Credentials | CareerPilot never reads the Codex sign-in; Codex gets a short list of environment variables | Code review |
| Personal data in logs or in Git | Logs hold error types, not texts; the history was searched for keys, documents and databases | Code review, search |
| Loss of data | Backup before updates and restores, restore after a check | Tests |

Accepted:
- Pillow 13.0.0 has CVE-2026-137940 (a crash in `ImageMath`) and no fixed version yet. Only the test tools install it; CareerPilot never loads it.
- The database and the backups are not encrypted. Any program that runs as the same Windows user can read them and can call the app.
- What Codex's remaining tool could do without the stop is unknown (tasks/KNOWN_ISSUES.md).

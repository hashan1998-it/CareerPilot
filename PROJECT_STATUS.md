# Project status
**Current phase: 04, job sources and discovery, complete (2026-12-27).** Next: Phase 05, matching, filters and eligibility, waiting for the owner's go-ahead. Phase 00 was approved by the owner on 2026-12-27.

Report: [docs/PHASE_00_FEASIBILITY.md](docs/PHASE_00_FEASIBILITY.md)

## Next steps
1. Phase 05 from tasks/BACKLOG.md. Its scoring needs the saved profile and preferences.
2. Owner, any time: list of preferred employers, to look for more public job boards; optional permission requests to TopJobs, XpressJobs and ikman.
3. Owner, before Phase 06: check the ChatGPT usage page for plan limits and any credit balance.

## What exists
- `backend/`: FastAPI app bound to 127.0.0.1, SQLite in WAL mode, Alembic migration 0001 with all 16 specified tables, health, settings, dashboard, profile, preferences, CV import, jobs, sources and discovery endpoints, a background job checker, localhost request checks, launcher.
- `frontend/`: responsive app shell, dashboard with real database counts, Discover Jobs (search, filters, job pages, adding a job by hand), Profile (CV import, editable details, job preferences), Settings (theme, job sources, schedule and app status), and light and dark themes. Saved Jobs, Applications, Documents and Interview Prep are placeholders that say so.
- `setup.cmd`, `start.cmd`, `check.py`: install, launch and quality gate.

## Implementation notes
- The interface uses shadcn (Radix base, "nova" style), at the owner's request on 2026-12-27. Generated components are in `frontend/src/components/ui`; page-level pieces built from them are in `components/page.tsx`. Add more with `npx shadcn@latest add <name>` in `frontend`, then check `package.json`, because the installer can add packages back that were removed on purpose (`next-themes`, the Geist web font, `shadcn` itself).
- Local edits to generated files: `sonner.tsx` has no `next-themes`; `select.tsx` passes the page's style nonce. Do not overwrite them.
- The security policy still blocks inline styles, except those with the page's one-time nonce and sonner's fixed stylesheet, allowed by hash in `security.py`. Upgrading sonner needs a new hash; the browser tests fail until it is updated.
- Dashboard definitions: new jobs are active, in Sri Lanka and first seen in the last 7 days; strong matches score 75 or more for the current profile and are not ineligible (provisional until Phase 05); reminders are overdue or due within 7 days.
- CV import (`backend/careerpilot/profile`): `extract.py` reads text from PDF and DOCX with size, page and unpacked-size limits; `parse.py` proposes a draft with fixed rules, no AI. The file and the draft are never stored. Text the parser cannot place is shown to the user. Experience without dates is also left there instead of being guessed.
- Profile version 0 means nothing is confirmed. The version rises only when facts change; an edit based on an old version is refused with 409. Later phases must use only this saved profile.
- Importing over a saved profile replaces only the details the CV contains, and only after the user saves.
- Uploads must state their size and may not exceed 11 MB in total (10 MB per file).
- Discovery (`backend/careerpilot/discovery`): `catalogue.py` lists the approved sources, and each employer board is its own source; `adapters.py` reads them; `fetch.py` allows only the approved hosts, over HTTPS, without redirects, with size limits, pauses and retries; `ingest.py` removes duplicates; `service.py` runs the checks.
- Decision: one background thread works out what is due from the stored run history, instead of APScheduler (docs/ARCHITECTURE.md). It needs no extra package, makes up for checks missed while the PC was off or asleep, and applies a new interval at once.
- Checks run every 4 hours by default. A failed source is tried again after an hour. "Check now" skips sources checked in the last 5 minutes.
- Cursors are not needed: the feeds have none, and stored job IDs show what is new. SmartRecruiters details are fetched once per job, at most 60 per check.
- A job closes on its stated closing date, or after two successful checks of an employer's full list without it. Failed checks never close a job. ITPro.lk, Remote OK and We Work Remotely list only the newest jobs, so a missing job stays open there; jobs without a closing date get a warning 45 days after posting.
- Two sources are merged only when company, title and place agree. Text from job sites is stored as plain text.
- Tests use invented job sites (`backend/tests/feeds.py`) and never the internet. Set `CAREERPILOT_DISCOVERY=off` to start the app without checks. `python live_check.py` in `backend` reads the real sources once into a temporary database.
- `tabs.tsx` has a local contrast fix (`text-muted-foreground`). Do not overwrite it.
- Browser tests use the installed Microsoft Edge and a temporary database.
- Migrations are atomic, run with foreign keys off, and back up an existing database first. A database from a newer version is refused.
- User data lives in `%LOCALAPPDATA%\CareerPilot`, outside the repository.
- `setup.cmd` replaces `frontend/node_modules`; stop the Vite dev server first.

## Findings
- Codex CLI 0.180.0 works non-interactively on the ChatGPT login. The read-only sandbox alone does not isolate it; tools must be disabled explicitly.
- ITPro.lk RSS, REST and MCP respond live without credentials.
- Owner source priorities received 2026-12-27; see the table in docs/JOB_SOURCES.md. Automatic: ITPro.lk, Remote OK, We Work Remotely, employer job APIs. Written permission needed: TopJobs, XpressJobs, ikman. Manual or alerts: LinkedIn, Indeed, Wellfound.
- Backend dependencies install and run on Python 3.12. Frontend packages were version-checked only.

## Decisions (approved 2026-12-27)
- Codex CLI is the runtime, with its extra tools disabled as listed in section 3 of the report.
- Automatic sources: ITPro.lk and employer job feeds first, then Remote OK and We Work Remotely.
- TopJobs, XpressJobs, ikman, LinkedIn, Indeed and Wellfound are manual paste only. No scraping without written permission. Inbox access needs separate approval.
- Rule-based matching; no Sentence Transformers in the first version.
- Local Git repository; never push without approval.

## Blockers
None for Phase 01. Later: employer list for career pages, and separate approval for any inbox access.

## Commands and results
Phase 00 live checks are in sections 2 to 4, 8 and 9 of the report. Phase 01, run on 2026-12-27:

| Command | Result |
|---|---|
| `python check.py` | All 9 checks passed: lint, format and type checks, 43 backend tests, 4 frontend tests, production build |
| `setup.cmd` in a clean copy | Passed in 8 s with warm download caches |
| `start.cmd --no-browser` in that copy, opened in headless Edge | Health OK, page rendered, listening on 127.0.0.1 only |

The launcher tests start real processes and confirm that settings survive a forced kill and restart. No live job source or Codex call was made in Phase 01. The backend tests show one upstream deprecation warning about `httpx` in Starlette's test client.

Phase 02, run on 2026-12-27:

| Command | Result |
|---|---|
| `python check.py` | All 9 checks passed: 47 backend, 9 component and 8 browser tests, rerun after the move to shadcn, plus lint, format, types and build |

The browser tests cover automated WCAG 2.2 AA checks on all 8 pages in both themes, widths from 320 to 1440 px, keyboard use, the phone menu, lost connections and saving the theme. Automated checks do not cover everything; no screen reader was used. Screenshots with synthetic data were reviewed by eye.

Phase 03, run on 2026-12-27:

| Command | Result |
|---|---|
| `python check.py` | All 9 checks passed, including backend, component (17) and browser (12) tests |

All CVs were synthetic and generated by `backend/tests/cvs.py`: one-column and two-column PDF, Word with a table, page header and text box, scanned, password-protected, damaged, oversized and hostile files. No real CV has been tried, so accuracy on real layouts is unknown. The log file was checked after an import and contained no candidate details. Screenshots were reviewed by eye; no screen reader was used.

Phase 04, run on 2026-12-27:

| Command | Result |
|---|---|
| `python check.py` | All 9 checks passed, including backend, component (25) and browser (17) tests |
| `python live_check.py`, first run | All 10 real sources succeeded: 300 entries, 298 jobs, 99 in Sri Lanka, all with a description, in under a minute |
| `python live_check.py`, second run on the same database | The same 298 jobs, none added again |

Live results by source: ITPro.lk 25, Dijital Team 33, IFS 32, Navitas 4, Q4 2, Bosch 1, INFUSE 2, FreeBalance 1, Remote OK 100, We Work Remotely 100. The two merged entries were one IFS vacancy posted twice with the same text and one repeated We Work Remotely entry. 28 Sri Lankan jobs were posted more than 45 days ago. Not observed live: a job closing, a site outage and a multi-day run; these are covered with invented sites only.

## Standing notes
Claude Code is the primary developer; Codex is runtime only. Candidate roles will come from the uploaded CV and editable preferences.

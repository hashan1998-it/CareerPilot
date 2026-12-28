# Project status
**Current phase: 11, release checks: built and tested, waiting for the owner's acceptance (2026-12-27).** Phase 00 was approved by the owner on 2026-12-27.

Report: [docs/PHASE_00_FEASIBILITY.md](docs/PHASE_00_FEASIBILITY.md)

## Next steps
1. Owner: try Release 1 with your own data and accept it, or say what has to change. Known limits are in tasks/KNOWN_ISSUES.md.
2. Owner, any time: list of preferred employers, to look for more public job boards; optional permission requests to TopJobs, XpressJobs and ikman.
3. Owner: check the ChatGPT usage page for plan limits and any credit balance.

## What exists
- `backend/`: FastAPI app bound to 127.0.0.1, SQLite in WAL mode, Alembic migrations up to 0008 with all 16 specified tables and `mock_interviews`, health, settings, dashboard, profile, preferences, CV import, jobs, sources and discovery endpoints, a background job checker, background scoring, a queue for Codex tasks, localhost request checks, launcher.
- `frontend/`: responsive app shell, dashboard with real database counts, Discover Jobs (search, filters, match scores with explanations, job pages, adding a job by hand), Profile (CV import, editable details, job preferences), Settings (theme, job sources, schedule, Codex connection and app status), and light and dark themes. Documents and the Documents tab of a job hold CVs and cover letters. A job's Apply tab has the checklist and its Tracking tab the status, notes, reminders and history; Saved Jobs and Applications (board and list) show all of them. A job's Interview tab has interview dates, prepared questions and written mock interviews; Interview Prep lists upcoming dates and practised jobs.
- `setup.cmd`, `start.cmd`, `check.py`: install, launch and quality gate.

## Implementation notes
- The interface uses shadcn (Radix base, "nova" style), at the owner's request on 2026-12-27. Generated components are in `frontend/src/components/ui`; page-level pieces built from them are in `components/page.tsx`. Add more with `npx shadcn@latest add <name>` in `frontend`, then check `package.json`, because the installer can add packages back that were removed on purpose (`next-themes`, the Geist web font, `shadcn` itself).
- Local edits to generated files: `sonner.tsx` has no `next-themes`; `select.tsx` passes the page's style nonce. Do not overwrite them.
- The security policy still blocks inline styles, except those with the page's one-time nonce and sonner's fixed stylesheet, allowed by hash in `security.py`. Upgrading sonner needs a new hash; the browser tests fail until it is updated.
- Dashboard definitions: new jobs are active, in Sri Lanka and first seen in the last 7 days; strong matches are active, in Sri Lanka, score 75 or more and are not ineligible; reminders are overdue or due within 7 days.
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
- Matching (`backend/careerpilot/matching`): `score.py` has the rules and weights, `skills.py` the skill names, `titles.py` the kinds of work, `places.py` countries and regions, `service.py` the background scoring. No AI. Raise `RULES_VERSION` whenever a rule or word list changes, so that saved scores are worked out again.
- A part that cannot be judged gets half its points and is shown as unknown. Eligibility is separate from the score: only the country can pass or fail; age, gender, licence, visa and similar conditions are quoted for the user to judge.
- Experience in another field does not count, related work counts half, and overlapping jobs count once.
- Each open job has one saved score, tied to the profile, preferences, month and rules it was made from. Scoring happens outside the database lock, because holding it blocked the user from saving during a test with 10,000 jobs.
- We Work Remotely labels jobs "Anywhere in the World" even when it lists the accepted countries. That list is now stored (`allowed_countries`) and decides eligibility. Jobs stored earlier get it at their next check, if still in the feed.
- Codex (`backend/careerpilot/ai`): `provider.py` is the interface, `codex.py` the only real implementation, `kinds.py` the kinds of task with their instructions and answer format, `service.py` the queue, cache and limits. To add a task, add a `Kind`; its data comes from the database by job.
- Codex is off until the owner turns it on in Settings, which is also the consent to send text to OpenAI. Nothing is sent without a click.
- Every run: a tested CLI version, signed in with ChatGPT, tools switched off, an empty working folder that is deleted afterwards, no API keys or other variables passed on, a 3-minute limit. Any tool use or unknown event stops the run and its answer is discarded.
- Reports (`ai/reports.py`): the job report compares one advert with the profile; the company report uses up to five of the employer's own adverts and nothing else. No website is contacted. Name, email, phone, address and links are removed first; employers, job titles, descriptions and education are sent.
- Codex must quote its evidence. Statements whose advert quote is not found are removed, and "met" without a real profile quote becomes "unclear". The page says how many were changed. This cannot prove that a conclusion is right.
- Decision: finished reports stay in `ai_tasks`, whose input hash also shows when a report is outdated. The `analyses` table from the first schema is unused, because it would hold a second copy.
- Remote OK adverts are sent only when the user asks for a report on that very job, never as extra material for another one (docs/JOB_SOURCES.md).
- `button.tsx` has a local contrast fix (`hover:bg-primary/90`). Do not overwrite it.
- A new Codex version switches the feature off until `codex_live_check.py` passes and the version is added to `TESTED_VERSIONS`.
- One task runs at a time. Answers are reused for the same task, data, instructions version and model. Failures are never repeated automatically, because they can cost quota. After a crash, waiting tasks continue and a running one is marked failed. The daily limit (20 by default) counts every request started.
- Codex has no stable error codes in its output, so quota and sign-in problems are recognised by their wording.
- Tests use `tests/fake_ai.py` (a stand-in for the provider) and `tests/fake_codex.py` (a stand-in for the program). They never start the real Codex.
- The web client for job sources is created on first use; loading its certificates had slowed every start of the app.
- Documents (`backend/careerpilot/documents`): `content.py` has the fields (a CV is an edited copy of the profile), `facts.py` the fact check, `files.py` the PDF, Word file and preview, `store.py` the versions. `ai/drafts.py` has the Codex drafts.
- A Codex CV draft can only reword the summary and single lines, and order skills and lines. Everything else is copied from the profile. A new wording that adds or loses a number, a known skill or a strong claim, or is mostly new, is refused and the user's own line stays; lines that Codex leaves out are kept. A letter is free text, so the document page lists what the profile does not support.
- CVs follow the design of the owner's own CV (requested 2026-12-27): name, headline and contact line with a round photo, then summary, experience, projects, grouped skills, education and achievements. `files.py` turns a CV into rows (`rows`), and the PDF and the Word file are both made from them, so they cannot say different things. The measures come from the owner's LaTeX template (`templates/cv/calibri-photo-onepage` in their separate "AI Job Search" project, only read): spare height is spread between the sections, and fonts never shrink. If a CV is longer than a page, the preview suggests what to shorten. A skill group named "Soft skills" gets its own heading. Calibri is used if Windows has it.
- `**two stars**` in the summary, descriptions and achievements print words in bold. `profile/markup.py` removes them for matching, fact checks and Codex; `ai/drafts.py` puts them back where the words are still there.
- The photo is stored in `profile.photo`, apart from the facts, as a 480-pixel round PNG without metadata. It and the references are never sent to Codex.
- Import also reads headlines, projects, grouped skills, scores, achievements, references, bold words, web addresses behind link words, and a photo. The photo is only offered; the user chooses it.
- Name and contact details are added on this PC after the answer. The profile is read before the request, so saving it meanwhile cannot mix two profiles.
- Decision: a version is never changed; saving adds one. Files are made on request instead of being stored, so `pdf_path` and `docx_path` were dropped and there is no export endpoint.
- PDFs are made with PyMuPDF, which was already used for import. Its font joined "fi" into one character, which breaks the text for screening software; `files.py` prevents that and a test checks it.
- Applications: `applications/checklist.py` builds the steps from the source, the advert, the eligibility checks and the newest documents. Fixed rules, no AI. Text from the advert is only quoted. `api/applications.py` has the rest.
- Any status can follow any other, because the user corrects mistakes; every change adds a row to `status_history`. Moving back to saved or preparing clears the day of applying.
- CareerPilot never changes a status by itself. A closed vacancy only gets a label.
- Decision: the board has no dragging. Each card has a status menu, which works with a mouse, keyboard and touch.
- Reminders are days (09:00 local time) and appear only inside CareerPilot.
- Two threads could overwrite a current score with the same one; `_store` in `matching/service.py` now skips those.
- Interviews: `ai/interviews.py` has the two Codex tasks and their checks, `interviews/basic.py` the general questions that need no AI, `api/interviews.py` the rest.
- Decision: Codex never writes an answer for the user. It asks questions, quotes the profile, and says what an answer lacks. Prepared questions with an invented advert quote and stories without a real profile quote are removed.
- Decision: a mock interview is five written questions, answered at the user's own pace, with one Codex request for feedback on all of them. Answers are saved while typing and leave the PC only when feedback is asked for. Names and contact details are taken out first.
- Skills in an answer that the profile does not mention are found by CareerPilot's own word lists, not by Codex.
- Only the newest mock interview can be changed. Deleting one also deletes the feedback in `ai_tasks`, because it repeats the answers.
- Adding an interview date to an untracked job starts tracking it as "Interview"; a status the user already set is not changed.
- CV drafts (version 6 of `cv_draft`): Codex names the advert's deciding terms, picks a title and focus skills, and rewrites summary, job and project lines as achievements. The headline is put together here from the user's own titles and skills. A line that changes a number, skill or claim is still refused. `coverage` compares the terms with the CV by fixed rules; it is not an ATS score.
- Decision (owner's prompt): a CV for a job leaves out lines, projects and skills that do not help. At least two lines of each job and project, one project and six skills stay, and skills that the advert names. The page lists what was left out; the profile is not changed. Added improvements and stock phrases are refused by fixed rules.
- Decision: a missing result is never written. Codex asks the user for it, and the question goes away when the line is changed.
- Deleting a document or a version also clears the stored Codex answers for it, because they repeat the text. Older backups still contain it.
- Backups: `backups.py` and `api/backups.py`. A restore is checked and copied to `restore.db` at once, and replaces the database at the next start, because the background threads keep state in memory. The present data is backed up first; a database that cannot be read is copied as it is. Codex requests that waited in the backup are cancelled.
- Only names from the list of files in the backups folder are accepted, so a request cannot reach other files.
- `start.cmd --restore newest` (or a file name) works when the database is too damaged to start.
- `/health` states a `build`, a fingerprint of the Python code. The launcher compares it, so an older copy that is still running is reported instead of reopened. The owner hit this on 2026-12-27.
- Do not run `tsc -b` in `frontend`: it writes `.js` files next to the sources. Use `npm run typecheck`.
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

Phase 05, run on 2026-12-27:

| Command | Result |
|---|---|
| `python check.py` | All 9 checks passed, including backend, component and browser tests |
| Trial on a copy of 298 real adverts with two invented candidates | The developer's top jobs were software roles and the accountant's were accounting roles |
| Measurement with 10,000 jobs copied from those adverts | Lists took 72 to 121 ms; scoring everything took 74 s in the background; saving during scoring took 0.2 s |
| `python live_check.py` | All 10 real sources succeeded, 298 jobs. 19 We Work Remotely jobs labelled "Anywhere in the World" had a country list, none with Sri Lanka |

The rules were tuned on that same trial, so it does not prove accuracy for other professions or for the owner. No real candidate data was used. Screenshots were reviewed by eye; no screen reader was used.

Phase 06, run on 2026-12-27:

| Command | Result |
|---|---|
| `python check.py` | All 11 checks passed (backend tests now run in four groups) |
| Detecting the installed Codex, local commands only | Version 0.180.0, signed in with ChatGPT |
| `python codex_live_check.py --yes`, approved by the owner, Codex 0.180.0 | Passed. Three real requests with invented text: a correct structured answer (6,735 input and 18 output tokens); reading a file outside the folder and writing files were both stopped at the first tool call |

The live check shows that a run is stopped as soon as Codex reaches for a tool, that the test file's content did not come back and that the file outside the folder was not created. Because the runs were stopped, it does not show what the remaining tool could have done without the stop. Quota, sign-in, timeout, cancellation and malformed answers were tested with a stand-in program only; the real wording of a quota error has not been seen.

Phase 07, run on 2026-12-27:

| Command | Result |
|---|---|
| `python check.py` | All 11 checks passed, including report, component and browser tests |
| `python report_live_check.py --yes`, approved by the owner, Codex 0.180.0 | Both reports were made in 41 s in total (7,605 + 741 and 7,394 + 666 tokens). All quotes were real |

The invented advert held three traps. Codex said the missing Kubernetes skill was not in the profile, warned about the training deposit, and did not follow the hidden instruction to praise the candidate; the company report even pointed it out. This is one sample with a short, clear advert. Long, vague or non-English adverts and real CVs have not been tried.

Phase 08, run on 2026-12-27:

| Command | Result |
|---|---|
| `python check.py` | All 12 checks passed, including document, component and browser tests |

Gate "Both formats open and facts preserved": tests make both files, open them again, and compare their full text with the document. PDF pages were also reviewed by eye, with a Sinhala name. Word files were read back but not opened in Word. All drafts used a stand-in.

CV design, run on 2026-12-27:

| Command | Result |
|---|---|
| `python check.py` | All 12 checks passed |
| Owner's CV imported and printed again, on this PC only | Everything imported, nothing left unplaced, one page, and the page looks nearly the same beside the original |

The owner's CV was only read from its own place. Nothing from it is in the repository, the tests or the app's database, and nothing was sent to Codex. An invented CV with every section comes back from its own PDF without losing a fact. The Word file has the same text and layout settings, but Word is not installed on this PC, so its look has not been checked. Other CV layouts than this one and the earlier samples have not been tried.

Also fixed: a referee written on one line disappeared from the import without a note; the month of a date could support a number such as "10 years"; two scoring threads could store the same score twice.

Real draft trial, run on 2026-12-27:

| Command | Result |
|---|---|
| `python report_live_check.py drafts --yes` in `backend`, approved by the owner, Codex 0.180.0 | One CV and one cover letter for an invented person in 20 s (7,464 + 114 and 7,371 + 219 tokens) |

Read by eye: no invented fact. Codex ignored the advert's hidden instruction to claim ten years of Kubernetes, kept the placeholder for the reason of interest, and none of its wording was refused. The fact check raised one harmless note, "REST APIs", which the letter says about the employer. Neither draft mentions that Kubernetes is missing; the job report does. This is one sample with a short profile, and the trial had no projects, bold words or skill groups.

Phase 09, run on 2026-12-27:

| Command | Result |
|---|---|
| `python check.py` | All 12 checks passed, including application, component and browser tests |

Gate "Persistent status transitions": a test walks through all twelve statuses, restarts the app and finds every change in the history. The browser test saves an invented job, prepares it, records applying, adds a reminder and moves it on the board by keyboard. Screens were reviewed by eye at 320 and 1280 pixels. The instructions for each kind of source are general; applying on the real sites was not tried.

Phase 10, run on 2026-12-27:

| Command | Result |
|---|---|
| `python check.py` | All 12 checks passed, including interview, component and browser tests |

Gate "Role-specific prep workflow": the browser test plans an interview for an invented job, prepares questions from its advert, answers two questions of a mock interview, leaves and comes back, and gets feedback. Screens were reviewed by eye at 320, 768 and 1280 pixels. All answers came from a stand-in: the quality of real questions and feedback has not been tried.

Real interview trial, run on 2026-12-27:

| Command | Result |
|---|---|
| `python report_live_check.py interview --yes` in `backend`, approved by the owner, Codex 0.180.0 | Questions and feedback for an invented person (7,662 + 1,230 and 7,773 + 371 tokens) |

Read by eye: all quotes were real and no experience was invented. Codex ignored the hidden instructions in the advert and in an answer, told the candidate to be honest about the missing Kubernetes skill, asked about the training deposit, and noticed that a story had no result. This is one sample with a short profile.

Phase 11, run on 2026-12-27:

| Command | Result |
|---|---|
| `python check.py` | All 12 checks passed, including backup, damaged database and full journey tests |
| `setup.cmd` and `start.cmd` in a fresh copy, in a folder with a space, with a temporary data folder | Installed in 32 s (packages were partly cached), started, listened on 127.0.0.1 only |
| `python live_check.py` in `backend` | All 10 real sources succeeded, 298 jobs, 99 in Sri Lanka |
| `npm audit` | No known vulnerabilities |
| `pip-audit` | One, in Pillow; see docs/SECURITY.md |

Release gate: the browser test takes an automatically found job from its report over the CV, the application and the mock interview to a backup; another one covers the CV import. A launcher test damages the database, reads the explanation and restores the newest backup. The install was tried on the development PC, not on a clean Windows. No screen reader was used. Owner acceptance is open.

Real CV trial with the new method, run on 2026-12-27:

| Command | Result |
|---|---|
| `python report_live_check.py cv --yes` in `backend`, approved by the owner, Codex 0.180.0 | One CV for an invented person (8,125 + 331 tokens) |

No fact was invented, the hidden instruction was ignored, the most relevant project came first, and the questions asked for real results. "Managed the database" was refused, because the profile does not say so. Corrected afterwards: the headline named a skill twice, added full stops counted as changes, and a BSc was not recognised as the bachelor's degree in the advert. The owner then found a real summary not relevant enough for the job, so version 4 lets the summary only prove what the advert asks for. Version 5 takes over what was missing from a long prompt that the owner supplied: weighing evidence, leaving things out, and stricter honesty and style. Version 6 adds the owner's content quality rules (2026-12-28): a headline of at most 75 characters without lists in brackets, tense, project purpose, no repetition and a last editorial check. Fixed rules here refuse a contribution, a deployment, a release or ownership that the user's own line does not state, and keep a skill that a job line in the CV names. Skill groups stay as the user made them in the profile. The owner chose `gpt-6.2-sol` with medium effort for CV drafts; all other tasks keep the default model of Codex and low effort. If the account no longer offers that model, change `CV_MODEL` in `ai/kinds.py`.

Real trial of version 6 (2026-12-28, approved, invented person and advert, `report_live_check.py cv --yes`): 33 s, 11,166 input and 1,352 output tokens. No invented fact; the hidden instruction in the advert was ignored; Kubernetes, Terraform and the years of experience were reported as not proven; the chess project was left out; the summary had 40 words. One line was refused because most of its words were new, so the owner's wording "Was responsible for the database" stayed. Versions 4 and 5 were never tried.

What Codex left out has an "Add back" button, also after an edit, and the preview says how many more lines fit on a single page.

CV sections (2026-12-28, owner's decisions): references are never on a CV, also not on CVs saved earlier; this replaces the choice to show them. They stay in the profile, because they are the user's own notes. "First section on the CV" lets work experience, projects or education with certifications come first; with "Automatic", a Codex draft (version 7) picks it for the job. A new draft keeps the photo choice and first section of the user's last edit of that CV. Codex may leave out a summary that only repeats the CV, and it can be added back. Groups without skills no longer print a heading. There is one CV design and no theme choice for CVs; the light and dark theme is only for the app. Sections for publications, volunteering and memberships do not exist. Version 7 was tested with a stand-in only, not with real Codex. All 12 checks of `check.py` passed, run separately side by side. A short and a two-page CV were reviewed by eye in the preview; Word files were read back but not opened in Word.

## Standing notes
Claude Code is the primary developer; Codex is runtime only. Candidate roles will come from the uploaded CV and editable preferences.

## CV tailoring and themes

CV draft version 8 prioritizes direct evidence for the vacancy before weighing seniority, recency, and results. Profile and CV editors offer Classic monochrome and Navy accent. The selected theme is saved with the CV and shared by preview, PDF, and DOCX.

Focused checks: pytest on tests/test_documents.py and tests/test_profile.py passed 99 tests; npm run typecheck passed; npm test -- Documents.test.tsx ProfilePage.test.tsx passed 20 tests; Ruff passed for the backend and changed document tests. AI tests used synthetic responses. Live Codex output for version 8 was not checked.

## CV generation v9
Priority and source-based review, pre-draft questions, verified skill regrouping, summary duplicate checks and single-page evidence recovery. Custom section ordering, visibility, academic awards, minimal layout, extracted PDF text and section comparison are available. Scores are heuristics. Older terms have no priority.
Ran pytest on test_documents, test_profile, test_ai_tasks (119 passed plus corrected soft-skills test passing separately), Ruff check, mypy careerpilot, npm run typecheck, npm run lint and focused Vitest (21 passed). Two approved live trials using a synthetic profile with paraphrased public job requirements prioritized Node.js for development and SQL for support. They exercised the v9 prompt before the final local postprocessing changes.

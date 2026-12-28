# Changelog
- Planning baseline: initial Release 1 specification; no implementation yet.

## V2 development kit
Switch primary development agent to Claude Code; preserve Release 1 scope and Codex-only runtime. Add separation and mocked runtime testing requirements.

## Phase 00 feasibility (2026-12-27)
Add the feasibility report and update project status. No application code.

## 0.1.0: Phase 01 foundation (2026-12-27)
Add the local backend, database schema and migrations, launcher, configuration, status page and quality checks.

## Phase 02 app shell (2026-12-27)
Add navigation, the dashboard, Settings with light and dark themes, shared components and browser tests.
Move the interface to shadcn components.

## Phase 03 CV import and profile (2026-12-27)
Add CV import from PDF and Word files, the editable profile and job preferences. Nothing is saved until the user confirms it.

## Phase 04 job discovery (2026-12-27)
Add automatic checks of ITPro.lk, seven employer boards, Remote OK and We Work Remotely, the job list and job pages, adding a job by hand, and source and schedule settings. The database moves to version 0002 after an automatic backup.

## Phase 05 matching (2026-12-27)
Add a match score with an explanation for every open job, eligibility checks, and sorting and filtering by match. The database moves to version 0003 after an automatic backup.

## Phase 06 Codex connection (2026-12-27)
Add the locked-down Codex adapter, a queue with cancellation, reuse of answers and a daily limit, and the Codex section in Settings. Codex is off until it is turned on there. The database moves to version 0004 after an automatic backup. The app starts faster.

## Phase 07 reports (2026-12-27)
Add the job report and the company report as tabs on the job page, with quoted evidence that is checked against the advert and the profile.

## Fix: older running copy (2026-12-27)
Starting CareerPilot while an older copy runs now says so instead of opening the old one, and pages explain that a restart is needed.

## Phase 08 documents (2026-12-27)
Add CVs and cover letters for each job: started from the profile or drafted by Codex, checked against the profile, edited with every version kept, previewed, and downloaded as PDF or Word. The database moves to version 0005 after an automatic backup.

## Fix: stopping with Ctrl+C (2026-12-27)
CareerPilot now ends with a short message instead of an error report.

## CV design (2026-12-27)
CVs now have the design of the owner's own CV, with a photo, headline, projects, grouped skills, achievements, references, bold words and links. The import and the profile page know these details too. The database moves to version 0006 after an automatic backup.
The measures now come from the owner's own template: spare height is spread over the page, fonts are never made smaller, and soft skills have their own section.

## Phase 09 applications (2026-12-27)
Add saved jobs, a checklist for applying to each job, status tracking with history, notes and reminders, and the Applications page with a board and a list. You still send every application yourself. The database moves to version 0007 after an automatic backup.

## Phase 10 interview preparation (2026-12-27)
Add interview dates, likely questions and story prompts for each job, written mock interviews with feedback, and the Interview Prep page. General questions and practice work without Codex. The database moves to version 0008 after an automatic backup.

## Phase 11 release checks (2026-12-27)
Add backups in Settings: make, restore and delete them. A restore takes place at the next start and keeps the present data as a backup. `start.cmd --restore newest` helps when the database is damaged. Add the install and recovery guide, the security review and a browser test of the whole journey.
CVs and cover letters can be deleted, one version or the whole document.
CV drafts follow a stronger method: the advert's deciding terms first, a headline and summary for the job, achievement lines, projects in order of relevance, a match list, and questions about missing results.
CV drafts now also leave out lines, projects and skills that do not help for the job, list them under "Left out for this job", and refuse stock phrases. The profile keeps everything.
CV drafts have a one-line headline, say what each project is for, and never turn a contribution into a release or ownership that your own line does not state.
CV drafts use GPT-6.2-Sol with medium effort. Other Codex tasks are unchanged.
What Codex left out can be added back with one click, and the preview says how many more lines fit on the page.
References are never on a CV any more, also not on CVs saved earlier. Your profile keeps them.
Choose what a CV starts with: work experience, projects or education. Automatic lets Codex pick for the job. A new draft keeps your photo choice and first section.

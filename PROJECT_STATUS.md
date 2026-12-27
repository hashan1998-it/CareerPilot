# Project status
**Current phase: 01, foundation, in progress.** Phase 00 was approved by the owner on 2026-12-27.

Report: [docs/PHASE_00_FEASIBILITY.md](docs/PHASE_00_FEASIBILITY.md)

## Next steps
1. Owner reviews the report and approves or changes the decisions in section 6.
2. Owner checks the ChatGPT usage page for plan limits and any credit balance.
3. After approval: initialise local Git, then Phase 01 from tasks/BACKLOG.md.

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
Live checks were ad hoc and ran outside the repository; results are in sections 2 to 4 of the report. No automated test suite exists yet.

## Standing notes
Claude Code is the primary developer; Codex is runtime only. Candidate roles will come from the uploaded CV and editable preferences.

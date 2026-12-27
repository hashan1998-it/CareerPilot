# Software requirements
| ID | Requirement | Acceptance |
|---|---|---|
| F01 | Import PDF/DOCX CV; edit extracted profile and preferences | User confirms facts; scanned PDF reports unsupported extraction clearly |
| F02 | Automatic scheduled discovery and manual refresh | Persist run history; isolate connector failures; catch up after restart |
| F03 | Normalize, deduplicate and rank | Preserve source URLs; repeated ingestion does not duplicate jobs |
| F04 | Job list and detail | Title, company, country, city, work mode, source, original URL, dates, salary if known; unknown values explicit |
| F05 | Job analysis | Matched/missing skills, evidence, eligibility, ATS terms, recommendation |
| F06 | Company analysis | Cited research, dates, unknowns and risks |
| F07 | Document studio | Editable CV/resume and cover letter; PDF/DOCX exports; version history |
| F08 | Application guidance | Source-specific checklist; no submission automation |
| F09 | Tracking | Saved, preparing, applied, screening, assessment, interview, offer, accepted, rejected, withdrawn, expired, no response; history and reminders |
| F10 | Interview prep | Role/company questions, STAR prompts, mock text interview, feedback |
| F11 | Settings | Source toggles, schedule, Codex health, backup/restore |
| F12 | Local resilience | Browse and track without AI; graceful errors and restart persistence |
Nonfunctional: localhost binding; accessible keyboard navigation; responsive desktop UI; no secret logging; atomic exports; bounded network timeouts; migrations and backup verification. Proposed target: list 10,000 jobs with paginated queries and responsive filters; measure on actual hardware.

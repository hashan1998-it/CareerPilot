# Implementation backlog
| Phase | Work | Acceptance gate |
|---|---|---|
| 00 | Environment, Codex and portal feasibility | Evidence report; owner approval |
| 01 | Scaffold, migrations, launcher, config | Local health and persistence tests |
| 02 | Navigation, dashboard, reusable UI | Responsive accessible shell |
| 03 | CV import and verified profile | PDF/DOCX fixtures and edit flow |
| 04 | Source adapters, scheduler, import, dedup | Verified live source plus fixture tests |
| 05 | Matching, filters, eligibility | Explainable deterministic scoring |
| 06 | Codex adapter, queue, cache, cancellation | Structured output and failure tests |
| 07 | Job and company reports | Evidence-linked analysis and unknowns |
| 08 | Document editor, versions, exports | Both formats open and facts preserved |
| 09 | Apply checklist, tracker, reminders | Persistent status transitions |
| 10 | Interview questions and mock feedback | Role-specific prep workflow |
| 11 | Security, E2E, backups, install docs | Release gate and owner acceptance |

Owner of implementation: Claude Code. Phase 00 additionally checks Claude Code availability; Phase 06 requires mock injection and isolated runtime execution. No Claude runtime integration.

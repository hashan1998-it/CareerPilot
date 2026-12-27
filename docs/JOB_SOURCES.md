# Discovery connectors
P0: ITPro.lk (https://itpro.lk/), TopJobs (https://www.topjobs.lk/), XpressJobs (https://xpress.jobs/), LinkedIn Jobs (https://www.linkedin.com/jobs/). Investigate ITPro RSS/API/MCP including proposed endpoint https://mcp.itpro.lk/mcp; verify against official docs before use. Prefer RSS/API/public recruitment feeds. LinkedIn: supported alerts or manual import if automated access unavailable. P1: direct employer careers, ikman; P2: optional international sources. All access subject to terms and permission; no CAPTCHA bypass, stealth or unauthorized scraping. Connector contract: discover(cursor)->normalized records + next cursor; fetch_detail(id) optional; health(); rate limit/backoff; persist cursor and run outcome. Preserve provenance and unknown fields. Proposed schedule every 4h, expiry check daily, configurable; catch up on restart. Never infer expiry from one failed fetch. Manual URL/text import fallback. Matching: skills 35%, experience 25%, preferences 15%, education 10%, career alignment 10%, industry 5%; provisional weights, explain score and separate mandatory eligibility (pass/fail/unknown). Do not treat remote as worldwide eligibility.

## Owner source priorities and verified access (2026-12-27)
This table supersedes the source list above. Evidence: PHASE_00_FEASIBILITY.md, sections 4 and 8. "Permitted data extraction" means only after the site gives written permission.

| Source | Priority | Integration | Status |
|---|---|---|---|
| ITPro.lk | P0 | RSS, then MCP search | Automatic; verified live |
| TopJobs | P0 | Manual paste; connector if permitted | Needs written permission |
| XpressJobs | P0 | Manual paste, alert emails; connector if permitted | Terms prohibit scraping |
| LinkedIn Jobs | P0 | Manual paste, alert emails | Automated access prohibited |
| Company career pages | P1 | Greenhouse, Lever and SmartRecruiters public job APIs | Automatic; 75 Sri Lankan postings from 7 employers verified live; more employers wanted |
| ikman Jobs | P1 | Manual paste; connector if permitted | Terms require written permission to copy or store |
| Indeed | P2 | Manual paste, alert emails | No supported job-seeker feed found; robots.txt disallows RSS URLs |
| Remote OK | P2 | Public JSON API | Automatic; link back and name the source |
| We Work Remotely | P2 | Public RSS | Automatic; link back to the source |
| Wellfound | P2 | Manual paste | Terms prohibit copying content by scraping |

Rules: never fetch a manual-only source, including pasted URLs. Alert email import needs separate owner approval for inbox access. Keep remote sources in the international view and never assume Sri Lankan eligibility. Do not send Remote OK descriptions to Codex automatically: its content signals do not grant AI input.

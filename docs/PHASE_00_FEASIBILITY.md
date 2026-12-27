# Phase 00: technical feasibility report

Date: 2026-12-27. Status: **awaiting owner approval**. No application code has been written.

## 1. Verdict

Feasible, with a reduced set of automatic job sources.

| Area | Result |
|---|---|
| Codex as subscription-backed runtime | **Works** (live test), if its built-in tools are explicitly disabled |
| ITPro.lk automatic discovery | **Works** (live test) through a published RSS feed |
| TopJobs automatic discovery | **Blocked** until the owner gets written permission |
| XpressJobs automatic discovery | **Prohibited** by its terms unless permission is granted |
| LinkedIn automatic discovery | **Prohibited** without LinkedIn's express permission |
| Development environment | **Ready**; no paid or missing required tools |

ITPro.lk alone meets the roadmap's release gate of one verified automatic Sri Lankan source. It lists IT and technology roles only, so non-IT vacancies would come from manual import.

## 2. Environment

| Item | Found |
|---|---|
| OS | Windows 11 Home 10.0.26300 |
| Hardware | i5-13450HX, 15.7 GB RAM (2.6 GB free when checked), RTX 3050 6 GB |
| Disk | C: 40 GB free, D: 168.6 GB free |
| Python / uv | 3.12.10 / 0.11.32 |
| Node / npm / pnpm | 26.15.1 / 11.21.3 / 12.29.0 |
| Git / gh | 2.55.0 / 2.102.0 |
| Codex CLI | 0.180.0, logged in using ChatGPT |
| Claude Code | 2.1.358, logged in (development only) |
| Not installed | LibreOffice, Microsoft Word (at the standard path), Java, pandoc, sqlite3 CLI |

None of the missing tools is required. Without Word or LibreOffice, DOCX exports can be checked by re-parsing them, but not by viewing them in a word processor on this machine.

**Backend dependencies:** installed and imported in a throwaway environment: FastAPI 0.168.5, SQLAlchemy 2.1.10, Alembic 1.20.1, APScheduler 3.11.4, HTTPX 0.29.0, python-docx 1.2.0, PyMuPDF 2.3, ReportLab 5.2.0, Pydantic 2.14.4 and pytest 9.2.0. feedparser and BeautifulSoup also imported. PDF and DOCX write/read round trips passed, and SQLite 3.49.1 accepted WAL mode.

**Frontend dependencies:** only registry versions and Node requirements were checked: Vite 8.4.6, React 19.3.1, TypeScript 7.1.2, Tailwind 4.3.5, Vitest 5.1.2 and Playwright 1.66.1. The published Node ranges accept Node 26. They have not been installed or built together.

## 3. Codex runtime

### Tests run (synthetic data only)

| Test | Result |
|---|---|
| `codex login status` | Exit 0, "Logged in using ChatGPT" |
| Job analysis with `--output-schema` | Exit 0 in 8 s, all expected fields returned; 9,996 input and 128 output tokens |
| Prompt injection in the job text | Resisted: did not claim the invented Docker experience (one sample) |
| Not logged in (empty `CODEX_HOME`) | Exit 1, "Not logged in" |
| Unsupported model | Exit 1, `turn.failed` event with a clear message |
| Native `codex.exe` from Python, argument array, allowlisted environment | Works |
| Cancellation by killing the process tree | Stopped in 0.12 s, no completed event |
| Read a text file outside the working directory, shell on | Command rejected before execution |
| **Read an image outside the working directory, shell off** | **Succeeded: isolation gap** |
| Same image, `view_image` and other tools also off | Blocked |

Nine calls reached the service: seven completed, one was cancelled and one was rejected for its model name.

### What this means for the adapter

1. **`--sandbox read-only` is not enough.** `view_image` opened a file outside the task directory. By default Codex also exposed account-connected apps, including tools that can create or publish content. Ignoring the user's config file did not remove them.
2. **Disable tools explicitly**: `shell_tool`, `unified_exec`, `view_image`, `apps`, `plugins`, `browser_use`, `browser_use_external`, `computer_use`, `image_generation`, `goals`, `hooks`, `tool_suggest`, `skill_mcp_dependency_install`, `multi_agent`. Also set `--web-search disabled`, `--ephemeral`, `--ignore-user-config`, `--ignore-rules`, `--no-subagents`, `--no-read-memories` and `approval_policy="never"`.
3. **A few harmless-looking tools remain**, including `apply_patch` and an internal JavaScript executor that reported no filesystem access. Writes through `apply_patch` were not tested. Phase 06 must test that, and must reject any run whose event stream shows a tool call.
4. **Feature names may change between versions.** The adapter should check the CLI version, and AI should stay off on an untested version until the isolation tests pass.
5. **Launch `codex.exe` directly**, not the npm wrapper script, so no command shell is involved.
6. **Run one task at a time.** OpenAI's guidance says not to share one login file across concurrent jobs.

### Entitlement and cost

- OpenAI's pricing page lists `codex exec` and scriptable workflows as available on ChatGPT Plus and Pro. Its automation guidance recommends API keys as the default and describes ChatGPT login as an advanced option for trusted private machines. A personal localhost app is a reasonable fit, but this is my reading, not a guarantee from OpenAI.
- **Cost risk:** once included limits are reached, eligible requests can automatically use credits already on the account. The CLI output did not show the plan, remaining quota or credit balance. The owner should check the usage page.
- The adapter must not pass `CODEX_API_KEY` or `OPENAI_API_KEY`, and must refuse to run unless the login status is ChatGPT.
- Small tasks used about 10,000 to 20,000 input tokens, mostly Codex's own overhead. Caching results and running analysis only on request will matter.
- Quota exhaustion was not triggered. It will be covered with mocks.

## 4. Job sources

### ITPro.lk: approve as the first connector

Three published interfaces work without credentials:

| Interface | Live result | Use |
|---|---|---|
| RSS `https://itpro.lk/rss/all/` | 25 jobs over about 4 days, with full description, readable location and date | **Primary** |
| REST `https://itpro.lk/api/v1/jobs` | 10 jobs, with category and location as numeric codes | Not needed at first |
| MCP `https://mcp.itpro.lk/mcp` | Read-only; latest jobs (up to 20), details and search | Keyword search and backfill |

The RSS page invites users to "build your own job bots or dashboards", and the terms contain no ban on automated reading.

Connector rules:

- Wait at least 10 seconds between requests to `itpro.lk`, and avoid URLs with query strings. The robots.txt grouping is ambiguous, so this follows the strict reading.
- Do not use the highest job ID as the cursor. A November job had a higher ID than one posted on 27 December. Track seen IDs and dates.
- Do not trust MCP page sizes: a request for 5 results returned 50.
- No expiry date was present in the RSS or REST data. Show it as unknown.
- Every 4 hours is frequent enough at the observed volume.

### TopJobs: manual import, and ask for permission

- One category page loaded without a login and showed 93 jobs with opening and closing dates.
- I found no feed or API. A comment in its sitemap says RSS links were removed in October 2025.
- Its terms strictly prohibit "unauthorized use, reproduction, or distribution" of content. They do not mention automated access.
- In the page I checked, the first listings said only "Please refer the vacancy", so descriptions may sit in separate adverts or images.

### XpressJobs: manual import only

- Its terms prohibit using the site to "spider, crawl, or scrape", although robots.txt allows everything.
- **Disclosure:** I found this clause only after fetching robots.txt, the sitemap, the site script, the home page and one job page, plus browser loads of the terms page and that job page. I made no further requests after reading it.

### LinkedIn: manual import only

- Its robots.txt prohibits automated access without express permission. I fetched only that file.
- Job alerts to the owner's own email remain possible outside the app. Reading a mailbox automatically would need separate approval.

## 5. Risks and limitations

| Risk | Severity | Mitigation |
|---|---|---|
| Codex tools reaching personal files or connected accounts | High | Tool lockdown, event-stream check, isolation tests per CLI version |
| Only one automatic source, IT roles only | High | Manual URL/text import; permission requests; evaluate employer career feeds later |
| Unplanned credit use after limits | Medium | Owner checks balance; on-demand analysis, caching, app-side daily cap |
| Prompt injection in job text | Medium | No tools, schema validation, facts checked against the verified profile |
| CV data sent to OpenAI | Medium | Explicit consent, minimum fields, no contact details unless needed |
| Personal contact details in job adverts | Medium | Keep live payloads out of Git; synthetic fixtures only |
| Low free memory | Low | Leave out Sentence Transformers at first |
| PyMuPDF licence (AGPL or commercial) | Low | Suitable for personal use; review before distributing the app |

Not tested: quota exhaustion, long-term login renewal, output quality on realistic CVs, a combined frontend build, and writes through `apply_patch`.

## 6. Recommended decisions

1. Approve Codex CLI as the runtime, with the lockdown in section 3.
2. Approve ITPro.lk RSS as the first automatic connector, with MCP for search.
3. Ship TopJobs, XpressJobs and LinkedIn as manual import. For XpressJobs and LinkedIn, manual import means pasted text, with the URL stored but not fetched. Use the same rule for TopJobs until permission arrives.
4. Start with rule-based matching and leave Sentence Transformers out of the first version.
5. Keep the documented architecture otherwise unchanged.
6. Initialise a local Git repository at the start of Phase 01. Nothing will be pushed.

## 7. Evidence

Codex:
- https://learn.chatgpt.com/docs/non-interactive-mode
- https://learn.chatgpt.com/docs/auth
- https://learn.chatgpt.com/docs/auth/ci-cd-auth
- https://learn.chatgpt.com/docs/pricing

Job sources:
- https://itpro.lk/robots.txt, https://itpro.lk/rss/, https://itpro.lk/developer/, https://itpro.lk/llms.txt, https://itpro.lk/terms-of-use/
- https://www.topjobs.lk/TandC.htm, https://www.topjobs.lk/sitemap.xml
- https://xpress.jobs/termsconditions, https://xpress.jobs/robots.txt
- https://www.linkedin.com/robots.txt

Hardened command used in the isolation test:

```text
codex exec --ignore-user-config --ignore-rules --ephemeral --skip-git-repo-check
  -s read-only --web-search disabled --no-subagents --no-read-memories --effort low
  --disable shell_tool --disable unified_exec --disable view_image --disable plugins
  --disable apps --disable browser_use --disable browser_use_external
  --disable computer_use --disable image_generation --disable goals --disable hooks
  --disable tool_suggest --disable skill_mcp_dependency_install --disable multi_agent
  -c approval_policy="never" -C <isolated dir> --output-schema <schema> -o <file> --json -
```

The CLI marks `-c` as deprecated, so the approval setting may need another form in later versions.

## 8. Addendum: owner source priorities (2026-12-27)

The owner supplied a prioritised source list, recorded in [JOB_SOURCES.md](JOB_SOURCES.md). The additional sources were checked the same day. This section updates the source recommendations in section 6.

| Source | Evidence | Result |
|---|---|---|
| Remote OK | `https://remoteok.com/api` returned 100 jobs; its API terms ask for a link back and source credit | Automatic |
| We Work Remotely | `https://weworkremotely.com/remote-jobs.rss` returned 100 jobs with expiry dates; "Anyone can use the feed" with links back | Automatic |
| Company career pages | Greenhouse, Lever and SmartRecruiters job APIs each returned data without a key, using vendor or demo boards | Automatic, per employer |
| ikman | robots.txt and `llms.txt` welcome AI assistants, but https://ikman.lk/en/terms forbids copying or storing material without written permission | Ask permission |
| Indeed | robots.txt disallows RSS URLs; no job-seeker feed found. A keyword search of https://www.indeed.com/legal found no explicit scraping clause | Manual or alerts |
| Wellfound | https://wellfound.com/terms prohibits copying content through "scraping" | Manual |

No Sri Lankan employer board has been identified or tested. None of the 100 Remote OK jobs sampled mentioned Sri Lanka, and many were limited to other countries. Himalayas and Jobicy also offer job APIs that responded live, but they are not on the owner's list. Jobicy's newer API includes a paid wallet option, which would need to be avoided.

## 9. Addendum: existing repositories and Sri Lankan employer feeds (2026-12-27)

Public repositories that scrape XpressJobs, TopJobs, ikman, LinkedIn and Wellfound were read, not run. They use undocumented site endpoints, page parsing or automated browsers. None of the material read showed permission from a site. One (`dominiquevienne/claude-job-hunt`) turned its XpressJobs reader off by default after reading the site's terms. This does not change the access decisions in section 8.

The employer list in `shaqeeqkhan/Sri-Lankan-Job-Agent` was checked live against the public job APIs. It replaces the section 8 statement that no Sri Lankan employer feed had been tested.

| Employer | System | Sri Lankan postings |
|---|---|---|
| Dijital Team | Lever | 33 |
| IFS | SmartRecruiters | 32 |
| Navitas | SmartRecruiters | 4 |
| Q4 | SmartRecruiters | 2 |
| INFUSE | Greenhouse | 2 |
| FreeBalance | Lever | 1 |
| Bosch | SmartRecruiters | 1 |

Total: 75. RWS TrainAI returned none and Welo Global timed out in this check. Some postings are old (one dates from January 2025), so show the posting date and flag old ones. The same repository lists LSEG, Sysco LABS, JLL, PwC and Unilever on Workday; Workday access terms have not been checked and nothing was fetched.

# Known issues
Details: docs/PHASE_00_FEASIBILITY.md.
- Codex `view_image` can read files outside the task directory unless disabled, even with the read-only sandbox.
- Codex exposes account-connected apps by default; the adapter must disable them.
- Codex plan limits and credit balance are not visible from the CLI output tested. Existing credits may be used after limits are reached.
- Codex `apply_patch` remains available after lockdown; write blocking is untested.
- TopJobs, XpressJobs, LinkedIn, ikman, Indeed and Wellfound have no confirmed automatic access at present.
- Employer job feeds include old postings; Workday employers are unverified. See report section 9.
- ITPro.lk covers IT and technology roles only, and its RSS and REST data have no expiry date.
- Starlette warns that `httpx` support in its test client is deprecated; tests still pass.
- CV import has only been tested with synthetic CVs. Unusual layouts can put details in the wrong field, so the user must check the draft.
- Scanned CVs are refused with an explanation; there is no text recognition for images.
- Section headings are recognised in English only.

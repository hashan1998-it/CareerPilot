# CareerPilot AI
Personal, local-first job search assistant for one user, with Sri Lanka as the first market. It runs only on this computer.

**Status:** Release 1 is built and waits for the owner's acceptance. See [PROJECT_STATUS.md](PROJECT_STATUS.md).

## Install and start (Windows)
You need [uv](https://docs.astral.sh/uv/) and Node.js 22.12 or newer (24 or 26 also work).

1. Run `setup.cmd` once. It needs the internet and takes a minute or so.
2. Run `start.cmd`. CareerPilot opens at http://127.0.0.1:8765.
3. Keep the window open while you use CareerPilot. Press Ctrl+C in it, or close it, to stop.

**After an update:** close the CareerPilot window, then run `setup.cmd` and `start.cmd`. Your database is backed up before it is changed.

### Codex (optional)
Reports, drafts, interview questions and feedback need the Codex CLI and a ChatGPT plan that includes it. Everything else works without it.

1. Install the tested version: `npm install -g @openai/codex@0.180.0`. Other versions stay blocked until they have been checked.
2. Run `codex login` and sign in with ChatGPT.
3. Turn Codex on in CareerPilot's Settings. You can also set a daily limit there.

Nothing is sent to Codex until you press a button that says so.

## First steps
1. **Profile:** import your CV (PDF or Word), check every detail and save. Then set your job preferences.
2. **Discover Jobs:** jobs are found by themselves while CareerPilot runs. Open one to see its score, reports, documents, checklist and interview practice.
3. **Applications:** follow what you applied for. CareerPilot never applies for you.
4. **Settings, Backups:** make a backup now and then, and copy it to another place.

## Your data
Everything is stored in `%LOCALAPPDATA%\CareerPilot`, outside this folder:

- `careerpilot.db`: the database with your profile, jobs, documents and notes
- `backups`: copies made by you, and by CareerPilot before an update or a restore
- `logs`: log files, without your personal details

The files are not encrypted, so turn on Windows device encryption or BitLocker if you can.

**Restore a backup:** choose it in Settings, then close CareerPilot and start it again. If CareerPilot does not start because the database is damaged, run `start.cmd --restore newest`.

**Move to another PC:** make a backup and copy the file. Install CareerPilot on the other PC, start it once, put the file into its `backups` folder and restore it in Settings.

**Remove everything:** close CareerPilot, then delete `%LOCALAPPDATA%\CareerPilot` and this folder. That also deletes your backups.

## If something goes wrong
| What you see | What to do |
|---|---|
| "An older copy of CareerPilot is still running" | Close the other CareerPilot window, then start again |
| "Port 8765 is in use by another program" | Close that program, or set `CAREERPILOT_PORT` to another number |
| "The interface has not been built" | Run `setup.cmd` |
| "The database cannot be read" | Restart the PC. If it stays, run `start.cmd --restore newest` |
| "CareerPilot was updated while it was running" | Close its window and start it again |
| A job source shows a failure | It is tried again by itself. The other sources go on working |

## Configuration
These optional environment variables are read at startup:

| Variable | Default | Purpose |
|---|---|---|
| `CAREERPILOT_PORT` | `8765` | Local port, 1024 to 65535 |
| `CAREERPILOT_DATA_DIR` | `%LOCALAPPDATA%\CareerPilot` | Data folder |
| `CAREERPILOT_DEV_ORIGINS` | none | Extra browser origins for development only |

The app always binds to `127.0.0.1`; this cannot be changed.

## Development
- `python check.py` runs every lint, type, test and build check. The browser tests need Microsoft Edge.
- For live reload, set `CAREERPILOT_DEV_ORIGINS=http://127.0.0.1:5173`, run `start.cmd --no-browser`, then run `npm run dev` in `frontend`.
- After changing `backend/careerpilot/models.py`, run `.venv\Scripts\python make_migration.py "message" 0002` in `backend` (use the next number) and review the generated file.

Specifications are in `docs/` and the backlog is in `tasks/`. Claude Code is the development agent. The Codex CLI is the only AI provider of the app. It is off until you turn it on in Settings.

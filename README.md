# CareerPilot AI
Personal, local-first job search assistant for one user, with Sri Lanka as the first market. It runs only on this computer.

**Status:** the foundation, app shell, CV import, profile, job discovery, match scores, the Codex connection, job and company reports, CVs and cover letters, application tracking and interview practice (Phases 01 to 10) are built. The release checks, backups and final install guide (Phase 11) are not done yet. See [PROJECT_STATUS.md](PROJECT_STATUS.md).

## Install and start (Windows)
You need [uv](https://docs.astral.sh/uv/) and Node.js 22.12 or newer (24 or 26 also work).

1. Run `setup.cmd` once, and again after each update.
2. Run `start.cmd`. CareerPilot opens at http://127.0.0.1:8765.
   After an update, close the CareerPilot window first, then run `setup.cmd` and `start.cmd`.
3. Press Ctrl+C in the window to stop it.

## Your data
Everything is stored in `%LOCALAPPDATA%\CareerPilot`, outside this folder:

- `careerpilot.db`: the database
- `backups`: automatic copies made before a database upgrade
- `logs`: log files

The files are not encrypted, so turn on Windows device encryption or BitLocker if you can.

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

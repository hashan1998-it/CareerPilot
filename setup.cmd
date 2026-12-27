@echo off
rem Installs CareerPilot's local dependencies and builds the interface. Safe to run again.
setlocal
cd /d "%~dp0"
where uv >nul 2>nul || (echo uv is missing. Install it from https://docs.astral.sh/uv/ and run setup again.& exit /b 1)
where npm >nul 2>nul || (echo Node.js 22.12 or newer is missing. Install it from https://nodejs.org/ and run setup again.& exit /b 1)
uv sync --frozen --project backend || exit /b 1
call npm --prefix frontend ci --no-fund --no-audit || exit /b 1
call npm --prefix frontend run build || exit /b 1
echo.
echo Setup is complete. Run start.cmd to open CareerPilot.

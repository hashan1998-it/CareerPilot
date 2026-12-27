@echo off
rem Starts CareerPilot and opens it in the default browser.
setlocal
if not exist "%~dp0backend\.venv\Scripts\python.exe" (echo Run setup.cmd first.& exit /b 1)
"%~dp0backend\.venv\Scripts\python.exe" -m careerpilot %*
if errorlevel 1 pause

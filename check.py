"""Quality gate: python check.py runs every lint, type, test and build check in parallel."""

import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent
SCRIPTS = ROOT / "backend/.venv/Scripts"
NPM = shutil.which("npm") or "npm"
PYTEST = [SCRIPTS / "python.exe", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
CHECKS = {
    "backend lint": ("backend", [SCRIPTS / "ruff.exe", "check", "."]),
    "backend format": ("backend", [SCRIPTS / "ruff.exe", "format", "--check", "."]),
    "backend types": ("backend", [SCRIPTS / "mypy.exe"]),
    "backend tests": ("backend", [*PYTEST, "--ignore=tests/test_launcher.py"]),
    "launcher tests": ("backend", [*PYTEST, "tests/test_launcher.py"]),
    "frontend lint": ("frontend", [NPM, "run", "-s", "lint"]),
    "frontend types": ("frontend", [NPM, "run", "-s", "typecheck"]),
    "frontend tests": ("frontend", [NPM, "run", "-s", "test"]),
    "build and browser tests": ("frontend", [NPM, "run", "-s", "e2e"]),
}


def run(name: str) -> bool:
    folder, command = CHECKS[name]
    start = time.monotonic()
    result = subprocess.run(
        [str(part) for part in command],
        cwd=ROOT / folder, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )  # fmt: skip
    ok = result.returncode == 0
    report = f"{'PASS' if ok else 'FAIL'}  {name} ({time.monotonic() - start:.1f}s)"
    print(report if ok else f"{report}\n{result.stdout}{result.stderr}", flush=True)
    return ok


sys.stdout.reconfigure(errors="replace")  # Failure output can contain any character.
with ThreadPoolExecutor(4) as pool:
    results = list(pool.map(run, CHECKS))
sys.exit(0 if all(results) else 1)

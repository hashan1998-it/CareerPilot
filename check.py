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
DOCUMENT_TESTS = ["tests/test_documents.py"]
AI_TESTS = ["tests/test_ai_tasks.py", "tests/test_codex.py", "tests/test_reports.py", "tests/test_interviews.py"]
JOB_TESTS = ["tests/test_applications.py", "tests/test_discovery.py", "tests/test_matching.py", "tests/test_match_service.py"]
LAUNCHER_TESTS = ["tests/test_launcher.py"]
PYTEST = [SCRIPTS / "python.exe", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
CHECKS = {
    "backend lint": ("backend", [SCRIPTS / "ruff.exe", "check", "."]),
    "backend format": ("backend", [SCRIPTS / "ruff.exe", "format", "--check", "."]),
    "backend types": ("backend", [SCRIPTS / "mypy.exe"]),
    # Every test file that is not named above runs here, so a new one is never forgotten.
    "backend tests": (
        "backend",
        [*PYTEST, *(f"--ignore={name}" for name in AI_TESTS + JOB_TESTS + DOCUMENT_TESTS + LAUNCHER_TESTS)],
    ),
    "job tests": ("backend", [*PYTEST, *JOB_TESTS]),
    "AI tests": ("backend", [*PYTEST, *AI_TESTS]),
    "document tests": ("backend", [*PYTEST, *DOCUMENT_TESTS]),
    "launcher tests": ("backend", [*PYTEST, *LAUNCHER_TESTS]),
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

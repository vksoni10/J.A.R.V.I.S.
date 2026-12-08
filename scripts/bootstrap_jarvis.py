#!/usr/bin/env python3
"""JARVIS Step 2: create the project skeleton and tooling.

Run it from the folder where you want the JARVIS folder to appear:

    python bootstrap_jarvis.py                # create everything and set up tooling
    python bootstrap_jarvis.py --files-only   # only create folders and files
    python bootstrap_jarvis.py --dir MyJarvis # use another folder name

What it does (and never overwrites a file that already exists):
  1. creates the folder tree and starter config files
  2. runs git init
  3. creates a private Python environment (.venv)
  4. installs the base libraries and developer tools
  5. installs pre-commit checks
  6. runs the tests and the linter once
  7. makes the first commit and tags it step-02

Uses only the Python standard library.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

# --------------------------------------------------------------------------
# Layout
# --------------------------------------------------------------------------
PY_PACKAGES = [
    "backend/app",
    "backend/app/api",
    "backend/app/agents",
    "backend/app/llm",
    "backend/app/rag",
    "backend/app/rag/graph",
    "backend/app/memory",
    "backend/app/voice",
    "backend/app/internet",
    "backend/app/mcp",
    "backend/app/tools",
    "backend/app/automation",
    "backend/app/database",
    "backend/app/services",
    "backend/app/security",
    "backend/app/monitoring",
    "backend/app/algorithms",
    "backend/app/utils",
]
PLAIN_DIRS = [
    "backend/tests/eval",
    "backend/tests/fixtures",
    "backend/uploads",
    "backend/generated_reports",
    "backend/logs",
    "backend/plugins",
    "backend/exports",
    "mcp_servers",
    "scripts",
    "docs/adr",
    ".github/workflows",
    "data/sqlite",
    "data/chromadb",
    "data/memories",
    "data/documents",
    "data/images",
    "data/exports",
    "data/backups",
    "models/embeddings",
    "models/whisper",
    "models/piper",
]
KEEP_IN_GIT = [
    "backend/tests/fixtures",
    "backend/tests/eval",
    "mcp_servers",
    "docs/adr",
    ".github/workflows",
]

FILES: dict[str, str] = {}

FILES[".gitignore"] = """\
# Secrets and local configuration
.env
.env.*
!.env.example

# Python
.venv/
__pycache__/
*.py[cod]
.pytest_cache/
.mypy_cache/
.ruff_cache/
*.egg-info/
.coverage
htmlcov/

# Node
node_modules/
dist/

# Local runtime data and models (never commit)
data/
models/
backend/logs/
backend/uploads/
backend/exports/
backend/generated_reports/
backend/plugins/

# Editors and OS
.idea/
.DS_Store
Thumbs.db
"""

FILES["backend/.env.example"] = """\
# Copy this file to .env and adjust. Never commit .env.
APP_NAME=JARVIS
APP_ENV=development
BACKEND_HOST=127.0.0.1
BACKEND_PORT=8000
FRONTEND_PORT=5173
ALLOWED_ORIGINS=http://127.0.0.1:5173

OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b
MODEL_KEEP_ALIVE=10m
REQUEST_TIMEOUT_SECONDS=15

DATABASE_URL=sqlite:///./data/sqlite/jarvis.db
CHROMA_PERSIST_DIRECTORY=./data/chromadb
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
WHISPER_MODEL=base
TTS_ENGINE=piper
WAKE_WORD=hey_jarvis

LOG_LEVEL=INFO
SESSION_EXPIRY_MINUTES=480
MAX_UPLOAD_MB=50
ALLOWED_DIRECTORIES=
ALLOWED_APPLICATIONS=

ENABLE_VOICE=true
ENABLE_INTERNET=true
ENABLE_LONG_TERM_MEMORY=true
REQUIRE_APPROVAL_FOR_SENSITIVE_ACTIONS=true
ENABLE_COMPUTER_AGENT=false
ENABLE_PYAUTOGUI=false

# Extended features (all optional, off or limited by default)
ENABLE_KNOWLEDGE_GRAPH=true
ENABLE_WATCH_FOLDERS=false
WATCHED_DIRECTORIES=
ENABLE_PROACTIVE_SUGGESTIONS=true
MAX_SUGGESTIONS_PER_DAY=5
SUGGESTION_QUIET_HOURS=22:00-08:00
ENABLE_VISION=false
VISION_MODEL=gemma3:4b
ENABLE_PLUGINS=false
PLUGIN_DIRECTORY=./backend/plugins
RAM_WARN_THRESHOLD_PERCENT=80
MODEL_IDLE_UNLOAD_MINUTES=10
EXPORT_DIRECTORY=./data/exports
MAX_IMAGE_MB=10
"""

FILES["backend/requirements.txt"] = """\
# Direct runtime dependencies. Later steps add more (see the build plan).
# After installing, a full lock file is written to requirements.lock.txt.
fastapi
uvicorn[standard]
pydantic-settings
python-dotenv
httpx
"""

FILES["backend/requirements-dev.txt"] = """\
# Developer tools: tests, linting, typing, commit checks.
-r requirements.txt
pytest
pytest-asyncio
ruff
mypy
pre-commit
"""

FILES["backend/pyproject.toml"] = """\
[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP", "SIM"]

[tool.mypy]
python_version = "3.12"
check_untyped_defs = true
ignore_missing_imports = true
warn_unused_ignores = true

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
asyncio_mode = "auto"
"""

FILES[".pre-commit-config.yaml"] = """\
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v5.0.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
      - id: check-added-large-files
        args: ["--maxkb=1000"]
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.12.0
    hooks:
      - id: ruff
        args: ["--fix"]
      - id: ruff-format
"""

FILES["backend/app/__init__.py"] = '"""JARVIS backend application."""\n'

FILES["backend/tests/test_smoke.py"] = '''\
"""Smoke test: the environment and package layout are sound."""
import importlib
import sys


def test_python_version() -> None:
    assert sys.version_info >= (3, 11)


def test_app_package_importable() -> None:
    assert importlib.import_module("app") is not None


def test_subpackages_importable() -> None:
    for name in ("api", "agents", "llm", "rag", "memory", "voice", "internet", "mcp",
                 "tools", "automation", "database", "services", "security", "monitoring",
                 "algorithms", "utils"):
        assert importlib.import_module(f"app.{name}") is not None
'''

FILES["docs/benchmarks.md"] = """\
# Benchmarks

Record every measurement here. Quote only measured numbers in the README.

Hardware: [CPU, RAM, GPU, OS]. Date: [fill in].

## Model speed (from check_prereqs.py --smoke)

| Model | Size on disk | Load time (s) | Tokens per second | Notes |
| --- | --- | --- | --- | --- |
| qwen3:4b | | | | reasoning model; thinking disabled for the test |
| qwen2.5:3b | | | | |

## RAM per component (Step 13)

| Component | RAM (GB) | Notes |
| --- | --- | --- |

## Latency (Steps 6, 14)

| Measure | Result | Target |
| --- | --- | --- |
| First token | | under 2 s |
| First audio | | under 3 s |
"""

FILES["README.md"] = """\
# JARVIS

Just A Rather Very Intelligent System: a local-first personal AI assistant.
Status: under construction. See docs/ for the plan.

## Build progress

- [x] Step 1: machine and models ready
- [x] Step 2: project skeleton and tooling
- [ ] Step 3: backend foundation

## Setup (Windows PowerShell)

    .venv\\Scripts\\Activate.ps1
    cd backend
    pytest
    ruff check .
"""

# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
results: list[tuple[str, str]] = []


def say(status: str, msg: str) -> None:
    print(f"[ {status} ] {msg}")
    results.append((status, msg))


def run(cmd: list[str], cwd: Path, check_name: str, timeout: int = 900) -> bool:
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        say("FAIL", f"{check_name}: {exc}")
        return False
    if proc.returncode != 0:
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-6:]
        say("FAIL", f"{check_name} (exit {proc.returncode})")
        for line in tail:
            print("         " + line)
        return False
    say("PASS", check_name)
    return True


def write_file(root: Path, rel: str, content: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        say("SKIP", f"{rel} already exists")
        return
    path.write_text(content, encoding="utf-8", newline="\n")


def venv_python(root: Path) -> Path:
    scripts = root / ".venv" / ("Scripts" if os.name == "nt" else "bin")
    return scripts / ("python.exe" if os.name == "nt" else "python")


# --------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------
def create_files(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for pkg in PY_PACKAGES:
        d = root / pkg
        d.mkdir(parents=True, exist_ok=True)
        init = d / "__init__.py"
        if not init.exists() and pkg != "backend/app":
            init.write_text("", encoding="utf-8")
    for d in PLAIN_DIRS:
        (root / d).mkdir(parents=True, exist_ok=True)
    for d in KEEP_IN_GIT:
        keep = root / d / ".gitkeep"
        if not keep.exists():
            keep.write_text("", encoding="utf-8")
    for rel, content in FILES.items():
        write_file(root, rel, content)
    # copy the Step 1 checker into scripts/ if it is nearby
    here = Path(__file__).resolve().parent
    for candidate in (here / "check_prereqs.py", Path.cwd() / "check_prereqs.py"):
        if candidate.exists() and not (root / "scripts" / "check_prereqs.py").exists():
            shutil.copy2(candidate, root / "scripts" / "check_prereqs.py")
            break
    n_dirs = sum(1 for p in root.rglob("*") if p.is_dir())
    n_files = sum(1 for p in root.rglob("*") if p.is_file())
    say("PASS", f"created folder tree ({n_dirs} folders, {n_files} files) in {root}")


def setup_tooling(root: Path, skip_install: bool) -> None:
    git = shutil.which("git")
    if not git:
        say("FAIL", "git not found; install Git and rerun")
        return
    if (root / ".git").exists():
        say("SKIP", "git repository already exists")
    else:
        run([git, "init", "-b", "main"], root, "git init")
    if skip_install:
        say("SKIP", "dependency installation (skipped by request)")
    else:
        py = venv_python(root)
        if not py.exists():
            if not run(
                [sys.executable, "-m", "venv", ".venv"],
                root,
                "create virtual environment",
            ):
                return
        else:
            say("SKIP", "virtual environment already exists")
        run([str(py), "-m", "pip", "install", "--upgrade", "pip"], root, "upgrade pip")
        installed = run(
            [str(py), "-m", "pip", "install", "-r", "backend/requirements-dev.txt"],
            root,
            "install libraries and developer tools",
        )
        if installed:
            lock = subprocess.run(
                [str(py), "-m", "pip", "freeze"],
                cwd=root,
                capture_output=True,
                text=True,
            )
            (root / "backend" / "requirements.lock.txt").write_text(lock.stdout, encoding="utf-8")
            say("PASS", "wrote backend/requirements.lock.txt")
            run(
                [str(py), "-m", "pre_commit", "install"],
                root,
                "install pre-commit hook",
            )
            run(
                [str(py), "-m", "pre_commit", "autoupdate"],
                root,
                "update pre-commit hook versions",
            )
            ok_tests = run([str(py), "-m", "pytest", "-q"], root / "backend", "run tests")
            ok_lint = run([str(py), "-m", "ruff", "check", "."], root / "backend", "run linter")
            if not (ok_tests and ok_lint):
                say("WARN", "tests or linter failed; fix before committing")
                return
            # let the hooks tidy files once, then commit
            subprocess.run(
                [str(py), "-m", "pre_commit", "run", "--all-files"],
                cwd=root,
                capture_output=True,
            )
    run([git, "add", "-A"], root, "stage files")
    if run(
        [git, "commit", "-m", "Step 2: project skeleton and tooling"],
        root,
        "first commit",
    ):
        run([git, "tag", "step-02"], root, "tag step-02")
    else:
        say(
            "WARN",
            "commit failed; if Git asks who you are, set user.name and user.email, then run git commit again",
        )


def main() -> int:
    ap = argparse.ArgumentParser(description="JARVIS Step 2 bootstrap")
    ap.add_argument("--dir", default="JARVIS", help="folder to create (default JARVIS)")
    ap.add_argument("--files-only", action="store_true", help="only create folders and files")
    ap.add_argument("--skip-install", action="store_true", help="skip venv and pip install")
    args = ap.parse_args()

    root = Path.cwd() / args.dir
    print(f"JARVIS Step 2 - bootstrap in {root}\n")
    create_files(root)
    if not args.files_only:
        setup_tooling(root, args.skip_install)

    fails = [m for s, m in results if s == "FAIL"]
    print(f"\nSummary: {len(fails)} failure(s).")
    if fails:
        print("Failed steps:")
        for m in fails:
            print(f"  - {m}")
        return 1
    print("\nNext: open the folder in VS Code and activate the environment:")
    print(f"  cd {args.dir}")
    print("  .venv\\Scripts\\Activate.ps1")
    print("Then continue with Step 3 (backend foundation).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

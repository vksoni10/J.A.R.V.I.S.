"""Start the JARVIS web interface:  python scripts/start_frontend.py

Run the backend first (python scripts/start_backend.py), then open http://127.0.0.1:5173
"""

import shutil
import subprocess
import sys
from pathlib import Path

FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"


def main() -> int:
    npm = shutil.which("npm")
    if npm is None:
        print("npm was not found. Install Node.js (the LTS version) and reopen the terminal.")
        return 1
    if not (FRONTEND_DIR / "node_modules").exists():
        print("First run: installing the web interface's packages (this takes a minute)...")
        installed = subprocess.run([npm, "install"], cwd=FRONTEND_DIR, check=False)
        if installed.returncode != 0:
            return installed.returncode
    print("\nOpen http://127.0.0.1:5173 in your browser (use 127.0.0.1, not localhost).\n")
    return subprocess.run([npm, "run", "dev"], cwd=FRONTEND_DIR, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())

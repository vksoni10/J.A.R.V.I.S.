#!/usr/bin/env python3
"""JARVIS Step 1: verify that this machine is ready.

Usage:
    python check_prereqs.py            # check tools, RAM, disk, Ollama and the model
    python check_prereqs.py --smoke    # also run one short generation and report speed
    python check_prereqs.py --model llama3.2:3b --smoke

Uses only the Python standard library, so it runs before any packages are installed.
Exit code 0 = no failures (warnings are allowed), 1 = at least one failure.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

OLLAMA_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b")

results: list[tuple[str, str, str]] = []  # (status, name, detail)


def record(status: str, name: str, detail: str = "") -> None:
    results.append((status, name, detail))
    tag = {
        "PASS": "[ PASS ]",
        "WARN": "[ WARN ]",
        "FAIL": "[ FAIL ]",
        "INFO": "[ INFO ]",
    }[status]
    print(f"{tag} {name}" + (f" - {detail}" if detail else ""))


def run(cmd: list[str], timeout: int = 15) -> str | None:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (out.stdout or out.stderr).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def parse_version(text: str | None) -> tuple[int, int, int] | None:
    if not text:
        return None
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)


def check_python() -> None:
    v = sys.version_info
    ver = f"{v.major}.{v.minor}.{v.micro}"
    if (v.major, v.minor) < (3, 11):
        record(
            "FAIL",
            "Python",
            f"{ver} found; 3.11 or newer is required (3.12 recommended)",
        )
    elif (v.major, v.minor) >= (3, 14):
        record(
            "WARN",
            "Python",
            f"{ver} found; some AI libraries may not support it yet - 3.12 is the safest choice",
        )
    elif (v.major, v.minor) == (3, 13):
        record(
            "WARN",
            "Python",
            f"{ver} found; works for many libraries but 3.12 is the safest choice",
        )
    else:
        record("PASS", "Python", ver)
    bits = 64 if sys.maxsize > 2**32 else 32
    if bits != 64:
        record(
            "FAIL",
            "Python architecture",
            "32-bit Python detected; install 64-bit Python",
        )


def check_node() -> None:
    exe = shutil.which("node")
    if not exe:
        record("FAIL", "Node.js", "not found; install the LTS version")
        return
    ver = parse_version(run([exe, "--version"]))
    if not ver:
        record("WARN", "Node.js", "found but version could not be read")
    elif ver[0] < 18:
        record(
            "FAIL",
            "Node.js",
            f"{ver[0]}.{ver[1]}.{ver[2]} is too old; install the current LTS",
        )
    elif (ver[0], ver[1]) < (20, 19):
        record(
            "WARN",
            "Node.js",
            f"{ver[0]}.{ver[1]}.{ver[2]}; the current Vite needs 20.19+ or 22.12+ - upgrade to LTS",
        )
    else:
        record("PASS", "Node.js", f"{ver[0]}.{ver[1]}.{ver[2]}")
    npm = shutil.which("npm")
    record(
        "PASS" if npm else "FAIL",
        "npm",
        (run([npm, "--version"]) or "") if npm else "not found (comes with Node.js)",
    )


def check_git() -> None:
    exe = shutil.which("git")
    if not exe:
        record("FAIL", "Git", "not found; install Git")
        return
    record("PASS", "Git", (run([exe, "--version"]) or "").replace("git version ", ""))
    name = run([exe, "config", "--global", "user.name"])
    email = run([exe, "config", "--global", "user.email"])
    if not name or not email:
        record(
            "WARN",
            "Git identity",
            "set it with: git config --global user.name 'Your Name' and user.email 'you@example.com'",
        )


def total_ram_gb() -> float | None:
    system = platform.system()
    try:
        if system == "Windows":

            class MEMSTATUS(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            m = MEMSTATUS()
            m.dwLength = ctypes.sizeof(MEMSTATUS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))  # type: ignore[attr-defined]
            return m.ullTotalPhys / 1024**3
        if system == "Linux":
            with open("/proc/meminfo") as fh:
                for line in fh:
                    if line.startswith("MemTotal"):
                        return int(line.split()[1]) / 1024**2
        if system == "Darwin":
            out = run(["sysctl", "-n", "hw.memsize"])
            return int(out) / 1024**3 if out else None
    except Exception:
        return None
    return None


def check_hardware() -> None:
    record(
        "INFO",
        "Operating system",
        f"{platform.system()} {platform.release()} ({platform.machine()})",
    )
    if platform.system() != "Windows":
        record(
            "INFO",
            "Platform note",
            "Windows is the primary target; other systems are best-effort",
        )
    ram = total_ram_gb()
    if ram is None:
        record("WARN", "RAM", "could not be detected")
    elif ram < 8:
        record("FAIL", "RAM", f"{ram:.1f} GB; at least 8 GB is needed for small models")
    elif ram < 16:
        record(
            "WARN",
            "RAM",
            f"{ram:.1f} GB; fine for 3B models, 16 GB recommended for voice plus RAG together",
        )
    else:
        record("PASS", "RAM", f"{ram:.1f} GB")
    free_gb = shutil.disk_usage(os.getcwd()).free / 1024**3
    if free_gb < 10:
        record(
            "FAIL",
            "Free disk",
            f"{free_gb:.1f} GB; at least 10 GB needed, 20 GB recommended",
        )
    elif free_gb < 20:
        record(
            "WARN",
            "Free disk",
            f"{free_gb:.1f} GB; 20 GB recommended for several models",
        )
    else:
        record("PASS", "Free disk", f"{free_gb:.1f} GB")
    cores = os.cpu_count() or 0
    record("PASS" if cores >= 4 else "WARN", "CPU cores", str(cores))


def http_json(path: str, payload: dict | None = None, timeout: int = 10) -> dict | None:
    url = OLLAMA_URL.rstrip("/") + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None


def model_installed(model: str, names: list[str]) -> bool:
    return model in names or (":" not in model and f"{model}:latest" in names)


def check_ollama(model: str) -> bool:
    exe = shutil.which("ollama")
    if not exe:
        record(
            "FAIL",
            "Ollama",
            "command not found; install Ollama, then reopen the terminal",
        )
    else:
        record("PASS", "Ollama CLI", (run([exe, "--version"]) or "").strip())
    tags = http_json("/api/tags")
    if tags is None:
        record(
            "FAIL",
            "Ollama server",
            f"not reachable at {OLLAMA_URL}; start the Ollama app or run: ollama serve",
        )
        return False
    record("PASS", "Ollama server", f"reachable at {OLLAMA_URL}")
    names = [m.get("name", "") for m in tags.get("models", [])]
    record("INFO", "Installed models", ", ".join(names) if names else "none yet")
    if model_installed(model, names):
        record("PASS", f"Model {model}", "installed")
        return True
    record("FAIL", f"Model {model}", f"not installed; run: ollama pull {model}")
    return False


def smoke_test(model: str) -> None:
    print(
        f"\nRunning a short generation with {model} (the first call loads the model and can take a minute)..."
    )
    payload = {
        "model": model,
        "prompt": "Reply with one short friendly sentence.",
        "stream": False,
        "options": {"num_predict": 60},
    }
    t0 = time.perf_counter()
    # Reasoning models (for example qwen3) spend tokens "thinking" first; ask Ollama not to.
    out = http_json("/api/generate", {**payload, "think": False}, timeout=300)
    if out is None:
        out = http_json(
            "/api/generate", payload, timeout=300
        )  # model may not accept the think option
    wall = time.perf_counter() - t0
    if not out or "response" not in out:
        record("FAIL", "Smoke test", "no response from the model")
        return
    text = out["response"].strip().replace("\n", " ")
    if text:
        record("PASS", "Smoke test reply", text[:120])
    elif out.get("thinking"):
        record(
            "WARN",
            "Smoke test reply",
            "empty; the model produced only reasoning text. Reasoning models are slower for chat and voice",
        )
    else:
        record("WARN", "Smoke test reply", "empty reply")
    ns = 1e9
    load_s = out.get("load_duration", 0) / ns
    ev_count = out.get("eval_count", 0)
    ev_s = out.get("eval_duration", 0) / ns
    prompt_s = out.get("prompt_eval_duration", 0) / ns
    tps = ev_count / ev_s if ev_s else 0.0
    record("INFO", "Model load time", f"{load_s:.1f} s")
    record("INFO", "Prompt processing", f"{prompt_s:.2f} s")
    record("INFO", "Generation speed", f"{tps:.1f} tokens/second ({ev_count} tokens)")
    record("INFO", "Total wall time", f"{wall:.1f} s")
    if tps and tps < 5:
        record(
            "WARN",
            "Speed",
            "under 5 tokens/s; voice replies will feel slow - consider a smaller model or a GPU",
        )
    elif tps and tps < 10:
        record(
            "WARN",
            "Speed",
            "5-10 tokens/s is usable for chat; voice will benefit from a faster setup",
        )
    print("\nKeep these numbers: they are your first entry in docs/benchmarks.md.")


def main() -> int:
    ap = argparse.ArgumentParser(description="JARVIS Step 1 prerequisite check")
    ap.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Ollama model to check (default {DEFAULT_MODEL})",
    )
    ap.add_argument(
        "--smoke", action="store_true", help="run one short generation and report speed"
    )
    args = ap.parse_args()

    print("JARVIS Step 1 - prerequisite check\n")
    check_hardware()
    check_python()
    check_node()
    check_git()
    ready = check_ollama(args.model)
    if args.smoke:
        if ready:
            smoke_test(args.model)
        else:
            record("WARN", "Smoke test", "skipped because Ollama or the model is not ready")

    fails = sum(1 for s, _, _ in results if s == "FAIL")
    warns = sum(1 for s, _, _ in results if s == "WARN")
    print(f"\nSummary: {fails} failure(s), {warns} warning(s).")
    if fails:
        print("Fix the failures above, reopen your terminal, and run this script again.")
        return 1
    print(
        "Machine is ready for Step 2."
        if not warns
        else "Ready for Step 2; review the warnings when convenient."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

# JARVIS

Just A Rather Very Intelligent System: a local-first personal AI assistant.
Status: local development through Step 32. See docs/ for the build guide, security notes, and
measured results.

## Build progress

- [x] Step 1: machine and models ready
- [x] Step 2: project skeleton and tooling
- [x] Steps 3–10: backend foundation through LangGraph routing
- [x] Steps 11–28: planner, tools, voice, knowledge, personas, portability foundations, graph and local vision
- [x] Step 29: reviewed local plugins and verified account data portability
- [x] Steps 30–32: accessibility, security hardening, evaluations and local model benchmarks

## Measured model profile

On the development machine (16 GB RAM, RTX 3050 Ti Laptop GPU, 4 GB VRAM), `qwen2.5:3b` measured
79.6 tokens/s with 50 ms median first-token latency and 82% accuracy on the 44-request held-out
routing set. It is the configured local default because it had the fastest response and used no
host RAM for model allocation in this run. `qwen3:4b` reached 95% held-out routing accuracy at
24.2 tokens/s and used 1.20 GB host RAM. Full methods and feature-evaluation results are in
[docs/benchmarks.md](docs/benchmarks.md).

## Setup (Windows PowerShell)

    .venv\Scripts\Activate.ps1
    cd backend
    pytest
    ruff check .

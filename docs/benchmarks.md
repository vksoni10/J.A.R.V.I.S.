# Benchmarks and evaluations

Measurements were run on 2026-12-25 with the local Ollama service on Windows. Hardware reported
for this machine: 16 GB system RAM and an NVIDIA RTX 3050 Ti Laptop GPU with 4096 MiB VRAM. CPU
model was not available to this process. Models were evaluated one at a time and unloaded between
runs. Chat speed uses two runs each of three prompts; first-token and token rates are medians.

## Model speed and allocation

Ollama's `/api/ps` reports total loaded size and VRAM allocation. Host allocation below is the
difference between those values; it is the Ollama model allocation after warm-up, not peak process
RAM for the whole application.

| Model | Disk (GB) | Host allocation (GB) | VRAM allocation (GB) | Load (s) | First token (ms, median) | Tokens/s (median) | Valid JSON | Intent correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| qwen2.5:3b | 1.93 | 0.00 | 2.16 | 4.1 | 50 | 79.6 | 8/8 | 6/8 |
| qwen3:4b | 2.50 | 1.20 | 2.35 | 5.9 | 194 | 24.2 | 8/8 | 7/8 |
| gemma3:4b | 3.35 | 1.34 | 2.13 | 8.6 | 207 | 29.4 | 8/8 | 7/8 |

## Hybrid routing

The development set has 62 cases and the held-out set has 44. Rules are allowed to answer when
confident; the local model handles uncertain requests. Times are mean latency for model calls.

| Model | Dev accuracy | Dev model calls | Dev call mean (ms) | Holdout accuracy | Holdout model calls | Holdout call mean (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| qwen2.5:3b | 61/62 (98%) | 6/62 | 1,065 | 36/44 (82%) | 30/44 | 256 |
| qwen3:4b | 62/62 (100%) | 6/62 | 2,500 | 42/44 (95%) | 30/44 | 1,292 |
| gemma3:4b | 62/62 (100%) | 6/62 | 4,445 | 41/44 (93%) | 30/44 | 1,401 |

## Retrieval, memory, tools, graph and vision

These capability checks use six synthetic document questions and four synthetic memory questions.
The same local `all-MiniLM-L6-v2` embedding model is used for all three model rows. Tool plans are
validated but never executed. Graph checks use three synthetic sources. Vision checks use four
generated solid-color images and Gemma 3 4B.

| Model | Tool selection | Graph entity recall | Graph relation recall | Mean tool-plan time (ms) | Mean graph time (ms) | Vision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| qwen2.5:3b | 8/8 (100%) | 7/8 (87.5%) | 3/3 (100%) | 2,102 | 1,540 | not supported |
| qwen3:4b | 7/8 (87.5%) | 8/8 (100%) | 2/3 (66.7%) | 8,905 | 6,335 | not supported |
| gemma3:4b | 8/8 (100%) | 8/8 (100%) | 2/3 (66.7%) | 10,418 | 6,198 | 4/4 (100%); 28,930 ms mean |

| Retrieval measure | Cases | Result | Mean vector query time |
| --- | ---: | ---: | ---: |
| Document RAG recall@1 / MRR | 6 | 6/6 (100%) / 1.000 | 1.25 ms |
| Memory recall@1 / MRR | 4 | 3/4 (75%) / 0.875 | 1.41 ms |

These synthetic sets are small smoke evaluations, not broad quality claims. In particular, the
memory set misses one expected top result and the vision timing shows that image questions are much
slower than text generation on this machine.

## Default selection

Keep `qwen2.5:3b` as the chat and router default for this 16 GB / 4 GB GPU machine. It measured
79.6 tokens/s, 50 ms median first token, 2.16 GB VRAM allocation, and no host allocation. It also
selected all eight tested tools and all three tested graph relations correctly. `qwen3:4b` scored
13 percentage points higher on the held-out routing set, but averaged 1,292 ms per uncertain model
call, generated at 24.2 tokens/s, and allocated 1.20 GB of host RAM. The speed and memory tradeoff
does not justify making it the default for this hardware; it remains an installed option when
routing accuracy is more important than response speed. `gemma3:4b` remains the vision model.

## Other measurements

| Measure | Result |
| --- | --- |
| First audio latency (Step 14) | Not measured |
| Voice wake detection latency | Not measured |
| RAM per non-LLM component (Step 13) | Not measured |

## Reproduce

From the repository root, start Ollama and run:

```powershell
.\.venv\Scripts\python.exe scripts\benchmark_llm.py --models qwen2.5:3b qwen3:4b gemma3:4b --runs 2
.\.venv\Scripts\python.exe scripts\eval_routing.py --models qwen2.5:3b qwen3:4b gemma3:4b --mode hybrid
.\.venv\Scripts\python.exe scripts\eval_capabilities.py --models qwen2.5:3b qwen3:4b gemma3:4b
```

Raw timestamped model benchmark files and the latest capability JSON are written under ignored
`data/benchmarks/`. Copy results into this document only after a real local run.

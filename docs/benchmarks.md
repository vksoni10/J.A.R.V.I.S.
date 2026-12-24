# Benchmarks

Record every measurement here. Quote only measured numbers in the README.

Hardware: 16 GB RAM, NVIDIA RTX 3050 Ti with 4 GB VRAM; CPU and OS not recorded yet.
Date: [fill in when measurements are run].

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
| ------- | ------ | ------ |
| First token | | under 2 s |
| First audio | | under 3 s |

Step 14 uses local CPU int8 faster-whisper, openWakeWord, and Piper on CPU. First-use model load,
wake detection, and first-audio latency have not been measured yet; do not treat the target as a
result.


|   Model    | Load (s) | First token (ms, median) | Tokens/s (median) | Valid JSON | Intent correct |
| ---------- | -------- | ------------------------ | ----------------- | ---------- | -------------- |
| qwen2.5:3b |   7.4    |            77            |       78.3        |    8/8     |       6/8      |
|  qwen3:4b  |   6.2    |           174            |       27.6        |    8/8     |       8/8      |


model         mode    set      intent accuracy     plan flag   model calls  avg model time
-             rules   dev      62/62 (100%)        62/62       0            -
-             rules   holdout  25/44 (57%)         44/44       0            -
qwen2.5:3b    llm     dev      46/62 (74%)         62/62       62           1432 ms
qwen2.5:3b    llm     holdout  23/44 (52%)         44/44       44           254 ms
qwen2.5:3b    hybrid  dev      58/62 (94%)         62/62       6            250 ms
qwen2.5:3b    hybrid  holdout  28/44 (64%)         44/44       30           250 ms
-             rules   dev      62/62 (100%)        62/62       0            -
-             rules   holdout  25/44 (57%)         44/44       0            -
qwen3:4b      llm     dev      53/62 (85%)         62/62       62           1588 ms
qwen3:4b      llm     holdout  36/44 (82%)         44/44       44           959 ms
qwen3:4b      hybrid  dev      58/62 (94%)         62/62       6            977 ms
qwen3:4b      hybrid  holdout  37/44 (84%)         44/44       30           972 ms



## Request routing (hold-out set, 44 requests)
|   Model    | Mode   | Accuracy | Time per model call |
| ---------- | ------ | -------- | ------------------- |
| rules only | ------ |   57%    |       none          |
| qwen2.5:3b | hybrid |   82%    |      ~240 ms        |
| qwen3:4b   | hybrid |   95%    |      ~1,110 ms      |

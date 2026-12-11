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
| ------- | ------ | ------ |
| First token | | under 2 s |
| First audio | | under 3 s |


|   Model    | Load (s) | First token (ms, median) | Tokens/s (median) | Valid JSON | Intent correct |
| ---------- | -------- | ------------------------ | ----------------- | ---------- | -------------- |
| qwen2.5:3b |   7.4    |            77            |       78.3        |    8/8     |       6/8      |
|  qwen3:4b  |   6.2    |           174            |       27.6        |    8/8     |       8/8      |

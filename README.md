# meta-harness-adapter

This repo combines two ideas for improving an LLM agent:

- **Harness adapters** ([HF blog](docs/)): a LoRA trained with RL *inside* an agent harness. This project
  uses [`harness-hub/LFM3-1.7B-pi`](https://huggingface.co/harness-hub/LFM3-1.7B-pi), an adapter for
  LiquidAI LFM3-1.7B trained inside the [pi](https://github.com/earendil-works/pi) coding agent.
- **Meta-Harness** ([arXiv 2603.28052](docs/2603.28052v1.pdf)): a coding agent (Claude Code) reads the code,
  scores and traces of past harnesses and writes better ones.

The adapter is fixed. Meta-Harness searches for the best pi harness around it. Tasks are data-analysis
questions from [SmolDataEnvs](https://huggingface.co/datasets/FineEnvs/SmolDataEnvs-harbor-train), and
everything runs locally on a Mac. The full design is in [docs/DESIGN.md](docs/DESIGN.md).

## Results so far (30 search tasks, one attempt each)

| Model | Harness | Pass rate |
|---|---|---|
| LFM3-1.7B base | stock pi | 50% |
| LFM3-1.7B + pi adapter | stock pi | 73% |
| LFM3-1.7B + pi adapter | `h003_pycap_typefix` (found by search) | 80% |

`h003` adds two guardrails around pi: a time limit on Python calls, and a check that the answer has the
right form. These are search-set numbers and within noise; the held-out test set hasn't been run yet.

## Setup

You need Docker, [uv](https://docs.astral.sh/uv/), llama.cpp (`brew install llama.cpp`) and the
`claude` CLI.

```bash
# model weights
mkdir -p models && cd models
curl -LO https://huggingface.co/LiquidAI/LFM3-1.7B-GGUF/resolve/main/LFM3-1.7B-BF16.gguf
curl -LO https://huggingface.co/harness-hub/LFM3-1.7B-pi-GGUF/resolve/main/LFM3-1.7B-harbor-pi-lora-F16.gguf
cd ..

# sandbox image (task image + pi 1.5.2)
docker build --platform linux/amd64 -t mha-task:pi1.5.2 docker

# python env
uv sync
```

## Usage

```bash
scripts/swap_model.sh pi             # serve the adapted model (or: base)
uv run mha make-sets                 # build tasksets/search.txt and tasksets/test.txt
uv run mha eval h000_baseline        # evaluate a harness on the search set
uv run mha search --iters 1 -k 2     # one Meta-Harness iteration: propose 2 harnesses, then evaluate them
uv run mha ls                        # leaderboard
uv run mha diff h000_baseline h003_pycap_typefix
```

## Layout

```
harnesses/   one directory per harness (agent.sh + NOTES.md); h000 is stock pi
mha/         runner (Docker sandbox), store, CLI, search loop
skills/      instructions for the proposer (Claude Code)
docker/      sandbox image, pi model config, mha-pi wrapper
tasksets/    search and test task ids
store/       evaluation results and proposer logs
scripts/     model server helpers
```

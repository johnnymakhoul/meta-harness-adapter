#!/usr/bin/env bash
# Serve LFM3-1.7B locally with llama.cpp, as two OpenAI-compatible endpoints:
#   :8080  lfm3-base      base model, no adapter
#   :8081  lfm3-harbor-pi base model + harness-hub pi LoRA
# Usage: scripts/serve.sh [base|pi|both]   (default: both)
set -euo pipefail
cd "$(dirname "$0")/.."

BASE=models/LFM3-1.7B-BF16.gguf
LORA=models/LFM3-1.7B-harbor-pi-lora-F16.gguf
CTX=${CTX:-65536}  # shared by 4 parallel slots
mkdir -p logs

serve_base() {
  llama-server -m "$BASE" -c "$CTX" -np 4 --kv-unified --jinja --port 8080 --alias lfm3-base \
    > logs/llama-base.log 2>&1 &
  echo "base  pid $!  http://localhost:8080/v1"
}
serve_pi() {
  llama-server -m "$BASE" --lora "$LORA" -c "$CTX" -np 4 --kv-unified --jinja --port 8081 --alias lfm3-harbor-pi \
    > logs/llama-pi.log 2>&1 &
  echo "pi    pid $!  http://localhost:8081/v1"
}

case "${1:-both}" in
  base) serve_base ;;
  pi)   serve_pi ;;
  both) serve_base; serve_pi ;;
  *) echo "usage: $0 [base|pi|both]" >&2; exit 1 ;;
esac
wait

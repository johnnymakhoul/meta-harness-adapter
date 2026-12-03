#!/usr/bin/env bash
# Stop any running LFM3 server and start one model, waiting until it is healthy.
# Only one model fits next to Docker on a 16 GB Mac.  Usage: scripts/swap_model.sh base|pi
set -euo pipefail
cd "$(dirname "$0")/.."
which=${1:?usage: $0 base|pi}
port=$([ "$which" = base ] && echo 8080 || echo 8081)
pkill -f "llama-server -m models/LFM3" || true
while pgrep -f "llama-server -m models/LFM3" >/dev/null; do sleep 1; done
nohup scripts/serve.sh "$which" >/dev/null 2>&1 &
for _ in $(seq 1 90); do
  curl -s "localhost:$port/health" | grep -q ok && { echo "$which server ready on :$port"; exit 0; }
  sleep 2
done
echo "$which server did not become healthy" >&2; exit 1

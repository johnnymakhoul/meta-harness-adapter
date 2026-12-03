#!/usr/bin/env bash
# Run one tiny data-analysis task through pi with the base and the pi-adapted model.
# Needs scripts/serve.sh running and ~/.pi/agent/models.json with providers local-base / local-pi.
set -euo pipefail
dir=$(mktemp -d)
cd "$dir"
printf 'region,q1,q2\nNorth,100,130\nSouth,200,210\nEast,50,80\nWest,120,118\n' > sales.csv
Q="Which region had the highest revenue growth (percent, q1 to q2) in sales.csv? Answer with the region name."
for pair in "local-base:lfm3-base" "local-pi:lfm3-harbor-pi"; do
  provider=${pair%%:*}; model=${pair##*:}
  echo "== $model"
  start=$(date +%s)
  pi --provider "$provider" --model "$model" --print "$Q" 2>&1 | tail -3
  echo "($(( $(date +%s) - start ))s)"
done
echo "expected: East"

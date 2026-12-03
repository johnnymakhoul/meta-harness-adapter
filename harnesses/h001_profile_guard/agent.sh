#!/usr/bin/env bash
# h001_profile_guard: stock pi + precomputed data profile appended to the instruction,
# a short sandbox-notes system prompt, a wall-clock guard and deterministic answer cleanup.
set -u
H=/harness
START=$(date +%s)
LIMIT=${MHA_TIME_LIMIT:-600}

PROFILE=$(timeout 40 python3 "$H/profile.py" /home/user/input 2>/dev/null || true)
PROMPT="$(cat /task/instruction.md)"
if [ -n "$PROFILE" ]; then
  PROMPT="$PROMPT

---
Data profile (precomputed; exact names shown with Python repr):
$PROFILE"
fi

ELAPSED=$(( $(date +%s) - START ))
BUDGET=$(( LIMIT - ELAPSED - 25 ))
OUT=/tmp/pi_stdout.txt
timeout -k 5 "$BUDGET" mha-pi --append-system-prompt "$H/system.md" -p "$PROMPT" > "$OUT"
echo "mha-pi exit=$?"
cat "$OUT"
python3 "$H/finalize.py" "$OUT"

#!/usr/bin/env bash
# h002_vote3: h001's profile + guard, but up to 3 independent attempts with majority vote.
# Attempt 1 always runs (full budget). Attempt 2 runs if >=170 s remain. Attempt 3 only if the
# first two disagree and >=150 s remain. Majority wins; ties go to the earliest attempt.
set -u
H=/harness
START=$(date +%s)
LIMIT=${MHA_TIME_LIMIT:-600}
C=/tmp/cands
mkdir -p "$C"

PROFILE=$(timeout 40 python3 "$H/profile.py" /home/user/input 2>/dev/null || true)
PROMPT="$(cat /task/instruction.md)"
if [ -n "$PROFILE" ]; then
  PROMPT="$PROMPT

---
Data profile (precomputed; exact names shown with Python repr):
$PROFILE"
fi

remaining() { echo $(( LIMIT - ($(date +%s) - START) )); }

attempt() {  # $1 = k, $2 = budget seconds
  rm -f /workdir/answer.txt
  timeout -k 5 "$2" mha-pi --append-system-prompt "$H/system.md" -p "$PROMPT" > "$C/out_$1.txt"
  echo "attempt $1 exit=$? remaining=$(remaining)"
  cp /workdir/answer.txt "$C/ans_$1.txt" 2>/dev/null || : > "$C/ans_$1.txt"
  cat "$C/ans_$1.txt"; echo
  python3 "$H/vote.py" "$C" > /dev/null  # keep the best-so-far answer on disk at all times
}

attempt 1 $(( $(remaining) - 20 ))
R=$(remaining)
if [ "$R" -ge 170 ]; then
  attempt 2 $(( R - 20 ))
  R=$(remaining)
  if ! python3 "$H/vote.py" "$C" --check && [ "$R" -ge 150 ]; then
    attempt 3 $(( R - 20 ))
  fi
fi
python3 "$H/vote.py" "$C"

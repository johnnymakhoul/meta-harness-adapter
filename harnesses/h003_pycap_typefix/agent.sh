#!/usr/bin/env bash
# h003_pycap_typefix: stock pi with the unchanged instruction (the training setup, best so far),
# plus three guards that never touch the prompt on the normal path:
#   1. python3 shim: every python run is capped at PYCAP seconds, with a hint on timeout,
#      so one runaway fit cannot burn the whole 600 s budget.
#   2. wall-clock guard on the main mha-pi call so post-processing always runs.
#   3. deterministic answer-form check; only when it flags a mismatch (yes/no question answered
#      with a number, "which feature" answered with a number, empty answer, two-part question
#      answered with one value) a short second mha-pi call is made to fix it.
set -u
H=/harness
START=$(date +%s)
LIMIT=${MHA_TIME_LIMIT:-600}
PYCAP=${PYCAP:-180}
remaining() { echo $(( LIMIT - ($(date +%s) - START) )); }

REALPY=$(command -v python3)
bash "$H/install_shim.sh" "$REALPY" "$PYCAP"
export PATH="/tmp/mha_bin:$PATH"

INSTR="$(cat /task/instruction.md)"
OUT=/tmp/pi_main.txt
timeout -k 5 $(( $(remaining) - 25 )) mha-pi -p "$INSTR" > "$OUT"
echo "main exit=$? remaining=$(remaining)"
cat "$OUT"

"$REALPY" "$H/finalize.py" "$OUT"
REASON=$("$REALPY" "$H/check.py" /task/instruction.md /workdir/answer.txt)
R=$(remaining)
if [ -n "$REASON" ] && [ "$R" -ge 70 ]; then
  echo "check flagged: $REASON"
  cp /workdir/answer.txt /tmp/ans_main.txt 2>/dev/null || : > /tmp/ans_main.txt
  PREV=$(cat /tmp/ans_main.txt)
  TAIL=$(tail -c 700 "$OUT")
  FIX="$INSTR

---
Note: a previous attempt at this task already ran. It wrote \`$PREV\` to /workdir/answer.txt and ended with:
\"\"\"
$TAIL
\"\"\"
Problem with that answer: $REASON
Re-check quickly (recompute only if needed) and write the corrected single value to /workdir/answer.txt."
  timeout -k 5 $(( R - 20 )) mha-pi -p "$FIX" > /tmp/pi_fix.txt
  echo "fix exit=$?"
  cat /tmp/pi_fix.txt
  "$REALPY" "$H/finalize.py" /tmp/pi_fix.txt
  NEW=$(cat /workdir/answer.txt 2>/dev/null)
  REASON2=$("$REALPY" "$H/check.py" /task/instruction.md /workdir/answer.txt)
  # keep the fix only if it produced a non-empty answer that passes the form check
  # (or if the original was empty anyway)
  if [ -z "$NEW" ] || { [ -n "$REASON2" ] && [ -n "$PREV" ]; }; then
    printf '%s' "$PREV" > /workdir/answer.txt
    echo "fix rejected; kept original"
  fi
fi
echo "final answer: $(cat /workdir/answer.txt 2>/dev/null)"

#!/usr/bin/env bash
# h004_review_redo: h003's guards (python time cap, wall-clock guard, answer-form check) plus a
# reviewer pass. After the stock solve, a second mha-pi call sees the question, a digest of the
# code the solver ran (last 6 steps with outputs) and its answer, and must reply KEEP or
# REDO: <specific problem>. On REDO (or on a form-check flag) a fresh solve runs with the
# objection appended; its answer replaces the original only if it is non-empty and passes the
# form check.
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
timeout -k 5 $(( $(remaining) - 25 )) mha-pi -p "$INSTR" > /tmp/pi_main.txt
echo "main exit=$? remaining=$(remaining)"
cat /tmp/pi_main.txt
MAIN_TRACE=$(ls -t /trace/pi-*.jsonl 2>/dev/null | head -1)

"$REALPY" "$H/finalize.py" /tmp/pi_main.txt
cp /workdir/answer.txt /tmp/ans_main.txt 2>/dev/null || : > /tmp/ans_main.txt
PREV=$(cat /tmp/ans_main.txt)

REASON=$("$REALPY" "$H/check.py" /task/instruction.md /workdir/answer.txt)
if [ -z "$REASON" ] && [ -n "$PREV" ] && [ "$(remaining)" -ge 240 ] && [ -n "$MAIN_TRACE" ]; then
  Q=$("$REALPY" -c 'import re,sys;t=open(sys.argv[1]).read();m=re.search(r"Question:\s*\n(.*?)(\n\s*\n|$)",t,re.S);print((m.group(1) if m else t).strip())' /task/instruction.md)
  DIGEST=$("$REALPY" "$H/digest.py" "$MAIN_TRACE")
  REVIEW="You are reviewing another agent's data-analysis work. Do not run any code.

Question:
$Q

The agent's last steps (code and output):
$DIGEST

The agent's final answer: $PREV

Check only these three things:
1. Does the answer have the form the question asks for (yes/no, a name/label, a number, or a list of values)?
2. Did the code apply every specific requirement stated in the question (the named model or test, parameters such as k or the number of folds, resampling/scaling/filtering steps, the named columns or subset)?
3. Is the final answer the value the code actually printed for what was asked?

If all three are fine, reply with exactly: KEEP
Otherwise reply with exactly one line: REDO: <the specific problem and how to fix it>"
  timeout -k 5 90 mha-pi --tools read -p "$REVIEW" > /tmp/pi_review.txt
  echo "review exit=$?"
  cat /tmp/pi_review.txt
  if ! grep -q "KEEP" /tmp/pi_review.txt; then
    REASON=$(grep -o "REDO:.*" /tmp/pi_review.txt | head -1 | sed 's/^REDO:[[:space:]]*//' | cut -c1-400)
  fi
fi

R=$(remaining)
if [ -n "$REASON" ] && [ "$R" -ge 70 ]; then
  echo "redo because: $REASON"
  rm -f /workdir/answer.txt
  FIX="$INSTR

---
Note: an earlier attempt at this task answered \`$PREV\`, and a reviewer found this problem: $REASON
Solve the task again, avoiding that problem, and write the single value to /workdir/answer.txt."
  timeout -k 5 $(( R - 20 )) mha-pi -p "$FIX" > /tmp/pi_redo.txt
  echo "redo exit=$?"
  cat /tmp/pi_redo.txt
  "$REALPY" "$H/finalize.py" /tmp/pi_redo.txt
  NEW=$(cat /workdir/answer.txt 2>/dev/null)
  REASON2=$("$REALPY" "$H/check.py" /task/instruction.md /workdir/answer.txt)
  if [ -z "$NEW" ] || { [ -n "$REASON2" ] && [ -n "$PREV" ]; }; then
    printf '%s' "$PREV" > /workdir/answer.txt
    echo "redo rejected; kept original"
  fi
fi
echo "final answer: $(cat /workdir/answer.txt 2>/dev/null)"

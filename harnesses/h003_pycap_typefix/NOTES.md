# h003_pycap_typefix

Parent: h000_baseline (0.733, 22/30; still the best). h001/h002 (profile appended to the prompt) both fell to 0.60.

## What the history shows
- **Changing the prompt hurts this RL-tuned model.** h001 lost 0085, 0086, 0050 and 0131 against the baseline.
  - 0086: the profile showed the headerless CSV's first row as column names. The model trusted it and got 825 instead of 826. Without the profile, the baseline found `header=None` on its own.
  - 0085: same computation, but the profile run wrote the correlation 0.28246 where the question wanted "yes".
  - So the profile and system prompt stay out. The instruction goes through unchanged on the normal path.
- **Timeout (0103):** every harness lost it. A single python call (LogisticRegression on about 3,200 columns, 1 CPU) ran until the 600 s kill, so nothing was written. The trace ends mid-tool-call.
- **Answer-form errors:**
  - 0033_745 asks for "the most significant positive contributor". Gold is a feature name, and the model wrote a coefficient value (2.4596) in h000 and h002.
  - 0085 in h001/h002: a yes/no question answered with a number.

## Changes
1. **python3 shim** (`install_shim.sh`): every `python3`/`python` call made through pi's bash tool is wrapped in `timeout 180`. On a kill it prints a hint to stderr (1 CPU, 10-minute limit, use liblinear, fewer iterations and so on), so the model can retry with a faster approach instead of dying. It goes on PATH, and also into /usr/local/sbin in case the bash tool uses a login shell. No successful tool call in the history took more than about 140 s.
2. **Wall-clock guard** on the main call (limit minus 25 s).
3. **`check.py`:** a purely syntactic check of the answer's form. It flags:
   - a yes/no question (starts with Is/Are/Does/...) without "or" whose answer isn't yes or no
   - a numeric answer to a what/which question about a feature, variable, contributor or name
   - "..., and how many" answered with a single value
   - an empty answer

   Only when it flags something does a second mha-pi call run. That call gets the original instruction, the previous answer, the tail of the final message and the problem. Its answer is kept only if it is non-empty and passes the check. Otherwise the original is restored.
4. **`finalize.py`:** formatting-only cleanup, with a fallback to the stdout "Answer:" line when answer.txt is empty.

Expected: no change on tasks that are already clean, since the extra call fires rarely. Should recover 0033_745 and 0085-type flips, and possibly 0103.

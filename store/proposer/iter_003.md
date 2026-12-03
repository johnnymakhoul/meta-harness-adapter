# Proposer iteration 3

I wrote two new harnesses, h003 and h004. Both pass `mha validate`, but none of their code has been run. I couldn't get approval here to run Python or `bash -n`, so the scripts were checked only by reading them, and the first evaluation will be their first real test.

**What the history shows:**
- **The baseline is still the best, at 0.733.** h001 and h002, which added a data profile and a system prompt to the instruction, both fell to 0.60.
- **The profile itself caused some of the losses.**
  - In 0086 it showed a headerless CSV's first row as column names. The model trusted that and got 825 instead of 826; without the profile it had found `header=None` on its own.
  - In 0085 the profile run wrote the correlation (0.28) where the question wanted "yes".
- **Voting didn't help.** Repeated runs gave the same wrong answer (0077, 0031, 0067), so the errors on hard tasks come from misreading the question, not from bad luck.
- **0103 times out in every harness.** One Python call (logistic regression on about 3,200 columns, 1 CPU) ran until the 600 s kill, so no answer was written.

**`h003_pycap_typefix`: a targeted fix.** The instruction is passed unchanged, exactly as in training. It adds three guards:
1. **Python time cap:** every `python3` call the model makes stops after 180 s and prints a hint to use a faster method, so the model can retry instead of hitting the 600 s kill. No successful tool call in the history took more than about 140 s.
2. **Time guard:** the main call is cut off 25 s before the limit, so the answer cleanup always runs.
3. **Answer-form check:** a rule-based check of the answer's shape, not its value. It catches:
   - a yes/no question with a non-yes/no answer (0085);
   - a number given where a feature or variable name was asked for (0033_745 asks for the top "contributor" and got 2.4596);
   - a single value for a "…, and how many" question;
   - an empty answer.

   Only when the check fires does a second, short model call fix the answer. The fix is kept only if it is non-empty and passes the check.
- **Hypothesis:** this keeps the baseline's behaviour on tasks that already come out clean and recovers the answer-form mistakes, plus possibly the 0103 timeout.

**`h004_review_redo`: a bigger change.** It has all of h003's guards plus a reviewer step:
- **Reviewer:** when at least 240 s remain, a second model call sees the question, the last 6 code steps with their outputs (taken from the run's trace) and the answer. It must reply `KEEP` or `REDO: <problem>`. It checks three things: the answer's form, whether every requirement in the question was applied (named model, k, folds, upsampling and so on), and whether the answer matches what the code printed.
- **Redo:** on `REDO`, or when the form check fires, a fresh solve runs with the objection appended. Its answer replaces the original only if it is non-empty and passes the form check.
- **Hypothesis:** a different kind of check can catch steps the model skips (the 0031 upsampling that never happened, the 0115 and 0130 model setups) where more samples of the same run couldn't.
- **Risk:** the 1.7B reviewer may ask for redos too often and overturn correct answers. If h004 scores below h003, the reviewer is doing net harm.


<!-- stderr:
Permission allow rule (--allowed-tools): Write(harnesses/**) is not matched by file permission checks — only Edit(path) rules are. Use Edit(harnesses/**) instead (Edit rules cover all file-editing tools).
Warning: this sign-in ends between 2026-12-09 and 2026-12-12 (in 6 days at the earliest). Renewing it does not move those dates. Run claude auth login before then, or use claude setup-token for unattended jobs.

-->

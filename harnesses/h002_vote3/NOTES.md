# h002_vote3

Parents: h000_baseline (0.733), h001_profile_guard (same profile/system prompt/cleanup).

## Hypothesis
Most remaining baseline failures are "hard" tasks where the model picks one of several
plausible procedures (0067_492 off by ~0.013, 0077_572, 0115_532, 0130_713, 0089_775
clustering) and the trace shows the run is a coin flip between interpretations rather than a
crash. Sampling the stock policy several times and taking the majority answer should convert
some of these, while the 22 tasks already solved mostly finish in 30-130 s, leaving room for
2-3 attempts. Hard tasks that take ~250-320 s get only one attempt, so they lose nothing vs h001.

## Changes vs h001
- Up to 3 independent mha-pi attempts on the same prompt (instruction + data profile):
  attempt 2 if >=170 s remain; attempt 3 only if attempts 1 and 2 disagree and >=150 s remain.
- `vote.py`: cleans each candidate (formatting only), groups equivalent answers (case-insensitive
  string, numeric within 0.1% or equal at 2 decimals, order-insensitive lists), majority wins,
  ties go to the earliest attempt. Best-so-far answer is rewritten after every attempt.
- Each attempt is time-boxed so the vote always runs.

Cost: ~2x tokens on easy tasks. If it does not raise pass rate over h001 it is dominated.

# h001_profile_guard

Parent: h000_baseline (0.733, 22/30).

## Hypothesis
Several baseline failures and wasted turns come from the model groping at the files, not from
the analysis itself:
- 0033_745 (LassoCV): first three tool calls fail on a path with spaces and on a column name
  with trailing whitespace ('Life expectancy '); the model never recovers the right feature set.
- 0089_775 (Wine clustering): CSV has no header row; the model spends turns discovering it.
- 0031_872 (upsampling): description.pdf could not be read (no PDF tools), model guessed.
- 0103_977 (exoplanet LR): timed out at 600 s fitting LogisticRegression(max_iter=1000) on
  ~3200 columns with 1 CPU -> empty answer.txt, a guaranteed fail.

## Changes
1. `profile.py` (deterministic, <=30 s): lists files, and per CSV/Excel/JSON gives shape, exact
   column names with repr (whitespace visible), dtype, missing, nunique, examples, flags for
   '?' placeholders / numbers-as-text, a "no header row" warning, and best-effort PDF text
   (pure-python zlib + Tj/TJ extraction). Appended after the unchanged instruction.
2. `system.md` (appended system prompt, 4 bullets): use exact names from the profile, 1 CPU and
   a hard 10-minute limit (avoid huge max_iter), default random_state=42/test_size=0.2, write a
   provisional answer to answer.txt early.
3. Wall-clock guard: mha-pi runs under `timeout` with budget = 600 - elapsed - 25 s, so the
   finalizer always runs.
4. `finalize.py`: formatting-only cleanup of answer.txt (quotes, "Answer:" prefix, trailing
   period, thousands separators, multi-line -> comma list); falls back to the model's final
   stdout line when answer.txt is missing.

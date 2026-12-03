# h004_review_redo

Parents: h003_pycap_typefix (python time cap, wall-clock guard, form check, cleanup), on top of h000_baseline's unchanged prompt.

## Hypothesis
The remaining baseline failures on hard tasks are systematic misreadings of the question, not sampling noise:
- 0031: the "ratio after upsampling" answer of 1.1698 means the upsampling never happened.
- 0033_745: a coefficient was given where a feature name was asked for.
- 0115: "KNN 10-fold CV" scored 0.47–0.79 against a gold of 0.967.
- 0130: the boosting setup was wrong.

h002's 3-way vote didn't help. Repeated samples gave the *same* wrong answer (0077 0.302 three times, 0031 1.1698, 0067 0.8197), so more samples of the same policy are pointless. A *different* view might help: a reviewer that only sees the question, the code that ran and the answer, and checks whether every requirement in the question was applied, followed by a redo that is told about the specific objection.

## Changes vs h003
- After the main solve, if at least 240 s remain and the form check passed, a reviewer call runs (`mha-pi --tools read`, at most 90 s). It gets the question, `digest.py`'s summary of the last 6 bash steps with truncated outputs (taken from the main call's /trace JSONL) and the answer. It must reply `KEEP` or `REDO: <problem>`.
- On REDO, or when the form check flags something, a fresh solve runs: the original instruction plus "an earlier attempt answered X; a reviewer found: <problem>". The new answer replaces the original only if it is non-empty and passes the form check.
- Risk: the 1.7B reviewer could say REDO too often and flip correct answers. If h004 scores below h003, the reviewer is net negative and the next step is to gate it harder, for example only on hard-looking questions that name a model or test.

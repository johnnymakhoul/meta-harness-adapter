# Proposer iteration 1

I've written two new harnesses and both pass `mha validate`. I couldn't run any of their Python here (the session needs approval to execute it), so the profiler, answer cleanup and vote scripts were only checked by reading them. The first evaluation run will also be their first real test.

**What the baseline gets wrong** (`h000_baseline`, 22/30, 73.3%):
- **Timeout (0103):** a LogisticRegression fit with `max_iter=1000` on about 3,200 columns ran past the 600 s limit on 1 CPU, so `answer.txt` was never written.
- **Problems reading the files:**
  - 0033: a file name with spaces and a column name with a trailing space broke the model's first calls, and it never found the right features.
  - 0089: a CSV with no header row cost it several turns.
  - 0031: there's no PDF tooling in the sandbox, so the model guessed about `description.pdf`.
- **Picking the wrong method (0067, 0077, 0115, 0130, 0089):** these hard tasks allow several reasonable procedures, and the model chose one that gives a different answer.

**`h001_profile_guard`: a targeted fix.** Same single stock pi call, plus:
- **Data profile:** a script that runs before the model (capped at 30 s) and appends a description of the input files to the instruction. It shows exact file and column names with stray spaces visible, dtypes, missing counts and examples. It flags `?` placeholders, numbers stored as text and CSVs that seem to have no header. It also pulls out PDF text as best it can.
- **Short system prompt:** use the exact names from the profile; 1 CPU and a hard 10-minute limit; default `random_state=42` and `test_size=0.2`; write a provisional answer early.
- **Time guard:** the model call is cut off about 25 s before the 600 s limit, so cleanup always runs.
- **Answer cleanup:** formatting only. It strips quotes, an `Answer:` prefix, a trailing period and thousands separators. If `answer.txt` is empty it falls back to the model's last line.
- **Hypothesis:** this recovers the timeout and some of the file-reading failures without disturbing the prompt the model was trained on.

**`h002_vote3`: a bigger change.** Same profile, system prompt and cleanup, but up to 3 separate runs with a majority vote:
- A second run happens if at least 170 s remain. A third runs only if the first two disagree and at least 150 s remain.
- Answers count as the same if they match ignoring case, are numbers within 0.1% or equal to 2 decimals, or are lists with the same items in any order. Ties go to the earliest run.
- The best answer so far is rewritten after every run.
- **Hypothesis:** the wrong-method failures are close calls, so voting should fix some of them. Most solved tasks finish in 30–130 s, which leaves room for extra runs. The slow hard tasks get only one run, so they should do no worse than in h001.
- **Cost:** roughly twice the tokens on easy tasks. If it doesn't beat h001 on pass rate, h001 makes it pointless.


<!-- stderr:
Permission allow rule (--allowed-tools): Write(harnesses/**) is not matched by file permission checks — only Edit(path) rules are. Use Edit(harnesses/**) instead (Edit rules cover all file-editing tools).
Warning: this sign-in ends between 2026-12-09 and 2026-12-12 (in 7 days at the earliest). Renewing it does not move those dates. Run claude auth login before then, or use claude setup-token for unattended jobs.

-->

Sandbox notes for data-analysis tasks:
- The user message ends with a precomputed data profile. Use the exact file paths and column names it shows (quote paths with spaces, e.g. "/home/user/input/My File.csv"). If it says a file has no header, read it with header=None.
- The machine has 1 CPU and the whole task has a hard 10-minute limit. Prefer fast methods; for heavy model fits on wide data use solver/iteration limits instead of huge max_iter, and do not rerun long fits needlessly.
- Unless the question says otherwise, use common defaults: random_state=42, test_size=0.2, default model hyperparameters.
- As soon as you have a candidate answer, write it to /workdir/answer.txt; you may overwrite it later if you find a mistake.

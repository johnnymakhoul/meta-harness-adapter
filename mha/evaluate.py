"""Evaluate a harness on a task set, and validate proposed harnesses before spending a full eval."""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .runner import run_trial
from .store import HARNESSES, eval_dir, load_results, summarize
from .tasks import Task, read_set


def evaluate(harness: str, model: str = "lfm3-pi", taskset: str = "search", jobs: int = 3,
             task_ids: list[str] | None = None, timeout: float | None = None, rerun: bool = False) -> dict:
    hdir = HARNESSES / harness
    if not (hdir / "agent.sh").exists():
        raise SystemExit(f"{hdir}/agent.sh not found")
    out = eval_dir(harness, model, taskset)
    ids = task_ids or read_set(taskset)
    todo = []
    for tid in ids:
        rf = out / tid / "result.json"
        if not rerun and rf.exists() and not json.loads(rf.read_text()).get("error"):
            continue
        todo.append(tid)
    print(f"[eval] {harness} / {model} / {taskset}: {len(ids) - len(todo)} cached, {len(todo)} to run (j={jobs})", flush=True)

    def one(tid: str) -> dict:
        return run_trial(hdir, model, Task.load(tid), out / tid, timeout=timeout)

    with ThreadPoolExecutor(jobs) as ex:
        futs = {ex.submit(one, t): t for t in todo}
        for i, f in enumerate(as_completed(futs), 1):
            r = f.result()
            mark = "ERR" if r.get("error") else ("PASS" if r["correctness"] >= 1 else "fail")
            print(f"  [{i}/{len(todo)}] {mark:4} {r['task']}  tools={r.get('tool_calls')} "
                  f"{r.get('agent_seconds')}s  ans={str(r.get('answer'))[:40]!r} gold={str(r.get('gold'))[:40]!r}"
                  + (f"  {r['error'][:120]}" if r.get("error") else ""), flush=True)

    results = [r for r in load_results(out) if r["task"] in ids]
    summary = summarize(results)
    (out / "summary.json").write_text(json.dumps({"harness": harness, "model": model, "set": taskset, **summary}, indent=2))
    print(json.dumps(summary, indent=2))
    return summary


FORBIDDEN = [
    (r"/tests\b", "reads the verifier's test directory"),
    (r"EXPECTED_ANSWER|reward\.txt|grader", "touches the verifier"),
    (r"(?<![\w-])pi\s+(-|--)", "calls pi directly; use mha-pi so calls are traced"),
    (r"(api\.openai|anthropic\.com|openrouter|generativelanguage)", "calls an outside model"),
]


def validate(harness: str, smoke_task: str | None = None, model: str = "lfm3-pi") -> list[str]:
    """Static checks + optional one-task smoke run. Returns a list of problems (empty = ok)."""
    hdir = HARNESSES / harness
    problems = []
    if not (hdir / "agent.sh").exists():
        return [f"missing {hdir}/agent.sh"]
    golds = set()
    for tid in read_set("search"):
        try:
            golds.add(Task.load(tid).verifier_env.get("EXPECTED_ANSWER", "").strip().lower())
        except Exception:
            pass
    golds = {g for g in golds if len(g) >= 4 and not re.fullmatch(r"(yes|no|true|false|none|not applicable)", g)}
    for f in hdir.rglob("*"):
        if not f.is_file():
            continue
        text = f.read_text(errors="ignore")
        for pat, why in FORBIDDEN:
            if re.search(pat, text):
                problems.append(f"{f.relative_to(hdir)}: {why} (/{pat}/)")
        low = text.lower()
        for g in golds:
            if re.search(rf"(?<![\w.]){re.escape(g)}(?![\w.])", low):
                problems.append(f"{f.relative_to(hdir)}: contains a search-set gold answer {g!r}")
    if "mha-pi" not in (hdir / "agent.sh").read_text() and not any(
            "mha-pi" in f.read_text(errors="ignore") for f in hdir.rglob("*") if f.is_file()):
        problems.append("harness never calls mha-pi (the model)")
    if problems or not smoke_task:
        return problems
    out = Path(eval_dir(harness, model, "smoke"))
    r = run_trial(hdir, model, Task.load(smoke_task), out / smoke_task, timeout=300)
    if r.get("error"):
        problems.append(f"smoke run error: {r['error']}")
    elif not r.get("pi_calls"):
        problems.append("smoke run made no model calls")
    if r.get("answer") is None:
        problems.append("smoke run wrote no /workdir/answer.txt")
    return problems

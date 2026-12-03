"""mha: query and drive the Meta-Harness experience store.

  mha make-sets                       build tasksets/search.txt and tasksets/test.txt
  mha eval <harness> [--set search]   evaluate a harness (results cached per task)
  mha validate <harness> [--smoke]    static checks (+ one-task smoke run) before a full eval
  mha ls [--set search]               every evaluated harness, best first
  mha frontier [--set search]         Pareto front: pass rate vs tokens
  mha show <harness>                  per-task results for one harness
  mha failures <harness>              failed tasks: answer vs gold, trace path
  mha diff <a> <b>                    per-task outcome changes + code diff
  mha trace <harness> <task>          readable transcript of one trial
  mha propose / mha search            run the proposer (Claude Code) -- see mha/search.py
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

from . import store
from .store import HARNESSES, eval_dir, load_results


def _table(rows: list[dict], cols: list[str]) -> None:
    if not rows:
        print("(none)")
        return
    w = {c: max(len(c), *(len(str(r.get(c, ""))) for r in rows)) for c in cols}
    print("  ".join(c.ljust(w[c]) for c in cols))
    for r in rows:
        print("  ".join(str(r.get(c, "")).ljust(w[c]) for c in cols))


COLS = ["harness", "model", "set", "n", "pass_rate", "solved", "errors", "timeouts", "mean_tool_calls",
        "mean_tokens", "mean_seconds"]


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="mha", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("make-sets"); s.add_argument("--search", type=int, default=30); s.add_argument("--test", type=int, default=40)
    s = sub.add_parser("eval"); s.add_argument("harness"); s.add_argument("--model", default="lfm3-pi")
    s.add_argument("--set", default="search"); s.add_argument("-j", "--jobs", type=int, default=3)
    s.add_argument("--tasks", nargs="*"); s.add_argument("--timeout", type=float); s.add_argument("--rerun", action="store_true")
    s = sub.add_parser("validate"); s.add_argument("harness"); s.add_argument("--smoke", action="store_true")
    for name in ("ls", "frontier"):
        s = sub.add_parser(name); s.add_argument("--set", default="search"); s.add_argument("--model")
    for name in ("show", "failures"):
        s = sub.add_parser(name); s.add_argument("harness"); s.add_argument("--model", default="lfm3-pi"); s.add_argument("--set", default="search")
    s = sub.add_parser("diff"); s.add_argument("a"); s.add_argument("b"); s.add_argument("--model", default="lfm3-pi"); s.add_argument("--set", default="search")
    s = sub.add_parser("trace"); s.add_argument("harness"); s.add_argument("task"); s.add_argument("--model", default="lfm3-pi"); s.add_argument("--set", default="search")
    s.add_argument("--chars", type=int, default=600)
    s = sub.add_parser("propose"); s.add_argument("-k", type=int, default=2); s.add_argument("--iteration", type=int)
    s = sub.add_parser("search"); s.add_argument("--iters", type=int, default=5); s.add_argument("-k", type=int, default=2)
    s.add_argument("-j", "--jobs", type=int, default=3)
    a = p.parse_args(argv)

    if a.cmd == "make-sets":
        from .tasks import make_sets
        make_sets(a.search, a.test)
    elif a.cmd == "eval":
        from .evaluate import evaluate
        evaluate(a.harness, a.model, a.set, a.jobs, a.tasks, a.timeout, a.rerun)
    elif a.cmd == "validate":
        from .evaluate import validate
        from .tasks import read_set
        probs = validate(a.harness, read_set("search")[0] if a.smoke else None)
        print("OK" if not probs else "\n".join(f"- {x}" for x in probs))
        sys.exit(1 if probs else 0)
    elif a.cmd in ("ls", "frontier"):
        rows = [r for r in store.all_evals() if r["set"] == a.set and (not a.model or r["model"] == a.model)]
        rows = store.pareto(rows) if a.cmd == "frontier" else sorted(rows, key=lambda r: -(r["pass_rate"] or 0))
        _table(rows, COLS)
    elif a.cmd in ("show", "failures"):
        rs = load_results(eval_dir(a.harness, a.model, a.set))
        if a.cmd == "failures":
            rs = [r for r in rs if r.get("correctness", 0) < 1]
        rows = [{"task": r["task"], "diff": r.get("difficulty"), "ok": "PASS" if r.get("correctness", 0) >= 1 else ("ERR" if r.get("error") else "fail"),
                 "tools": r.get("tool_calls"), "secs": r.get("agent_seconds"), "timeout": r.get("timed_out"),
                 "answer": repr((r.get("answer") or "")[:30]), "gold": repr((r.get("gold") or "")[:30])} for r in rs]
        _table(rows, ["task", "diff", "ok", "tools", "secs", "timeout", "answer", "gold"])
        print(f"\ntraces: {eval_dir(a.harness, a.model, a.set)}/<task>/trace/pi-*.jsonl")
    elif a.cmd == "diff":
        ra = {r["task"]: r for r in load_results(eval_dir(a.a, a.model, a.set))}
        rb = {r["task"]: r for r in load_results(eval_dir(a.b, a.model, a.set))}
        for t in sorted(set(ra) & set(rb)):
            ca, cb = ra[t].get("correctness", 0) >= 1, rb[t].get("correctness", 0) >= 1
            if ca != cb:
                print(f"{'GAINED' if cb else 'LOST  '} {t}  {a.a}:{ra[t].get('answer')!r}  {a.b}:{rb[t].get('answer')!r}  gold:{rb[t].get('gold')!r}")
        print()
        subprocess.run(["diff", "-ru", str(HARNESSES / a.a), str(HARNESSES / a.b)])
    elif a.cmd == "trace":
        d = eval_dir(a.harness, a.model, a.set) / a.task
        r = json.loads((d / "result.json").read_text())
        print(f"# {a.task}  correctness={r.get('correctness')} answer={r.get('answer')!r} gold={r.get('gold')!r}")
        for f in sorted((d / "trace").glob("pi-*.jsonl")):
            print(f"\n## {f.name}")
            for line in f.read_text().splitlines():
                e = json.loads(line)
                if e.get("type") != "agent_end":
                    continue
                for m in e.get("messages", []):
                    role = m.get("role")
                    if role == "system":
                        continue
                    for c in m.get("content", []) if isinstance(m.get("content"), list) else [{"type": "text", "text": m.get("content")}]:
                        t = c.get("type")
                        if t == "text":
                            print(f"[{role}] {str(c.get('text'))[:a.chars]}")
                        elif t == "thinking":
                            print(f"[{role} thinking] {str(c.get('thinking'))[:a.chars]}")
                        elif t == "toolCall":
                            print(f"[tool call] {c.get('name')} {json.dumps(c.get('arguments'))[:a.chars]}")
        print(f"\n--- agent.log tail\n{(d / 'agent.log').read_text()[-800:]}")
    elif a.cmd == "propose":
        from .search import propose
        propose(a.k, a.iteration)
    elif a.cmd == "search":
        from .search import search
        search(a.iters, a.k, a.jobs)


if __name__ == "__main__":
    main()

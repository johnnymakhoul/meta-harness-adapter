"""Experience store: every evaluation of a harness lives under store/evals/<harness>__<model>__<set>/."""
from __future__ import annotations

import json
from pathlib import Path

from .tasks import ROOT

HARNESSES = ROOT / "harnesses"
EVALS = ROOT / "store" / "evals"


def eval_dir(harness: str, model: str, taskset: str) -> Path:
    return EVALS / f"{harness}__{model}__{taskset}"


def load_results(d: Path) -> list[dict]:
    out = []
    for f in sorted(d.glob("*/result.json")):
        out.append(json.loads(f.read_text()))
    return out


def summarize(results: list[dict]) -> dict:
    ok = [r for r in results if not r.get("error")]
    n = len(ok)
    solved = [r for r in ok if r.get("correctness", 0) >= 1]
    mean = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    return {
        "n": n,
        "errors": len(results) - n,
        "pass_rate": round(len(solved) / n, 3) if n else None,
        "solved": len(solved),
        "timeouts": sum(1 for r in ok if r.get("timed_out")),
        "mean_tool_calls": mean([r.get("tool_calls", 0) for r in ok]),
        "mean_turns": mean([r.get("turns", 0) for r in ok]),
        "mean_tokens": mean([r.get("input_tokens", 0) + r.get("output_tokens", 0) for r in ok]),
        "mean_output_tokens": mean([r.get("output_tokens", 0) for r in ok]),
        "mean_seconds": mean([r.get("agent_seconds", 0) for r in ok]),
        "by_difficulty": {
            t: f"{sum(1 for r in ok if r.get('difficulty') == t and r.get('correctness', 0) >= 1)}/"
               f"{sum(1 for r in ok if r.get('difficulty') == t)}"
            for t in ("easy", "medium", "hard")
        },
    }


def all_evals() -> list[dict]:
    rows = []
    for d in sorted(EVALS.glob("*__*__*")):
        harness, model, taskset = d.name.split("__")
        s = summarize(load_results(d))
        rows.append({"harness": harness, "model": model, "set": taskset, **s})
    return rows


def pareto(rows: list[dict], cost: str = "mean_tokens") -> list[dict]:
    """Non-dominated rows: higher pass_rate, lower cost."""
    rows = [r for r in rows if r["pass_rate"] is not None and r[cost] is not None]
    front = []
    for r in rows:
        dominated = any(
            o is not r and o["pass_rate"] >= r["pass_rate"] and o[cost] <= r[cost]
            and (o["pass_rate"] > r["pass_rate"] or o[cost] < r[cost]) for o in rows)
        if not dominated:
            front.append(r)
    return sorted(front, key=lambda r: -r["pass_rate"])

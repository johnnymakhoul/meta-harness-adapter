"""The Meta-Harness outer loop: Claude Code proposes harnesses, we validate and evaluate them."""
from __future__ import annotations

import re
import subprocess
import time

from .evaluate import evaluate, validate
from .store import HARNESSES, all_evals
from .tasks import ROOT, read_set

SKILL = ROOT / "skills" / "meta-harness-pi.md"
LOGS = ROOT / "store" / "proposer"
ALLOWED_TOOLS = [
    "Read", "Grep", "Glob",
    "Edit(harnesses/**)", "Write(harnesses/**)",
    "Bash(uv run mha:*)", "Bash(ls:*)", "Bash(cat:*)", "Bash(head:*)", "Bash(tail:*)", "Bash(grep:*)",
    "Bash(diff:*)", "Bash(wc:*)", "Bash(jq:*)", "Bash(chmod +x harnesses/:*)",
]


def _harness_ids() -> set[str]:
    return {p.name for p in HARNESSES.iterdir() if p.is_dir()}


def _next_number() -> int:
    nums = [int(m.group(1)) for h in _harness_ids() if (m := re.match(r"h(\d+)_", h))]
    return max(nums, default=0) + 1


def propose(k: int = 2, iteration: int | None = None, model: str | None = None) -> list[str]:
    before = _harness_ids()
    nxt = _next_number()
    iteration = iteration or nxt
    skill = SKILL.read_text().replace("{k}", str(k)).replace("{next:03d}", f"{nxt:03d}") \
        .replace("{next1:03d}", f"{nxt + 1:03d}").replace("{next}", str(nxt))
    prompt = (f"Meta-Harness iteration {iteration}. Follow the proposer instructions in your system prompt: "
              f"study the history, then write {k} new harnesses starting at h{nxt:03d}.")
    cmd = ["claude", "-p", prompt, "--append-system-prompt", skill, "--allowedTools", *ALLOWED_TOOLS,
           "--output-format", "text"]
    if model:
        cmd += ["--model", model]
    LOGS.mkdir(parents=True, exist_ok=True)
    log = LOGS / f"iter_{iteration:03d}.md"
    print(f"[propose] iteration {iteration}: claude writing h{nxt:03d}.. (log: {log.relative_to(ROOT)})", flush=True)
    t0 = time.time()
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    log.write_text(f"# Proposer iteration {iteration}\n\n{r.stdout}\n\n<!-- stderr:\n{r.stderr[-3000:]}\n-->\n")
    new = sorted(_harness_ids() - before)
    print(f"[propose] done in {time.time() - t0:.0f}s: {new or 'no new harnesses'}", flush=True)
    return new


def search(iters: int = 5, k: int = 2, jobs: int = 3, model: str | None = None) -> None:
    smoke = read_set("search")[0]
    for it in range(1, iters + 1):
        for h in propose(k, model=model):
            problems = validate(h, smoke_task=smoke)
            if problems:
                print(f"[search] {h} rejected:\n  " + "\n  ".join(problems), flush=True)
                (HARNESSES / h / "REJECTED.md").write_text("Rejected by validation:\n\n" + "\n".join(f"- {p}" for p in problems))
                continue
            evaluate(h, jobs=jobs)
        rows = sorted([r for r in all_evals() if r["set"] == "search"], key=lambda r: -(r["pass_rate"] or 0))
        print(f"\n[search] after iteration {it}:")
        for r in rows[:8]:
            print(f"  {r['harness']:32} pass={r['pass_rate']}  tools={r['mean_tool_calls']}  tokens={r['mean_tokens']}  secs={r['mean_seconds']}")
        print(flush=True)

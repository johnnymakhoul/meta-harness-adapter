"""digest.py TRACE_JSONL: compact transcript of one pi run (the bash commands it ran and their
outputs, truncated), for the reviewer call. Never computes anything about the data."""
import json
import sys

steps = []
for line in open(sys.argv[1], errors="replace"):
    try:
        e = json.loads(line)
    except ValueError:
        continue
    t = e.get("type")
    if t == "tool_execution_start":
        args = e.get("args") or {}
        cmd = args.get("command") or args.get("path") or json.dumps(args)[:300]
        steps.append([str(cmd), ""])
    elif t == "tool_execution_end" and steps:
        res = e.get("result") or {}
        txt = "".join(c.get("text", "") for c in res.get("content", []) if isinstance(c, dict))
        steps[-1][1] = txt

steps = [s for s in steps if "answer.txt" not in s[0] or len(s[0]) > 120]
out = []
for i, (cmd, res) in enumerate(steps[-6:], 1):
    cmd = cmd if len(cmd) <= 1400 else cmd[:700] + "\n...\n" + cmd[-700:]
    res = res.strip()
    res = res if len(res) <= 700 else res[:300] + "\n...\n" + res[-400:]
    out.append(f"### Step {i}: code\n{cmd}\n### Step {i}: output\n{res}")
print("\n\n".join(out))

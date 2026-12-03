#!/usr/bin/env python3
"""Clean /workdir/answer.txt; if it is missing/empty, fall back to the model's final text.

Formatting only: strips whitespace, wrapping quotes/backticks, a leading 'Answer:' label and
a trailing period. Never computes anything.
"""
import os
import re
import sys

ANS = "/workdir/answer.txt"
stdout_file = sys.argv[1] if len(sys.argv) > 1 else ""


def clean(s):
    s = s.strip()
    # keep the last non-empty line if the model wrote several lines
    lines = [l.strip() for l in s.splitlines() if l.strip()]
    if not lines:
        return ""
    if len(lines) > 1:
        lines = [re.sub(r"^(final answer|answer)\s*[:=]\s*", "", l, flags=re.I).strip() for l in lines]
        lines = [l for l in lines if l]
        s = ", ".join(lines) if len(lines) <= 30 and all(len(l) < 60 for l in lines) else lines[-1]
    else:
        s = lines[0]
    s = re.sub(r"^\*\*|\*\*$", "", s).strip()
    s = re.sub(r"^(final answer|answer)\s*[:=]\s*", "", s, flags=re.I).strip()
    for _ in range(2):
        if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'`":
            s = s[1:-1].strip()
    if s.endswith(".") and len(s) > 1:
        s = s[:-1].strip()
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s):  # 95,293 -> 95293
        s = s.replace(",", "")
    return s


cur = ""
if os.path.exists(ANS):
    cur = open(ANS, errors="ignore").read()
if not cur.strip() and stdout_file and os.path.exists(stdout_file):
    txt = open(stdout_file, errors="ignore").read().strip()
    lines = [l for l in txt.splitlines() if l.strip()]
    if lines and len(lines[-1]) < 100:
        cur = lines[-1]
new = clean(cur)
if new:
    with open(ANS, "w") as f:
        f.write(new)
print(f"[finalize] answer={new!r}")

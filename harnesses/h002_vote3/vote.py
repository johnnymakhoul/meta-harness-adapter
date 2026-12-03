#!/usr/bin/env python3
"""Self-consistency over independent attempts.

usage: vote.py <cand_dir> [--check]
  cand_dir holds ans_<k>.txt (answer.txt of attempt k) and out_<k>.txt (model stdout).
  --check : exit 0 if the attempts so far already have a 2-vote majority (or only one usable
            answer exists and no more attempts are wanted), 1 otherwise. Writes nothing.
  default : majority vote, ties go to the earliest attempt; writes /workdir/answer.txt.
Formatting-only cleanup is applied to each candidate; nothing is computed here.
"""
import glob
import os
import re
import sys

ANS = "/workdir/answer.txt"


def clean(s):
    s = (s or "").strip()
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
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s):
        s = s.replace(",", "")
    return s


def candidate(d, k):
    a = ""
    p = os.path.join(d, f"ans_{k}.txt")
    if os.path.exists(p):
        a = open(p, errors="ignore").read()
    if not a.strip():
        o = os.path.join(d, f"out_{k}.txt")
        if os.path.exists(o):
            lines = [l for l in open(o, errors="ignore").read().splitlines() if l.strip()]
            if lines and len(lines[-1]) < 100:
                a = lines[-1]
    return clean(a)


def num(s):
    try:
        return float(s.replace("%", "").strip())
    except ValueError:
        return None


def same(a, b):
    if a.lower() == b.lower():
        return True
    x, y = num(a), num(b)
    if x is not None and y is not None:
        if abs(x - y) <= 1e-3 * max(1.0, abs(x), abs(y)):
            return True
        return round(x, 2) == round(y, 2)
    norm = lambda s: sorted(t.strip().lower() for t in s.split(","))
    return "," in a and norm(a) == norm(b)


def main():
    d = sys.argv[1]
    check = "--check" in sys.argv
    ks = sorted(int(re.findall(r"\d+", os.path.basename(p))[0]) for p in glob.glob(os.path.join(d, "out_*.txt")))
    cands = [(k, candidate(d, k)) for k in ks]
    cands = [(k, a) for k, a in cands if a and a.lower() not in ("none", "nan", "error")]
    groups = []  # [rep_answer, first_k, count]
    for k, a in cands:
        for g in groups:
            if same(g[0], a):
                g[2] += 1
                break
        else:
            groups.append([a, k, 1])
    print(f"[vote] candidates={cands!r}")
    if check:
        sys.exit(0 if any(g[2] >= 2 for g in groups) else 1)
    if not groups:
        print("[vote] no usable answer")
        return
    best = max(groups, key=lambda g: (g[2], -g[1]))
    with open(ANS, "w") as f:
        f.write(best[0])
    print(f"[vote] answer={best[0]!r} votes={best[2]}/{len(cands)}")


if __name__ == "__main__":
    main()

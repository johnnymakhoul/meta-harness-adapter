"""finalize.py STDOUT_FILE: formatting-only cleanup of /workdir/answer.txt.

Strips whitespace, wrapping quotes/backticks, an 'Answer:' prefix and a trailing period.
If answer.txt is missing or empty, falls back to an 'Answer: X' line (or the last short line)
of the model's final message.
"""
import re
import sys

ANS = "/workdir/answer.txt"


def clean(s: str) -> str:
    s = s.strip()
    s = re.sub(r"^\*\*|\*\*$", "", s).strip()
    s = re.sub(r"^(final\s+)?answer\s*[:=]\s*", "", s, flags=re.I).strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'`":
        s = s[1:-1].strip()
    if s.endswith(".") and len(s) > 1:
        s = s[:-1].strip()
    lines = [l.strip() for l in s.splitlines() if l.strip()]
    if len(lines) > 1:
        s = ", ".join(lines)
    return s


def fallback(stdout: str) -> str:
    m = re.findall(r"(?:final\s+)?answer\s*[:=]\s*\**\s*([^\n*]+)", stdout, flags=re.I)
    if m:
        return m[-1]
    lines = [l.strip() for l in stdout.splitlines() if l.strip() and not l.startswith("```")]
    for l in reversed(lines):
        if len(l) <= 60:
            return l
    return ""


def main():
    try:
        cur = open(ANS).read()
    except OSError:
        cur = ""
    if not cur.strip() and len(sys.argv) > 1:
        try:
            cur = fallback(open(sys.argv[1]).read())
        except OSError:
            cur = ""
    ans = clean(cur)
    with open(ANS, "w") as f:
        f.write(ans)
    print(f"[finalize] answer={ans!r}")


if __name__ == "__main__":
    main()

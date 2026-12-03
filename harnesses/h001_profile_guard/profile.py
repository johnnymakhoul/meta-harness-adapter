#!/usr/bin/env python3
"""Deterministic data profile of /home/user/input, printed as compact text for the prompt.

Shows exact column names (repr, so stray whitespace is visible), dtypes, missing counts,
sample values, a warning when a CSV seems to have no header row, and best-effort text from
PDFs/plain-text files (the sandbox has no PDF tooling). Never computes anything task-specific.
"""
import os
import re
import signal
import sys
import zlib

INPUT = sys.argv[1] if len(sys.argv) > 1 else "/home/user/input"
MAX_TOTAL = 7000
out = []


def emit(s=""):
    out.append(s)


def human(n):
    for u in ["B", "KB", "MB", "GB"]:
        if n < 1024:
            return f"{n:.0f}{u}"
        n /= 1024
    return f"{n:.1f}TB"


def pdf_text(path, limit=2500):
    try:
        data = open(path, "rb").read()
    except Exception:
        return ""
    chunks = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        raw = m.group(1)
        try:
            dec = zlib.decompress(raw)
        except Exception:
            try:
                dec = zlib.decompressobj().decompress(raw)
            except Exception:
                continue
        if b"Tj" not in dec and b"TJ" not in dec:
            continue
        for tm in re.finditer(rb"\[(.*?)\]\s*TJ|\((.*?)\)\s*Tj", dec, re.S):
            if tm.group(1) is not None:
                parts = re.findall(rb"\(((?:\\.|[^\\)])*)\)", tm.group(1))
                s = b"".join(parts)
            else:
                s = tm.group(2)
            s = re.sub(rb"\\([nrt()\\])", lambda x: {b"n": b" ", b"r": b" ", b"t": b" "}.get(x.group(1), x.group(1)), s)
            chunks.append(s.decode("latin-1", "ignore"))
        chunks.append(" ")
        if sum(len(c) for c in chunks) > limit * 3:
            break
    text = re.sub(r"\s+", " ", "".join(chunks)).strip()
    if not text:
        return ""
    printable = sum(ch.isalnum() or ch in " .,;:%()-/'\"" for ch in text) / max(1, len(text))
    if printable < 0.85:
        return ""
    return text[:limit]


def looks_numeric(s):
    try:
        float(str(s).strip())
        return True
    except ValueError:
        return False


def profile_frame(df, name, sampled_note=""):
    import pandas as pd

    emit(f"shape: {df.shape[0]} rows x {df.shape[1]} cols{sampled_note}")
    cols = list(df.columns)
    numeric_hdr = [str(c).strip() for c in cols if looks_numeric(c)]
    all_years = all(re.fullmatch(r"(18|19|20)\d\d", h) for h in numeric_hdr)
    if cols and len(numeric_hdr) >= max(2, len(cols) // 2) and not all_years:
        emit("WARNING: the header row looks like data -> this file probably has NO header; "
             "read it with pd.read_csv(path, header=None).")
    ws = [c for c in cols if isinstance(c, str) and c != c.strip()]
    if ws:
        emit(f"NOTE: column names with leading/trailing spaces: {ws!r} (use them exactly, or df.columns = df.columns.str.strip())")
    emit("columns (exact name | dtype | missing | unique | examples):")
    shown = 0
    for c in cols:
        if shown >= 40:
            emit(f"  ... {len(cols) - shown} more columns")
            break
        s = df[c]
        try:
            nun = s.nunique(dropna=True)
        except Exception:
            nun = -1
        miss = int(s.isna().sum())
        try:
            ex = s.dropna().unique()[:4]
            ex = ", ".join(repr(x)[:30] for x in ex)
        except Exception:
            ex = ""
        line = f"  {c!r} | {s.dtype} | {miss} | {nun} | {ex}"
        if s.dtype == object or str(s.dtype).startswith("str"):
            vals = s.dropna().astype(str)
            if len(vals) and vals.str.strip().isin(["?", "", "NA", "N/A", "-", "null"]).any():
                line += "  [contains placeholder missing values like '?' or '']"
            elif len(vals) and vals.head(200).str.replace(r"[,\s$%]", "", regex=True).map(looks_numeric).mean() > 0.9:
                line += "  [numbers stored as text]"
        emit(line)
        shown += 1


class Budget(BaseException):
    """Raised by SIGALRM; a BaseException so inner `except Exception` blocks don't swallow it."""


def _alarm(signum, frame):
    raise Budget()


def main():
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(30)
    try:
        files = sorted(os.listdir(INPUT))
    except Exception as e:
        print(f"(could not list {INPUT}: {e})")
        return
    emit(f"Files in {INPUT}:")
    for f in files:
        p = os.path.join(INPUT, f)
        if os.path.isfile(p):
            emit(f"  {f!r} ({human(os.path.getsize(p))})")
    for f in files:
        p = os.path.join(INPUT, f)
        if not os.path.isfile(p):
            continue
        ext = os.path.splitext(f)[1].lower()
        size = os.path.getsize(p)
        try:
            if ext in (".csv", ".tsv", ".data"):
                import pandas as pd
                big = size > 20 * 1024 * 1024
                kw = dict(sep="\t" if ext == ".tsv" else ",", low_memory=False)
                note = ""
                if big:
                    kw["nrows"] = 2000
                    n = 0
                    with open(p, "rb") as fh:
                        for chunk in iter(lambda: fh.read(1 << 22), b""):
                            n += chunk.count(b"\n")
                    note = f" (stats from first 2000 rows only; file has ~{n} lines)"

                def load(**extra):
                    try:
                        return pd.read_csv(p, **kw, **extra)
                    except UnicodeDecodeError:
                        return pd.read_csv(p, encoding="latin-1", **kw, **extra)

                df = load()
                if df.shape[1] == 1 and ";" in str(df.columns[0]):
                    kw["sep"] = ";"
                    df = load()
                    emit(f"NOTE: {f} is semicolon-separated (sep=';')")
                emit(f"\n== {f} ==")
                profile_frame(df, f, note)
            elif ext in (".xlsx", ".xls"):
                import pandas as pd
                sheets = pd.read_excel(p, sheet_name=None)
                for sh, df in list(sheets.items())[:4]:
                    emit(f"\n== {f} [sheet {sh!r}] ==")
                    profile_frame(df, f)
            elif ext == ".json":
                import pandas as pd
                emit(f"\n== {f} ==")
                try:
                    df = pd.read_json(p)
                    profile_frame(df, f)
                except Exception:
                    emit(open(p, errors="ignore").read(800))
            elif ext == ".pdf":
                t = pdf_text(p)
                emit(f"\n== {f} (extracted text, best effort; no PDF tools are installed) ==")
                emit(t if t else "(text not extractable; ignore this file)")
            elif ext in (".txt", ".md"):
                emit(f"\n== {f} (first 1500 chars) ==")
                emit(open(p, errors="ignore").read(1500))
        except Budget:
            emit(f"\n(profiling stopped early: time budget)")
            break
        except Exception as e:
            emit(f"\n== {f} == (profile failed: {type(e).__name__}: {str(e)[:120]})")


if __name__ == "__main__":
    try:
        main()
    except Budget:
        emit("\n(profiling stopped early: time budget)")
    finally:
        signal.alarm(0)
        text = "\n".join(out)
        if len(text) > MAX_TOTAL:
            text = text[:MAX_TOTAL] + "\n... (profile truncated)"
        print(text)

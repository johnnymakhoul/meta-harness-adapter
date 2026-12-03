"""check.py INSTRUCTION ANSWER: print a short reason if the answer's FORM does not fit the
question, else print nothing. Purely syntactic; never looks at the data or computes anything.
Kept deliberately conservative: a false flag costs a second model call.
"""
import re
import sys

YESNO_START = {"is", "are", "does", "do", "did", "was", "were", "can", "has", "have",
               "should", "will", "could", "would"}
LABEL_WORDS = r"(feature|variable|predictor|factor|contributor|attribute|column|country|city|name)s?"
NUM = re.compile(r"^[-+]?(\d+(\.\d*)?|\.\d+)([eE][-+]?\d+)?%?$")


def question(text: str) -> str:
    m = re.search(r"Question:\s*\n(.*?)(\n\s*\n|$)", text, flags=re.S)
    return (m.group(1) if m else text).strip()


def main():
    q = question(open(sys.argv[1]).read())
    try:
        a = open(sys.argv[2]).read().strip()
    except OSError:
        a = ""
    ql = q.lower()
    first = re.sub(r"[^a-z]", " ", ql).split()[:1]
    if not a:
        print("no answer was written to /workdir/answer.txt.")
        return
    if a.lower() == "not applicable":
        return
    is_num = bool(NUM.match(a.replace(",", "")))
    if first and first[0] in YESNO_START and " or " not in ql:
        if a.lower() not in ("yes", "no", "true", "false"):
            print(f"the question is a yes/no question, but the answer `{a}` is not yes or no. "
                  "The answer must be exactly yes or no.")
            return
    if is_num and re.search(r"\b(which|what|who)\b", ql) and re.search(r"\b" + LABEL_WORDS + r"\b", ql) \
            and not re.search(r"\b(how many|number of|count|value|score|coefficient|percentage|ratio|rate)\b", ql):
        print(f"the question asks for a name (e.g. a feature/variable/column name), but the answer `{a}` "
              "is a number. Write the name itself, spelled exactly as in the data.")
        return
    if re.search(r",? and how (many|much)\b", ql) and "," not in a:
        print(f"the question asks for two values, but the answer `{a}` has only one. "
              "Write both values as a comma-separated list, in the order asked.")
        return


if __name__ == "__main__":
    main()

"""Scores the AI, and the checker, against answers read from the document separately.

  python score.py amcor
  python score.py bestbuy pepsico ebay

If there is no answer key yet, a blank one is created in answer_keys. Read the document yourself
and fill in correct_value BEFORE looking at the AI's answer, then run this again.

  money in millions, ratios like 3.9, percent like 0.875, dates like 2027-04-26,
  and the word none if the document does not give the term.
  If there are two facilities, copy the row and give each its own value.
"""
import argparse
import csv
import re
from collections import defaultdict

from checker.case import ROOT, load_case
from checker.figures import same
from checker.verify import check_all, read_value


def read_answer(text, kind):
    """Returns None for 'none'. Copes with Excel rewriting dates as 26/04/2027 or 4/26/2027."""
    text = text.strip()
    if text.lower() == "none":
        return None
    slashes = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text) if kind == "date" else None
    if slashes:
        a, b, year = int(slashes[1]), int(slashes[2]), slashes[3]
        if a <= 12 and b <= 12 and a != b:
            raise SystemExit(f"'{text}' could be day first or month first. Type it as '{year}-{b:02d}-{a:02d} or "
                             f"'{year}-{a:02d}-{b:02d}, with the apostrophe in front so Excel leaves it alone.")
        day, month = (a, b) if b <= 12 else (b, a)
        text = f"{year}-{month:02d}-{day:02d}"
    value = read_value(text if kind == "date" else text.rstrip("m"), kind)
    if value is None:
        raise SystemExit(f"Cannot read '{text}' in the answer key as a {kind}.")
    return value


def load_key(name, part, terms):
    """The correct answers for each term that has been filled in."""
    path, truth = ROOT / "answer_keys" / f"{name}_{part}.csv", defaultdict(list)
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if row["term"] in terms and (row["correct_value"] or "").strip():
                    truth[row["term"]].append(read_answer(row["correct_value"], terms[row["term"]]["kind"]))
    return truth


def create_key(name, part, terms):
    path = ROOT / "answer_keys" / f"{name}_{part}.csv"
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["term", "kind", "correct_value", "page", "question"])
            writer.writerows([t, d["kind"], "", "", d["question"]] for t, d in terms.items())
        print(f"Created answer_keys/{path.name}. Fill in correct_value by hand, then run this again.")


def is_right(result, answers):
    if result.value is None:
        return answers == [None]
    if result.kind != "date" and not isinstance(result.value, float):
        return False  # the AI did not give a number
    return any(a is not None and same(result.value, a, result.kind) for a in answers)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("names", nargs="+")
    scored, blank = [], 0
    for name in p.parse_args().names:
        for part, (items, terms, doc) in load_case(name).items():
            create_key(name, part, terms)
            truth = load_key(name, part, terms)
            for r in check_all(items, terms, doc):
                if r.term not in truth:
                    blank += 1
                    continue
                if r.kind == "date" and r.value and read_value(r.value, "date") is None:
                    blank += 1  # a formula such as "364 days after the Effective Date" needs a person
                    continue
                right = is_right(r, truth[r.term])
                scored.append((right, r.status in ("PASS", "ABSENT")))
                if not right:
                    found = ", ".join("none" if t is None else str(t) for t in truth[r.term])
                    print(f"  {name} {r.term}: AI said {r.value or 'not found'}, correct is {found}. Checker said {r.status}")
    if blank:
        print(f"{blank} answers could not be scored: no correct_value yet, or the date is a formula.")
    if scored:
        right, wrong = [ok for r, ok in scored if r], [ok for r, ok in scored if not r]
        print(f"\nAI got {len(right)} of {len(scored)} answers right.")
        print(f"Checker stopped {wrong.count(False)} of the {len(wrong)} wrong answers.")
        print(f"Checker cleared {right.count(True)} of the {len(right)} right answers without a person.")


if __name__ == "__main__":
    main()

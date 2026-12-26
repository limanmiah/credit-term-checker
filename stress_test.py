"""Attacks the checker and counts what gets through.

  python stress_test.py amcor bestbuy pepsico

Three attacks, on every term:
  1. Every other figure   each figure of the right kind in the whole document is submitted as the
                          answer. Nothing is sampled, and terms the document does not have are included
  2. Altered answers      digits misread, quotes made up, units confused, pages wrong, tranches swapped
  3. Missed terms         each term the document does have is reported as not found

A wrong answer "gets through" if it comes out as PASS or ABSENT, because nobody would look at it
again. The right answers come from answer_keys where one is filled in, otherwise from the AI.
"""
import argparse
from collections import Counter

from checker.case import ROOT, load_case
from checker.credit_maths import tie_out
from checker.figures import same
from checker.verify import check_all, read_value
from score import load_key

INVENTED = {"money": "amounts to ${} million in total", "ratio": "shall not exceed {} to 1.00",
            "percent": "equal to {}% per annum", "date": "final repayment falls on 14 March {}"}


def misread(value, kind):
    """One digit wrong, trying each digit in turn: 3.9 gives 4.9 and 3.0."""
    if kind == "date":
        year, rest = int(value[:4]), value[4:]
        return [f"{year + 1}{rest}", f"{year - 1}{rest}", f"{year}-{int(rest[1:3]) % 12 + 1:02d}{rest[3:]}"]
    text = f"{value:g}"
    return [float(text[:i] + str((int(c) + 1) % 10) + text[i + 1:]) for i, c in enumerate(text) if c.isdigit()]


def words_around(doc, page, figure):
    text = doc.pages[page]
    return (" ".join(text[:figure.start].split(" ")[-7:]) + text[figure.start:figure.end]
            + " ".join(text[figure.end:].split(" ")[:3]))


def altered(item, items, kind, doc):
    value, page = read_value(item["value"], kind), item["page"]
    if value is None or page not in doc.pages:
        return
    for wrong in misread(value, kind):
        if not same(wrong, value, kind):
            yield "One digit misread", {**item, "value": wrong}
    wrong = misread(value, kind)[0]
    if kind == "date":
        yield "Figure and quote made up", {**item, "value": f"{wrong[:4]}-03-14", "quote": INVENTED[kind].format(wrong[:4])}
    else:
        yield "Figure and quote made up", {**item, "value": wrong, "quote": INVENTED[kind].format(wrong)}
    yield "Wrong page cited", {**item, "page": next(n for n in doc.pages if n != page and not doc.places(item["quote"], n))}
    if kind == "money":
        yield "Millions and billions confused", {**item, "value": value * 1000}
        yield "Millions and billions confused", {**item, "value": value / 1000}
    others = [i["facility"] for i in items if i["term"] == item["term"] and i.get("facility") != item.get("facility")
              and i.get("value") != item["value"]]
    if others:
        yield "Two tranches swapped", {**item, "facility": others[0]}


def attack(name):
    """Yields (type of attack, got through?, description)."""
    case = load_case(name)
    correct = {part: check_all(*contents) for part, contents in case.items()}

    def gets_through(part, items, position):
        trial = {**correct, part: check_all(items, case[part][1], case[part][2])}
        maths = tie_out(trial.get("loan", []), trial.get("results", []))
        return trial[part][position].status in ("PASS", "ABSENT") and all(row[2] != "MISMATCH" for row in maths)

    for part, (items, terms, doc) in case.items():
        key = load_key(name, part, terms)
        for term, spec in terms.items():
            kind = spec["kind"]
            mine = [i for i in items if i["term"] == term and i.get("found")]
            truth = key.get(term) or [read_value(i["value"], kind) for i in mine] or [None]
            rest = [i for i in items if i["term"] != term]

            for page in doc.pages:
                for f in doc.figures(page, kind):
                    if any(t is not None and same(v, t, kind) for v in f.values for t in truth):
                        continue
                    through = False
                    if doc.defines(page, f, spec) or doc.is_grid_margin(page, f, spec):  # nothing else can PASS
                        bad = {"term": term, "found": True, "value": f.values[0], "page": page, "quote": words_around(doc, page, f)}
                        through = gets_through(part, [bad, *rest], 0)
                    yield "Every other figure in the document", through, f"{term} given as {f.values[0]} (page {page})"

            for item in mine:
                position = items.index(item)
                for error, bad in altered(item, items, kind, doc):
                    trial = items[:position] + [bad] + items[position + 1:]
                    yield error, gets_through(part, trial, position), f"{term} given as {bad['value']} (page {bad['page']})"
            if any(t is not None for t in truth):
                yield "Term reported as missing", gets_through(part, [{"term": term, "found": False}, *rest], 0), f"{term} not found"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("names", nargs="+")
    names, planted, through, missed = p.parse_args().names, Counter(), Counter(), []
    for name in names:
        for error, got_through, what in attack(name):
            planted[error] += 1
            if got_through:
                through[error] += 1
                missed.append(f"- {name}, {error.lower()}: {what}")
    lines = [f"# Stress test: {', '.join(names)}", "", "| Wrong answer | Tried | Got through |", "|---|---|---|"]
    lines += [f"| {error} | {n:,} | {through[error]} |" for error, n in planted.items()]
    lines += [f"| **All** | {sum(planted.values()):,} | {sum(through.values())} |", "", "## What got through", "", *(missed or ["Nothing"])]
    (ROOT / "output").mkdir(exist_ok=True)
    (ROOT / "output" / "stress_test.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

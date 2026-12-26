"""Checks every figure the AI returned against the source document.

This file uses no AI. It gives the same result every time, so it can be tested.

  PASS    the quote is on the cited page, the figure is in it, the wording around it
          defines the term, and nothing else in the document disagrees
  REVIEW  the figure is in the document, but a person needs to confirm it
  FAIL    the quote or the figure is not in the document: do not use it
  ABSENT  the AI found nothing, and a search of the document agrees

Company reports are held to a tougher rule than loan agreements. A contract defines its
terms, so the right wording is good evidence. A report only mentions them, and tests on
unseen reports showed the wording often fits the wrong figure. So there, wording is never
enough: net debt, EBITDA and leverage pass only if they agree with each other.
"""
import re
from dataclasses import dataclass, field

from .figures import agrees, is_table_row, same


@dataclass
class Result:
    term: str
    kind: str
    value: object = None
    page: int = None
    quote: str = None
    status: str = "FAIL"
    notes: list = field(default_factory=list)
    facility: str = ""   # which facility, if the document has several
    currency: str = ""
    step: float = 0.0    # size of the last digit shown, used to allow for rounding


def read_value(value, kind):
    """The AI's value as a number, or a date as YYYY-MM(-DD). None if it is neither."""
    if kind == "date":
        return str(value) if re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", str(value)) else None
    try:
        return float(re.sub(r"[,\s$£€%x]|US", "", str(value)))
    except ValueError:
        return None


def show_value(value, kind):
    if kind == "date":
        return str(value)
    return {"money": f"{value:,.1f}m", "ratio": f"{value:.2f}x", "percent": f"{value:g}%"}[kind]


def check_absent(r, term, doc):
    defined = doc.defined_figures(term)
    mentioned = doc.mentioned_on(term)
    if defined:
        page, figure = defined[0]
        r.notes.append(f"AI found nothing, but page {page} appears to give {show_value(figure.values[0], r.kind)}")
    elif mentioned:
        r.notes.append(f"AI found nothing, but related wording is on page {', '.join(map(str, mentioned[:5]))}")
    elif term.get("always"):
        r.notes.append("AI found nothing, but every loan agreement has this: look for it by hand")
    r.status = "REVIEW" if r.notes else "ABSENT"
    return r


def check_item(item, term, doc, other_answers=(), all_answers=(), facilities=()):
    """other_answers: values the AI gave for this term on other facilities in the document.
    all_answers: every value of this kind the AI gave, for any term.
    facilities: every facility name the AI used for this term."""
    kind = term["kind"]
    r = Result(item["term"], kind, item.get("value"), facility=item.get("facility") or "")
    if not item.get("found"):
        r.value = None
        return check_absent(r, term, doc)

    # Check 1: is the quote really in the document, on the page cited?
    r.quote, r.page = str(item.get("quote") or ""), item.get("page")
    places = [(r.page, s, e) for s, e in doc.places(r.quote, r.page)]
    if not places:
        places = [(n, s, e) for n in doc.pages for s, e in doc.places(r.quote, n)]
        if not places:
            r.notes.append("Quote is not in the document")
            return r
        r.notes.append(f"Quote is on page {places[0][0]}, not page {r.page}")

    # Check 2: is the figure in the document at that spot? Figures are read from the
    # document, not from the AI's quote, so a number cannot be cut short or reworded.
    value = read_value(r.value, kind)
    if value is None:
        r.page = places[0][0]
        if kind == "date":
            r.status = "REVIEW"
            r.notes.append("Not a fixed date: work it out from the wording")
        else:
            r.notes.append("The AI's value is not a number")
        return r
    r.value = value
    inside = [(n, f) for n, start, end in places for f in doc.figures(n, kind) if f.start < end and start < f.end]
    matches = [(n, f) for n, f in inside if any(same(v, value, kind) for v in f.values)]
    if not matches:
        r.page = places[0][0]
        r.notes.append("The document does not show this figure there")
        return r

    # Check 3: does the wording around it define this term?
    in_grid = [(n, f) for n, f in matches if doc.is_grid_margin(n, f, term)]
    defining = in_grid or [(n, f) for n, f in matches if doc.defines(n, f, term)]
    r.page, figure = (defining or matches)[0]
    r.currency, r.step = figure.currency, figure.step
    row = doc.line(r.page, figure.start, figure.end)
    in_row = {str(f.values[0]) for f in doc.figures(r.page, kind) if f.start < figure.end + len(row)
              and doc.line(r.page, f.start, f.end) == row}
    if in_grid:
        pass  # the grid's own arithmetic proves the column and the unit
    elif is_table_row(row) and len(in_row) > 1:
        r.notes.append(f"Table row holds {len(in_row)} different figures: confirm the column")
    elif not defining:
        r.notes.append("Real figure, but not in wording known to define this term")
    if figure.assumed and not in_grid:
        r.notes.append("No unit beside it, so the unit was read from the page")
    r.notes += doc.cautions(r.page, figure, term)
    if term.get("one_level") and not in_grid:
        extra = {show_value(f.values[0], kind): f for f in doc.same_clause(r.page, figure, term)
                 if not any(agrees(f, v, kind) for v in [value, *all_answers])}
        if extra:
            r.notes.append(f"The same sentence also gives {', '.join(list(extra)[:3])}: check for a step or a second tranche")
    if r.facility and doc.nearest_name({r.facility, *facilities}, r.page, figure) != r.facility:
        r.notes.append(f"'{r.facility}' is not the facility named beside it: confirm which one")

    # Check 4: does the rest of the document agree?
    for n, f in doc.defined_figures(term):
        if not any(agrees(f, v, kind) for v in [value, *other_answers]) and not agrees(figure, f.values[0], kind):
            r.notes.append(f"Page {n} gives {show_value(f.values[0], kind)} in similar wording")
            break

    r.status = "REVIEW" if r.notes else "PASS"
    return r


COLUMN_NOTES = ("Table row holds", "No unit beside it")  # doubts that arithmetic can settle


def settle_company_results(results):
    """Net debt / EBITDA must equal the leverage the company reports. If it does, all three are confirmed."""
    by_term = {}
    for r in results:
        by_term.setdefault(r.term, []).append(r)
    trio = [by_term.get(t, [None])[0] for t in ("net_debt", "ebitda", "reported_leverage")]
    one_answer_each = all(len(by_term.get(t, [])) == 1 for t in ("net_debt", "ebitda", "reported_leverage"))
    ties = False
    if one_answer_each and all(isinstance(r.value, float) and r.status != "FAIL" for r in trio) and trio[1].value > 0:
        debt, ebitda, leverage = trio
        in_prose = [r for r in trio if not r.notes]
        only_columns = all(n.startswith(COLUMN_NOTES) for r in trio for n in r.notes)
        ties = (len(in_prose) >= 2 and only_columns
                and abs(debt.value / ebitda.value - leverage.value) <= (leverage.step or 0.1) / 2 + 1e-9)
    for r in results:
        if ties and r in trio:
            r.status, r.notes = "PASS", [f"Confirmed by arithmetic: {debt.value:,.0f} / {ebitda.value:,.0f} = "
                                         f"{debt.value / ebitda.value:.2f}x"]
        elif r.status == "PASS":
            r.status = "REVIEW"
            r.notes.append("Wording fits, but company reports use it loosely: read the sentence")


def check_all(items, terms, doc):
    found = [(i, read_value(i.get("value"), terms[i["term"]]["kind"])) for i in items if i.get("found")]
    results = []
    for item in items:
        kind, facility = terms[item["term"]]["kind"], item.get("facility")
        same_term = [(i, v) for i, v in found if i is not item and i["term"] == item["term"] and v is not None]
        others = [v for i, v in same_term if facility and i.get("facility") and i["facility"] != facility]
        every = [v for i, v in found if v is not None and terms[i["term"]]["kind"] == kind]
        names = [i["facility"] for i, _ in found if i["term"] == item["term"] and i.get("facility")]
        r = check_item(item, terms[item["term"]], doc, others, every, names)
        if item.get("found") and len(same_term) > len(others) and r.status == "PASS":
            r.status = "REVIEW"
            r.notes.append("The AI gave more than one answer for this without saying which facility each belongs to")
        results.append(r)
    if any(t.get("report") for t in terms.values()):
        settle_company_results(results)
    return results

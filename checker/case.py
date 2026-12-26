"""Saves and loads each company's answers, so every script reads them the same way."""
import json
from pathlib import Path

from .document import fingerprint, read_pdf
from .terms import TERM_SETS

ROOT = Path(__file__).resolve().parent.parent
TITLES = {"loan": "Loan agreement", "results": "Company results"}


def answer_path(name, kind):
    return ROOT / "answers" / f"{name}_{kind}.json"


def load_answer(name, kind):
    return json.loads(answer_path(name, kind).read_text(encoding="utf-8"))


def save_answer(name, kind, pdf, page_range, source, items):
    data = {"document": pdf.name, "sha256": fingerprint(pdf), "pages": page_range, "answered_by": source, "items": items}
    answer_path(name, kind).parent.mkdir(exist_ok=True)
    answer_path(name, kind).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_case(name):
    """Returns {"loan": (items, terms, document), "results": ...} for whichever exist."""
    case = {}
    for kind, terms in TERM_SETS.items():
        if not answer_path(name, kind).exists():
            continue
        data = load_answer(name, kind)
        pdf = ROOT / "documents" / data["document"]
        if not pdf.exists():
            raise SystemExit(f"Missing {pdf.name} in the documents folder. See documents/README.md.")
        if data.get("sha256") and data["sha256"] != fingerprint(pdf):
            raise SystemExit(f"{pdf.name} is not the file these answers came from. Delete answers/{name}_{kind}.json to start again.")
        case[kind] = (data["items"], terms, read_pdf(pdf, data["pages"]))
    if not case:
        raise SystemExit(f"No saved answers for '{name}'. Run run.py first.")
    return case

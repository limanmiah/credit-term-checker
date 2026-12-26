"""Pull credit terms from a document with AI, then check every figure against the source.

  Step 1   python run.py amcor --loan documents/amcor_loan.pdf --loan-pages 124-248
           Writes a prompt file. Upload it to Claude and save the reply.
  Step 2   Run the same command again. It checks the reply and writes the report.

  Or       add --api to do both in one go (needs an API key).
"""
import argparse
import re
from pathlib import Path

from checker.ask_ai import MODEL, build_prompt, call_api, read_reply
from checker.case import ROOT, TITLES, answer_path, load_answer, load_case, save_answer
from checker.credit_maths import tie_out
from checker.document import fingerprint, read_pdf
from checker.report import count, label, show, write_excel, write_markdown
from checker.terms import TERM_SETS
from checker.verify import check_all


def page_range(text):
    first, last = text.split("-")
    return [int(first), int(last)]


def short_name(text):
    if not re.fullmatch(r"[a-z0-9-]+", text):
        raise argparse.ArgumentTypeError("use only small letters, numbers and hyphens")
    return text


def get_answer(name, kind, pdf, pages, use_api):
    """Makes sure a saved AI answer exists. Returns False if we are waiting for a reply to be pasted."""
    pdf = Path(pdf)
    if pdf.resolve().parent != ROOT / "documents" or not pdf.exists():
        raise SystemExit(f"Put {pdf.name} in the documents folder first.")
    saved, reply = answer_path(name, kind), ROOT / "replies" / f"{name}_{kind}.txt"
    new_reply = reply.exists() and (not saved.exists() or reply.stat().st_mtime > saved.stat().st_mtime)

    if saved.exists() and not new_reply:
        old = load_answer(name, kind)
        if old["pages"] != pages or old["sha256"] != fingerprint(pdf):
            raise SystemExit(f"answers/{saved.name} came from a different document or page range. "
                             "Delete it to start again, or use a new name.")
        print(f"Using answers/{saved.name}. Delete it to ask the AI again.")
        return True
    if new_reply:
        items = read_reply(reply.read_text(encoding="utf-8-sig"), TERM_SETS[kind])
        save_answer(name, kind, pdf, pages, "Claude, pasted reply", items)
        return True

    doc = read_pdf(pdf, pages)
    chosen = doc.pick_pages(TERM_SETS[kind])
    prompt = build_prompt(doc, chosen, TERM_SETS[kind])
    print(f"{pdf.name}: sending {len(chosen)} of {len(doc.pages)} pages, about {len(prompt) // 4:,} tokens")
    if use_api:
        save_answer(name, kind, pdf, pages, MODEL, read_reply(call_api(prompt), TERM_SETS[kind]))
        return True
    prompt_file = ROOT / "prompts" / reply.name
    for folder in (prompt_file.parent, reply.parent):
        folder.mkdir(exist_ok=True)
    prompt_file.write_text(prompt, encoding="utf-8")
    print(f"  1. Upload prompts/{reply.name} to Claude and say: follow the instructions in this file\n"
          f"  2. Save the whole reply as replies/{reply.name}\n"
          f"  3. Run the same command again\n")
    return False


def source_line(name, kind):
    d = load_answer(name, kind)
    pages = f", pages {d['pages'][0]} to {d['pages'][1]}" if d["pages"] else ""
    return f"Source: `{d['document']}`{pages} (SHA-256 starts {d['sha256'][:12]}). Answered by: {d['answered_by']}."


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("name", type=short_name, help="short name for this company, e.g. amcor")
    p.add_argument("--loan", help="loan agreement PDF")
    p.add_argument("--loan-pages", type=page_range, help="only read these pages, e.g. 124-248")
    p.add_argument("--results", help="annual report or results PDF")
    p.add_argument("--results-pages", type=page_range)
    p.add_argument("--api", action="store_true", help="call the Claude API instead of pasting")
    a = p.parse_args()

    wanted = [(k, pdf, pages) for k, pdf, pages in
              (("loan", a.loan, a.loan_pages), ("results", a.results, a.results_pages)) if pdf]
    if not all([get_answer(a.name, kind, pdf, pages, a.api) for kind, pdf, pages in wanted]):
        return

    checked = {k: check_all(items, terms, doc) for k, (items, terms, doc) in load_case(a.name).items()}
    maths = tie_out(checked.get("loan", []), checked.get("results", []))
    for kind, results in checked.items():
        print(f"\n{TITLES[kind]}: {count(results)}")
        for r in results:
            page = f"p.{r.page}" if r.page else ""
            print(f"  {r.status:<7} {label(r):<36} {show(r):<14} {page:<6} {'. '.join(r.notes)}".rstrip())
    if maths:
        print("\nCredit maths")
        for check, answer, status, working in maths:
            print(f"  {status:<9} {check:<47} {answer:<24} {working}")

    (ROOT / "output").mkdir(exist_ok=True)
    sections = [(TITLES[k], source_line(a.name, k), r) for k, r in checked.items()]
    write_markdown(ROOT / "output" / f"{a.name}.md", a.name.capitalize(), sections, maths)
    write_excel(ROOT / "output" / f"{a.name}.xlsx", sections, maths)
    print(f"\nSaved output/{a.name}.md and output/{a.name}.xlsx")


if __name__ == "__main__":
    main()

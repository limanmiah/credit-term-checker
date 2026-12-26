"""Writes the results as a Markdown page (for GitHub) and an Excel workbook (for a reviewer)."""
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

COLOURS = {"PASS": "D5EBD8", "OK": "D5EBD8", "REVIEW": "FCEBC5", "FAIL": "F6CFCB", "MISMATCH": "F6CFCB",
           "BREACH": "F6CFCB", "ABSENT": "E6E6E6", "INFO": "E6E6E6"}
FORMATS = {"money": '#,##0.0"m"', "ratio": '0.00"x"', "percent": '0.0##"%"', "date": "@"}
INITIALS = "Confirmed by (initials)"


def show(r):
    if r.value is None:
        return "not found"
    if not isinstance(r.value, float):
        return str(r.value)
    return {"money": f"{r.currency}{r.value:,.1f}m", "ratio": f"{r.value:.2f}x", "percent": f"{r.value:g}%"}[r.kind]


def label(r):
    name = r.term.replace("_", " ").capitalize().replace("Ebitda", "EBITDA").replace("rcf", "RCF")
    return f"{name} ({r.facility})" if r.facility else name


def count(results):
    tally = [(s, sum(r.status == s for r in results)) for s in ("PASS", "REVIEW", "FAIL", "ABSENT")]
    return ", ".join(f"{n} {s}" for s, n in tally if n)


def one_line(text):
    return " ".join((text or "").split())


def write_markdown(path, name, sections, maths):
    lines = [f"# {name}", ""]
    for title, source, results in sections:
        lines += [f"## {title}", "", source, "", f"**{count(results)}**", "",
                  "| Term | Value | Status | Page | Source wording | Notes |", "|---|---|---|---|---|---|"]
        for r in results:
            cells = [label(r), show(r), r.status, str(r.page or ""), one_line(r.quote), ". ".join(r.notes)]
            lines.append("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
        lines.append("")
    if maths:
        lines += ["## Credit maths", "", "| Check | Answer | Status | Working |", "|---|---|---|---|"]
        lines += [f"| {' | '.join(row)} |" for row in maths]
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def earlier_initials(path):
    """Keeps a reviewer's sign-off when the report is run again, as long as the answer has not changed."""
    if not path.exists():
        return {}
    kept = {}
    for sheet in load_workbook(path):
        rows = list(sheet.iter_rows(values_only=True))
        if rows and INITIALS in rows[0]:
            kept.update({(sheet.title, *row[:5]): row[rows[0].index(INITIALS)] for row in rows[1:]})
    return kept


def add_sheet(book, title, headers, rows, widths):
    sheet = book.create_sheet(title)
    for row in [headers, *rows]:
        sheet.append(row)
    for row in sheet.iter_rows():
        for cell in row:
            if cell.data_type == "f":
                cell.data_type = "s"  # text from a document must never run as a formula
            cell.font = Font(name="Calibri", size=11)
            cell.alignment = Alignment(wrap_text=True, vertical="top", horizontal="left", indent=1)
    for cell in sheet[1]:
        cell.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3A5F")
    for row in sheet.iter_rows(min_row=2):
        status = row[headers.index("Status")]
        status.fill = PatternFill("solid", fgColor=COLOURS.get(status.value, "FFFFFF"))
        status.font = Font(name="Calibri", size=11, bold=True)
    for i, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(i)].width = width
    sheet.freeze_panes = "A2"
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = 1, 0
    sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    return sheet


def write_excel(path, sections, maths):
    initials, book = earlier_initials(path), Workbook()
    book.remove(book.active)
    for title, _, results in sections:
        rows = []
        for r in results:
            row = [label(r), "not found" if r.value is None else r.value, r.currency or None, r.status, r.page]
            rows.append([*row, one_line(r.quote), ". ".join(r.notes), initials.get((title, *row))])
        sheet = add_sheet(book, title, ["Term", "Value", "Currency", "Status", "Page", "Source wording", "Notes", INITIALS],
                          rows, [34, 15, 11, 11, 8, 58, 50, 16])
        for cells, r in zip(sheet.iter_rows(min_row=2), results):
            cells[1].number_format = FORMATS[r.kind]
    if maths:
        add_sheet(book, "Credit maths", ["Check", "Answer", "Status", "Working"], [list(m) for m in maths], [46, 26, 13, 70])
    try:
        book.save(path)
    except PermissionError:
        raise SystemExit(f"Close {path.name} in Excel, then run this again.")

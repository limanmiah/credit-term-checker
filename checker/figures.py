"""Reads figures out of document text. No AI is used here.

Everything is converted to one unit so it can be compared:
  money    millions
  ratio    times (3.90 to 1.00 becomes 3.9)
  percent  percent (87.5 bps becomes 0.875)
  date     YYYY-MM-DD, or YYYY-MM if the document gives no day
"""
import re
from dataclasses import dataclass


@dataclass
class Figure:
    start: int            # where it sits in the page text
    end: int
    values: list          # usually one value; more if the unit is unclear
    assumed: bool = False  # True if the unit came from the page, not from beside the figure
    currency: str = ""
    step: float = 0.0     # size of the last digit shown: 0.1 for 3.7x, 100 for $6.1 billion


MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
MONTH = (r"(january|february|march|april|may|june|july|august|september|october|november|december"
         r"|jan|feb|mar|apr|jun|jul|aug|sept?|oct|nov|dec)\.?")
WORD = r"(?:\b|(?-i:(?<=[a-z])(?=[A-Z])))"  # a word start, even where a PDF has lost the space: "DateJune 22"
DATES = [
    (re.compile(rf"{WORD}{MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?\s*,?\s+(\d{{4}})\b", re.I), "month day year"),
    (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{MONTH}\s*,?\s+(\d{{4}})\b", re.I), "day month year"),
    (re.compile(rf"{WORD}{MONTH}\s+(\d{{4}})\b", re.I), "month year"),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b"), "slashes"),
]
RATIO = re.compile(r"(?<![\d.,])(\d{1,2}(?:\.\d+)?)\s*(?:(?:to|:)\s*1(?:\.0+)?(?!\d|\.\d)|x(?![a-z])|times\b)", re.I)  # "1.6x5" is 1.6x with a footnote
PERCENT = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d+)?)\s*(%|per\s+cent|percent|bps\b|basis\s+points)", re.I)
MONEY = re.compile(
    r"(US\$|A\$|C\$|[$£€]|\b(?:USD|GBP|EUR)\b)?\s*\(?(?<![\d.,])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\d])\)?"
    r"(?:\s*(billion|bn|million|mn|m|thousand|k)(?![a-z]))?", re.I)  # copes with "£(329.0)m" and "$2.1 billion46"
NOT_MONEY = re.compile(r"\s*(%|per\s+cent|percent|bps\b|basis\s+points|x\b|times\b)", re.I)
SCALE = {"billion": 1000, "bn": 1000, "million": 1, "mn": 1, "m": 1, "thousand": 0.001, "k": 0.001}
CURRENCY = {"US$": "US$", "USD": "US$", "$": "$", "A$": "A$", "C$": "C$", "£": "£", "GBP": "£", "€": "€", "EUR": "€"}
CELL = r"[$£€(]*\s?\d[\d,.]*\s?[%x]?\)?"
TABLE_ROW = re.compile(rf"(?:^|\s){CELL}(?:\s+(?:{CELL}|-))*\s+(?:{CELL}|-)\s*$")


def line_at(text, start, end):
    first = text.rfind("\n", 0, start) + 1
    last = text.find("\n", end)
    return text[first: last if last >= 0 else len(text)]


def is_table_row(line):
    """A line that ends in two or more numbers side by side, such as 'Net debt 5,715 6,057'."""
    for pattern, _ in DATES:
        line = pattern.sub("", line)  # "April 12, 2028" is not two columns
    return bool(TABLE_ROW.search(line))


def digits_shown(number):
    """3.70 gives 0.01 and 1,875 gives 1."""
    return 10.0 ** -len(number.partition(".")[2])


def find_dates(text):
    found = []
    for pattern, order in DATES:
        for m in pattern.finditer(text):
            if any(m.start() < f.end and f.start < m.end() for f in found):
                continue  # already read as a fuller date
            g = m.groups()
            if order == "slashes":  # could be UK or US order, so keep both
                a, b, year = int(g[0]), int(g[1]), g[2]
                values = [f"{year}-{month:02d}-{day:02d}" for day, month in {(a, b), (b, a)} if month <= 12 and day <= 31]
                found.append(Figure(m.start(), m.end(), values, assumed=len(values) > 1))
                continue
            month, day, year = {"month day year": (g[0], g[1], g[-1]), "day month year": (g[1], g[0], g[-1]),
                                "month year": (g[0], None, g[-1])}[order]
            iso = f"{year}-{MONTHS.index(month.lower()[:3]) + 1:02d}" + (f"-{int(day):02d}" if day else "")
            found.append(Figure(m.start(), m.end(), [iso]))
    return sorted(found, key=lambda f: f.start)


def find_money(text):
    in_millions = re.search(r"millions?\b|[$£€]\s?m\b", text, re.I)
    in_thousands = re.search(r"[$£€]\s?'?000|'000|\bthousands\b", text, re.I)
    heading = re.search(r"(US\$|A\$|C\$|[$£€])\s?(?:m\b|millions?|'?000)", text, re.I)
    dates, found = find_dates(text), []
    for m in MONEY.finditer(text):
        symbol, number, unit = m.groups()
        start = m.start(1) if symbol else m.start(2)
        if any(start < d.end and d.start < m.end() for d in dates) or NOT_MONEY.match(text, m.end()):
            continue
        if unit in ("M", "K") and not symbol:
            continue  # "3M" is a company, not 3 million
        n, step = float(number.replace(",", "")), digits_shown(number)
        currency = CURRENCY.get((symbol or "").upper(), "")
        if unit:
            scale = SCALE[unit.lower()]
            found.append(Figure(start, m.end(), [n * scale], False, currency, step * scale))
        elif n >= 1_000_000:  # written out in full
            found.append(Figure(start, m.end(), [n / 1_000_000], False, currency, 1e-6))
        else:
            if not symbol:
                line = line_at(text, start, m.end())
                alone = line.strip() == number  # almost always the page number
                last = text[m.end():].split("\n")[0].strip() == ""
                in_table = is_table_row(line) or (last and not alone)
                if re.fullmatch(r"(19|20)\d\d", number) or not ("," in number or in_table):
                    continue  # a year, a section number or a footnote
            scales = [s for s, cue in ((1, in_millions), (0.001, in_thousands)) if cue] or [1e-6]
            currency = currency or (CURRENCY.get(heading.group(1).upper(), "") if heading else "")
            found.append(Figure(start, m.end(), [n * s for s in scales], True, currency, step * scales[0]))
    return found


def find_figures(text, kind):
    """Every figure of one kind on a page, in order."""
    if kind == "date":
        return find_dates(text)
    if kind == "money":
        return find_money(text)
    if kind == "ratio":
        return [Figure(m.start(), m.end(), [float(m.group(1))], step=digits_shown(m.group(1)))
                for m in RATIO.finditer(text)]
    found = []
    for m in PERCENT.finditer(text):
        scale = 0.01 if m.group(2).lower().startswith("b") else 1
        found.append(Figure(m.start(), m.end(), [float(m.group(1)) * scale], step=digits_shown(m.group(1)) * scale))
    if re.search(r"\bbps\b|basis\s+points", text, re.I):  # a pricing grid with the unit in the heading
        for m in re.finditer(r"(?<![\d.,])\d{1,3}(?:\.\d+)?(?![\d,%]|\.\d)", text):
            if is_table_row(line_at(text, m.start(), m.end())):
                found.append(Figure(m.start(), m.end(), [float(m.group()) / 100], True, step=digits_shown(m.group()) / 100))
    return sorted(found, key=lambda f: f.start)


def same(a, b, kind):
    """Exactly the same value."""
    if kind == "date":
        return str(a) == str(b)
    return abs(a - b) <= 1e-6 * max(1.0, abs(b))


def agrees(figure, value, kind):
    """The same value once rounding is allowed for: $6.1 billion agrees with 6,057.
    Only amounts and reported ratios are rounded. Margins and thresholds are exact."""
    if kind == "date":
        return any(str(v).startswith(str(value)) or str(value).startswith(str(v)) for v in figure.values)
    if kind == "percent":
        return any(same(v, value, kind) for v in figure.values)
    return any(abs(v - value) <= figure.step / 2 + 1e-9 for v in figure.values)

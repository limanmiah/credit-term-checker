"""Finds the loan margin column in a pricing grid, using arithmetic instead of the column heading.

PDF text often scrambles headings, so they cannot be trusted. But loans follow a convention:
the base rate margin is the benchmark (SOFR, SONIA, LIBOR) margin minus exactly 1.00%, and
never below zero. So if two columns fit that rule in every row, the higher one is the loan
margin. It also proves the unit, because the gap is 1.00 in percent and 100 in basis points.
"""
import re

CELL = r"\d{1,3}(?:\.\d+)?"
RUN = re.compile(rf"(?<![\d.,/$-]){CELL}\s?%?(?:[ \t]+{CELL}\s?%?)+(?![\d.,]*\d)")
SIDEWAYS = re.compile(rf"(?<![\d.,/$-]){CELL}\s?%(?:\s+{CELL}\s?%){{2,}}")  # one row for each rate, may wrap over lines
MAX_LINES_APART = 6


def number_runs(text, pattern=RUN):
    """Each run of numbers side by side: (line number, [(start, end, value), ...])."""
    runs = []
    for m in pattern.finditer(text):
        cells = [(m.start() + c.start(), m.start() + c.end(), float(c.group())) for c in re.finditer(CELL, m.group())]
        runs.append((text.count("\n", 0, m.start()), cells))
    return runs


def is_loan_margin(high, low):
    """Does low equal high minus 1.00%, floored at zero, in every row? Returns the scale, or None."""
    for scale in (1, 0.01):  # already in percent, or in basis points
        h, l = [v * scale for v in high], [v * scale for v in low]
        fits = all(abs(b - max(0.0, a - 1)) < 0.0005 for a, b in zip(h, l))
        if fits and len(set(h)) > 1 and len(h) >= 3 and max(l) > 0 and 0.1 <= min(h) and max(h) <= 15:
            return scale
    return None


def loan_margins(text):
    """Every loan margin series on a page, as [(start, end, percent), ...] in grid order."""
    runs, tables = number_runs(text), []
    for line, cells in runs:  # rows of the same width, close together, make one table
        if tables and len(tables[-1][-1][1]) == len(cells) and line - tables[-1][-1][0] <= MAX_LINES_APART:
            tables[-1].append((line, cells))
        else:
            tables.append([(line, cells)])
    found = []
    for table in tables:
        rows = [cells for _, cells in table]
        if len(rows) >= 2:
            found += matching_series([list(column) for column in zip(*rows)])
    rows = [cells for _, cells in number_runs(text, SIDEWAYS)]
    for i, row in enumerate(rows):
        near = [r for r in rows[max(0, i - 4): i + 5] if r is not row and len(r) == len(row)]
        found += matching_series([row, *near], only_first=True)
    unique = []
    for series in found:
        if series not in unique:
            unique.append(series)
    return unique


def matching_series(columns, only_first=False):
    found = []
    for high in columns[:1] if only_first else columns:
        for low in columns:
            scale = is_loan_margin([c[2] for c in high], [c[2] for c in low]) if high is not low else None
            if scale:
                found.append([(s, e, round(v * scale, 6)) for s, e, v in high])
                break
    return found

"""A document the checks can search: its page text, its figures, and the wording around them."""
import hashlib
import re
from functools import lru_cache

from pypdf import PdfReader

from .figures import Figure, find_figures, is_table_row, line_at
from .pricing_grid import loan_margins

BEFORE, AFTER = 1200, 150  # characters looked at either side of a figure
END = r"(?-i:(?:[a-z0-9)]|[A-Z]{3})\s?\.\s+(?=[\"A-Z(]))"  # a full stop, but not the ones in "U.S." or "N.A."
SENTENCE_END = re.compile(END)
PLAIN = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", "‑": "-", "\xa0": " ", "\xad": None,
                       "ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
                       "\x00": "ti"})  # some PDFs lose joined letters such as "ti", leaving a blank character
JOINED = re.compile("ffi|ffl|ff|fi|fl|ft|ti|tt|tf")  # so these pairs are ignored when matching a quote


def read_pdf(path, page_range=None):
    """Page numbers count from 1, as a PDF viewer shows them, not as printed on the page."""
    reader = PdfReader(str(path))
    first, last = page_range or (1, len(reader.pages))
    if not 1 <= first <= last <= len(reader.pages):
        raise SystemExit(f"{path} has {len(reader.pages)} pages, so {first}-{last} is not a valid range.")
    pages = {n: reader.pages[n - 1].extract_text() or "" for n in range(first, last + 1)}
    if sum(len(t) for t in pages.values()) < 100 * len(pages):
        raise SystemExit(f"{path} looks like a scan (almost no text). Run OCR on it first.")
    return Document(pages)


def fingerprint(path):
    """Changes if even one character of the file changes, so answers stay tied to the right document."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


# Signs, in the figure's own sentence, that it is the wrong sort of number. Each term lists which to look for.
CAUTIONS = {name: (re.compile(pattern, re.I), note) for name, pattern, note in (
    ("movement", r"\bby\s*◆|\b(due|primarily|mainly|attributable|owing|related)\s+to\s*◆|◆\s*(lower|higher|less|more|better|worse|reduction|increase|decrease|improvement)"
                 r"|\b(increase|decrease|reduction|rise|fall|change)\s+(in|of)\b[^◆◇]{0,80}(?<!to )◆",
     "Looks like a movement, not a level"),
    ("limit", r"\b(target|expect|aim|forecast|guidance|medium.term|below|covenant|maximum|limit)\w*\W[^◆◇]{0,60}◆"
              r"|\b(not|no)\s+(exceed|higher|greater|more)\b[^◆◇]{0,40}◆|\b(exceeds?|exceeding|excess\s+of)\s*◆", "Looks like a target or a limit"),
    ("part year", r"\b(quarter|three months|six months|nine months|half.year|first half|second half|H1|H2|Q[1-4])\b",
     "May be a part-year figure"),
    ("last year", r"\(\s*(FY\s?\d\d(\d\d)?|HY?\d*\s?\d*|(\d{1,2}\s+\w+\s+)?20\d\d(/\d\d)?|(restated|prior year)[^()◆]{0,12})\s*:?\s*◆",
     "Looks like last year's figure, in brackets"),
    ("segment", r"\b(segment|division)\b|(?-i:(?!Company|Group|Parent)\b[A-Z]\w+)'s\s+(adjusted|trading|underlying)\s+ebitda",
     "May be one division or subsidiary, not the whole group"),
    ("cash flow", r"\bnet\s+debt\s+(issuance|repayment|proceeds|reduction|borrowing)"
                  r"|\b(repaid|borrowed|issued|repayments?|issuances?)\b[^◆◇]{0,40}\bnet\s+debt",
     "Looks like debt raised or repaid in the year, not the amount owed"),
    ("not a cost", r"\binterest\s+(income|and\s+penalties|margin)\b[^◆◇]{0,80}◆", "Looks like interest income or penalties, not the interest bill"),
    ("increase only", r"\bincreases in the\b[^◆◇]{0,200}◆", "Looks like the size of the increase, not the total"),
    ("base rate", r"\b(abr|base rate|prime rate|alternate base)\b[^◆◇]{0,90}◆", "Looks like the base rate margin, not the benchmark margin"),
    ("must keep", r"\b(not|cease to)\b[^◆◇]{0,40}\b(own|owner|hold|holder)\b[^◆◇]{0,60}◆",
     "Looks like the stake an owner must keep, not the stake that triggers this"),
)}


@lru_cache(maxsize=None)
def compile_wording(wording, gap=900):
    """Turns a line of wording from terms.py into a search pattern. ◆ is the figure, ◇ any other.
    "..." allows up to `gap` characters that hold no other figure and do not start a new sentence.
    Spaces are optional, because PDFs often lose them ("principal amount ofwhich")."""
    pattern = re.escape(wording)
    for symbol in "()|?*{}":
        pattern = pattern.replace("\\" + symbol, symbol)
    pattern = pattern.replace(r"\\w", r"\w").replace(r"\w\+", r"\w+").replace(r"\\S", r"\S").replace(r"\S\+", r"\S+")
    pattern = pattern.replace(r"\ means", r'\s*"?\s*(?::|means|shall\ mean)')  # "Term" means, or "Term":
    pattern = pattern.replace(r"\ \.\.\.\ ", rf"(?:(?!{END})[^◆◇]){{0,{gap}}}?\s*").replace(r"\ \#", r"\s*◆")
    pattern = pattern.replace(r"\ ", r"\s*").replace(r"\#", "◆").replace("@", "◇")
    starts_with_word = wording[0] not in "#@"
    return re.compile((r"\b(?:" if starts_with_word else "(?:") + pattern + ")", re.I)  # "rate from" must not match "separate from"


def compact_text(text):
    """Lower case with no spaces or joined letters, plus where each remaining letter came from."""
    text = "".join(c.lower()[0] for c in text)
    joined = {i for m in JOINED.finditer(text) for i in range(*m.span())}
    kept = [i for i, c in enumerate(text) if not c.isspace() and i not in joined]
    return kept, "".join(text[i] for i in kept)


class Document:
    def __init__(self, pages):
        self.pages = {n: text.translate(PLAIN) for n, text in pages.items()}
        self._figures, self._defined, self._compact, self._margins = {}, {}, {}, {}

    def figures(self, page, kind):
        if (page, kind) not in self._figures:
            self._figures[page, kind] = find_figures(self.pages[page], kind)
        return self._figures[page, kind]

    def places(self, quote, page):
        """Every (start, end) where the quote appears on a page, ignoring spaces and line breaks."""
        if page not in self.pages:
            return []
        if page not in self._compact:
            self._compact[page] = compact_text(self.pages[page])
        positions, compact = self._compact[page]
        _, wanted = compact_text(quote.translate(PLAIN))
        found, at = [], compact.find(wanted) if wanted else -1
        while at >= 0:
            found.append((positions[at], positions[at + len(wanted) - 1] + 1))
            at = compact.find(wanted, at + 1)
        return found

    def marked(self, page, kind, figure):
        """The text around one figure, with that figure shown as ◆ and any others as ◇."""
        text, out, at = self.pages[page], [], max(0, figure.start - BEFORE)
        stop = min(len(text), figure.end + AFTER)
        for f in self.figures(page, kind):
            if f.start >= at and f.end <= stop:
                out += [text[at:f.start], "◆" if f.start == figure.start else "◇"]
                at = f.end
        return "".join(out) + text[at:stop]

    def defines(self, page, figure, term):
        """Does this figure sit in a sentence that defines the term? Table rows never count: they need a person."""
        if is_table_row(self.line(page, figure.start, figure.end)):
            return False
        text = self.marked(page, term["kind"], figure)
        return any(compile_wording(w, term.get("gap", 900)).search(text) for w in term["wording"])

    def sentence(self, page, figure):
        """Where the sentence around a figure starts and ends."""
        ends = [m.start() + 1 for m in SENTENCE_END.finditer(self.pages[page])]
        return (max([e for e in ends if e <= figure.start] + [figure.start - 900, 0]),
                min([e for e in ends if e >= figure.end] + [figure.end + 600]))

    def nearest_name(self, names, page, figure, within=120):
        """Which of these facility names is closest to the figure? None if none of them is near."""
        distances, (_, last) = {}, self.sentence(page, figure)  # a name in the next sentence belongs to the next figure
        for name in names:
            letters = r"\W*".join(re.escape(c) for c in name if c.isalnum())
            gaps = [max(figure.start - m.end(), m.start() - figure.end, 0)
                    for m in re.finditer(letters, self.pages[page], re.I) if m.start() < last]
            if gaps and min(gaps) <= within:
                distances[name] = min(gaps)
        return min(distances, key=distances.get) if distances else None

    def margins(self, page):
        if page not in self._margins:
            self._margins[page] = loan_margins(self.pages[page])
        return self._margins[page]

    def is_grid_margin(self, page, figure, term):
        """Is this figure in the loan margin column of a pricing grid?"""
        return "grid" in term and any(s <= figure.start < e or figure.start <= s < figure.end
                                      for series in self.margins(page) for s, e, _ in series)

    def grid_ends(self, term):
        """The lowest (or highest) loan margin in each pricing grid, read without AI."""
        if "grid" not in term:
            return []
        ends = [(n, term["grid"](series, key=lambda cell: cell[2])) for n in self.pages for series in self.margins(n)]
        return [(n, Figure(s, e, [v], step=0.001)) for n, (s, e, v) in ends]

    def same_clause(self, page, figure, term):
        """Other figures of this kind in the same sentence: a step-down, or a second tranche."""
        first, last = self.sentence(page, figure)
        return [f for f in self.figures(page, term["kind"]) if first <= f.start and f.end <= last and f.start != figure.start
                and not self.cautions(page, f, term)]

    def cautions(self, page, figure, term):
        """Reasons a figure may be the wrong sort of number, judged from its own sentence."""
        if self.is_grid_margin(page, figure, term):
            return []
        before, after = self.marked(page, term["kind"], figure).split("◆")
        sentence = re.split(r"[.;]\s", before)[-1][-200:] + "◆" + re.split(r"[.;]\s", after)[0][:60]
        return [note for pattern, note in map(CAUTIONS.get, term.get("not_a", [])) if pattern.search(sentence)]

    def defined_figures(self, term):
        """Every figure in the document that sits in defining wording: a second reading, without AI."""
        key = term["question"]
        if key not in self._defined and self.grid_ends(term):
            self._defined[key] = self.grid_ends(term)
        if key not in self._defined:
            self._defined[key] = [(n, f) for n in self.pages for f in self.figures(n, term["kind"])
                                  if self.defines(n, f, term) and not self.cautions(n, f, term)]
        return self._defined[key]

    def mentioned_on(self, term):
        phrases = [compile_wording(p) for p in term["mentions"]]
        return [n for n, text in self.pages.items() if any(p.search(text) for p in phrases)]

    def line(self, page, start, end):
        return line_at(self.pages[page], start, end)

    def pick_pages(self, terms, per_term=5, send_all_below=40):
        """Short documents go to the AI in full. For long ones, take the best few pages for each term."""
        if len(self.pages) <= send_all_below:
            return sorted(self.pages)
        chosen = set()
        for term in terms.values():
            scores = {n: 0 for n in self.pages}
            for n, _ in self.defined_figures(term):
                scores[n] += 10
            for n in self.mentioned_on(term):
                for phrase in term["mentions"]:
                    for m in list(compile_wording(phrase).finditer(self.pages[n]))[:4]:
                        near = any(0 <= f.start - m.end() < 400 for f in self.figures(n, term["kind"]))
                        scores[n] += 4 if near else 1
                        scores[n] += 6 if phrase.endswith("means") else 0
            best = sorted(scores, key=lambda n: (-scores[n], n))[:per_term]
            chosen.update(n for n in best if scores[n])
        return sorted(chosen)

# What went wrong, and what changed

Each version was tested on loan agreements it had not seen before.

## Version 1

Checked that the quote was in the document, the figure was in the quote and a related word was nearby. Tested on Amcor only.

**Problem:** "a related word nearby" is too weak. It passed the 4.25x step-up as the covenant, a €60m swingline limit as the facility size, and US$1,875m cut down to 875m. It also reused old answers without warning if the page range changed.

## Version 2

- Figures are read from the document, never from the AI's quote.
- A figure only passes if its sentence defines the term, using the wording listed in `terms.py`.
- The same wording is searched for on every page, so a conflicting figure or a missed term shows up.
- Answers are tied to a fingerprint of the PDF.

**New agreements (Best Buy, PepsiCo) showed:** some PDFs lose letter pairs such as "ti", so a genuine quote was failed. Best Buy caps *total* commitments at $1,875m, which had been treated as the size of the increase. PepsiCo's margin was reported as absent when it was there.

## Version 3

- Accordion split into two terms: the increase, and the cap on the total.
- Wording rules stop at the end of a sentence.
- Warnings for movements ("fell by"), targets, part-year and single-division figures.
- With two facilities, the facility must be named beside the figure.

**New agreements (eBay, Block) showed:** nothing wrong passed, but common wording such as "Threshold Amount" was not known, so some right answers went to review.

## Version 4

- More wording, and a minimum liquidity term.

**New agreements (Amazon, PG&E) showed:** still nothing wrong passed, but only 1 of 13 right figures did. Definitions written as `"Term":` and missing spaces ("DateJune 22") were not handled, and four terms were on pages that had not been sent to the AI.

## Version 5

- Handles both, and picks pages more widely.
- "Not found" is never accepted for a term every loan has, such as maturity.

**New agreements (General Mills, CVS Health) showed:** nothing wrong passed, 5 of 10 right figures passed and 5 went to review. General Mills uses fixed charge cover instead of interest cover.

## Version 6

- Fixed charge cover, more page coverage, and a fix for lines ending in a US-style date being read as a table row.

**A closer look showed the testing was too kind.** It only attacked terms whose right answer passed, and only with sampled figures. It never asked what happens when the AI misses a term. Rereading the documents found 7 AI mistakes, and this version had accepted 2 of them as ABSENT, including a $1bn accordion.

**New documents showed** 5 wrong passes out of 9, of four kinds: debt *repaid* read as net debt, the base rate margin read as the loan margin, the stake an owner must *keep* read as the change of control trigger, and one tranche's maturity given with no sign of the other.

## Versions 7 to 10

- The stress test now tries every figure in the document.
- Pricing grids are read by arithmetic.
- A second level or tranche in the same sentence must be reported too. This catches covenants that step down.
- Two answers for one term need facility names.
- UK habits: footnotes stuck to figures ("1.6x5"), "£(329.0)m", and last year in brackets.

**New documents showed** the loan side improving but company reports still failing: 13 wrong passes out of 38 over four rounds. One read the company name "3M" as $3 million.

## Version 11 (current)

- In company reports, wording is never enough. Net debt, EBITDA and leverage pass only when they agree with each other. Everything else goes to a person.

## Next

- Test on a leveraged loan agreement that has not been seen before.
- Test on UK company results.

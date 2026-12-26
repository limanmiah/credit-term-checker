# Credit term checker

Uses an AI model to pull key credit terms from loan agreements and company results, then checks every figure against the source document before anyone relies on it.

AI models are quick at reading a long credit agreement, but they can misread a number, miss a clause, or pick a real figure that is the wrong one, and the answer looks just as confident each time. In credit, one wrong covenant level changes the conclusion. So here the AI only does the reading. Separate code with no AI in it decides what can be trusted.

## How it works

1. **Read.** The PDF is turned into text, and the pages most likely to hold each term are picked out.
2. **Extract.** The AI returns each term with a value, a page number and an exact quote.
3. **Verify.** Each answer goes through four checks:
   - Is the quote in the document, on the page cited?
   - Is that figure in the document at that spot, in the right units?
   - Does the sentence around it define this term, with every level and tranche in it accounted for?
   - Does the rest of the document agree? The same rules search every page, as a second reading without AI.
4. **Tie out.** Leverage, covenant headroom (now and after any step-down) and interest cover are recalculated.

| Status | Meaning |
|---|---|
| PASS | All checks passed |
| REVIEW | The figure is in the document, but a person needs to confirm it. The note says why |
| FAIL | The quote or the figure is not in the document, so it should not be used |
| ABSENT | The AI found nothing, and a search of the document agrees |

### Two ideas that do most of the work

**Pricing grids are read by arithmetic, not by heading.** PDF text scrambles column headings. But the base rate margin is normally the benchmark (SOFR, SONIA) margin minus exactly 1.00%, never below zero. If two columns fit that rule in every row, the higher one is the loan margin. It worked on all seven grids in the sample.

**Contracts and company reports get different rules.** A contract defines its terms, so the right wording is good evidence. A report only mentions them. So in company results, wording is never enough: net debt, EBITDA and leverage pass only if the first divided by the second equals the third.

## Sample: Amcor plc

Amcor's US$1.875bn five-year facility (April 2022) and its results for the year to June 2023. Full output: [output/amcor.md](output/amcor.md).

| Term | Value | Status | Page |
|---|---|---|---|
| Facility size | US$1,875m | PASS | 137 |
| Maturity | 26 April 2027 | PASS | 150 |
| Leverage covenant | 3.90x | PASS | 203 |
| Step-up after a large acquisition | 4.25x | PASS | 203 |
| Margin range | 0.875% to 1.50% | PASS | 131 |
| Accordion | US$500m | PASS | 173 |
| Interest cover covenant | none | ABSENT | |

Net debt of $6,057m over adjusted EBITDA of $2,018m gives 3.00x, which ties to the 3.0x Amcor reports. Against the 3.90x covenant, EBITDA could fall about 23% before a breach, with net debt unchanged. The covenant uses its own definitions of debt and EBITDA, so this is an estimate.

## Does the checking work?

**On the sample documents, yes.** `stress_test.py` submits every other figure in each document as a wrong answer, plus misread, invented and swapped ones. None of 62,591 got through, across 10 loan agreements and 5 company reports. Of the 147 loan answers checked, 122 needed no person.

**It also caught real AI mistakes.** The first AI reading got 7 of 164 answers wrong, all by missing a term that was there. The current version flags all 7. An earlier version missed 2 of them.

**Those results flatter the tool,** because the rules were improved on the same documents. The fairer test is new documents with the code frozen. Every figure in each one was submitted for every term, and each PASS was read by hand:

| Frozen version | New documents | Figures that passed | Of those, wrong |
|---|---|---|---|
| 6 | 1 loan agreement, 4 company reports | 9 | 5 |
| 7 | 12 company reports | 3 | 0 |
| 8 | 16 company reports | 2 | 2 |
| 9 | 18 company reports | 17 | 5 |
| 10 | 20 company reports | 16 | 6 |

Version 7 also passed one wrong figure in a contract that was not a loan. Better wording rules did not fix company reports, so version 11 stopped trusting wording there at all. What went wrong each time is in [CHANGELOG.md](CHANGELOG.md).

## Limits

- **The current loan rules have not been tested on a new agreement.** The last new one exposed four wrong passes. They are fixed, but that is not proof the next one is clean.
- PASS means the figure sits in wording that defines the term. A person should still read the clause before relying on it.
- Every document is a US filing by a large listed company. UK wording is covered by unit tests only. A leveraged buyout loan will have more tranches and looser definitions.
- Most company results figures go to a person, by design.
- Only the Amcor answer key was filled in by a person, and not blind: I had already seen some of the AI's answers. On it, the AI got all 19 scored answers right. Claude made the other keys on a second reading. See [answer_keys/README.md](answer_keys/README.md).
- Marked-up agreements can mix deleted and new wording. Scanned PDFs are not supported.

## Run it

Needs Python 3.10 or later.

```
pip install -r requirements.txt
python -m pytest
python run.py amcor --loan documents/amcor_loan.pdf --loan-pages 124-248 --results documents/amcor_results.pdf
python stress_test.py amcor bestbuy
```

The AI's answers are saved in `answers`, so no AI account is needed to repeat the results. Download the PDFs first: see [documents/README.md](documents/README.md).

For a new company, put the PDF in `documents` and run `run.py` with a new name. There are two ways to get the AI's answer:

- **Without an API key:** the tool writes a prompt file. Upload it to Claude, save the reply in `replies`, and run the same command again.
- **With an API key:** set `ANTHROPIC_API_KEY` as an environment variable and add `--api`.

Do not upload confidential documents to a public AI tool.

## What is in each file

| File | Job |
|---|---|
| `run.py` | Runs the whole process |
| `checker/terms.py` | The credit terms, and the wording that defines each one. New drafting is added here |
| `checker/verify.py` | The four checks, and the tougher rule for company reports |
| `checker/pricing_grid.py` | Finds the loan margin column by arithmetic |
| `checker/document.py` | Reads the PDF, picks pages and searches for defining wording |
| `checker/figures.py` | Reads amounts, ratios, percentages and dates from text |
| `checker/credit_maths.py` | Leverage, headroom and interest cover |
| `checker/ask_ai.py` | Writes the prompt and reads the reply |
| `checker/case.py` | Saves answers with a fingerprint of the PDF they came from |
| `checker/report.py` | Writes the Markdown and Excel reports, and keeps a reviewer's initials |
| `stress_test.py` | Attacks the checker and lists what gets through |
| `score.py` | Compares the AI with the answer keys |

Built by Liman Miah with AI coding help from Claude. Not investment advice.

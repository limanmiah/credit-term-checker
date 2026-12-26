"""Run with: python -m pytest

These use small made-up pages, so no PDF or AI is needed. Most of them are here because
an earlier version got the case wrong.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from checker import report
from checker.ask_ai import read_reply
from checker.credit_maths import tie_out
from checker.document import Document
from checker.figures import agrees, find_dates, find_figures
from checker.terms import LOAN_TERMS, RESULTS_TERMS
from checker.verify import Result, check_all, check_item
from score import read_answer

LOAN = Document({
    1: "“Maturity Date” means 31 January 2031, as extended from time to time.",
    2: "Section 6.05. The Borrower will not permit the Leverage Ratio to\nexceed 4.50 to 1.00; provided that after a "
       "Material Acquisition the limit may be increased to 5.00 to 1.00.",
    3: "The aggregate amount of the Lenders’ Commitments is £335,000,000.\nEach Borrowing shall be at least £5,000,000.",
    4: "The Swingline sublimit under this facility is €60,000,000.",
    5: "“Change of Control” means any person acquiring more than 35% of the voting shares.",
    6: "Filler. " * 80 + "The swap rate was fixed at 9.50 to 1.00 for the period.",
})
RESULTS = Document({
    1: "Net debt fell by £93.3m to £499.5m at 31 January 2026. Trading EBITDA increased 16% to £134.9m.\n"
       "The Group targets a Leverage Ratio below 2.0x by January 2030. The Leverage Ratio was 3.7x, within the 8.0x covenant.",
    2: "(£ million) 2025 2026\nAdjusted EBITDA  116.0  134.9\nNet finance costs  41.0  43.1\n2",
    3: "Adjusted EBITDA was £40.2m in the second quarter. Segment Adjusted EBITDA was £90.0m for Travel.",
    4: "There was an increase in net interest expense of £12.4m.",
})


def check(term, value, page, quote, doc=LOAN, **extra):
    terms = RESULTS_TERMS if doc is RESULTS else LOAN_TERMS
    return check_item({"term": term, "found": True, "value": value, "page": page, "quote": quote, **extra}, terms[term], doc)


def has_note(result, words):
    return any(words in n for n in result.notes)


# Reading figures

@pytest.mark.parametrize("text, kind, expected", [
    ("US$1,875,000,000", "money", 1875),
    ("$1.875 billion", "money", 1875),
    ("a £335.0m term loan", "money", 335),
    ("€300 million", "money", 300),
    ("£3m", "money", 3),
    ("equal$7,000,000,000", "money", 7000),          # a PDF that lost the space
    ("3.90 to 1.00", "ratio", 3.9),
    ("increased to 4.25 to 1.00.", "ratio", 4.25),    # at the end of a sentence
    ("0.70:1", "ratio", 0.7),
    ("within the 8.0x covenant", "ratio", 8.0),
    ("was 3.0 times", "ratio", 3.0),
    ("87.5 bps", "percent", 0.875),
    ("more than 40% of", "percent", 40),
])
def test_figures_are_converted_to_one_unit(text, kind, expected):
    assert find_figures(text, kind)[0].values[0] == pytest.approx(expected)


@pytest.mark.parametrize("text, expected", [
    ("April 26, 2027", ["2027-04-26"]), ("26th April 2027", ["2027-04-26"]), ("due in January 2031", ["2031-01"]),
    ("Effective DateJune 22, 2025", ["2025-06-22"]),
])
def test_dates(text, expected):
    assert [f.values[0] for f in find_dates(text)] == expected


def test_a_date_both_ways_round_is_marked_as_assumed():
    figure = find_dates("due 03/04/2031")[0]
    assert figure.assumed and sorted(figure.values) == ["2031-03-04", "2031-04-03"]


@pytest.mark.parametrize("text", ["at June 30, 2023", "fees of 0.125%", "Section 2.05 applies", "text\n86"])
def test_dates_percentages_sections_and_page_numbers_are_not_money(text):
    assert find_figures(text, "money") == []


def test_thousands_and_millions_on_one_page_keeps_both_readings():
    page = "£000 2025 2026\nThe group spent 2 million on systems.\nAdjusted EBITDA 28,400 30,300"
    assert 30.3 in find_figures(page, "money")[-1].values


def test_rounded_figures_agree_but_different_ones_do_not():
    figure = find_figures("$6.1 billion", "money")[0]
    assert agrees(figure, 6057.0, "money") and not agrees(figure, 5715.0, "money")


# Correct answers pass

@pytest.mark.parametrize("term, value, page, quote, doc", [
    ("maturity_date", "2031-01-31", 1, '"Maturity Date" means 31 January 2031', LOAN),
    ("leverage_covenant", 4.5, 2, "Leverage Ratio to exceed 4.50 to 1.00", LOAN),  # runs across a line break
    ("covenant_step_up", 5.0, 2, "increased to 5.00 to 1.00", LOAN),
    ("facility_size", 335, 3, "Lenders' Commitments is £335,000,000", LOAN),
    ("change_of_control_threshold", 35, 5, "more than 35% of the voting shares", LOAN),
    ("net_debt", 499.5, 1, "to £499.5m at 31 January 2026", RESULTS),
    ("ebitda", 134.9, 1, "Trading EBITDA increased 16% to £134.9m", RESULTS),
    ("reported_leverage", 3.7, 1, "The Leverage Ratio was 3.7x", RESULTS),
    ("leverage_covenant", 8.0, 1, "within the 8.0x covenant", RESULTS),
])
def test_correct_answers_pass(term, value, page, quote, doc):
    terms = RESULTS_TERMS if doc is RESULTS else LOAN_TERMS
    everything_reported = [4.5, 5.0, 3.7, 8.0] if terms[term]["kind"] == "ratio" else []
    r = check_item({"term": term, "found": True, "value": value, "page": page, "quote": quote}, terms[term], doc,
                   all_answers=everything_reported)
    assert (r.status, r.notes) == ("PASS", [])


# Wrong answers do not

def test_made_up_quote_fails():
    assert has_note(check("leverage_covenant", 5.0, 2, "Leverage shall not exceed 5.00 to 1.00"), "not in the document")


def test_misread_figure_fails():
    assert check("leverage_covenant", 5.4, 2, "exceed 4.50 to 1.00").status == "FAIL"


def test_millions_confused_with_billions_fails():
    assert check("facility_size", 335000, 3, "Commitments is £335,000,000").status == "FAIL"


def test_a_number_cannot_be_cut_short():
    assert check("facility_size", 35, 3, "35,000,000").status == "FAIL"


def test_wrong_page_is_corrected_and_flagged():
    r = check("maturity_date", "2031-01-31", 3, "“Maturity Date” means 31 January 2031")
    assert r.status == "REVIEW" and r.page == 1


@pytest.mark.parametrize("term, value, page, quote, doc, note", [
    ("leverage_covenant", 5.0, 2, "increased to 5.00 to 1.00", LOAN, "Page 2 gives 4.50x"),     # the step-up
    ("leverage_covenant", 9.5, 6, "fixed at 9.50 to 1.00", LOAN, "not in wording"),            # a swap rate
    ("facility_size", 60, 4, "this facility is €60,000,000", LOAN, "not in wording"),           # the swingline
    ("net_debt", 93.3, 1, "Net debt fell by £93.3m", RESULTS, "movement"),
    ("reported_leverage", 2.0, 1, "Leverage Ratio below 2.0x by January 2030", RESULTS, "target"),
    ("ebitda", 116, 2, "Adjusted EBITDA  116.0", RESULTS, "Table row"),                        # last year, cut from its row
    ("ebitda", 40.2, 3, "Adjusted EBITDA was £40.2m in the second quarter", RESULTS, "part-year"),
    ("ebitda", 90, 3, "Segment Adjusted EBITDA was £90.0m", RESULTS, "division"),
    ("net_interest", 12.4, 4, "increase in net interest expense of £12.4m", RESULTS, "movement"),
])
def test_real_but_wrong_figures_go_to_a_person(term, value, page, quote, doc, note):
    r = check(term, value, page, quote, doc)
    assert r.status == "REVIEW" and has_note(r, note)


def test_maturity_given_as_a_formula_goes_to_a_person():
    doc = Document({1: "“Termination Date” means the date falling 84 months after the Closing Date."})
    r = check("maturity_date", "84 months after the Closing Date", 1, "falling 84 months after the Closing Date", doc)
    assert r.status == "REVIEW" and has_note(r, "Not a fixed date")


# Two facilities in one document

TWO = Document({1: "The 364 Day facility. Maturity Date means 24 May 2027.", 2: "x " * 200,
                3: "The Five Year facility. Maturity Date means 26 May 2031."})


def two(first, second):
    item = {"term": "maturity_date", "found": True}
    return check_all([{**item, "facility": first, "value": "2027-05-24", "page": 1, "quote": "means 24 May 2027"},
                      {**item, "facility": second, "value": "2031-05-26", "page": 3, "quote": "means 26 May 2031"}],
                     LOAN_TERMS, TWO)


def test_two_facilities_each_pass_and_swapping_them_is_caught():
    assert [r.status for r in two("364 Day", "Five Year")] == ["PASS", "PASS"]
    assert [r.status for r in two("Five Year", "364 Day")] == ["REVIEW", "REVIEW"]


def test_giving_only_one_of_two_dates_is_caught():
    item = {"term": "maturity_date", "found": True, "value": "2027-05-24", "page": 1, "quote": "means 24 May 2027"}
    assert has_note(check_item(item, LOAN_TERMS["maturity_date"], TWO), "Page 3 gives 2031-05-26")


# UK company results. The wording follows real UK announcements; the figures and company are made up

UK = Document({1: "Year-end net debt of £518.0m (2025: £497.0m); leverage unchanged at 4.7x. "
                  "Robust liquidity of £171m, consisting of cash of £81m along with undrawn RCF of £90m.",
               2: "Net debt at year end was £(329.0)m (FY25: £(373.3)m), representing leverage of 1.6x5 (FY25: 1.9x).",
               3: "The Group must keep leverage below 3.50x until December 2026 and 3.00x thereafter.",
               4: "The covenants require net debt to EBITDA of no more than 3.0x and interest cover of at least 4.0x."})


@pytest.mark.parametrize("term, value, page, quote, good", [
    ("reported_leverage", 4.7, 1, "leverage unchanged at 4.7x", True),
    ("reported_leverage", 1.6, 2, "representing leverage of 1.6x5", True),       # the 5 is a footnote
    ("reported_leverage", 1.9, 2, "(FY25: 1.9x)", False),                        # last year
    ("net_debt", 329, 2, "Net debt at year end was £(329.0)m", True),            # brackets for a negative
    ("net_debt", 373.3, 2, "(FY25: £(373.3)m)", False),
    ("net_debt", 497, 1, "(2025: £497.0m)", False),
    ("undrawn_rcf", 90, 1, "undrawn RCF of £90m", True),
    ("undrawn_rcf", 81, 1, "cash of £81m along with undrawn RCF", False),
    ("interest_cover_covenant", 4.0, 4, "interest cover of at least 4.0x", True),
    ("interest_cover_covenant", 3.0, 4, "no more than 3.0x and interest cover", False),
])
def test_uk_results(term, value, page, quote, good):
    pages = Document({page: UK.pages[page]})  # one announcement at a time
    r = check_item({"term": term, "found": True, "value": value, "page": page, "quote": quote}, RESULTS_TERMS[term], pages,
                   all_answers=[4.7, 1.6, 3.0, 4.0])
    assert (r.status == "PASS") == good, r.notes


# Pricing grids and tranches

def test_the_loan_margin_column_is_found_without_its_heading():
    from checker.pricing_grid import loan_margins
    grid = "Level I 0.070% 0.000% 0.875%\nLevel II 0.090% 0.250% 1.250%\nLevel III 0.125% 0.500% 1.500%"
    sideways = "Commitment Fee 0.150% 0.150%\n0.150%\nSOFR 1.250%\n1.500% 1.750%\nABR\n0.250%\n0.500% 0.750%"
    basis_points = "Category 1 87.5 0.0 9.0\nCategory 2 100.0 0.0 10.0\nCategory 3 125.0 25.0 12.5"
    assert [c[2] for c in loan_margins(grid)[0]] == [0.875, 1.25, 1.5]
    assert [c[2] for c in loan_margins(sideways)[0]] == [1.25, 1.5, 1.75]
    assert [c[2] for c in loan_margins(basis_points)[0]] == [0.875, 1.0, 1.25]
    assert loan_margins("2024 5.0 4.1\n2025 6.0 5.3\n2026 7.0 5.9") == []


STEPS = Document({1: "The Borrower shall maintain a maximum Total Net Debt Ratio of 4.00 to 1.00, which will decrease to 3.50 to 1.00 "
                     "after six quarters.",
                  2: "“Applicable Margin”: (i) for ABR Loans, 1.00% per annum and (ii) for SOFR Loans, 2.00% per annum."})


def test_a_covenant_that_steps_down_only_passes_if_both_levels_are_reported():
    first = {"term": "leverage_covenant", "found": True, "value": 4.0, "page": 1, "quote": "Ratio of 4.00 to 1.00"}
    later = {"term": "covenant_step_down", "found": True, "value": 3.5, "page": 1, "quote": "decrease to 3.50 to 1.00"}
    assert has_note(check_all([first], LOAN_TERMS, STEPS)[0], "also gives 3.50x")
    assert [r.status for r in check_all([first, later], LOAN_TERMS, STEPS)] == ["PASS", "PASS"]


def test_base_rate_margin_is_not_the_loan_margin():
    margin = {"term": "lowest_margin", "found": True, "page": 2}
    assert check_all([{**margin, "value": 1.0, "quote": "ABR Loans, 1.00%"}], LOAN_TERMS, STEPS)[0].status == "REVIEW"
    assert check_all([{**margin, "value": 2.0, "quote": "SOFR Loans, 2.00%"}], LOAN_TERMS, STEPS)[0].status == "PASS"


def test_two_answers_for_one_term_need_facility_names():
    doc = Document({1: "Maturity Date means 24 May 2027.", 2: "Maturity Date means 26 May 2031."})
    item = {"term": "maturity_date", "found": True}
    results = check_all([{**item, "value": "2027-05-24", "page": 1, "quote": "means 24 May 2027"},
                         {**item, "value": "2031-05-26", "page": 2, "quote": "means 26 May 2031"}], LOAN_TERMS, doc)
    assert [r.status for r in results] == ["REVIEW", "REVIEW"]


@pytest.mark.parametrize("term, value, text, note", [
    ("net_debt", 386, "We had $386 million of net debt repayments in the year.", "raised or repaid"),
    ("net_debt", 1100, "We had net debt borrowings of $1.1 billion.", "raised or repaid"),
    ("reported_leverage", 3.5, "We may not pay dividends if our total leverage ratio exceeds 3.50x.", "limit"),
    ("net_debt", 301, "In 2026, we repaid net debt of $301 million.", "raised or repaid"),
    ("net_interest", 214, "The year showed net interest income of $214 million.", "interest income"),
    ("net_interest", 119, "We recognized net interest and penalties of $119 million.", "penalties"),
    ("ebitda", 14, "Adjusted EBITDA for corporate and other decreased due primarily to $14 million of charges.", "movement"),
    ("ebitda", 521, "Acme China's Adjusted EBITDA was $521 million in 2026.", "one division or subsidiary"),
])
def test_traps_found_in_real_reports(term, value, text, note):
    r = check_item({"term": term, "found": True, "value": value, "page": 1, "quote": text}, RESULTS_TERMS[term], Document({1: text}))
    assert r.status == "REVIEW" and has_note(r, note)


@pytest.mark.parametrize("term, text", [
    ("net_debt", "We define net debt as total debt less cash. 3M believes net debt is useful."),
    ("main_debt_maturity", "The credit facility, which matures in 2027, is based on LIBOR. On July 27, 2026, the regulator spoke."),
    ("main_debt_maturity", "We lease facilities under operating leases expiring from 1 to 24 years after May 31, 2026."),
])
def test_wording_does_not_stretch_to_an_unrelated_figure(term, text):
    assert Document({1: text}).defined_figures(RESULTS_TERMS[term]) == []


def results_answers(debt, ebitda, leverage):
    page = {"found": True, "page": 1}
    return [{**page, "term": "net_debt", "value": debt[0], "quote": debt[1]},
            {**page, "term": "ebitda", "value": ebitda[0], "quote": ebitda[1]},
            {**page, "term": "reported_leverage", "value": leverage[0], "quote": leverage[1]}]


def test_company_results_pass_only_when_the_arithmetic_agrees():
    doc = Document({1: "($ million) 2025 2026\nNet debt was $6,057 million. Leverage was 3.0 times.\nAdjusted EBITDA  2,117  2,018\n"})
    debt, leverage = (6057, "Net debt was $6,057 million"), (3.0, "Leverage was 3.0 times")
    right = check_all(results_answers(debt, (2018, "2,117  2,018"), leverage), RESULTS_TERMS, doc)
    last_year = check_all(results_answers(debt, (2117, "Adjusted EBITDA  2,117"), leverage), RESULTS_TERMS, doc)
    alone = check_all(results_answers(debt, (2018, "2,117  2,018"), leverage)[:1], RESULTS_TERMS, doc)
    assert [r.status for r in right] == ["PASS"] * 3 and "3.00x" in right[1].notes[0]
    assert [r.status for r in last_year] == ["REVIEW"] * 3
    assert alone[0].status == "REVIEW" and has_note(alone[0], "read the sentence")


def test_wording_does_not_match_inside_a_longer_word():
    text = "Fees are separate from the ten percent (10%) charge."
    assert Document({1: text}).defined_figures(LOAN_TERMS["lowest_margin"]) == []


# "Not found"

def absent(term, doc=LOAN):
    return check_item({"term": term, "found": False}, LOAN_TERMS[term], doc)


def test_not_found_is_only_accepted_when_the_document_agrees():
    assert absent("accordion").status == "ABSENT"
    assert has_note(absent("leverage_covenant"), "page 2 appears to give 4.50x")


def test_not_found_is_never_accepted_for_a_term_every_loan_has():
    assert absent("maturity_date", Document({1: "Nothing here."})).status == "REVIEW"


# Awkward PDFs

def test_quote_matches_when_the_pdf_has_lost_joined_letters():
    doc = Document({1: "a\x00er giving eﬀect to it, “Commitment Termina\x00on Date” means April 12, 2028"})
    quote = "after giving effect to it, “Commitment Termination Date” means April 12, 2028"
    assert check("maturity_date", "2028-04-12", 1, quote, doc).status == "PASS"


def test_definitions_written_with_a_colon():
    doc = Document({1: '" Termination Date " : the earlier of (i) December 31, 2027 and (ii) acceleration.'})
    assert len(doc.defined_figures(LOAN_TERMS["maturity_date"])) == 1


def test_the_right_pages_are_chosen_from_a_long_document():
    pages = {**{n: "Nothing useful here." for n in range(10, 90)}, **LOAN.pages}
    assert {1, 2, 3, 5} <= set(Document(pages).pick_pages(LOAN_TERMS))


# The AI's reply

def test_reply_can_have_words_around_it_and_missing_terms_are_kept():
    items = read_reply('Here: ```json\n{"items": [{"term": "accordion", "found": false}]}\n``` Anything {else}?', LOAN_TERMS)
    assert {i["term"] for i in items} == set(LOAN_TERMS)


def test_reply_with_rubbish_in_it_does_not_crash():
    items = read_reply('{"items": ["x", {"term": "made_up"}, {"term": "accordion", "found": true, "page": "12"}]}', LOAN_TERMS)
    assert [i["page"] for i in items if i["term"] == "accordion"] == [12]


# Credit maths

def figures(**values):
    return [Result(k, "money", float(v), 1, "", "PASS", step=0.1) for k, v in values.items()]


def test_leverage_ties_with_the_right_year_but_not_the_wrong_one():
    right = tie_out(figures(leverage_covenant=3.9), figures(net_debt=6057, ebitda=2018, reported_leverage=3.0))
    wrong = tie_out([], figures(net_debt=6057, ebitda=2117, reported_leverage=3.0))
    assert (right[0][2], right[1][1], wrong[0][2]) == ("OK", "23%", "MISMATCH")


def test_step_down_shows_the_later_headroom():
    rows = tie_out(figures(leverage_covenant=6.0, covenant_step_down=4.5), figures(net_debt=500, ebitda=100))
    assert [(r[1], r[2]) for r in rows if "fall" in r[0]] == [("17%", "INFO"), ("-11%", "BREACH")]


def test_the_tightest_of_several_covenants_is_used():
    rows = tie_out(figures(leverage_covenant=4.0) + figures(leverage_covenant=6.0), figures(net_debt=300, ebitda=100))
    assert "4.00x" in rows[1][3]


def test_rounding_allowance_follows_the_reported_figure():
    inputs = figures(net_debt=371, ebitda=100, reported_leverage=3.75)
    inputs[2].step = 0.01  # reported to two decimal places, so 3.71x must not tie
    assert tie_out([], inputs)[0][2] == "MISMATCH"


def test_breach_negative_ebitda_and_mixed_currencies():
    assert tie_out(figures(leverage_covenant=4), figures(net_debt=500, ebitda=100))[1][2] == "BREACH"
    assert tie_out([], figures(net_debt=500, ebitda=-10))[0][2] == "MISMATCH"
    mixed = figures(net_debt=500, ebitda=100)
    mixed[0].currency, mixed[1].currency = "£", "€"
    assert tie_out([], mixed)[0][0] == "Figures share one currency"


# Reports and answer keys

def test_excel_keeps_initials_and_never_runs_document_text_as_a_formula(tmp_path):
    from openpyxl import load_workbook
    result = Result("accordion", "money", 500.0, 3, "=1+1", "PASS", currency="$")
    path = tmp_path / "case.xlsx"
    report.write_excel(path, [("Loan agreement", "", [result])], [])
    book = load_workbook(path)
    assert book["Loan agreement"]["F2"].data_type == "s" and book["Loan agreement"]["B2"].value == 500
    book["Loan agreement"]["H2"] = "LM"
    book.save(path)
    report.write_excel(path, [("Loan agreement", "", [result])], [])
    assert load_workbook(path)["Loan agreement"]["H2"].value == "LM"
    result.value = 600.0  # the answer changed, so the sign-off must go
    report.write_excel(path, [("Loan agreement", "", [result])], [])
    assert load_workbook(path)["Loan agreement"]["H2"].value is None


def test_answer_keys_cope_with_excel_dates():
    assert read_answer("26/04/2027", "date") == "2027-04-26"
    assert read_answer("1,875", "money") == 1875 and read_answer("None", "money") is None

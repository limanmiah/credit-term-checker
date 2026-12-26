"""Recalculates the credit ratios from the extracted figures.

This catches mistakes that text matching cannot. If the AI picks last year's EBITDA,
the figure is genuine, but leverage will not tie to the ratio the company reports.

  OK        ties to the reported figure
  MISMATCH  does not tie: wrong year, wrong currency or a different definition
  BREACH    the covenant is already exceeded
  INFO      calculated, with nothing to compare it to
"""


def tie_out(loan_results, results_results):
    """Returns rows of (check, answer, status, working)."""
    rows, used = [], {}
    for r in results_results + loan_results:  # loan agreement last, so it wins a tie
        if r.status in ("PASS", "REVIEW") and isinstance(r.value, float):
            if r.term != "leverage_covenant" or r.term not in used or r.value <= used[r.term].value:
                used[r.term] = r  # with several covenants, the tightest one counts

    def get(name):
        return used[name].value if name in used else None

    def unconfirmed(*names):
        waiting = [n.replace("_", " ").replace("ebitda", "EBITDA") for n in names
                   if n in used and used[n].status == "REVIEW"]
        return f". Not yet confirmed: {', '.join(waiting)}" if waiting else ""

    debt, ebitda, interest = get("net_debt"), get("ebitda"), get("net_interest")
    reported, covenant = get("reported_leverage"), get("leverage_covenant")

    currencies = {used[n].currency.replace("US$", "$") for n in ("net_debt", "ebitda", "net_interest") if n in used} - {""}
    if len(currencies) > 1:
        return [("Figures share one currency", " and ".join(sorted(currencies)), "MISMATCH",
                 "Ratios not calculated until this is fixed")]
    if ebitda is not None and ebitda <= 0:
        return [("EBITDA is positive", f"{ebitda:,.1f}m", "MISMATCH", "Leverage means nothing on negative EBITDA")]

    if debt is not None and ebitda:
        leverage, working = debt / ebitda, f"{debt:,.1f} / {ebitda:,.1f}"
        note = unconfirmed("net_debt", "ebitda")
        if reported is not None:
            step = used["reported_leverage"].step or 0.1
            places = max(0, len(f"{step:g}".partition(".")[2]))
            ties = abs(leverage - reported) <= step / 2 + 1e-9  # allow only for the rounding in the reported figure
            rows.append(("Leverage ties to the reported ratio", f"{leverage:.2f}x vs {reported:.{places}f}x reported",
                         "OK" if ties else "MISMATCH",
                         working + (note if ties else ". Wrong year, or a different definition")))
        else:
            rows.append(("Leverage", f"{leverage:.2f}x", "INFO", working + note))
        if covenant:
            note, room = unconfirmed("net_debt", "ebitda", "leverage_covenant"), 1 - leverage / covenant
            status = "INFO" if room >= 0 else "BREACH"
            rows.append(("EBITDA fall before the covenant is breached", f"{room:.0%}", status,
                         f"1 - {leverage:.2f}x / {covenant:.2f}x, net debt unchanged{note}"))
            rows.append(("Extra net debt before the covenant is breached", f"{covenant * ebitda - debt:,.0f}m", status,
                         f"{covenant:.2f}x * {ebitda:,.1f} - {debt:,.1f}{note}"))
            later = get("covenant_step_down")
            if later:
                room = 1 - leverage / later
                rows.append((f"EBITDA fall allowed once the covenant steps down to {later:.2f}x", f"{room:.0%}",
                             "INFO" if room >= 0 else "BREACH", f"1 - {leverage:.2f}x / {later:.2f}x, if leverage stays "
                             f"where it is today{unconfirmed('net_debt', 'ebitda', 'covenant_step_down')}"))
    if ebitda and interest:
        rows.append(("Interest cover", f"{ebitda / interest:.1f}x", "INFO",
                     f"{ebitda:,.1f} / {interest:,.1f}{unconfirmed('ebitda', 'net_interest')}"))

    covenants = sorted({r.value for r in loan_results + results_results
                        if r.term == "leverage_covenant" and r.status in ("PASS", "REVIEW")})
    if len(covenants) > 1:
        rows.append(("Covenant agrees across documents", " vs ".join(f"{v}x" for v in covenants), "MISMATCH", ""))
    return rows

"""The credit terms the tool looks for, and the wording that defines each one.

Each term has:
  kind      what sort of figure it is: money, ratio, percent or date
  question  what the AI is asked to find
  wording   how documents state this term. A figure only gets PASS if it sits in one of these.
              #     the figure itself
              ...   any words, as long as no other figure of the same kind comes in between
              @     another figure of the same kind
              (a|b) either word. A ? makes the part before it optional
  mentions  looser phrases, used to pick pages and to double-check an answer of "not found"
  always    True if every loan agreement has this term, so "not found" is never accepted
  one_level True if the clause should give one figure. A second one in the same sentence, such as
            a step-down or another tranche, must be reported too or a person has to look
  grid      min or max: which end of the pricing grid this term is
  report    True marks a set of terms as coming from a company report, not a contract (see verify.py)
  gap       how many characters "..." may cover. Short for company reports, where unrelated
            sentences follow each other. Contracts need the default of 900
  not_a     kinds of wrong number to watch for, such as "net debt fell by 93m" (a movement)
            when the question is how much net debt there is. They are listed in document.py

To support new drafting, add a line of wording. Nothing else needs to change.
"""

LEVERAGE_LIMIT = [
    "not permit ... (leverage|net debt) ratio ... (exceed|be greater than|be more than|be higher than) ... #",
    "(leverage|net debt) ratio ... (shall|must|will|may) not ... (exceed|be greater than|be more than|be higher than) ... #",
    "(leverage|net debt) ratio ... (not|no) (higher|greater|more) than ... #",
    "maximum (\\w+ ){0,3}(leverage|net debt) ratio ... (of|is|at) #",
    "maximum (\\w+ ){0,3}(leverage|net debt) ratio to #",
    "leverage ... (within|against|below) (the|a|its|our) # ... covenant",
    "leverage ... @ ... (within|against|below) (the|a|its|our) # ... covenant",
    "leverage covenant (of|is|at) ... #",
    "ratio of ... (debt|indebtedness|borrowings) ... to ... (ebitda|earnings) ... (exceed|more than|greater than|higher than) ... #",
]

COVER_FLOOR = [
    "interest cover(age)? ... (less than|lower than|below|at least) ... #",
    "minimum (consolidated )?interest cover(age)? ... #",
    "(earnings|ebitda) to (fixed charges|interest) ... (less than|lower than|below|at least) ... #",
    "fixed charge cover(age)? ... (less than|lower than|below|at least) ... #",
]

LOAN_TERMS = {
    "facility_size": {
        "kind": "money",
        "always": True,
        "question": "Total commitments under the facility at signing.",
        "wording": [
            "aggregate (principal )?amount of the lenders' (revolving |term )?commitments ... #",
            "aggregate (principal )?amount of the (\\S+ ){1,3}commitments ... (is|are) #",
            "(total|aggregate) (\\w+ ){0,3}commitments? means ... #",
            "(total|aggregate) (\\w+ ){0,3}commitments? (amount )?(as of|on|at) the (effective|closing) date (is|are|shall be) ... #",
            "(total|aggregate) commitments? (is|are|equals?|equal to|totals?) #",
            "(new|into an?) # ... (credit|loan|facility) (agreement|facility)",
            "(initial|original) (aggregate )?(amount of the )?(\\w+ )?commitments? ... (is|are|was|being|equal to) #",
        ],
        "mentions": ["aggregate amount of the Lenders' Commitments", "Total Commitment", "Aggregate Commitment",
                     "Commitment means"],
    },
    "maturity_date": {
        "kind": "date",
        "always": True,
        "question": "The final maturity or termination date of the facility, before any extension.",
        "one_level": True,
        "wording": [
            "maturity date means ... #",
            "maturity date means ... @ ... #",
            "termination date means ... #",
            "(matures|mature|maturing) on ... #",
        ],
        "mentions": ["Maturity Date means", "Termination Date means", "final maturity", "Maturity Date"],
    },
    "leverage_covenant": {
        "kind": "ratio",
        "question": "The maximum leverage ratio the borrower must stay within in normal times.",
        "one_level": True,
        "wording": LEVERAGE_LIMIT,
        "mentions": ["not permit the Leverage Ratio", "Leverage Ratio", "Net Leverage"],
    },
    "covenant_step_up": {
        "kind": "ratio",
        "question": "Any higher leverage limit allowed temporarily, for example after a large acquisition.",
        "wording": [
            "leverage ratio ... increased? ... to ... #",
            "acquisition ... (increased to|shall not exceed|to exceed|be greater than) ... #",
        ],
        "mentions": ["maximum permitted Leverage Ratio", "Qualified Material Acquisition", "Qualified Acquisition",
                     "Acquisition Spike", "Covenant Increase"],
    },
    "covenant_step_down": {
        "kind": "ratio",
        "one_level": True,
        "question": "The tightest level the leverage limit falls to later, if it steps down over time.",
        "wording": [
            "(leverage|net debt) ratio ... @ ... (decreas\\w+|declin\\w+|step\\w*|reduc\\w+|fall\\w*) ... to #",
            "(leverage|net debt) ratio ... @ ... # ... thereafter",
        ],
        "mentions": ["step down", "step-down", "to 1.00 thereafter"],
    },
    "debt_to_capital_covenant": {
        "kind": "ratio",
        "question": "The maximum ratio of debt to total capitalisation, if there is one. This is not leverage over EBITDA.",
        "wording": ["(debt|indebtedness) to (\\w+ ){0,2}capitali(s|z)ation ... exceed ... #",
                    "capitali(s|z)ation ratio ... exceed ... #",
                    "ratio of ... (debt|indebtedness) to ... capitali(s|z)ation ... exceed ... #"],
        "mentions": ["to total capitalization", "Capitalization Ratio", "to capitalization"],
    },
    "interest_cover_covenant": {
        "kind": "ratio",
        "question": "The minimum interest cover (or fixed charge cover) ratio the borrower must keep above.",
        "one_level": True,
        "wording": COVER_FLOOR,
        "mentions": ["Interest Coverage", "Interest Cover", "Fixed Charge", "EBITDA to Interest"],
    },
    "minimum_liquidity": {
        "kind": "money",
        "question": "The minimum liquidity or cash the borrower must hold, if there is such a covenant.",
        "wording": ["not permit ... liquidity ... (less than|below|lower than) ... #",
                    "(minimum liquidity|maintain ... liquidity) ... (of|at least|not less than) ... #"],
        "mentions": ["minimum liquidity", "Liquidity, as of"],
    },
    "lowest_margin": {
        "kind": "percent",
        "always": True,
        "grid": min,
        "one_level": True,
        "not_a": ["base rate"],
        "question": "The lowest margin over the benchmark rate (for example SOFR or SONIA), in percent. "
                    "Not the base rate (ABR) margin.",
        "wording": ["(rate|margin|spread) (ranging|of between|between|from) ... #", "margin means ... #",
                    "interest period ... plus ... #",
                    "margin means ... @ ... (sofr|sonia|libor|euribor|eurodollar|eurocurrency) ... #"],
        "mentions": ["Applicable Rate means", "Margin means", "Applicable Margin"],
    },
    "highest_margin": {
        "kind": "percent",
        "always": True,
        "grid": max,
        "one_level": True,
        "not_a": ["base rate"],
        "question": "The highest margin over the benchmark rate (for example SOFR or SONIA), in percent. "
                    "Not the base rate (ABR) margin.",
        "wording": ["(rate|margin|spread) (ranging|of between|between|from) ... @ (to|and) #", "margin means ... #",
                    "interest period ... plus ... #",
                    "margin means ... @ ... (sofr|sonia|libor|euribor|eurodollar|eurocurrency) ... #"],
        "mentions": ["Applicable Rate means", "Margin means", "Applicable Margin"],
    },
    "accordion": {
        "kind": "money",
        "question": "The most by which total commitments can be INCREASED after signing (the accordion). "
                    "Not the total after the increase.",
        "wording": [
            "amount of (all |any )?(the )?(commitment increases?|incremental \\w+) ... (not|no) ... (exceed|greater than|more than) ... #",
            "increase ... commitments? ... by ... (up to|not more than|not exceeding|not to exceed) ... #",
            "increases in the (\\w+ ){0,3}commitments ... not (exceed|be greater than|be more than) ... #",
            "not exceed,? in the aggregate for all (such )?increases,? #",
        ],
        "mentions": ["Commitment Increase", "Incremental Facility", "accordion", "increase the Commitments",
                     "increase in the Commitments", "Increased Commitments", "increases? in the (\\w+ ){0,3}commitments"],
    },
    "commitments_cap": {
        "kind": "money",
        "not_a": ["increase only"],
        "question": "The most that TOTAL commitments can reach after any increase.",
        "wording": [
            "(aggregate|total) (amount of the )?(\\w+ ){0,3}commitments ... (shall|may|will|would|do|does) not (exceed|be greater than|be more than) ... #",
            "(aggregate|total) commitments to exceed #",
            "increase ... commitments ... to up to #",
        ],
        "mentions": ["Commitments shall not exceed", "Commitments to exceed", "Commitments hereunder shall not exceed", "Commitment Increase"],
    },
    "cross_default_threshold": {
        "kind": "money",
        "always": True,
        "question": "The amount of other debt that counts as material, so that a default on it triggers a default here.",
        "wording": [
            "material (financial |debt )?(indebtedness|debt) means ... #",
            "threshold amount means ... #",
            "cross( |-)?default ... (exceeds?|exceeding|in excess of|at least|less than) ... #",
            "fail to pay ... (debt|indebtedness) ... (exceeds?|exceeding|in excess of|at least) ... #",
            "default ... (debt|indebtedness) ... principal amount of which (exceeds?|is at least|is more than) ... #",
        ],
        "mentions": ["Threshold Amount means", "Material Indebtedness", "Material Financial Indebtedness", "Material Debt", "Cross Default",
                     "cross-default", "principal amount of which exceeds", "payment of any Indebtedness", "in respect of any Indebtedness"],
    },
    "change_of_control_threshold": {
        "kind": "percent",
        "one_level": True,
        "not_a": ["must keep"],
        "question": "The share of voting power whose acquisition counts as a change of control.",
        "wording": ["change (in|of) control means ... #", "change (in|of) control means ... @ ... @ ... (person|group) ... #"],
        "mentions": ["Change in Control means", "Change of Control means"],
    },
}

RESULTS_TERMS = {
    "net_debt": {
        "kind": "money",
        "report": True,
        "gap": 150,
        "not_a": ["movement", "limit", "cash flow", "last year"],
        "question": "Group net debt at the latest balance sheet date.",
        "wording": ["net debt ... (was|is|of|stood at|totalled|at) ... #", "(year.end|closing|group) net debt\\w? #", "net debt ... (increased|decreased|reduced|rose|grew|fell|declined|improved|up|down) ... to #", "net debt ... (increased|decreased|reduced|rose|grew|fell|declined|improved|up|down) ... by @ ... to #"],
        "mentions": ["Net debt was", "Net debt"],
    },
    "ebitda": {
        "kind": "money",
        "gap": 150,
        "not_a": ["movement", "limit", "part year", "segment", "last year"],
        "question": "Adjusted (or Trading) EBITDA for the latest full year, for the whole group.",
        "wording": ["(adjusted|trading|underlying) ebitda (was|is|of) ... #", "(adjusted|trading|underlying) ebitda ... (increased|decreased|reduced|rose|grew|fell|declined|improved|up|down) ... to #"],
        "mentions": ["Adjusted EBITDA", "Trading EBITDA", "Underlying EBITDA"],
    },
    "reported_leverage": {
        "kind": "ratio",
        "gap": 150,
        "not_a": ["movement", "limit", "last year"],
        "question": "The net debt to EBITDA ratio the company itself reports at the latest balance sheet date.",
        "wording": ["leverage ... (was|is|of|at|to) ... #", "leverage ... @ ... @ (target )?range at #", "net debt (to|/) (\\w+ )?ebitda ... #"],
        "mentions": ["Leverage, measured as", "Leverage Ratio", "net debt to EBITDA", "net debt/EBITDA"],
    },
    "net_interest": {
        "kind": "money",
        "gap": 150,
        "not_a": ["movement", "limit", "part year", "segment", "last year", "not a cost"],
        "question": "Net interest expense (net finance costs) for the latest full year.",
        "wording": ["(net interest( expense)?|interest expense, net|net finance costs?) ... (was|were|of|to) ... #",
                    "interest, net ... (was|totall?ed) #"],
        "mentions": ["Interest expense, net", "Interest, net", "Net finance costs", "net interest"],
    },
    "leverage_covenant": {
        "kind": "ratio",
        "gap": 150,
        "question": "The maximum leverage ratio allowed under the company's debt facilities.",
        "one_level": True,
        "wording": LEVERAGE_LIMIT,
        "mentions": ["leverage covenant", "maximum leverage", "leverage ratio not higher than", "covenant"],
    },
    "covenant_step_down": {**LOAN_TERMS["covenant_step_down"], "gap": 150},
    "interest_cover_covenant": {**LOAN_TERMS["interest_cover_covenant"], "gap": 150},
    "main_debt_maturity": {
        "kind": "date",
        "gap": 150,
        "question": "The maturity date of the main corporate loan or revolving facility.",
        "wording": ["(term loans?|(credit|loan|debt|bank|banking|revolving) (\\w+ )?facilit\\w+|rcf) ... "
                    "(matur\\w+|expir\\w+|due|repayable):? (in |on |by )?#",
                    "maturity date ... from @ to #"],
        "mentions": ["term loan", "maturity date", "revolving credit facility", "matures in"],
    },
    "undrawn_rcf": {
        "kind": "money",
        "gap": 150,
        "question": "The undrawn amount of the revolving credit facility at the latest balance sheet date.",
        "wording": [
            "undrawn ... (facility|facilities|rcf|commitments) ... #",
            "undrawn rcf of #",
            "# (of )?(committed |available )?undrawn",
            "# ... (was|were|remained|remains) undrawn",
            "# of a @ ... facility undrawn",
            "# of available borrowing capacity",
        ],
        "mentions": ["undrawn", "unused", "Revolving Credit Facility"],
    },
}

TERM_SETS = {"loan": LOAN_TERMS, "results": RESULTS_TERMS}

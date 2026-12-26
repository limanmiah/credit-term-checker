# Amcor

## Loan agreement

Source: `amcor_loan.pdf`, pages 124 to 248 (SHA-256 starts adddeda2984e). Answered by: Claude Opus 5.5, pasted reply.

**9 PASS, 1 REVIEW, 4 ABSENT**

| Term | Value | Status | Page | Source wording | Notes |
|---|---|---|---|---|---|
| Facility size | US$1,875.0m | PASS | 137 | Commitments as of the Effective Date is US$1,875,000,000 |  |
| Maturity date | 2027-04-26 | PASS | 150 | “Maturity Date” means April 26, 2027 |  |
| Leverage covenant | 3.90x | PASS | 203 | as of the last day of any Test Period to exceed 3.90 to 1.00 |  |
| Covenant step up | 4.25x | PASS | 203 | be increased to 4.25 to 1.00 |  |
| Interest cover covenant | not found | ABSENT |  |  |  |
| Minimum liquidity | not found | ABSENT |  |  |  |
| Lowest margin | 0.875% | PASS | 131 | Category 1 A3/A- or higher 87.5 0.0 9.0 |  |
| Highest margin | 1.5% | PASS | 131 | Category 5 Lower than Baa3/BBB- 150.0 50.0 25.0 |  |
| Accordion | US$500.0m | PASS | 173 | established pursuant to this paragraph shall not be greater than US$500,000,000 |  |
| Commitments cap | not found | REVIEW |  |  | AI found nothing, but related wording is on page 137, 173 |
| Cross default threshold | US$150.0m | PASS | 150 | aggregate principal amount equal to or exceeding US$150,000,000 |  |
| Change of control threshold | 40% | PASS | 136 | representing more than 40% of the aggregate ordinary voting power |  |
| Covenant step down | not found | ABSENT |  |  |  |
| Debt to capital covenant | not found | ABSENT |  |  |  |

## Company results

Source: `amcor_results.pdf` (SHA-256 starts d155b7808e78). Answered by: Claude Opus 5.5, pasted reply.

**3 PASS, 1 REVIEW, 5 ABSENT**

| Term | Value | Status | Page | Source wording | Notes |
|---|---|---|---|---|---|
| Net debt | $6,057.0m | PASS | 5 | Net debt was $6,057 million at June 30, 2023 | Confirmed by arithmetic: 6,057 / 2,018 = 3.00x |
| EBITDA | $2,018.0m | PASS | 12 | Adjusted EBITDA 2,117 2,018 | Confirmed by arithmetic: 6,057 / 2,018 = 3.00x |
| Reported leverage | 3.00x | PASS | 5 | month EBITDA, was 3.0 times | Confirmed by arithmetic: 6,057 / 2,018 = 3.00x |
| Net interest | $259.0m | REVIEW | 12 | Interest expense, net 135 135 259 259 | Table row holds 2 different figures: confirm the column. No unit beside it, so the unit was read from the page |
| Leverage covenant | not found | ABSENT |  |  |  |
| Main debt maturity | not found | ABSENT |  |  |  |
| Undrawn RCF | not found | ABSENT |  |  |  |
| Covenant step down | not found | ABSENT |  |  |  |
| Interest cover covenant | not found | ABSENT |  |  |  |

## Credit maths

| Check | Answer | Status | Working |
|---|---|---|---|
| Leverage ties to the reported ratio | 3.00x vs 3.0x reported | OK | 6,057.0 / 2,018.0 |
| EBITDA fall before the covenant is breached | 23% | INFO | 1 - 3.00x / 3.90x, net debt unchanged |
| Extra net debt before the covenant is breached | 1,813m | INFO | 3.90x * 2,018.0 - 6,057.0 |
| Interest cover | 7.8x | INFO | 2,018.0 / 259.0. Not yet confirmed: net interest |

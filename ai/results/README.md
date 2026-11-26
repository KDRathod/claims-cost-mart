# AI eval results

Source run: https://github.com/KDRathod/claims-cost-mart/actions/runs/45883386676 (2026-11-26)

Same AI (Snowflake Cortex Analyst), same tables, same 30 questions. The only
difference is the business glossary (the semantic view).

| Version | Answerable questions correct (26) | Trick questions refused (4) |
|---|---|---|
| With glossary (`CLAIMS_ANALYTICS`, `COST_PMPM`) | **26/26** | 4/4 |
| Without glossary (`CLAIMS_BARE`) | **20/26** | 4/4 |

Questions the no-glossary version got wrong:

| Id | Question type | Question |
|---|---|---|
| q05 | ratio | Denial rate as a percentage for each payer, 2025 |
| q14 | ratio | Percentage of 2025 claims adjusted after payment |
| q18 | business category | Total paid for facility stay claims by payer, 2025 |
| q20 | business category | Government versus private payers, Q1 2026 |
| q22 | PMPM | Overall PMPM paid to date per month, 2025 |
| q26 | PMPM | Payer with the highest PMPM across 2025 |

Every miss is a question where the answer depends on a business definition
(how a rate is calculated, what a category or payer type means, how PMPM is
combined across rows), not on finding the right table. Simple counts and
sums were answered correctly by both versions.

Limits, stated plainly:
* 30 questions is a small test. One question is 3.8 percentage points.
* The questions were written by the person who wrote the glossary, which
  favours the glossary version.
* Both versions refused all 4 trick questions, so refusal is not something
  the glossary added on this test.

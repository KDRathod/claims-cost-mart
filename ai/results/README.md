# AI eval results

Source run: https://github.com/KDRathod/claims-cost-mart/actions/runs/45883386676 (2026-11-26)

Same AI (Snowflake Cortex Analyst), same tables, same 30 questions. The only
difference is the business glossary (the semantic view).

| Version | Answerable questions correct (26) | Trick questions refused (4) |
|---|---|---|
| With glossary (`CLAIMS_ANALYTICS`, `COST_PMPM`) | **26/26** | 4/4 |
| Without glossary (`CLAIMS_BARE`) | **20/26** | 4/4 |

Questions the no-glossary version got wrong, with the SQL it actually wrote
(read from a re-run of just these questions,
https://github.com/KDRathod/claims-cost-mart/actions/runs/45888860912):

| Id | Question | What the AI did without the glossary | Verdict |
|---|---|---|---|
| q05 | Denial rate % by payer, 2025 | Counted claims *ever* denied (including ones later paid on appeal) and returned a fraction (0.08) instead of a percentage (8) | Real error, two definition mistakes |
| q14 | % of 2025 claims adjusted | Returned a fraction instead of a percentage | Real error, definition |
| q18 | Facility stay paid by payer | Treated "facility stay" as inpatient only, missing skilled nursing and hospice | Real error, definition |
| q26 | Payer with highest PMPM in 2025 | Added up 12 monthly PMPM values instead of total paid / total member months | Real error, the classic PMPM mistake |
| q20 | Government vs private, Q1 2026 | Grouped by a true/false column instead of the "government"/"private" labels. The amounts are right; the grader cannot match true/false to the labels | Grader limitation, not an AI error |
| q22 | Overall PMPM per month, 2025 | Passed on the re-run | Not reliable either way: the AI is not fully deterministic |

**What can be claimed honestly:** with the glossary the AI made no errors on
26 questions. Without it, it made **4 clear business-definition errors**
(rates, a category and PMPM), plus one answer the grader scored wrong and one
that flips between runs. Counts and sums were right either way.

Limits, stated plainly:
* 30 questions is a small test. One question is 3.8 percentage points.
* The AI's answers vary between runs, so a single run's score can move by a question or two.
* The grader compares values, so a correct answer with different labels (true/false instead of government/private) counts as wrong.
* The questions were written by the person who wrote the glossary, which
  favours the glossary version.
* Both versions refused all 4 trick questions, so refusal is not something
  the glossary added on this test.

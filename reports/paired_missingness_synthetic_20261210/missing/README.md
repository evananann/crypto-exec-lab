# Paired missingness audit

Evidence: SYNTHETIC_METHOD_CHECK_ONLY. Full calendar: 8 opportunities. Original missing measurement rows: 1.

**Conditional cancellation requires a finite common utility completion under identical quoted execution rules. It is not an observed fill or a repaired absolute outcome. Tipping values are algebraic thresholds, not estimates or bounds.**

| Candidate / control | Original unknown pairs | Conditional cancellations | Unresolved pairs | Conditional mean bps | Unresolved average for zero bps |
|---|---|---|---|---|---|
| local_cost_gate / local_nominal | 1 | 1 | 0 | 0.000000 | WITHHELD / NOT APPLICABLE |
| cross_cost_gate / cross_nominal | 1 | 1 | 0 | -2.496875 | WITHHELD / NOT APPLICABLE |
| cross_cost_gate / local_cost_gate | 1 | 1 | 0 | -3.872438 | WITHHELD / NOT APPLICABLE |
| local_cost_gate / do_nothing | 1 | 0 | 1 | WITHHELD / NOT APPLICABLE | -3.941000 |
| cross_cost_gate / do_nothing | 1 | 0 | 1 | WITHHELD / NOT APPLICABLE | 27.038500 |

## Original absolute policy means (unchanged)

- local_nominal: WITHHELD / NOT APPLICABLE; 1 unknown utilities.
- cross_nominal: WITHHELD / NOT APPLICABLE; 1 unknown utilities.
- local_cost_gate: WITHHELD / NOT APPLICABLE; 1 unknown utilities.
- cross_cost_gate: WITHHELD / NOT APPLICABLE; 1 unknown utilities.
- do_nothing: 0.000000; 0 unknown utilities.

- This is a descriptive missingness audit of an already verified local trial, not new market data, inference, authenticated registration or execution validation.
- Shared-action cancellation is conditional on a finite common utility completion for the same action, opportunity, size, clocks, fees and execution rule. Equal intents do not establish equal real fills or make an infeasible full fill feasible.
- An unknown utility is never filled with zero. Only the paired difference of identical known actions cancels under the shared-utility assumption. Two unknown actions do not identify a difference.
- Original absolute utilities, coverage flags and strict paired means remain unchanged. A conditional relative comparison can be available while both absolute policy means remain unknown; it cannot establish profitability.
- Every opportunity and all five planned comparisons remain. Known contributions divide by the complete calendar, never by surviving observations. No missing-at-random assumption or outcome-based exclusion is used.
- The unresolved-average tipping value is an algebraic sensitivity threshold, not an estimate, imputation, confidence interval or plausible bound. The actual unresolved average must exceed it for a strictly positive paired mean, conditional on any stated cancellations.
- If unresolved comparisons remain, their sign is not established by this audit. Cancellation assumptions do not fix missing source coverage, incomplete decisions, undefined execution outcomes or the absence of a justified dependence plan.
- The fixed public cases are entirely synthetic. Supplied inputs remain unauthenticated; hashes bind replay bytes, not creation time, unseen outcomes or original source truth. No deployment or research advancement is authorized.

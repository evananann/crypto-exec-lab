# Can scaling alone repair the observed forecast errors?

**Retain OBSERVED_BENCHMARK_FAILURE and DO_NOT_DEPLOY.** This is exact loss geometry on already-inspected samples, not a new validation or fitted improvement.

**Candidate-versus-zero finding: Every positive scaling of the retained cross-venue forecast is strictly worse than zero on every observed session.**

Dates ruling out strict improvement for every nonnegative scale: 2026-12-02, 2026-12-03, 2026-12-04. All dates and comparisons are retained.

For g(alpha) = mean(|r + alpha*(a-r) - y|), convexity gives g(alpha) >= g(0) + alpha*g'(0+) for every alpha >= 0. A nonnegative right derivative rules out strict improvement anywhere on that ray on these observed points. At a tied reference error, the contribution is |a-r|, not zero.

| Date | Fixed comparison | Points | Reference MAE bps | Alternative MAE bps | Right derivative bps/unit alpha | Observed-sample finding |
|---|---|---:|---:|---:|---:|---|
| 2026-12-02 | zero to baseline | 130 | 0.982956 | 0.999015 | -0.004092964 | Local headroom exists; no weight selected |
| 2026-12-02 | zero to candidate | 130 | 0.982956 | 1.009088 | +0.000063498 | Every positive weight is strictly worse |
| 2026-12-02 | baseline to candidate | 130 | 0.999015 | 1.009088 | +0.008676079 | Every positive weight is strictly worse |
| 2026-12-03 | zero to baseline | 130 | 1.024563 | 1.120530 | +0.083890138 | Every positive weight is strictly worse |
| 2026-12-03 | zero to candidate | 130 | 1.024563 | 1.111496 | +0.073612845 | Every positive weight is strictly worse |
| 2026-12-03 | baseline to candidate | 130 | 1.120530 | 1.111496 | -0.012750868 | Local headroom exists; no weight selected |
| 2026-12-04 | zero to baseline | 130 | 3.223192 | 6.650802 | +0.389312869 | Every positive weight is strictly worse |
| 2026-12-04 | zero to candidate | 130 | 3.223192 | 6.589971 | +0.368361729 | Every positive weight is strictly worse |
| 2026-12-04 | baseline to candidate | 130 | 6.650802 | 6.589971 | -0.071370247 | Local headroom exists; no weight selected |

Zero-to-model comparisons scale the retained prediction toward zero. Baseline-to-candidate uses local + alpha*(cross-venue-local); alpha=0 is local and alpha=1 is the original candidate. The certificate concerns this fixed forecast path, not all possible uses of Binance information. No comparison is omitted or selected as a winner.

## Exact calculation and interpretation

For each point, e = reference - target and d = alternative - reference. The right-derivative contribution is sign(e)*d when e != 0 and |d| when e = 0. All components divide by the full eligible count. result.json retains exact rational losses, derivatives, signed components and the nonnegative supporting-line slack at alpha=1. Rounded display values do not decide signs.

- Retrospective deterministic loss geometry on all already-inspected December 2–4 points, motivated by observed failures. Not preregistration, a new holdout, an independent replication or a population guarantee.
- MAE(alpha) is the empirical mean of |reference + alpha*(alternative-reference) - target|. The supporting-line certificate applies to alpha >= 0 on these exact points only; it does not cover sign flips, nonlinear calibration, new features or future markets.
- Shrinking may reduce error relative to the original full-weight forecast. A scaling certificate rules out beating the reference benchmark, not every reduction in error relative to the alternative.
- A negative right derivative establishes some local observed-sample improvement, not that alpha=1 improves, a selected scale, a stable calibrator or positive expected trading value.
- Signs and certificates use bounded exact rational arithmetic on the recorded decimal strings. Display floats are rounded summaries and do not determine the certificate.
- All source dates, calendars, eligible points and both fixed controls remain. Overlapping labels are not independent trades. No pooling, parameter grid, coefficient fitting, ranking, confidence interval, p-value or multiplicity correction is performed.
- Exact arithmetic concerns retained decimal values. It does not remove measurement, timestamp, source-authentication or model uncertainty.
- The original campaign is closed at OBSERVED_BENCHMARK_FAILURE. Existing decisions, execution-validation requirements, host qualification and DO_NOT_DEPLOY remain unchanged.

A future calibration study must fit its rule using development data alone and evaluate qualified, untouched evidence. This diagnostic neither chooses that rule nor advances the failed campaign.

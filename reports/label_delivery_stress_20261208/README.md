# Does delayed feedback change the adaptive forecast result?

**Retrospective stress test; DO NOT DEPLOY.** 0/18 scenario-date cells pass the descriptive screen against all three controls. No scenario is selected.

The target horizon stays fixed at its original value. Only feedback admission changes: decision + target horizon + scenario delay. All six policies and all eligible startup points remain. These are illustrative assumptions, not measured delivery percentiles.

| Date | Label delay ms | Startup / all points | Corrected candidate MAE bps | Zero MAE | Corrected local MAE | Past-target median MAE | All controls beaten? |
|---|---:|---:|---:|---:|---:|---:|---|
| 2026-12-02 | 1 | 6 / 130 | 1.054120 | 0.982956 | 1.044181 | 1.042427 | False |
| 2026-12-02 | 50 | 6 / 130 | 1.054120 | 0.982956 | 1.044181 | 1.042427 | False |
| 2026-12-02 | 250 | 6 / 130 | 1.054120 | 0.982956 | 1.044181 | 1.042427 | False |
| 2026-12-02 | 1000 | 6 / 130 | 1.054120 | 0.982956 | 1.044181 | 1.042427 | False |
| 2026-12-02 | 5000 | 10 / 130 | 1.002795 | 0.982956 | 0.994950 | 0.981922 | False |
| 2026-12-02 | 30000 | 35 / 130 | 1.018991 | 0.982956 | 1.015742 | 1.027463 | False |
| 2026-12-03 | 1 | 6 / 130 | 1.130803 | 1.024563 | 1.138715 | 1.081152 | False |
| 2026-12-03 | 50 | 6 / 130 | 1.130803 | 1.024563 | 1.138715 | 1.081152 | False |
| 2026-12-03 | 250 | 6 / 130 | 1.130803 | 1.024563 | 1.138715 | 1.081152 | False |
| 2026-12-03 | 1000 | 6 / 130 | 1.130803 | 1.024563 | 1.138715 | 1.081152 | False |
| 2026-12-03 | 5000 | 10 / 130 | 1.086810 | 1.024563 | 1.078992 | 1.025017 | False |
| 2026-12-03 | 30000 | 35 / 130 | 1.176259 | 1.024563 | 1.184305 | 1.099233 | False |
| 2026-12-04 | 1 | 6 / 130 | 3.643481 | 3.223192 | 3.726073 | 3.310759 | False |
| 2026-12-04 | 50 | 6 / 130 | 3.643481 | 3.223192 | 3.726073 | 3.310759 | False |
| 2026-12-04 | 250 | 6 / 130 | 3.643481 | 3.223192 | 3.726073 | 3.310759 | False |
| 2026-12-04 | 1000 | 6 / 130 | 3.643481 | 3.223192 | 3.726073 | 3.310759 | False |
| 2026-12-04 | 5000 | 10 / 130 | 3.757034 | 3.223192 | 3.811867 | 3.376495 | False |
| 2026-12-04 | 30000 | 35 / 130 | 4.326901 | 3.223192 | 4.415083 | 3.367655 | False |

All 108 policy/scenario/date MAEs and exact per-decision traces are in the exported files. Equal outcomes across short delays can reflect the one-second decision grid; they do not prove those delays are operationally equivalent.

## Decision and next evidence

Keep the original campaign closed. This stress test changes no advancement or deployment gate. A future evaluation needs actual label availability receipts and a prospectively declared policy, followed by target-matched untouched observations. Do not choose a favorable delay from this report.

## Limits

- Retrospective stress test on the same inspected December 2–4 observations. No new observations, untouched holdout or independent replication.
- The six fixed delays are illustrative stress assumptions, not measured latency percentiles or a fitted delay distribution. All scenarios are retained; none is selected or promoted.
- Label availability equals original decision time + original target horizon + the scenario delay. Delays change when feedback enters calibration, never the target return horizon, forecasts, scoring calendar or zero benchmark.
- Fixed per-label delay does not represent variable, missing, out-of-order or stress-correlated delivery. Independent UTC accuracy and actual label delivery remain unauthenticated.
- Residual medians and the target-median control receive identical admitted labels. Startup points remain scored; state resets each session. More available labels need not improve forecast error.
- Eligibility remains retrospective and depends on future target availability. This replay does not establish executable online eligibility or authenticated pre-decision predictions.
- Exact rational point comparisons are not confidence intervals, population evidence, trading profit or a guarantee about untested delays. Adaptive estimation and overlapping targets remain.
- Original source publications and closed campaign verdicts are unchanged. Host qualification and target-matched execution evidence remain open; no live learning or account actions are enabled.

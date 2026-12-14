# Training-only constant controls

**Retrospective diagnostic · DO_NOT_DEPLOY**

Both constants use December 2 labels only. Mean matches squared-error fitting; median matches absolute-error fitting. All parent forecasts and December 3–4 opportunities remain. This control was added after the parent result was inspected.

Constants (bps): mean `-0.246390516079`; median `-0.016768858888`.

| Evaluation session | N | zero MAE (bps) | training_mean MAE (bps) | training_median MAE (bps) | local MAE (bps) | cross_venue MAE (bps) |
|---|---|---|---|---|---|---|
| 2026-12-03 | 130 | 1.024563347216 | 1.137108764808 | 1.031012908327 | 0.945285562507 | 0.950218775644 |
| 2026-12-04 | 130 | 3.223192046192 | 3.210628828719 | 3.222160116414 | 3.197511317024 | 3.183501106288 |
| Combined (descriptive) | 260 | 2.123877696704 | 2.173868796764 | 2.126586512371 | 2.071398439765 | 2.066859940966 |

## Exact MSE accounting, displayed rounded

MSE reduction = squared-bias contribution + centered-error contribution. This is an empirical identity, not a causal explanation.

| Session | Model | MSE reduction vs zero (bps²) | Squared-bias contribution (bps²) | Centered-error contribution (bps²) |
|---|---|---|---|---|
| 2026-12-03 | training_mean | -0.141614648597 | -0.141614648597 | 0.000000000000 |
| 2026-12-03 | training_median | -0.005787524142 | -0.005787524142 | 0.000000000000 |
| 2026-12-03 | local | 0.445274146664 | 0.009360591354 | 0.435913555310 |
| 2026-12-03 | cross_venue | 0.446642432818 | 0.009517068534 | 0.437125364284 |
| 2026-12-04 | training_mean | 0.492282965220 | 0.492282965220 | 0.000000000000 |
| 2026-12-04 | training_median | 0.037354313477 | 0.037354313477 | 0.000000000000 |
| 2026-12-04 | local | 0.672094907166 | 0.428051696638 | 0.244043210528 |
| 2026-12-04 | cross_venue | 0.693177773360 | 0.408920737877 | 0.284257035483 |

Finding: `DESCRIPTIVE_CONSTANT_CONTROL_IMPROVEMENT`. Parent failure and DO_NOT_DEPLOY remain unchanged.

- Supplemental retrospective development diagnostic added after inspecting the parent ablation. The same three short, inspected sessions are reused; this is not a new holdout, replication or preregistered comparison.
- Both constants use the 130 December 2 labels only. The mean matches an intercept-only squared-error fit; the median matches an intercept-only absolute-error fit. Both are reported on all 260 later-date opportunities, without evaluation refitting or choosing the better constant.
- Parent local and cross-venue coefficients and forecasts are reused unchanged. The target strings, complete calendars and original parent failure remain. No model correction, feature search or new policy P&L is calculated.
- MSE decomposition is an exact empirical accounting identity, not a causal attribution, a bias/variance generalization theorem or proof of predictive information. Centered-error changes can reflect empirical covariance and forecast variation on these inspected windows.
- Overlapping five-second labels on one-second grids are dependent. The 260 evaluation observations are not independent trades or two full trading days. No p-values, confidence intervals, Sharpe or population conclusion are supplied.
- Source witnesses and labels retain the parent's verification scope. Derived verification rechecks the parent and all arithmetic; original-archive CI separately verifies raw-source selection. Hashes do not authenticate exchange messages, UTC accuracy or historical delivery.
- These are offline forecasts computed after the dates were inspected. No model-ready, feature-delivery or forecast-delivery timestamps are invented. Forecast-error improvement has no direct conversion into executable profit after fees.
- The parent development screen and original closed campaign are unchanged. DO_NOT_DEPLOY remains; untouched evaluation, target execution evidence and qualified collection remain open. No advancement, account actions or new market observations are authorized.

# Are the fitted-model gains just a constant forecast?

**Answer on the inspected windows:** Both fitted models have lower MAE than
training-only mean and median forecasts on December 3 and December 4. That does
not establish Binance's incremental value: local-only also clears those controls
and retains its MAE advantage over cross-venue on December 3. The original
mixed-session result and **DO_NOT_DEPLOY** remain unchanged.

This supplemental diagnostic was added after inspecting the
[parent development ablation](RETAINED_MODEL_ABLATION.md). It supplies neither an
untouched holdout nor a new preregistered comparison.

## Controls tied to training loss

Both constants use exactly the 130 original December 2 labels:

- **Training mean:** -0.246390516079 bps; an intercept-only squared-error fit.
- **Training median:** -0.016768858888 bps; an intercept-only absolute-error fit.

For the even-sized sample, the median rule uses the midpoint of the two central
sorted labels. The constants are exported with the same exact 12-decimal
HALF_EVEN rule as the parent forecasts. Neither evaluation targets nor the better
observed constant are used to choose a control. Both controls remain everywhere.

The local and cross-venue forecasts are copied unchanged from the parent. No
coefficients are corrected or tuned. The parent target strings and all 260
later-date opportunities are preserved.

| Evaluation window | Zero MAE | Mean MAE | Median MAE | Local MAE | Cross-venue MAE |
| --- | ---: | ---: | ---: | ---: | ---: |
| December 3 | 1.024563 | 1.137109 | 1.031013 | 0.945286 | 0.950219 |
| December 4 | 3.223192 | 3.210629 | 3.222160 | 3.197511 | 3.183501 |
| Combined, descriptive | 2.123878 | 2.173869 | 2.126587 | 2.071398 | 2.066860 |

All values are basis points of absolute forecast error, rounded for readability.
The [generated report](../reports/constant_controls_20261214/README.md) and ledger
retain the full exported precision. These differences are forecast errors, not
returns available to a trading strategy.

## Exact squared-error accounting

For each model and evaluation window, define signed error as prediction minus
target, and let its empirical mean be `b`. With divisor `N` throughout:

`mean(error²) = b² + mean((error − b)²)`.

The report also reconciles the MSE reduction versus zero into a squared-bias
contribution and a centered-error contribution. Exact numerator/denominator pairs
are stored alongside rounded display values, so the identity can be checked
without relying on rounded numbers adding up.

Any fixed constant shifts signed errors without changing their centered error.
The constant controls therefore have exactly zero centered-error reduction
relative to zero. The fitted forecasts have nonzero centered-error contributions
on these windows. This is empirical accounting; it is not a causal attribution,
a generalization bias/variance theorem or proof of predictive information.

The losses also disagree on December 3: cross-venue has slightly lower MSE than
local-only while having higher MAE. The parent primary metric remains MAE; a
favorable secondary metric does not replace its failed comparison.

## Scope and decision

These are the same already-inspected 130-second windows and overlapping
five-second labels, not independent trades or full market days. No inference,
confidence interval, p-value, portfolio return or policy P&L is supplied. Offline
forecasts are not authenticated historical deliveries. No timing fields are
invented, no new market observations or account actions occur, and no advancement
is authorized.

The next empirical gates remain untouched evaluation, target-matched execution
evidence and qualified collection. A successful supplemental control comparison
cannot close those gates or reverse the original campaign verdict.

## Reproduce

```bash
uv run python -m research.bot.constant_controls verify \
  --out reports/constant_controls_20261214

uv run python -m research.bot.constant_controls write \
  --out /tmp/new-training-constant-diagnostic

uv run python -m unittest tests.test_constant_controls -v
```

Use a new output directory and the same source checkout with its retained parent
artifacts. Verification checks the parent, original inputs, constants, forecasts,
exact error identities, comparisons and rendered report. Reindexing checksums
after changing a constant, forecast, target or verdict does not make it valid.
The separate original-archive CI replay verifies raw-source selection.

The workbench's `/constant-controls.html` verifies and displays the published
diagnostic without writing a new study. Invalid evidence returns a sanitized
HTTP 409. CI separately regenerates and verifies the complete calculation.

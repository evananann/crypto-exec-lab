# Daily replication decision

**OBSERVED_BENCHMARK_FAILURE**

Exploratory fixed-recipe daily replication. Local timestamps and hashes do not prove independent preregistration or unseen data. No pooling across days; all declared slots retained.

Advance only to further research if every declared day clears both benchmark hurdles and adjusted intervals. A missing or failed day prevents a complete replication claim. Forecast accuracy does not establish tradable value.

| UTC day | Status | Finding |
|---|---|---|
| 2026-12-02 | COMPLETED | OBSERVED_BENCHMARK_FAILURE |
| 2026-12-03 | COMPLETED | OBSERVED_BENCHMARK_FAILURE |
| 2026-12-04 | COMPLETED | OBSERVED_BENCHMARK_FAILURE |

## Completed empirical finding and decision

All three declared UTC dates completed their single permitted attempt. Each
session retained 130/130 declared evaluation opportunities under the same frozen
recipe. **Every candidate session loses to the zero-return control on observed
primary MAE.** The campaign rule returns **OBSERVED_BENCHMARK_FAILURE**.

**Research action: reject advancement of this candidate under this screen.**
**Trading decision: DO NOT DEPLOY.** No profitable execution strategy, maker
application, population-level impossibility or general absence of cross-venue
information is established. The formal-conclusion authorization flag stays false.

The five-second follower-return forecasts use a one-second opportunity grid,
a fixed 100 ms leader-feature lag and the original quote-age/timing gates.
The candidate is the same fixed ridge recipe refitted on each session's declared
training partition, not identical fitted coefficients across dates. No recipe,
feature, hurdle, primary loss, opportunity calendar or interval setting was
changed after seeing outcomes. The December 1 pilot remains development evidence.
The old V1 study and its inconclusive disposition are separate and unchanged.

## Every session, without pooling

MAE is in basis points of follower return; it is not trading profit.

| UTC date | Local MAE | Candidate MAE | Zero MAE | Coverage | Verdict |
|---|---:|---:|---:|---|---|
| 2026-12-02 | 0.999015 | 1.009088 | 0.982956 | 130/130 | OBSERVED_BENCHMARK_FAILURE |
| 2026-12-03 | 1.120530 | 1.111496 | 1.024563 | 130/130 | OBSERVED_BENCHMARK_FAILURE |
| 2026-12-04 | 6.650802 | 6.589971 | 3.223192 | 130/130 | OBSERVED_BENCHMARK_FAILURE |

Three six-minute recordings are short supervised windows, not continuous
multi-day acquisition or demonstrated stability across market regimes. The 390
scored timestamps are not 390 independent trades or independent replications.
Targets overlap on the one-second grid. No daily means, intervals or labels are
pooled into a new campaign significance test.

## Paired uncertainty and interpretation

Positive MAE reduction means the candidate is better than the named control.
All intervals retain the original six-comparison family (two controls × three
sessions), 26 fixed five-second clock blocks per session, 2,000 resamples and
seed 42. Per-comparison nominal confidence is 99.1667%, yielding nominal 95%
Bonferroni family coverage only conditional on the marginal bootstrap approximation.

| UTC date | Control | Mean MAE reduction (bps) | Adjusted interval (bps) |
|---|---|---:|---|
| 2026-12-02 | baseline | -0.010073 | [-0.051406, +0.018903] |
| 2026-12-02 | zero | -0.026132 | [-0.125755, +0.078487] |
| 2026-12-03 | baseline | +0.009034 | [-0.006815, +0.025681] |
| 2026-12-03 | zero | -0.086933 | [-0.239559, +0.071191] |
| 2026-12-04 | baseline | +0.060831 | [-0.107727, +0.245990] |
| 2026-12-04 | zero | -3.366779 | [-4.724851, -1.978124] |

On December 4 the candidate slightly improves observed MAE relative to local,
but the local-comparison interval includes zero. It performs materially worse
than zero on this window: the adjusted zero-comparison interval is entirely
negative. These conditional intervals do not prove a population-level detriment
or identify its cause. Unverified stationarity and dependence assumptions, short
windows, prior research choices and uncertain clock accuracy remain limitations.
The observed benchmark failures already prevent advancement under the fixed rule.

Do not convert forecast MAE improvements into gross trading returns, subtract
commissions from MAE, or combine this campaign with the separate historical book
counterfactuals or spot-demo accounting batch into a P&L backtest. No fee tier,
queue-fill probability, capacity, capital growth or execution calibration is inferred.

## Source preservation and numeric replay

Each original capture remains available in its own public Release:

- [December 2](https://github.com/evananann/crypto-exec-lab/releases/tag/qualification-cloud-forecast-replication-20261202)
- [December 3](https://github.com/evananann/crypto-exec-lab/releases/tag/qualification-cloud-forecast-replication-20261203)
- [December 4](https://github.com/evananann/crypto-exec-lab/releases/tag/qualification-cloud-forecast-replication-20261204)

The new archive contains the complete original December 4 attempt, sealed public
messages, bracketing official instrument responses, recipe, retained outputs and
restore index. No private journals, account data, credentials or orders are included.

December 4 archive: `qualification.tar.gz`, 16,673,945 bytes, 72 members.
SHA-256: `f16485183ae27e91f3fd55e2717b947ab131e3cfc1b5be68d5b88e36fdb7e175`.

After downloading that exact asset, use a fresh output directory:

```bash
uv sync --frozen
uv run --frozen python -m research.bot.replication_replay \
  --session-day 2026-12-04 --archive /path/to/qualification.tar.gz \
  --out data/raw/reproduced-december-4
```

The selector binds an exact archive size and SHA before decompression, checks all
member hashes and the recipe, reruns original-order audits, refits on training
only, and requires the original metrics, control decisions, intervals and coverage.
The bounded archive allowance is 32 MB because this session's preserved attempt
exceeds 16 MB; the shared decompression/member bounds remain unchanged. Existing
December 2 default and December 3 commands remain supported.

`reproduction.json` records the fresh Release-download replay. This relocated
computation adds zero observations or independent replications. Separate clean
checkout verification checks Python imports and denies socket networking during
archived replay; it reports exact equality separately from its predeclared 1e-12
absolute floating-point portability tolerance. It does not loosen the frozen
study's evaluation rule. See the [portability verification contract](../../docs/PUBLIC_FORECAST_REPLAY.md).

GitHub Release upload/readback and hashes preserve bytes; they are not WORM
storage, venue authentication, independent preregistration or proof of unseen data.
The archive tag points to the original pre-acquisition freeze; use the linked
closeout application revision for the December 4 selector.

## Next evidence gates

This finite campaign is closed. Do not extend its dates or replace a failed
benchmark outcome. These observations are now inspected research history.
Any next candidate family needs separate development decisions, a new declared
protocol and untouched evaluation data. Target-matched out-of-time execution
validation and a qualified unattended acquisition host remain unestablished.
No model promotion, trading deployment or new trial is authorized by this report.

Preservation upload/readback: [Actions run 47250311655](https://github.com/evananann/crypto-exec-lab/actions/runs/47250311655).

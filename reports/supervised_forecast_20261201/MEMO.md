# Supervised cross-venue forecast pilot — December 1, 2026

**Decision: DO NOT DEPLOY. Exploratory evidence, not a formal holdout conclusion.**

Question: does a fixed lagged Binance return improve a five-second OKX forecast over local OKX information?

One public-feed capture completed its declared 360-second duration without a transport fault. Original instrument responses bracket the tape. A fixed recipe, relative training/evaluation windows and estimator source hashes were saved before collection; no capture retry, outcome-based trimming or tuning was used. The fixed ridge comparison trained on 170 eligible points and evaluated all 130/130 declared opportunities.

| Model/control | MAE (bps) | MSE (bps²) |
| --- | ---: | ---: |
| baseline | 1.17333059 | 1.94517297 |
| candidate | 1.09991592 | 1.78163377 |
| zero | 0.73565570 | 1.16445486 |

Baseline minus candidate MAE is **+0.07341467 bps of forecast loss**. The exploratory 95% fixed-clock-block interval is [+0.04636319, +0.10397889], using 26 predeclared five-second blocks and seed 42. This is a conditional comparison, not proof of a population advantage.

The zero-return forecast has lower observed MAE and MSE than either fitted model. The candidate improves an inferior baseline but fails the absolute control. **Do not advance this fitted candidate as a validated forecaster or use it to authorize trading.** No fee-adjusted P&L, execution edge or maker saving was measured.

## Reproduce

Download the ZIP from the linked GitHub Release, then use the archived inputs and fixed recipe:

```bash
uv run --frozen python -m research.bot recording-reproduce \
  --archive /path/to/supervised-public-capture-20261201.zip --out data/raw/supervised-reproduction
```

[Source archive](https://github.com/evananann/crypto-exec-lab/releases/download/supervised-forecast-20261201-v1/supervised-public-capture-20261201.zip) · [Structured decision](decision.json) · [Archive/file hashes](source-inventory.json)

## Limits

- One six-minute supervised capture; the 130-second evaluation is not a multi-day replication.
- The block interval is exploratory and assumes stationarity and adequate dependence capture; neither is independently established.
- Twenty-six five-second blocks are not a power calculation or a population guarantee.
- Observed relative MAE improvement over a weak local model does not establish absolute forecasting skill or execution value.
- Single-writer software availability is causal within the recorder; independent UTC accuracy, physical venue leadership and a qualified always-on host are not established.
- The local numeric recipe and estimator hashes were saved before collection, without independent preregistration or a formal enrollment.

This pilot is separate from the closed V1 registered study and its frozen inconclusive finding. The existing OKX cash-spot demo records were not used as perpetual forecast observations. No order was submitted.

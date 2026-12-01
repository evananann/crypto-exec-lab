# Source-bound historical quote checkpoint

These are **observed historical sampled quotes**, not synthetic data, predictions or new holdout observations. They are the exact three-file checkpoint used by the separately published September 1, 2023 native-time forecast study.

- `sampling.json`: original sampling receipt, archive identities and content hashes.
- `binance.npz`, `okx.npz`: query timestamp, native event timestamp, original line number, bid, ask and validity state. There are no credentials, account identifiers or private fills.
- The receipt must exactly match `sampling` in `reports/native_forecast_20261130/result.json`; both NPZ byte hashes and structured-array content hashes must match that receipt.

The checkpoint is a compact derived sample of the public Binance BTCUSDT perpetual bookTicker and OKX BTC-USDT-SWAP book archives identified in `research/historical/native_forecast_design_v1.json`. It is not the original raw tick stream. Run the original documented archive sampling procedure for full reconstruction. `market-example` checks this checkpoint and original published arithmetic, regenerates features and all four prediction ledgers, and never refits or acquires new data.

Original software, clocks, missing rows, frozen models and descriptive-only scope are retained. Native exchange clock alignment does not establish receive-time causality or physical venue leadership. This already-inspected date cannot become a fresh holdout by replaying it through a new interface.

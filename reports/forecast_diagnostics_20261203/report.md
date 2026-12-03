# Forecast error attribution

Post-outcome descriptive analysis. No model or campaign verdict changes.

MSE = E[y²] + E[f²] − 2E[fy]. The zero forecast has MSE E[y²]. These are **raw second moments**, not centered covariance. A positive excess means larger squared error than zero. All components are in bps²; MAE remains the original primary loss.

## 2026-12-02

Eligible: 130 / 130.

| Model | MAE (bps) | MSE (bps²) | Zero MSE | Forecast squared size | Twice alignment | Excess vs zero |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 0.999015 | 1.774603 | 1.699578 | 0.103816 | 0.028791 | 0.075024 |
| candidate | 1.009088 | 1.837137 | 1.699578 | 0.132320 | -0.005239 | 0.137559 |
| zero | 0.982956 | 1.699578 | 1.699578 | 0.000000 | 0.000000 | 0.000000 |
## 2026-12-03

Eligible: 130 / 130.

| Model | MAE (bps) | MSE (bps²) | Zero MSE | Forecast squared size | Twice alignment | Excess vs zero |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 1.120530 | 2.101889 | 2.017763 | 0.157323 | 0.073196 | 0.084126 |
| candidate | 1.111496 | 2.082909 | 2.017763 | 0.164406 | 0.099261 | 0.065146 |
| zero | 1.024563 | 2.017763 | 2.017763 | 0.000000 | 0.000000 | 0.000000 |

- Post-outcome descriptive attribution on already inspected data; no new observations or independent replication.
- The exact MSE identity does not decompose MAE, the frozen campaign's primary loss. No test or campaign verdict is changed.
- Cross-moments and directional hit rates are sample summaries, not proof of predictive skill, miscalibration or a profitable trade.
- No fitted calibration slope, optimal shrinkage, threshold search, model ranking, pooling or deployment is performed.

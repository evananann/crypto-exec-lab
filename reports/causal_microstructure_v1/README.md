# Causal L1 OFI and microprice feature adapter

**Development feature calculation only. DO_NOT_DEPLOY.**

| Retained recording | Opportunities | Local microprice | Local OFI | Leader microprice | Leader OFI |
|---|---:|---:|---:|---:|---:|
| 2026-12-02 | 130 | 130 | 130 | 130 | 130 |
| 2026-12-03 | 130 | 130 | 130 | 130 | 130 |
| 2026-12-04 | 130 | 130 | 130 | 130 | 130 |

All 390 scheduled opportunities remain. The 255,130 retained quote witnesses reuse the original recordings; they are not independent new observations. Availability is a feature contract, not a forecast or execution result.

## Timing and arithmetic

At decision t, C=(t−1 ms), L=C−1 s. Select a boundary quote strictly before L; include every admitted update in [L,C), preserving writer order at equal timestamps. Select the current quote strictly before C. Microprice and OFI have separate status and reason fields per venue.

Microprice = (ask × bid BTC size + bid × ask BTC size) / total BTC size. OFI sums signed bid/ask price-and-size transitions from the boundary predecessor through every observed window update. Momentum and imbalance remain alongside them. Prices are USDT/BTC, raw OFI is BTC, normalized OFI is dimensionless, and spread/microprice offset/momentum are bps.

## Research decision

The adapter supports a separately reviewed future feature experiment. This report measures coverage and verifies arithmetic only. No favorable feature, model or horizon is selected. The original campaign, model ablation and no-deploy decisions remain unchanged.

- Development feature arithmetic on the same three inspected 130-second calendars and 390 overlapping target opportunities. The quote witnesses are reused observations, not new independent samples or a holdout.
- One-second windows, a one-millisecond decision guard and two-second age/gap ceilings are explicit development settings. They are not qualified maker freshness limits, measured compute delays or calibrated execution latency.
- OFI describes changes in the observed normalized L1 quote stream. It is not aggressor trade flow, cancellation volume, L2/L5/L10 imbalance, VPIN or an estimate of exact queue position. Undetected feed omissions remain possible; an observed gap is not proof of missing exchange messages.
- A boundary predecessor and every observed update in [L,C) enter OFI. Normalized OFI uses the update-weighted mean side depth, including the anchor; it is not time-weighted or a probability. Microprice is an L1 size-weighted proxy, not a fitted fair-value estimate.
- BTC quantities are supplied by the existing contemporaneous instrument-metadata normalization. The reusable adapter requires an explicit unit declaration and cannot authenticate that declaration or convert unknown contract quantities itself.
- Snapshot and window availability are separate for each venue. Unknown units, stale or zero depth, missing boundary history, connection changes and observed update gaps remain explicit. No opportunity or unavailable feature is silently dropped, zero-filled, clipped or forward-filled through an invalid window.
- Compressed shared quote tapes retain every normalized position between the first required boundary predecessor and the final strict cutoff. Derived verification checks their internal arithmetic and witnesses. The separate original-archive replay is required to prove raw-line membership, selection and completeness relative to those source archives.
- Source availability means recorded writer admission after callback receipt. Actual feature computation and forecast delivery were not recorded; both remain null. Clock authentication, physical one-way latency and live model-input readiness are not established.
- No target or forecast enters the adapter. No model is fitted or selected, no execution utility or profitability is estimated, no statistical inference or account action occurs, and no original study or no-deploy verdict is replaced.

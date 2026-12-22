# OFI and microprice development forecast ablation

**NO_CONSISTENT_DEVELOPMENT_FEATURE_GAIN / DO_NOT_DEPLOY**

Fit on December 2 only; retain every December 3–4 opportunity. Inspected development data, not a holdout. Positive paired reduction means lower forecast error, not trading profit.

0/9 new models improve their original family baseline in both sessions; 0/9 clear the complete descriptive screen. These counts do not select a model or establish statistical significance.

| Model/control | Dec 3 MAE (bps) | Dec 4 MAE (bps) | Pooled MAE (bps) |
|---|---:|---:|---:|
| zero | 1.024563347216 | 3.223192046192 | 2.123877696704 |
| training_mean | 1.137108764808 | 3.210628828719 | 2.173868796764 |
| training_median | 1.031012908327 | 3.222160116414 | 2.126586512371 |
| cross_base | 0.950218775644 | 3.183501106288 | 2.066859940966 |
| cross_full_both | 0.961841704315 | 3.181872266649 | 2.071856985482 |
| cross_full_microprice | 0.950218897662 | 3.183501165747 | 2.066860031704 |
| cross_full_ofi | 0.961841643842 | 3.181872380447 | 2.071857012144 |
| cross_local_both | 0.952362816862 | 3.198933847081 | 2.075648331971 |
| cross_local_microprice | 0.950218775277 | 3.183501110466 | 2.066859942871 |
| cross_local_ofi | 0.952362817900 | 3.198933845483 | 2.075648331691 |
| local_base | 0.945285562507 | 3.197511317024 | 2.071398439765 |
| local_both | 0.945643181806 | 3.202211533959 | 2.073927357882 |
| local_microprice | 0.945285562083 | 3.197511320519 | 2.071398441301 |
| local_ofi | 0.945643182436 | 3.202211532624 | 2.073927357530 |

## Fixed paired feature comparisons

| Contrast | Dec 3 MAE reduction | Dec 4 MAE reduction | Pooled reduction |
|---|---:|---:|---:|
| leader_momentum_base | -0.004933213137 | 0.014010210736 | 0.004538498800 |
| leader_momentum_ofi | -0.006719635464 | 0.003277687141 | -0.001720974162 |
| local_gain_ofi | -0.000357619928 | -0.004700215600 | -0.002528917764 |
| local_gain_in_cross_ofi | -0.002144042256 | -0.015432739195 | -0.008788390726 |
| new_leader_gain_ofi | -0.009478825942 | 0.017061465036 | 0.003791319547 |
| full_cross_gain_ofi | -0.011622868198 | 0.001628725841 | -0.004997071179 |
| full_leader_gain_ofi | -0.016198461406 | 0.020339152177 | 0.002070345385 |
| leader_momentum_microprice | -0.004933213195 | 0.014010210053 | 0.004538498429 |
| local_gain_microprice | 0.000000000425 | -0.000000003495 | -0.000000001535 |
| local_gain_in_cross_microprice | 0.000000000367 | -0.000000004178 | -0.000000001906 |
| new_leader_gain_microprice | -0.000000122385 | -0.000000055281 | -0.000000088833 |
| full_cross_gain_microprice | -0.000000122018 | -0.000000059459 | -0.000000090739 |
| full_leader_gain_microprice | -0.004933335579 | 0.014010154772 | 0.004538409596 |
| leader_momentum_both | -0.006719635056 | 0.003277686879 | -0.001720974089 |
| local_gain_both | -0.000357619298 | -0.004700216936 | -0.002528918117 |
| local_gain_in_cross_both | -0.002144041218 | -0.015432740793 | -0.008788391005 |
| new_leader_gain_both | -0.009478887453 | 0.017061580432 | 0.003791346489 |
| full_cross_gain_both | -0.011622928671 | 0.001628839639 | -0.004997044516 |
| full_leader_gain_both | -0.016198522509 | 0.020339267311 | 0.002070372401 |

## Separate descriptive screens

| New model | Improves original family in both sessions | Beats all constants in both | Beats matched local in both | Full descriptive screen |
|---|---|---|---|---|
| cross_full_both | False | True | False | False |
| cross_full_microprice | False | True | False | False |
| cross_full_ofi | False | True | False | False |
| cross_local_both | False | True | False | False |
| cross_local_microprice | False | True | False | False |
| cross_local_ofi | False | True | False | False |
| local_both | False | True | Not applicable | False |
| local_microprice | False | True | Not applicable | False |
| local_ofi | False | True | Not applicable | False |

## Research decision

Retain all models, controls and session results. The intermediate cross models isolate local feature changes; new_leader_gain isolates the additional Binance feature bundle. Full-cross-versus-original comparisons combine both venues. No feature or model is selected for advancement.

A cleared descriptive screen is not population evidence or deployment permission. Any next candidate needs a separately frozen fresh evaluation and realistic target execution. All MSE results and all 33 model/constant contrasts remain in result.json.

- Retrospective development on three already-inspected 130-second recordings. The recipe was saved locally before this calculation after parent outcomes and feature coverage were inspected; it is not independent preregistration, untouched evaluation or replication.
- Eleven fixed ridge models use the identical 130 December 2 targets, ridge=1, unpenalized intercept and physical feature scales. No parameter, horizon, scale, feature bundle or winning model is selected. Adding columns changes capacity and penalty geometry even at the same ridge parameter.
- OFI uses the dimensionless observed quote-flow/depth ratio; microprice uses offset from midpoint in bps divided by ten. Absolute BTC price levels and raw BTC OFI are not model inputs. These transformations are fixed, not fitted or normalized on evaluation data.
- Microprice offset is algebraically half the relative spread times L1 imbalance before export rounding. It is a spread/imbalance interaction proxy, not an independent measurement or proof of new information. Any improvement can reflect this interaction and regularization geometry.
- Intermediate cross models add only local OFI/microprice while keeping original Binance momentum. Full cross models additionally add the corresponding Binance features. Full-versus-original cross gains combine both venues; the full-versus-intermediate contrast isolates the added Binance feature bundle within this recipe.
- All 260 December 3–4 targets, both evaluation sessions, eleven models, three constants, nineteen feature contrasts and thirty-three model/constant contrasts remain. Any missing input blocks the full benchmark; there is no pairwise deletion, zero imputation, clipping or favorable-session selection.
- Primary MAE and secondary MSE use exact errors on twelve-decimal exported forecasts. Positive reduction means lower error. Every per-session comparison remains; pooled improvements and favorable secondary metrics cannot override a failed primary session screen.
- The 130 unique training targets are reused across eleven fits. The 260 overlapping five-second evaluation targets on one-second grids yield 3640 stored forecast values including controls, not independent trades or replications. No p-values, confidence intervals, effective sample size, Sharpe or population conclusion is supplied.
- Original source-feature and target packages are verified before calculation. The separate offline original-archive CI replay checks raw-source membership and selection. Hashes and declared date order do not authenticate venue truth, cross-session UTC chronology or historical model/feature/forecast delivery.
- Forecast accuracy is not execution utility, maker savings or profitability. No new market observation or account action occurs; original studies and verdicts remain unchanged. Fresh qualified evaluation, target-instrument execution and justified inference are required before advancement or deployment.

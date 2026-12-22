# Training-only feature standardization

**NO_CONSISTENT_STANDARDIZATION_GAIN / DO_NOT_DEPLOY**

Development follow-up after the fixed-scale failure. Same December 2 training and December 3–4 evaluation rows; no fresh holdout. 0/11 standardized models improve their same-feature fixed counterparts in both sessions; 0/9 enriched models clear the complete descriptive feature screen. No winner is selected.

## All models and controls

Lower MAE is better; all values below are bps of forecast error, not returns.

| Model/control | Dec 3 MAE | Dec 4 MAE | Pooled MAE |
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
| standardized_cross_base | 0.964537213601 | 3.158493760918 | 2.061515487259 |
| standardized_cross_full_both | 0.997245620916 | 3.304418027104 | 2.150831824010 |
| standardized_cross_full_microprice | 0.971397200041 | 3.161615500746 | 2.066506350394 |
| standardized_cross_full_ofi | 0.997209374637 | 3.303382815121 | 2.150296094879 |
| standardized_cross_local_both | 0.984948370654 | 3.223470742708 | 2.104209556681 |
| standardized_cross_local_microprice | 0.964468186899 | 3.162223129666 | 2.063345658283 |
| standardized_cross_local_ofi | 0.985324393119 | 3.219253461710 | 2.102288927414 |
| standardized_local_base | 0.956844141978 | 3.171392211683 | 2.064118176831 |
| standardized_local_both | 0.975966407220 | 3.232763434555 | 2.104364920888 |
| standardized_local_microprice | 0.956716646134 | 3.174429204987 | 2.065572925561 |
| standardized_local_ofi | 0.976511505932 | 3.229450520945 | 2.102981013439 |

## Same-feature effect of standardization

Positive reduction means lower error after standardization.

| Fixed counterpart | Dec 3 reduction | Dec 4 reduction | Pooled reduction |
|---|---:|---:|---:|
| cross_base | -0.014318437957 | 0.025007345370 | 0.005344453706 |
| cross_full_both | -0.035403916602 | -0.122545760455 | -0.078974838528 |
| cross_full_microprice | -0.021178302379 | 0.021885665000 | 0.000353681310 |
| cross_full_ofi | -0.035367730796 | -0.121510434674 | -0.078439082735 |
| cross_local_both | -0.032585553793 | -0.024536895627 | -0.028561224710 |
| cross_local_microprice | -0.014249411622 | 0.021277980799 | 0.003514284589 |
| cross_local_ofi | -0.032961575219 | -0.020319616227 | -0.026640595723 |
| local_base | -0.011558579471 | 0.026119105340 | 0.007280262935 |
| local_both | -0.030323225414 | -0.030551900596 | -0.030437563005 |
| local_microprice | -0.011431084052 | 0.023082115532 | 0.005825515740 |
| local_ofi | -0.030868323496 | -0.027238988322 | -0.029053655909 |

## Training-only scaler

The intercept stays unscaled. Standard deviations are display approximations; fitting uses exact means/variances and equivalent raw-coordinate penalties.

| Feature in original physical coordinates | Training mean | Training standard deviation | Constant? |
|---|---:|---:|---|
| local_momentum | -0.005004896154 | 6.62042229E-2 | False |
| local_imbalance | -0.113907238462 | 5.80491798E-1 | False |
| local_ofi | -0.142738084615 | 2.87856939E+0 | False |
| local_microprice | -0.000095535385 | 4.86829949E-4 | False |
| leader_momentum | -0.004849973846 | 5.96583757E-2 | False |
| leader_ofi | -0.233741753846 | 9.62495542E+0 | False |
| leader_microprice | -0.000069948462 | 5.49572004E-4 | False |

## Separate standardized-model screens

All entries below require both evaluation sessions; a pooled gain cannot override a failure.

| Model | Scaling vs same fixed | Features vs standardized family | Vs fixed original family | Vs matched standardized local | Vs constants | Joint feature screen |
|---|---|---|---|---|---|---|
| standardized_cross_base | False | Not applicable | False | False | True | Not applicable |
| standardized_cross_full_both | False | False | False | False | False | False |
| standardized_cross_full_microprice | False | False | False | False | True | False |
| standardized_cross_full_ofi | False | False | False | False | False | False |
| standardized_cross_local_both | False | False | False | False | False | False |
| standardized_cross_local_microprice | False | False | False | False | True | False |
| standardized_cross_local_ofi | False | False | False | False | False | False |
| standardized_local_base | False | Not applicable | False | Not applicable | True | Not applicable |
| standardized_local_both | False | False | False | Not applicable | False | False |
| standardized_local_microprice | False | False | False | Not applicable | True | False |
| standardized_local_ofi | False | False | False | Not applicable | False | False |

## Research decision

Retain both scaling regimes, every feature bundle and every session. All 58 feature/scaling contrasts, all 66 model/constant contrasts and secondary MSE are in result.json. Scaling gains do not establish feature information value; gains against a standardized baseline do not automatically beat the fixed original. The prior fixed-scale finding remains unchanged.

No model or normalization is promoted. This report can guide a separately frozen fresh evaluation; it does not supply qualified inference, executable P&L or deployment permission.

- Development follow-up introduced after inspecting the fixed-scale feature failure. This recipe was saved locally before standardized calculations, not independently registered. The same three inspected 130-second recordings remain; there is no new holdout or independent replication.
- Means and population variances (ddof=0) use the 130 December 2 feature rows only, once per shared non-intercept feature. The intercept is unscaled/unpenalized and targets retain bps units. Neither evaluation features nor labels can refit the scaler or coefficients.
- Authoritative fitting uses exact rational centered normal equations with diagonal penalty equal to training variance. This is algebraically the same sum-of-squared-errors plus ridge=1 objective on z-scores. Equivalent coefficients are exported in the original fixed physical coordinates, avoiding rounded irrational square roots; displayed standard deviations are not fitting inputs.
- A training-constant feature has zero raw slope, even if it varies in evaluation. This training-only rule is not imputation: missing, invalid, duplicate, shifted or unavailable source rows still block the entire common-calendar benchmark. No epsilon, winsorization, clipping, scale search or evaluation adaptation is introduced.
- All eleven fixed-scale models and their forecasts, metrics, controls and prior failure remain unchanged. Eleven standardized counterparts use the same features, targets, ridge parameter and calendars. Standardized baselines and bridge models separate rescaling existing inputs, local feature additions and additional Binance features.
- Standardization changes regularization geometry by design; it does not guarantee equal effective capacity across feature sets. Correlated or duplicate standardized columns can also change shrinkage. Microprice offset is a spread/imbalance interaction, not an independent measurement or proof of new information.
- Primary MAE, secondary MSE, both evaluation sessions, all 58 feature/scaling contrasts and all 66 model/constant contrasts remain. Same-feature scaling gains, gains versus standardized family baselines, gains versus fixed original baselines and matched-local gains are distinct. Pooled or secondary-metric gains cannot override a failed primary session screen.
- The 130 unique training targets are reused across 22 fits. The 260 overlapping five-second evaluation targets yield 6500 forecast values including three shared constants, not independent trades or replications. No p-values, confidence intervals, effective sample size, Sharpe or population conclusion is supplied.
- The parent study and source packages are reverified; a separate offline original-archive CI pipeline reconstructs the parent inputs and both studies. Hashes support replay consistency, not venue truth, complete selection history, authenticated UTC chronology or historical model/feature/forecast delivery.
- No model, feature or winning normalization is selected. Forecast accuracy is not execution utility, maker savings or profitability. No new market observation, account action, research advancement or deployment is authorized; qualified fresh evaluation and target execution remain required.

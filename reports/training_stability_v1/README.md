# Training stability of the retained incremental forecast gain

**POOLED_GAIN_RETAINED_UNDER_FIXED_DELETIONS / DO_NOT_DEPLOY**

Does the retained model's small pooled incremental forecast gain depend on a particular contiguous training slice?

The full reference reproduces the original weights, predictions and metrics exactly. Among five fixed training deletions, 0/5 have nonpositive pooled gain; range: 0.004426615727 to 0.006088597530 bps of MAE reduction. This is forecast accuracy, not a trading return.

| Fit | Training rows | Dec 3 gain vs local (bps) | Dec 4 gain vs local (bps) | Pooled gain (bps) | Leader coefficient | Per-session screen cleared? |
|---|---:|---:|---:|---:|---:|---|
| full | 130 | -0.004933213137 | 0.014010210736 | 0.004538498800 | -0.794910343672 | False |
| omit_000_025 | 104 | -0.004258812827 | 0.013112044281 | 0.004426615727 | -0.750410947149 | False |
| omit_026_051 | 104 | -0.003774509806 | 0.014578420073 | 0.005401955133 | -0.740751352471 | False |
| omit_052_077 | 104 | -0.003328962181 | 0.012623656400 | 0.004647347109 | -0.670866757751 | False |
| omit_078_103 | 104 | -0.001989782637 | 0.012419170498 | 0.005214693931 | -0.438242527433 | False |
| omit_104_129 | 104 | -0.003290616803 | 0.015467811863 | 0.006088597530 | -0.814678169192 | False |

## Research decision

Retain every diagnosis and the original failed per-session screen. No omission becomes a selected model or a replacement evaluation. A separate predeclared candidate and qualified fresh evaluation are needed for advancement.

There are 130 unique training rows and 260 unique evaluation rows. The 650 training memberships and 1,560 scored rows reuse those data. No significance, confidence interval, effective sample size or independent replication is inferred.

- Retrospective development diagnosis on three already-inspected 130-second recordings. No new market observation, untouched evaluation, independent replication, authenticated chronology or forecast delivery is established.
- The recipe was recorded locally before this diagnostic calculation, after the parent findings and dates were already inspected. This is not independent preregistration or a new holdout. All six paired fits and both evaluation sessions remain.
- Five fixed contiguous 26-observation training deletions leave 104 rows each. Overlapping five-second labels, adjacent features and repeated evaluation remain dependent. These deletions do not purge complete market events, create five independent training samples or define a jackknife standard error.
- Both local and augmented models are refitted on the same retained rows with the original exact ridge=1 recipe, scaling and unpenalized intercept. Reduced sample size and removed observations can both change coefficients. The zero control is unchanged; no omission, parameter, date or replacement model is selected.
- Every fit uses the same complete December 3–4 evaluation calendar: 260 unique overlapping targets, repeated six times in 1,560 prediction rows. Training uses 130 unique targets, reused in 650 row memberships. None of these counts is effective sample size or evidence of independent replication.
- Pooled and date-specific MAE comparisons measure forecast error, not execution return or profitability. A stable pooled sign would not reverse the parent's failed per-session MAE screen, qualify inferential assumptions or establish an executable edge.
- Verification rechecks derived source packages and recomputes every fit, prediction and metric. Original archive selection and raw-line membership use the separate archive replay. Local hashes do not authenticate venues, source clocks, registration or complete selection history.

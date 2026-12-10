# Synthetic frozen-model decision workflow

**Invented method demonstration only. No authenticated chronology, market finding or deployment authorization.**

Training points: 128. Two fixed ridge models, one common training target and fixed physical feature scales.

Model `3aecbfcfccd3d77d176863df90c820b32eb6864f48f83659326a55626477bb67`

Origin `f703c9600328d03ef94c3c93af16f63e405124f83a7a9a0bede4f98e19e29ac9`

Decision journal `bc600d8ef8dcfc1008ae7ba92b67f0961595562e4a9bf8407ff4e994253423b0`

The verified model is admitted before evaluation features. Both score cases retain the same model, forecasts and policy actions. Later missing measurements do not refit a model or select a policy.

| Model | Normalized feature | Exact coefficient (bps) |
|---|---|---:|
| baseline | intercept | 0 |
| baseline | local_momentum_bps / 10 | 256/129 |
| baseline | local_imbalance | 16/33 |
| candidate | intercept | 0 |
| candidate | local_momentum_bps / 10 | 256/129 |
| candidate | local_imbalance | 16/33 |
| candidate | leader_momentum_bps / 10 | 1792/129 |

- [Complete synthetic measurements](complete/README.md)
- [Missing synthetic measurement](missing/README.md)

- Offline model derivation only. Fixed ridge=1, fixed physical feature scales and both model classes are declared in code; there is no hyperparameter search or policy selection.
- Training, feature and label-availability times are declarations on the same local writer clock, not authenticated timestamps. Hashes do not prove creation time, unseen data, training-source completeness or real model delivery.
- Fitting admits only training rows whose targets and labels precede the declared training cutoff. Prediction requires an embargo and declared model/feature availability before each decision. Evaluation features contain no evaluation targets; later labels enter only through the separate scorer.
- The model artifact carries raw private training rows. Origin bundles also carry raw evaluation features and the full decision journal. Keep supplied-data artifacts outside the checkout and preserve original model/origin IDs independently.
- Exact rational fitting and 12-decimal exported predictions provide deterministic replay, not model calibration, predictive skill, measured compute latency or a guarantee about arbitrary datasets.
- Feature names and declared times do not authenticate feature extraction, exchange identity, as-of source selection or target construction. A qualified source adapter and independently witnessed per-event recording remain required.
- Both policies share training targets and local features; only the candidate adds leader momentum. Original policy execution assumptions, unknown outcomes, full-calendar comparisons and all five controls/contrasts remain unchanged.
- Synthetic results are method checks only. No inference, new market observations, authenticated enrollment, target-matched execution validation, research advancement or deployment is authorized.

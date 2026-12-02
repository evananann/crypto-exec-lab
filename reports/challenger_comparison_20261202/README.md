# Four retained forecast challengers: controlled comparison

**Decision: INCONCLUSIVE_EVIDENCE. No candidate advances.**

This is a retrospective software demonstration using the already-inspected
September 1, 2023 checkpoint. It is not a new holdout or a new empirical sample.
All four original variants use the same 28,800 timestamps, target labels and
baseline. There are 28,614 eligible observations and 186 excluded rows per
variant. The common observation set is not multiplied by the number of models.

MAE was fixed as the primary loss. On the observed subset, all four candidates
worsen MAE versus both local and zero forecasts. The original secondary MSE
values remain visible in [result.json](result.json); they do not replace the
primary metric. Incomplete coverage prevents a complete-calendar conclusion.
No intervals were requested: the original descriptive-only scope is preserved.

| Candidate lag (ms) | Candidate MAE (bps) | Local MAE (bps) | Zero MAE (bps) | Verdict |
|---|---|---|---|---|
| 0 | 1.129551 | 1.122003 | 1.114178 | INCONCLUSIVE_INCOMPLETE_COVERAGE |
| 100 | 1.131021 | 1.122003 | 1.114178 | INCONCLUSIVE_INCOMPLETE_COVERAGE |
| 500 | 1.128878 | 1.122003 | 1.114178 | INCONCLUSIVE_INCOMPLETE_COVERAGE |
| 1000 | 1.129702 | 1.122003 | 1.114178 | INCONCLUSIVE_INCOMPLETE_COVERAGE |

The family declares eight control comparisons. That is a frozen comparison budget,
not a claim that eight significance tests were performed. Requested intervals in
new supported studies would use the entire family for multiplicity adjustment.
These historical inputs retain their original no-inference scope.

## Reproduce

```bash
uv run --frozen python -m research.bot.challengers native-example \
  --out data/raw/challenger-native-demo
```

The command regenerates all original ledgers from the packaged checkpoint and
frozen models, checks the original scores with the original numerical tolerance,
freezes every challenger, checks shared opportunities and produces one combined
report. No network, private data, fitting or broker credentials are required.
The generated bundle can also be uploaded to the workbench. Source/method hashes
are in [provenance.json](provenance.json).

See the [challenger-study guide](../../docs/CHALLENGER_STUDIES.md) for the exact
bundle, matching requirements, integrity gates, interval assumptions and limits.
No winner, new market observation, execution profit, formal population conclusion
or deployment is claimed. The December forecast campaign remains separate.

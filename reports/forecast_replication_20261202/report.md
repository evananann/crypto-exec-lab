# Daily replication decision

**INCONCLUSIVE_INCOMPLETE_REPLICATION**

Exploratory fixed-recipe daily replication. Local timestamps and hashes do not prove independent preregistration or unseen data. No pooling across days; all declared slots retained.

Advance only to further research if every declared day clears both benchmark hurdles and adjusted intervals. A missing or failed day prevents a complete replication claim. Forecast accuracy does not establish tradable value.

| UTC day | Status | Finding |
|---|---|---|
| 2026-12-02 | COMPLETED | OBSERVED_BENCHMARK_FAILURE |
| 2026-12-03 | PENDING | Not available |
| 2026-12-04 | PENDING | Not available |

## First session and remaining evidence

The December 2 session returned **OBSERVED_BENCHMARK_FAILURE**. This is one new window, not a completed multi-day conclusion. Primary forecast loss is not trading P&L.

| Forecast | MAE (bps) | MSE (bps²) |
|---|---:|---:|
| baseline | 0.999015 | 1.774603 |
| candidate | 1.009088 | 1.837137 |
| zero | 0.982956 | 1.699578 |

Both adjusted confidence intervals include zero; this observed benchmark failure is not evidence of a population-level detriment.

See [first-session.json](first-session.json) for both paired loss differences, adjusted uncertainty, coverage and the unchanged underlying evaluation.

The frozen [December 2–4 protocol](../../research/bot/examples/replication-20261202.json) was pushed in commit c331afd before this first capture started. December 1 remains inspected development evidence and is not counted.

The remaining dates are pending. **No scheduler or always-on host has been installed.** The GitHub runner could retrieve OKX metadata but not the required official Binance metadata; [the public capability receipt](source-capability.json) documents that operational blocker.

## Original public observations

[Release archive](https://github.com/evananann/crypto-exec-lab/releases/tag/qualification-cloud-forecast-replication-20261202) contains the original spool, bracketing metadata, frozen plan, model and ledger outputs, and restore index. [archive.json](archive.json) pins the asset SHA256; [archive-members.json](archive-members.json) pins each member. The existing public-rehearsal transport name does not imply host or scientific qualification.

The archive restore index maps each flat archive member back to its repository-relative original path. Restore into a separate workspace and retain every member. For a relocated retrospective replay, rerun recording-audit, recording-plan with the saved recipe, then prepare_market with family_size=6 and run the benchmark evaluator; do not count that replay as new observations. Original absolute-path contracts verify in their original workspace.

## Verified reproduction

The asset was downloaded from the public Release, all 72 members were verified,
and a relocated replay refitted both models from training data only. Primary
losses, both benchmark intervals, coverage and verdict matched exactly. See
[reproduction.json](reproduction.json) and the
[successful preservation/readback job](https://github.com/evananann/crypto-exec-lab/actions/runs/46860190441).
This replay contributes zero new observations or independent sessions.

```bash
uv run --frozen python -m research.bot.replication_replay \
  --archive /path/to/qualification.tar.gz --out data/raw/replayed-december-2
```

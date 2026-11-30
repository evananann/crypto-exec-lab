"""Render the fixed price-study output without changing its models or estimates."""

import argparse
import json
from pathlib import Path

from research.autolab.native_forecast import verify_published
from research.autolab.native_grid import DESIGN, DESIGN_COMMIT
from research.autolab.qualification import digest
from research.autolab.reversal_depth import save


def publish(folder):
    verify_published(folder)
    result = json.loads((folder / "result.json").read_bytes())
    (folder / "design.json").write_bytes(DESIGN.read_bytes())
    manifest = {
        "design_precommit": DESIGN_COMMIT,
        "replay_and_estimator_precommit": "5db8bcf",
        "arithmetic_audit_precommit": "2b0e0a87e86478f975934da69b7954fb8a30d325",
        "scope": "Original single-day archives; transformed complete calendar grid; native clocks only.",
        "implementation_sha256": {
            str(p): digest(p)
            for p in (
                Path("research/autolab/native_grid.py"),
                Path("research/autolab/native_forecast.py"),
            )
        },
        "source_inspection_reports": "reports/run_review_20261130/",
        "original_sources_replayed_this_publication": True,
        "daily_check_replays_originals": False,
        "historical_quantity_units_verified": False,
        "execution_value_computed": False,
        "registered_study_eligible": False,
        "deployment_authorized": False,
    }
    save(folder / "manifest.json", manifest)
    rows = []
    if result["status"] == "DESCRIPTIVE_ONLY":
        scores = result["phases"]["evaluation"]
        ordered = [
            "local",
            *[
                f"local_plus_binance_lag_{lag}"
                for lag in json.loads(DESIGN.read_bytes())["binance_information_lags_ms"]
            ],
            "zero",
            "training_mean",
        ]
        for name in ordered:
            metric = scores["metrics"][name]
            improvement = scores["paired_mae_improvement_bps"].get(name)
            rows.append(
                f"| {name} | {metric['mae_bps']:.6f} | {metric['mse_bps_squared']:.6f} | "
                f"{metric['mse_skill_vs_zero']:.6f} | {'—' if improvement is None else f'{improvement:+.6f}'} |"
            )
        differences = scores["paired_mae_improvement_bps"]
        mse_differences = {
            n: scores["metrics"]["local"]["mse_bps_squared"]
            - scores["metrics"][n]["mse_bps_squared"]
            for n in ordered
            if n in differences
        }
        mae_direction = (
            "All four declared Binance variants worsen MAE relative to the local model."
            if all(v < 0 for v in differences.values())
            else "MAE differences are reported for every declared lag without selecting a winner."
        )
        mse_direction = (
            "All four slightly improve MSE relative to the local model."
            if all(v > 0 for v in mse_differences.values())
            else "MSE differences vary across the declared lag cases."
        )
        local_mae = scores["metrics"]["local"]["mae_bps"]
        zero_mae = scores["metrics"]["zero"]["mae_bps"]
        finding = (
            f"**{mae_direction} {mse_direction}** "
            f"The local model's MAE is {local_mae:.6f} bps versus {zero_mae:.6f} bps for zero return. "
            "The evidence is metric-dependent and does not establish a robust forecast improvement. "
            "Positive paired MAE difference means lower candidate forecast loss. "
            "Any observed gain is conditional on this date, common support and unverified native-clock alignment; "
            "it does not establish execution value or a population advantage. "
            "**Research decision: do not advance this model as a validated improvement; "
            "require a separately declared cross-date replication before reconsideration.**"
        )
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        differences = scores["paired_mae_improvement_bps"]
        fig, axes = plt.subplots(1, 2, figsize=(9, 3.7))
        names = [n for n in ordered if n in differences]
        for ax, values, label in zip(
            axes,
            (differences, mse_differences),
            ("MAE improvement (bps)", "MSE improvement (bps²)"),
        ):
            vals = [values[n] for n in names]
            ax.bar(
                [n.rsplit("_", 1)[-1] for n in names],
                vals,
                color=["#206b9e" if v >= 0 else "#b44848" for v in vals],
            )
            ax.axhline(0, color="#333333", linewidth=0.8)
            ax.set(
                xlabel="Binance information lag (ms)",
                ylabel=label,
                title="Baseline loss − candidate loss",
            )
        fig.suptitle("One-day chronological price forecast comparison", fontsize=11)
        fig.text(
            0.5,
            0.01,
            "Descriptive only · native clocks · no execution or significance claim",
            ha="center",
            fontsize=8,
        )
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        fig.savefig(folder / "comparison.svg", metadata={"Date": None})
        plt.close(fig)
        visual = "\n![All declared lag cases](comparison.svg)\n"
    else:
        finding = (
            "Minimum common-support counts were not met. No model was fitted and no forecast "
            "advantage was estimated. The invalid/missing intervals remain in the complete grid; "
            "the reconstruction rule and minimum counts have not been relaxed."
        )
        visual = ""
    counts = "\n".join(
        f"- {n}: {count:,} eligible calendar points"
        for n, count in (
            (n, result["eligible_counts"][n]) for n in ("train", "validation", "evaluation")
        )
    )
    rejection = "\n".join(f"| {n} | {count:,} |" for n, count in result["rejection_counts"].items())
    text = f"""# Native-clock price forecast ablation — November 30, 2026

**Status: {result["status"]}. Trading decision: DO NOT DEPLOY.**

## Question and result

Does lagged Binance price information improve a five-second OKX mid-return forecast
relative to OKX information alone? {finding}

This independent retrospective study uses September 1, 2023 originals. The protocol
was committed at `{DESIGN_COMMIT}`. Replay/estimator plus synthetic tests were
committed at `5db8bcf` before raw sampling, and the numerical arithmetic audit at
`2b0e0a87e86478f975934da69b7954fb8a30d325` before model evaluation. These freezes prevent
within-experiment changes; they do not make this an independently registered or
prospective holdout. The date was selected for available matching original archives.

{counts}

| Model/control | MAE (bps) | MSE (bps²) | MSE skill vs zero | Paired MAE improvement vs local (bps) |
| --- | ---: | ---: | ---: | ---: |
{chr(10).join(rows) if rows else "| No models estimated | — | — | — | — |"}
{visual}
Train: 00–12 UTC; diagnostic validation: 12–16 UTC; evaluation: 16–24 UTC.
All models share one eligibility mask across all lag cases. Ridge λ=1 and training-only
normalization are fixed. Lookbacks stay inside each split; labels plus a five-second
embargo end strictly before the split boundary. Validation never selects or refits.
`result.json` includes every phase and descriptive evaluation-hour loss table.

## Opportunity accounting

All 86,400 one-second calendar points are retained in `features.npz`, including
ineligible points and rejection masks. Counts below overlap; they are not additive.
Zero placeholders on ineligible rows are storage values, never observed zero returns.

| Reason | Calendar points |
| --- | ---: |
{rejection}

## What is and is not measured

- Binance `event_time` and OKX `ts` are publisher clocks, not measured receive times.
  Lag cases are information shifts, not calibrated wire latency or clock corrections.
- Quotes are strictly earlier than each query, at most 500 ms old. Same-ms updates
  cannot leak into that query; missing endpoints never extend beyond recorded data.
- OKX native sizes are used only for zero/nonzero book updates. Historical contract
  conversion remains unverified. Crossed, empty or over-400-side states stay invalid
  until a valid snapshot; no truncation, record sorting or repair occurs.
- Complete-case support includes future target availability. It is retrospective
  and cannot serve as a deployable admission rule. Gaps and absent sequence IDs mean
  full feed completeness remains unverified.
- One day and overlapping labels do not support independent-observation inference,
  p-values, confidence intervals, annualized Sharpe or a general alpha claim.
- No orders, fills, commissions, funding, cash P&L, maker savings or execution edge
  are estimated. This does not change the original registered conclusion or qualify
  the prospective matched-policy execution study.

## Reproduce and inspect

`design.json`, `manifest.json` and `result.json` bind the protocol, source archives,
full native-member scans, replay implementation and derived features. The source
inspections and official download receipts remain in
[the source review](../run_review_20261130/README.md).

Offline arithmetic audit (no download, refitting or new market observations):

```bash
uv run --frozen python -m research.autolab.native_forecast --verify \\
  --out reports/native_forecast_20261130
```

A fresh raw reconstruction requires both exact original archives, approximately
456 MB compressed / 3.55 GB member bytes, in a local source directory. Use new output
directories; the commands refuse overwrite. Archive hashes, complete member hashes,
counts and container integrity are checked against the fixed source inspections.

```bash
uv run --frozen python -m research.autolab.native_grid \\
  --source data/raw/historical-pair-20230901-20261130 --out data/raw/new-native-samples
uv run --frozen python -m research.autolab.native_forecast \\
  --samples data/raw/new-native-samples --out data/raw/new-native-result
```

Next scientific step: independently declared cross-date replication with verified
clock semantics. A prospective economic test still needs qualified receive-time
captures and matched execution outcomes. Forecast-loss changes alone cannot authorize trading.
"""
    (folder / "README.md").write_text(text)
    save(
        folder / "checksums.json",
        {
            p.name: digest(p)
            for p in sorted(folder.iterdir())
            if p.is_file() and p.name != "checksums.json"
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    publish(parser.parse_args().out)

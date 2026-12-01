"""Publish descriptive attribution tables and figures from verified calculations."""

import argparse
import csv
import json
from pathlib import Path

from research.autolab import error_attribution as study
from research.autolab.qualification import digest
from research.autolab.reversal_depth import save


def write_csv(path, rows):
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def publish(folder, precommit):
    study.verify_published(folder)
    result = json.loads((folder / "result.json").read_bytes())
    thresholds = result["thresholds"]
    model_rows = []
    pair_rows = []
    counts = []
    sections = []
    algebra = []
    all_pairs = []
    for day, window in result["windows"].items():
        for group in study.BINS:
            row = window["groups"][group]
            counts.append(f"| {day} | {group} | {row['points']:,} | {100 * row['share']:.2f}% |")
            for model, values in row["models"].items():
                model_rows.append(
                    dict(
                        window=day,
                        bin=group,
                        points=row["points"],
                        share=row["share"],
                        model=model,
                        **values,
                    )
                )
        for name, pair in window["comparisons"].items():
            for group in study.BINS:
                pair_rows.append(
                    dict(window=day, comparison=name, bin=group, **pair["groups"][group])
                )
        sections.append(f"### {day}\n")
        for metric, title in [
            ("mae_contribution_bps", "MAE contribution (bps per evaluated point)"),
            ("mse_contribution_bps_squared", "MSE contribution (bps² per evaluated point)"),
        ]:
            rows = []
            for lag in (0, 100, 500, 1000):
                pair = window["comparisons"][f"local_plus_binance_lag_{lag}_vs_local"]
                values = [pair["groups"][group][metric] for group in study.BINS]
                rows.append(
                    "| "
                    + str(lag)
                    + " | "
                    + " | ".join(f"{v:+.8f}" for v in values)
                    + f" | {sum(values):+.8f} |"
                )
            sections.append(
                f"**{title}; positive means improvement over local.**\n\n"
                "| Binance lag (ms) | Ordinary | Large | Extreme | Total |\n| --- | ---: | ---: | ---: | ---: |\n"
                + "\n".join(rows)
                + "\n"
            )
        for lag in (0, 100, 500, 1000):
            pair = window["comparisons"][f"local_plus_binance_lag_{lag}_vs_local"]
            all_pairs.append(pair)
            alignment = sum(
                g["mse_alignment_contribution_bps_squared"] for g in pair["groups"].values()
            )
            penalty = sum(g["mse_adjustment_penalty_bps_squared"] for g in pair["groups"].values())
            algebra.append(
                f"| {day} | {lag} | {alignment:+.8f} | {penalty:.8f} | {alignment - penalty:+.8f} |"
            )
    ordinary_harm = sum(
        p["groups"]["ordinary"]["mse_contribution_bps_squared"] < 0 for p in all_pairs
    )
    large_gain = sum(p["groups"]["large"]["mse_contribution_bps_squared"] > 0 for p in all_pairs)
    extreme_gain = sum(
        p["groups"]["extreme"]["mse_contribution_bps_squared"] > 0 for p in all_pairs
    )
    extreme_harm = sum(
        p["groups"]["extreme"]["mse_contribution_bps_squared"] < 0 for p in all_pairs
    )
    mae_harm = sum(p["overall"]["mae_improvement_bps"] < 0 for p in all_pairs)
    mse_gain = sum(p["overall"]["mse_improvement_bps_squared"] > 0 for p in all_pairs)
    write_csv(folder / "bin-models.csv", model_rows)
    write_csv(folder / "paired-contributions.csv", pair_rows)
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    fig, axes = plt.subplots(len(result["windows"]), 2, figsize=(10, 8), squeeze=False)
    colors = ("#8b99a8", "#3b8bbd", "#e39738")
    for row, (day, window) in enumerate(result["windows"].items()):
        for column, (metric, label) in enumerate(
            [
                ("mae_contribution_bps", "MAE improvement (bps)"),
                ("mse_contribution_bps_squared", "MSE improvement (bps²)"),
            ]
        ):
            ax = axes[row, column]
            positive = np.zeros(4)
            negative = np.zeros(4)
            totals = np.zeros(4)
            for group, color in zip(study.BINS, colors):
                values = np.array(
                    [
                        window["comparisons"][f"local_plus_binance_lag_{lag}_vs_local"]["groups"][
                            group
                        ][metric]
                        for lag in (0, 100, 500, 1000)
                    ]
                )
                bottoms = np.where(values >= 0, positive, negative)
                ax.bar(range(4), values, bottom=bottoms, color=color, label=group)
                positive += np.maximum(values, 0)
                negative += np.minimum(values, 0)
                totals += values
            ax.scatter(range(4), totals, marker="D", s=17, color="black", label="total", zorder=3)
            ax.axhline(0, color="black", linewidth=0.7)
            ax.set_xticks(range(4), ["0", "100", "500", "1000"])
            ax.set(
                title=f"{day}: {label}",
                xlabel="Binance information lag (ms)",
                ylabel="Loss contribution",
            )
    axes[0, 1].legend(fontsize=8)
    fig.suptitle("Where the fixed forecasts gain and lose relative to local", fontsize=12)
    fig.text(
        0.5,
        0.01,
        "Realized-move bins use training thresholds · post-hoc diagnostic · no ex-ante trading filter",
        ha="center",
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    fig.savefig(folder / "contributions.svg", metadata={"Date": None})
    plt.close(fig)
    save(
        folder / "manifest.json",
        dict(
            method_precommit=precommit,
            protocol_sha256=study.PROTOCOL_SHA,
            implementation_sha256=digest(Path(study.__file__)),
            models_refitted=False,
            new_market_observations=0,
            execution_value_computed=False,
            deployment_authorized=False,
        ),
    )
    text = f"""# Forecast error attribution — December 1, 2026

**Status: POSTHOC_DESCRIPTIVE_ATTRIBUTION. Trading decision: DO NOT DEPLOY.**

## Question and empirical finding

Which realized-move groups explain the fixed Binance forecasts reducing squared
error while increasing absolute error? Across the {len(all_pairs)} declared date/lag
comparisons against local:

- Ordinary moves contribute an MSE deterioration in **{ordinary_harm}/{len(all_pairs)}** cases.
- The group between training p90 and p99 contributes an MSE improvement in **{large_gain}/{len(all_pairs)}** cases.
- The extreme group improves MSE in **{extreme_gain}** cases and worsens it in **{extreme_harm}**.
- Total MAE worsens in **{mae_harm}/{len(all_pairs)}** cases; total MSE improves in **{mse_gain}/{len(all_pairs)}**.

This localizes the observed loss tradeoff; it does not establish a uniform benefit
on extreme moves. These are correlated comparisons on already inspected windows,
not independent replications or a new holdout. The contribution tables below are
arithmetic explanations of the existing forecasts, not causal effects.

## Fixed thresholds and opportunity accounting

Cutoffs use only **{thresholds["training_points"]:,} eligible September 1 training
points**, before 12:00 UTC, with NumPy linear quantiles of absolute five-second
returns. Invalid placeholders and validation/evaluation targets are excluded.

- Ordinary: absolute realized return ≤ **{thresholds["p90_bps"]:.8f} bps** (training p90).
- Large: training p90 < absolute realized return ≤ **{thresholds["p99_bps"]:.8f} bps** (training p99).
- Extreme: absolute realized return > training p99.

These labels refer to training thresholds, not each evaluation window's own
percentiles. Equal cutoffs would leave an empty middle bin; thresholds are never
moved to obtain a preferred result. No model or normalization is refitted.

| Evaluation window (UTC) | Group | Points | Window share |
| --- | --- | ---: | ---: |
{chr(10).join(counts)}

September 1 retains the original 16–24 UTC evaluation; September 3 and 4 retain
their existing full-day eligible sets. Counts and all seven forecasts' overall
metrics reproduce the source reports. **September 2 remains source-blocked with
unknown eligible coverage and zero evaluated points.** No complete three-date
replication, pooled date estimate or reconstructed missing outcome is claimed.

## Contributions to the loss differences

Every contribution is **sum of paired loss differences in that group divided by
full valid-window N**. Group contributions add to the total. Conditional means
must not be added without their observed weights. Positive means lower candidate
loss. Units are forecast-error units, not realized return or P&L.

![Additive error contributions for every lag and valid window](contributions.svg)

{chr(10).join(sections)}

## Exact squared-loss explanation

For reference forecast b, candidate c, target y, and d=c−b:

`(y−b)² − (y−c)² = 2*d*(y−b) − d²`

The first term measures the candidate adjustment's realized alignment with the
reference error. The nonnegative second term penalizes the adjustment's size.
The full candidate/local forecast difference includes their different fitted
coefficients; it is not an isolated causal Binance-feature coefficient effect.

| Window | Lag (ms) | Alignment (bps²) | Adjustment penalty (bps²) | Net MSE improvement (bps²) |
| --- | ---: | ---: | ---: | ---: |
{chr(10).join(algebra)}

The JSON and [paired contribution CSV](paired-contributions.csv) also retain each
bin's positive and negative loss contributions, improvement/harm/tie counts and
both algebra terms. The [model CSV](bin-models.csv) includes all five fixed models,
the zero-return control and original-training-mean control, with every conditional
MAE/MSE and weighted contribution. Every Binance lag is compared with both local
and zero; local and training mean are also compared with zero. All models, lags and declared windows are retained.

## Research decision and limits

**Retain research status.** Investigating an ex-ante large-move or risk-sensitive
decision requires a separately declared objective, observable predictors and new
validation. The current bins use the **future realized target**. They cannot select
trades or cancellations in advance, and their conditional results are not an
implementable strategy. A lower quadratic forecast loss alone cannot establish
execution savings, maker value, fees paid or profitability.

The original native-clock alignment assumptions, future-availability eligibility,
overlapping five-second labels and limited dates remain. No receive-time accuracy,
quantity conversion, significance, confidence interval, annualized metric or
population advantage is established. Frozen studies and their dispositions are
unchanged.

## Provenance and reproduction

The protocol and tested method were committed at `{precommit}` before this
attribution was calculated. Data outcomes were already inspected in prior studies;
this freeze fixes the diagnostic bins; the analysis remains post-hoc.
`protocol.json` pins every input and source method. The output records method hashes
and retains the unchanged blocked-date disposition.

```bash
uv run --frozen python -m research.autolab.error_attribution --verify \\
  --out reports/error_attribution_20261201
```

Daily verification reproduces thresholds, row membership, source metrics, all bin
losses and additive/algebra conservation. It downloads no data, refits no model
and creates no new market observations. For a fresh diagnostic use the same command
with a new output directory and omit `--verify`.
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
    parser.add_argument("--precommit", required=True)
    args = parser.parse_args()
    publish(args.out, args.precommit)

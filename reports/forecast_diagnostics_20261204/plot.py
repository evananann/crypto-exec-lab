"""Plot the verified closed-campaign losses; never refit or pool sessions."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from research.bot.campaign_diagnostics import published


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sessions = published()["sessions"]
    dates = [s["day"] for s in sessions]
    x = np.arange(len(sessions))
    fig, axes = plt.subplots(2, 1, figsize=(10, 8), layout="constrained")
    axes[0].bar(
        x - 0.18,
        [s["models"]["candidate"]["mae_bps"] for s in sessions],
        0.35,
        label="Candidate",
        color="#356a9a",
    )
    axes[0].bar(
        x + 0.18,
        [s["models"]["zero"]["mae_bps"] for s in sessions],
        0.35,
        label="Predict zero",
        color="#9aa7b1",
    )
    axes[0].set(ylabel="MAE (bps)", title="Candidate loses to zero on every declared session")
    axes[0].legend(frameon=False)
    positive, negative = np.zeros(len(x)), np.zeros(len(x))
    for category, label, color in [
        ("opposite_direction", "Wrong direction", "#bd5438"),
        ("same_direction_overshoot", "Same-direction overshoot", "#d59c34"),
        ("zero_target_nonzero_forecast", "Nonzero forecast / zero target", "#9a77ae"),
        ("same_direction_other", "Other same-direction forecasts", "#549580"),
    ]:
        values = np.array(
            [
                s["models"]["candidate"]["primary_mae_attribution"]["categories"][category][
                    "contribution_bps_per_opportunity"
                ]
                for s in sessions
            ]
        )
        axes[1].bar(
            x,
            values,
            0.5,
            bottom=np.where(values >= 0, positive, negative),
            label=label,
            color=color,
        )
        positive += np.maximum(values, 0)
        negative += np.minimum(values, 0)
    totals = [
        s["models"]["candidate"]["primary_mae_attribution"]["mae_excess_vs_zero_bps"]
        for s in sessions
    ]
    axes[1].scatter(x, totals, color="black", marker="D", label="Net excess", zorder=4)
    axes[1].axhline(0, color="#555555", linewidth=0.8)
    axes[1].set(
        ylabel="Contribution (bps / opportunity)",
        title="Exact primary MAE excess: losses and offsetting improvements",
    )
    axes[1].legend(frameon=False, fontsize=8, ncol=2)
    for ax in axes:
        ax.set_xticks(x, dates)
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("Closed December 2–4 campaign · descriptive diagnosis", fontsize=15)
    fig.supxlabel(
        "130 eligible opportunities per session · no pooling, new inference or trading-P&L claim",
        fontsize=9,
    )
    with args.out.open("xb") as stream:
        fig.savefig(stream, format="png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()

"""Render the published numeric attribution; no fitting or evaluation."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt  # noqa: E402


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    result = json.loads(Path(__file__).with_name("result.json").read_text())
    fig, axes = plt.subplots(2, 2, figsize=(12, 7), layout="constrained")
    for row, session in enumerate(result["sessions"]):
        for col, name in enumerate(("baseline", "candidate")):
            m, ax = session["models"][name], axes[row, col]
            zero = m["zero_mse_bps_squared"]
            size = m["forecast_squared_size_bps_squared"]
            credit = -m["twice_forecast_target_cross_moment_bps_squared"]
            mse = m["mse_bps_squared"]
            heights = [zero, size, abs(credit), mse]
            bottoms = [0, zero, min(zero + size, zero + size + credit), 0]
            colors = ["#64748b", "#b45309", "#b45309" if credit > 0 else "#047857", "#0f3d31"]
            ax.bar(range(4), heights, bottom=bottoms, color=colors)
            for i, value in enumerate((zero, size, credit, mse)):
                label = f"{value:+.4f}" if i in (1, 2) else f"{value:.4f}"
                ax.text(i, bottoms[i] + heights[i] + 0.03, label, ha="center", fontsize=9)
            ax.set_xticks(
                range(4), ["Zero-forecast MSE", "Forecast size", "−2 × alignment", "Model MSE"]
            )
            ax.tick_params(axis="x", labelsize=8)
            ax.set_ylabel("Mean squared error (bps²)")
            ax.set_title(session["day"] + " UTC · " + name)
            ax.set_ylim(0, max(zero + size, mse) * 1.18)
            ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("Why fitted forecasts lost to zero on these observed windows", fontsize=15)
    fig.supxlabel(
        "Exact descriptive identity: model MSE = zero error + forecast squared size − twice alignment. No new inference.",
        fontsize=10,
    )
    fig.savefig(args.out, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()

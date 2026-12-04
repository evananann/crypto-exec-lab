"""Closed-campaign loss attribution on original released ledgers; no fitting."""

import argparse
from html import escape
import math
from pathlib import Path

from research.bot import core, forecast_diagnostics as legacy

PUBLICATION = core.ROOT / "reports/forecast_diagnostics_20261204"
SOURCES = dict(
    legacy.SOURCES, **{"2026-12-04": core.ROOT / "reports/forecast_replication_20261204"}
)
CATEGORIES = (
    "zero_forecast",
    "zero_target_nonzero_forecast",
    "opposite_direction",
    "same_direction_overshoot",
    "same_direction_other",
)


def primary_attribution(pairs):
    """Partition MAE excess vs zero, retaining every eligible point and tie."""
    if not pairs:
        return dict(points=0, categories={}, mae_excess_vs_zero_bps=None)
    bins = {name: [] for name in CATEGORIES}
    for forecast, target in pairs:
        if not all(math.isfinite(v) for v in (forecast, target)):
            raise ValueError("Finite forecasts and targets required.")
        category = (
            "zero_forecast"
            if forecast == 0
            else "zero_target_nonzero_forecast"
            if target == 0
            else "opposite_direction"
            if (forecast > 0) != (target > 0)
            else "same_direction_overshoot"
            if abs(forecast) > 2 * abs(target)
            else "same_direction_other"
        )
        bins[category].append(abs(forecast - target) - abs(target))
    n = len(pairs)
    parts = {
        name: dict(points=len(values), contribution_bps_per_opportunity=math.fsum(values) / n)
        for name, values in bins.items()
    }
    excess = math.fsum(v["contribution_bps_per_opportunity"] for v in parts.values())
    direct = math.fsum(abs(f - y) - abs(y) for f, y in pairs) / n
    if not math.isclose(excess, direct, rel_tol=1e-12, abs_tol=1e-12):
        raise ValueError("Primary MAE attribution did not reconcile.")
    return dict(points=n, categories=parts, mae_excess_vs_zero_bps=excess)


def campaign(folder):
    folder = Path(folder)
    sessions = []
    for day, source in SOURCES.items():
        legacy.checked_files(source)
        members, binding = (
            legacy.read(source / name) for name in ("archive-members.json", "archive.json")
        )
        name = "first-session.json" if day == "2026-12-02" else f"session-{day}.json"
        report = legacy.read(source / name)
        data, metadata = folder / f"{day}.csv", folder / f"{day}.json"
        result = legacy.analyze(data, metadata)
        for key, filename in (("data", "predictions.csv"), ("metadata", "metadata.json")):
            if (
                result["source_sha256"][key]
                != members["source/study--evaluation--evaluation--" + filename]
            ):
                raise ValueError("Diagnostic inputs differ from original Release members.")
        if (
            result["eligible_opportunities"] != report["eligible_opportunities"]
            or result["total_opportunities"] != report["total_opportunities"]
            or {
                k: {m: v[m] for m in ("mae_bps", "mse_bps_squared")}
                for k, v in result["models"].items()
            }
            != report["metrics"]
        ):
            raise ValueError("Published losses or coverage did not reproduce.")
        meta = legacy.read(metadata)
        p = core.prepare(
            "Does the candidate improve a forecast?",
            core.FAMILIES[0],
            "csv",
            dict(metric="mae", horizon_ms=meta["horizon_ms"]),
            data,
            metadata,
            None,
        )
        rows = [r for r in core.ledger(p) if r["eligible"] == "1"]
        for model, values in result["models"].items():
            pairs = [
                (
                    0.0 if model == "zero" else float(core.decimal(r[f"{model}_prediction_bps"])),
                    float(core.decimal(r["target_bps"])),
                )
                for r in rows
            ]
            attribution = primary_attribution(pairs)
            if not math.isclose(
                attribution["mae_excess_vs_zero_bps"],
                values["mae_bps"] - result["models"]["zero"]["mae_bps"],
                rel_tol=1e-12,
                abs_tol=1e-12,
            ):
                raise ValueError("Primary attribution differs from original losses.")
            values["primary_mae_attribution"] = attribution
        core.validate_protocol(p)
        legacy.checked_files(source)
        sessions.append(
            dict(
                day=day,
                original_conclusion=report["conclusion"],
                archive_sha256=binding["sha256"],
                **result,
            )
        )
    return dict(
        status="VERIFIED_DESCRIPTIVE_ATTRIBUTION",
        sessions=sessions,
        implementation_sha256=core.sha(Path(__file__)),
        scope="Separate post-outcome loss descriptions on the closed campaign; no pooling, causal regime attribution, fitted correction or new hypothesis test.",
        new_observations=0,
        models_fitted=False,
        statistical_inference_performed=False,
        deployment_authorized=False,
        formal_conclusion_authorized=False,
    )


def published():
    legacy.checked_files(PUBLICATION)
    result = campaign(PUBLICATION)
    if result != legacy.read(PUBLICATION / "result.json"):
        raise ValueError("Closed-campaign attribution did not reproduce.")
    return result


def write(result, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "result.json", result)
    text = "# Closed-campaign forecast loss diagnosis\n\n" + result["scope"] + "\n\n"
    for s in result["sessions"]:
        text += f"## {s['day']}\n\nOriginal verdict: **{s['original_conclusion']}**; coverage {s['eligible_opportunities']}/{s['total_opportunities']}.\n\n"
        text += "| Model | Mean forecast (bps) | Mean error (bps) | MAE | MSE | Forecast squared size | Twice alignment |\n|---|---:|---:|---:|---:|---:|---:|\n"
        for name, m in s["models"].items():
            text += (
                "| "
                + name
                + " | "
                + " | ".join(
                    f"{m[k]:.6f}"
                    for k in (
                        "mean_prediction_bps",
                        "mean_error_bps",
                        "mae_bps",
                        "mse_bps_squared",
                        "forecast_squared_size_bps_squared",
                        "twice_forecast_target_cross_moment_bps_squared",
                    )
                )
                + " |\n"
            )
        text += "\nCandidate MAE excess versus zero, partitioned over **all** eligible points:\n\n| Category | Points | Contribution (bps/opportunity) |\n|---|---:|---:|\n"
        for name, part in s["models"]["candidate"]["primary_mae_attribution"]["categories"].items():
            text += (
                f"| {name} | {part['points']} | {part['contribution_bps_per_opportunity']:+.6f} |\n"
            )
    text += (
        "\nMAE excess contributions sum to candidate MAE minus zero MAE. Same-direction overshoot means |forecast| > 2|target|, the exact point where a correctly signed forecast becomes worse than zero under absolute loss; it is not a tuned trading threshold. Same-direction-other includes improvement and boundary ties. No eligible point is discarded.\n\nMSE = E[y²] + E[f²] − 2E[fy]; raw second moments are in bps², not centered covariance. Positive excess means worse loss. Directional counts exclude zero forecasts/targets and do not establish net economic value. These identities describe errors, not the cause of market changes.\n\n"
        + "\n".join("- " + v for v in legacy.LIMITATIONS)
        + "\n"
    )
    (out / "report.md").write_text(text)
    (out / "report.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Closed-campaign diagnosis</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>"
    )
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--published", action="store_true", required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        write(published(), args.out)
        print("VERIFIED_DESCRIPTIVE_ATTRIBUTION")
        return 0
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, core.StudyError):
        print("BLOCKED_INTEGRITY: Closed-campaign attribution did not reproduce.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

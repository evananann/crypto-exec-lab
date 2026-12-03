"""Descriptive forecast-error attribution; no fitting, selection or new inference."""

import argparse
from collections import Counter
from html import escape
import math
from pathlib import Path

from research.bot import core

PUBLICATION = core.ROOT / "reports/forecast_diagnostics_20261203"
SOURCES = {
    "2026-12-02": core.ROOT / "reports/forecast_replication_20261202",
    "2026-12-03": core.ROOT / "reports/forecast_replication_20261203",
}
LIMITATIONS = [
    "Post-outcome descriptive attribution on already inspected data; no new observations or independent replication.",
    "The exact MSE identity does not decompose MAE, the frozen campaign's primary loss. No test or campaign verdict is changed.",
    "Cross-moments and directional hit rates are sample summaries, not proof of predictive skill, miscalibration or a profitable trade.",
    "No fitted calibration slope, optimal shrinkage, threshold search, model ranking, pooling or deployment is performed.",
]


def read(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= core.MAX_BYTES:
        raise ValueError("Use a bounded regular JSON source.")
    return core.strict_json(path.read_bytes())


def checked_files(folder):
    folder = Path(folder)
    files = read(folder / "checksums.json")
    if (
        folder.is_symlink()
        or not isinstance(files, dict)
        or set(files) != {p.name for p in folder.iterdir() if p.name != "checksums.json"}
    ):
        raise ValueError("Publication inventory differs.")
    for name, digest in files.items():
        path = folder / name
        if (
            Path(name).name != name
            or path.is_symlink()
            or not path.is_file()
            or core.sha(path) != digest
        ):
            raise ValueError("Publication source bytes differ.")
    return files


def analyze(data, metadata):
    """Use the original calendar, eligibility, numeric and causal-feature gates."""
    meta = read(metadata)
    p = core.prepare(
        "Does the candidate improve a forecast?",
        core.FAMILIES[0],
        "csv",
        dict(metric="mae", horizon_ms=meta["horizon_ms"]),
        Path(data),
        Path(metadata),
        None,
    )
    core.validate_protocol(p)
    rows = core.ledger(p)
    original = core.supplied_forecast(p, rows)
    pairs = [
        tuple(
            float(core.decimal(row[k]))
            for k in ("baseline_prediction_bps", "candidate_prediction_bps", "target_bps")
        )
        for row in rows
        if row["eligible"] == "1"
    ]
    n = len(pairs)
    models = {}
    if n:

        def mean(values):
            return math.fsum(values) / n

        target_square = mean(y * y for _, _, y in pairs)
        for name, index in (("baseline", 0), ("candidate", 1), ("zero", None)):
            values = [(0.0 if index is None else r[index], r[2]) for r in pairs]
            size = mean(f * f for f, y in values)
            alignment = 2 * mean(f * y for f, y in values)
            mse = original["metrics"][name]["mse_bps_squared"]
            reconstructed = target_square + size - alignment
            if not math.isclose(mse, reconstructed, rel_tol=1e-10, abs_tol=1e-10):
                raise ValueError("Squared-error identity did not reconcile.")
            direction_n = sum(f != 0 and y != 0 for f, y in values)
            direction_hits = sum(f * y > 0 for f, y in values)
            mae_wins = sum(abs(f - y) < abs(y) for f, y in values)
            mae_losses = sum(abs(f - y) > abs(y) for f, y in values)
            models[name] = dict(
                **original["metrics"][name],
                mean_prediction_bps=mean(f for f, y in values),
                mean_error_bps=mean(f - y for f, y in values),
                zero_mse_bps_squared=target_square,
                forecast_squared_size_bps_squared=size,
                twice_forecast_target_cross_moment_bps_squared=alignment,
                mse_excess_vs_zero_bps_squared=mse - target_square,
                reconstructed_mse_bps_squared=reconstructed,
                identity_residual_bps_squared=mse - reconstructed,
                directional_comparable_points=direction_n,
                directional_hits=direction_hits,
                directional_hit_rate=None if not direction_n else direction_hits / direction_n,
                zero_prediction_points=sum(f == 0 for f, y in values),
                zero_target_points=sum(y == 0 for f, y in values),
                mae_better_than_zero_points=mae_wins,
                mae_worse_than_zero_points=mae_losses,
                mae_equal_to_zero_points=n - mae_wins - mae_losses,
            )
    core.validate_protocol(p)
    return dict(
        status="DESCRIPTIVE_ATTRIBUTION" if n else "NO_ELIGIBLE_DATA",
        total_opportunities=len(rows),
        eligible_opportunities=n,
        excluded_opportunities=len(rows) - n,
        exclusions=dict(Counter(r["exclusion_reason"] for r in rows if r["eligible"] == "0")),
        evidence_kind=meta["evidence_kind"],
        models=models,
        source_sha256=dict(data=core.sha(Path(data)), metadata=core.sha(Path(metadata))),
        implementation_sha256=core.sha(Path(__file__)),
        evaluator_sha256=core.sha(Path(core.__file__)),
        statistical_inference_performed=False,
        models_fitted=False,
        new_observations=0,
        deployment_authorized=False,
        formal_conclusion_authorized=False,
        limitations=LIMITATIONS,
    )


def campaign(folder):
    """Bind each diagnostic ledger to its original released member and result."""
    sessions = []
    for day, source in SOURCES.items():
        checked_files(source)
        members = core.strict_json((source / "archive-members.json").read_bytes())
        binding = core.strict_json((source / "archive.json").read_bytes())
        report = core.strict_json(
            (
                source
                / ("first-session.json" if day == "2026-12-02" else "session-2026-12-03.json")
            ).read_bytes()
        )
        result = analyze(folder / (day + ".csv"), folder / (day + ".json"))
        for key, filename in (("data", "predictions.csv"), ("metadata", "metadata.json")):
            member = "source/study--evaluation--evaluation--" + filename
            if result["source_sha256"][key] != members[member]:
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
            raise ValueError("Diagnostic losses differ from the original published result.")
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
        scope="Separate retrospective session summaries; no pooling, tuning, new inference or campaign advancement.",
        new_observations=0,
        deployment_authorized=False,
        formal_conclusion_authorized=False,
    )


def published():
    checked_files(PUBLICATION)
    result = campaign(PUBLICATION)
    if result != core.strict_json((PUBLICATION / "result.json").read_bytes()):
        raise ValueError("Published forecast attribution did not reproduce.")
    return result


def write(result, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "result.json", result)
    sessions = result.get("sessions", [dict(day="Supplied ledger", **result)])
    text = "# Forecast error attribution\n\nPost-outcome descriptive analysis. No model or campaign verdict changes.\n\n"
    text += "MSE = E[y²] + E[f²] − 2E[fy]. The zero forecast has MSE E[y²]. These are **raw second moments**, not centered covariance. A positive excess means larger squared error than zero. All components are in bps²; MAE remains the original primary loss.\n\n"
    for session in sessions:
        text += f"## {session['day']}\n\nEligible: {session['eligible_opportunities']} / {session['total_opportunities']}.\n\n"
        text += "| Model | MAE (bps) | MSE (bps²) | Zero MSE | Forecast squared size | Twice alignment | Excess vs zero |\n|---|---:|---:|---:|---:|---:|---:|\n"
        for name, m in session["models"].items():
            text += (
                "| "
                + name
                + " | "
                + " | ".join(
                    f"{m[k]:.6f}"
                    for k in (
                        "mae_bps",
                        "mse_bps_squared",
                        "zero_mse_bps_squared",
                        "forecast_squared_size_bps_squared",
                        "twice_forecast_target_cross_moment_bps_squared",
                        "mse_excess_vs_zero_bps_squared",
                    )
                )
                + " |\n"
            )
        if not session["models"]:
            text += "\nNo eligible values; metrics remain unavailable.\n"
    text += "\n" + "\n".join("- " + line for line in LIMITATIONS) + "\n"
    (out / "report.md").write_text(text)
    (out / "report.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Forecast error attribution</title><main style="max-width:1000px;margin:2rem auto;padding:1rem;font:17px/1.6 system-ui"><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre></main>"
    )
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path)
    cli.add_argument("--metadata", type=Path)
    cli.add_argument("--published", action="store_true")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if args.published == bool(args.data or args.metadata) or (
        not args.published and not (args.data and args.metadata)
    ):
        cli.error("Use --published or both --data and --metadata.")
    try:
        result = published() if args.published else analyze(args.data, args.metadata)
        write(result, args.out)
        print(result["status"])
        return 0
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, core.StudyError):
        print("BLOCKED_INTEGRITY: Forecast inputs or published attribution did not verify.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

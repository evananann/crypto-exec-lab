"""Exact sample MAE convexity diagnosis; no calibration fit or new inference."""

import argparse
from fractions import Fraction
import math
from pathlib import Path

from research.bot import core, campaign_diagnostics as parent, forecast_diagnostics as legacy, brief

PLAN = core.ROOT / "research/bot/examples/mae-scaling-diagnostic.json"
PLAN_SHA256 = "b3bfb63c6ef189b30fa0e621c8652efce56846b4c90aa346c701703ea1d3a207"
PUBLICATION = core.ROOT / "reports/mae_scaling_20261208"
CONTENT = {"result.json", "README.md", "report.html"}
COMPARISONS = {
    "zero_to_baseline": (None, 0),
    "zero_to_candidate": (None, 1),
    "baseline_to_candidate": (0, 1),
}
LIMITS = [
    "Retrospective deterministic loss geometry on all already-inspected December 2–4 points, motivated by observed failures. Not preregistration, a new holdout, an independent replication or a population guarantee.",
    "MAE(alpha) is the empirical mean of |reference + alpha*(alternative-reference) - target|. The supporting-line certificate applies to alpha >= 0 on these exact points only; it does not cover sign flips, nonlinear calibration, new features or future markets.",
    "Shrinking may reduce error relative to the original full-weight forecast. A scaling certificate rules out beating the reference benchmark, not every reduction in error relative to the alternative.",
    "A negative right derivative establishes some local observed-sample improvement, not that alpha=1 improves, a selected scale, a stable calibrator or positive expected trading value.",
    "Signs and certificates use bounded exact rational arithmetic on the recorded decimal strings. Display floats are rounded summaries and do not determine the certificate.",
    "All source dates, calendars, eligible points and both fixed controls remain. Overlapping labels are not independent trades. No pooling, parameter grid, coefficient fitting, ranking, confidence interval, p-value or multiplicity correction is performed.",
    "Exact arithmetic concerns retained decimal values. It does not remove measurement, timestamp, source-authentication or model uncertainty.",
    "The original campaign is closed at OBSERVED_BENCHMARK_FAILURE. Existing decisions, execution-validation requirements, host qualification and DO_NOT_DEPLOY remain unchanged.",
]


def require(ok):
    if not ok:
        raise ValueError("Sample MAE scaling diagnosis did not verify.")


def ratio(value):
    return dict(numerator=str(value.numerator), denominator=str(value.denominator))


def sign(value):
    return (value > 0) - (value < 0)


def analyze(rows):
    """Rows contain bounded decimal strings (baseline, candidate, target); no weights are selected."""
    require(isinstance(rows, list) and len(rows) <= core.MAX_ROWS)
    require(all(isinstance(row, (tuple, list)) and len(row) == 3 for row in rows))

    def rational(text):
        value = core.decimal(text)
        return Fraction(value) if value else Fraction(0)

    values = [tuple(rational(value) for value in row) for row in rows]
    if not values:
        return dict(status="NO_ELIGIBLE_POINTS", points=0, comparisons={})
    n = len(values)
    result = {}
    for name, (reference_index, alternative_index) in COMPARISONS.items():
        loss0 = loss1 = Fraction(0)
        parts = {
            key: dict(points=0, total=Fraction(0))
            for key in (
                "reference_above_target",
                "reference_below_target",
                "reference_equals_target",
            )
        }
        for row in values:
            target = row[2]
            reference = Fraction(0) if reference_index is None else row[reference_index]
            alternative = row[alternative_index]
            error, delta = reference - target, alternative - reference
            contribution = sign(error) * delta if error else abs(delta)
            key = (
                "reference_above_target"
                if error > 0
                else "reference_below_target"
                if error < 0
                else "reference_equals_target"
            )
            parts[key]["points"] += 1
            parts[key]["total"] += contribution
            loss0 += abs(error)
            loss1 += abs(alternative - target)
        loss0 /= n
        loss1 /= n
        derivative = sum((p["total"] for p in parts.values()), Fraction(0)) / n
        slack = loss1 - loss0 - derivative
        require(slack >= 0)
        result[name] = dict(
            points=n,
            reference_mae_bps=float(loss0),
            alternative_mae_bps=float(loss1),
            reference_mae_exact=ratio(loss0),
            alternative_mae_exact=ratio(loss1),
            right_derivative_bps_per_unit_alpha=float(derivative),
            right_derivative_exact=ratio(derivative),
            derivative_sign=sign(derivative),
            certificate="ALL_POSITIVE_WEIGHTS_STRICTLY_WORSE_ON_OBSERVED_SAMPLE"
            if derivative > 0
            else "NO_NONNEGATIVE_WEIGHT_CAN_STRICTLY_IMPROVE_ON_OBSERVED_SAMPLE"
            if derivative == 0
            else "LOCAL_IMPROVEMENT_EXISTS_ON_OBSERVED_SAMPLE",
            strict_improvement_ruled_out_for_all_alpha_nonnegative=derivative >= 0,
            alpha_one_support_slack_bps=float(slack),
            alpha_one_support_slack_exact=ratio(slack),
            components={
                key: dict(
                    points=p["points"],
                    contribution_bps_per_unit_alpha=float(p["total"] / n),
                    contribution_exact=ratio(p["total"] / n),
                )
                for key, p in parts.items()
            },
        )
    return dict(status="EXACT_OBSERVED_SAMPLE_DIAGNOSIS", points=n, comparisons=result)


def methods():
    paths = (
        Path(__file__),
        PLAN,
        Path(core.__file__),
        Path(parent.__file__),
        Path(legacy.__file__),
        Path(brief.__file__),
    )
    return {str(p.relative_to(core.ROOT)): core.sha(p) for p in paths}


def build():
    require(core.sha(PLAN) == PLAN_SHA256)
    plan = legacy.read(PLAN)
    require(plan["sessions"] == list(parent.SOURCES) and plan["comparisons"] == list(COMPARISONS))
    start = legacy.checked_files(parent.PUBLICATION)
    original = parent.published()
    require([s["day"] for s in original["sessions"]] == plan["sessions"])
    require(
        all(s["original_conclusion"] == "OBSERVED_BENCHMARK_FAILURE" for s in original["sessions"])
    )
    sessions = []
    for prior in original["sessions"]:
        day = prior["day"]
        data, metadata = parent.PUBLICATION / (day + ".csv"), parent.PUBLICATION / (day + ".json")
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
        core.validate_protocol(p)
        all_rows = core.ledger(p)
        rows = [
            tuple(
                r[k] for k in ("baseline_prediction_bps", "candidate_prediction_bps", "target_bps")
            )
            for r in all_rows
            if r["eligible"] == "1"
        ]
        diagnosis = analyze(rows)
        require(diagnosis["points"] == prior["eligible_opportunities"])
        for name, (left, right) in COMPARISONS.items():
            reference = "zero" if left is None else "baseline"
            alternative = "baseline" if right == 0 else "candidate"
            c = diagnosis["comparisons"][name]
            for field, model in [
                ("reference_mae_bps", reference),
                ("alternative_mae_bps", alternative),
            ]:
                require(
                    math.isclose(
                        c[field], prior["models"][model]["mae_bps"], rel_tol=1e-12, abs_tol=1e-12
                    )
                )
        core.validate_protocol(p)
        sessions.append(
            dict(
                day=day,
                total_opportunities=prior["total_opportunities"],
                eligible_opportunities=prior["eligible_opportunities"],
                exclusions=prior["exclusions"],
                original_conclusion=prior["original_conclusion"],
                archive_sha256=prior["archive_sha256"],
                source_sha256=prior["source_sha256"],
                **diagnosis,
            )
        )
    require(start == legacy.checked_files(parent.PUBLICATION) and core.sha(PLAN) == PLAN_SHA256)
    candidate_cells = [(s["day"], s["comparisons"]["zero_to_candidate"]) for s in sessions]
    ruled_out = [day for day, c in candidate_cells if c["derivative_sign"] >= 0]
    strict = [day for day, c in candidate_cells if c["derivative_sign"] > 0]
    summary = dict(
        dates_checked=[day for day, _ in candidate_cells],
        strict_improvement_ruled_out_dates=ruled_out,
        every_positive_weight_strictly_worse_dates=strict,
        local_observed_headroom_dates=[
            day for day, c in candidate_cells if c["derivative_sign"] < 0
        ],
        finding="POSITIVE_SCALING_STRICTLY_WORSE_THAN_ZERO_ON_EVERY_RETAINED_SESSION"
        if len(strict) == len(candidate_cells)
        else "STRICT_SCALING_IMPROVEMENT_RULED_OUT_ON_EVERY_RETAINED_SESSION"
        if len(ruled_out) == len(candidate_cells)
        else "SCALING_NOT_RULED_OUT_ON_ALL_OBSERVED_SESSIONS",
    )
    return dict(
        schema_version=1,
        status="RETROSPECTIVE_SAMPLE_CONVEXITY_DIAGNOSIS",
        plan=plan,
        candidate_scaling_summary=summary,
        sessions=sessions,
        methods=methods(),
        source_publication_sha256=core.sha(parent.PUBLICATION / "checksums.json"),
        closed_campaign_verdict="OBSERVED_BENCHMARK_FAILURE",
        decision="DO_NOT_DEPLOY",
        new_observations=0,
        models_fitted=False,
        scale_selected=False,
        parameters_searched=False,
        statistical_inference_performed=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        limitations=LIMITS,
    )


def render(result):
    text = "# Can scaling alone repair the observed forecast errors?\n\n"
    text += "**Retain OBSERVED_BENCHMARK_FAILURE and DO_NOT_DEPLOY.** This is exact loss geometry on already-inspected samples, not a new validation or fitted improvement.\n\n"
    summary = result["candidate_scaling_summary"]
    finding = (
        "Every positive scaling of the retained cross-venue forecast is strictly worse than zero on every observed session."
        if len(summary["every_positive_weight_strictly_worse_dates"])
        == len(summary["dates_checked"])
        else "Strict scaling improvement is ruled out on every retained session."
        if len(summary["strict_improvement_ruled_out_dates"]) == len(summary["dates_checked"])
        else "Scaling is not ruled out on every observed session; no scale is selected."
    )
    text += "**Candidate-versus-zero finding: " + finding + "**\n\n"
    text += (
        "Dates ruling out strict improvement for every nonnegative scale: "
        + ", ".join(summary["strict_improvement_ruled_out_dates"])
        + ". All dates and comparisons are retained.\n\n"
    )
    text += "For g(alpha) = mean(|r + alpha*(a-r) - y|), convexity gives g(alpha) >= g(0) + alpha*g'(0+) for every alpha >= 0. A nonnegative right derivative rules out strict improvement anywhere on that ray on these observed points. At a tied reference error, the contribution is |a-r|, not zero.\n\n"
    text += "| Date | Fixed comparison | Points | Reference MAE bps | Alternative MAE bps | Right derivative bps/unit alpha | Observed-sample finding |\n|---|---|---:|---:|---:|---:|---|\n"
    for session in result["sessions"]:
        for name, c in session["comparisons"].items():
            finding = (
                "Every positive weight is strictly worse"
                if c["derivative_sign"] > 0
                else "No nonnegative weight can strictly improve"
                if c["derivative_sign"] == 0
                else "Local headroom exists; no weight selected"
            )
            text += f"| {session['day']} | {name.replace('_', ' ')} | {c['points']} | {c['reference_mae_bps']:.6f} | {c['alternative_mae_bps']:.6f} | {c['right_derivative_bps_per_unit_alpha']:+.9f} | {finding} |\n"
    text += "\nZero-to-model comparisons scale the retained prediction toward zero. Baseline-to-candidate uses local + alpha*(cross-venue-local); alpha=0 is local and alpha=1 is the original candidate. The certificate concerns this fixed forecast path, not all possible uses of Binance information. No comparison is omitted or selected as a winner.\n\n"
    text += "## Exact calculation and interpretation\n\nFor each point, e = reference - target and d = alternative - reference. The right-derivative contribution is sign(e)*d when e != 0 and |d| when e = 0. All components divide by the full eligible count. result.json retains exact rational losses, derivatives, signed components and the nonnegative supporting-line slack at alpha=1. Rounded display values do not decide signs.\n\n"
    text += (
        "\n".join("- " + value for value in LIMITS)
        + "\n\nA future calibration study must fit its rule using development data alone and evaluate qualified, untouched evidence. This diagnostic neither chooses that rule nor advances the failed campaign.\n"
    )
    html = brief.html_document(text).replace(
        "<title>Research decision brief</title>", "<title>Sample MAE scaling diagnosis</title>"
    )
    return text, html


def write(out):
    out = Path(out)
    resolved = out.resolve()
    if resolved.is_relative_to(core.ROOT):
        parts = resolved.relative_to(core.ROOT).parts
        require(
            (len(parts) > 2 and parts[:2] == ("data", "raw"))
            or (len(parts) == 2 and parts[0] == "reports")
        )
    result = build()
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "result.json", result)
    md, html = render(result)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {name: core.sha(out / name) for name in CONTENT})
    return result


def verify(out):
    out = Path(out)
    require(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()} == CONTENT | {"checksums.json"}
    )
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(legacy.read(out / "checksums.json") == {name: core.sha(out / name) for name in CONTENT})
    result = build()
    require(result == legacy.read(out / "result.json"))
    md, html = render(result)
    require((out / "README.md").read_text() == md and (out / "report.html").read_text() == html)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["export", "verify"])
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    result = write(args.out) if args.mode == "export" else verify(args.out)
    print(result["status"])


if __name__ == "__main__":
    main()

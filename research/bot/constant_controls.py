"""Training-only constant controls and exact error decomposition; development only."""

import argparse
from fractions import Fraction
from html import escape
from pathlib import Path

from research.bot import core, retained_model_ablation as parent

PUBLICATION = core.ROOT / "reports/constant_controls_20261214"
POLICIES = ("zero", "training_mean", "training_median", "local", "cross_venue")
INPUTS = ("training-targets.csv", "parent-predictions.csv")
RECIPE = dict(
    kind="TRAINING_CONSTANT_CONTROL_DIAGNOSTIC_V1",
    question="Does the retained cross-venue forecast improve on training-only constant forecasts, and how does its squared error differ from zero?",
    training_date=parent.DAYS[0],
    evaluation_dates=list(parent.DAYS[1:]),
    training_points=130,
    controls=list(POLICIES),
    mean_rule="Exact arithmetic mean of December 2 labels only",
    median_rule="Midpoint of the two central sorted December 2 labels only",
    prediction_export="12 decimal places HALF_EVEN, identical to the parent model export",
    why_both="Mean is an intercept-only squared-error fit; median is an intercept-only absolute-error fit. Both are retained without selecting a winner.",
    decomposition="Empirical MSE = squared mean signed error + mean squared centered error; divisor N throughout",
    error_sign="prediction minus target",
    reductions="Positive means control error minus cross-venue error is positive; comparison uses exact arithmetic before display rounding",
    inference="None; this supplemental control was added after inspecting the parent result",
    independent_holdout=False,
    deployment_authorized=False,
)
LIMITS = [
    "Supplemental retrospective development diagnostic added after inspecting the parent ablation. The same three short, inspected sessions are reused; this is not a new holdout, replication or preregistered comparison.",
    "Both constants use the 130 December 2 labels only. The mean matches an intercept-only squared-error fit; the median matches an intercept-only absolute-error fit. Both are reported on all 260 later-date opportunities, without evaluation refitting or choosing the better constant.",
    "Parent local and cross-venue coefficients and forecasts are reused unchanged. The target strings, complete calendars and original parent failure remain. No model correction, feature search or new policy P&L is calculated.",
    "MSE decomposition is an exact empirical accounting identity, not a causal attribution, a bias/variance generalization theorem or proof of predictive information. Centered-error changes can reflect empirical covariance and forecast variation on these inspected windows.",
    "Overlapping five-second labels on one-second grids are dependent. The 260 evaluation observations are not independent trades or two full trading days. No p-values, confidence intervals, Sharpe or population conclusion are supplied.",
    "Source witnesses and labels retain the parent's verification scope. Derived verification rechecks the parent and all arithmetic; original-archive CI separately verifies raw-source selection. Hashes do not authenticate exchange messages, UTC accuracy or historical delivery.",
    "These are offline forecasts computed after the dates were inspected. No model-ready, feature-delivery or forecast-delivery timestamps are invented. Forecast-error improvement has no direct conversion into executable profit after fees.",
    "The parent development screen and original closed campaign are unchanged. DO_NOT_DEPLOY remains; untouched evaluation, target execution evidence and qualified collection remain open. No advancement, account actions or new market observations are authorized.",
]


def require(ok):
    if not ok:
        raise ValueError("Training constant diagnostic did not verify")


def rational(value):
    return [str(value.numerator), str(value.denominator)]


def constants(training):
    require(len(training) == 130)
    values = sorted(parent.number(row["target_bps"]) for row in training)
    mean = sum(values, Fraction()) / len(values)
    median = (values[64] + values[65]) / 2
    return dict(
        training_mean=parent.exported(mean),
        training_median=parent.exported(median),
        exact_training_mean=rational(mean),
        exact_training_median=rational(median),
    )


def moments(records):
    require(bool(records))
    metrics, exact = {}, {}
    for policy in POLICIES:
        errors = [
            parent.number(r[policy + "_prediction_bps"]) - parent.number(r["target_bps"])
            for r in records
        ]
        n = len(errors)
        bias = sum(errors, Fraction()) / n
        mse = sum((e * e for e in errors), Fraction()) / n
        centered = sum(((e - bias) ** 2 for e in errors), Fraction()) / n
        require(mse == bias * bias + centered)
        exact[policy] = dict(
            mae=sum(map(abs, errors), Fraction()) / n,
            mse=mse,
            bias_squared=bias * bias,
            centered=centered,
        )
        metrics[policy] = dict(
            mae_bps=parent.exported(exact[policy]["mae"]),
            mse_bps_squared=parent.exported(mse),
            mean_signed_error_bps=parent.exported(bias),
            squared_bias_bps_squared=parent.exported(bias * bias),
            centered_error_bps_squared=parent.exported(centered),
            exact_mse_identity={
                "mse": rational(mse),
                "squared_bias": rational(bias * bias),
                "centered_error": rational(centered),
            },
        )
    comparisons = {}
    for policy in POLICIES[:-1]:
        mae = exact[policy]["mae"] - exact["cross_venue"]["mae"]
        mse = exact[policy]["mse"] - exact["cross_venue"]["mse"]
        comparisons[policy] = dict(
            mae_reduction_bps=parent.exported(mae),
            mse_reduction_bps_squared=parent.exported(mse),
            descriptive_cross_venue_mae_lower=mae > 0,
            descriptive_cross_venue_mse_lower=mse > 0,
        )
    components = {}
    for policy in POLICIES:
        reduction = exact["zero"]["mse"] - exact[policy]["mse"]
        bias = exact["zero"]["bias_squared"] - exact[policy]["bias_squared"]
        centered = exact["zero"]["centered"] - exact[policy]["centered"]
        require(reduction == bias + centered)
        components[policy] = dict(
            total_mse_reduction_bps_squared=parent.exported(reduction),
            squared_bias_reduction_bps_squared=parent.exported(bias),
            centered_error_reduction_bps_squared=parent.exported(centered),
            exact_reduction={
                "total": rational(reduction),
                "squared_bias": rational(bias),
                "centered_error": rational(centered),
            },
        )
    return dict(
        opportunities=len(records),
        metrics=metrics,
        cross_venue_vs_controls=comparisons,
        mse_reduction_vs_zero=components,
    )


def methods():
    return {
        **parent.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
        **{str(p.relative_to(core.ROOT)): core.sha(p) for p in parent.PUBLICATION.iterdir()},
    }


def source_inputs():
    verified = parent.verify(parent.PUBLICATION)
    require(
        verified["finding"] == "DESCRIPTIVE_BENCHMARK_FAILURE"
        and verified["trading_decision"] == "DO_NOT_DEPLOY"
    )
    return dict(
        zip(
            INPUTS,
            (
                (parent.PUBLICATION / (parent.DAYS[0] + "-targets.csv")).read_bytes(),
                (parent.PUBLICATION / "predictions.csv").read_bytes(),
            ),
            strict=True,
        )
    )


def calculate(inputs):
    require(set(inputs) == set(INPUTS))
    training = parent.rows(inputs[INPUTS[0]])
    expected_fields = set(parent.TARGET_FIELDS)
    calendar = parent.features.contexts()[parent.DAYS[0]]["calendar"]
    times = range(calendar["start_ms"], calendar["end_ms"], calendar["grid_ms"])
    require(len(training) == len(times) == 130)
    for row, t in zip(training, times, strict=True):
        require(
            set(row) == expected_fields
            and row["opportunity_id"] == f"writer-{t}"
            and row["decision_time_ms"] == str(t)
        )
    fixed = constants(training)
    rows = parent.rows(inputs[INPUTS[1]])
    require(len(rows) == 260)
    fields = {
        "date",
        "opportunity_id",
        "decision_time_ms",
        "target_bps",
        *[p + "_prediction_bps" for p in parent.POLICIES],
    }
    records, sessions = [], {}
    for index, day in enumerate(parent.DAYS[1:]):
        calendar = parent.features.contexts()[day]["calendar"]
        times = range(calendar["start_ms"], calendar["end_ms"], calendar["grid_ms"])
        subset = []
        for row, t in zip(rows[index * 130 : (index + 1) * 130], times, strict=True):
            require(
                set(row) == fields
                and row["date"] == day
                and row["opportunity_id"] == f"writer-{t}"
                and row["decision_time_ms"] == str(t)
            )
            require(parent.number(row["zero_prediction_bps"]) == 0)
            record = {
                **row,
                **{p + "_prediction_bps": fixed[p] for p in ("training_mean", "training_median")},
            }
            subset.append(record)
        sessions[day] = moments(subset)
        records.extend(subset)
    consistent = all(
        s["cross_venue_vs_controls"][p]["descriptive_cross_venue_mae_lower"]
        for s in sessions.values()
        for p in ("training_mean", "training_median")
    )
    result = dict(
        kind="RETAINED_TRAINING_CONSTANT_CONTROLS_V1",
        recipe=RECIPE,
        constants=fixed,
        sessions=sessions,
        combined=moments(records),
        finding="DESCRIPTIVE_CONSTANT_CONTROL_IMPROVEMENT"
        if consistent
        else "NO_CONSISTENT_CONSTANT_CONTROL_IMPROVEMENT",
        parent_finding="DESCRIPTIVE_BENCHMARK_FAILURE",
        parent_trading_decision="DO_NOT_DEPLOY",
        independent_holdout=False,
        statistical_inference_performed=False,
        new_market_observations=0,
        account_actions_performed=0,
        advancement_authorized=False,
        deployment_authorized=False,
        methods=methods(),
        limitations=LIMITS,
    )
    return records, result


def render(r):
    headers = ["Evaluation session", "N", *[p + " MAE (bps)" for p in POLICIES]]
    rows = []
    for label, s in [*r["sessions"].items(), ("Combined (descriptive)", r["combined"])]:
        rows.append(
            [label, str(s["opportunities"]), *[s["metrics"][p]["mae_bps"] for p in POLICIES]]
        )
    dheaders = [
        "Session",
        "Model",
        "MSE reduction vs zero (bps²)",
        "Squared-bias contribution (bps²)",
        "Centered-error contribution (bps²)",
    ]
    decomposition = []
    for day, s in r["sessions"].items():
        for p in POLICIES[1:]:
            v = s["mse_reduction_vs_zero"][p]
            decomposition.append(
                [
                    day,
                    p,
                    v["total_mse_reduction_bps_squared"],
                    v["squared_bias_reduction_bps_squared"],
                    v["centered_error_reduction_bps_squared"],
                ]
            )
    intro = "Both constants use December 2 labels only. Mean matches squared-error fitting; median matches absolute-error fitting. All parent forecasts and December 3–4 opportunities remain. This control was added after the parent result was inspected."
    md = (
        "# Training-only constant controls\n\n**Retrospective diagnostic · DO_NOT_DEPLOY**\n\n"
        + intro
        + "\n\n"
    )
    md += (
        "Constants (bps): mean `"
        + r["constants"]["training_mean"]
        + "`; median `"
        + r["constants"]["training_median"]
        + "`.\n\n"
    )

    def table(h, rows):
        return (
            "| "
            + " | ".join(h)
            + " |\n|"
            + "---|" * len(h)
            + "\n"
            + "".join("| " + " | ".join(row) + " |\n" for row in rows)
        )

    md += (
        table(headers, rows)
        + "\n## Exact MSE accounting, displayed rounded\n\nMSE reduction = squared-bias contribution + centered-error contribution. This is an empirical identity, not a causal explanation.\n\n"
        + table(dheaders, decomposition)
    )
    md += (
        "\nFinding: `"
        + r["finding"]
        + "`. Parent failure and DO_NOT_DEPLOY remain unchanged.\n\n"
        + "\n".join("- " + v for v in LIMITS)
        + "\n"
    )

    def htmltable(h, rows):
        return (
            '<div class="scroll" tabindex="0"><table><thead><tr>'
            + "".join("<th>" + escape(v) + "</th>" for v in h)
            + "</tr></thead><tbody>"
            + "".join(
                "<tr>" + "".join("<td>" + escape(v) + "</td>" for v in row) + "</tr>"
                for row in rows
            )
            + "</tbody></table></div>"
        )

    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Training-only constant controls</title><style>'
        + parent.models.trial.STYLE
        + "</style><h1>Training-only constant controls</h1><p><strong>Retrospective diagnostic · DO_NOT_DEPLOY</strong></p><p>"
        + escape(intro)
        + "</p><p>Constants (bps): mean "
        + escape(r["constants"]["training_mean"])
        + ", median "
        + escape(r["constants"]["training_median"])
        + ".</p>"
        + htmltable(headers, rows)
        + "<h2>Exact MSE accounting, displayed rounded</h2><p>MSE reduction = squared-bias contribution + centered-error contribution. Empirical identity only; no causal explanation.</p>"
        + htmltable(dheaders, decomposition)
        + "<p>Finding: "
        + escape(r["finding"])
        + ". Parent failure and DO_NOT_DEPLOY remain unchanged.</p><ul>"
        + "".join("<li>" + escape(v) + "</li>" for v in LIMITS)
        + "</ul></html>"
    )
    return md, page


def generated(inputs):
    rows, r = calculate(inputs)
    md, page = render(r)
    fields = (
        "date",
        "opportunity_id",
        "decision_time_ms",
        "target_bps",
        *[p + "_prediction_bps" for p in POLICIES],
    )
    return {
        **inputs,
        "recipe.json": core.encoded(RECIPE),
        "predictions.csv": parent.models.csv_bytes(rows, fields),
        "result.json": core.encoded(r),
        "README.md": md.encode(),
        "report.html": page.encode(),
    }


def write(out):
    expected = generated(source_inputs())
    out = Path(out)
    require(not out.exists())
    out.mkdir(parents=True, mode=0o700)
    for name, raw in expected.items():
        with (out / name).open("xb") as stream:
            stream.write(raw)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return verify(out)


def verify(out):
    expected = generated(source_inputs())
    out = Path(out)
    require(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()} == set(expected) | {"checksums.json"}
    )
    raw = {p.name: parent.execution.forecast_execution.read(p, 8000000) for p in out.iterdir()}
    require(
        core.strict_json(raw["checksums.json"])
        == {
            name: parent.execution.forecast_packet.digest(value)
            for name, value in raw.items()
            if name != "checksums.json"
        }
    )
    require(all(raw[name] == value for name, value in expected.items()))
    return core.strict_json(raw["result.json"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("write", "verify"))
    parser.add_argument("--out", required=True, type=Path)
    a = parser.parse_args(argv)
    try:
        (write if a.mode == "write" else verify)(a.out)
        print("VERIFIED_RETROSPECTIVE_CONSTANT_CONTROLS; no advancement or deployment authorized.")
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        RecursionError,
        UnicodeError,
    ):
        print(
            "BLOCKED_CONSTANT_CONTROLS: original parent and training-only control arithmetic must verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

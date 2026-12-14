"""Fixed chronological development ablation on inspected source-derived features."""

import argparse
from base64 import b64decode
import csv
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from html import escape
import io
from pathlib import Path

from research.bot import core, prelabel_models as models
from research.bot import released_execution as execution, source_model_features as features

PUBLICATION = core.ROOT / "reports/retained_model_ablation_20261214"
DAYS = tuple(execution.DAYS)
POLICIES = ("zero", "local", "cross_venue")
TARGET_FIELDS = ("opportunity_id", "decision_time_ms", "target_bps")
RECIPE = dict(
    kind="RETAINED_CHRONOLOGICAL_DEVELOPMENT_ABLATION_V1",
    question="Does adding Binance momentum improve five-second OKX return forecasts over local-only features and zero?",
    train_dates=[DAYS[0]],
    evaluation_dates=list(DAYS[1:]),
    refit_on_evaluation=False,
    model_recipe={
        k: models.RECIPE[k]
        for k in (
            "baseline_features",
            "candidate_features",
            "ridge_penalty",
            "intercept_penalized",
            "scaling",
            "prediction_rounding",
        )
    },
    target="Original archived five-second OKX midpoint-return label, unchanged",
    primary_metric="mae_bps",
    descriptive_screen="Cross-venue MAE must be strictly lower than both controls in each evaluation session; pooled means cannot override a session failure",
    error_arithmetic="Exact paired errors before display rounding",
    controls=list(POLICIES),
    eligibility="Complete original 130-point calendar per date; any missing input blocks the benchmark, never pairwise deletion",
    inference="None: inspected dates, overlapping labels and only two short evaluation sessions",
    independent_holdout=False,
    enrollment_authorized=False,
)
LIMITS = [
    "Retrospective development on the same three already-inspected 130-second calendars. All dates, including evaluation dates, were inspected before this recipe was introduced; chronological separation does not make them an untouched holdout.",
    "One fixed local ridge model and one fixed augmented ridge model are fitted on December 2 only. Both use identical training targets, intercept treatment, physical scaling and ridge=1; only the candidate adds Binance momentum. No parameter search, evaluation refit, clipping or favorable-date selection.",
    "The 130 training rows and 260 later-date evaluation rows are overlapping five-second labels on one-second grids. They are not independent trades, full trading days or independent replications. No p-values, confidence intervals, Sharpe, drawdown or population conclusion are supplied.",
    "Original source-feature witnesses and archived labels are verified through their parent artifacts. This report recomputes their derived arithmetic; proving raw-line membership and selection requires the separate original-archive CI replay.",
    "Original writer clocks reset by session. Date order defines the declared development split; no cross-session monotonic-clock comparison or independently authenticated UTC chronology is claimed. No historical model-ready, feature-delivery or forecast-delivery timestamps are invented.",
    "These forecasts are calculated offline now, not recovered live predictions. Model fitting and descriptive forecast errors do not establish fill quality or fee-adjusted profitability. No new-policy P&L is calculated from these inspected data.",
    "A descriptive win over local-only can coexist with losing to zero. Both comparisons and both evaluation sessions remain visible; neither a favorable mean nor this report can authorize advancement.",
    "The original campaign remains OBSERVED_BENCHMARK_FAILURE / DO_NOT_DEPLOY. This new, unregistered feature/model recipe does not replace its original models or verdict. Fresh evaluation, target execution calibration and a qualified collection host remain required.",
]


def require(ok):
    if not ok:
        raise ValueError("Retained model development evidence did not verify")


def number(value):
    require(type(value) is str and len(value) <= 128)
    try:
        decimal = Decimal(value)
        require(
            decimal.is_finite() and -30 <= decimal.as_tuple().exponent <= 6 and abs(decimal) <= 1000
        )
        return Fraction(decimal)
    except InvalidOperation:
        raise ValueError("Invalid development number") from None


def exported(value):
    return models.forecast([[str(value.numerator), str(value.denominator)]], [Fraction(1)])


def rows(raw):
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))


def source_inputs():
    features.verify(features.PUBLICATION)
    execution.verify(execution.PUBLICATION)
    result = {}
    for day in DAYS:
        packet = core.strict_json((execution.PUBLICATION / (day + "-packet.json")).read_bytes())
        data = b64decode(packet["inputs"]["csv_base64"], validate=True)
        metadata = core.strict_json(b64decode(packet["inputs"]["metadata_base64"], validate=True))
        require(metadata["horizon_ms"] == 5000)
        archived = rows(data)
        require(len(archived) == 130 and all(r["eligible"] == "1" for r in archived))
        result[day + "-features.csv"] = (
            features.PUBLICATION / (day + "-features.csv")
        ).read_bytes()
        result[day + "-targets.csv"] = models.csv_bytes(
            [{k: r[k] for k in TARGET_FIELDS} for r in archived], TARGET_FIELDS
        )
    return result


def aligned(inputs):
    result = {}
    for day, context in features.contexts().items():
        fs = rows(inputs[day + "-features.csv"])
        ys = rows(inputs[day + "-targets.csv"])
        calendar = context["calendar"]
        times = range(calendar["start_ms"], calendar["end_ms"], calendar["grid_ms"])
        require(len(fs) == len(ys) == len(times) == 130)
        joined = []
        for f, y, t in zip(fs, ys, times, strict=True):
            require(set(f) == set(features.FIELDS) and set(y) == set(TARGET_FIELDS))
            require(f["opportunity_id"] == y["opportunity_id"] == f"writer-{t}")
            require(f["decision_time_ms"] == y["decision_time_ms"] == str(t))
            require(f["decision_status"] == "AVAILABLE" and f["missing_reason"] == "")
            require(
                int(f["max_source_available_ns"])
                < int(f["information_cutoff_ns"])
                < t * execution.NS
            )
            joined.append((f, number(y["target_bps"])))
        result[day] = joined
    return result


def fit(training):
    require(len(training) == 130)
    x = [models.inputs(f) for f, _ in training]
    y = [target for _, target in training]
    return dict(local=models.solve([r[:3] for r in x], y), cross_venue=models.solve(x, y))


def predict(weights, feature):
    """The predictor accepts features only; evaluation labels cannot reach fitting."""
    x = models.inputs(feature)
    return dict(
        zero="0.000000000000",
        local=models.forecast(weights["local"], x[:3]),
        cross_venue=models.forecast(weights["cross_venue"], x),
    )


def metrics(records):
    require(bool(records))
    means, exact_mae = {}, {}
    for policy in POLICIES:
        errors = [number(r[policy + "_prediction_bps"]) - number(r["target_bps"]) for r in records]
        exact_mae[policy] = sum(map(abs, errors), Fraction()) / len(errors)
        means[policy] = dict(
            mae_bps=exported(exact_mae[policy]),
            mse_bps_squared=exported(sum((e * e for e in errors), Fraction()) / len(errors)),
        )
    delta_local = exact_mae["local"] - exact_mae["cross_venue"]
    delta_zero = exact_mae["zero"] - exact_mae["cross_venue"]
    return dict(
        opportunities=len(records),
        metrics=means,
        cross_venue_mae_reduction_vs_local_bps=exported(delta_local),
        cross_venue_mae_reduction_vs_zero_bps=exported(delta_zero),
        observed_beats_both=delta_local > 0 and delta_zero > 0,
    )


def methods():
    result = {
        **features.methods(),
        **execution.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
    }
    for parent in (features.PUBLICATION, execution.PUBLICATION):
        for p in parent.iterdir():
            require(p.is_file() and not p.is_symlink())
            result[str(p.relative_to(core.ROOT))] = core.sha(p)
    return result


def calculate(inputs):
    joined = aligned(inputs)
    weights = fit(joined[DAYS[0]])
    model = dict(
        kind="RETAINED_DEVELOPMENT_MODEL_PAIR_V1",
        recipe=RECIPE,
        coefficients=weights,
        training_date=DAYS[0],
        training_rows=130,
        training_inputs_sha256={
            name: execution.forecast_packet.digest(raw)
            for name, raw in inputs.items()
            if name.startswith(DAYS[0])
        },
        live_delivery_claimed=False,
    )
    model_id = execution.forecast_packet.digest(core.encoded(model))
    evaluation, sessions = [], {}
    for day in DAYS[1:]:
        records = []
        original_targets = rows(inputs[day + "-targets.csv"])
        for (f, _), original_target in zip(joined[day], original_targets, strict=True):
            prediction = predict(weights, f)
            records.append(
                dict(
                    date=day,
                    opportunity_id=f["opportunity_id"],
                    decision_time_ms=f["decision_time_ms"],
                    target_bps=original_target["target_bps"],
                    **{p + "_prediction_bps": v for p, v in prediction.items()},
                )
            )
        sessions[day] = metrics(records)
        evaluation.extend(records)
    result = dict(
        kind="RETAINED_MODEL_DEVELOPMENT_ABLATION_V1",
        recipe=RECIPE,
        model_id=model_id,
        training_rows=130,
        evaluation_rows=len(evaluation),
        sessions=sessions,
        combined=metrics(evaluation),
        finding="DESCRIPTIVE_BOTH_CONTROLS_CLEARED"
        if all(s["observed_beats_both"] for s in sessions.values())
        else "DESCRIPTIVE_BENCHMARK_FAILURE",
        trading_decision="DO_NOT_DEPLOY",
        independent_holdout=False,
        historical_model_delivery_authenticated=False,
        new_market_observations=0,
        account_actions_performed=0,
        advancement_authorized=False,
        deployment_authorized=False,
        methods=methods(),
        limitations=LIMITS,
    )
    return model, evaluation, result


def render(r):
    table = []
    for label, s in [*r["sessions"].items(), ("Combined (descriptive)", r["combined"])]:
        table.append(
            [
                label,
                str(s["opportunities"]),
                *[s["metrics"][p]["mae_bps"] for p in POLICIES],
                s["cross_venue_mae_reduction_vs_local_bps"],
                s["cross_venue_mae_reduction_vs_zero_bps"],
            ]
        )
    headers = [
        "Evaluation session",
        "N",
        "Zero MAE (bps)",
        "Local MAE (bps)",
        "Cross-venue MAE (bps)",
        "Reduction vs local (bps)",
        "Reduction vs zero (bps)",
    ]
    intro = "Fit on December 2 only; evaluate both fixed models on every December 3–4 opportunity. Already-inspected data: retrospective development, not an untouched holdout. Positive reduction means lower descriptive error."
    md = (
        "# Retained-data model ablation\n\n**Development only · DO_NOT_DEPLOY**\n\n"
        + intro
        + "\n\n"
    )
    md += (
        "| "
        + " | ".join(headers)
        + " |\n|"
        + "---|" * len(headers)
        + "\n"
        + "".join("| " + " | ".join(row) + " |\n" for row in table)
    )
    md += (
        "\nFinding: `"
        + r["finding"]
        + "`. This is a descriptive comparison, not statistical significance or profitability.\n\n"
        + "\n".join("- " + v for v in LIMITS)
        + "\n"
    )
    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Retained model development ablation</title><style>'
        + models.trial.STYLE
        + "</style><h1>Retained-data model ablation</h1><p><strong>Development only · DO_NOT_DEPLOY</strong></p><p>"
        + escape(intro)
        + '</p><div class="scroll" tabindex="0"><table><thead><tr>'
        + "".join("<th>" + escape(h) + "</th>" for h in headers)
        + "</tr></thead><tbody>"
        + "".join(
            "<tr>" + "".join("<td>" + escape(v) + "</td>" for v in row) + "</tr>" for row in table
        )
        + "</tbody></table></div><p>Finding: "
        + escape(r["finding"])
        + ". No inference or profitability claim.</p><ul>"
        + "".join("<li>" + escape(v) + "</li>" for v in LIMITS)
        + "</ul></html>"
    )
    return md, page


def generated(inputs):
    model, evaluation, result = calculate(inputs)
    md, page = render(result)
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
        "model.json": core.encoded(model),
        "predictions.csv": models.csv_bytes(evaluation, fields),
        "result.json": core.encoded(result),
        "README.md": md.encode(),
        "report.html": page.encode(),
    }


def write(out):
    inputs = source_inputs()
    out = Path(out)
    require(not out.exists())
    out.mkdir(parents=True, mode=0o700)
    for name, raw in generated(inputs).items():
        with (out / name).open("xb") as stream:
            stream.write(raw)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return verify(out)


def verify(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    expected = generated(source_inputs())
    require({p.name for p in out.iterdir()} == set(expected) | {"checksums.json"})
    raw = {p.name: execution.forecast_execution.read(p, 8000000) for p in out.iterdir()}
    require(
        core.strict_json(raw["checksums.json"])
        == {
            name: execution.forecast_packet.digest(value)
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
        print("VERIFIED_RETAINED_DEVELOPMENT_ONLY; no advancement or deployment authorized.")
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
            "BLOCKED_RETAINED_MODEL_ABLATION: source inputs and fixed development recipe must verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

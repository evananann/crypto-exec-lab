"""Development-only fill prior and later-cohort diagnostics on a declared clock split."""

import argparse
import copy
from decimal import Decimal, localcontext
import hashlib
from html import escape
from pathlib import Path

from research.bot import core, maker_fill_calibration as calibration

lifecycle = calibration.lifecycle
require = calibration.require
BASE = Path(__file__).with_name("examples")
PLAN = BASE / "maker-development-split.json"
PREDICTIONS = BASE / "maker-development-predictions-synthetic.json"
LIFECYCLE = BASE / "maker-development-lifecycle-synthetic.json"


def fit(prefix):
    """Only this prefix, never evaluation observations, enters the baseline fit."""
    summary = lifecycle.evaluate(prefix)
    if summary["status"] != "LIFECYCLE_RECONCILED":
        return None, summary["status"]
    intents = {e["order_id"]: e for e in prefix["events"] if e["kind"] == "intent"}
    terminals = {e["order_id"]: e for e in prefix["events"] if e["kind"] == "terminal"}
    fractions = [
        lifecycle.number(terminals[i]["accFillSz"]) / lifecycle.number(intents[i]["sz"], True)
        for i in prefix["declared_order_ids"]
    ]
    n = len(fractions)
    return dict(
        orders=n,
        probability_any_fill=sum((Decimal(int(f > 0)) for f in fractions), Decimal(0)) / n,
        expected_fill_fraction=sum(fractions, Decimal(0)) / n,
    ), summary["status"]


def evaluate(plan, predictions, source):
    with localcontext() as context:
        context.prec = 80
        return _evaluate(plan, predictions, source)


def _evaluate(plan, predictions, source):
    calibration.fields(
        plan, "schema_version family session_id clock split_local_ns baseline primary_metric"
    )
    require(type(plan["schema_version"]) is int and plan["schema_version"] == 1)
    require(
        plan["family"] == "maker_development_prior_v1"
        and plan["baseline"] == "empirical_development_rate_and_mean_fraction"
        and plan["primary_metric"] == "brier_any_fill"
    )
    require(plan["session_id"] == source["session_id"] and plan["clock"] == source["clock"])
    split = lifecycle.stamp(plan["split_local_ns"])
    # Full reconciliation prevents missing late fills from becoming convenient
    # zero outcomes. It does not make the retrospective split a genuine holdout.
    reconciled = lifecycle.evaluate(source)
    calibration.fields(
        predictions,
        "schema_version family evidence_kind environment clock session_id instrument primary_metric target predictions",
    )
    require(type(predictions["schema_version"]) is int and predictions["schema_version"] == 1)
    require(
        predictions["family"] == "maker_terminal_fill_calibration_v1"
        and predictions["primary_metric"] == "brier_any_fill"
        and predictions["target"] == "eventual_terminal_fill_under_recorded_actions"
    )
    require(
        all(
            predictions[k] == source[k]
            for k in ("evidence_kind", "environment", "clock", "session_id")
        )
    )
    require(predictions["instrument"] == source["instrument_metadata"]["instId"])
    result = dict(
        status="NOT_SCORABLE_INCOMPLETE_LIFECYCLE",
        evidence_kind=source["evidence_kind"],
        primary_metric="brier_any_fill",
        protocol_status="DECLARED_SPLIT_NOT_REGISTERED",
        split_local_ns=split,
        declared_orders=reconciled["declared_orders"],
        development_orders=None,
        evaluation_orders=None,
        scored_evaluation_orders=0,
        development_lifecycle_status=None,
        development_prior=None,
        scores=None,
        primary_error_reduction_vs_development_prior=None,
        evaluation_diagnostics=None,
        source_lifecycle_status=reconciled["status"],
        source_missing_evidence=reconciled["missing_evidence"],
        out_of_time_validation_established=False,
        split_frozen_before_outcomes_verified=False,
        source_authentication_verified=False,
        prediction_creation_time_verified=False,
        statistical_inference_performed=False,
        candidate_selected=False,
        execution_model_validated=False,
        formal_conclusion_authorized=False,
        economic_value_established=False,
        deployment_authorized=False,
        new_observations_acquired=0,
        orders_submitted=0,
        scope="A declared same-session development/evaluation split, not authenticated or untouched holdout evidence. Development candidate forecasts are neither required nor used. Every declared order belongs to a cohort by intent time; ties at the split are rejected. Evaluation predictions must be strictly after the split and before their intents. The learned constant uses only a mechanically reconciled event prefix received strictly before the split. Late duplicate notifications may reconcile in the full export but cannot introduce new training information. All later evaluation orders, including rejections, remain in the scoring denominator. Labels, policy actions and forecast errors are never used to pick a boundary or tune the prior here; caller boundary selection and forecast timing remain unverified. The target remains eventual terminal fill under recorded actions, not a fixed-horizon or counterfactual execution effect. No independence, inference, portfolio profit, promotion or deployment is established.",
    )
    if reconciled["status"] != "LIFECYCLE_RECONCILED":
        return result
    intents = {e["order_id"]: e for e in source["events"] if e["kind"] == "intent"}
    require(all(e["local_ns"] != split for e in intents.values()))
    development = [i for i in source["declared_order_ids"] if intents[i]["local_ns"] < split]
    evaluation = [i for i in source["declared_order_ids"] if intents[i]["local_ns"] > split]
    result.update(development_orders=len(development), evaluation_orders=len(evaluation))
    if not development or not evaluation:
        result["status"] = "NOT_SCORABLE_EMPTY_SPLIT"
        return result
    evaluation_set = set(evaluation)
    evaluation_source = copy.deepcopy(source)
    evaluation_source["declared_order_ids"] = evaluation
    evaluation_source["events"] = [
        copy.deepcopy(e) for e in source["events"] if e["order_id"] in evaluation_set
    ]
    parent = calibration.evaluate(predictions, evaluation_source)
    require(parent["scores"] is not None)
    by_id = {p["order_id"]: p for p in predictions["predictions"]}
    require(all(by_id[i]["local_prediction_ns"] > split for i in evaluation))
    prefix = copy.deepcopy(source)
    prefix["declared_order_ids"] = development
    prefix["events"] = [copy.deepcopy(e) for e in source["events"] if e["local_ns"] < split]
    require(all(e["order_id"] in development for e in prefix["events"]))
    try:
        prior, prefix_status = fit(prefix)
    except calibration.ERRORS:
        prior, prefix_status = None, "INCONSISTENT_PREFIX"
    result["development_lifecycle_status"] = prefix_status
    if prior is None:
        result["status"] = "NOT_SCORABLE_DEVELOPMENT_NOT_CLOSED"
        return result
    result["development_prior"] = {
        k: calibration.text(v) if isinstance(v, Decimal) else v for k, v in prior.items()
    }
    rows = list(zip(evaluation, parent["order_diagnostics"]))
    original_index = {
        identifier: index + 1 for index, identifier in enumerate(source["declared_order_ids"])
    }
    values = {k: [] for k in ("candidate", "development_prior", "zero_fill", "full_fill")}
    diagnostics = []
    lot = lifecycle.number(source["instrument_metadata"]["lotSz"], True)
    for identifier, row in rows:
        actual = Decimal(row["observed_any_fill"])
        fraction = Decimal(row["observed_fill_fraction"])
        candidate = by_id[identifier]
        forecasts = (
            (
                "candidate",
                calibration.probability(candidate["probability_any_fill"]),
                calibration.probability(candidate["expected_fill_fraction"]),
            ),
            ("development_prior", prior["probability_any_fill"], prior["expected_fill_fraction"]),
            ("zero_fill", Decimal(0), Decimal(0)),
            ("full_fill", Decimal(1), Decimal(1)),
        )
        coherent = {}
        for name, p, f in forecasts:
            values[name].append(((p - actual) ** 2, abs(f - fraction), f - fraction))
            coherent[name] = p * lot / lifecycle.number(intents[identifier]["sz"], True) <= f <= p
        diagnostics.append(
            dict(
                order_index=original_index[identifier],
                terminal_state=row["terminal_state"],
                observed_any_fill=row["observed_any_fill"],
                observed_fill_fraction=row["observed_fill_fraction"],
                model_coherence=coherent,
            )
        )
    n = len(rows)
    scores = {
        name: dict(
            brier_any_fill=calibration.text(sum((v[0] for v in items), Decimal(0)) / n),
            mae_fill_fraction=calibration.text(sum((v[1] for v in items), Decimal(0)) / n),
            signed_fill_fraction_bias=calibration.text(sum((v[2] for v in items), Decimal(0)) / n),
        )
        for name, items in values.items()
    }
    result.update(
        status="SYNTHETIC_DEVELOPMENT_BASELINE_MECHANICS_ONLY"
        if source["evidence_kind"] == "synthetic"
        else "UNVERIFIED_DEVELOPMENT_BASELINE_DIAGNOSTICS",
        scores=scores,
        scored_evaluation_orders=n,
        evaluation_diagnostics=diagnostics,
        primary_error_reduction_vs_development_prior=calibration.text(
            Decimal(scores["development_prior"]["brier_any_fill"])
            - Decimal(scores["candidate"]["brier_any_fill"])
        ),
    )
    return result


def methods():
    return dict(
        calibration.methods(),
        **{str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))},
    )


def calculate(plan_path, predictions_path, source_path):
    paths = dict(
        plan=Path(plan_path), predictions=Path(predictions_path), lifecycle=Path(source_path)
    )
    bodies = {k: calibration.read(p) for k, p in paths.items()}
    require(len(bodies["plan"]) <= 16384)
    bindings = methods()
    result = evaluate(*(core.strict_json(bodies[k]) for k in ("plan", "predictions", "lifecycle")))
    require(
        all(calibration.read(paths[k]) == v for k, v in bodies.items()) and bindings == methods()
    )
    result.update(
        input_sha256={k: hashlib.sha256(v).hexdigest() for k, v in bodies.items()}, methods=bindings
    )
    return result


def render(r):
    text = "# Development-only fill benchmark\n\n**" + r["status"] + "**\n\n" + r["scope"] + "\n\n"
    text += f"Declared orders: {r['declared_orders']}; development: {r['development_orders']}; evaluation: {r['evaluation_orders']}; scored evaluation: {r['scored_evaluation_orders']}.\n\n"
    if r["scores"] is not None:
        text += "The prior is an empirical constant, not a model tuned on evaluation labels. Lower supplied-cohort error is descriptive only.\n\n| Model/control | Evaluation Brier error | Evaluation fraction MAE |\n|---|---:|---:|\n"
        for name, s in r["scores"].items():
            text += f"| {name} | {float(s['brier_any_fill']):.6f} | {float(s['mae_fill_fraction']):.6f} |\n"
    text += "\n```json\n" + core.encoded(r).decode() + "```\n"
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Development fill benchmark</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def run(plan, predictions, source, out):
    out = Path(out)
    r = calculate(plan, predictions, source)
    if r["evidence_kind"] != "synthetic":
        require(not out.resolve().is_relative_to(core.ROOT))
    for p in (Path(plan), Path(predictions), Path(source)):
        if (p.parent / "checksums.json").exists():
            require(not out.resolve().is_relative_to(p.parent.resolve()))
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    core.save(out / "result.json", r)
    md, html = render(r)
    (out / "report.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(plan, predictions, source, folder):
    folder = Path(folder)
    names = {"result.json", "report.md", "report.html"}
    require(
        folder.is_dir()
        and not folder.is_symlink()
        and {p.name for p in folder.iterdir()} == names | {"checksums.json"}
    )
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= 8 * lifecycle.MAX_BYTES
            for p in folder.iterdir()
        )
    )
    inventory = core.strict_json((folder / "checksums.json").read_bytes())
    require(
        set(inventory) == names and all(core.sha(folder / k) == v for k, v in inventory.items())
    )
    r = calculate(plan, predictions, source)
    require(r == core.strict_json((folder / "result.json").read_bytes()))
    md, html = render(r)
    require(
        md == (folder / "report.md").read_text() and html == (folder / "report.html").read_text()
    )
    return r


def example():
    return calculate(PLAN, PREDICTIONS, LIFECYCLE)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--predictions", type=Path, required=True)
    p.add_argument("--lifecycle", type=Path, required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--verify", type=Path)
    a = p.parse_args()
    try:
        r = (
            verify(a.plan, a.predictions, a.lifecycle, a.verify)
            if a.verify
            else run(a.plan, a.predictions, a.lifecycle, a.out)
        )
        print(r["status"])
        return 0
    except calibration.ERRORS:
        print(
            "BLOCKED_DEVELOPMENT_BENCHMARK: declared split, complete matching inputs and private output are required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

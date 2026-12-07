"""Score declared pre-intent terminal-fill predictions against reconciled demo orders."""

import argparse
from decimal import Decimal, localcontext
from html import escape
from pathlib import Path

from research.bot import core, maker_lifecycle as lifecycle

EXAMPLE = Path(__file__).with_name("examples") / "maker-fill-predictions-synthetic.json"
LIFECYCLE = Path(__file__).with_name("examples") / "maker-lifecycle-synthetic.json"
require = lifecycle.require
ERRORS = (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError)


def fields(value, names):
    require(isinstance(value, dict) and set(value) == set(names.split()))


def probability(value):
    number = lifecycle.number(value)
    require(0 <= number <= 1)
    return number


def text(value):
    return format(value, "f")


def evaluate(predictions, source):
    with localcontext() as context:
        context.prec = 80
        return _evaluate(predictions, source)


def _evaluate(predictions, source):
    # Reconcile the complete export first, including duplicate notifications,
    # native contract units, rejections and terminal-before-fill receipt races.
    reconciled = lifecycle.evaluate(source)
    fields(
        predictions,
        "schema_version family evidence_kind environment clock session_id instrument primary_metric target predictions",
    )
    require(type(predictions["schema_version"]) is int and predictions["schema_version"] == 1)
    require(predictions["family"] == "maker_terminal_fill_calibration_v1")
    require(
        predictions["primary_metric"] == "brier_any_fill"
        and predictions["target"] == "eventual_terminal_fill_under_recorded_actions"
    )
    require(
        all(
            predictions[k] == source[k]
            for k in ("evidence_kind", "environment", "clock", "session_id")
        )
    )
    require(predictions["instrument"] == source["instrument_metadata"]["instId"])
    rows = predictions["predictions"]
    require(isinstance(rows, list) and len(rows) == len(source["declared_order_ids"]))
    by_id = {}
    for p in rows:
        fields(p, "order_id local_prediction_ns probability_any_fill expected_fill_fraction")
        identifier = lifecycle.identifier(p["order_id"])
        require(identifier not in by_id)
        lifecycle.stamp(p["local_prediction_ns"])
        probability(p["probability_any_fill"])
        probability(p["expected_fill_fraction"])
        by_id[identifier] = p
    require(set(by_id) == set(source["declared_order_ids"]))
    intents = {e["order_id"]: e for e in source["events"] if e["kind"] == "intent"}
    terminals = {e["order_id"]: e for e in source["events"] if e["kind"] == "terminal"}
    for identifier, intent in intents.items():
        # Strictly before, not a coarse-clock tie. This is a declared-clock
        # consistency check, not authentication of when the file was produced.
        require(by_id[identifier]["local_prediction_ns"] < intent["local_ns"])
    result = dict(
        status="NOT_SCORABLE_INCOMPLETE_LIFECYCLE",
        evidence_kind=source["evidence_kind"],
        instrument=predictions["instrument"],
        primary_metric="brier_any_fill",
        target=predictions["target"],
        declared_orders=len(by_id),
        scored_orders=0,
        lifecycle_status=reconciled["status"],
        missing_evidence=reconciled["missing_evidence"],
        duplicate_fill_notifications=reconciled["duplicate_fill_reports"],
        scores=None,
        reliability_bins=None,
        order_diagnostics=None,
        coherence_violations=None,
        raw_source_authentication_verified=False,
        prediction_creation_time_verified=False,
        out_of_time_validation_established=False,
        statistical_inference_performed=False,
        execution_model_validated=False,
        economic_value_established=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        orders_submitted=0,
        new_observations_acquired=0,
        scope="Equal-weight descriptive errors over every declared order, including rejected submissions. Target is eventual terminal fill under the recorded submission/cancellation behavior, not fill by a fixed horizon, cancel effectiveness, queue identification, counterfactual savings or PnL. Original lifecycle reconciliation includes unique fills across the whole export; a late notification is not a late venue execution. Strict pre-intent timestamps and session IDs are caller declarations, not proof that forecasts were frozen before outcomes or genuinely out of time. Completeness/authenticity of native exports and supplied metadata remain unverified. No fitting, candidate selection, intervals or deployment clearance. Internal coherence flags never remove an order from scoring.",
    )
    if reconciled["status"] != "LIFECYCLE_RECONCILED":
        return result
    diagnostics = []
    bins = [[] for _ in range(5)]
    scores = {k: [] for k in ("candidate", "zero_fill", "full_fill")}
    incoherent = 0
    lot = lifecycle.number(source["instrument_metadata"]["lotSz"], positive=True)
    for index, identifier in enumerate(source["declared_order_ids"]):
        p, intent, terminal = by_id[identifier], intents[identifier], terminals[identifier]
        fraction = lifecycle.number(terminal["accFillSz"]) / lifecycle.number(
            intent["sz"], positive=True
        )
        actual = Decimal(int(fraction > 0))
        predicted = probability(p["probability_any_fill"])
        expected = probability(p["expected_fill_fraction"])
        # For a coherent joint model: p * minimum positive fill fraction <= E[F] <= p.
        coherent = (
            predicted * lot / lifecycle.number(intent["sz"], positive=True) <= expected <= predicted
        )
        incoherent += not coherent
        for name, prob, frac in (
            ("candidate", predicted, expected),
            ("zero_fill", Decimal(0), Decimal(0)),
            ("full_fill", Decimal(1), Decimal(1)),
        ):
            scores[name].append(((prob - actual) ** 2, abs(frac - fraction), frac - fraction))
        bins[min(4, int(predicted * 5))].append((predicted, actual))
        diagnostics.append(
            dict(
                order_index=index + 1,
                terminal_state=terminal["state"],
                declared_prediction_lead_ns=intent["local_ns"] - p["local_prediction_ns"],
                predicted_any_fill_probability=text(predicted),
                expected_fill_fraction=text(expected),
                observed_any_fill=int(actual),
                observed_fill_fraction=text(fraction),
                brier_error=text((predicted - actual) ** 2),
                fill_fraction_absolute_error=text(abs(expected - fraction)),
                internally_coherent=coherent,
            )
        )
    n = len(by_id)
    aggregate = {
        name: dict(
            brier_any_fill=text(sum((v[0] for v in values), Decimal(0)) / n),
            mae_fill_fraction=text(sum((v[1] for v in values), Decimal(0)) / n),
            signed_fill_fraction_bias=text(sum((v[2] for v in values), Decimal(0)) / n),
        )
        for name, values in scores.items()
    }
    reliability = []
    for index, values in enumerate(bins):
        reliability.append(
            dict(
                lower_probability=text(Decimal(index) / 5),
                upper_probability=text(Decimal(index + 1) / 5),
                upper_inclusive=index == 4,
                orders=len(values),
                mean_predicted_probability=None
                if not values
                else text(sum((v[0] for v in values), Decimal(0)) / len(values)),
                observed_any_fill_rate=None
                if not values
                else text(sum((v[1] for v in values), Decimal(0)) / len(values)),
            )
        )
    result.update(
        status="SYNTHETIC_FILL_CALIBRATION_MECHANICS_ONLY"
        if source["evidence_kind"] == "synthetic"
        else "UNVERIFIED_FILL_PREDICTION_DIAGNOSTICS",
        scored_orders=n,
        rejected_orders=reconciled["terminal_states"].get("rejected", 0),
        scores=aggregate,
        reliability_bins=reliability,
        order_diagnostics=diagnostics,
        coherence_violations=incoherent,
    )
    return result


def read(path):
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= lifecycle.MAX_BYTES)
    return path.read_bytes()


def methods():
    return {
        str(p.relative_to(core.ROOT)): core.sha(p)
        for p in (Path(__file__), Path(lifecycle.__file__), Path(core.__file__))
    }


def calculate(prediction_path, lifecycle_path):
    p, s = read(prediction_path), read(lifecycle_path)
    bindings = methods()
    r = evaluate(core.strict_json(p), core.strict_json(s))
    require(read(prediction_path) == p and read(lifecycle_path) == s and methods() == bindings)
    import hashlib

    r.update(
        input_sha256=dict(
            predictions=hashlib.sha256(p).hexdigest(), lifecycle=hashlib.sha256(s).hexdigest()
        ),
        methods=bindings,
    )
    return r


def render(r):
    body = (
        "# Maker terminal-fill prediction diagnostics\n\n**"
        + r["status"]
        + "**\n\n"
        + r["scope"]
        + "\n\n"
    )
    body += f"Declared orders: {r['declared_orders']}. Scored: {r['scored_orders']}. Duplicate fill notifications reconciled: {r['duplicate_fill_notifications']}.\n\n"
    if r["scores"] is not None:
        body += "| Fixed model/control | Brier any-fill error | Fill-fraction MAE | Signed fraction bias |\n|---|---:|---:|---:|\n"
        for name, values in r["scores"].items():
            body += f"| {name} | {float(values['brier_any_fill']):.6f} | {float(values['mae_fill_fraction']):.6f} | {float(values['signed_fill_fraction_bias']):+.6f} |\n"
        body += "\nLower errors on these supplied orders do not prove calibration, generalization or economic value. Reliability bins are descriptive, with no population intervals. Empty bins remain unknown.\n\n"
    body += "```json\n" + core.encoded(r).decode() + "```\n"
    return (
        body,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Maker fill prediction diagnostics</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(body)
        + "</pre>",
    )


def run(predictions, source, out):
    out = Path(out)
    r = calculate(predictions, source)
    if r["evidence_kind"] != "synthetic":
        require(not out.resolve().is_relative_to(core.ROOT))
    for path in (Path(predictions), Path(source)):
        if (path.parent / "checksums.json").exists():
            require(not out.resolve().is_relative_to(path.parent.resolve()))
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    core.save(out / "result.json", r)
    md, html = render(r)
    (out / "report.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(predictions, source, folder):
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
    checks = core.strict_json((folder / "checksums.json").read_bytes())
    require(
        set(checks) == names and all(core.sha(folder / name) == sha for name, sha in checks.items())
    )
    r = calculate(predictions, source)
    require(r == core.strict_json((folder / "result.json").read_bytes()))
    md, html = render(r)
    require(
        md == (folder / "report.md").read_text() and html == (folder / "report.html").read_text()
    )
    return r


def example():
    return calculate(EXAMPLE, LIFECYCLE)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--predictions", type=Path, required=True)
    cli.add_argument("--lifecycle", type=Path, required=True)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--verify", type=Path)
    args = cli.parse_args()
    try:
        r = (
            verify(args.predictions, args.lifecycle, args.verify)
            if args.verify
            else run(args.predictions, args.lifecycle, args.out)
        )
        print(r["status"])
        return 0
    except ERRORS:
        print(
            "BLOCKED_CALIBRATION: matching bounded predictions, reconciled lifecycle and private fresh output are required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

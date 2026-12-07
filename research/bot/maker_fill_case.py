"""Private review, execution and checked recovery for supplied fill-forecast evidence."""

import argparse
from base64 import b64encode
import hashlib
from html import escape
from pathlib import Path

from research.bot import core, maker_fill_uncertainty as uncertainty

baseline = uncertainty.baseline
require = baseline.require
KEYS = ("plan", "split", "predictions", "lifecycle")
FILES = {k: k + ".json" for k in KEYS}
LIMITS = dict(plan=16384, split=16384, predictions=4000000, lifecycle=4000000)
QUESTION = "Do declared maker fill forecasts reduce evaluation Brier error versus a development-only prior?"
REVIEW_NAMES = set(FILES.values()) | {"request.json", "review.json"}
RESULT_NAMES = {"request.json", "result.json", "report.md", "report.html"}
ERRORS = baseline.calibration.ERRORS


def methods():
    return dict(
        uncertainty.methods(),
        **{str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))},
    )


def private_output(kind, out):
    if kind != "synthetic" and Path(out).resolve().is_relative_to(core.ROOT):
        raise core.StudyError(
            "PRIVATE_STORE_REQUIRED",
            "Use a private store outside the repository: restart with --store ../private-fill-store. Existing evidence is preserved.",
        )


def read(path, limit=4000000):
    data = baseline.calibration.read(Path(path))
    require(len(data) <= limit)
    return data


def inputs(folder):
    return {k: read(Path(folder) / FILES[k], LIMITS[k]) for k in KEYS}


def review(hypothesis, bodies):
    require(
        isinstance(hypothesis, str) and 1 <= len(hypothesis) <= 2000 and bool(hypothesis.strip())
    )
    require(isinstance(bodies, dict) and set(bodies) == set(KEYS))
    for k, body in bodies.items():
        require(isinstance(body, bytes) and 0 < len(body) <= LIMITS[k])
    values = {k: core.strict_json(v) for k, v in bodies.items()}
    plan, split, pred, source = (values[k] for k in KEYS)
    for v in values.values():
        require(
            isinstance(v, dict) and type(v["schema_version"]) is int and v["schema_version"] == 1
        )
    require(
        plan["family"] == "maker_fill_conditional_clock_bootstrap_v1"
        and split["family"] == "maker_development_prior_v1"
        and pred["family"] == "maker_terminal_fill_calibration_v1"
    )
    require(
        source["evidence_kind"] in ("synthetic", "user_supplied")
        and source["evidence_kind"] == pred["evidence_kind"]
    )
    require(pred["primary_metric"] == split["primary_metric"] == "brier_any_fill")
    require(pred["target"] == "eventual_terminal_fill_under_recorded_actions")
    require(split["baseline"] == "empirical_development_rate_and_mean_fraction")
    uncertainty.integer(plan["replications"], 100, 20000)
    uncertainty.integer(plan["seed"], 0, 2**32 - 1)
    require(source["environment"] == pred["environment"] == "demo")
    require(
        all(
            v["session_id"] == source["session_id"] and v["clock"] == "local_monotonic_ns"
            for v in values.values()
        )
    )
    require(pred["instrument"] == source["instrument_metadata"]["instId"] == "BTC-USDT-SWAP")
    require(
        isinstance(source["declared_order_ids"], list)
        and 0 < len(source["declared_order_ids"]) <= 1000
    )
    require(isinstance(source["events"], list) and len(source["events"]) <= 10000)
    require(isinstance(pred["predictions"], list) and len(pred["predictions"]) <= 1000)
    for k in ("calendar_start_ns", "calendar_end_ns", "block_ns"):
        baseline.lifecycle.stamp(plan[k])
    baseline.lifecycle.stamp(split["split_local_ns"])
    return dict(
        status="READY_FOR_HEADER_REVIEW",
        tested_question=QUESTION,
        hypothesis_context=hypothesis,
        evidence_kind=source["evidence_kind"],
        instrument=pred["instrument"],
        clock="local_monotonic_ns",
        primary_metric=pred["primary_metric"],
        target=pred["target"],
        baseline=split["baseline"],
        replications=plan["replications"],
        seed=plan["seed"],
        minimum_occupied_blocks=uncertainty.MIN_BLOCKS,
        declared_orders=len(source["declared_order_ids"]),
        declared_predictions=len(pred["predictions"]),
        split_local_ns=split["split_local_ns"],
        calendar={k: plan[k] for k in ("calendar_start_ns", "calendar_end_ns", "block_ns")},
        input_sha256={k: hashlib.sha256(v).hexdigest() for k, v in bodies.items()},
        methods=methods(),
        outcomes_evaluated=False,
        source_authentication_established=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        orders_submitted=0,
        scope="Header review only; full lifecycle, forecast coverage, split and clock-block checks run after review. Preparation freezes supplied bytes, not unseen data or authentic prediction creation time. The fixed question and eventual-terminal-fill target remain unchanged. User context does not generate a strategy. No orders, model fitting, evidence qualification or deployment permission.",
    )


def prepare(hypothesis, bodies, out):
    r = review(hypothesis, bodies)
    private_output(r["evidence_kind"], out)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    for k, data in bodies.items():
        (out / FILES[k]).write_bytes(data)
    core.save(out / "request.json", dict(schema_version=1, hypothesis_context=hypothesis))
    core.save(out / "review.json", r)
    core.save(out / "checksums.json", {name: core.sha(out / name) for name in REVIEW_NAMES})
    return r


def prepare_files(hypothesis, paths, out):
    require(isinstance(paths, dict) and set(paths) == set(KEYS))
    for path in paths.values():
        path = Path(path)
        if (path.parent / "checksums.json").exists():
            require(not Path(out).resolve().is_relative_to(path.parent.resolve()))
    return prepare(hypothesis, {k: read(paths[k], LIMITS[k]) for k in KEYS}, out)


def inventory(folder, names):
    folder = Path(folder)
    require(
        folder.is_dir()
        and not folder.is_symlink()
        and {p.name for p in folder.iterdir()} == names | {"checksums.json"}
    )
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= 4000000
            for p in folder.iterdir()
        )
    )
    receipts = core.strict_json(read(folder / "checksums.json", 16384))
    require(
        isinstance(receipts, dict)
        and set(receipts) == names
        and receipts == {k: core.sha(folder / k) for k in names}
    )
    return receipts


def verify_review(folder):
    folder = Path(folder)
    receipts = inventory(folder, REVIEW_NAMES)
    request = core.strict_json(read(folder / "request.json", 16384))
    baseline.calibration.fields(request, "schema_version hypothesis_context")
    require(type(request["schema_version"]) is int and request["schema_version"] == 1)
    r = review(request["hypothesis_context"], inputs(folder))
    require(r == core.strict_json(read(folder / "review.json")))
    require(receipts == {k: core.sha(folder / k) for k in REVIEW_NAMES})
    return r


def calculate(folder):
    folder = Path(folder)
    before = verify_review(folder)
    paths = {k: folder / FILES[k] for k in KEYS}
    benchmark = baseline.calculate(paths["split"], paths["predictions"], paths["lifecycle"])
    interval = uncertainty.calculate(*(paths[k] for k in KEYS))
    require(before == verify_review(folder))
    require(
        benchmark["input_sha256"]
        == {
            "plan": interval["input_sha256"]["split"],
            **{k: interval["input_sha256"][k] for k in ("predictions", "lifecycle")},
        }
    )
    if benchmark["scores"] is None:
        disposition, finding = (
            "NOT_SCORABLE",
            "Execution evidence or development-prefix reconciliation is incomplete; no forecast comparison is available.",
        )
    elif interval["uncertainty"] is None:
        disposition, finding = (
            "DESCRIPTIVE_ONLY",
            "A paired error reduction is available, but no uncertainty interval is supported. Do not advance the model from this result.",
        )
    else:
        disposition, finding = (
            "CONDITIONAL_EXPLORATORY",
            "The comparison and occupied-clock-block interval are conditional and exploratory. They do not establish a calibrated model or justify advancement.",
        )
    return dict(
        status=disposition,
        tested_question=QUESTION,
        hypothesis_context=before["hypothesis_context"],
        finding=finding,
        evidence_kind=before["evidence_kind"],
        benchmark=benchmark,
        uncertainty=interval,
        review_sha256=core.sha(folder / "review.json"),
        methods=methods(),
        input_sha256=before["input_sha256"],
        formal_conclusion_authorized=False,
        out_of_time_validation_established=False,
        execution_model_validated=False,
        economic_value_established=False,
        candidate_selected=False,
        deployment_authorized=False,
        new_observations_acquired=0,
        orders_submitted=0,
        next_evidence_required="Prospectively bound, target-matched forecasts and complete source-native lifecycle evidence, with a justified independent evaluation and dependence design. Reopening or changing case IDs adds no observations.",
    )


def render(r):
    b, u = r["benchmark"], r["uncertainty"]
    text = (
        "# Private fill-forecast validation\n\n**"
        + r["status"]
        + "**\n\n"
        + r["tested_question"]
        + "\n\n"
        + r["finding"]
        + "\n\n"
    )
    text += f"Declared orders: {b['declared_orders']}; scored evaluation orders: {b['scored_evaluation_orders']}.\n\n"
    if b["scores"] is not None:
        text += "| Forecast/control | Evaluation Brier | Fraction MAE |\n|---|---:|---:|\n"
        for name, row in b["scores"].items():
            text += f"| {name} | {row['brier_any_fill']} | {row['mae_fill_fraction']} |\n"
    text += (
        "\n"
        + uncertainty.render(u)[0]
        + "\n## Required next evidence\n\n"
        + r["next_evidence_required"]
        + "\n\nNo model promotion, empirical economic conclusion or deployment is authorized.\n\n```json\n"
        + core.encoded(r).decode()
        + "```\n"
    )
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Private fill validation</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def request_binding(folder):
    return dict(schema_version=1, review_sha256=core.sha(Path(folder) / "review.json"))


def verify(folder, out):
    folder, out = Path(folder), Path(out)
    inventory(out, RESULT_NAMES)
    verify_review(folder)
    require(core.strict_json(read(out / "request.json", 16384)) == request_binding(folder))
    r = calculate(folder)
    require(r == core.strict_json(read(out / "result.json")))
    md, html = render(r)
    require(md == read(out / "report.md").decode() and html == read(out / "report.html").decode())
    return r


def execute(folder, out):
    folder, out = Path(folder), Path(out)
    before = verify_review(folder)
    private_output(before["evidence_kind"], out)
    require(
        not out.resolve().is_relative_to(folder.resolve())
        and not folder.resolve().is_relative_to(out.resolve())
    )
    reused = out.exists()
    if reused:
        return dict(result=verify(folder, out), reused=True)
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    # This intent remains visible if evaluation fails. Never restart or overwrite it.
    core.save(out / "request.json", request_binding(folder))
    r = calculate(folder)
    core.save(out / "result.json", r)
    md, html = render(r)
    (out / "report.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {name: core.sha(out / name) for name in RESULT_NAMES})
    return dict(result=r, reused=False)


def example_inputs():
    paths = (uncertainty.PLAN, baseline.PLAN, baseline.PREDICTIONS, baseline.LIFECYCLE)
    return {k: read(p, LIMITS[k]) for k, p in zip(KEYS, paths)}


def encoded_example():
    bodies = example_inputs()
    require(
        all(
            core.strict_json(bodies[k])["evidence_kind"] == "synthetic"
            for k in ("predictions", "lifecycle")
        )
    )
    return {k: b64encode(v).decode("ascii") for k, v in bodies.items()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--hypothesis", required=True)
    for key in KEYS:
        prep.add_argument("--" + key, type=Path, required=True)
    prep.add_argument("--out", type=Path, required=True)
    review_cli = sub.add_parser("review")
    review_cli.add_argument("--intake", type=Path, required=True)
    for action in ("run", "verify"):
        cli = sub.add_parser(action)
        cli.add_argument("--intake", type=Path, required=True)
        cli.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    try:
        if a.action == "prepare":
            r = prepare_files(a.hypothesis, {k: getattr(a, k) for k in KEYS}, a.out)
        elif a.action == "review":
            r = verify_review(a.intake)
        elif a.action == "run":
            r = execute(a.intake, a.out)["result"]
        else:
            r = verify(a.intake, a.out)
        print(r["status"])
        return 0
    except ERRORS:
        print(
            "BLOCKED_FILL_VALIDATION: inspect retained inputs and incomplete attempts; use bounded matching inputs and a private store outside the repository."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

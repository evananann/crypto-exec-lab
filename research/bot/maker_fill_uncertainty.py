"""Exploratory occupied-clock-block uncertainty for a fixed development-only fill prior."""

import argparse
from decimal import Decimal
import hashlib
from html import escape
from pathlib import Path

import numpy as np

from research.bot import core, maker_development_baseline as baseline

require = baseline.require
PLAN = baseline.BASE / "maker-fill-uncertainty-plan.json"
MIN_BLOCKS = 20
MAX_DRAW_CELLS = 2_000_000


def integer(value, low, high):
    require(type(value) is int and low <= value <= high)
    return value


def resample(totals, counts, replications, seed):
    """Paired cluster bootstrap of sums/counts; no equal-block-mean substitution."""
    integer(replications, 100, 20000)
    integer(seed, 0, 2**32 - 1)
    require(len(totals) == len(counts) and len(counts) >= MIN_BLOCKS)
    require(len(counts) * replications <= MAX_DRAW_CELLS)
    require(all(type(n) is int and n > 0 for n in counts))
    sums = np.asarray(totals, dtype=np.float64)
    sizes = np.asarray(counts, dtype=np.int64)
    require(bool(np.all(np.isfinite(sums))) and bool(np.all(np.abs(sums) <= sizes + 1e-12)))
    rng = np.random.default_rng(seed)
    means = []
    for _ in range(replications):
        indices = rng.integers(0, len(counts), size=len(counts))
        # Only occupied blocks are sampled: no zero-denominator draws or
        # outcome-dependent deletion/retry. Arrival/intensity uncertainty is excluded.
        means.append(float(np.sum(sums[indices]) / np.sum(sizes[indices])))
    return dict(
        point_estimate=float(np.sum(sums) / np.sum(sizes)),
        standard_error=float(np.std(means, ddof=1)),
        interval_95=[float(v) for v in np.percentile(means, [2.5, 97.5])],
        replications=replications,
        seed=seed,
        zero_in_interval=bool(np.percentile(means, 2.5) <= 0 <= np.percentile(means, 97.5)),
    )


def evaluate(plan, split, predictions, source):
    baseline.calibration.fields(
        plan,
        "schema_version family session_id clock calendar_start_ns calendar_end_ns block_ns replications seed",
    )
    require(type(plan["schema_version"]) is int and plan["schema_version"] == 1)
    require(plan["family"] == "maker_fill_conditional_clock_bootstrap_v1")
    require(plan["session_id"] == source["session_id"] and plan["clock"] == source["clock"])
    start = baseline.lifecycle.stamp(plan["calendar_start_ns"])
    end = baseline.lifecycle.stamp(plan["calendar_end_ns"])
    block = integer(plan["block_ns"], 1, 2**63 - 1)
    require(end > start and (end - start) % block == 0 and (end - start) // block <= 100000)
    require(start > split["split_local_ns"])
    reps = integer(plan["replications"], 100, 20000)
    seed = integer(plan["seed"], 0, 2**32 - 1)
    parent = baseline.evaluate(split, predictions, source)
    result = dict(
        status="NOT_SCORABLE_PARENT_BENCHMARK",
        evidence_kind=source["evidence_kind"],
        parent_status=parent["status"],
        calendar_blocks=(end - start) // block,
        occupied_blocks=None,
        empty_blocks=None,
        minimum_occupied_blocks=MIN_BLOCKS,
        scored_orders=parent["scored_evaluation_orders"],
        point_error_reduction=None,
        uncertainty=None,
        maximum_observed_record_span_ns=None,
        block_ns=block,
        replications=reps,
        seed=seed,
        statistical_resampling_performed=False,
        formal_conclusion_authorized=False,
        population_significance_established=False,
        out_of_time_validation_established=False,
        execution_model_validated=False,
        candidate_selected=False,
        deployment_authorized=False,
        orders_submitted=0,
        new_observations_acquired=0,
        scope="Conditional exploratory paired nonoverlapping clock-block bootstrap of candidate Brier error reduction versus the fixed development-only prior. Prediction times define declared blocks; each draw resamples occupied blocks and averages their paired error sums over their order counts. Empty blocks remain visible but are not resampled: inference is conditional on observed order arrivals, not intensity, empty time, activity or per-time profit. Prior fitting, chosen split, parameter selection, forecast timing and source authenticity are not resampled or authenticated. Block length must cover the longest observed evaluation prediction-to-last-record receipt span, including duplicate receipts; this conservative design check does not prove block independence, venue execution horizon or adequate power. At least 20 occupied blocks and nondegenerate block means are technical gates only. No orders are dropped or draws silently retried. A percentile interval excluding zero never authorizes population significance, an untouched-holdout claim, model promotion or deployment.",
    )
    if parent["scores"] is None:
        return result
    by_id = {p["order_id"]: p for p in predictions["predictions"]}
    prior = Decimal(parent["development_prior"]["probability_any_fill"])
    groups = {}
    maximum = 0
    for row in parent["evaluation_diagnostics"]:
        identifier = source["declared_order_ids"][row["order_index"] - 1]
        p = by_id[identifier]
        time = p["local_prediction_ns"]
        require(start <= time < end)
        last = max(e["local_ns"] for e in source["events"] if e["order_id"] == identifier)
        maximum = max(maximum, last - time)
        actual = Decimal(row["observed_any_fill"])
        candidate = Decimal(p["probability_any_fill"])
        gain = float((prior - actual) ** 2 - (candidate - actual) ** 2)
        index = (time - start) // block
        group = groups.setdefault(index, [0.0, 0])
        group[0] += gain
        group[1] += 1
    require(block >= maximum)
    ordered = [groups[k] for k in sorted(groups)]
    counts = [g[1] for g in ordered]
    totals = [g[0] for g in ordered]
    point = float(np.sum(totals) / np.sum(counts))
    require(abs(point - float(parent["primary_error_reduction_vs_development_prior"])) <= 1e-12)
    result.update(
        status="POINT_ESTIMATE_ONLY_INSUFFICIENT_BLOCKS",
        occupied_blocks=len(groups),
        empty_blocks=result["calendar_blocks"] - len(groups),
        point_error_reduction=point,
        maximum_observed_record_span_ns=maximum,
    )
    if len(groups) < MIN_BLOCKS:
        return result
    require(len(groups) * reps <= MAX_DRAW_CELLS)
    means = np.asarray(totals) / np.asarray(counts)
    if float(np.ptp(means)) <= 1e-12:
        result["status"] = "POINT_ESTIMATE_ONLY_DEGENERATE_BLOCKS"
        return result
    result.update(
        status="CONDITIONAL_EXPLORATORY_UNCERTAINTY",
        uncertainty=resample(totals, counts, reps, seed),
        statistical_resampling_performed=True,
    )
    return result


def methods():
    return dict(
        baseline.methods(), **{str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))}
    )


def calculate(plan_path, split_path, predictions_path, source_path):
    paths = dict(
        uncertainty_plan=Path(plan_path),
        split=Path(split_path),
        predictions=Path(predictions_path),
        lifecycle=Path(source_path),
    )
    bodies = {k: baseline.calibration.read(p) for k, p in paths.items()}
    require(len(bodies["uncertainty_plan"]) <= 16384 and len(bodies["split"]) <= 16384)
    bindings = methods()
    r = evaluate(
        *(
            core.strict_json(bodies[k])
            for k in ("uncertainty_plan", "split", "predictions", "lifecycle")
        )
    )
    require(
        bindings == methods()
        and all(baseline.calibration.read(paths[k]) == v for k, v in bodies.items())
    )
    r.update(
        methods=bindings, input_sha256={k: hashlib.sha256(v).hexdigest() for k, v in bodies.items()}
    )
    return r


def render(r):
    text = (
        "# Conditional uncertainty of fill-forecast improvement\n\n**"
        + r["status"]
        + "**\n\n"
        + r["scope"]
        + "\n\n"
    )
    text += f"Evaluation orders: {r['scored_orders']}; occupied blocks: {r['occupied_blocks']}; empty blocks: {r['empty_blocks']}; technical minimum: {r['minimum_occupied_blocks']}.\n\n"
    if r["point_error_reduction"] is not None:
        text += f"Mean paired Brier error reduction: {r['point_error_reduction']:+.9f}. Positive means lower candidate error, not economic profit.\n\n"
    if r["uncertainty"] is None:
        text += "No interval or standard error is estimated. Do not turn missing uncertainty into a zero-width interval.\n\n"
    else:
        text += "The 95% percentile interval is conditional and exploratory; source, split and dependence assumptions remain unverified.\n\n"
    text += "```json\n" + core.encoded(r).decode() + "```\n"
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Fill forecast uncertainty</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def run(plan, split, predictions, source, out):
    out = Path(out)
    r = calculate(plan, split, predictions, source)
    if r["evidence_kind"] != "synthetic":
        require(not out.resolve().is_relative_to(core.ROOT))
    for p in (Path(plan), Path(split), Path(predictions), Path(source)):
        if (p.parent / "checksums.json").exists():
            require(not out.resolve().is_relative_to(p.parent.resolve()))
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    core.save(out / "result.json", r)
    md, html = render(r)
    (out / "report.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(plan, split, predictions, source, folder):
    folder = Path(folder)
    names = {"result.json", "report.md", "report.html"}
    require(
        folder.is_dir()
        and not folder.is_symlink()
        and {p.name for p in folder.iterdir()} == names | {"checksums.json"}
    )
    require(
        all(
            p.is_file()
            and not p.is_symlink()
            and p.stat().st_size <= 8 * baseline.lifecycle.MAX_BYTES
            for p in folder.iterdir()
        )
    )
    receipts = core.strict_json((folder / "checksums.json").read_bytes())
    require(set(receipts) == names and all(core.sha(folder / k) == v for k, v in receipts.items()))
    r = calculate(plan, split, predictions, source)
    require(r == core.strict_json((folder / "result.json").read_bytes()))
    md, html = render(r)
    require(
        md == (folder / "report.md").read_text() and html == (folder / "report.html").read_text()
    )
    return r


def example():
    return calculate(PLAN, baseline.PLAN, baseline.PREDICTIONS, baseline.LIFECYCLE)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("plan", "split", "predictions", "lifecycle"):
        p.add_argument("--" + flag, type=Path, required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--verify", type=Path)
    a = p.parse_args()
    try:
        r = (
            verify(a.plan, a.split, a.predictions, a.lifecycle, a.verify)
            if a.verify
            else run(a.plan, a.split, a.predictions, a.lifecycle, a.out)
        )
        print(r["status"])
        return 0
    except baseline.calibration.ERRORS:
        print(
            "BLOCKED_UNCERTAINTY: matching verified inputs, clock plan and bounded private output required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

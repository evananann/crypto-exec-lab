"""Verify recorded component timings and exact outputs; never re-time CI."""

import argparse
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path

from research.marketdata import l2, l2_feature_benchmark as bench
from research.marketdata import okx_shadow as shadow

PUBLICATION = Path(__file__).resolve().parents[2] / "reports/l2_feature_performance_v1"
PINS = {
    "measurements.json": "5e8e0a7134962bf87136b94cb6ad28acbb590a9d559c5d9789180a3023fe4cfb",
    "methods.json": "7f06121af58a7d5941f187078942ed50a994dd692e31a2f4199adcf3547a9548",
    "plan.json": "fe7d9a7de27a18f07700291fc2f43bf28d2ae25a1e5d109d3b7007991f3935b1",
}


def derive(out):
    root = out / "source"
    shadow.check(
        root.is_dir() and not root.is_symlink() and {p.name for p in root.iterdir()} == set(PINS)
    )
    for name, digest in PINS.items():
        path = root / name
        shadow.check(path.is_file() and not path.is_symlink() and path.stat().st_size <= 100000)
        shadow.check(sha256(path.read_bytes()).hexdigest() == digest)
    shadow.check((root / "plan.json").read_bytes() == shadow.source.encoded(bench.PLAN))
    shadow.check(l2.decode((root / "methods.json").read_bytes()) == bench.methods())
    measured = l2.decode((root / "measurements.json").read_bytes())
    views = bench.views()
    digest = bench.digest(views, bench.reference.compute)
    shadow.check(
        bench.digest(views, bench.candidate.compute) == digest == measured["outputs_sha256"]
    )
    shadow.check(type(measured["view_count"]) is int and measured["view_count"] == len(views))
    shadow.check(
        measured["original_observed_result_sha256"]
        == sha256((bench.observed.PUBLICATION / "result.json").read_bytes()).hexdigest()
    )
    rows = measured["rounds"]
    shadow.check(len(rows) == bench.PLAN["rounds"])
    ratios = []
    for i, row in enumerate(rows):
        order = ["reference", "candidate"] if i % 2 == 0 else ["candidate", "reference"]
        shadow.check(type(row["round"]) is int and row["round"] == i and row["order"] == order)
        shadow.check(
            set(row) == {"round", "order", "batch_ns"} and set(row["batch_ns"]) == set(order)
        )
        ref, fast = (l2.integer(row["batch_ns"][v], minimum=1) for v in ("reference", "candidate"))
        ratios.append(F(ref, fast))
    median = sorted(ratios)[len(ratios) // 2]
    result = dict(
        kind=bench.PLAN["kind"],
        source_files_sha256=PINS,
        finding="EXACT_COMPONENT_OUTPUTS_WITH_RECORDED_OFFLINE_TIMINGS",
        view_count=len(views),
        paired_rounds=len(rows),
        outputs_sha256=digest,
        reference_batch_ns=shadow.distribution([r["batch_ns"]["reference"] for r in rows]),
        candidate_batch_ns=shadow.distribution([r["batch_ns"]["candidate"] for r in rows]),
        paired_batch_speedup_ratios=[[str(r.numerator), str(r.denominator)] for r in ratios],
        median_paired_batch_speedup=f"{float(median):.4f}",
        runtime=measured["runtime"],
        timed_scope=bench.PLAN["timed_scope"],
        methods={
            **bench.methods(),
            "research/marketdata/l2_feature_performance.py": sha256(
                Path(__file__).read_bytes()
            ).hexdigest(),
        },
        independent_holdout=False,
        fresh_financial_observations=0,
        statistical_inference_performed=False,
        live_delivery_remeasured=False,
        optimized_path_selected_for_live_use=False,
        prior_ready_slots=6,
        prior_scheduled_slots=200,
        clocks_qualified=False,
        deployment_authorized=False,
    )
    text = f"""# Exact L2 feature computation benchmark

All {len(views)} immutable observed views have identical exact outputs under both paths.
All seven alternating-order paired rounds remain. Median reference/candidate
batch-time ratio: **{result["median_paired_batch_speedup"]}×** on the recorded runtime.

The optimized path validates every Decimal level's finiteness, positive quantity,
strict price order and uniqueness before converting only the needed top ten
levels to fractions. Non-native numeric values and custom views use the unchanged
reference path. Missing L5/L10 remains unavailable. No validation is bypassed.

These timings cover feature computation on preconstructed views, including full
validation and output-list allocation. They exclude source decoding, reconstruction,
serialization, journal writes, scheduling and the network. Batches run sequentially
in one non-isolated runtime; cache, allocator, GC and host effects remain. Alternating
order is not a guarantee of hardware or statistical independence. The first batch
also differs in prior-output lifetime; no significance or portable speed guarantee
is claimed. All raw per-round durations and runtime details remain under source/.

The plan and method bindings were written before measured rounds. Inputs were
already inspected engineering data. Timings were pinned after measurement; CI
recomputes exact outputs and summaries, not historical nanoseconds or speed thresholds.

This is a reusable optional component, not a change to the frozen live observer.
The prior 6/200 READY result remains unchanged. No live speedup, improved decision
coverage, new economic observation, host/clock qualification or deployment follows.
"""
    return {"result.json": shadow.source.encoded(result), "README.md": text.encode()}


def write(out):
    out = Path(out)
    shadow.check(
        out.is_dir() and not out.is_symlink() and {p.name for p in out.iterdir()} == {"source"}
    )
    for name, body in derive(out).items():
        with (out / name).open("xb") as stream:
            stream.write(body)
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }
    (out / "checksums.json").write_bytes(shadow.source.encoded(checks))


def verify(out):
    out = Path(out)
    shadow.check(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()}
        == {"source", "result.json", "README.md", "checksums.json"}
    )
    shadow.check(all(not p.is_symlink() for p in out.rglob("*")))
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file() and p.name != "checksums.json"
    }
    shadow.check(checks == l2.decode((out / "checksums.json").read_bytes()))
    expected = derive(out)
    shadow.check(all((out / name).read_bytes() == body for name, body in expected.items()))
    return json.loads(expected["result.json"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("write", "verify"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.mode == "write":
            write(args.out)
        else:
            verify(args.out)
        print(
            "VERIFIED_L2_FEATURE_PERFORMANCE: 90 exact output matches; all 7 paired rounds; no live-delivery or economic claim."
        )
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ArithmeticError):
        print(
            "BLOCKED_L2_FEATURE_PERFORMANCE: source, methods, output identity or timing did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

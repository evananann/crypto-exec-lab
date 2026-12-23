"""Bounded paired offline feature benchmark; excludes feeds and reconstruction."""

import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import platform
import time

from research.marketdata import l2_features as reference, l2_features_fast as candidate
from research.marketdata import (
    okx_books as native,
    okx_shadow as shadow,
    okx_shadow_report as observed,
)

PLAN = dict(
    kind="PAIRED_L2_FEATURE_COMPUTE_BENCHMARK_V1",
    rounds=7,
    warmup_passes=1,
    order="Reference first in even rounds; candidate first in odd rounds; every view in original order.",
    source="reports/okx_feature_delivery_v1/source/probe",
    timed_scope="Feature computation on preconstructed immutable views only. Validation included; no decoding, book reconstruction, serialization, scheduling or network.",
    missing_or_failed_variant="Block publication; do not omit a round or input.",
    maximum_views=1000,
)


def views():
    observed.verify(observed.PUBLICATION)
    root = observed.PUBLICATION / "source/probe"
    engine = shadow.Engine(
        json.loads((root / "metadata-response.json").read_bytes()),
        json.loads((root / "metadata-envelope.json").read_bytes()),
    )
    values = []
    for raw in (root / "journal.jsonl").read_bytes().splitlines():
        row = json.loads(raw)
        if row["kind"] != "wire":
            continue
        engine.now = iter(
            row[k] for k in ("processing_started_ns", "book_read_ns", "completed_ns")
        ).__next__
        engine.wire(
            base64.b64decode(row["payload_base64"], validate=True),
            received_ns=row["received_ns"],
            connection_id=row["connection_id"],
        )
        if row["feature_packet"] is not None:
            view = engine.decoder.view(cutoff_ns=row["completed_ns"] + 1, max_age_ns=2**63 - 1)
            shadow.check(view is not None and len(values) < PLAN["maximum_views"])
            values.append(view)
    shadow.check(values)
    return values


def digest(values, compute):
    return sha256(native.encoded([compute(v) for v in values])).hexdigest()


def methods():
    base = Path(__file__).resolve().parents[2]
    return {
        str(p.relative_to(base)): sha256(p.read_bytes()).hexdigest()
        for p in (Path(__file__), Path(candidate.__file__), Path(reference.__file__))
    }


def run(out):
    out = Path(out)
    shadow.check(not out.exists())
    out.mkdir(parents=True)
    # Written before running measured batches. Not a financial registration.
    (out / "plan.json").write_bytes(shadow.source.encoded(PLAN))
    (out / "methods.json").write_bytes(shadow.source.encoded(methods()))
    inputs = views()
    expected = digest(inputs, reference.compute)
    shadow.check(digest(inputs, candidate.compute) == expected)
    for v in inputs:  # One untimed warmup pass for each path.
        reference.compute(v)
        candidate.compute(v)
    rows = []
    for i in range(PLAN["rounds"]):
        order = ("reference", "candidate") if i % 2 == 0 else ("candidate", "reference")
        row = dict(round=i, order=list(order), batch_ns={})
        for name in order:
            compute = reference.compute if name == "reference" else candidate.compute
            started = time.perf_counter_ns()
            output = [compute(v) for v in inputs]
            ended = time.perf_counter_ns()
            shadow.check(ended > started and sha256(native.encoded(output)).hexdigest() == expected)
            row["batch_ns"][name] = ended - started
        rows.append(row)
    result = dict(
        view_count=len(inputs),
        outputs_sha256=expected,
        rounds=rows,
        runtime=dict(
            python=platform.python_version(),
            implementation=platform.python_implementation(),
            platform=platform.platform(),
            clock=time.get_clock_info("perf_counter").implementation,
        ),
        original_observed_result_sha256=sha256(
            (observed.PUBLICATION / "result.json").read_bytes()
        ).hexdigest(),
    )
    (out / "measurements.json").write_bytes(shadow.source.encoded(result))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        run(args.out)
        print(
            "Recorded all paired feature benchmark rounds; no delivery or economic qualification."
        )
        return 0
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RuntimeError):
        print("BLOCKED_L2_FEATURE_BENCHMARK: inputs, variants or timing did not verify.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

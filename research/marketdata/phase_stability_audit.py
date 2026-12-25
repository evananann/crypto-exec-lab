"""Long-run offline audit that retains periodic clock telemetry.

The frozen capture module and its pre-capture source hashes remain unchanged.
Its original short-run replay assumed two clock rows. This audited replay keeps
all original start/periodic/end records and changes only that validation/counting.
Capture, calibration, worker timing and all market/metadata records are reused.
"""

import argparse
import base64
from collections import Counter
import json
from pathlib import Path
import zlib

from research.marketdata import phase_stability as runtime
from research.marketdata.phase_stability import (
    Engine,
    INTERVAL,
    LIMITS,
    PLAN,
    POLICIES,
    SEGMENTS,
    TOTAL_SLOTS,
    check,
    empty_leg,
    fingerprint,
    l2,
    methods,
    native,
    phase_diagnostics,
    read_rows,
    schedule,
    shadow,
    short,
    strict_equal,
)

PUBLICATION = runtime.PUBLICATION


def verify_clock_rows(rows, warmup, deadline, complete):
    check(type(rows) is list and 2 <= len(rows) <= 8)
    check(rows[0]["phase"] == "before_session" and rows[-1]["phase"] == "after_session")
    check(all(row["phase"] == "periodic" for row in rows[1:-1]))
    stamps = [l2.integer(row["monotonic_ns"]) for row in rows]
    check(all(a <= b for a, b in zip(stamps, stamps[1:])))
    check(stamps[0] <= warmup <= stamps[-1])
    check(all(type(row["ntp"]["available"]) is bool for row in rows))
    if complete:
        check(stamps[-1] >= deadline)
    return dict(
        samples=len(rows),
        periodic_samples=len(rows) - 2,
        ntp_available_samples=sum(row["ntp"]["available"] is True for row in rows),
    )


def inspect_leg(root, leg):
    pre = l2.decode((root / "preflight.json").read_bytes())
    if pre["status"] == "FAILED":
        check({p.name for p in root.iterdir()} <= {"preflight.json", "metadata-response.json"})
        return empty_leg(leg, "PREFLIGHT_FAILED")
    strict_equal(pre, dict(status="OK", error_class=None))
    state = l2.decode((root / "status.json").read_bytes())
    check(
        state["outcome"] in ("COMPLETED", "RETAINED_FAILURE")
        and (state["failure_class"] is None) == (state["outcome"] == "COMPLETED")
    )
    strict_equal(state["launch_order"], PLAN["launch_orders"][leg])
    frames = read_rows(root / "raw.jsonl.gz")
    dispatch = read_rows(root / "dispatch.jsonl.gz")
    meta_rows = read_rows(root / "metadata.jsonl.gz")
    check(
        type(state["raw_frames"]) is int
        and state["raw_frames"] == len(frames) <= PLAN["maximum_source_frames"]
    )
    check(type(state["dispatches"]) is int and state["dispatches"] == len(dispatch))
    if state["configured"] is False:
        check(
            state["outcome"] == "RETAINED_FAILURE"
            and not dispatch
            and not (root / "calibration.json").exists()
        )
        return empty_leg(leg, "CALIBRATION_OR_SETUP_FAILED")
    check(state["configured"] is True)
    names = {
        "preflight.json",
        "metadata-response.json",
        "metadata-preflight.json",
        "metadata-envelope.json",
        "status.json",
        "raw.jsonl.gz",
        "dispatch.jsonl.gz",
        "metadata.jsonl.gz",
        "clock.jsonl",
        "calibration.json",
        *POLICIES,
    }
    check({p.name for p in root.iterdir()} == names)
    meta = l2.decode((root / "metadata-response.json").read_bytes())
    env = l2.decode((root / "metadata-envelope.json").read_bytes())
    first = l2.decode((root / "metadata-preflight.json").read_bytes())
    check(first["status"] == "OK" and first["error_class"] is None)
    check(
        l2.integer(first["request_started_ns"])
        <= l2.integer(first["response_received_ns"])
        <= l2.integer(first["available_ns"])
        == env["available_ns"]
    )
    check(
        base64.b64decode(first["payload_base64"], validate=True)
        == (root / "metadata-response.json").read_bytes()
    )
    warmup = l2.integer(state["warmup_start_ns"])
    check(env["available_ns"] <= warmup and state["cutoff_ns"] == warmup + PLAN["warmup_ns"])
    clocks = state["ready_clocks"]
    check(
        set(clocks) == set(POLICIES)
        and all(
            c == dict(clock_implementation=state["clock_implementation"]) for c in clocks.values()
        )
    )
    last = env["available_ns"]
    for i, f in enumerate(frames, 1):
        check(
            type(f["frame_id"]) is int
            and f["frame_id"] == i
            and last <= l2.integer(f["received_ns"])
        )
        last = f["received_ns"]
        check(
            0
            < len(base64.b64decode(f["payload_base64"], validate=True))
            <= LIMITS["maximum_frame_bytes"]
        )
    frozen = l2.decode((root / "calibration.json").read_bytes())
    calibration = short.calibrate(frames, meta, env, state["cutoff_ns"])
    strict_equal(frozen["calibration"], calibration)
    times = schedule(calibration, frozen["schedule"]["frozen_at_ns"], leg)
    strict_equal(frozen["schedule"], times)
    check(len(meta_rows) <= PLAN["metadata_requests"])
    used = {}
    unused = False
    for i, row in enumerate(meta_rows, 1):
        e = row["event"]
        check(type(e["metadata_id"]) is int and e["metadata_id"] == i and type(row["used"]) is bool)
        check(e["scheduled_ns"] == env["available_ns"] + i * PLAN["metadata_refresh_interval_ns"])
        check(l2.integer(e["available_ns"]) >= e["scheduled_ns"])
        check(e["status"] in ("OK", "FAILED"))
        if e["status"] == "OK":
            check(
                e["error_class"] is None
                and e["scheduled_ns"]
                <= l2.integer(e["request_started_ns"])
                <= l2.integer(e["response_received_ns"])
                <= e["available_ns"]
            )
            body = base64.b64decode(e["payload_base64"], validate=True)
            check(len(body) <= 1000000)
            native.metadata(l2.decode(body))
        else:
            check(type(e["error_class"]) is str and row["used"] is False)
        if row["used"]:
            check(not unused and e["status"] == "OK")
            used[i] = e
        else:
            unused = True
    wire_count = 0
    metadata_seen = set()
    for i, sent in enumerate(dispatch, 1):
        check(
            type(sent["dispatch_id"]) is int
            and sent["dispatch_id"] == i
            and sent["event_type"] in ("wire", "metadata")
        )
        sid = sent["source_id"]
        if sent["event_type"] == "wire":
            wire_count += 1
            check(type(sid) is int and sid == wire_count <= len(frames))
            available = frames[sid - 1]["received_ns"]
        else:
            check(type(sid) is int and sid in used and sid not in metadata_seen)
            metadata_seen.add(sid)
            available = used[sid]["available_ns"]
        order = PLAN["launch_orders"][(i - 1) % 6]
        strict_equal(sent["dispatch_order"], order)
        check(set(sent["dispatch_started_ns"]) <= set(POLICIES))
        check(
            all(
                l2.integer(at) >= max(available, times["frozen_at_ns"])
                for at in sent["dispatch_started_ns"].values()
            )
        )
        check(sent["accepted"] == order[: len(sent["accepted"])])
        if state["outcome"] == "COMPLETED":
            strict_equal(sent["accepted"], order)
    if state["outcome"] == "COMPLETED":
        check(wire_count == len(frames) and metadata_seen == set(used))
    decisions, outputs, details = {}, {}, {}
    source_receipts = None
    for p in POLICIES:
        directory = root / p
        check({f.name for f in directory.iterdir()} == {"worker.jsonl.gz", "status.json"})
        status = l2.decode((directory / "status.json").read_bytes())
        anchor = times["anchors_ns"][p]
        check(
            status["anchor_ns"] == anchor
            and status["clock_implementation"] == state["clock_implementation"]
        )
        check(
            status["outcome"] in ("COMPLETED", "RETAINED_FAILURE")
            and (status["failure_class"] is None) == (status["outcome"] == "COMPLETED")
        )
        engine = Engine(meta, env)
        events, outputs[p], processed = [], {}, {}
        count = event_count = 0
        suffix = False
        halted = False
        renewals = []
        for row in read_rows(directory / "worker.jsonl.gz"):
            if row["kind"] in ("processed", "renewed", "control_rejected"):
                check(not suffix and not halted and row["dispatch_id"] == event_count + 1)
                event_count += 1
                check(event_count <= len(dispatch))
                sent = dispatch[event_count - 1]
                check(p in sent["dispatch_started_ns"])
                if row["kind"] == "processed":
                    count += 1
                    check(
                        sent["event_type"] == "wire"
                        and row["frame_id"] == sent["source_id"] == count <= len(frames)
                    )
                    f, e = frames[count - 1], row["event"]
                    check(e["processing_started_ns"] >= sent["dispatch_started_ns"][p])
                    engine.now = iter(
                        e[k] for k in ["processing_started_ns", "book_read_ns", "completed_ns"]
                    ).__next__
                    strict_equal(
                        e,
                        engine.wire(
                            base64.b64decode(f["payload_base64"], validate=True),
                            received_ns=f["received_ns"],
                            connection_id=env["clock_id"],
                        ),
                    )
                    processed[count] = e
                    if e["receipt"]["status"] == "REJECTED":
                        check(status["outcome"] == "RETAINED_FAILURE")
                        halted = True
                    if e["feature_packet"] is not None:
                        outputs[p][count] = native.encoded(e["feature_packet"]["values"])
                else:
                    check(
                        sent["event_type"] == "metadata" and row["metadata_id"] == sent["source_id"]
                    )
                    m = used[row["metadata_id"]]
                    body = l2.decode(base64.b64decode(m["payload_base64"], validate=True))
                    if row["kind"] == "control_rejected":
                        check(
                            status["outcome"] == "RETAINED_FAILURE"
                            and sent["dispatch_started_ns"][p]
                            <= row["started_ns"]
                            <= row["finished_ns"]
                        )
                        engine.now = iter([row["started_ns"], row["finished_ns"]]).__next__
                        try:
                            engine.renew(body, m["available_ns"], m["metadata_id"])
                        except Exception as error:
                            check(type(error).__name__ == row["error_class"])
                        else:
                            check(False)
                        halted = True
                    else:
                        e = row["event"]
                        check(e["processing_started_ns"] >= sent["dispatch_started_ns"][p])
                        engine.now = iter(
                            e[k] for k in ["processing_started_ns", "completed_ns"]
                        ).__next__
                        strict_equal(e, engine.renew(body, m["available_ns"], m["metadata_id"]))
                        renewals.append(e)
            else:
                slot = len(events)
                check(
                    slot < TOTAL_SLOTS
                    and type(row["global_slot"]) is int
                    and row["global_slot"] == slot
                    and row["segment"] == slot // LIMITS["slots"]
                )
                scheduled = anchor + (slot + 1) * INTERVAL
                e = row["event"]
                if row["kind"] == "unobserved":
                    suffix = True
                    check(status["outcome"] == "RETAINED_FAILURE")
                    strict_equal(e, shadow.unobserved(slot % LIMITS["slots"], scheduled))
                else:
                    check(row["kind"] == "decision" and not suffix and not halted)
                    engine.now = iter(e[k] for k in ["started_ns", "finished_ns"]).__next__
                    strict_equal(e, engine.decision(slot % LIMITS["slots"], scheduled))
                check(
                    times["window_start_ns"] + slot * INTERVAL
                    <= scheduled
                    < times["window_start_ns"] + (slot + 1) * INTERVAL
                )
                events.append(e)
        check(
            len(events) == TOTAL_SLOTS
            and status["processed_frames"] == count
            and status["processed_dispatches"] == event_count
        )
        if status["outcome"] == "COMPLETED":
            check(count == len(frames) and event_count == len(dispatch))
        decisions[p] = events
        details[p] = dict(outcome=status["outcome"], renewal_count=len(renewals))
        if source_receipts is None:
            source_receipts = processed
    common = set.intersection(*(set(outputs[p]) for p in POLICIES))
    equal = sum(len({outputs[p][i] for p in POLICIES}) == 1 for i in common)
    clocks = short.read_rows(root / "clock.jsonl")
    clock_diagnostics = verify_clock_rows(
        clocks, warmup, times["source_deadline_ns"], state["outcome"] == "COMPLETED"
    )
    return dict(
        leg=leg,
        outcome="COMPLETED"
        if state["outcome"] == "COMPLETED"
        and all(d["outcome"] == "COMPLETED" for d in details.values())
        else "RETAINED_FAILURE",
        status_counts={
            p: dict(sorted(Counter(e["status"] for e in decisions[p]).items())) for p in POLICIES
        },
        segment_counts=[
            {
                p: dict(
                    sorted(
                        Counter(
                            e["status"]
                            for e in decisions[p][i * LIMITS["slots"] : (i + 1) * LIMITS["slots"]]
                        ).items()
                    )
                )
                for p in POLICIES
            }
            for i in range(SEGMENTS)
        ],
        bucket_statuses={p: [e["status"] for e in decisions[p]] for p in POLICIES},
        calibration=calibration,
        schedule=times,
        policy_details=details,
        common_source_frames=len(frames),
        matched_computed_frames=len(common),
        exact_feature_matches=equal,
        phase_diagnostics=phase_diagnostics(
            frames, source_receipts, times["window_start_ns"], calibration
        ),
        metadata_attempts=len(meta_rows),
        metadata_used=len(used),
        clock_diagnostics=clock_diagnostics,
    )


def inspect(root):
    root = Path(root)
    before = fingerprint(root)
    check(
        {p.name for p in root.iterdir()}
        == {"plan.json", "methods.json", *[f"leg-{i:02d}" for i in range(PLAN["legs"])]}
    )
    strict_equal(l2.decode((root / "plan.json").read_bytes()), PLAN)
    strict_equal(l2.decode((root / "methods.json").read_bytes()), methods())
    legs = [inspect_leg(root / f"leg-{i:02d}", i) for i in range(PLAN["legs"])]
    check(before == fingerprint(root))
    counts = {
        p: dict(sorted(sum((Counter(leg["status_counts"][p]) for leg in legs), Counter()).items()))
        for p in POLICIES
    }
    segments = [
        {
            p: dict(
                sorted(
                    sum((Counter(leg["segment_counts"][i][p]) for leg in legs), Counter()).items()
                )
            )
            for p in POLICIES
        }
        for i in range(SEGMENTS)
    ]
    parity = all(
        leg["outcome"] == "COMPLETED"
        and leg["matched_computed_frames"] == leg["exact_feature_matches"]
        for leg in legs
    )
    segment_gains = [
        {
            p: seg["calibrated"].get("READY", 0) - seg[p].get("READY", 0)
            for p in ("unshifted", "fixed_shift")
        }
        for seg in segments
    ]
    screen = (
        parity
        and all(all(v > 0 for v in gains.values()) for gains in segment_gains)
        and sum(
            leg["status_counts"]["calibrated"].get("READY", 0)
            > leg["status_counts"]["unshifted"].get("READY", 0)
            for leg in legs
        )
        >= 4
    )
    return dict(
        kind=PLAN["kind"],
        source_files_sha256=before,
        legs=legs,
        status_counts=counts,
        segments=segments,
        segment_gains=segment_gains,
        first_last_ready_change={
            p: segments[-1][p].get("READY", 0) - segments[0][p].get("READY", 0) for p in POLICIES
        },
        declared_buckets=PLAN["legs"] * TOTAL_SLOTS,
        observer_decisions=PLAN["legs"] * TOTAL_SLOTS * len(POLICIES),
        matched_computed_frames=sum(leg["matched_computed_frames"] for leg in legs),
        exact_feature_matches=sum(leg["exact_feature_matches"] for leg in legs),
        descriptive_persistence_screen=screen,
        identical_scheduled_timestamps=False,
        phase_recalibrations_during_evaluation=0,
        timing_limits={
            k: LIMITS[k] for k in ("interval_ns", "maximum_lateness_ns", "maximum_feature_age_ns")
        },
        metadata_age_limit_ns=PLAN["metadata_age_limit_ns"],
        metadata_attempts=sum(leg["metadata_attempts"] for leg in legs),
        metadata_used=sum(leg["metadata_used"] for leg in legs),
        clocks_qualified=False,
        host_qualified=False,
        statistical_inference_performed=False,
        new_financial_holdout=False,
        production_policy_selected=False,
        economic_outcomes_computed=0,
        account_actions=0,
        deployment_authorized=False,
        scope="Six fresh continuous sixty-second same-host runs; phase frozen once from warm-up. Shared buckets have different policy timestamps. Relative timing gates and metadata TTL unchanged. Segment contrasts/phase residuals are descriptive and not independent samples or formal stationarity/reliability/financial evidence.",
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["capture", "inspect"])
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.mode == "capture":
            runtime.capture(args.source)
        print(json.dumps(inspect(args.source), sort_keys=True, indent=2, allow_nan=False))
        return 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        ArithmeticError,
        StopIteration,
        EOFError,
        zlib.error,
    ):
        print(
            "BLOCKED_PHASE_STABILITY_AUDIT: original data, clock samples, frozen phase or renewal did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

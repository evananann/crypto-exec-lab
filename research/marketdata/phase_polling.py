"""Causal warm-up phase calibration; unchanged immediate observer and limits."""

import argparse
import base64
from collections import Counter
from hashlib import sha256
import json
import multiprocessing as mp
from pathlib import Path
from queue import Full
import sys
import time
from urllib.request import Request, urlopen
from uuid import uuid4

from research.clock_telemetry import ClockTelemetry
from research.marketdata import l2, paired_delivery as paired, reserve_waiting as previous

LIMITS = paired.LIMITS
POLICIES = ("unshifted", "fixed_shift", "calibrated")
INTERVAL = LIMITS["interval_ns"]
PLAN = dict(
    kind="CAUSAL_PHASE_IMMEDIATE_POLLING_V1",
    observer_limits=LIMITS,
    development_result_sha256="627ea2b078e6749d4df487351cd6860dacc05c2f6a5135adfb23ea79fddb13e5",
    legs=6,
    launch_orders=[
        ["unshifted", "fixed_shift", "calibrated"],
        ["fixed_shift", "calibrated", "unshifted"],
        ["calibrated", "unshifted", "fixed_shift"],
        ["unshifted", "calibrated", "fixed_shift"],
        ["calibrated", "fixed_shift", "unshifted"],
        ["fixed_shift", "unshifted", "calibrated"],
    ],
    warmup_ns=2000000000,
    minimum_calibration_updates=8,
    maximum_calibration_updates=16,
    feature_headroom_ns=10000000,
    startup_lead_ns=250000000,
    fixed_shift_ns=25000000,
    leg_dither_ns=[0, 8333333, 16666666, 25000000, 33333333, 41666666],
    queue_capacity_frames=32,
    maximum_source_frames=1000,
    join_timeout_seconds=3,
    calibration="Last sixteen admitted APPLIED receipt phases before fixed warm-up cutoff; circular L1 medoid, numeric phase tie-break; add fixed 10ms headroom. No outcomes or future messages.",
    fairness="Three independent identical candidate/fast immediate workers share one input stream and 200 common 50ms buckets in a ten-second window. Poll phases differ within each bucket: paired buckets are not identical timestamps. Rotating launch/dispatch order; predeclared baseline dithers; no warm-up slots in the evaluation denominator.",
    screen="Descriptive only: calibrated READY exceeds both controls pooled and exceeds unshifted in at least four of six legs; report every miss separately. No significance, production selection or post-hoc weighting.",
    stopping_rule="Six declared legs once, all outcomes retained; no retries, cap/phase-headroom tuning or outcome-driven extension.",
    orders_enabled=False,
)
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/phase_immediate_polling_v1"
check, strict_equal, read_rows = paired.check, paired.strict_equal, paired.read_rows
native, shadow, Journal = paired.native, paired.shadow, paired.Journal


def phase_medoid(phases):
    check(type(phases) is list and len(phases) > 0)
    check(all(type(p) is int and 0 <= p < INTERVAL for p in phases))
    return min(
        set(phases),
        key=lambda p: (sum(min(abs(p - q), INTERVAL - abs(p - q)) for q in phases), p),
    )


def calibrate(frames, metadata, envelope, cutoff):
    """Admission only: receipt phases, never counterfactual feature completion."""
    l2.integer(cutoff)
    decoder = native.OKXBooks(
        metadata,
        metadata_available_ns=envelope["available_ns"],
        max_metadata_age_ns=shadow.source.MAX_METADATA_AGE_NS,
        clock_id=envelope["clock_id"],
    )
    updates, admission = [], []
    for frame in frames:
        received = l2.integer(frame["received_ns"])
        if received >= cutoff:
            continue
        raw = base64.b64decode(frame["payload_base64"], validate=True)
        payload = l2.decode(raw)
        if type(payload) is dict and payload.get("event") == "subscribe":
            check(
                set(payload) <= {"event", "arg", "connId"}
                and payload.get("arg") == dict(channel="books", instId=LIMITS["instrument"])
            )
            status = "SUBSCRIBED"
        else:
            # Available=receipt is solely a deterministic native-admission check.
            # No view/feature is read and no availability time enters evaluation.
            receipt = decoder.apply(
                raw,
                event_id=f"wire-{frame['frame_id']}",
                connection_id=envelope["clock_id"],
                received_ns=received,
                available_ns=received,
            )
            status = receipt["status"]
        admission.append(dict(frame_id=frame["frame_id"], status=status))
        check(status != "REJECTED")
        if status == "APPLIED":
            updates.append(
                dict(frame_id=frame["frame_id"], received_ns=received, phase_ns=received % INTERVAL)
            )
    check(len(updates) >= PLAN["minimum_calibration_updates"])
    selected = updates[-PLAN["maximum_calibration_updates"] :]
    medoid = phase_medoid([r["phase_ns"] for r in selected])
    return dict(
        cutoff_ns=cutoff,
        admission=admission,
        admitted_updates=len(updates),
        selected=selected,
        receipt_phase_medoid_ns=medoid,
        target_poll_phase_ns=(medoid + PLAN["feature_headroom_ns"]) % INTERVAL,
    )


def schedule(calibration, frozen_at, leg):
    check(type(leg) is int and 0 <= leg < PLAN["legs"])
    frozen_at = l2.integer(frozen_at)
    check(frozen_at >= calibration["cutoff_ns"])
    window = frozen_at + PLAN["startup_lead_ns"] + PLAN["leg_dither_ns"][leg]
    offsets = dict(
        unshifted=0,
        fixed_shift=PLAN["fixed_shift_ns"],
        calibrated=(calibration["target_poll_phase_ns"] - window % INTERVAL) % INTERVAL,
    )
    return dict(
        frozen_at_ns=frozen_at,
        window_start_ns=window,
        offsets_ns=offsets,
        anchors_ns={p: window + offsets[p] - INTERVAL for p in POLICIES},
        source_deadline_ns=window + LIMITS["slots"] * INTERVAL + LIMITS["maximum_lateness_ns"],
    )


def methods():
    base = Path(__file__).resolve().parents[2]
    return {
        **previous.methods(),
        str(Path(__file__).relative_to(base)): sha256(Path(__file__).read_bytes()).hexdigest(),
    }


def capture_leg(root, leg):
    from websocket import create_connection, WebSocketTimeoutException

    root.mkdir()
    try:
        request = Request(LIMITS["metadata_url"], headers=LIMITS["metadata_headers"])
        with urlopen(request, timeout=5) as response:
            check(response.status == 200)
            body = response.read(1000001)
        check(len(body) <= 1000000)
        (root / "metadata-response.json").write_bytes(body)
        metadata = l2.decode(body)
        native.metadata(metadata)
    except Exception as error:
        (root / "preflight.json").write_bytes(
            native.encoded(dict(status="FAILED", error_class=type(error).__name__))
        )
        return
    (root / "preflight.json").write_bytes(native.encoded(dict(status="OK", error_class=None)))
    envelope = dict(clock_id=uuid4().hex, available_ns=time.monotonic_ns())
    (root / "metadata-envelope.json").write_bytes(native.encoded(envelope))
    context = mp.get_context("spawn")
    queues = {p: context.Queue(maxsize=PLAN["queue_capacity_frames"]) for p in POLICIES}
    ready = {p: context.Queue(maxsize=1) for p in POLICIES}
    for p in POLICIES:
        (root / p).mkdir()
    workers = {
        p: context.Process(
            target=paired.worker,
            args=(str(root / p), "candidate", metadata, envelope, queues[p], ready[p]),
        )
        for p in POLICIES
    }
    raw, dispatch = Journal(root / "raw.jsonl"), Journal(root / "dispatch.jsonl")
    ws, frozen, cutoff, warmup_start, calibration = None, None, None, None, None
    started, clocks, frames = [], {}, []
    outcome, failure = "COMPLETED", None

    def receive():
        try:
            payload = ws.recv()
        except WebSocketTimeoutException:
            return None
        received = time.monotonic_ns()
        check(type(payload) in (str, bytes) and len(payload) > 0)
        payload = payload.encode() if type(payload) is str else payload
        check(
            len(payload) <= LIMITS["maximum_frame_bytes"]
            and len(frames) < PLAN["maximum_source_frames"]
        )
        frame = dict(
            frame_id=len(frames) + 1,
            received_ns=received,
            payload_base64=base64.b64encode(payload).decode(),
        )
        raw.write(frame)
        frames.append(frame)
        return frame

    def fanout(frame):
        order = PLAN["launch_orders"][(frame["frame_id"] - 1) % 6]
        times, accepted = {}, []
        try:
            for p in order:
                times[p] = time.monotonic_ns()
                queues[p].put(
                    (
                        "wire",
                        frame["frame_id"],
                        frame["received_ns"],
                        base64.b64decode(frame["payload_base64"]),
                    ),
                    timeout=0.1,
                )
                accepted.append(p)
        finally:
            dispatch.write(
                dict(
                    frame_id=frame["frame_id"],
                    dispatch_order=order,
                    dispatch_started_ns=times,
                    accepted=accepted,
                )
            )

    try:
        check(sys.platform == "linux")
        for p in PLAN["launch_orders"][leg]:
            workers[p].start()
            started.append(p)
        clocks = {p: ready[p].get(timeout=8) for p in POLICIES}
        impl = time.get_clock_info("monotonic").implementation
        check(
            all(c == dict(variant="candidate", clock_implementation=impl) for c in clocks.values())
        )
        with ClockTelemetry(root / "clock.jsonl"):
            ws = create_connection(LIMITS["endpoint"], timeout=3)
            ws.send(json.dumps(shadow.source.PROFILE["feeds"][0]["subscribe"][0]))
            ws.settimeout(0.002)
            warmup_start = time.monotonic_ns()
            cutoff = warmup_start + PLAN["warmup_ns"]
            while time.monotonic_ns() < cutoff:
                receive()
            calibration = calibrate(frames, metadata, envelope, cutoff)
            frozen = schedule(calibration, time.monotonic_ns(), leg)
            (root / "calibration.json").write_bytes(
                native.encoded(dict(calibration=calibration, schedule=frozen))
            )
            for p in POLICIES:
                queues[p].put(("start", frozen["anchors_ns"][p]), timeout=1)
            for frame in frames:
                fanout(frame)
            while time.monotonic_ns() < frozen["source_deadline_ns"]:
                check(all(workers[p].is_alive() for p in POLICIES))
                frame = receive()
                if frame is not None:
                    fanout(frame)
    except Exception as error:
        outcome, failure = "RETAINED_FAILURE", type(error).__name__
    finally:
        if ws is not None:
            try:
                ws.close(timeout=0.2)
            except Exception:
                outcome, failure = "RETAINED_FAILURE", "ShutdownFailure"
        for p in started:
            try:
                queues[p].put(("end", outcome == "COMPLETED"), timeout=1)
            except Full:
                outcome, failure = "RETAINED_FAILURE", "QueueCloseFailure"
        for p in started:
            workers[p].join(timeout=PLAN["join_timeout_seconds"])
            if workers[p].is_alive():
                workers[p].terminate()
                workers[p].join(timeout=1)
                outcome, failure = "RETAINED_FAILURE", "WorkerStopFailure"
        raw.close()
        dispatch.close()
        for q in [*queues.values(), *ready.values()]:
            q.cancel_join_thread()
            q.close()
    (root / "status.json").write_bytes(
        native.encoded(
            dict(
                outcome=outcome,
                failure_class=failure,
                warmup_start_ns=warmup_start,
                cutoff_ns=cutoff,
                configured=frozen is not None,
                raw_frames=len(frames),
                launch_order=PLAN["launch_orders"][leg],
                ready_clocks=clocks,
                clock_implementation=time.get_clock_info("monotonic").implementation,
            )
        )
    )


def capture(root):
    root = Path(root)
    check(not root.exists())
    root.mkdir(parents=True)
    (root / "plan.json").write_bytes(native.encoded(PLAN))
    (root / "methods.json").write_bytes(native.encoded(methods()))
    for leg in range(PLAN["legs"]):
        capture_leg(root / f"leg-{leg:02d}", leg)


def fingerprint(root):
    check(root.is_dir() and not root.is_symlink())
    paths = list(root.rglob("*"))
    check(len(paths) <= 150 and all(not p.is_symlink() for p in paths))
    files = sorted(p for p in paths if p.is_file())
    check(sum(p.stat().st_size for p in files) <= 260000000)
    return {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in files}


def empty_leg(leg, outcome):
    return dict(
        leg=leg,
        outcome=outcome,
        status_counts={p: dict(NOT_OBSERVED=LIMITS["slots"]) for p in POLICIES},
        matched_computed_frames=0,
        exact_feature_matches=0,
        bucket_statuses={p: ["NOT_OBSERVED"] * LIMITS["slots"] for p in POLICIES},
        clock_diagnostics=dict(samples=0, ntp_available_samples=0),
    )


def inspect_leg(root, leg):
    preflight = l2.decode((root / "preflight.json").read_bytes())
    if preflight["status"] == "FAILED":
        check({p.name for p in root.iterdir()} <= {"preflight.json", "metadata-response.json"})
        return empty_leg(leg, "PREFLIGHT_FAILED")
    strict_equal(preflight, dict(status="OK", error_class=None))
    state = l2.decode((root / "status.json").read_bytes())
    check(state["outcome"] in ("COMPLETED", "RETAINED_FAILURE"))
    check((state["failure_class"] is None) == (state["outcome"] == "COMPLETED"))
    strict_equal(state["launch_order"], PLAN["launch_orders"][leg])
    frames, dispatch = read_rows(root / "raw.jsonl"), read_rows(root / "dispatch.jsonl")
    check(
        type(state["raw_frames"]) is int
        and state["raw_frames"] == len(frames) <= PLAN["maximum_source_frames"]
    )
    if state["configured"] is False:
        check(
            state["outcome"] == "RETAINED_FAILURE"
            and len(dispatch) == 0
            and not (root / "calibration.json").exists()
        )
        return empty_leg(leg, "CALIBRATION_OR_SETUP_FAILED")
    check(state["configured"] is True)
    names = {
        "preflight.json",
        "metadata-response.json",
        "metadata-envelope.json",
        "status.json",
        "raw.jsonl",
        "dispatch.jsonl",
        "clock.jsonl",
        "calibration.json",
        *POLICIES,
    }
    check({p.name for p in root.iterdir()} == names)
    meta = l2.decode((root / "metadata-response.json").read_bytes())
    env = l2.decode((root / "metadata-envelope.json").read_bytes())
    warmup_start = l2.integer(state["warmup_start_ns"])
    check(env["available_ns"] <= warmup_start)
    cutoff = warmup_start + PLAN["warmup_ns"]
    check(state["cutoff_ns"] == cutoff)
    clocks = state["ready_clocks"]
    check(set(clocks) == set(POLICIES))
    check(
        all(
            c == dict(variant="candidate", clock_implementation=state["clock_implementation"])
            for c in clocks.values()
        )
    )
    last_r = env["available_ns"]
    for i, frame in enumerate(frames, 1):
        check(type(frame["frame_id"]) is int and frame["frame_id"] == i)
        check(last_r <= l2.integer(frame["received_ns"]))
        last_r = frame["received_ns"]
        check(
            0
            < len(base64.b64decode(frame["payload_base64"], validate=True))
            <= LIMITS["maximum_frame_bytes"]
        )
    frozen = l2.decode((root / "calibration.json").read_bytes())
    calibration = calibrate(frames, meta, env, cutoff)
    strict_equal(frozen["calibration"], calibration)
    times = schedule(calibration, frozen["schedule"]["frozen_at_ns"], leg)
    strict_equal(frozen["schedule"], times)
    check(
        times["frozen_at_ns"]
        >= max([cutoff] + [f["received_ns"] for f in frames if f["received_ns"] < cutoff])
    )
    check(len(dispatch) == len(frames))
    for i, (frame, sent) in enumerate(zip(frames, dispatch, strict=True), 1):
        check(sent["frame_id"] == i)
        order = PLAN["launch_orders"][(i - 1) % 6]
        strict_equal(sent["dispatch_order"], order)
        check(set(sent["dispatch_started_ns"]) <= set(POLICIES))
        check(
            all(
                l2.integer(t) >= max(frame["received_ns"], times["frozen_at_ns"])
                for t in sent["dispatch_started_ns"].values()
            )
        )
        check(sent["accepted"] == order[: len(sent["accepted"])])
        if state["outcome"] == "COMPLETED":
            strict_equal(sent["accepted"], order)
    decisions, outputs, details = {}, {}, {}
    for p in POLICIES:
        directory = root / p
        check({x.name for x in directory.iterdir()} == {"candidate.jsonl", "candidate-status.json"})
        status = l2.decode((directory / "candidate-status.json").read_bytes())
        anchor = times["anchors_ns"][p]
        check(
            status["variant"] == "candidate"
            and status["anchor_ns"] == anchor
            and status["clock_implementation"] == state["clock_implementation"]
        )
        check(
            status["outcome"] in ("COMPLETED", "RETAINED_FAILURE")
            and (status["failure_class"] is None) == (status["outcome"] == "COMPLETED")
        )
        engine = paired.QueuedEngine(meta, env, "candidate")
        events, outputs[p], durations, count, unavailable = [], {}, [], 0, False
        evaluation_durations = []
        for row in read_rows(directory / "candidate.jsonl"):
            if row["kind"] == "processed":
                check(
                    not unavailable
                    and type(row["frame_id"]) is int
                    and row["frame_id"] == count + 1
                )
                count += 1
                check(count <= len(frames) and p in dispatch[count - 1]["dispatch_started_ns"])
                frame, e = frames[count - 1], row["event"]
                check(e["processing_started_ns"] >= dispatch[count - 1]["dispatch_started_ns"][p])
                engine.now = iter(
                    e[k] for k in ["processing_started_ns", "book_read_ns", "completed_ns"]
                ).__next__
                strict_equal(
                    e,
                    engine.wire(
                        base64.b64decode(frame["payload_base64"], validate=True),
                        received_ns=frame["received_ns"],
                        connection_id=env["clock_id"],
                    ),
                )
                if e["feature_packet"] is not None:
                    outputs[p][count] = native.encoded(e["feature_packet"]["values"])
                    durations.append(e["completed_ns"] - frame["received_ns"])
                    if frame["received_ns"] >= times["window_start_ns"]:
                        evaluation_durations.append(e["completed_ns"] - frame["received_ns"])
            else:
                slot = len(events)
                check(slot < LIMITS["slots"])
                scheduled = anchor + (slot + 1) * INTERVAL
                if row["kind"] == "unobserved":
                    unavailable = True
                    check(status["outcome"] == "RETAINED_FAILURE")
                    strict_equal(row, shadow.unobserved(slot, scheduled))
                else:
                    check(not unavailable and row["kind"] == "decision")
                    engine.now = iter(row[k] for k in ["started_ns", "finished_ns"]).__next__
                    strict_equal(row, engine.decision(slot, scheduled))
                check(
                    times["window_start_ns"] + slot * INTERVAL
                    <= scheduled
                    < times["window_start_ns"] + (slot + 1) * INTERVAL
                )
                events.append(row)
        check(len(events) == LIMITS["slots"] and status["processed_frames"] == count)
        if status["outcome"] == "COMPLETED":
            check(count == len(frames))
        decisions[p] = events
        details[p] = dict(
            outcome=status["outcome"], source_to_completion_ns=shadow.distribution(durations)
        )
    common = set.intersection(*(set(outputs[p]) for p in POLICIES))
    equal = sum(len({outputs[p][i] for p in POLICIES}) == 1 for i in common)
    clock = read_rows(root / "clock.jsonl")
    check(len(clock) == 2 and [r["phase"] for r in clock] == ["before_session", "after_session"])
    check(clock[0]["monotonic_ns"] <= warmup_start <= clock[1]["monotonic_ns"])
    if state["outcome"] == "COMPLETED":
        check(clock[-1]["monotonic_ns"] >= times["source_deadline_ns"])
    return dict(
        leg=leg,
        outcome="COMPLETED"
        if state["outcome"] == "COMPLETED"
        and all(d["outcome"] == "COMPLETED" for d in details.values())
        else "RETAINED_FAILURE",
        status_counts={
            p: dict(sorted(Counter(e["status"] for e in decisions[p]).items())) for p in POLICIES
        },
        bucket_statuses={p: [e["status"] for e in decisions[p]] for p in POLICIES},
        calibration=calibration,
        schedule=times,
        policy_details=details,
        common_source_frames=len(frames),
        matched_computed_frames=len(common),
        exact_feature_matches=equal,
        clock_diagnostics=dict(
            samples=2, ntp_available_samples=sum(r["ntp"]["available"] is True for r in clock)
        ),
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
    check(fingerprint(root) == before)
    counts = {
        p: dict(sorted(sum((Counter(leg["status_counts"][p]) for leg in legs), Counter()).items()))
        for p in POLICIES
    }
    bucket_pairs = {}
    for a, b in [
        ("unshifted", "calibrated"),
        ("fixed_shift", "calibrated"),
        ("unshifted", "fixed_shift"),
    ]:
        c = Counter()
        for leg in legs:
            for x, y in zip(leg["bucket_statuses"][a], leg["bucket_statuses"][b], strict=True):
                c[
                    "both_ready"
                    if x == y == "READY"
                    else "left_only"
                    if x == "READY"
                    else "right_only"
                    if y == "READY"
                    else "neither_ready"
                ] += 1
        bucket_pairs[a + "__" + b] = {
            k: c[k] for k in ["both_ready", "left_only", "right_only", "neither_ready"]
        }
    screen = (
        all(
            leg["outcome"] == "COMPLETED"
            and leg["matched_computed_frames"] == leg["exact_feature_matches"]
            for leg in legs
        )
        and all(
            counts["calibrated"].get("READY", 0) > counts[p].get("READY", 0)
            for p in ["unshifted", "fixed_shift"]
        )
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
        declared_buckets=PLAN["legs"] * LIMITS["slots"],
        observer_decisions=PLAN["legs"] * LIMITS["slots"] * len(POLICIES),
        bucket_ready_pairs=bucket_pairs,
        matched_computed_frames=sum(x["matched_computed_frames"] for x in legs),
        exact_feature_matches=sum(x["exact_feature_matches"] for x in legs),
        descriptive_coverage_screen=screen,
        identical_scheduled_timestamps=False,
        shared_input_stream=True,
        immediate_worker_unchanged=True,
        timing_limits={
            k: LIMITS[k]
            for k in ["slots", "interval_ns", "maximum_lateness_ns", "maximum_feature_age_ns"]
        },
        clocks_qualified=False,
        host_qualified=False,
        statistical_inference_performed=False,
        new_financial_holdout=False,
        production_policy_selected=False,
        economic_outcomes_computed=0,
        account_actions=0,
        deployment_authorized=False,
        scope="Warm-up-only receipt phase calibration before six fresh short runs; matched 50ms buckets have different policy timestamps. Common stream/fast worker and equal counts/budget, not identical-time economic opportunities or isolated causality. No production/financial inference.",
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["capture", "inspect"])
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.mode == "capture":
            capture(args.source)
        print(json.dumps(inspect(args.source), sort_keys=True, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ArithmeticError, StopIteration):
        print(
            "BLOCKED_PHASE_POLLING: warm-up, frozen phase, common stream or original timing gates did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

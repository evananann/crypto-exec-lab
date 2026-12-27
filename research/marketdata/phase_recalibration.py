"""Post-reconnect causal phase proposals on an unchanged common bucket grid."""

import argparse
import base64
from hashlib import sha256
import json
import multiprocessing as mp
from pathlib import Path
from queue import Empty, Full, Queue
import sys
import threading
import time
from uuid import uuid4
import zlib

from research.clock_telemetry import ClockTelemetry
from research.marketdata import phase_reconnect as prior

LIMITS, INTERVAL, TOTAL_SLOTS, SEGMENTS = (
    prior.LIMITS,
    prior.INTERVAL,
    prior.TOTAL_SLOTS,
    prior.SEGMENTS,
)
POLICIES = ("frozen", "recalibrated")
check, strict_equal = prior.check, prior.strict_equal
l2, native, shadow = prior.l2, prior.native, prior.shadow
Journal, read_rows = prior.Journal, prior.read_rows
fetch_metadata, metadata_loop = prior.fetch_metadata, prior.metadata_loop
Engine, prepare = prior.Engine, prior.prepare
fingerprint = prior.fingerprint
PLAN = dict(prior.PLAN)
PLAN.update(
    kind="CAUSAL_POST_RECONNECT_RECALIBRATION_V1",
    development_result_sha256="26c39222bb7b3802874fd0a66cf39cbc53f56264b6d2aa8aca35f0ab76350223",
    launch_orders=[
        ["frozen", "recalibrated"],
        ["recalibrated", "frozen"],
        ["recalibrated", "frozen"],
        ["frozen", "recalibrated"],
        ["frozen", "recalibrated"],
        ["recalibrated", "frozen"],
    ],
    post_calibration_window_ns=2000000000,
    phase_activation_lead_ns=250000000,
    post_calibration="One fixed two-second receipt window from the new subscription send, new-connection frames only, minimum eight and last sixteen admitted updates. Same medoid/10ms headroom; real metadata available before the first selected connection receipt. No extension, retry, future message or outcome enters the fit.",
    policy="Both workers start at the identical initial calibrated phase and validate the same proposal with the same input prefix. Only recalibrated applies it; only to buckets beginning at least 250ms after parent freeze. A late/invalid/unavailable control keeps the frozen phase. No past bucket is rescheduled or counted again.",
    cadence="Exactly one decision in every original 50ms bucket. A single phase transition can have inter-poll spacing in (0,100ms); it is reported explicitly. All other scheduled spacings remain 50ms. Start/finish +5ms and receipt-age 20ms gates never change.",
    screen="Descriptive READY screen: complete/equivalent runs, six causal timely candidate activations, candidate full-post READY above frozen and wins in at least four sessions. Separately report post deadline non-worsening (candidate missed <= frozen). No significance, utility weighting or production promotion.",
    stopping_rule="Six fresh sixty-second sessions once, one planned +30s reconnect and one bounded causal recalibration attempt each. Keep all outage/training/lead/transition/fallback slots in the full 600-slot post half. No outcome-driven retries, duration changes or parameter tuning.",
)
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/phase_recalibration_v1"


def calibrate_new(frames, metadata, envelope, cutoff, connection_id, earliest):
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
        if frame["connection_id"] != connection_id or received < earliest or received >= cutoff:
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
                connection_id=connection_id,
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
    medoid = prior.short.phase_medoid([r["phase_ns"] for r in selected])
    return dict(
        cutoff_ns=cutoff,
        admission=admission,
        admitted_updates=len(updates),
        selected=selected,
        receipt_phase_medoid_ns=medoid,
        target_poll_phase_ns=(medoid + PLAN["feature_headroom_ns"]) % INTERVAL,
    )


def calibration_result(frames, history, env, new_connection, earliest):
    earliest = l2.integer(earliest)
    cutoff = earliest + PLAN["post_calibration_window_ns"]
    result = dict(
        status="FAILED",
        error_class=None,
        connection_id=new_connection,
        earliest_ns=earliest,
        cutoff_ns=cutoff,
        metadata_id=None,
        calibration=None,
    )
    try:
        eligible = [
            f
            for f in frames
            if f["connection_id"] == new_connection and earliest <= f["received_ns"] < cutoff
        ]
        check(bool(eligible))
        first = min(f["received_ns"] for f in eligible)
        candidates = [
            (entry["available_ns"], i)
            for i, entry in history.items()
            if entry["available_ns"] <= first
        ]
        check(bool(candidates))
        _, mid = max(candidates)
        result["metadata_id"] = mid
        entry = history[mid]
        ce = dict(clock_id=env["clock_id"], available_ns=entry["available_ns"])
        c = calibrate_new(frames, entry["metadata"], ce, cutoff, new_connection, earliest)
        result.update(status="OK", calibration=c)
    except (ValueError, TypeError, KeyError, ArithmeticError) as error:
        result["error_class"] = type(error).__name__
    return result


def freeze_proposal(result, window, started, frozen):
    window, started, frozen = [l2.integer(t) for t in [window, started, frozen]]
    check(result["cutoff_ns"] <= started <= frozen)
    offset = bucket = activation = None
    if result["status"] == "OK":
        offset = (result["calibration"]["target_poll_phase_ns"] - window % INTERVAL) % INTERVAL
        bucket = (frozen + PLAN["phase_activation_lead_ns"] - window + INTERVAL - 1) // INTERVAL
        if 0 <= bucket < TOTAL_SLOTS:
            activation = window + bucket * INTERVAL
        else:
            offset = bucket = None
    return dict(
        result=result,
        calculation_started_ns=started,
        frozen_at_ns=frozen,
        new_offset_ns=offset,
        activation_bucket=bucket,
        activation_ns=activation,
    )


def validate_proposal(proposal, frames, history, env, connections, window):
    source = proposal["result"]
    check(
        source["connection_id"] == connections["reconnected"]
        and source["earliest_ns"] >= window + PLAN["reconnect_offset_ns"]
    )
    expected = calibration_result(
        frames, history, env, connections["reconnected"], source["earliest_ns"]
    )
    strict_equal(source, expected)
    strict_equal(
        proposal,
        freeze_proposal(
            expected, window, proposal["calculation_started_ns"], proposal["frozen_at_ns"]
        ),
    )


class Calendar:
    def __init__(self, window, offset, policy):
        check(policy in POLICIES)
        self.window = l2.integer(window)
        self.initial_offset = l2.integer(offset)
        check(self.initial_offset < INTERVAL)
        self.policy = policy
        self.proposal = None
        self.applied = False
        self.seen = False

    def at(self, slot):
        check(type(slot) is int and 0 <= slot < TOTAL_SLOTS)
        offset = self.initial_offset
        if self.applied and slot >= self.proposal["activation_bucket"]:
            offset = self.proposal["new_offset_ns"]
        return self.window + slot * INTERVAL + offset

    def accept(self, proposal, next_slot, started, finished):
        check(not self.seen and type(next_slot) is int and 0 <= next_slot <= TOTAL_SLOTS)
        started, finished = l2.integer(started), l2.integer(finished)
        check(proposal["frozen_at_ns"] <= started <= finished)
        self.seen = True
        self.proposal = proposal
        timely = (
            proposal["result"]["status"] == "OK"
            and proposal["activation_ns"] is not None
            and next_slot <= proposal["activation_bucket"]
            and finished < proposal["activation_ns"]
        )
        self.applied = timely and self.policy == "recalibrated"
        reason = (
            "TIMELY_VALIDATED"
            if timely
            else "LATE_CONTROL"
            if proposal["activation_ns"] is not None
            else "NO_VALID_FUTURE_PROPOSAL"
        )
        return dict(
            kind="phase_control",
            policy=self.policy,
            next_slot=next_slot,
            started_ns=started,
            finished_ns=finished,
            timely=timely,
            applied=self.applied,
            reason=reason,
            initial_offset_ns=self.initial_offset,
            activation_bucket=proposal["activation_bucket"],
            activation_ns=proposal["activation_ns"],
            new_offset_ns=proposal["new_offset_ns"],
            transition_spacing_ns=INTERVAL + proposal["new_offset_ns"] - self.initial_offset
            if self.applied
            else INTERVAL,
        )


def schedule(calibration, frozen_at, leg):
    old = prior.schedule(calibration, frozen_at, leg)
    offset = old["offsets_ns"]["calibrated"]
    return dict(
        frozen_at_ns=old["frozen_at_ns"],
        window_start_ns=old["window_start_ns"],
        initial_offset_ns=offset,
        anchors_ns={p: old["anchors_ns"]["calibrated"] for p in POLICIES},
        source_deadline_ns=old["source_deadline_ns"],
    )


def methods():
    root = Path(__file__).resolve().parents[2]
    paths = [Path(__file__), Path(__file__).with_name("phase_recalibration_audit.py")]
    return {
        **prior.methods(),
        **{str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in paths},
    }


def worker(root, metadata, envelope, connections, policy, inbox, ready):
    root = Path(root)
    journal = Journal(root / "worker.jsonl.gz")
    slot, anchor, count, event_count = 0, None, 0, 0
    outcome, failure = "COMPLETED", None
    impl = time.get_clock_info("monotonic").implementation
    try:
        ready.put(dict(clock_implementation=impl), timeout=1)
        start = inbox.get(timeout=8)
        check(start[0] == "start" and len(start) == 4)
        anchor = l2.integer(start[1])
        engine = Engine(metadata, envelope, connections, l2.integer(start[2]))
        calendar = Calendar(anchor + INTERVAL - (start[3]), start[3], policy)
        frames = []
        history = {0: dict(metadata=metadata, available_ns=envelope["available_ns"])}
        closed = False
        while slot < TOTAL_SLOTS or not closed:
            now = time.monotonic_ns()
            check(now <= anchor + TOTAL_SLOTS * INTERVAL + 2500000000)
            while slot < TOTAL_SLOTS and now >= calendar.at(slot):
                prepare(engine, journal)
                event = engine.decision(slot % LIMITS["slots"], calendar.at(slot))
                journal.write(
                    dict(
                        kind="decision",
                        global_slot=slot,
                        segment=slot // LIMITS["slots"],
                        event=event,
                    )
                )
                slot += 1
                now = time.monotonic_ns()
            if closed:
                check(slot == TOTAL_SLOTS)
                break
            timeout = 0.002
            if slot < TOTAL_SLOTS:
                timeout = min(
                    timeout,
                    max(0.000001, (calendar.at(slot) - time.monotonic_ns()) / 1e9),
                )
            try:
                item = inbox.get(timeout=timeout)
            except Empty:
                continue
            if item[0] == "end":
                check(len(item) == 2 and item[1] is True and slot == TOTAL_SLOTS)
                closed = True
            else:
                check(
                    len(item) == 6
                    and item[0] in ("wire", "metadata", "phase")
                    and item[1] == event_count + 1
                )
                event_count += 1
                prepare(engine, journal)
                if item[0] == "wire":
                    count += 1
                    check(item[2] == count)
                    frames.append(
                        dict(
                            frame_id=count,
                            received_ns=item[3],
                            payload_base64=base64.b64encode(item[4]).decode(),
                            connection_id=item[5],
                        )
                    )
                    e = engine.wire(item[4], received_ns=item[3], connection_id=item[5])
                    journal.write(
                        dict(kind="processed", dispatch_id=event_count, frame_id=count, event=e)
                    )
                    check(e["receipt"]["status"] != "REJECTED")
                elif item[0] == "phase":
                    proposal = l2.decode(item[4])
                    started_control = l2.integer(engine.now())
                    check(engine.last_finished <= started_control)
                    validate_proposal(
                        proposal, frames, history, envelope, connections, calendar.window
                    )
                    finished_control = l2.integer(engine.now())
                    check(started_control <= finished_control)
                    e = calendar.accept(proposal, slot, started_control, finished_control)
                    engine.last_finished = finished_control
                    journal.write(
                        dict(
                            kind="recalibrated",
                            dispatch_id=event_count,
                            proposal_id=item[2],
                            event=e,
                        )
                    )
                else:
                    called = time.monotonic_ns()
                    try:
                        e = engine.renew(l2.decode(item[4]), item[3], item[2])
                    except Exception as error:
                        journal.write(
                            dict(
                                kind="control_rejected",
                                dispatch_id=event_count,
                                metadata_id=item[2],
                                started_ns=called,
                                finished_ns=time.monotonic_ns(),
                                error_class=type(error).__name__,
                            )
                        )
                        raise
                    history[item[2]] = dict(metadata=l2.decode(item[4]), available_ns=item[3])
                    journal.write(
                        dict(kind="renewed", dispatch_id=event_count, metadata_id=item[2], event=e)
                    )
    except Exception as error:
        outcome, failure = "RETAINED_FAILURE", type(error).__name__
    finally:
        if anchor is not None:
            for i in range(slot, TOTAL_SLOTS):
                journal.write(
                    dict(
                        kind="unobserved",
                        global_slot=i,
                        segment=i // LIMITS["slots"],
                        event=shadow.unobserved(i % LIMITS["slots"], calendar.at(i)),
                    )
                )
        journal.close()
        (root / "status.json").write_bytes(
            native.encoded(
                dict(
                    outcome=outcome,
                    failure_class=failure,
                    anchor_ns=anchor,
                    processed_frames=count,
                    processed_dispatches=event_count,
                    clock_implementation=impl,
                )
            )
        )


def capture_leg(root, leg):
    from websocket import create_connection, WebSocketTimeoutException

    root.mkdir()
    try:
        initial = fetch_metadata()
        body = base64.b64decode(initial["payload_base64"])
        (root / "metadata-response.json").write_bytes(body)
        metadata = l2.decode(body)
    except Exception as error:
        (root / "preflight.json").write_bytes(
            native.encoded(dict(status="FAILED", error_class=type(error).__name__))
        )
        return
    (root / "preflight.json").write_bytes(native.encoded(dict(status="OK", error_class=None)))
    (root / "metadata-preflight.json").write_bytes(native.encoded(initial))
    envelope = dict(clock_id=uuid4().hex, available_ns=initial["available_ns"])
    (root / "metadata-envelope.json").write_bytes(native.encoded(envelope))
    connections = dict(initial=envelope["clock_id"], reconnected=uuid4().hex)
    (root / "connections.json").write_bytes(native.encoded(connections))
    ctx = mp.get_context("spawn")
    queues = {p: ctx.Queue(maxsize=PLAN["queue_capacity_frames"]) for p in POLICIES}
    ready = {p: ctx.Queue(maxsize=1) for p in POLICIES}
    for p in POLICIES:
        (root / p).mkdir()
    workers = {
        p: ctx.Process(
            target=worker,
            args=(str(root / p), metadata, envelope, connections, p, queues[p], ready[p]),
        )
        for p in POLICIES
    }
    raw, dispatched, refreshes = [
        Journal(root / name) for name in ("raw.jsonl.gz", "dispatch.jsonl.gz", "metadata.jsonl.gz")
    ]
    lifecycle = Journal(root / "lifecycle.jsonl.gz")
    active_connection = connections["initial"]
    reconnect_attempted = False
    recalibration_attempted = False
    new_subscription = None
    metadata_history = {0: dict(metadata=metadata, available_ns=envelope["available_ns"])}
    stop, results = threading.Event(), Queue(maxsize=4)
    thread = threading.Thread(
        target=metadata_loop, args=(envelope["available_ns"], stop, results), daemon=True
    )
    ws, frozen, warmup_start, cutoff = None, None, None, None
    started, clocks, frames = [], {}, []
    outcome, failure, event_count = "COMPLETED", None, 0

    def fanout(kind, source_id, source_time, payload, connection_id=None):
        nonlocal event_count
        event_count += 1
        order = list(POLICIES if event_count % 2 else reversed(POLICIES))
        times, accepted = {}, []
        try:
            for p in order:
                times[p] = time.monotonic_ns()
                queues[p].put(
                    (kind, event_count, source_id, source_time, payload, connection_id), timeout=0.1
                )
                accepted.append(p)
        finally:
            dispatched.write(
                dict(
                    dispatch_id=event_count,
                    event_type=kind,
                    source_id=source_id,
                    dispatch_order=order,
                    dispatch_started_ns=times,
                    accepted=accepted,
                )
            )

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
        f = dict(
            frame_id=len(frames) + 1,
            received_ns=received,
            payload_base64=base64.b64encode(payload).decode(),
            connection_id=active_connection,
        )
        raw.write(f)
        frames.append(f)
        return f

    def drain(active):
        while True:
            try:
                event = results.get_nowait()
            except Empty:
                return
            used = active and event["status"] == "OK"
            refreshes.write(dict(used=used, event=event))
            if active:
                check(event["status"] == "OK")
                metadata_history[event["metadata_id"]] = dict(
                    metadata=l2.decode(base64.b64decode(event["payload_base64"])),
                    available_ns=event["available_ns"],
                )
                fanout(
                    "metadata",
                    event["metadata_id"],
                    event["available_ns"],
                    base64.b64decode(event["payload_base64"]),
                )

    try:
        check(sys.platform == "linux")
        for p in PLAN["launch_orders"][leg]:
            workers[p].start()
            started.append(p)
        clocks = {p: ready[p].get(timeout=8) for p in POLICIES}
        check(
            all(
                c == dict(clock_implementation=time.get_clock_info("monotonic").implementation)
                for c in clocks.values()
            )
        )
        with ClockTelemetry(root / "clock.jsonl"):
            ws = create_connection(LIMITS["endpoint"], timeout=3)
            ws.send(json.dumps(shadow.source.PROFILE["feeds"][0]["subscribe"][0]))
            ws.settimeout(0.002)
            warmup_start = time.monotonic_ns()
            cutoff = warmup_start + PLAN["warmup_ns"]
            while time.monotonic_ns() < cutoff:
                receive()
            calibration = prior.short.calibrate(frames, metadata, envelope, cutoff)
            frozen = schedule(calibration, time.monotonic_ns(), leg)
            (root / "calibration.json").write_bytes(
                native.encoded(dict(calibration=calibration, schedule=frozen))
            )
            reconnect_at = frozen["window_start_ns"] + PLAN["reconnect_offset_ns"]
            for p in POLICIES:
                queues[p].put(
                    ("start", frozen["anchors_ns"][p], reconnect_at, frozen["initial_offset_ns"]),
                    timeout=1,
                )
            for f in frames:
                fanout(
                    "wire",
                    f["frame_id"],
                    f["received_ns"],
                    base64.b64decode(f["payload_base64"]),
                    f["connection_id"],
                )
            thread.start()
            while time.monotonic_ns() < frozen["source_deadline_ns"]:
                check(all(workers[p].is_alive() for p in POLICIES))
                drain(True)
                if not reconnect_attempted and time.monotonic_ns() >= reconnect_at:
                    reconnect_attempted = True
                    event = dict(
                        scheduled_ns=reconnect_at,
                        old_connection_id=connections["initial"],
                        new_connection_id=connections["reconnected"],
                        close_started_ns=time.monotonic_ns(),
                        close_finished_ns=None,
                        connect_started_ns=None,
                        connected_ns=None,
                        subscription_sent_ns=None,
                        status="FAILED",
                        error_class=None,
                    )
                    try:
                        ws.close(timeout=0.2)
                        ws = None
                        event["close_finished_ns"] = time.monotonic_ns()
                        event["connect_started_ns"] = time.monotonic_ns()
                        ws = create_connection(LIMITS["endpoint"], timeout=3)
                        event["connected_ns"] = time.monotonic_ns()
                        ws.send(json.dumps(shadow.source.PROFILE["feeds"][0]["subscribe"][0]))
                        event["subscription_sent_ns"] = time.monotonic_ns()
                        new_subscription = event["subscription_sent_ns"]
                        ws.settimeout(0.002)
                        active_connection = connections["reconnected"]
                        event["status"] = "COMPLETED"
                    except Exception as error:
                        event["error_class"] = type(error).__name__
                        raise
                    finally:
                        lifecycle.write(event)
                if (
                    new_subscription is not None
                    and not recalibration_attempted
                    and time.monotonic_ns() >= new_subscription + PLAN["post_calibration_window_ns"]
                ):
                    recalibration_attempted = True
                    began = time.monotonic_ns()
                    candidate = calibration_result(
                        frames,
                        metadata_history,
                        envelope,
                        connections["reconnected"],
                        new_subscription,
                    )
                    proposal = freeze_proposal(
                        candidate, frozen["window_start_ns"], began, time.monotonic_ns()
                    )
                    (root / "recalibration.json").write_bytes(native.encoded(proposal))
                    fanout("phase", 1, proposal["frozen_at_ns"], native.encoded(proposal))
                f = receive()
                if f is not None:
                    fanout(
                        "wire",
                        f["frame_id"],
                        f["received_ns"],
                        base64.b64decode(f["payload_base64"]),
                        f["connection_id"],
                    )
            drain(True)
    except Exception as error:
        outcome, failure = "RETAINED_FAILURE", type(error).__name__
    finally:
        stop.set()
        if thread.ident is not None:
            thread.join(timeout=6)
            if thread.is_alive():
                outcome, failure = "RETAINED_FAILURE", "MetadataThreadStopFailure"
        drain(False)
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
        for j in (raw, dispatched, refreshes, lifecycle):
            j.close()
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
                dispatches=event_count,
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["capture", "inspect"])
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.mode == "capture":
            capture(args.source)
        from research.marketdata.phase_recalibration_audit import inspect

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
            "BLOCKED_PHASE_RECALIBRATION: original session, cutover, snapshot recovery or fixed timing gates did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

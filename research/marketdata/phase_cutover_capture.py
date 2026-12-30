"""FIFO cutover fresh deadline-guard experiment, with every original bucket retained."""

import argparse
import base64
from hashlib import sha256
import itertools
import multiprocessing as mp
from pathlib import Path
from queue import Empty, Full, Queue
import sys
import threading
import time
from uuid import uuid4

from research.clock_telemetry import ClockTelemetry
from research.marketdata import phase_deadline_capture as previous
from research.marketdata import phase_transport as reference, phase_deadline_policy as policy
from research.marketdata import phase_cutover_engine as boundary

old = reference.old
prior = reference.prior
LIMITS, INTERVAL, TOTAL_SLOTS = reference.LIMITS, reference.INTERVAL, reference.TOTAL_SLOTS
POLICIES = policy.POLICIES
check, strict_equal, l2, native, shadow = (
    reference.check,
    reference.strict_equal,
    reference.l2,
    reference.native,
    reference.shadow,
)
Journal, read_rows = reference.Journal, reference.read_rows
transport = reference.transport
prediction = reference.prediction
fetch_metadata, metadata_loop = reference.fetch_metadata, reference.metadata_loop
Engine, prepare = boundary.Engine, reference.prepare
Calendar = policy.Calendar
calibration_result, freeze_proposal, validate_proposal = (
    reference.calibration_result,
    reference.freeze_proposal,
    reference.validate_proposal,
)
ORDERS = list(itertools.permutations(POLICIES))
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/phase_cutover_v1"
PLAN = dict(previous.PLAN)
PLAN.update(
    kind="FIFO_CUTOVER_DEADLINE_GUARD_FRESH_V1",
    policies=list(POLICIES),
    launch_orders=[list(x) for x in ORDERS],
    previous_result_sha256="0984d3488bf5279691e1ddc84069afbfe069350132199086e2c766ef2e63bd81",
    design="Three arms share each fresh stream: frozen, unconditional recalibrated, and guarded. Eighteen once-only 60s sessions, three fixed batches of six, planned +30s reconnect, balanced launch and all six dispatch permutations. The prior two-worker recording is diagnosis only and never pooled. Three-worker resource load is a changed environment shared by all fresh arms, not an isolated old/new implementation comparison.",
    candidate="All arms validate the identical original proposal and compute the same fixed receipt-only forecast inside the measured control interval. Guarded applies only when that forecast is available and strictly positive. After its first actual post-activation MISSED_SLOT, guarded freezes exactly one rollback to the original phase in a bucket starting >=250ms after feedback completion and not earlier than the next unconsumed slot. No current/past bucket changes, re-arm, extra calibration or other-arm/future outcome access. A terminal miss with no future bucket is retained with no action.",
    primary="All 600 original post slots per arm/session, all 10800 per arm overall. Report READY and MISSED_SLOT independently for every session and fixed batch. The guarded engineering screen requires 18 complete/equivalent sessions, timely guarded activation in at least one session per batch, strictly more guarded READY than frozen in every batch, and guarded post misses <= both unconditional and frozen separately in every batch. No weighted score, available-case substitute, significance test or production selection. No eligible activation in a batch is inconclusive, not support.",
    timing="Unchanged 50ms original bucket grid, 5ms actual start/finish deadline, 20ms receipt age, 30s metadata expiry, same 2s last16/min8 medoid +10ms, >=250ms phase activation lead. One activation and at most one rollback can each have spacing in (0,100ms); other scheduled spacings stay 50ms. Never skip or duplicate a bucket.",
    stopping_rule="Eighteen fresh sessions once; no mid-collection outcome inspection, replacements, retuning or outcome-driven extension. All original gap, calibration, activation/rollback lead, stale, missed, fallback, rejected and unobserved slots remain. Bounded transport recovery unchanged.",
    diagnosis="The earlier batch0 net +4 misses are observational start-lateness differences, not decision-service overruns or transition-slot failures. Recorded-operation overlap is accounting; residual wait is not identified as pure OS scheduling. Gating/rollback is a new testable safety candidate, not a demonstrated cure for unknown scheduling stalls.",
    chronology="Commit the capture and policy, then save runtime plan/method hashes before session one. Local protocol freeze, not independently timestamped registration. Keep the old two-arm trial, blind engineering abort and failed/incomplete conclusions unchanged.",
    orders_enabled=False,
)


PLAN.update(
    stream_cutover="A fixed-time cutover clears only the decision cache; stream decoder and physical generation remain until shared FIFO DISCONNECT/CONNECTED controls. Every queued frame is reconstructed identically from that ordered prefix, even if its old-generation computation completes after the scheduled boundary. Such a result is recorded but cannot populate the decision cache. Post-boundary READY requires a physically connected post-era generation and new snapshot. Initial-control retirement uses control availability time, never worker processing order.",
    design="Eighteen once-only fresh 60s sessions in three batches, three contemporaneous frozen/unconditional/guarded arms; six balanced launch/dispatch permutations. Same forecast gate, one future-only rollback, original buckets and all gap slots. Prior trials are not pooled.",
    diagnosis="The prior session-1 frame-321 noncommon result is a scheduled-decision cutover versus stream-drain race. New source-ordered reconstruction separates measured computation from eligibility without admitting an old feature into post-cutover decisions. Retain the old inconclusive endpoint unchanged.",
    chronology="Commit boundary engine, capture and tests before capture; save plan/method hashes before session one. Local freeze only. Eighteen attempts once, no outcome inspection during collection, replacements, tuning or extension.",
)


PLAN["policy_screen"] = PLAN["primary"]
PLAN["predictive_screen"] = (
    "Historical predictor acceptance rule is a reference only; this fresh trial uses the explicit three-arm policy_screen, without refitting or selecting the predictor."
)


def dispatch_order(event_count):
    check(type(event_count) is int and event_count > 0)
    return list(ORDERS[(event_count - 1) % 6])


def schedule(calibration, frozen_at, leg):
    result = reference.schedule(calibration, frozen_at, leg)
    anchor = result["anchors_ns"]["frozen"]
    result["anchors_ns"] = {p: anchor for p in POLICIES}
    return result


def methods():
    root = Path(__file__).resolve().parents[2]
    return {
        **reference.methods(),
        **{
            str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), Path(policy.__file__), Path(boundary.__file__), Path(previous.__file__))
        },
    }


def worker(root, metadata, envelope, connections, policy, inbox, ready):
    root = Path(root)
    journal = Journal(root / "worker.jsonl.gz")
    slot, anchor, count, event_count = 0, None, 0, 0
    outcome, failure = "COMPLETED", None
    impl = time.get_clock_info("monotonic").implementation
    try:
        ready.put(dict(clock_implementation=impl), timeout=1)
        start = inbox.get(timeout=25)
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
                source_slot = slot
                slot += 1
                if calendar.feedback_due(event, source_slot):
                    feedback_started = time.monotonic_ns()
                    feedback_finished = time.monotonic_ns()
                    feedback = calendar.feedback(
                        event, source_slot, slot, feedback_started, feedback_finished
                    )
                    engine.last_finished = feedback_finished
                    journal.write(dict(kind="deadline_feedback", event=feedback))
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
                    and item[0] in ("wire", "metadata", "phase", "transport")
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
                elif item[0] == "transport":
                    control = l2.decode(item[4])
                    e = engine.recover(control)
                    journal.write(dict(kind="transport", dispatch_id=event_count, event=e))
                elif item[0] == "phase":
                    proposal = l2.decode(item[4])
                    started_control = l2.integer(engine.now())
                    check(engine.last_finished <= started_control)
                    validate_proposal(
                        proposal, frames, history, envelope, connections, calendar.window
                    )
                    calendar.assess(proposal)  # identical causal forecast work in every arm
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
    from websocket import (
        create_connection,
        WebSocketTimeoutException,
        WebSocketConnectionClosedException,
    )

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
    handshakes = Journal(root / "handshakes.jsonl.gz")
    recoveries = 0
    recovery_requested = None
    transport_exhausted = False
    transport_count = 0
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
        order = dispatch_order(event_count)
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
        nonlocal recovery_requested
        if ws is None:
            time.sleep(0.002)
            return None
        try:
            payload = ws.recv()
        except WebSocketTimeoutException:
            return None
        except WebSocketConnectionClosedException:
            recovery_requested = "PEER_CLOSED"
            return None
        if payload in ("", b""):
            recovery_requested = "PEER_CLOSED"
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
        if transport.upgrade(payload):
            recovery_requested = "UPGRADE_64008"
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

    def reopen(reason, cid, era):
        nonlocal ws, active_connection, transport_count, transport_exhausted
        # Disconnect is dispatched before any blocking open/backoff.
        started_open = time.monotonic_ns()
        if frozen is not None:
            transport_count += 1
            control = dict(
                available_ns=started_open, connection_id=None, era=era, reason="DISCONNECT"
            )
            fanout("transport", transport_count, started_open, native.encoded(control))
        close_error = None
        if ws is not None:
            try:
                ws.close(timeout=0.2)
            except Exception as error:
                close_error = type(error).__name__
        ws = None
        event = dict(
            kind="connection",
            reason=reason,
            old_connection_id=active_connection,
            new_connection_id=cid,
            started_ns=started_open,
            subscription_sent_ns=None,
            status="FAILED",
            close_error_class=close_error,
        )
        ws = transport.connect(
            create_connection,
            handshakes,
            phase=reason,
            deadline_ns=started_open + 15000000000
            if frozen is None
            else frozen["source_deadline_ns"],
        )
        if ws is not None:
            available = time.monotonic_ns()
            active_connection = cid
            event.update(subscription_sent_ns=ws._cel_subscription_sent_ns, status="CONNECTED")
            if frozen is not None:
                transport_count += 1
                control = dict(
                    available_ns=available, connection_id=cid, era=era, reason="CONNECTED"
                )
                fanout("transport", transport_count, available, native.encoded(control))
        else:
            transport_exhausted = True
        event["finished_ns"] = time.monotonic_ns()
        lifecycle.write(event)
        return event["subscription_sent_ns"]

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
            reopen("INITIAL", connections["initial"], "initial")
            check(ws is not None)
            warmup_start = time.monotonic_ns()
            cutoff = warmup_start + PLAN["warmup_ns"]
            while time.monotonic_ns() < cutoff:
                receive()
            check(recovery_requested is None)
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
                    recovery_requested = None  # the planned cutover also retires any pending notice
                    new_subscription = reopen("PLANNED", connections["reconnected"], "post")
                if recovery_requested is not None:
                    check(recoveries < transport.POLICY["maximum_unplanned_reconnects"])
                    recoveries += 1
                    reason = recovery_requested
                    recovery_requested = None
                    era = "post" if time.monotonic_ns() >= reconnect_at else "initial"
                    reopen(reason, uuid4().hex, era)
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
            if transport_exhausted:
                outcome, failure = "RETAINED_FAILURE", "TransportAttemptBudgetExhausted"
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
        for j in (raw, dispatched, refreshes, lifecycle, handshakes):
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
    for session in range(18):
        capture_leg(root / f"session-{session:02d}", session % 6)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args(argv)
    capture(args.source)
    print("DEADLINE_GUARD_CAPTURE_RETURNED; no outcomes inspected")


if __name__ == "__main__":
    main()

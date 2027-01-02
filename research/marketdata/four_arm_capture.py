"""Four-arm single-attempt capture adapter, with every original bucket retained."""

import base64
from hashlib import sha256
import multiprocessing as mp
from pathlib import Path
from queue import Empty, Full, Queue
import sys
import threading
import time
from uuid import uuid4

from research.clock_telemetry import ClockTelemetry
from research.marketdata import phase_cutover_capture as previous
from research.marketdata import phase_transport as reference, phase_deadline_policy as policy
from research.marketdata import phase_cutover_engine as boundary
from research.marketdata import execution_calendar as control, execution_prefix as packets
from research.marketdata import execution_eligibility as execution
from research.marketdata import execution_eligibility_protocol as definition

old = reference.old
prior = reference.prior
LIMITS, INTERVAL, TOTAL_SLOTS = reference.LIMITS, reference.INTERVAL, reference.TOTAL_SLOTS
POLICIES = definition.ARMS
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
Calendar = control.Calendar
calibration_result, freeze_proposal, validate_proposal = (
    reference.calibration_result,
    reference.freeze_proposal,
    reference.validate_proposal,
)
ORDERS = definition.launch_orders()
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/four_arm_adapter_v1"
PLAN = dict(previous.PLAN)
PLAN.update(
    kind="FOUR_ARM_EXECUTION_ADAPTER_V1",
    policies=list(POLICIES),
    launch_orders=ORDERS,
    sessions=24,
    batches=3,
    primary=definition.PLAN["primary"],
    policy_screen=definition.PLAN["primary"],
    design="Four-arm single-attempt adapter for the separately frozen prospective definition. No cohort is started or capture readiness claimed by importing this module.",
    capture_purpose="ENGINEERING_QUALIFICATION_ONLY",
    definition_sha256=sha256(definition.bundle()["protocol.json"]).hexdigest(),
    prefix_export="Own-worker, all selected IDs and all forty scheduled polls; censor absent or after-cutoff evidence to None. Exact native replay rebuilds packets before accepting any gate.",
    stopping_rule="A caller-authorized qualification attempt only, with 120s watchdog. No prospective cohort runner, UTC start manifest or live qualification exists yet.",
    orders_enabled=False,
)


def dispatch_order(event_count, session_index=0):
    check(type(event_count) is int and event_count > 0)
    check(type(session_index) is int and 0 <= session_index < 24)
    return list(ORDERS[(event_count - 1 + session_index) % 24])


def schedule(calibration, frozen_at, leg):
    result = reference.schedule(calibration, frozen_at, leg % 6)
    anchor = result["anchors_ns"]["frozen"]
    result["anchors_ns"] = {p: anchor for p in POLICIES}
    return result


def methods():
    root = Path(__file__).resolve().parents[2]
    return {
        **previous.methods(),
        **{
            str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
            for p in (
                Path(__file__),
                Path(policy.__file__),
                Path(boundary.__file__),
                Path(previous.__file__),
                Path(control.__file__),
                Path(packets.__file__),
                Path(execution.__file__),
                Path(definition.__file__),
                Path(__file__).with_name("four_arm_audit.py"),
            )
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
        ledger = packets.PrefixLedger(policy, envelope["clock_id"])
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
                ledger.decision(slot, event)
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
                    ledger.wire(count, e)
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
                    packet = ledger.export(
                        proposal,
                        dict(
                            window_start_ns=calendar.window,
                            initial_offset_ns=calendar.initial_offset,
                        ),
                        proposal["result"]["cutoff_ns"],
                    )
                    exported = l2.integer(engine.now())
                    if packet is not None:
                        packet["assembled_ns"] = exported
                    assessment_started = l2.integer(engine.now())
                    calendar.assess(proposal)
                    score = execution.assess(
                        packet,
                        proposal,
                        dict(
                            window_start_ns=calendar.window,
                            initial_offset_ns=calendar.initial_offset,
                        ),
                    )
                    calendar.prepare_control(proposal, slot, score, assessment_started)
                    finished_control = l2.integer(engine.now())
                    check(started_control <= exported <= assessment_started <= finished_control)
                    e = calendar.accept_control(
                        proposal, slot, started_control, finished_control, score, assessment_started
                    )
                    engine.last_finished = finished_control
                    journal.write(
                        dict(
                            kind="recalibrated",
                            dispatch_id=event_count,
                            proposal_id=item[2],
                            event=e,
                            prefix_packet=packet,
                            exported_ns=exported,
                            assessment_started_ns=assessment_started,
                            execution_assessment=score,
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


def _capture_leg(root, leg):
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
        order = dispatch_order(event_count, leg)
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


def _qualification_child(root, attempt):
    import os

    os.setsid()
    _capture_leg(Path(root), attempt)


def qualify(root, attempt=0, *, allow_public_network=False):
    """One explicitly requested engineering attempt, never the prospective cohort.

    Network is disabled by default. The parent owns a process group and a fixed
    120-second wall watchdog, including setup and cleanup. No replacement run.
    """
    import os
    import signal

    check(allow_public_network is True and sys.platform == "linux")
    check(type(attempt) is int and 0 <= attempt < 24)
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    manifest = dict(
        purpose="ENGINEERING_QUALIFICATION_ONLY",
        attempt=attempt,
        plan=PLAN,
        methods=methods(),
        study_started=False,
        capture_ready=False,
        orders_enabled=False,
    )
    (root / "manifest.json").write_bytes(native.encoded(manifest))
    process = mp.get_context("spawn").Process(
        target=_qualification_child, args=(str(root / "source"), attempt)
    )
    process.start()
    process.join(timeout=120)
    timed_out = process.is_alive()
    if timed_out:
        # setsid runs before any network or worker creation. If it has not yet
        # executed, kill only the child; never signal the caller's process group.
        if os.getpgid(process.pid) == process.pid:
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.join(timeout=1)
    result = dict(
        timed_out=timed_out,
        exitcode=process.exitcode,
        stopped=not process.is_alive(),
        original_slots_per_arm=1200,
        study_started=False,
        capture_ready=False,
    )
    (root / "qualification-status.json").write_bytes(native.encoded(result))
    check(result["stopped"])
    return result

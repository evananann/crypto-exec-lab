"""Versioned paired phase harness with finite transport recovery; no orders."""

import argparse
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
from research.marketdata import phase_recalibration as old, okx_transport as transport
from research.marketdata import phase_prediction as prediction

prior = old.prior
LIMITS, INTERVAL, TOTAL_SLOTS, SEGMENTS = old.LIMITS, old.INTERVAL, old.TOTAL_SLOTS, old.SEGMENTS
POLICIES = old.POLICIES
check, strict_equal, l2, native, shadow = (
    old.check,
    old.strict_equal,
    old.l2,
    old.native,
    old.shadow,
)
Journal, read_rows = old.Journal, old.read_rows
fetch_metadata, metadata_loop = old.fetch_metadata, old.metadata_loop
schedule, Calendar = old.schedule, old.Calendar
calibration_result, freeze_proposal, validate_proposal = (
    old.calibration_result,
    old.freeze_proposal,
    old.validate_proposal,
)
prepare = old.prepare
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/phase_transport_v1"
PLAN = dict(old.PLAN)
PLAN.update(
    kind="TRANSPORT_AWARE_PHASE_PREDICTION_V1",
    sessions=18,
    batches=3,
    transport_policy=transport.POLICY,
    design="Three consecutive fixed six-session batches, each sixty seconds, frozen versus recalibrated, one planned +30s reconnect. Only transport recovery changes; all prior publications remain immutable. Rotate launch and dispatch exactly as before.",
    recovery="Route exact 64008 notices separately, invalidate at worker processing, require a new physical connection and snapshot. At most two unplanned recoveries per session. One fixed three-attempt handshake budget per open with 1s/2s backoff; only 429/5xx listed in policy or transport timeout/connection errors retry. Never retry 401/403, switch hosts, extend a window or replace a session. Record safe HTTP status/Retry-After only. Planned/upgrade gaps remain in all slots.",
    calibration="Keep initial two-second fit and one planned-post-subscription two-second fit, last sixteen/minimum eight, medoid +10ms, >=250ms future activation. No extra fit after an upgrade. If the chosen planned generation is interrupted during calibration, its original proposal fails or falls back; never extend or replace its prefix.",
    fairness="Both arms receive identical source/control sequence with alternating dispatch order and validate the same phase proposal. Fixed 1200 original 50ms buckets, actual 5ms start/finish deadline, 20ms receipt age, 30s metadata expiry. No softened timing or skipped gap slot.",
    predictor=prediction.PLAN,
    primary=prediction.PLAN["primary"],
    predictive_screen=prediction.PLAN["screen"],
    startup_budget_ns=15000000000,
    worker_start_timeout_seconds=25,
    handshake_denials="401/403/404 or unsupported Retry-After do not retry; no alternate URL or proxy. Expired source-window budgets cannot start further attempts.",
    engineering_abort="de62b38: blind abort of mechanically invalid connection-id retirement; preserve raw pilot and original code, no READY/model outcome inspection or inclusion in new endpoint",
    previous_result_sha256="096e589b9acb9790488b48cbf2943c438c75def6aa93643265ddc450670d3547",
    stopping_rule="Attempt exactly 18 sessions once, no outcome inspection between sessions, replacements, parameter tuning or outcome-driven extension. Handshake retries are bounded transport attempts within a session, not new sample attempts. Initial failure leaves 1200 unknown slots; in-window transport exhaustion keeps the original calendar and marks the trial incomplete.",
    chronology="Commit source/predictor/transport policy and save plan plus method hashes before first capture. Forecasts are reconstructed offline from the causal prefix, not represented as live-written or externally timestamped registration.",
    orders_enabled=False,
)


def methods():
    root = Path(__file__).resolve().parents[2]
    return {
        **prediction.methods(),
        **{
            str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest()
            for path in (Path(__file__), Path(transport.__file__))
        },
    }


class Engine(old.Engine):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.known = set(self.connections.values())
        self.retired = set()
        self.connected_ids = {self.connections["initial"]}

    def cutover(self):
        current = self.active_connection
        result = super().cutover()
        self.retired.add(current)
        result["retired_connection_id"] = current
        return result

    def recover(self, control):
        started = l2.integer(self.now())
        check(self.last_finished <= started and control["available_ns"] <= started)
        check(set(control) == {"available_ns", "connection_id", "era", "reason"})
        check(
            control["era"] in ("initial", "post")
            and control["reason"] in ("DISCONNECT", "CONNECTED")
        )
        cid = control["connection_id"]
        ignored = self.cutover_done and control["era"] == "initial"
        old_id = self.active_connection
        self.decoder.invalidate()
        self.packet = None
        if control["reason"] == "DISCONNECT":
            check(cid is None)
            if not ignored:
                if self.active_connection in self.connected_ids:
                    self.retired.add(self.active_connection)
                self.active_connection = None
        else:
            native.identifier(cid)
            check(cid not in self.retired and cid not in self.connected_ids)
            self.connected_ids.add(cid)
            check(cid not in self.known or cid == self.connections["reconnected"])
            self.known.add(cid)
            if ignored:
                self.retired.add(cid)
            else:
                self.active_connection = cid
        finished = l2.integer(self.now())
        check(started <= finished)
        self.last_finished = finished
        return dict(
            kind="transport_control",
            control=control,
            started_ns=started,
            finished_ns=finished,
            old_connection_id=old_id,
            active_connection_id=self.active_connection,
            ignored=ignored,
        )

    def wire(self, raw, *, received_ns, connection_id):
        check(connection_id in self.known)
        is_notice = transport.upgrade(raw)
        if connection_id == self.active_connection and not is_notice:
            check(connection_id in self.connected_ids)
            # The unchanged queued fast feature path; retain genuine completion.
            result = prior.base.Engine.wire(
                self, raw, received_ns=received_ns, connection_id=connection_id
            )
            check(result["processing_started_ns"] < self.cutover_ns or self.cutover_done)
            return result
        self.frame_count += 1
        check(self.frame_count <= LIMITS["maximum_rows"])
        started = l2.integer(self.now())
        check(self.last_finished <= started and self._source_received <= received_ns <= started)
        self._source_received = received_ns
        if connection_id == self.active_connection:
            self.decoder.invalidate()
            self.packet = None
            status = "UPGRADE_NOTICE"
        else:
            check(connection_id in self.retired or self.cutover_done)
            status = "DISCONNECTED_SKIP"
        read = l2.integer(self.now())
        finished = l2.integer(self.now())
        check(started <= read <= finished)
        self.last_finished = finished
        return dict(
            kind="wire",
            connection_id=connection_id,
            received_ns=received_ns,
            processing_started_ns=started,
            book_read_ns=read,
            completed_ns=finished,
            payload_base64=base64.b64encode(raw).decode(),
            receipt=dict(status=status, event_id=f"wire-{self.frame_count}"),
            feature_packet=None,
        )

    def decision(self, slot, scheduled_ns):
        # Same decision engine; READY may only use the active physical generation.
        result = prior.base.Engine.decision(self, slot, scheduled_ns)
        check(result["started_ns"] < self.cutover_ns or self.cutover_done)
        if result["status"] == "READY":
            check(self.packet["connection_id"] == self.active_connection)
        return result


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
    parser.add_argument("--source", required=True, type=Path)
    args = parser.parse_args(argv)
    capture(args.source)
    print("TRANSPORT_PHASE_CAPTURE_RETURNED; no outcomes inspected")


if __name__ == "__main__":
    main()

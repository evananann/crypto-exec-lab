"""Fresh session and scheduled-reconnect test with frozen polling phases."""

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
from research.marketdata import phase_stability as base

LIMITS, POLICIES, INTERVAL = base.LIMITS, base.POLICIES, base.INTERVAL
TOTAL_SLOTS, SEGMENTS = base.TOTAL_SLOTS, base.SEGMENTS
check, strict_equal = base.check, base.strict_equal
l2, native, shadow, short = base.l2, base.native, base.shadow, base.short
Journal, read_rows = base.Journal, base.read_rows
fetch_metadata, metadata_loop = base.fetch_metadata, base.metadata_loop
fingerprint = base.fingerprint
PLAN = dict(base.PLAN)
PLAN.update(
    kind="FROZEN_PHASE_FRESH_SESSION_RECONNECT_V1",
    development_result_sha256="25f2bc2f46d1dd21d6d671fc9a247f1fda9474d9cc444d81d08e590a77c1a433",
    reconnect_offset_ns=30000000000,
    reconnect_policy="One preannounced planned cutover at evaluation +30s, then one new public connection/snapshot. All worker caches invalidate before any attempt starting at/after cutover. Old queued connection frames are retained as disconnected skips. No phase recalibration, clock pause, skipped slot or outcome-driven reconnect retry.",
    screen="Descriptive only: complete sessions and conditional exact feature parity; calibrated pooled full-session READY beats both controls and wins versus unshifted in at least four sessions. Report a separate post-cutover screen with identical requirements on the full 30s post-half, including every outage slot. No independence, significance or production promotion.",
    stopping_rule="Six new sixty-second sessions once, one planned reconnect each. Retain every failure and missing decision; no retries, extension, post-cutover rephasing or denominator exclusion.",
)
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/phase_reconnect_v1"


class Engine(base.Engine):
    def __init__(self, metadata, envelope, connections, cutover_ns, *, now=time.monotonic_ns):
        super().__init__(metadata, envelope, now=now)
        check(set(connections) == {"initial", "reconnected"})
        for identity in connections.values():
            native.identifier(identity)
        check(connections["initial"] != connections["reconnected"])
        self.connections = dict(connections)
        self.cutover_ns = l2.integer(cutover_ns)
        self.cutover_done = False
        self.active_connection = connections["initial"]

    def cutover(self):
        started = l2.integer(self.now())
        check(
            not self.cutover_done and self.last_finished <= started and started >= self.cutover_ns
        )
        old = self.packet
        self.decoder.invalidate()
        self.packet = None
        self.cutover_done = True
        self.active_connection = self.connections["reconnected"]
        finished = l2.integer(self.now())
        check(started <= finished)
        self.last_finished = finished
        return dict(
            kind="scheduled_cutover",
            scheduled_ns=self.cutover_ns,
            started_ns=started,
            finished_ns=finished,
            retired_connection_id=self.connections["initial"],
            active_connection_id=self.active_connection,
            invalidated_event_id=None if old is None else old["event_id"],
            invalidated_received_ns=None if old is None else old["received_ns"],
        )

    def wire(self, raw, *, received_ns, connection_id):
        check(connection_id in self.connections.values())
        if connection_id == self.active_connection:
            e = super().wire(raw, received_ns=received_ns, connection_id=connection_id)
            check(e["processing_started_ns"] < self.cutover_ns or self.cutover_done)
            return e
        check(self.cutover_done and connection_id == self.connections["initial"])
        # Keep raw retired frames and their global wire identities; they cannot
        # resurrect the old book or overwrite a newer cached feature.
        self.frame_count += 1
        check(self.frame_count <= LIMITS["maximum_rows"])
        started = l2.integer(self.now())
        received_ns = l2.integer(received_ns)
        check(type(raw) is bytes and 0 < len(raw) <= LIMITS["maximum_frame_bytes"])
        check(
            self.last_finished <= started
            and self._source_received <= received_ns <= started
            and started >= self.cutover_ns
        )
        self._source_received = received_ns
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
            receipt=dict(
                status="DISCONNECTED_SKIP",
                reason="RETIRED_CONNECTION_GATE",
                event_id=f"wire-{self.frame_count}",
            ),
            feature_packet=None,
        )

    def renew(self, metadata, available_ns, metadata_id):
        e = super().renew(metadata, available_ns, metadata_id)
        check(e["processing_started_ns"] < self.cutover_ns or self.cutover_done)
        return e

    def decision(self, slot, scheduled_ns):
        e = super().decision(slot, scheduled_ns)
        check(e["started_ns"] < self.cutover_ns or self.cutover_done)
        if e["status"] == "READY" and e["started_ns"] >= self.cutover_ns:
            check(self.packet["connection_id"] == self.connections["reconnected"])
        return e


def prepare(engine, journal):
    # The first timestamp is the real beginning of the single-threaded attempt,
    # before checking the preannounced boundary. No state can arrive meanwhile.
    # Reserve that first observation for the unchanged engine; completion still
    # uses the live clock and includes all checks/work. This avoids a race where
    # another clock read crosses the boundary after the guard but before start.
    started = time.monotonic_ns()
    if started >= engine.cutover_ns and not engine.cutover_done:
        engine.now = time.monotonic_ns
        journal.write(dict(kind="cutover", event=engine.cutover()))
        started = time.monotonic_ns()
    pending = [started]
    engine.now = lambda: pending.pop() if pending else time.monotonic_ns()


def worker(root, metadata, envelope, connections, inbox, ready):
    root = Path(root)
    journal = Journal(root / "worker.jsonl.gz")
    slot, anchor, count, event_count = 0, None, 0, 0
    outcome, failure = "COMPLETED", None
    impl = time.get_clock_info("monotonic").implementation
    try:
        ready.put(dict(clock_implementation=impl), timeout=1)
        start = inbox.get(timeout=8)
        check(start[0] == "start" and len(start) == 3)
        anchor = l2.integer(start[1])
        engine = Engine(metadata, envelope, connections, l2.integer(start[2]))
        closed = False
        while slot < TOTAL_SLOTS or not closed:
            now = time.monotonic_ns()
            check(now <= anchor + TOTAL_SLOTS * INTERVAL + 2500000000)
            while slot < TOTAL_SLOTS and now >= anchor + (slot + 1) * INTERVAL:
                prepare(engine, journal)
                event = engine.decision(slot % LIMITS["slots"], anchor + (slot + 1) * INTERVAL)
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
                    max(0.000001, (anchor + (slot + 1) * INTERVAL - time.monotonic_ns()) / 1e9),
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
                    and item[0] in ("wire", "metadata")
                    and item[1] == event_count + 1
                )
                event_count += 1
                prepare(engine, journal)
                if item[0] == "wire":
                    count += 1
                    check(item[2] == count)
                    e = engine.wire(item[4], received_ns=item[3], connection_id=item[5])
                    journal.write(
                        dict(kind="processed", dispatch_id=event_count, frame_id=count, event=e)
                    )
                    check(e["receipt"]["status"] != "REJECTED")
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
                        event=shadow.unobserved(i % LIMITS["slots"], anchor + (i + 1) * INTERVAL),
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


def schedule(calibration, frozen_at, leg):
    result = short.schedule(calibration, frozen_at, leg)
    result["source_deadline_ns"] = (
        result["window_start_ns"] + PLAN["evaluation_ns"] + LIMITS["maximum_lateness_ns"]
    )
    return result


def methods():
    root = Path(__file__).resolve().parents[2]
    audit = Path(__file__).with_name("phase_reconnect_audit.py")
    return {
        **base.methods(),
        str(audit.relative_to(root)): sha256(audit.read_bytes()).hexdigest(),
        str(Path(__file__).relative_to(root)): sha256(Path(__file__).read_bytes()).hexdigest(),
    }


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
            args=(str(root / p), metadata, envelope, connections, queues[p], ready[p]),
        )
        for p in POLICIES
    }
    raw, dispatched, refreshes = [
        Journal(root / name) for name in ("raw.jsonl.gz", "dispatch.jsonl.gz", "metadata.jsonl.gz")
    ]
    lifecycle = Journal(root / "lifecycle.jsonl.gz")
    active_connection = connections["initial"]
    reconnect_attempted = False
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
        order = PLAN["launch_orders"][(event_count - 1) % 6]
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
            calibration = short.calibrate(frames, metadata, envelope, cutoff)
            frozen = schedule(calibration, time.monotonic_ns(), leg)
            (root / "calibration.json").write_bytes(
                native.encoded(dict(calibration=calibration, schedule=frozen))
            )
            reconnect_at = frozen["window_start_ns"] + PLAN["reconnect_offset_ns"]
            for p in POLICIES:
                queues[p].put(("start", frozen["anchors_ns"][p], reconnect_at), timeout=1)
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
                        ws.settimeout(0.002)
                        active_connection = connections["reconnected"]
                        event["status"] = "COMPLETED"
                    except Exception as error:
                        event["error_class"] = type(error).__name__
                        raise
                    finally:
                        lifecycle.write(event)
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
        from research.marketdata.phase_reconnect_audit import inspect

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
            "BLOCKED_PHASE_RECONNECT: original session, cutover, snapshot recovery or fixed timing gates did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Fixed-phase sixty-second observations with audited metadata renewal."""

import argparse
import base64
from collections import Counter
from hashlib import sha256
import gzip
import json
import multiprocessing as mp
from pathlib import Path
from queue import Empty, Full, Queue
import sys
import threading
import time
from urllib.request import Request, urlopen
from uuid import uuid4
import zlib

from research.clock_telemetry import ClockTelemetry
from research.marketdata import l2, phase_polling as short

paired, native, shadow = short.paired, short.native, short.shadow
LIMITS, POLICIES, INTERVAL = short.LIMITS, short.POLICIES, short.INTERVAL
SEGMENTS = 6
TOTAL_SLOTS = SEGMENTS * LIMITS["slots"]
MAX_ROWS, MAX_EXPANDED_BYTES = 3000, 16000000
PLAN = dict(short.PLAN)
PLAN.update(
    kind="FROZEN_PHASE_SIXTY_SECOND_STABILITY_V1",
    development_result_sha256="3a876f7c12520a0945b90fad7e2f7e5776337e5e291f424f6c9c4a6f26b616d3",
    segments=SEGMENTS,
    slots_per_segment=LIMITS["slots"],
    total_slots=TOTAL_SLOTS,
    evaluation_ns=TOTAL_SLOTS * INTERVAL,
    metadata_refresh_interval_ns=20000000000,
    metadata_age_limit_ns=shadow.source.MAX_METADATA_AGE_NS,
    metadata_requests=3,
    maximum_rows=MAX_ROWS,
    maximum_expanded_journal_bytes=MAX_EXPANDED_BYTES,
    compression="All workers/source journals use bounded gzip level 1; identical instrumentation for every policy.",
    calibration=short.PLAN["calibration"]
    + " Freeze once for the entire sixty-second leg; no segment recalibration.",
    fairness="Three independent continuous workers, shared stream and 1200 common 50ms buckets over sixty seconds. Same frozen controls, launch/dispatch rotation and dithers. Different polling timestamps within buckets, not identical-time economic opportunities.",
    screen="Descriptive persistence only: complete/equivalent runs; calibrated pooled READY exceeds both controls in every one of six ten-second segments, and exceeds unshifted in at least four full legs. Report first/last contrasts and every miss separately; no significance or production selection.",
    drift_diagnostic="Per-segment circular receipt-phase medoid relative to the frozen warm-up medoid; signed shortest displacement in [-25ms,25ms), and absolute residual quantiles. This retrospective diagnosis never updates schedules. Exceeding the fixed 10ms headroom is flagged, not used for selection or a causal availability guarantee.",
    metadata_policy="GET every twenty seconds in a separate thread; unchanged-term validation before renewal; original 30s age bound preserved. No book, quote timestamp, feature or phase refresh. All GET attempts retained, including unused terminal results. Changed terms or needed failed refresh fail closed.",
    stopping_rule="Six sixty-second legs once, retain all failures; no retries or outcome-driven extension/recalibration.",
)
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/phase_stability_v1"
check, strict_equal = short.check, short.strict_equal


class Journal:
    def __init__(self, path):
        self.raw = Path(path).open("xb")
        self.stream = gzip.GzipFile(
            filename="", fileobj=self.raw, mode="wb", compresslevel=1, mtime=0
        )
        self.rows = self.size = 0

    def write(self, row):
        body = native.encoded(row) + b"\n"
        self.rows += 1
        self.size += len(body)
        check(
            self.rows <= MAX_ROWS
            and self.size <= MAX_EXPANDED_BYTES
            and len(body) <= l2.MAX_LINE_BYTES
        )
        self.stream.write(body)
        self.stream.flush()

    def close(self):
        self.stream.close()
        self.raw.close()


def read_rows(path):
    rows = []
    size = 0
    with gzip.open(path, "rb") as stream:
        while True:
            raw = stream.readline(l2.MAX_LINE_BYTES + 1)
            if not raw:
                break
            size += len(raw)
            check(
                len(rows) < MAX_ROWS
                and size <= MAX_EXPANDED_BYTES
                and len(raw) <= l2.MAX_LINE_BYTES
                and raw.endswith(b"\n")
            )
            rows.append(l2.decode(raw))
    return rows


def terms(summary):
    return {k: l2.decimal(summary[k], positive=True) for k in ("ctVal", "tickSz", "lotSz")}


class RenewableBooks(native.OKXBooks):
    """Unchanged validated terms only; renewal cannot refresh any market state."""

    def renew(self, metadata, available_ns, applied_ns):
        parsed = native.metadata(metadata)
        available_ns, applied_ns = l2.integer(available_ns), l2.integer(applied_ns)
        check(self._metadata_available <= available_ns <= applied_ns)
        check(
            self._metadata_age == PLAN["metadata_age_limit_ns"]
            and terms(parsed) == terms(self._metadata)
        )
        self._metadata = parsed
        self._metadata_available = available_ns


class Engine(paired.QueuedEngine):
    def __init__(self, metadata, envelope, *, now=time.monotonic_ns):
        super().__init__(metadata, envelope, "candidate", now=now)
        self.decoder = RenewableBooks(
            metadata,
            metadata_available_ns=envelope["available_ns"],
            max_metadata_age_ns=PLAN["metadata_age_limit_ns"],
            clock_id=envelope["clock_id"],
        )

    def renew(self, metadata, available_ns, metadata_id):
        started = l2.integer(self.now())
        check(self.last_finished <= started and type(metadata_id) is int and metadata_id > 0)
        before = self.decoder.metadata_summary()
        packet = self.packet
        try:
            self.decoder.renew(metadata, available_ns, started)
        except Exception:
            self.decoder.invalidate()
            self.packet = None
            raise
        finished = l2.integer(self.now())
        check(started <= finished and self.packet is packet)
        self.last_finished = finished
        return dict(
            kind="metadata_refresh",
            metadata_id=metadata_id,
            available_ns=available_ns,
            processing_started_ns=started,
            completed_ns=finished,
            before=before,
            after=self.decoder.metadata_summary(),
            cached_event_id=None if packet is None else packet["event_id"],
            cached_received_ns=None if packet is None else packet["received_ns"],
        )


def worker(root, metadata, envelope, inbox, ready):
    root = Path(root)
    journal = Journal(root / "worker.jsonl.gz")
    engine = Engine(metadata, envelope)
    slot, anchor, count, event_count = 0, None, 0, 0
    outcome, failure = "COMPLETED", None
    impl = time.get_clock_info("monotonic").implementation
    try:
        ready.put(dict(clock_implementation=impl), timeout=1)
        start = inbox.get(timeout=8)
        check(start[0] == "start" and len(start) == 2)
        anchor = l2.integer(start[1])
        closed = False
        while slot < TOTAL_SLOTS or not closed:
            now = time.monotonic_ns()
            check(now <= anchor + TOTAL_SLOTS * INTERVAL + 2500000000)
            while slot < TOTAL_SLOTS and now >= anchor + (slot + 1) * INTERVAL:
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
                    len(item) == 5
                    and item[0] in ("wire", "metadata")
                    and item[1] == event_count + 1
                )
                event_count += 1
                if item[0] == "wire":
                    count += 1
                    check(item[2] == count)
                    e = engine.wire(
                        item[4], received_ns=item[3], connection_id=envelope["clock_id"]
                    )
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


def fetch_metadata():
    started = time.monotonic_ns()
    request = Request(LIMITS["metadata_url"], headers=LIMITS["metadata_headers"])
    with urlopen(request, timeout=5) as response:
        check(response.status == 200)
        body = response.read(1000001)
    received = time.monotonic_ns()
    check(len(body) <= 1000000)
    native.metadata(l2.decode(body))
    return dict(
        request_started_ns=started,
        response_received_ns=received,
        available_ns=time.monotonic_ns(),
        payload_base64=base64.b64encode(body).decode(),
        status="OK",
        error_class=None,
    )


def metadata_loop(initial_available, stop, results):
    for i in range(1, PLAN["metadata_requests"] + 1):
        due = initial_available + i * PLAN["metadata_refresh_interval_ns"]
        if stop.wait(max(0, (due - time.monotonic_ns()) / 1e9)):
            return
        try:
            event = fetch_metadata()
        except Exception as error:
            event = dict(
                status="FAILED", error_class=type(error).__name__, available_ns=time.monotonic_ns()
            )
        results.put(dict(metadata_id=i, scheduled_ns=due, **event), timeout=1)
        if event["status"] != "OK":
            return


def methods():
    base = Path(__file__).resolve().parents[2]
    return {
        **short.methods(),
        str(Path(__file__).relative_to(base)): sha256(Path(__file__).read_bytes()).hexdigest(),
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
    ctx = mp.get_context("spawn")
    queues = {p: ctx.Queue(maxsize=PLAN["queue_capacity_frames"]) for p in POLICIES}
    ready = {p: ctx.Queue(maxsize=1) for p in POLICIES}
    for p in POLICIES:
        (root / p).mkdir()
    workers = {
        p: ctx.Process(target=worker, args=(str(root / p), metadata, envelope, queues[p], ready[p]))
        for p in POLICIES
    }
    raw, dispatched, refreshes = [
        Journal(root / name) for name in ("raw.jsonl.gz", "dispatch.jsonl.gz", "metadata.jsonl.gz")
    ]
    stop, results = threading.Event(), Queue(maxsize=4)
    thread = threading.Thread(
        target=metadata_loop, args=(envelope["available_ns"], stop, results), daemon=True
    )
    ws, frozen, warmup_start, cutoff = None, None, None, None
    started, clocks, frames = [], {}, []
    outcome, failure, event_count = "COMPLETED", None, 0

    def fanout(kind, source_id, source_time, payload):
        nonlocal event_count
        event_count += 1
        order = PLAN["launch_orders"][(event_count - 1) % 6]
        times, accepted = {}, []
        try:
            for p in order:
                times[p] = time.monotonic_ns()
                queues[p].put((kind, event_count, source_id, source_time, payload), timeout=0.1)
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
            for p in POLICIES:
                queues[p].put(("start", frozen["anchors_ns"][p]), timeout=1)
            for f in frames:
                fanout(
                    "wire", f["frame_id"], f["received_ns"], base64.b64decode(f["payload_base64"])
                )
            thread.start()
            while time.monotonic_ns() < frozen["source_deadline_ns"]:
                check(all(workers[p].is_alive() for p in POLICIES))
                drain(True)
                f = receive()
                if f is not None:
                    fanout(
                        "wire",
                        f["frame_id"],
                        f["received_ns"],
                        base64.b64decode(f["payload_base64"]),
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
        for j in (raw, dispatched, refreshes):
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


def fingerprint(root):
    check(root.is_dir() and not root.is_symlink())
    paths = list(root.rglob("*"))
    check(len(paths) <= 170 and all(not p.is_symlink() for p in paths))
    files = sorted(p for p in paths if p.is_file())
    check(sum(p.stat().st_size for p in files) <= 260000000)
    return {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in files}


def displacement(phase, reference):
    return (phase - reference + INTERVAL // 2) % INTERVAL - INTERVAL // 2


def phase_diagnostics(frames, processed, window, calibration):
    result = []
    for segment in range(SEGMENTS):
        lo = window + segment * LIMITS["slots"] * INTERVAL
        hi = lo + LIMITS["slots"] * INTERVAL
        samples = [
            f["received_ns"] % INTERVAL
            for f in frames
            if lo <= f["received_ns"] < hi
            and processed.get(f["frame_id"], {}).get("receipt", {}).get("status") == "APPLIED"
        ]
        medoid = short.phase_medoid(samples) if samples else None
        shift = (
            None if medoid is None else displacement(medoid, calibration["receipt_phase_medoid_ns"])
        )
        result.append(
            dict(
                segment=segment,
                admitted_receipts=len(samples),
                receipt_phase_medoid_ns=medoid,
                medoid_shift_ns=shift,
                residual_abs_ns=shadow.distribution(
                    [abs(displacement(p, calibration["receipt_phase_medoid_ns"])) for p in samples]
                ),
                medoid_exceeds_headroom=None
                if shift is None
                else abs(shift) > PLAN["feature_headroom_ns"],
            )
        )
    return result


def empty_leg(leg, outcome):
    return dict(
        leg=leg,
        outcome=outcome,
        status_counts={p: dict(NOT_OBSERVED=TOTAL_SLOTS) for p in POLICIES},
        segment_counts=[
            {p: dict(NOT_OBSERVED=LIMITS["slots"]) for p in POLICIES} for _ in range(SEGMENTS)
        ],
        bucket_statuses={p: ["NOT_OBSERVED"] * TOTAL_SLOTS for p in POLICIES},
        matched_computed_frames=0,
        exact_feature_matches=0,
        phase_diagnostics=[],
        metadata_attempts=0,
        metadata_used=0,
        clock_diagnostics=dict(samples=0, ntp_available_samples=0),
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
    check(
        len(clocks) == 2
        and [c["phase"] for c in clocks] == ["before_session", "after_session"]
        and clocks[0]["monotonic_ns"] <= warmup <= clocks[-1]["monotonic_ns"]
    )
    if state["outcome"] == "COMPLETED":
        check(clocks[-1]["monotonic_ns"] >= times["source_deadline_ns"])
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
        clock_diagnostics=dict(
            samples=2, ntp_available_samples=sum(c["ntp"]["available"] is True for c in clocks)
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
            capture(args.source)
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
            "BLOCKED_PHASE_STABILITY: frozen phase, metadata renewal, continuous clocks or original timing gates did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

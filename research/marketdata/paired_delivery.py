"""Paired public-feed delivery with independent workers and a fixed calendar."""

import argparse
import base64
from collections import Counter
from hashlib import sha256
import json
import multiprocessing as mp
from pathlib import Path
from queue import Empty, Full
import sys
import time
from urllib.request import Request, urlopen
from uuid import uuid4

from research.clock_telemetry import ClockTelemetry
from research.marketdata import l2, l2_features, l2_features_fast, okx_books as native
from research.marketdata import okx_shadow as shadow

LIMITS = shadow.PLAN
VARIANTS = ("reference", "candidate")
PLAN = dict(
    kind="PAIRED_END_TO_END_L2_DELIVERY_V1",
    observer_limits=LIMITS,
    legs=2,
    worker_launch_orders=[["reference", "candidate"], ["candidate", "reference"]],
    queue_capacity_frames=32,
    common_source="One public connection per leg; same library receipt and payload for both workers.",
    maximum_source_frames=1000,
    join_timeout_seconds=3,
    clock_scope="Linux same-host CLOCK_MONOTONIC only; no absolute UTC accuracy claim.",
    orders_enabled=False,
)
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/paired_feature_delivery_v1"

check = shadow.check


class QueuedEngine(shadow.Engine):
    """Reference observer semantics with explicit queue admission.

    The wire body is retained from the frozen observer with two changes: select
    the feature function by variant, and permit ordered source receipts to predate
    prior worker decisions. Processing starts must still follow prior completion.
    Thus queue waiting remains part of feature age rather than being re-stamped.
    """

    def __init__(self, metadata, envelope, variant, *, now=time.monotonic_ns):
        check(variant in VARIANTS)
        super().__init__(metadata, envelope, now=now)
        self.compute = l2_features.compute if variant == "reference" else l2_features_fast.compute
        self._source_received = envelope["available_ns"]

    def wire(self, raw, *, received_ns, connection_id):
        self.frame_count += 1
        check(self.frame_count <= LIMITS["maximum_rows"])
        started = l2.integer(self.now())
        l2.integer(received_ns)
        native.identifier(connection_id)
        check(type(raw) is bytes and 0 < len(raw) <= LIMITS["maximum_frame_bytes"])
        check(self.last_finished <= started and self._source_received <= received_ns <= started)
        self._source_received = received_ns
        try:
            payload = l2.decode(raw)
        except (ValueError, TypeError, UnicodeError, RecursionError):
            payload = None
        packet = None
        if (
            type(payload) is dict
            and payload.get("event") == "subscribe"
            and set(payload) <= {"event", "arg", "connId"}
            and payload.get("arg") == {"channel": "books", "instId": LIMITS["instrument"]}
        ):
            receipt = dict(status="SUBSCRIBED")
        else:
            receipt = self.decoder.apply(
                raw,
                event_id=f"wire-{self.frame_count}",
                connection_id=connection_id,
                received_ns=received_ns,
                available_ns=started,
            )
        read = l2.integer(self.now())
        check(started <= read)
        if receipt["status"] == "APPLIED":
            view = self.decoder.view(cutoff_ns=read, max_age_ns=2**63 - 1)
            check(view is not None)
            values = self.compute(view)
            packet = dict(
                event_id=receipt["event_id"],
                received_ns=received_ns,
                processing_started_ns=started,
                connection_id=connection_id,
                normalized_sequence=view.sequence,
                values=values,
            )
        finished = l2.integer(self.now())
        check(read <= finished)
        if packet is not None:
            packet["completed_ns"] = finished
            self.packet = packet
        elif receipt["status"] == "REJECTED":
            self.packet = None
        self.last_finished = finished
        return dict(
            kind="wire",
            connection_id=connection_id,
            received_ns=received_ns,
            processing_started_ns=started,
            book_read_ns=read,
            completed_ns=finished,
            payload_base64=base64.b64encode(raw).decode(),
            receipt=receipt,
            feature_packet=packet,
        )


class Journal:
    def __init__(self, path):
        self.file = Path(path).open("xb")
        self.rows = self.size = 0

    def write(self, row):
        raw = native.encoded(row) + b"\n"
        self.rows += 1
        self.size += len(raw)
        check(self.rows <= LIMITS["maximum_rows"] and self.size <= LIMITS["maximum_journal_bytes"])
        self.file.write(raw)
        self.file.flush()

    def close(self):
        self.file.close()


def worker(root, variant, metadata, envelope, inbox, ready):
    root = Path(root)
    journal = Journal(root / f"{variant}.jsonl")
    engine = QueuedEngine(metadata, envelope, variant)
    slot, anchor, count = 0, None, 0
    outcome, failure = "COMPLETED", None
    impl = time.get_clock_info("monotonic").implementation
    try:
        ready.put(dict(variant=variant, clock_implementation=impl), timeout=1)
        start = inbox.get(timeout=8)
        check(start[0] == "start" and len(start) == 2)
        anchor = l2.integer(start[1])
        closed = False
        while slot < LIMITS["slots"] or not closed:
            now = time.monotonic_ns()
            check(now <= anchor + LIMITS["slots"] * LIMITS["interval_ns"] + 2500000000)
            while slot < LIMITS["slots"] and now >= anchor + (slot + 1) * LIMITS["interval_ns"]:
                journal.write(engine.decision(slot, anchor + (slot + 1) * LIMITS["interval_ns"]))
                slot += 1
                now = time.monotonic_ns()
            if closed:
                break
            timeout = 0.002
            if slot < LIMITS["slots"]:
                timeout = min(
                    timeout,
                    max(
                        0.000001,
                        (anchor + (slot + 1) * LIMITS["interval_ns"] - time.monotonic_ns()) / 1e9,
                    ),
                )
            try:
                event = inbox.get(timeout=timeout)
            except Empty:
                continue
            if event[0] == "end":
                check(len(event) == 2 and event[1] is True)
                closed = True
                check(slot == LIMITS["slots"])
            else:
                check(event[0] == "wire" and len(event) == 4 and event[1] == count + 1)
                count += 1
                row = engine.wire(
                    event[3], received_ns=event[2], connection_id=envelope["clock_id"]
                )
                journal.write(dict(kind="processed", frame_id=count, event=row))
                check(row["receipt"]["status"] != "REJECTED")
    except Exception as error:
        outcome, failure = "RETAINED_FAILURE", type(error).__name__
    finally:
        if anchor is not None:
            for i in range(slot, LIMITS["slots"]):
                journal.write(shadow.unobserved(i, anchor + (i + 1) * LIMITS["interval_ns"]))
        journal.close()
        (root / f"{variant}-status.json").write_bytes(
            shadow.source.encoded(
                dict(
                    variant=variant,
                    outcome=outcome,
                    failure_class=failure,
                    anchor_ns=anchor,
                    processed_frames=count,
                    clock_implementation=impl,
                )
            )
        )


def capture_leg(root, order):
    from websocket import create_connection, WebSocketTimeoutException

    root.mkdir()
    try:
        req = Request(LIMITS["metadata_url"], headers=LIMITS["metadata_headers"])
        with urlopen(req, timeout=5) as response:
            check(response.status == 200)
            body = response.read(1000001)
        check(len(body) <= 1000000)
        (root / "metadata-response.json").write_bytes(body)
        metadata = l2.decode(body)
        native.metadata(metadata)
    except Exception as error:
        (root / "preflight.json").write_bytes(
            shadow.source.encoded(dict(status="FAILED", error_class=type(error).__name__))
        )
        return
    (root / "preflight.json").write_bytes(
        shadow.source.encoded(dict(status="OK", error_class=None))
    )
    envelope = dict(clock_id=uuid4().hex, available_ns=time.monotonic_ns())
    (root / "metadata-envelope.json").write_bytes(shadow.source.encoded(envelope))
    context = mp.get_context("spawn")
    queues = {v: context.Queue(maxsize=PLAN["queue_capacity_frames"]) for v in VARIANTS}
    ready = context.Queue(maxsize=2)
    workers = {
        v: context.Process(target=worker, args=(str(root), v, metadata, envelope, queues[v], ready))
        for v in VARIANTS
    }
    ws, anchor, count = None, None, 0
    outcome, failure, started = "COMPLETED", None, []
    clocks = []
    raw = Journal(root / "raw.jsonl")
    dispatched = Journal(root / "dispatch.jsonl")
    try:
        check(sys.platform == "linux")
        for variant in order:
            workers[variant].start()
            started.append(variant)
        clocks = [ready.get(timeout=8) for _ in VARIANTS]
        impl = time.get_clock_info("monotonic").implementation
        check(
            {r["variant"] for r in clocks} == set(VARIANTS)
            and all(r["clock_implementation"] == impl for r in clocks)
        )
        anchor = time.monotonic_ns()
        for variant in VARIANTS:
            queues[variant].put(("start", anchor), timeout=1)
        with ClockTelemetry(root / "clock.jsonl"):
            ws = create_connection(LIMITS["endpoint"], timeout=3)
            ws.send(json.dumps(shadow.source.PROFILE["feeds"][0]["subscribe"][0]))
            ws.settimeout(0.002)
            end = anchor + LIMITS["slots"] * LIMITS["interval_ns"]
            while time.monotonic_ns() < end:
                check(all(workers[v].is_alive() for v in VARIANTS))
                try:
                    payload = ws.recv()
                except WebSocketTimeoutException:
                    continue
                received = time.monotonic_ns()
                check(type(payload) in (str, bytes) and len(payload) > 0)
                payload = payload.encode() if type(payload) is str else payload
                check(
                    len(payload) <= LIMITS["maximum_frame_bytes"]
                    and count < PLAN["maximum_source_frames"]
                )
                count += 1
                raw.write(
                    dict(
                        frame_id=count,
                        received_ns=received,
                        payload_base64=base64.b64encode(payload).decode(),
                    )
                )
                dispatch_order = list(VARIANTS if count % 2 else reversed(VARIANTS))
                dispatch, accepted = {}, []
                try:
                    for variant in dispatch_order:
                        dispatch[variant] = time.monotonic_ns()
                        queues[variant].put(("wire", count, received, payload), timeout=0.1)
                        accepted.append(variant)
                finally:
                    dispatched.write(
                        dict(
                            frame_id=count,
                            dispatch_order=dispatch_order,
                            dispatch_started_ns=dispatch,
                            accepted=accepted,
                        )
                    )
    except Exception as error:
        outcome, failure = "RETAINED_FAILURE", type(error).__name__
    finally:
        if ws is not None:
            try:
                ws.close(timeout=0.2)
            except Exception:
                outcome, failure = "RETAINED_FAILURE", "ShutdownFailure"
        for variant in started:
            try:
                queues[variant].put(("end", outcome == "COMPLETED"), timeout=1)
            except Full:
                outcome, failure = "RETAINED_FAILURE", "QueueCloseFailure"
        for variant in started:
            workers[variant].join(timeout=PLAN["join_timeout_seconds"])
            if workers[variant].is_alive():
                workers[variant].terminate()
                workers[variant].join(timeout=1)
                outcome, failure = "RETAINED_FAILURE", "WorkerStopFailure"
        raw.close()
        dispatched.close()
        for queue in [*queues.values(), ready]:
            queue.cancel_join_thread()
            queue.close()
    (root / "status.json").write_bytes(
        shadow.source.encoded(
            dict(
                outcome=outcome,
                failure_class=failure,
                anchor_ns=anchor,
                raw_frames=count,
                worker_launch_order=order,
                ready_clocks=clocks,
                parent_clock_implementation=time.get_clock_info("monotonic").implementation,
            )
        )
    )


def methods():
    base = Path(__file__).resolve().parents[2]
    return {
        **shadow.source.methods(),
        **{
            str(p.relative_to(base)): sha256(p.read_bytes()).hexdigest()
            for p in (
                Path(__file__),
                Path(shadow.__file__),
                Path(l2_features.__file__),
                Path(l2_features_fast.__file__),
            )
        },
    }


def capture(root):
    root = Path(root)
    check(not root.exists())
    root.mkdir(parents=True)
    (root / "plan.json").write_bytes(shadow.source.encoded(PLAN))
    (root / "methods.json").write_bytes(shadow.source.encoded(methods()))
    for i, order in enumerate(PLAN["worker_launch_orders"]):
        capture_leg(root / f"leg-{i:02d}", order)


def read_rows(path):
    rows = []
    with Path(path).open("rb") as stream:
        for i in range(LIMITS["maximum_rows"] + 1):
            raw = stream.readline(l2.MAX_LINE_BYTES + 1)
            if not raw:
                break
            check(i < LIMITS["maximum_rows"] and len(raw) <= l2.MAX_LINE_BYTES)
            rows.append(l2.decode(raw))
    return rows


def strict_equal(left, right):
    check(native.encoded(left) == native.encoded(right))


def summarize(leg, statuses, frames, outputs, timings, state):
    cells = Counter()
    for a, b in zip(statuses["reference"], statuses["candidate"], strict=True):
        cells[
            "both_ready"
            if a["status"] == "READY" and b["status"] == "READY"
            else "reference_only"
            if a["status"] == "READY"
            else "candidate_only"
            if b["status"] == "READY"
            else "neither_ready"
        ] += 1
    common = set(outputs["reference"]) & set(outputs["candidate"])
    equal = sum(outputs["reference"][i] == outputs["candidate"][i] for i in common)
    return dict(
        leg=leg,
        outcome=state,
        declared_opportunities=LIMITS["slots"],
        status_counts={
            v: dict(sorted(Counter(r["status"] for r in statuses[v]).items())) for v in VARIANTS
        },
        paired_ready_counts={
            k: cells[k] for k in ["both_ready", "reference_only", "candidate_only", "neither_ready"]
        },
        common_source_frames=len(frames),
        matched_computed_frames=len(common),
        exact_feature_matches=equal,
        feature_parity_passed=equal == len(common),
        unmatched_computed_frames={v: len(set(outputs[v]) - common) for v in VARIANTS},
        receive_to_feature_complete_ns={v: shadow.distribution(timings[v]) for v in VARIANTS},
    )


def inspect_leg(root, index):
    names = {p.name for p in root.iterdir()}
    pre = l2.decode((root / "preflight.json").read_bytes())
    if pre["status"] == "FAILED":
        check(names <= {"preflight.json", "metadata-response.json"})
        statuses = {
            v: [dict(status="NOT_OBSERVED") for _ in range(LIMITS["slots"])] for v in VARIANTS
        }
        return summarize(
            index,
            statuses,
            [],
            {v: {} for v in VARIANTS},
            {v: [] for v in VARIANTS},
            "PREFLIGHT_FAILED",
        )
    strict_equal(pre, dict(status="OK", error_class=None))
    allowed = {
        "preflight.json",
        "metadata-response.json",
        "metadata-envelope.json",
        "raw.jsonl",
        "dispatch.jsonl",
        "status.json",
        "clock.jsonl",
        *[f"{v}{suffix}" for v in VARIANTS for suffix in [".jsonl", "-status.json"]],
    }
    check(names == allowed)
    meta = l2.decode((root / "metadata-response.json").read_bytes())
    env = l2.decode((root / "metadata-envelope.json").read_bytes())
    state = l2.decode((root / "status.json").read_bytes())
    anchor = l2.integer(state["anchor_ns"])
    check(env["available_ns"] <= anchor)
    strict_equal(state["worker_launch_order"], PLAN["worker_launch_orders"][index])
    check(state["outcome"] in ("COMPLETED", "RETAINED_FAILURE"))
    check((state["failure_class"] is None) == (state["outcome"] == "COMPLETED"))
    clocks = state["ready_clocks"]
    check(len(clocks) == 2 and {r["variant"] for r in clocks} == set(VARIANTS))
    check(all(r["clock_implementation"] == state["parent_clock_implementation"] for r in clocks))
    frames = read_rows(root / "raw.jsonl")
    dispatch = read_rows(root / "dispatch.jsonl")
    check(
        type(state["raw_frames"]) is int
        and state["raw_frames"] == len(frames) <= PLAN["maximum_source_frames"]
    )
    check(len(dispatch) == len(frames))
    previous = env["available_ns"]
    for i, (row, sent) in enumerate(zip(frames, dispatch, strict=True), 1):
        check(type(row["frame_id"]) is int and row["frame_id"] == i and sent["frame_id"] == i)
        receive = l2.integer(row["received_ns"])
        check(previous <= receive)
        previous = receive
        payload = base64.b64decode(row["payload_base64"], validate=True)
        check(0 < len(payload) <= LIMITS["maximum_frame_bytes"])
        order = list(VARIANTS if i % 2 else reversed(VARIANTS))
        strict_equal(sent["dispatch_order"], order)
        check(set(sent["dispatch_started_ns"]) <= set(VARIANTS))
        for stamp in sent["dispatch_started_ns"].values():
            check(l2.integer(stamp) >= receive)
        check(sent["accepted"] == order[: len(sent["accepted"])])
        if state["outcome"] == "COMPLETED":
            strict_equal(sent["accepted"], order)
    statuses, outputs, timings = (
        {v: [] for v in VARIANTS},
        {v: {} for v in VARIANTS},
        {v: [] for v in VARIANTS},
    )
    worker_outcomes = []
    for variant in VARIANTS:
        status = l2.decode((root / f"{variant}-status.json").read_bytes())
        check(status["variant"] == variant and status["anchor_ns"] == anchor)
        check(status["outcome"] in ("COMPLETED", "RETAINED_FAILURE"))
        check((status["failure_class"] is None) == (status["outcome"] == "COMPLETED"))
        check(status["clock_implementation"] == state["parent_clock_implementation"])
        worker_outcomes.append(status["outcome"])
        engine = QueuedEngine(meta, env, variant)
        count = 0
        unobserved_started = False
        for row in read_rows(root / f"{variant}.jsonl"):
            if row["kind"] == "processed":
                check(
                    not unobserved_started
                    and type(row["frame_id"]) is int
                    and row["frame_id"] == count + 1
                )
                count += 1
                check(count <= len(frames))
                original = frames[count - 1]
                sent = dispatch[count - 1]
                check(variant in sent["dispatch_started_ns"])
                event = row["event"]
                check(event["processing_started_ns"] >= sent["dispatch_started_ns"][variant])
                engine.now = iter(
                    event[k] for k in ["processing_started_ns", "book_read_ns", "completed_ns"]
                ).__next__
                expected = engine.wire(
                    base64.b64decode(original["payload_base64"], validate=True),
                    received_ns=original["received_ns"],
                    connection_id=env["clock_id"],
                )
                strict_equal(expected, event)
                if event["feature_packet"] is not None:
                    outputs[variant][count] = native.encoded(event["feature_packet"]["values"])
                    timings[variant].append(event["completed_ns"] - original["received_ns"])
            else:
                slot = len(statuses[variant])
                check(slot < LIMITS["slots"])
                scheduled = anchor + (slot + 1) * LIMITS["interval_ns"]
                if row["kind"] == "unobserved":
                    unobserved_started = True
                    check(status["outcome"] == "RETAINED_FAILURE")
                    strict_equal(row, shadow.unobserved(slot, scheduled))
                else:
                    check(row["kind"] == "decision" and not unobserved_started)
                    engine.now = iter(row[k] for k in ["started_ns", "finished_ns"]).__next__
                    strict_equal(row, engine.decision(slot, scheduled))
                statuses[variant].append(row)
        check(len(statuses[variant]) == LIMITS["slots"] and status["processed_frames"] == count)
        if status["outcome"] == "COMPLETED":
            check(count == len(frames))
    clock = read_rows(root / "clock.jsonl")
    check(len(clock) == 2 and [r["phase"] for r in clock] == ["before_session", "after_session"])
    check(clock[0]["monotonic_ns"] <= clock[1]["monotonic_ns"])
    outcome = (
        "COMPLETED"
        if state["outcome"] == "COMPLETED" and all(x == "COMPLETED" for x in worker_outcomes)
        else "RETAINED_FAILURE"
    )
    result = summarize(index, statuses, frames, outputs, timings, outcome)
    result["clock_diagnostics"] = dict(
        samples=2, ntp_available_samples=sum(r["ntp"]["available"] is True for r in clock)
    )
    return result


def fingerprint(root):
    check(root.is_dir() and not root.is_symlink())
    paths = list(root.rglob("*"))
    check(len(paths) <= 40 and all(not p.is_symlink() for p in paths))
    files = sorted(p for p in paths if p.is_file())
    check(sum(p.stat().st_size for p in files) <= 36000000)
    return {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in files}


def inspect(root):
    root = Path(root)
    before = fingerprint(root)
    check({p.name for p in root.iterdir()} == {"plan.json", "methods.json", "leg-00", "leg-01"})
    strict_equal(l2.decode((root / "plan.json").read_bytes()), PLAN)
    strict_equal(l2.decode((root / "methods.json").read_bytes()), methods())
    legs = [inspect_leg(root / f"leg-{i:02d}", i) for i in range(PLAN["legs"])]
    check(before == fingerprint(root))
    counts = {
        v: dict(sorted(sum((Counter(leg["status_counts"][v]) for leg in legs), Counter()).items()))
        for v in VARIANTS
    }
    pooled = sum((Counter(leg["paired_ready_counts"]) for leg in legs), Counter())
    cells = {
        k: pooled[k] for k in ("both_ready", "reference_only", "candidate_only", "neither_ready")
    }
    return dict(
        kind=PLAN["kind"],
        evidence_kind="supplied",
        source_files_sha256=before,
        legs=legs,
        declared_paired_opportunities=PLAN["legs"] * LIMITS["slots"],
        status_counts=counts,
        paired_ready_counts=cells,
        candidate_minus_reference_ready=cells.get("candidate_only", 0)
        - cells.get("reference_only", 0),
        matched_computed_frames=sum(leg["matched_computed_frames"] for leg in legs),
        exact_feature_matches=sum(leg["exact_feature_matches"] for leg in legs),
        clocks_qualified=False,
        unattended_host_qualified=False,
        independent_holdout=False,
        statistical_inference_performed=False,
        economic_outcomes_computed=0,
        account_actions=0,
        deployment_authorized=False,
        optimized_path_selected_for_production=False,
        scope="Two same-host worker processes share a public source and fixed calendar. Launch and dispatch order counterbalanced; CPU, OS and IPC contention remain. This is an inspected local engineering comparison, not isolated-production causality, exchange one-way latency, maker fills or alpha.",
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
            "BLOCKED_PAIRED_DELIVERY: source, worker, clock, fixed calendar or feature parity did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

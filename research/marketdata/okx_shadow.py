"""Finite public OKX feature-delivery probe. Every calendar slot; no orders."""

import argparse
import base64
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from uuid import uuid4

from research.clock_telemetry import ClockTelemetry
from research.marketdata import l2, l2_features, okx_books as native, okx_source as source

PLAN = dict(
    kind="OKX_L2_FEATURE_DELIVERY_ENGINEERING_V1",
    slots=200,
    interval_ns=50000000,
    maximum_lateness_ns=5000000,
    maximum_feature_age_ns=20000000,
    maximum_rows=1500,
    maximum_journal_bytes=8000000,
    maximum_frame_bytes=262144,
    endpoint=source.PROFILE["feeds"][0]["url"],
    metadata_url=source.OKX_INSTRUMENT_URL,
    metadata_headers={
        "Accept": "application/json",
        "User-Agent": "crypto-exec-lab/0.1 (public instrument research)",
    },
    instrument="BTC-USDT-SWAP",
    depths=[1, 5, 10],
    orders_enabled=False,
)
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/okx_feature_delivery_v1"
NAMES = {
    "plan.json",
    "metadata-response.json",
    "metadata-envelope.json",
    "journal.jsonl",
    "status.json",
    "clock.jsonl",
    "preflight.json",
}


def check(condition):
    if not condition:
        raise ValueError("OKX feature delivery did not verify")


def distribution(values):
    """Integer nanoseconds; nearest-rank quantiles, no interpolation."""
    values = sorted(values)
    result = dict(
        count=len(values), minimum=min(values, default=None), maximum=max(values, default=None)
    )
    for pct in (50, 95, 99):
        result[f"p{pct}"] = values[(len(values) * pct + 99) // 100 - 1] if values else None
    return result


class Engine:
    """Single-thread observer; computation completion precedes consumer selection.

    Receipt is callback/library receipt, not exchange transmit or NIC arrival.
    The reusable timing inputs are declarations; the capture driver records them.
    """

    def __init__(self, metadata, envelope, *, now=time.monotonic_ns):
        check(set(envelope) == {"clock_id", "available_ns"})
        self.clock_id = native.identifier(envelope["clock_id"])
        self.decoder = native.OKXBooks(
            metadata,
            metadata_available_ns=envelope["available_ns"],
            max_metadata_age_ns=source.MAX_METADATA_AGE_NS,
            clock_id=self.clock_id,
        )
        self.now = now
        self.packet = None
        self.last_finished = l2.integer(envelope["available_ns"])
        self.frame_count = 0

    def wire(self, raw, *, received_ns, connection_id):
        self.frame_count += 1
        check(self.frame_count <= PLAN["maximum_rows"])
        started = l2.integer(self.now())
        l2.integer(received_ns)
        native.identifier(connection_id)
        check(type(raw) is bytes and 0 < len(raw) <= PLAN["maximum_frame_bytes"])
        check(self.last_finished <= received_ns <= started)
        try:
            payload = l2.decode(raw)
        except (ValueError, TypeError, UnicodeError, RecursionError):
            payload = None
        packet = None
        if (
            type(payload) is dict
            and payload.get("event") == "subscribe"
            and set(payload) <= {"event", "arg", "connId"}
            and payload.get("arg") == {"channel": "books", "instId": PLAN["instrument"]}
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
            values = l2_features.compute(view)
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

    def decision(self, slot, scheduled_ns):
        check(type(slot) is int and 0 <= slot < PLAN["slots"])
        l2.integer(scheduled_ns)
        started = l2.integer(self.now())
        check(self.last_finished <= started and scheduled_ns <= started)
        packet = self.packet
        age = None if packet is None else started - packet["received_ns"]
        if started - scheduled_ns > PLAN["maximum_lateness_ns"]:
            status = "MISSED_SLOT"
        elif packet is None:
            status = "NO_VALID_FEATURE"
        elif packet["completed_ns"] >= started:
            status = "FEATURE_NOT_READY"
        elif age > PLAN["maximum_feature_age_ns"]:
            status = "STALE_FEATURE"
        elif any(v is None for v in packet["values"]["imbalance"].values()):
            status = "INSUFFICIENT_DEPTH"
        else:
            status = "READY"
        row = dict(
            kind="decision",
            slot=slot,
            scheduled_ns=scheduled_ns,
            started_ns=started,
            lateness_ns=started - scheduled_ns,
            status=status,
            candidate_event_id=None if packet is None else packet["event_id"],
            candidate_completed_ns=None if packet is None else packet["completed_ns"],
            candidate_received_ns=None if packet is None else packet["received_ns"],
            feature_age_ns=age,
            selected_feature_event_id=None,
            values=None,
            action="NO_ORDER",
        )
        if status == "READY":
            row.update(selected_feature_event_id=packet["event_id"], values=packet["values"])
        row["finished_ns"] = l2.integer(self.now())
        check(row["finished_ns"] >= started)
        row["feature_age_at_finish_ns"] = (
            None if packet is None else row["finished_ns"] - packet["received_ns"]
        )
        if row["finished_ns"] - scheduled_ns > PLAN["maximum_lateness_ns"]:
            row.update(status="MISSED_SLOT", selected_feature_event_id=None, values=None)
        elif (
            packet is not None and row["feature_age_at_finish_ns"] > PLAN["maximum_feature_age_ns"]
        ):
            row.update(status="STALE_FEATURE", selected_feature_event_id=None, values=None)
        self.last_finished = row["finished_ns"]
        return row


def unobserved(slot, scheduled):
    return dict(
        kind="unobserved",
        slot=slot,
        scheduled_ns=scheduled,
        status="NOT_OBSERVED",
        action="NO_ORDER",
    )


def capture(root):
    """One ten-second calendar, one connection, no retry or credentials."""
    from websocket import create_connection, WebSocketTimeoutException

    root = Path(root)
    check(not root.exists())
    root.mkdir(parents=True)
    (root / "plan.json").write_bytes(source.encoded(PLAN))
    try:
        request = Request(PLAN["metadata_url"], headers=PLAN["metadata_headers"])
        with urlopen(request, timeout=5) as response:
            check(response.status == 200)
            body = response.read(1000001)
        check(len(body) <= 1000000)
        (root / "metadata-response.json").write_bytes(body)
        metadata = l2.decode(body)
        native.metadata(metadata)
    except Exception as error:
        (root / "preflight.json").write_bytes(
            source.encoded(
                dict(
                    status="FAILED",
                    error_class=type(error).__name__,
                    http_status=error.code if isinstance(error, HTTPError) else None,
                )
            )
        )
        return
    (root / "preflight.json").write_bytes(
        source.encoded(dict(status="OK", error_class=None, http_status=200))
    )
    envelope = dict(clock_id=uuid4().hex, available_ns=time.monotonic_ns())
    (root / "metadata-envelope.json").write_bytes(source.encoded(envelope))
    engine = Engine(metadata, envelope, now=time.monotonic_ns)
    anchor = time.monotonic_ns()
    slot = rows = size = 0
    ws = None
    outcome, failure = "COMPLETED", None
    connection = uuid4().hex
    with (root / "journal.jsonl").open("xb") as journal, ClockTelemetry(root / "clock.jsonl"):

        def write(row):
            nonlocal rows, size
            raw = native.encoded(row) + b"\n"
            rows += 1
            size += len(raw)
            check(rows <= PLAN["maximum_rows"] and size <= PLAN["maximum_journal_bytes"])
            journal.write(raw)
            journal.flush()

        try:
            ws = create_connection(PLAN["endpoint"], timeout=3)
            ws.send(json.dumps(source.PROFILE["feeds"][0]["subscribe"][0]))
            ws.settimeout(0.002)
            end = anchor + PLAN["slots"] * PLAN["interval_ns"]
            while time.monotonic_ns() <= end or slot < PLAN["slots"]:
                now = time.monotonic_ns()
                while slot < PLAN["slots"] and now >= anchor + (slot + 1) * PLAN["interval_ns"]:
                    write(engine.decision(slot, anchor + (slot + 1) * PLAN["interval_ns"]))
                    slot += 1
                    now = time.monotonic_ns()
                if slot == PLAN["slots"]:
                    break
                try:
                    raw = ws.recv()
                except WebSocketTimeoutException:
                    continue
                received = time.monotonic_ns()
                check(type(raw) in (str, bytes) and len(raw) > 0)
                raw = raw.encode() if type(raw) is str else raw
                check(len(raw) <= PLAN["maximum_frame_bytes"])
                row = engine.wire(raw, received_ns=received, connection_id=connection)
                write(row)
                check(row["receipt"]["status"] != "REJECTED")
        except Exception as error:
            outcome, failure = "RETAINED_FAILURE", type(error).__name__
        finally:
            if ws is not None:
                try:
                    ws.close(timeout=0.2)
                except Exception:
                    outcome, failure = "RETAINED_FAILURE", "ShutdownFailure"
            for i in range(slot, PLAN["slots"]):
                write(unobserved(i, anchor + (i + 1) * PLAN["interval_ns"]))
    (root / "status.json").write_bytes(
        source.encoded(
            dict(
                anchor_ns=anchor,
                outcome=outcome,
                failure_class=failure,
                clock_id=envelope["clock_id"],
                connection_id=connection,
            )
        )
    )


def fingerprint(root):
    root = Path(root)
    check(
        root.is_dir()
        and not root.is_symlink()
        and {p.name for p in root.iterdir()} <= NAMES
        and {"plan.json", "preflight.json"} <= {p.name for p in root.iterdir()}
    )
    paths = sorted(root.iterdir())
    check(all(p.is_file() and not p.is_symlink() for p in paths))
    check(sum(p.stat().st_size for p in paths) <= PLAN["maximum_journal_bytes"] + 1200000)
    return {p.name: sha256(p.read_bytes()).hexdigest() for p in paths}


def inspect(root):
    root = Path(root)
    before = fingerprint(root)
    check((root / "plan.json").read_bytes() == source.encoded(PLAN))
    preflight = l2.decode((root / "preflight.json").read_bytes())
    check(set(preflight) == {"status", "error_class", "http_status"})
    if preflight["status"] == "FAILED":
        check(set(before) <= {"plan.json", "preflight.json", "metadata-response.json"})
        check(type(preflight["error_class"]) is str and 0 < len(preflight["error_class"]) <= 80)
        return dict(
            kind=PLAN["kind"],
            source_files_sha256=before,
            finding="METADATA_PREFLIGHT_FAILED",
            declared_slots=PLAN["slots"],
            scheduled_opportunities=0,
            unstarted_slots=PLAN["slots"],
            local_feature_delivery_observed=False,
            clocks_qualified=False,
            deployment_authorized=False,
            account_actions=0,
        )
    check(
        native.encoded(preflight)
        == native.encoded(dict(status="OK", error_class=None, http_status=200))
        and set(before) == NAMES
    )
    envelope = l2.decode((root / "metadata-envelope.json").read_bytes())
    metadata = l2.decode((root / "metadata-response.json").read_bytes())
    state = l2.decode((root / "status.json").read_bytes())
    check(set(state) == {"anchor_ns", "outcome", "failure_class", "clock_id", "connection_id"})
    anchor = l2.integer(state["anchor_ns"])
    check(state["clock_id"] == envelope["clock_id"] and envelope["available_ns"] <= anchor)
    native.identifier(state["connection_id"])
    check(state["outcome"] in ("COMPLETED", "RETAINED_FAILURE"))
    check((state["failure_class"] is None) == (state["outcome"] == "COMPLETED"))
    if state["failure_class"] is not None:
        check(
            type(state["failure_class"]) is str
            and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", state["failure_class"]) is not None
        )
    engine = Engine(metadata, envelope)
    frames, decisions, processing = [], [], []
    unavailable_started = False
    with (root / "journal.jsonl").open("rb") as stream:
        for i, raw in enumerate(stream):
            check(i < PLAN["maximum_rows"] and len(raw) <= l2.MAX_LINE_BYTES)
            row = l2.decode(raw)
            if row["kind"] == "wire":
                check(not unavailable_started and row["connection_id"] == state["connection_id"])
                times = iter(
                    row[k] for k in ("processing_started_ns", "book_read_ns", "completed_ns")
                )
                engine.now = lambda: next(times)
                payload = base64.b64decode(row["payload_base64"], validate=True)
                check(len(payload) <= PLAN["maximum_frame_bytes"])
                check(
                    native.encoded(
                        engine.wire(
                            payload,
                            received_ns=row["received_ns"],
                            connection_id=row["connection_id"],
                        )
                    )
                    == native.encoded(row)
                )
                frames.append(row)
                if row["feature_packet"] is not None:
                    processing.append(row["completed_ns"] - row["received_ns"])
            else:
                slot = len(decisions)
                check(slot < PLAN["slots"])
                scheduled = anchor + (slot + 1) * PLAN["interval_ns"]
                if row["kind"] == "unobserved":
                    unavailable_started = True
                    check(
                        state["outcome"] == "RETAINED_FAILURE"
                        and native.encoded(row) == native.encoded(unobserved(slot, scheduled))
                    )
                else:
                    check(not unavailable_started and row["kind"] == "decision")
                    times = iter(row[k] for k in ("started_ns", "finished_ns"))
                    engine.now = lambda: next(times)
                    check(native.encoded(engine.decision(slot, scheduled)) == native.encoded(row))
                decisions.append(row)
    check(len(decisions) == PLAN["slots"] and before == fingerprint(root))
    if state["outcome"] == "COMPLETED":
        check(frames and not any(r["receipt"]["status"] == "REJECTED" for r in frames))
    clock = [l2.decode(line) for line in (root / "clock.jsonl").read_bytes().splitlines()]
    check(len(clock) == 2 and [r["phase"] for r in clock] == ["before_session", "after_session"])
    check(clock[0]["monotonic_ns"] <= clock[1]["monotonic_ns"])
    return dict(
        kind=PLAN["kind"],
        evidence_kind="supplied",
        source_files_sha256=before,
        finding="MEASURED_LOCAL_DELIVERY_ONLY"
        if state["outcome"] == "COMPLETED"
        else "RETAINED_CAPTURE_FAILURE",
        capture_outcome=state["outcome"],
        scheduled_opportunities=len(decisions),
        decision_status_counts=dict(sorted(Counter(r["status"] for r in decisions).items())),
        wire_frames=len(frames),
        native_status_counts=dict(sorted(Counter(r["receipt"]["status"] for r in frames).items())),
        computed_feature_packets=len(processing),
        receive_to_feature_complete_ns=distribution(processing),
        decision_finish_lateness_ns=distribution(
            [r["finished_ns"] - r["scheduled_ns"] for r in decisions if r["kind"] == "decision"]
        ),
        clock_diagnostics=dict(
            samples=len(clock),
            ntp_available_samples=sum(r["ntp"]["available"] is True for r in clock),
        ),
        local_feature_delivery_observed=state["outcome"] == "COMPLETED" and bool(processing),
        clocks_qualified=False,
        unattended_host_qualified=False,
        cross_venue_delivery_observed=False,
        independent_holdout=False,
        statistical_inference_performed=False,
        registered_study_sessions_added=0,
        economic_outcomes_computed=0,
        account_actions=0,
        deployment_authorized=False,
        limits="Local sequential software completion and consumer observation only; no NIC timestamps, one-way latency, persistent host, cross-venue simultaneity, maker fills or alpha. Late slots cannot be READY. Missing depth and stale features trigger no-order fallback. Timing fields are supplied declarations unless original capture provenance is established.",
    )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("capture", "inspect"))
    p.add_argument("--source", type=Path, required=True)
    args = p.parse_args(argv)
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
        RecursionError,
        UnicodeError,
        StopIteration,
    ):
        print("BLOCKED_OKX_FEATURE_DELIVERY: source, clock, calendar or features did not verify.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

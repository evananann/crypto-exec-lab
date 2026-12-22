"""Offline OKX books adapter for the reviewed zero-checksum sequence contract.

Only BTC-USDT-SWAP, public books data frames and pre-captured metadata are
supported. No connection, order permission or historical CRC interpretation.
"""

import argparse
from decimal import localcontext
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from research.marketdata import l2

MAX_RECORDS = 100000
DEMO = Path(__file__).with_name("examples") / "okx-books-synthetic.json"
SPEC_REVIEW = Path(__file__).with_name("examples") / "okx-books-spec-review.json"


class AdapterError(ValueError):
    pass


def check(value, reason):
    if not value:
        raise AdapterError(reason)


def identifier(value):
    check(type(value) is str and 0 < len(value) <= 128, "INVALID_CAPTURE_IDENTITY")
    return value


def unsigned_text(value):
    check(
        type(value) is str and 0 < len(value) <= 19 and value.isascii() and value.isdigit(),
        "INVALID_NATIVE_INTEGER",
    )
    return l2.integer(int(value))


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def metadata(payload):
    check(type(payload) is dict and payload.get("code") == "0", "INVALID_METADATA_RESPONSE")
    rows = payload.get("data")
    check(
        type(rows) is list and len(rows) == 1 and type(rows[0]) is dict, "INVALID_METADATA_RESPONSE"
    )
    item = rows[0]
    expected = dict(
        instId="BTC-USDT-SWAP",
        instType="SWAP",
        ctType="linear",
        ctValCcy="BTC",
        settleCcy="USDT",
        state="live",
    )
    check(all(item.get(k) == v for k, v in expected.items()), "UNSUPPORTED_INSTRUMENT_METADATA")
    check(item.get("upcChg") in (None, []), "UPCOMING_METADATA_CHANGE")
    check({"ctMult", "ctVal", "tickSz", "lotSz"} <= set(item), "MISSING_METADATA_FIELD")
    check(l2.decimal(item["ctMult"], positive=True) == 1, "UNSUPPORTED_CONTRACT_MULTIPLIER")
    values = {name: l2.decimal(item[name], positive=True) for name in ("ctVal", "tickSz", "lotSz")}
    return {
        **{k: format(v, "f") for k, v in values.items()},
        "source_sha256": sha256(encoded(payload)).hexdigest(),
    }


class OKXBooks:
    """Single-writer decoder with finite capture-ID budget and explicit recovery."""

    def __init__(self, metadata_response, *, metadata_available_ns, max_metadata_age_ns, clock_id):
        self._metadata = metadata(metadata_response)
        self._metadata_available = l2.integer(metadata_available_ns)
        self._metadata_age = l2.integer(max_metadata_age_ns)
        self._clock = identifier(clock_id)
        self._book = l2.L2Book("okx", "BTC-USDT-SWAP", clock_id)
        self._native_seq = self._normalized_seq = None
        self._connection = None
        self._connections, self._ids = set(), set()
        self._received = self._available = None
        self._last_capture = self._last_native = None
        self._count = 0
        self._next_normalized = 0

    def invalidate(self):
        self._book.invalidate()
        self._native_seq = self._normalized_seq = None
        self._last_capture = self._last_native = None

    def metadata_summary(self):
        return {
            **self._metadata,
            "available_ns": self._metadata_available,
            "max_age_ns": self._metadata_age,
        }

    def view(self, *, cutoff_ns, max_age_ns):
        return self._book.view(cutoff_ns=cutoff_ns, max_age_ns=max_age_ns)

    def _levels(self, values, snapshot):
        check(type(values) is list and len(values) <= l2.MAX_CHANGES, "LEVEL_BUDGET_OR_SCHEMA")
        result, seen = [], set()
        tick, lot, ctval = [
            l2.decimal(self._metadata[name], positive=True) for name in ("tickSz", "lotSz", "ctVal")
        ]
        for row in values:
            check(
                type(row) is list and len(row) == 4 and row[2] == "0",
                "UNSUPPORTED_NATIVE_LEVEL_SCHEMA",
            )
            price, contracts = l2.decimal(row[0], positive=True), l2.decimal(row[1])
            unsigned_text(row[3])
            check(price not in seen, "DUPLICATE_NATIVE_PRICE")
            seen.add(price)
            check((Fraction(price) / Fraction(tick)).denominator == 1, "OFF_TICK_PRICE")
            check(
                (Fraction(contracts) / Fraction(lot)).denominator == 1, "OFF_LOT_CONTRACT_QUANTITY"
            )
            check(not snapshot or contracts > 0, "ZERO_SNAPSHOT_QUANTITY")
            # Each operand has at most 48 characters. This precision exceeds the
            # maximum exact product length; reject outputs beyond the core budget.
            with localcontext() as ctx:
                ctx.prec = 128
                btc = format(contracts * ctval, "f")
            l2.decimal(btc)
            result.append([row[0], btc])
        return result

    def apply(self, raw, *, event_id, connection_id, received_ns, available_ns):
        result = dict(
            status="REJECTED",
            reason="MALFORMED_NATIVE_RECORD",
            event_id=None,
            native_previous_sequence=None,
            native_sequence=None,
            normalized_sequence=None,
            sequence_reset=False,
            exchange_ts_ms=None,
            raw_payload_sha256=None,
            normalized_event=None,
            snapshot_required=True,
        )
        try:
            self._count += 1
            check(self._count <= MAX_RECORDS, "CAPTURE_BUDGET_EXHAUSTED")
            identifier(event_id)
            identifier(connection_id)
            l2.integer(received_ns)
            l2.integer(available_ns)
            check(received_ns <= available_ns, "INVALID_CAPTURE_CLOCK")
            check(self._metadata_available <= received_ns, "METADATA_NOT_YET_AVAILABLE")
            check(received_ns - self._metadata_available <= self._metadata_age, "STALE_METADATA")
            result["event_id"] = event_id
            payload = l2.decode(raw)
            result["raw_payload_sha256"] = sha256(raw).hexdigest()
            capture = (event_id, connection_id, received_ns, available_ns, raw)
            if capture == self._last_capture:
                check(not self._book.snapshot_required, "REPEATED_REJECTED_CAPTURE")
                prior = payload["data"][0]
                result.update(
                    native_previous_sequence=prior["prevSeqId"],
                    native_sequence=prior["seqId"],
                    exchange_ts_ms=prior["ts"],
                    sequence_reset=payload["action"] == "update"
                    and prior["seqId"] < prior["prevSeqId"],
                )
                return {
                    **result,
                    "status": "DUPLICATE",
                    "reason": "EXACT_CAPTURE_REPLAY",
                    "native_sequence": self._native_seq,
                    "normalized_sequence": self._normalized_seq,
                    "snapshot_required": False,
                }
            check(event_id not in self._ids, "REUSED_CAPTURE_ID")
            self._ids.add(event_id)
            if self._received is not None:
                check(
                    received_ns >= self._received and available_ns >= self._available,
                    "CAPTURE_CLOCK_REGRESSION",
                )
            self._received, self._available = received_ns, available_ns
            if connection_id != self._connection:
                check(connection_id not in self._connections, "RETIRED_CONNECTION")
                self._connections.add(connection_id)
                self.invalidate()
                self._connection = connection_id
            check(
                type(payload) is dict and set(payload) == {"arg", "action", "data"},
                "UNSUPPORTED_NATIVE_MESSAGE_SCHEMA",
            )
            check(
                payload["arg"] == {"channel": "books", "instId": "BTC-USDT-SWAP"},
                "UNSUPPORTED_CHANNEL_OR_INSTRUMENT",
            )
            check(payload["action"] in ("snapshot", "update"), "UNSUPPORTED_NATIVE_ACTION")
            check(
                type(payload["data"]) is list and len(payload["data"]) == 1,
                "UNSUPPORTED_NATIVE_BATCH",
            )
            row = payload["data"][0]
            check(
                type(row) is dict
                and set(row) == {"asks", "bids", "ts", "checksum", "seqId", "prevSeqId"},
                "UNSUPPORTED_NATIVE_DATA_SCHEMA",
            )
            check(
                type(row["checksum"]) is int and row["checksum"] == 0,
                "UNSUPPORTED_CHECKSUM_CONTRACT",
            )
            seq = l2.integer(row["seqId"])
            prev = row["prevSeqId"]
            check(type(prev) is int and -1 <= prev < 2**63, "INVALID_PREVIOUS_SEQUENCE")
            unsigned_text(row["ts"])
            result.update(
                native_sequence=seq,
                native_previous_sequence=prev,
                exchange_ts_ms=row["ts"],
                sequence_reset=payload["action"] == "update" and seq < prev,
            )
            snapshot = payload["action"] == "snapshot"
            bids, asks = self._levels(row["bids"], snapshot), self._levels(row["asks"], snapshot)
            canonical = encoded(payload)
            if not self._book.snapshot_required and canonical == self._last_native:
                self._last_capture = capture
                return {
                    **result,
                    "status": "DUPLICATE",
                    "reason": "REPEATED_NATIVE_FRAME",
                    "normalized_sequence": self._normalized_seq,
                    "snapshot_required": False,
                }
            if snapshot:
                check(prev == -1, "INVALID_SNAPSHOT_SEQUENCE")
                check(self._book.snapshot_required, "UNEXPECTED_NATIVE_SNAPSHOT")
                normalized_seq = self._next_normalized
            else:
                check(not self._book.snapshot_required, "SNAPSHOT_REQUIRED")
                check(prev == self._native_seq, "NATIVE_SEQUENCE_GAP")
                if seq == prev:
                    check(not bids and not asks, "NONEMPTY_UNCHANGED_SEQUENCE")
                    self._last_capture, self._last_native = capture, canonical
                    return {
                        **result,
                        "status": "HEARTBEAT",
                        "reason": "EMPTY_UNCHANGED_SEQUENCE",
                        "normalized_sequence": self._normalized_seq,
                        "snapshot_required": False,
                    }
                result["sequence_reset"] = seq < prev
                if not bids and not asks:
                    self._native_seq = seq
                    self._last_capture, self._last_native = capture, canonical
                    return {
                        **result,
                        "status": "SEQUENCE_ONLY",
                        "reason": "EMPTY_SEQUENCE_RESET"
                        if seq < prev
                        else "EMPTY_SEQUENCE_ADVANCE",
                        "normalized_sequence": self._normalized_seq,
                        "snapshot_required": False,
                    }
                normalized_seq = self._next_normalized
            event = dict(
                schema_version="normalized-l2-v1",
                event_id=event_id,
                venue="okx",
                instrument="BTC-USDT-SWAP",
                quantity_unit="BTC",
                clock_id=self._clock,
                connection_id=connection_id,
                kind="snapshot" if snapshot else "delta",
                sequence=normalized_seq,
                previous_sequence=None if snapshot else self._normalized_seq,
                received_ns=received_ns,
                available_ns=available_ns,
                bids=bids,
                asks=asks,
            )
            receipt = self._book.apply(event)
            check(receipt.status == "APPLIED", "INVALID_RECONSTRUCTED_BOOK")
            self._native_seq, self._normalized_seq = seq, normalized_seq
            self._next_normalized += 1
            self._last_capture, self._last_native = capture, canonical
            result.update(
                status="APPLIED",
                reason="DOCUMENTED_SEQUENCE_RESET"
                if result["sequence_reset"]
                else "VALID_NATIVE_SNAPSHOT"
                if snapshot
                else "CONTIGUOUS_NATIVE_UPDATE",
                normalized_sequence=normalized_seq,
                normalized_event=event,
                snapshot_required=False,
            )
            return result
        except (
            ValueError,
            TypeError,
            KeyError,
            ArithmeticError,
            RecursionError,
            UnicodeError,
        ) as error:
            self.invalidate()
            if isinstance(error, AdapterError):
                result["reason"] = str(error)
            return result


def replay(value):
    check(
        type(value) is dict
        and set(value)
        == {
            "schema_version",
            "evidence_kind",
            "clock_id",
            "metadata_response",
            "metadata_available_ns",
            "max_metadata_age_ns",
            "records",
        },
        "INVALID_REPLAY_SCHEMA",
    )
    check(
        value["schema_version"] == "okx-books-replay-v1"
        and value["evidence_kind"] in ("synthetic", "supplied"),
        "INVALID_REPLAY_SCHEMA",
    )
    records = value["records"]
    check(type(records) is list and 0 < len(records) <= 1000, "REPLAY_RECORD_BUDGET")
    adapter = OKXBooks(
        value["metadata_response"],
        metadata_available_ns=value["metadata_available_ns"],
        max_metadata_age_ns=value["max_metadata_age_ns"],
        clock_id=value["clock_id"],
    )
    results, counts = (
        [],
        {"APPLIED": 0, "HEARTBEAT": 0, "DUPLICATE": 0, "SEQUENCE_ONLY": 0, "REJECTED": 0},
    )
    for i, record in enumerate(records):
        check(
            type(record) is dict
            and set(record)
            == {"raw_json", "event_id", "connection_id", "received_ns", "available_ns"},
            "INVALID_CAPTURE_SCHEMA",
        )
        check(type(record["raw_json"]) is str, "INVALID_CAPTURE_SCHEMA")
        result = adapter.apply(
            record["raw_json"].encode(), **{k: record[k] for k in record if k != "raw_json"}
        )
        counts[result["status"]] += 1
        # Display age at each supplied capture's admission, including heartbeats.
        view = None
        if not result["snapshot_required"] and record["available_ns"] < 2**63 - 1:
            view = adapter.view(cutoff_ns=record["available_ns"] + 1, max_age_ns=2**63 - 1)
        result["book_at_capture"] = (
            None
            if view is None
            else dict(
                best_bid=str(view.bids[0][0]),
                best_ask=str(view.asks[0][0]),
                last_book_available_ns=view.available_ns,
            )
        )
        results.append({"record_1based": i + 1, **result})
    return dict(
        kind="OKX_NATIVE_BOOKS_OFFLINE_REPLAY_V1",
        evidence_kind=value["evidence_kind"],
        metadata=adapter.metadata_summary(),
        spec_review_sha256=sha256(SPEC_REVIEW.read_bytes()).hexdigest(),
        counts=counts,
        records=results,
        checksum_verified=False,
        continuity_basis="Reviewed books seqId/prevSeqId contract; native IDs and resets retained alongside separate increasing reconstruction tokens",
        source_authenticity_verified=False,
        clocks_qualified=False,
        live_capture_qualified=False,
        feature_delivery_observed=False,
        execution_validated=False,
        deployment_authorized=False,
        account_actions=0,
        economic_outcomes_computed=0,
        limitations=[
            "Offline data-frame adapter only, not a receiver or qualified market dataset.",
            "The reviewed books checksum is deprecated and fixed to zero. Nonzero historical/future checksum contracts are rejected, not interpreted as CRC validation.",
            "Metadata and local receipt/admission clocks are supplied. A finite metadata-age budget is required; conversion does not establish authentic or historically effective instrument terms.",
            "Heartbeats and duplicate frames do not refresh the last book receipt/admission. Sequence resets are explicit and retain their native link.",
            "Only public books BTC-USDT-SWAP data frames are accepted. Route transport/control frames separately and invalidate on loss, overflow, subscription errors or upstream uncertainty.",
            "No native Binance bridge, live subscription, host qualification, queue/fill identification or new economic conclusion is supplied.",
        ],
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true")
    group.add_argument("--input", type=Path)
    args = parser.parse_args(argv)
    try:
        source = DEMO if args.demo else args.input
        check(source.is_file() and not source.is_symlink(), "INVALID_INPUT_PATH")
        with source.open("rb") as stream:
            value = l2.decode(stream.read(l2.MAX_LINE_BYTES + 1))
        if args.demo:
            check(value["evidence_kind"] == "synthetic", "INVALID_DEMO")
        print(json.dumps(replay(value), sort_keys=True, indent=2, allow_nan=False))
        return 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        ArithmeticError,
        RecursionError,
        UnicodeError,
    ):
        print(
            "BLOCKED_OKX_BOOKS_REPLAY: source contract, metadata, clock or budget did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

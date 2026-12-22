"""Bounded normalized L2 reconstruction, with explicit invalidation and recovery.

This contract is not a Binance or OKX wire decoder. A venue adapter must first
prove snapshot bridging, sequencing and native unit conversion for its feed.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import json


MAX_LEVELS = 5000
MAX_CHANGES = 10000
MAX_LINE_BYTES = 2_000_000
MAX_EVENTS = 100000
FIELDS = {
    "schema_version",
    "event_id",
    "venue",
    "instrument",
    "quantity_unit",
    "clock_id",
    "connection_id",
    "kind",
    "sequence",
    "previous_sequence",
    "received_ns",
    "available_ns",
    "bids",
    "asks",
}


def require(condition):
    if not condition:
        raise ValueError("Invalid normalized L2 event or reconstruction")


def integer(value, minimum=0):
    require(type(value) is int and minimum <= value < 2**63)
    return value


def decimal(value, positive=False):
    require(type(value) is str and 0 < len(value) <= 48)
    # No exponent syntax, NaN, signed zero or binary floating-point input.
    require(value.isascii() and value.count(".") <= 1 and value.replace(".", "").isdigit())
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise ValueError("Invalid normalized decimal") from None
    require(result.is_finite() and result >= 0 and (not positive or result > 0))
    return result


def levels(raw, snapshot):
    require(type(raw) is list and len(raw) <= MAX_CHANGES)
    result = {}
    for item in raw:
        require(type(item) is list and len(item) == 2)
        price, quantity = decimal(item[0], positive=True), decimal(item[1])
        require(price not in result and (not snapshot or quantity > 0))
        result[price] = quantity
    return result


def decode(raw):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_LINE_BYTES)

    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result)
            result[key] = value
        return result

    def bad(_):
        raise ValueError("Non-finite normalized JSON")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=bad)


@dataclass(frozen=True)
class Receipt:
    status: str
    reason: str
    event_id: str | None
    sequence: int | None
    available_ns: int | None
    snapshot_required: bool


@dataclass(frozen=True)
class View:
    venue: str
    instrument: str
    quantity_unit: str
    clock_id: str
    connection_id: str
    sequence: int
    available_ns: int
    bids: tuple
    asks: tuple

    def imbalance(self, depth):
        """Exact top-N BTC imbalance; insufficient depth is unavailable, not zero."""
        require(type(depth) is int and 0 < depth <= MAX_LEVELS)
        if len(self.bids) < depth or len(self.asks) < depth:
            return None
        bid = sum((Fraction(q) for _, q in self.bids[:depth]), Fraction())
        ask = sum((Fraction(q) for _, q in self.asks[:depth]), Fraction())
        return (bid - ask) / (bid + ask)


class L2Book:
    """One venue/instrument/clock; all accepted sizes already normalized to BTC.

    Deltas carry absolute quantities, not changes. Exact adjacent retransmissions
    are idempotent. Unknown sequence breaks, malformed events and reconnections
    invalidate the entire current view until an explicit valid snapshot arrives.
    Full input logs, not this bounded object, are the durable audit history.
    """

    def __init__(self, venue, instrument, clock_id, max_levels=MAX_LEVELS):
        require(all(type(v) is str and 0 < len(v) <= 128 for v in (venue, instrument, clock_id)))
        require(type(max_levels) is int and 0 < max_levels <= MAX_LEVELS)
        self.venue, self.instrument, self.clock_id = venue, instrument, clock_id
        self.max_levels = max_levels
        self._bids, self._asks = {}, {}
        self._connection = self._sequence = self._available = None
        self._received = None
        self._last_event = None
        self._last_id = None
        self._seen_ids = set()
        self._connections = set()
        self.snapshot_required = True

    def _invalidate(self):
        self._bids, self._asks = {}, {}
        self._sequence = self._available = None
        self.snapshot_required = True

    def invalidate(self):
        """Caller must invoke on transport loss, overflow or failed venue checksum."""
        self._invalidate()
        self._last_event = None

    def apply(self, event):
        try:
            return self._apply(event)
        except (ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
            self._invalidate()
            self._last_event = None
            return Receipt("REJECTED", "MALFORMED_OR_INVALID_BOOK", None, None, None, True)

    def _apply(self, event):
        require(type(event) is dict and set(event) == FIELDS)
        require(event["schema_version"] == "normalized-l2-v1")
        for name in ("event_id", "connection_id"):
            require(type(event[name]) is str and 0 < len(event[name]) <= 128)
        require(event["venue"] == self.venue and event["instrument"] == self.instrument)
        require(event["quantity_unit"] == "BTC" and event["clock_id"] == self.clock_id)
        kind = event["kind"]
        require(kind in ("snapshot", "delta"))
        seq = integer(event["sequence"])
        previous = event["previous_sequence"]
        if kind == "snapshot":
            require(previous is None)
        else:
            integer(previous)
            require(seq > previous)
        received, available = integer(event["received_ns"]), integer(event["available_ns"])
        require(received <= available)
        bids, asks = (
            levels(event["bids"], kind == "snapshot"),
            levels(event["asks"], kind == "snapshot"),
        )
        canonical = json.dumps(event, sort_keys=True, separators=(",", ":"))
        if event["event_id"] == self._last_id:
            require(canonical == self._last_event and not self.snapshot_required)
            return Receipt(
                "DUPLICATE",
                "EXACT_ADJACENT_RETRANSMISSION",
                self._last_id,
                self._sequence,
                self._available,
                False,
            )
        require(event["event_id"] not in self._seen_ids and len(self._seen_ids) < MAX_EVENTS)
        self._seen_ids.add(event["event_id"])
        if self._received is not None:
            require(received >= self._received and available >= self._last_available)
        new_connection = event["connection_id"] != self._connection
        self._received, self._last_available = received, available
        if new_connection:
            require(event["connection_id"] not in self._connections)
            self._connections.add(event["connection_id"])
            self._invalidate()
            self._connection = event["connection_id"]
        reason = None
        if kind == "delta" and self.snapshot_required:
            reason = "SNAPSHOT_REQUIRED"
        elif kind == "delta" and previous != self._sequence:
            reason = "SEQUENCE_GAP_OR_REGRESSION"
        elif kind == "snapshot" and not self.snapshot_required:
            reason = "UNEXPECTED_SNAPSHOT_REQUIRES_INVALIDATION"
        if reason:
            self._invalidate()
            self._last_event = None
            self._last_id = event["event_id"]
            return Receipt("REJECTED", reason, event["event_id"], None, None, True)
        # Atomic candidate state: no partial mutation is exposed on failure.
        next_bids = {} if kind == "snapshot" else dict(self._bids)
        next_asks = {} if kind == "snapshot" else dict(self._asks)
        for side, updates in ((next_bids, bids), (next_asks, asks)):
            for price, quantity in updates.items():
                if quantity:
                    side[price] = quantity
                else:
                    side.pop(price, None)
            require(0 < len(side) <= self.max_levels)
        require(max(next_bids) < min(next_asks))
        self._bids, self._asks = next_bids, next_asks
        self._sequence, self._available = seq, available
        self._last_id, self._last_event = event["event_id"], canonical
        self.snapshot_required = False
        return Receipt(
            "APPLIED",
            "VALID_SNAPSHOT" if kind == "snapshot" else "CONTIGUOUS_DELTA",
            event["event_id"],
            seq,
            available,
            False,
        )

    def view(self, *, cutoff_ns, max_age_ns):
        """Strict-before current state only; never backfill or infer clock alignment."""
        integer(cutoff_ns)
        integer(max_age_ns)
        if self.snapshot_required or not self._available < cutoff_ns:
            return None
        if cutoff_ns - self._received > max_age_ns:
            return None
        return View(
            self.venue,
            self.instrument,
            "BTC",
            self.clock_id,
            self._connection,
            self._sequence,
            self._available,
            tuple(sorted(self._bids.items(), reverse=True)),
            tuple(sorted(self._asks.items())),
        )

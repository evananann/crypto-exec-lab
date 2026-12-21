"""Outcome-free, strictly-before L1 OFI and microprice on normalized quote streams."""

from bisect import bisect_left
from fractions import Fraction

from research.bot import source_model_features as base

NS = base.source.NS
RULE = dict(
    kind="CAUSAL_L1_MICROSTRUCTURE_V1",
    lookback_ms=1000,
    receipt_guard_ms=1,
    maximum_quote_age_ms=2000,
    maximum_update_gap_ms=2000,
    minimum_window_updates=1,
    maximum_window_quotes=10000,
    maximum_stream_quotes=500000,
    maximum_total_window_quotes=1000000,
    selection="anchor last admission strictly before L; every update in [L,C); current last admission strictly before C",
    clocks="C=(decision_ms-1)*1000000; L=C-1000000000; shared declared writer clock; receipt and admission ages checked",
    ofi="sum(1[bid_n>=bid_prev]*bid_size_n - 1[bid_n<=bid_prev]*bid_size_prev - 1[ask_n<=ask_prev]*ask_size_n + 1[ask_n>=ask_prev]*ask_size_prev)",
    normalization="OFI / arithmetic mean of side depth (bid BTC+ask BTC)/2 across anchor and every update; update-weighted, not time-weighted",
    microprice="(ask*bid_BTC + bid*ask_BTC)/(bid_BTC+ask_BTC)",
    exported_precision="6 decimal places, exact rational arithmetic and HALF_EVEN; no clipping",
    quantity_unit="BTC after upstream contract normalization; no inference or conversion here",
)
SNAPSHOT_VALUES = (
    "bid_usdt",
    "ask_usdt",
    "mid_usdt",
    "spread_bps",
    "imbalance",
    "microprice_usdt",
    "microprice_offset_bps",
)
WINDOW_VALUES = ("momentum_bps", "ofi_btc", "ofi_per_mean_side_depth")
VENUE_FIELDS = (
    "snapshot_status",
    "snapshot_reason",
    "window_status",
    "window_reason",
    "current_position",
    "boundary_position",
    "window_quotes",
    "window_updates",
    "max_source_available_ns",
    *SNAPSHOT_VALUES,
    *WINDOW_VALUES,
)
FIELDS = ("opportunity_id", "decision_time_ms", "information_cutoff_ns") + tuple(
    role + "_" + field for role in ("local", "leader") for field in VENUE_FIELDS
)
IDENTITIES = {"okx": "BTC-USDT-SWAP", "binance": "BTCUSDT"}


def require(ok):
    if not ok:
        raise ValueError("Causal microstructure input or calculation did not verify")


def calendar(value):
    base.source.market.calendar(value)
    require(set(value) == {"start_ms", "end_ms", "grid_ms"})
    require(value["start_ms"] >= RULE["lookback_ms"] + RULE["receipt_guard_ms"])
    require(0 < (value["end_ms"] - value["start_ms"]) // value["grid_ms"] <= 1000)
    return range(value["start_ms"], value["end_ms"], value["grid_ms"])


def prepared(streams, value):
    """Validate identities/order, then bound to history relevant to this calendar.

    No future extent is required. Numeric quote values after the last deadline
    are never inspected. Header integrity and ordering remain input requirements.
    """
    times = calendar(value)
    require(type(streams) is dict and set(streams) == set(IDENTITIES))
    clocks, selected = [], {}
    first = (times[0] - RULE["receipt_guard_ms"] - RULE["lookback_ms"]) * NS
    last = (times[-1] - RULE["receipt_guard_ms"]) * NS
    for venue, stream in streams.items():
        require(
            type(stream) is dict
            and set(stream)
            == {
                "venue",
                "instrument",
                "market",
                "quantity_unit",
                "clock_id",
                "quotes",
            }
        )
        require(stream["venue"] == venue and stream["instrument"] == IDENTITIES[venue])
        require(stream["market"] == "perpetual")
        require(stream["quantity_unit"] in ("BTC", "UNKNOWN"))
        clock = stream["clock_id"]
        require(type(clock) is str and 0 < len(clock) <= 128)
        clocks.append(clock)
        rows = stream["quotes"]
        require(type(rows) is list and len(rows) <= RULE["maximum_stream_quotes"])
        keys, positions = [], []
        for q in rows:
            require(type(q) is dict and set(q) == base.QUOTE_FIELDS)
            keys.append(base.integer(q["available_ns"]))
            positions.append(base.integer(q["normalized_venue_position_1based"], 1))
        require(all(a <= b for a, b in zip(keys, keys[1:])))
        require(all(a < b for a, b in zip(positions, positions[1:])))
        start = max(0, bisect_left(keys, first) - 1)
        end = bisect_left(keys, last)
        selected[venue] = {**stream, "quotes": rows[start:end]}
    require(clocks[0] == clocks[1])
    return selected


def _venue(rows, keys, t, unit):
    cutoff = (t - RULE["receipt_guard_ms"]) * NS
    left = cutoff - RULE["lookback_ms"] * NS
    a, b = bisect_left(keys, left) - 1, bisect_left(keys, cutoff)
    current = rows[b - 1] if b else None
    anchor = rows[a] if a >= 0 else None
    window = rows[max(0, a) : b]
    r = dict.fromkeys(VENUE_FIELDS, "")
    r.update(
        current_position=current["normalized_venue_position_1based"] if current else None,
        boundary_position=anchor["normalized_venue_position_1based"] if anchor else None,
        window_quotes=len(window),
        window_updates=b - (a + 1),
        max_source_available_ns=current["available_ns"] if current else None,
    )
    snapshot_reasons, window_reasons = [], []
    if unit != "BTC":
        snapshot_reasons.append("UNKNOWN_QUANTITY_UNIT")
        window_reasons.append("UNKNOWN_QUANTITY_UNIT")
    age = RULE["maximum_quote_age_ms"] * NS
    if current is None:
        snapshot_reasons.append("NO_PRIOR_QUOTE")
    else:
        bid, ask, qb, qa = base.quote(current)
        if max(cutoff - current["receive_ns"], cutoff - current["available_ns"]) > age:
            snapshot_reasons.append("STALE_QUOTE")
        if qb + qa == 0:
            snapshot_reasons.append("ZERO_TOP_DEPTH")
        if not snapshot_reasons:
            mid = (bid + ask) / 2
            micro = (ask * qb + bid * qa) / (qb + qa)
            vals = (
                bid,
                ask,
                mid,
                10000 * (ask - bid) / mid,
                (qb - qa) / (qb + qa),
                micro,
                10000 * (micro / mid - 1),
            )
            r.update({k: base.rounded(v) for k, v in zip(SNAPSHOT_VALUES, vals, strict=True)})
    if anchor is None:
        window_reasons.append("NO_BOUNDARY_QUOTE")
    if b - (a + 1) < RULE["minimum_window_updates"]:
        window_reasons.append("NO_WINDOW_UPDATES")
    if len(window) > RULE["maximum_window_quotes"]:
        window_reasons.append("WINDOW_QUOTE_LIMIT")
    window_reasons.extend("CURRENT_" + s for s in snapshot_reasons if s != "UNKNOWN_QUANTITY_UNIT")
    if anchor is not None and max(left - anchor["receive_ns"], left - anchor["available_ns"]) > age:
        window_reasons.append("STALE_BOUNDARY")
    values = []
    if len(window) <= RULE["maximum_window_quotes"]:
        for q in window:
            vals = base.quote(q)
            values.append(vals)
            if vals[2] + vals[3] == 0:
                window_reasons.append("ZERO_TOP_DEPTH")
            if q["available_ns"] - q["receive_ns"] > age:
                window_reasons.append("STALE_RECEIPT_AT_ADMISSION")
        for p, q in zip(window, window[1:]):
            if p["session"] != q["session"]:
                window_reasons.append("CONNECTION_BOUNDARY")
            else:
                require(q["receive_ns"] >= p["receive_ns"])
            if q["normalized_venue_position_1based"] != p["normalized_venue_position_1based"] + 1:
                window_reasons.append("NORMALIZED_POSITION_GAP")
            if (
                max(q["available_ns"] - p["available_ns"], q["receive_ns"] - p["receive_ns"])
                > RULE["maximum_update_gap_ms"] * NS
            ):
                window_reasons.append("OBSERVED_UPDATE_GAP")
    if not window_reasons:
        ofi = sum(
            (
                (q[0] >= p[0]) * q[2]
                - (q[0] <= p[0]) * p[2]
                - (q[1] <= p[1]) * q[3]
                + (q[1] >= p[1]) * p[3]
                for p, q in zip(values, values[1:])
            ),
            Fraction(),
        )
        depth = sum(((v[2] + v[3]) / 2 for v in values), Fraction()) / len(values)
        momentum = 10000 * ((values[-1][0] + values[-1][1]) / (values[0][0] + values[0][1]) - 1)
        r.update(
            {
                k: base.rounded(v)
                for k, v in zip(WINDOW_VALUES, (momentum, ofi, ofi / depth), strict=True)
            }
        )
    r.update(
        snapshot_status="MISSING" if snapshot_reasons else "AVAILABLE",
        snapshot_reason="|".join(dict.fromkeys(snapshot_reasons)),
        window_status="MISSING" if window_reasons else "AVAILABLE",
        window_reason="|".join(dict.fromkeys(window_reasons)),
    )
    return r


def extract(streams, value):
    """Retain the full calendar; no targets, forecasts, fills or future labels enter."""
    streams = prepared(streams, value)
    times = calendar(value)
    keys = {v: [q["available_ns"] for q in s["quotes"]] for v, s in streams.items()}
    work = sum(
        bisect_left(keys[v], (t - RULE["receipt_guard_ms"]) * NS)
        - max(
            0, bisect_left(keys[v], (t - RULE["receipt_guard_ms"] - RULE["lookback_ms"]) * NS) - 1
        )
        for v in streams
        for t in times
    )
    require(work <= RULE["maximum_total_window_quotes"])
    result = []
    for t in times:
        record = dict(
            opportunity_id=f"writer-{t}",
            decision_time_ms=str(t),
            information_cutoff_ns=(t - RULE["receipt_guard_ms"]) * NS,
            feature_available_ns=None,
            forecast_available_ns=None,
        )
        for role, venue in (("local", "okx"), ("leader", "binance")):
            stream = streams[venue]
            record[role] = _venue(stream["quotes"], keys[venue], t, stream["quantity_unit"])
        result.append(record)
    return result


def flat(record):
    return {
        **{k: record[k] for k in FIELDS[:3]},
        **{role + "_" + k: record[role][k] for role in ("local", "leader") for k in VENUE_FIELDS},
    }

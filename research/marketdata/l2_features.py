"""Exact snapshot features from a validated L2 view; no targets or fitted state."""

from fractions import Fraction as F

from research.marketdata import l2


def ratio(value):
    return [str(value.numerator), str(value.denominator)]


def compute(view):
    """Missing L5/L10 depth is unavailable, never padded or replaced by L1."""
    l2.require(isinstance(view, l2.View) and view.quantity_unit == "BTC")
    sides = []
    for side, reverse in ((view.bids, True), (view.asks, False)):
        l2.require(0 < len(side) <= l2.MAX_LEVELS)
        values = tuple((F(p), F(q)) for p, q in side)
        l2.require(all(p > 0 and q > 0 for p, q in values))
        l2.require(len({p for p, q in values}) == len(values))
        l2.require(values == tuple(sorted(values, reverse=reverse)))
        sides.append(values)
    bids, asks = sides
    (bid, qb), (ask, qa) = bids[0], asks[0]
    l2.require(bid < ask)
    mid = (bid + ask) / 2
    micro = (ask * qb + bid * qa) / (qb + qa)
    result = dict(
        midpoint_usdt_per_btc=ratio(mid),
        spread_bps=ratio(10000 * (ask - bid) / mid),
        microprice_usdt_per_btc=ratio(micro),
        microprice_offset_bps=ratio(10000 * (micro / mid - 1)),
        imbalance={},
    )
    for depth in (1, 5, 10):
        value = view.imbalance(depth)
        result["imbalance"][str(depth)] = None if value is None else ratio(value)
    return result

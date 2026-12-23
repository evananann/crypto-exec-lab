"""Decimal-native full-book validation with exact top-ten feature arithmetic."""

from decimal import Decimal
from fractions import Fraction as F

from research.marketdata import l2, l2_features as reference


def compute(view):
    l2.require(isinstance(view, l2.View) and view.quantity_unit == "BTC")
    for side in (view.bids, view.asks):
        l2.require(0 < len(side) <= l2.MAX_LEVELS)
    # Preserve the reference behavior for non-native values and custom views.
    if type(view) is not l2.View or any(
        type(p) is not Decimal or type(q) is not Decimal
        for side in (view.bids, view.asks)
        for p, q in side
    ):
        return reference.compute(view)
    for side, descending in ((view.bids, True), (view.asks, False)):
        previous = None
        for price, qty in side:
            l2.require(price.is_finite() and qty.is_finite() and price > 0 and qty > 0)
            if previous is not None:
                l2.require(price < previous if descending else price > previous)
            previous = price
    l2.require(view.bids[0][0] < view.asks[0][0])
    bids = tuple((F(p), F(q)) for p, q in view.bids[:10])
    asks = tuple((F(p), F(q)) for p, q in view.asks[:10])
    (bid, qb), (ask, qa) = bids[0], asks[0]
    mid = (bid + ask) / 2
    micro = (ask * qb + bid * qa) / (qb + qa)
    result = dict(
        midpoint_usdt_per_btc=reference.ratio(mid),
        spread_bps=reference.ratio(10000 * (ask - bid) / mid),
        microprice_usdt_per_btc=reference.ratio(micro),
        microprice_offset_bps=reference.ratio(10000 * (micro / mid - 1)),
        imbalance={},
    )
    for depth in (1, 5, 10):
        if len(bids) < depth or len(asks) < depth:
            result["imbalance"][str(depth)] = None
        else:
            b = sum((q for p, q in bids[:depth]), F())
            a = sum((q for p, q in asks[:depth]), F())
            result["imbalance"][str(depth)] = reference.ratio((b - a) / (b + a))
    return result

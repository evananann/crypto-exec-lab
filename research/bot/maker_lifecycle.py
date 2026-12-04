"""Offline normalized demo-maker lifecycle intake; no broker I/O or profit estimate."""

import argparse
from collections import Counter
from decimal import Decimal, localcontext
import hashlib
from html import escape
from pathlib import Path
import re

from research.bot import core

MAX_BYTES = 4_000_000
MAX_EVENTS = 10_000
MAX_ORDERS = 100
META = {"instId", "ctVal", "ctMult", "ctValCcy", "settleCcy", "lotSz", "tickSz"}
FIELDS = {
    "intent": {"side", "ordType", "sz", "px"},
    "ack": {"accepted"},
    "fill": {
        "trade_id",
        "instId",
        "side",
        "fillSz",
        "fillPx",
        "fee",
        "feeCcy",
        "liquidity",
        "venue_time_ms",
    },
    "cancel_request": {"request_id"},
    "cancel_response": {"request_id", "accepted"},
    "terminal": {"state", "accFillSz"},
}


def require(condition):
    if not condition:
        raise ValueError("Normalized maker lifecycle did not verify.")


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", value))
    return value


def number(value, positive=False):
    require(isinstance(value, str) and re.fullmatch(r"[+-]?[0-9]{1,16}(\.[0-9]{1,12})?", value))
    result = Decimal(value)
    require(abs(result) <= Decimal("1000000000000") and (not positive or result > 0))
    return result


def stamp(value):
    require(type(value) is int and 0 <= value < 2**63)
    return value


def text(value):
    return format(value, "f")


def evaluate(bundle):
    # Fixed precision covers the bounded decimal products and all 10,000 sums.
    with localcontext() as context:
        context.prec = 128
        return _evaluate(bundle)


def _evaluate(bundle):
    require(
        isinstance(bundle, dict)
        and set(bundle)
        == {
            "schema_version",
            "evidence_kind",
            "environment",
            "clock",
            "session_id",
            "instrument_metadata",
            "declared_order_ids",
            "events",
        }
    )
    require(type(bundle["schema_version"]) is int and bundle["schema_version"] == 1)
    require(bundle["evidence_kind"] in ("synthetic", "user_supplied"))
    require(bundle["environment"] == "demo" and bundle["clock"] == "local_monotonic_ns")
    identifier(bundle["session_id"])
    meta = bundle["instrument_metadata"]
    require(isinstance(meta, dict) and set(meta) == META)
    require(
        meta["instId"] == "BTC-USDT-SWAP"
        and meta["ctValCcy"] == "BTC"
        and meta["settleCcy"] == "USDT"
    )
    multiplier = number(meta["ctVal"], True) * number(meta["ctMult"], True)
    lot, tick = number(meta["lotSz"], True), number(meta["tickSz"], True)
    declared, events = bundle["declared_order_ids"], bundle["events"]
    require(isinstance(declared, list) and 0 < len(declared) <= MAX_ORDERS)
    for value in declared:
        identifier(value)
    require(len(declared) == len(set(declared)))
    require(isinstance(events, list) and 0 < len(events) <= MAX_EVENTS)
    orders = {
        key: dict(intent=None, ack=None, terminal=None, fills={}, requests={}, responses={})
        for key in declared
    }
    previous, duplicates = -1, 0
    for row in events:
        require(
            isinstance(row, dict) and isinstance(row.get("kind"), str) and row["kind"] in FIELDS
        )
        kind = row["kind"]
        require(set(row) == {"kind", "local_ns", "order_id"} | FIELDS[kind])
        received = stamp(row["local_ns"])
        require(received >= previous)
        previous = received
        key = identifier(row["order_id"])
        require(key in orders)
        order = orders[key]
        if kind == "intent":
            require(
                order["intent"] is None
                and row["side"] in ("buy", "sell")
                and row["ordType"] == "post_only"
            )
            quantity, price = number(row["sz"], True), number(row["px"], True)
            require(quantity % lot == 0 and price % tick == 0)
            order["intent"] = dict(
                side=row["side"], quantity=quantity, price=price, local_ns=received
            )
            continue
        intent = order["intent"]
        require(intent is not None)
        if kind == "ack":
            require(order["ack"] is None and type(row["accepted"]) is bool)
            order["ack"] = row
        elif kind == "fill":
            trade = identifier(row["trade_id"])
            quantity, price, fee = (
                number(row["fillSz"], True),
                number(row["fillPx"], True),
                number(row["fee"]),
            )
            require(row["instId"] == meta["instId"] and row["side"] == intent["side"])
            require(row["feeCcy"] == "USDT" and row["liquidity"] == "M")
            require(quantity % lot == 0 and price % tick == 0)
            require(price <= intent["price"] if row["side"] == "buy" else price >= intent["price"])
            payload = (quantity, price, fee, stamp(row["venue_time_ms"]), row["liquidity"])
            if trade in order["fills"]:
                require(order["fills"][trade][0] == payload)
                duplicates += 1
            else:
                order["fills"][trade] = (payload, received)
        elif kind == "cancel_request":
            request = identifier(row["request_id"])
            require(request not in order["requests"])
            order["requests"][request] = received
        elif kind == "cancel_response":
            request = identifier(row["request_id"])
            require(
                request in order["requests"]
                and request not in order["responses"]
                and type(row["accepted"]) is bool
            )
            order["responses"][request] = dict(local_ns=received, accepted=row["accepted"])
        elif kind == "terminal":
            require(
                order["terminal"] is None and row["state"] in ("filled", "canceled", "rejected")
            )
            require(number(row["accFillSz"]) >= 0)
            order["terminal"] = row

    totals = dict(
        filled_contracts=Decimal(0),
        filled_btc=Decimal(0),
        signed_inventory_change_btc=Decimal(0),
        gross_fill_notional_usdt=Decimal(0),
        signed_fee_change_usdt=Decimal(0),
    )
    missing = Counter()
    states = Counter()
    after_request = after_response = tied_request = 0
    cancel_requests = cancel_responses = 0
    accepted_cancels = rejected_cancels = 0
    acknowledgments = Counter()
    filled_orders = partial_orders = 0
    for order in orders.values():
        intent, ack, terminal = order["intent"], order["ack"], order["terminal"]
        missing["missing_intent_orders"] += intent is None
        missing["missing_ack_orders"] += ack is None
        missing["missing_terminal_orders"] += terminal is None
        missing["unresolved_cancel_requests"] += len(
            order["requests"].keys() - order["responses"].keys()
        )
        cancel_requests += len(order["requests"])
        cancel_responses += len(order["responses"])
        accepted_cancels += sum(r["accepted"] for r in order["responses"].values())
        rejected_cancels += sum(not r["accepted"] for r in order["responses"].values())
        if ack is not None:
            acknowledgments["accepted" if ack["accepted"] else "rejected"] += 1
        quantity = sum((v[0][0] for v in order["fills"].values()), Decimal(0))
        if intent is not None:
            require(quantity <= intent["quantity"])
            filled_orders += quantity > 0
            partial_orders += 0 < quantity < intent["quantity"]
        if ack is not None and not ack["accepted"]:
            require(quantity == 0 and (terminal is None or terminal["state"] == "rejected"))
        if terminal is not None:
            state = terminal["state"]
            states[state] += 1
            require(quantity == number(terminal["accFillSz"]))
            require(
                quantity == intent["quantity"]
                if state == "filled"
                else quantity < intent["quantity"]
            )
            if state == "rejected":
                require(quantity == 0)
        for payload, received in order["fills"].values():
            q, price, fee, _, _ = payload
            btc = q * multiplier
            totals["filled_contracts"] += q
            totals["filled_btc"] += btc
            totals["signed_inventory_change_btc"] += btc * (1 if intent["side"] == "buy" else -1)
            totals["gross_fill_notional_usdt"] += btc * price
            totals["signed_fee_change_usdt"] += fee
            if order["requests"]:
                first = min(order["requests"].values())
                after_request += received > first
                tied_request += received == first
            if order["responses"]:
                after_response += received > min(r["local_ns"] for r in order["responses"].values())
    complete = not any(missing.values())
    return dict(
        status="LIFECYCLE_RECONCILED" if complete else "INCOMPLETE_LIFECYCLE",
        evidence_kind=bundle["evidence_kind"],
        environment=bundle["environment"],
        instrument=meta["instId"],
        declared_orders=len(declared),
        unique_fills=sum(len(o["fills"]) for o in orders.values()),
        duplicate_fill_reports=duplicates,
        orders_with_fills=filled_orders,
        orders_with_partial_quantity=partial_orders,
        terminal_states=dict(states),
        missing_evidence=dict(missing),
        cancel_requests=cancel_requests,
        cancel_responses=cancel_responses,
        accepted_cancel_responses=accepted_cancels,
        rejected_cancel_responses=rejected_cancels,
        order_acknowledgments=dict(acknowledgments),
        fill_notifications_after_cancel_request=after_request,
        fill_notifications_tied_to_cancel_request=tied_request,
        fill_notifications_after_cancel_response=after_response,
        aggregates={k: text(v) for k, v in totals.items()} if complete else None,
        unit_conversion="BTC = fill contracts * declared ctVal * declared ctMult; native fees already USDT",
        scope="Mechanical consistency of the supplied normalized single-session demo export only. Completeness and native-source authenticity are not independently verified. Late receipt is not late venue execution; terminal snapshots and unique fills are reconciled across the whole export. No balances, funding, realized PnL, queue counterfactual, signal edge or production calibration is established.",
        raw_export_authentication_verified=False,
        metadata_independently_verified=False,
        actual_cancel_race_identified=False,
        cash_balance_reconciled=False,
        economic_value_established=False,
        deployment_authorized=False,
        new_observations_acquired=0,
        orders_submitted=0,
    )


def read_input(bundle_path):
    bundle_path = Path(bundle_path)
    require(
        not bundle_path.is_symlink()
        and bundle_path.is_file()
        and 0 < bundle_path.stat().st_size <= MAX_BYTES
    )
    body = bundle_path.read_bytes()
    require(len(body) <= MAX_BYTES)
    return body, hashlib.sha256(body).hexdigest()


def blocked():
    return dict(
        status="BLOCKED_INTEGRITY",
        aggregates=None,
        economic_value_established=False,
        deployment_authorized=False,
        orders_submitted=0,
        scope="Preserve the original export. No aggregate or economic claim is available.",
    )


def render(result):
    report = "# Maker lifecycle intake\n\n" + result["status"] + "\n\n" + result["scope"] + "\n\n"
    report += (
        "This report omits session, order, trade and cancel-request IDs. Retain the original private export and its native sources separately.\n\n```json\n"
        + core.encoded(result).decode()
        + "```\n"
    )
    html = (
        '<!doctype html><meta charset="utf-8"><title>Maker lifecycle intake</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(report)
        + "</pre>"
    )
    return report, html


def run(bundle_path, out):
    bundle_path, out = Path(bundle_path), Path(out)
    body, digest = read_input(bundle_path)
    out.mkdir(parents=True, exist_ok=False)
    core.save(
        out / "started.json",
        dict(input_sha256=digest, implementation_sha256=core.sha(Path(__file__))),
    )
    try:
        result = evaluate(core.strict_json(body))
        require(core.sha(bundle_path) == digest)
    except (ValueError, TypeError, KeyError, ArithmeticError, OSError, RecursionError):
        result = blocked()
    result["input_sha256"] = digest
    core.save(out / "result.json", result)
    report, html = render(result)
    (out / "report.md").write_text(report)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def verify(out, bundle_path):
    out = Path(out)
    require(not out.is_symlink() and out.is_dir())
    expected = {"started.json", "result.json", "report.md", "report.html"}
    require({p.name for p in out.iterdir()} == expected | {"checksums.json"})
    for path in out.iterdir():
        require(not path.is_symlink() and path.is_file() and path.stat().st_size <= MAX_BYTES)
    inventory_bytes = (out / "checksums.json").read_bytes()
    inventory = core.strict_json(inventory_bytes)
    require(isinstance(inventory, dict) and set(inventory) == expected)
    require(all(core.sha(out / name) == digest for name, digest in inventory.items()))
    body, digest = read_input(bundle_path)
    require(
        core.strict_json((out / "started.json").read_bytes())
        == dict(input_sha256=digest, implementation_sha256=core.sha(Path(__file__)))
    )
    try:
        result = evaluate(core.strict_json(body))
    except (ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        result = blocked()
    result["input_sha256"] = digest
    require(result == core.strict_json((out / "result.json").read_bytes()))
    report, html = render(result)
    require(report == (out / "report.md").read_text() and html == (out / "report.html").read_text())
    require(core.sha(Path(bundle_path)) == digest)
    require((out / "checksums.json").read_bytes() == inventory_bytes)
    require(all(core.sha(out / name) == value for name, value in inventory.items()))
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--bundle", type=Path, required=True)
    output = cli.add_mutually_exclusive_group(required=True)
    output.add_argument("--out", type=Path)
    output.add_argument("--verify", type=Path)
    args = cli.parse_args()
    try:
        result = verify(args.verify, args.bundle) if args.verify else run(args.bundle, args.out)
        print(result["status"])
        return 0 if result["status"] == "LIFECYCLE_RECONCILED" else 2
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        print("BLOCKED_INTEGRITY: Use a bounded normalized export and a fresh output directory.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

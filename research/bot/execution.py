"""Offline, redacted same-order execution diagnostics; never submits orders."""

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
from html import escape
from pathlib import Path

from research.bot import core
from research.decision_study.okx_demo import DemoError
from research.decision_study.okx_spot_audit import audit
from research.decision_study.spot_validation import compare, replay

SOURCE = core.ROOT / "reports/spot_validation_20261115"
PUBLICATION = core.ROOT / "reports/execution_readiness_20261202"
DELAYS = [0, 25, 50, 100, 250, 500]
LIMIT = 5_000_000


def read(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError("A bounded regular source file is required.")
    return core.strict_json(path.read_bytes())


def dec(value):
    if not isinstance(value, str):
        raise ValueError("Financial values require decimal strings.")
    return core.decimal(value)


def journal(path, expected):
    path = Path(path)
    if (
        path.is_symlink()
        or not path.is_file()
        or path.stat().st_size > LIMIT
        or core.sha(path) != expected
    ):
        raise ValueError("Original private journal does not match the published source hash.")
    body = path.read_bytes()
    if len(body) > LIMIT or hashlib.sha256(body).hexdigest() != expected:
        raise ValueError("Private journal changed while being read.")
    return [core.strict_json(line) for line in body.splitlines()]


def export(private, out):
    """Check original private evidence, then emit an allowlisted public data model."""
    private, out = Path(private), Path(out)
    hashes = read(SOURCE / "checksums.json")
    if any(core.sha(SOURCE / n) != hashes[n] for n in ("validation.json", "protocol.json")):
        raise ValueError("Published reference changed.")
    report, protocol = read(SOURCE / "validation.json"), read(SOURCE / "protocol.json")
    for name, expected in report["source_sha256"].items():
        if (
            Path(name).name != name
            or core.sha(core.ROOT / "research/decision_study" / name) != expected
        ):
            raise ValueError("Original implementation changed.")
    tape = journal(private / "quotes/events.jsonl", report["private_quote_tape_sha256"])
    quotes = [r for r in tape if r["kind"] == "quote_receive"]
    if len(quotes) != report["received_quote_count"] or report["quote_capture_fault"]:
        raise ValueError("Original quote tape is incomplete.")
    attempts = []
    for published in report["attempts"]:
        number = published["attempt"]
        path = private / f"attempt-{number}/events.jsonl"
        rows = journal(path, published["private_journal_sha256"])
        if (
            audit(path) != published["accounting_audit"]
            or compare(path, quotes, protocol) != published["legs"]
        ):
            raise ValueError("Original accounting or same-order reference did not reproduce.")
        orders = []
        for intent in [r["data"] for r in rows if r["kind"] == "order_intent"]:
            cid = intent["clOrdId"]
            sends = [r for r in rows if r["kind"] == "http_send" and r["data"]["clOrdId"] == cid]
            receives = [
                r for r in rows if r["kind"] == "http_receive" and r["data"]["clOrdId"] == cid
            ]
            statuses = [
                s
                for r in rows
                if r["kind"] == "order_status"
                for s in r["data"]
                if s.get("clOrdId") == cid
            ]
            if len(sends) != 1 or len(receives) != 1 or not statuses:
                raise ValueError("Expected a unique completed submission.")
            state = statuses[-1]
            family = "entry_fills" if intent["side"] == "buy" else "exit_fills"
            fills = [r["data"] for r in rows if r["kind"] == family][-1]
            orders.append(
                dict(
                    key=f"attempt-{number}-{intent['side']}",
                    intent={k: intent[k] for k in ("side", "sz", "ordType", "instId", "tdMode")}
                    | ({"px": intent["px"]} if "px" in intent else {})
                    | ({"tgtCcy": intent["tgtCcy"]} if "tgtCcy" in intent else {}),
                    send_ns=sends[0]["monotonic_ns"],
                    receive_ns=receives[0]["monotonic_ns"],
                    state=state["state"],
                    accumulated_qty_btc=state["accFillSz"],
                    fills=[{k: f[k] for k in ("fillSz", "fillPx", "fee", "feeCcy")} for f in fills],
                )
            )
        attempts.append(
            dict(
                attempt=number,
                orders=orders,
                net_balance_changes=published["accounting_audit"]["net_balance_changes"],
            )
        )
    bundle = dict(
        schema_version=1,
        evidence_kind="redacted_observed_demo",
        instrument="BTC-USDT",
        market="cash_spot",
        quantity_unit="BTC",
        price_unit="USDT_per_BTC",
        fee_unit="native_currency",
        reference_protocol=protocol,
        declared_attempts=[1, 2, 3],
        attempts=attempts,
        quotes=[
            dict(
                monotonic_ns=r["monotonic_ns"],
                data={k: r["data"][k] for k in ("bid", "ask", "bid_size", "ask_size")},
            )
            for r in quotes
        ],
        provenance=dict(
            public_report_sha256=hashes["validation.json"],
            public_protocol_sha256=hashes["protocol.json"],
            private_quote_tape_sha256=report["private_quote_tape_sha256"],
            private_journal_sha256=[a["private_journal_sha256"] for a in report["attempts"]],
            accounting_and_reference_rechecked_privately=True,
            scope="Allowlisted redaction verified against original local journals; public hashes do not independently authenticate private fills, account balances or the venue. No raw private IDs, balances or credentials are exported.",
        ),
    )
    evaluate(bundle)  # Reject incomplete redaction before writing any public artifact.
    journal(private / "quotes/events.jsonl", report["private_quote_tape_sha256"])
    for attempt in report["attempts"]:
        journal(
            private / f"attempt-{attempt['attempt']}/events.jsonl",
            attempt["private_journal_sha256"],
        )
    with out.open("xb") as stream:
        stream.write(core.encoded(bundle))
    return bundle


def evaluate(bundle):
    if (
        type(bundle["schema_version"]) is not int
        or bundle["schema_version"] != 1
        or bundle["evidence_kind"] not in ("synthetic", "redacted_observed_demo")
        or bundle["instrument"] != "BTC-USDT"
        or bundle["market"] != "cash_spot"
        or bundle["quantity_unit"] != "BTC"
        or bundle["price_unit"] != "USDT_per_BTC"
        or bundle["fee_unit"] != "native_currency"
        or bundle["declared_attempts"] != [1, 2, 3]
        or any(type(a["attempt"]) is not int for a in bundle["attempts"])
        or [a["attempt"] for a in bundle["attempts"]] != bundle["declared_attempts"]
    ):
        raise ValueError("Expected all three original cash-spot attempts in original order.")
    protocol = bundle["reference_protocol"]
    if protocol["mode"] != "demo_cash_spot" or protocol["instrument"] != bundle["instrument"]:
        raise ValueError("Instrument or environment mismatch.")
    for name in ("modeled_send_to_arrival_ms", "maximum_receive_quote_age_ms"):
        core.number(protocol[name], name, 0, 10000, integer=True)
    rate = dec(protocol["assumed_fee_rate_each_fill"])
    if not 0 <= rate < 1:
        raise ValueError("Invalid fee convention.")
    quotes = bundle["quotes"]
    previous = -1
    for quote in quotes:
        t = quote["monotonic_ns"]
        if type(t) is not int or t < previous or t < 0:
            raise ValueError("Quote order/clock invalid; no sorting or repair is allowed.")
        previous = t
        q = quote["data"]
        if min(dec(q[k]) for k in ("bid", "ask", "bid_size", "ask_size")) <= 0 or dec(
            q["ask"]
        ) < dec(q["bid"]):
            raise ValueError("Invalid public book observation.")
    keys, orders, balances = set(), [], []
    completed_round_trips = 0
    for attempt in bundle["attempts"]:
        if [o["intent"]["side"] for o in attempt["orders"]] != ["buy", "sell"]:
            raise ValueError("Missing, duplicated or reordered submitted order.")
        changes = {"BTC": Decimal(0), "USDT": Decimal(0)}
        quantities = []
        for order in attempt["orders"]:
            key, intent = order["key"], order["intent"]
            if not isinstance(key, str) or not key or key in keys:
                raise ValueError("Duplicate or missing anonymous order identity.")
            keys.add(key)
            if (
                intent["instId"] != "BTC-USDT"
                or intent["tdMode"] != "cash"
                or intent["ordType"] != ("fok" if intent["side"] == "buy" else "market")
                or (intent["ordType"] == "market" and intent.get("tgtCcy") != "base_ccy")
                or order["state"] not in ("filled", "canceled")
            ):
                raise ValueError("Unsupported or unresolved order.")
            if intent["side"] == "buy" and dec(intent["px"]) <= 0:
                raise ValueError("A positive FOK limit price is required.")
            send, receive = order["send_ns"], order["receive_ns"]
            if type(send) is not int or type(receive) is not int or send < 0 or receive < send:
                raise ValueError("Invalid local submission/response clock.")
            submitted, qty, notional = dec(intent["sz"]), Decimal(0), Decimal(0)
            fees = {"BTC": Decimal(0), "USDT": Decimal(0)}
            if submitted <= 0:
                raise ValueError("Invalid submitted BTC quantity.")
            for fill in order["fills"]:
                q, p, f = dec(fill["fillSz"]), dec(fill["fillPx"]), dec(fill["fee"])
                if q <= 0 or p <= 0 or fill["feeCcy"] not in fees:
                    raise ValueError("Invalid fill or native fee currency.")
                qty += q
                notional += q * p
                fees[fill["feeCcy"]] += f
            if (
                qty != dec(order["accumulated_qty_btc"])
                or qty > submitted
                or (order["state"] == "filled" and qty != submitted)
            ):
                raise ValueError("Submitted, terminal and executed quantities do not reconcile.")
            if intent["ordType"] == "fok" and qty not in (Decimal(0), submitted):
                raise ValueError("A FOK order cannot be represented as an accepted partial fill.")
            quantities.append(qty)
            sign = 1 if intent["side"] == "buy" else -1
            changes["BTC"] += sign * qty + fees["BTC"]
            changes["USDT"] += -sign * notional + fees["USDT"]
            orders.append(
                dict(
                    key=key,
                    intent=intent,
                    send_ns=send,
                    rtt_ms=(receive - send) / 1e6,
                    quantity=qty,
                    vwap=None if qty == 0 else notional / qty,
                    fees=fees,
                    state=order["state"],
                )
            )
        if set(attempt["net_balance_changes"]) != {"BTC", "USDT"} or any(
            changes[c] != dec(attempt["net_balance_changes"][c]) for c in changes
        ):
            raise ValueError(
                "Fill-derived native cash/inventory changes differ from the audited balance changes."
            )
        if changes["BTC"] < 0:
            raise ValueError("A round-trip attempt cannot consume pre-existing BTC inventory.")
        completed_round_trips += all(q > 0 for q in quantities) and changes["BTC"] == 0
        balances.append({c: str(v) for c, v in changes.items()})
    cells = []
    for delay in DELAYS:
        outcomes = []
        errors = []
        statuses = Counter()
        fill_state_disagreements = 0
        fee_mismatches = 0
        quantity_mismatches = 0
        for order in orders:
            predicted = replay(
                quotes,
                order["send_ns"],
                order["intent"],
                dict(protocol, modeled_send_to_arrival_ms=delay),
            )
            statuses[predicted["status"]] += 1
            if predicted["status"] == "PREDICTED_FULL" and order["quantity"] != dec(
                order["intent"]["sz"]
            ):
                fill_state_disagreements += 1
            elif predicted["status"] == "PREDICTED_UNFILLED" and order["quantity"] > 0:
                fill_state_disagreements += 1
            point = dict(
                order_key=order["key"], prediction_status=predicted["status"], price_error_bps=None
            )
            if predicted["status"] == "PREDICTED_FULL" and order["quantity"] > 0:
                price = dec(predicted["predicted_price_usdt"])
                error = (
                    (order["vwap"] - price)
                    / price
                    * 10000
                    * (1 if order["intent"]["side"] == "buy" else -1)
                )
                errors.append(error)
                point["price_error_bps"] = str(error)
                quantity_mismatches += order["quantity"] != dec(predicted["predicted_qty_btc"])
                currency = predicted["fee_currency"]
                fee_mismatches += order["fees"][currency] != dec(predicted["predicted_fee"]) or any(
                    v != 0 for c, v in order["fees"].items() if c != currency
                )
            outcomes.append(point)
        cells.append(
            dict(
                assumed_delay_ms=delay,
                cutoffs_after_observed_http_response=sum(delay > o["rtt_ms"] for o in orders),
                submitted_orders=len(orders),
                evaluable_price_errors=len(errors),
                prediction_status_counts=dict(statuses),
                mean_signed_error_bps=None if not errors else str(sum(errors) / len(errors)),
                maximum_absolute_error_bps=None if not errors else str(max(abs(v) for v in errors)),
                maximum_signed_adverse_error_bps=None if not errors else str(max(errors)),
                fill_state_disagreement_orders=fill_state_disagreements,
                fee_mismatch_orders=fee_mismatches,
                quantity_mismatch_orders=quantity_mismatches,
                orders=outcomes,
            )
        )
    reference = next(
        (c for c in cells if c["assumed_delay_ms"] == protocol["modeled_send_to_arrival_ms"]), None
    )
    comparable = reference is not None and reference["evaluable_price_errors"] == len(orders)
    equivalent = [
        c["assumed_delay_ms"]
        for c in cells
        if comparable
        and c["evaluable_price_errors"] == len(orders)
        and c["orders"] == reference["orders"]
    ]
    return dict(
        reference_delay_ms=protocol["modeled_send_to_arrival_ms"],
        indistinguishable_price_comparison_delays_ms=equivalent,
        delay_identifiability_assessed=comparable,
        conclusion="INSUFFICIENT_EXECUTION_VALIDATION",
        accounting_reconciled=True,
        accounting_scope="Redacted fill cash flows reconcile to reported native balance changes. Public calculations do not independently authenticate original balance snapshots or private execution identities.",
        evidence_kind=bundle["evidence_kind"],
        completed_round_trips=completed_round_trips,
        declared_attempt_count=len(bundle["declared_attempts"]),
        observed_orders=len(orders),
        quote_snapshots=len(quotes),
        native_balance_changes=balances,
        assumed_delay_sensitivity=cells,
        observed_conditions=dict(
            full_fill_orders=sum(o["quantity"] == dec(o["intent"]["sz"]) for o in orders),
            terminal_unfilled_orders=sum(o["quantity"] == 0 for o in orders),
            terminal_partial_orders=sum(0 < o["quantity"] < dec(o["intent"]["sz"]) for o in orders),
        ),
        local_http_round_trip_ms=dict(
            minimum=min(o["rtt_ms"] for o in orders), maximum=max(o["rtt_ms"] for o in orders)
        ),
        blockers=[
            "Cash spot evidence does not validate BTC perpetual execution.",
            "One short, already-inspected batch supplies no untouched temporal validation.",
            "REST snapshots leave the book between observations unknown.",
            "Local HTTP round trips do not identify one-way wire arrival or matching-engine time.",
            "Successful fills alone cannot establish rejection, cancel-race, partial-fill or timeout probabilities.",
        ],
        deployment_authorized=False,
        latency_calibrated=False,
        production_calibrated=False,
        formal_conclusion_authorized=False,
        scope="Post-hoc same-submitted-order sensitivity. Observed fills and submitted quantities stay fixed; these are not fills that would have occurred under alternative latency, not strategy P&L, empirical latency draws or calibrated tail probabilities. No delay is selected as optimal. Some hypothetical quote cutoffs occur after observed HTTP responses; these are retrospective comparisons, not pre-fill forecasts. Reanalysis adds zero independent observations.",
    )


def methods():
    names = (
        "research/bot/execution.py",
        "research/bot/core.py",
        "research/decision_study/spot_validation.py",
        "research/decision_study/okx_spot_audit.py",
        "research/decision_study/okx_demo_trial.py",
        "research/decision_study/okx_demo.py",
    )
    return {name: core.sha(core.ROOT / name) for name in names}


def display(value):
    return "Unavailable" if value is None else f"{dec(value):.6f}"


def run(bundle_path, out):
    bundle_path = Path(bundle_path)
    if bundle_path.is_symlink() or not bundle_path.is_file() or bundle_path.stat().st_size > LIMIT:
        raise ValueError("A bounded regular source file is required.")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    protocol = dict(
        schema_version=1,
        bundle_sha256=core.sha(Path(bundle_path)),
        implementation_sha256=core.sha(Path(__file__)),
        assumed_delays_ms=DELAYS,
        methods=methods(),
        analysis="Post-hoc descriptive diagnostics, not an unseen calibration study",
        deployment_authorized=False,
    )
    core.save(out / "protocol.json", protocol)
    core.save(out / "started.json", dict(protocol_sha256=core.sha(out / "protocol.json")))
    try:
        result = evaluate(read(bundle_path))
        if core.sha(Path(bundle_path)) != protocol["bundle_sha256"]:
            raise ValueError("Source changed during analysis.")
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, DemoError):
        result = dict(
            conclusion="BLOCKED_INTEGRITY",
            accounting_reconciled=False,
            assumed_delay_sensitivity=[],
            deployment_authorized=False,
            production_calibrated=False,
            scope="Inputs did not reconcile. No aggregate execution diagnostics or calibration claim is available.",
        )
    core.save(out / "result.json", result)
    text = (
        "# Execution validation decision\n\n**"
        + result["conclusion"]
        + "**\n\n"
        + result["scope"]
        + "\n\n"
    )
    if result["accounting_reconciled"]:
        text += "| Assumed delay (ms) | Evaluable / submitted | Max absolute error (bps) | Max signed adverse error (bps) |\n|---|---|---|---|\n"
        text += (
            "\n".join(
                f"| {c['assumed_delay_ms']} | {c['evaluable_price_errors']} / {c['submitted_orders']} | {display(c['maximum_absolute_error_bps'])} | {display(c['maximum_signed_adverse_error_bps'])} |"
                for c in result["assumed_delay_sensitivity"]
            )
            + "\n\n"
        )
        text += "\n".join("- " + v for v in result["blockers"]) + "\n"
    (out / "report.md").write_text(text)
    (out / "report.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Execution validation decision</title><main style="font:17px/1.6 system-ui;max-width:1000px;margin:40px auto;padding:20px"><pre style="white-space:pre-wrap">'
        + escape(text)
        + "</pre></main>"
    )
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir() if p.is_file()})
    return result


def published():
    hashes = read(PUBLICATION / "checksums.json")
    if not isinstance(hashes, dict) or set(hashes) != {
        p.name for p in PUBLICATION.iterdir() if p.is_file() and p.name != "checksums.json"
    }:
        raise ValueError("Published inventory differs.")
    for name, expected in hashes.items():
        if Path(name).name != name or core.sha(PUBLICATION / name) != expected:
            raise ValueError("Published diagnostic bytes changed.")
    bundle = read(PUBLICATION / "observations.json")
    protocol = read(PUBLICATION / "protocol.json")
    if (
        protocol["implementation_sha256"] != core.sha(Path(__file__))
        or protocol["bundle_sha256"] != core.sha(PUBLICATION / "observations.json")
        or protocol["assumed_delays_ms"] != DELAYS
        or protocol["methods"] != methods()
    ):
        raise ValueError("Published method or source binding differs.")
    result = evaluate(bundle)
    if result != read(PUBLICATION / "result.json"):
        raise ValueError("Published numeric diagnostics did not reproduce.")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("export")
    p.add_argument("--private-root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("run")
    p.add_argument("--bundle", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = (
            export(args.private_root, args.out)
            if args.action == "export"
            else run(args.bundle, args.out)
        )
        print("REDACTED_SOURCE_EXPORTED" if args.action == "export" else result["conclusion"])
        if args.action == "run" and result["conclusion"].startswith("BLOCKED"):
            raise SystemExit(2)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, DemoError):
        print(
            "BLOCKED_INTEGRITY: Original source or accounting did not verify; no private values are printed."
        )
        raise SystemExit(2)

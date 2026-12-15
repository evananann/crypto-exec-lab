"""Exact native-currency attribution of the two retained spot execution batches."""

import argparse
import csv
from decimal import Decimal, InvalidOperation, localcontext
from fractions import Fraction as F
import io
import json
from pathlib import Path

from research.bot import core, brief, execution, spot_repeat
from research.bot.case_bootstrap_diagnostic import permitted
from research.decision_study.okx_demo import DemoError

PUBLICATION = core.ROOT / "reports/spot_error_attribution_20261215"
CURRENCIES = ("BTC", "USDT")
FEE_PARTS = ("prediction_arithmetic", "quantity_basis", "price_basis", "observed_basis_residual")
CASH_PARTS = ("quantity", "price", "fee")
TRACE = (
    "batch",
    "assumed_delay_ms",
    "declared_fee_rate_each_fill",
    "order_key",
    "side",
    "cutoff_after_http_response",
    "status",
    "prediction_status",
    "modeled_fee_currency",
    "observed_fee_currencies",
    "fee_currency_matches",
    "fee_components",
    "raw_fee_error",
    "cash_components",
    "cash_error",
    "observed_native_cashflow",
    "replay_native_cashflow",
    "identities_exact",
)
LIMITS = [
    "Post-inspection accounting attribution of the same twelve anonymous orders from two specified short demo cash-spot batches. The 72 trace rows reuse those orders at six fixed delays; they are not 72 trades, new observations or independent experiments.",
    "A raw fee prediction error can arise from a changed quantity or fill-price basis. The observed-basis residual additionally includes fee-rule, rounding, rebate or currency differences; it alone does not identify an incorrect commission rate. No rate or best delay is fitted.",
    "Native BTC and USDT vectors remain separate. There is no implicit currency conversion, mark-to-market wealth calculation or assumption that USDT equals USD.",
    "Exact identities explain accounting differences; they do not establish predictive accuracy, target-perpetual validation, a verified account fee tier, market alpha, calibrated latency or future execution quality.",
    "Same-order replay conditions on actual submitted orders and actual exit sizes after entry fees. REST quote cutoffs and client HTTP times do not identify the matching-engine book or one-way arrival time. Post-response cutoffs remain labelled.",
    "Missing or non-full predictions retain their rows and withhold the entire affected batch/delay component total. No unknown loss or fee is replaced by zero and no condition is selected away.",
    "Parent publications and historical mismatch counts remain unchanged. Public verification replays pinned redacted data and source bindings, not private native identities, balances, source authenticity or independently registered chronology.",
]


def require(ok):
    if not ok:
        raise ValueError("Fixed native execution attribution did not verify.")


def q(value):
    require(type(value) is str and len(value) <= 160)
    try:
        d = Decimal(value)
    except InvalidOperation:
        require(False)
    require(d.is_finite())
    require(len(d.as_tuple().digits) <= 40 and (d == 0 or -30 <= d.adjusted() <= 18))
    return F(d)


def text(value):
    require(isinstance(value, F))
    require(value.numerator.bit_length() <= 2048 and value.denominator.bit_length() <= 2048)
    with localcontext() as context:
        context.prec = 512
        rendered = format(Decimal(value.numerator) / Decimal(value.denominator), "f")
    require(F(rendered) == value)
    return rendered


def amount(value):
    """Read derived amounts, whose precision can exceed individual input bounds."""
    require(type(value) is str and len(value) <= 1024)
    try:
        d = Decimal(value)
    except InvalidOperation:
        require(False)
    require(d.is_finite())
    require(len(d.as_tuple().digits) <= 512 and (d == 0 or -256 <= d.adjusted() <= 80))
    return F(d)


def vector(btc=F(0), usdt=F(0)):
    return dict(BTC=btc, USDT=usdt)


def minus(a, b):
    return {k: a[k] - b[k] for k in CURRENCIES}


def total(vectors):
    return {k: sum((v[k] for v in vectors), F(0)) for k in CURRENCIES}


def pack(v):
    return {k: text(v[k]) for k in CURRENCIES}


def modeled_fee(side, qty, notional, rate):
    return vector(-qty * rate, F(0)) if side == "buy" else vector(F(0), -notional * rate)


def attribute_order(order, prediction, rate):
    """Return two exact conservation identities, preserving the replay's reported fee."""
    rate = q(rate)
    require(0 <= rate < 1)
    intent = order["intent"]
    side = intent["side"]
    require(
        side in ("buy", "sell") and intent["instId"] == "BTC-USDT" and intent["tdMode"] == "cash"
    )
    submitted = q(intent["sz"])
    require(submitted > 0)
    require(order["state"] in ("filled", "canceled"))
    qty = notional = F(0)
    fees = vector()
    fee_currencies = set()
    for fill in order["fills"]:
        quantity, price, fee = q(fill["fillSz"]), q(fill["fillPx"]), q(fill["fee"])
        currency = fill["feeCcy"]
        require(quantity > 0 and price > 0 and currency in CURRENCIES)
        qty += quantity
        notional += quantity * price
        fees[currency] += fee
        fee_currencies.add(currency)
    require(qty == q(order["accumulated_qty_btc"]) and qty <= submitted)
    require(order["state"] != "filled" or qty == submitted)
    require(intent["ordType"] == ("fok" if side == "buy" else "market"))
    require(intent["ordType"] != "fok" or qty in (F(0), submitted))
    status = prediction["status"]
    require(
        status
        in (
            "PREDICTED_FULL",
            "PREDICTED_UNFILLED",
            "UNAVAILABLE_QUOTE",
            "UNAVAILABLE_STALE_QUOTE",
            "UNAVAILABLE_DEPTH",
            "UNAVAILABLE_SEND",
        )
    )
    if status != "PREDICTED_FULL":
        return dict(
            status="WITHHELD_PREDICTION_NOT_FULL",
            prediction_status=status,
            fee_components=None,
            cash_components=None,
            cash_error=None,
            raw_fee_error=None,
        )
    model_qty = q(prediction["predicted_qty_btc"])
    model_price = q(prediction["predicted_price_usdt"])
    currency = "BTC" if side == "buy" else "USDT"
    require(model_qty == submitted and model_price > 0 and prediction["fee_currency"] == currency)
    reported_fee = vector()
    reported_fee[currency] = q(prediction["predicted_fee"])
    theoretical_fee = modeled_fee(side, model_qty, model_qty * model_price, rate)
    quantity_fee = modeled_fee(side, qty, qty * model_price, rate)
    observed_basis_fee = modeled_fee(side, qty, notional, rate)
    fee_parts = dict(
        prediction_arithmetic=minus(theoretical_fee, reported_fee),
        quantity_basis=minus(quantity_fee, theoretical_fee),
        price_basis=minus(observed_basis_fee, quantity_fee),
        observed_basis_residual=minus(fees, observed_basis_fee),
    )
    raw_fee_error = minus(fees, reported_fee)
    require(total(list(fee_parts.values())) == raw_fee_error)
    sign = 1 if side == "buy" else -1
    observed_cash = total([vector(sign * qty, -sign * notional), fees])
    model_cash = total([vector(sign * model_qty, -sign * model_qty * model_price), reported_fee])
    cash_error = minus(observed_cash, model_cash)
    cash_parts = dict(
        quantity=vector(sign * (qty - model_qty), -sign * (qty - model_qty) * model_price),
        price=vector(F(0), -sign * (notional - qty * model_price)),
        fee=raw_fee_error,
    )
    require(total(list(cash_parts.values())) == cash_error)
    return dict(
        status="ATTRIBUTED",
        prediction_status=status,
        modeled_fee_currency=currency,
        observed_fee_currencies=sorted(fee_currencies),
        fee_currency_matches=fee_currencies == {currency},
        fee_components={k: pack(v) for k, v in fee_parts.items()},
        raw_fee_error=pack(raw_fee_error),
        cash_components={k: pack(v) for k, v in cash_parts.items()},
        cash_error=pack(cash_error),
        observed_native_cashflow=pack(observed_cash),
        replay_native_cashflow=pack(model_cash),
        identities_exact=True,
    )


def aggregate(rows):
    ready = all(r["status"] == "ATTRIBUTED" for r in rows)
    require(rows)
    result = dict(
        total_orders=len(rows),
        attributed_orders=sum(r["status"] == "ATTRIBUTED" for r in rows),
        status="COMPLETE" if ready else "WITHHELD_INCOMPLETE_FAMILY",
        cash_components=None,
        fee_components=None,
        cash_error=None,
        raw_fee_error_orders=None,
        observed_basis_fee_residual_orders=None,
    )
    if not ready:
        return result

    def summed(values):
        return pack(total([{k: amount(v[k]) for k in CURRENCIES} for v in values]))

    result.update(
        cash_components={
            part: summed([r["cash_components"][part] for r in rows]) for part in CASH_PARTS
        },
        fee_components={
            part: summed([r["fee_components"][part] for r in rows]) for part in FEE_PARTS
        },
        cash_error=summed([r["cash_error"] for r in rows]),
        raw_fee_error_orders=sum(
            any(amount(v) != 0 for v in r["raw_fee_error"].values()) for r in rows
        ),
        observed_basis_fee_residual_orders=sum(
            any(amount(v) != 0 for v in r["fee_components"]["observed_basis_residual"].values())
            for r in rows
        ),
    )
    return result


def methods():
    return {
        **spot_repeat.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
        str(Path(brief.__file__).relative_to(core.ROOT)): core.sha(Path(brief.__file__)),
        str(Path(permitted.__code__.co_filename).relative_to(core.ROOT)): core.sha(
            Path(permitted.__code__.co_filename)
        ),
    }


def calculate():
    before = methods()
    parent = spot_repeat.verify(spot_repeat.PUBLICATION)
    inventories = {
        str(p.relative_to(core.ROOT)): core.sha(p)
        for p in (
            execution.PUBLICATION / "checksums.json",
            spot_repeat.PUBLICATION / "checksums.json",
        )
    }
    rows = []
    cells = []
    declared_rates = {}
    for name, folder, parent_key in (
        ("earlier", execution.PUBLICATION, "previous_batch"),
        ("later", spot_repeat.PUBLICATION, "later_batch"),
    ):
        bundle = execution.read(folder / "observations.json")
        checked = execution.evaluate(bundle)
        declared_rates[name] = bundle["reference_protocol"]["assumed_fee_rate_each_fill"]
        require(
            checked == parent[parent_key]
            and bundle["reference_protocol"]["modeled_send_to_arrival_ms"] == 50
        )
        for delay in execution.DELAYS:
            selected = []
            for attempt in bundle["attempts"]:
                for order in attempt["orders"]:
                    prediction = execution.replay(
                        bundle["quotes"],
                        order["send_ns"],
                        order["intent"],
                        dict(bundle["reference_protocol"], modeled_send_to_arrival_ms=delay),
                    )
                    row = dict(
                        batch=name,
                        assumed_delay_ms=delay,
                        declared_fee_rate_each_fill=declared_rates[name],
                        order_key=order["key"],
                        side=order["intent"]["side"],
                        cutoff_after_http_response=order["send_ns"] + delay * 1000000
                        > order["receive_ns"],
                        **attribute_order(
                            order,
                            prediction,
                            bundle["reference_protocol"]["assumed_fee_rate_each_fill"],
                        ),
                    )
                    rows.append(row)
                    selected.append(row)
            cell = dict(batch=name, assumed_delay_ms=delay, **aggregate(selected))
            legacy = next(
                c for c in checked["assumed_delay_sensitivity"] if c["assumed_delay_ms"] == delay
            )
            cell["parent_raw_fee_mismatch_orders"] = legacy["fee_mismatch_orders"]
            if cell["status"] == "COMPLETE":
                require(cell["raw_fee_error_orders"] == legacy["fee_mismatch_orders"])
            cells.append(cell)
    require(len(rows) == 72 and len(cells) == 12)
    require(
        before == methods()
        and all(core.sha(core.ROOT / p) == sha for p, sha in inventories.items())
    )
    result = dict(
        kind="OBSERVED_NATIVE_EXECUTION_ERROR_ATTRIBUTION_V1",
        conclusion="DESCRIPTIVE_ACCOUNTING_ATTRIBUTION_ONLY",
        decision="DO_NOT_DEPLOY",
        evidence_kind="redacted_observed_demo",
        source_order_count=12,
        trace_rows=72,
        reference_delay_ms=50,
        fixed_delays_ms=list(execution.DELAYS),
        declared_fee_rates_by_batch=declared_rates,
        cells=cells,
        orders=rows,
        methods=before,
        source_inventories=inventories,
        new_observations=0,
        orders_submitted=0,
        fee_tier_verified=False,
        latency_calibrated=False,
        target_perpetual_execution_validated=False,
        formal_conclusion_authorized=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        limitations=list(LIMITS),
    )
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=TRACE, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                k: json.dumps(v, separators=(",", ":")) if isinstance(v, (dict, list)) else v
                for k, v in row.items()
            }
        )
    return result, stream.getvalue()


def render(r):
    text = "# Native execution error attribution\n\n**Exact accounting on retained demo orders; DO_NOT_DEPLOY.**\n\n"
    text += "A raw fee difference is not automatically a fee-rate error. For the earlier 50 ms sell discrepancy, the observed fill price changes the commission base. The original raw mismatch count remains unchanged. All 12 orders and six fixed delays remain in JSON and CSV; this adds no observations.\n\n"
    text += (
        "Declared per-fill fee fractions: "
        + ", ".join(name + " " + rate for name, rate in r["declared_fee_rates_by_batch"].items())
        + ". Buy fees use BTC quantity; sell fees use USDT notional. Negative fee amounts are outflows.\n\n"
    )
    text += "## Native cash differences at the original 50 ms cutoff\n\nPositive means observed native cash flow exceeds the same-order replay, not trading profit. BTC and USDT are separate units.\n\n| Batch | Currency | Quantity effect | Price effect | Total fee effect | Observed minus replay |\n|---|---|---:|---:|---:|---:|\n"
    for cell in r["cells"]:
        if cell["assumed_delay_ms"] != 50:
            continue
        for c in CURRENCIES:
            values = (
                ["WITHHELD"] * 4
                if cell["status"] != "COMPLETE"
                else [cell["cash_components"][p][c] for p in CASH_PARTS] + [cell["cash_error"][c]]
            )
            text += "| " + " | ".join([cell["batch"], c, *values]) + " |\n"
    text += "\n## Fee errors at 50 ms, in each modeled native fee currency\n\nThe four components sum exactly to the raw error. Both native-currency vectors remain in JSON; a currency mismatch does not become an estimated fee-rate change.\n\n| Batch / order | Currency | Raw fee error | Prediction arithmetic | Quantity basis | Price basis | Observed-basis residual |\n|---|---|---:|---:|---:|---:|---:|\n"
    for row in r["orders"]:
        if row["assumed_delay_ms"] != 50:
            continue
        if row["status"] != "ATTRIBUTED" or not row["fee_currency_matches"]:
            text += f"| {row['batch']} / {row['order_key']} | WITHHELD | WITHHELD | WITHHELD | WITHHELD | WITHHELD | WITHHELD |\n"
            continue
        c = row["modeled_fee_currency"]
        text += (
            "| "
            + " | ".join(
                [
                    row["batch"] + " / " + row["order_key"],
                    c,
                    row["raw_fee_error"][c],
                    *[row["fee_components"][p][c] for p in FEE_PARTS],
                ]
            )
            + " |\n"
        )
    text += "\n## Complete fixed-delay audit\n\n| Batch | Delay (ms) | Attributed / total | Original raw fee mismatches | Observed-basis residual orders |\n|---|---:|---|---:|---:|\n"
    for cell in r["cells"]:
        residual = (
            "WITHHELD"
            if cell["observed_basis_fee_residual_orders"] is None
            else str(cell["observed_basis_fee_residual_orders"])
        )
        text += f"| {cell['batch']} | {cell['assumed_delay_ms']} | {cell['attributed_orders']} / {cell['total_orders']} | {cell['parent_raw_fee_mismatch_orders']} | {residual} |\n"
    text += (
        "\nThe observed-basis check conditions on realized quantities and notionals. A zero residual is not an independent prediction, verified fee tier or execution validation. Raw source results remain intact.\n\n"
        + "\n".join("- " + s for s in LIMITS)
        + "\n"
    )
    return text, brief.html_document(text)


def write(out):
    out = permitted(out)
    require(not out.exists())
    r, trace = calculate()
    out.mkdir(parents=True)
    core.save(out / "result.json", r)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    (out / "orders.csv").write_text(trace)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(out):
    out = permitted(out)
    names = {"result.json", "README.md", "report.html", "orders.csv"}
    require(out.is_dir() and {p.name for p in out.iterdir()} == names | {"checksums.json"})
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(execution.read(out / "checksums.json") == {n: core.sha(out / n) for n in names})
    r, trace = calculate()
    require(execution.read(out / "result.json") == r)
    md, page = render(r)
    require(
        (out / "README.md").read_text() == md
        and (out / "report.html").read_text() == page
        and (out / "orders.csv").read_text() == trace
    )
    return r


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("export", "verify"))
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    try:
        (write if a.mode == "export" else verify)(a.out)
        print("VERIFIED_NATIVE_ATTRIBUTION; descriptive accounting only.")
        return 0
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, DemoError):
        print("BLOCKED_NATIVE_ATTRIBUTION: parent evidence, units or identities did not verify.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

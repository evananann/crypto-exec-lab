"""Reproduce a fixed later cash-spot demo batch without submitting orders."""

import argparse
from datetime import datetime
from pathlib import Path

from research.bot import core, brief, execution
from research.bot.case_bootstrap_diagnostic import permitted
from research.decision_study import spot_validation as validation
from research.decision_study.okx_spot_audit import audit
from research.decision_study.okx_demo import DemoError

PUBLICATION = core.ROOT / "reports/spot_repeat_20261215"
OBSERVATIONS_SHA256 = "6ca026ec4cfe612b677c6ba1c29a8ba9a0b0f2ec840d789d55cdd37de108b462"
SOURCES = (
    "spot_validation.py",
    "spot_validation_protocol.json",
    "okx_spot_trial.py",
    "okx_demo_trial.py",
    "okx_demo.py",
    "okx_spot_audit.py",
)
LIMITS = [
    "Two specified short cash-spot demo batches, not a complete account history or independent market replications. All three later attempts and all six delay assumptions are retained; no best delay or price-error threshold is selected.",
    "The protocol was copied and locally journaled before the later capture. Local clocks, source hashes and supplied journals do not independently authenticate enrollment, exchange messages or UTC chronology.",
    "Private original fill identities and starting/ending balances were checked during export. Public replay verifies only the pinned redacted observations, arithmetic and source bindings; it does not repeat private account authentication.",
    "Cash-spot agreement does not validate perpetual fills or establish swap account capability. This batch makes no account-mode change or swap submission.",
    "Same-submitted-order replay conditions on actual orders, including exit quantities after actual entry fees. It is not a replay of an independent trading policy, expected profit, market alpha or production fill calibration.",
    "REST BBO snapshots leave the book between observations unknown. A 50 ms quote cutoff is an assumed comparison time; local HTTP round trips include client/proxy/server work and do not identify matching-engine arrival.",
    "Successful round trips cannot establish rejection, partial-fill, cancel-race or timeout probabilities. No significance, confidence interval, pooling, formal advancement or deployment is authorized.",
]


def require(ok):
    if not ok:
        raise ValueError("Fixed observed spot replication did not verify.")


def digest(value):
    import hashlib

    return hashlib.sha256(core.encoded(value)).hexdigest()


def source_paths():
    folder = core.ROOT / "research/decision_study"
    return {name: folder / name for name in SOURCES}


def load_journal(path, expected):
    return execution.journal(path, expected)


def extract(private, summary):
    """Audit the complete original batch, then allowlist public fields only."""
    private, summary = Path(private), Path(summary)
    require(not private.resolve().is_relative_to(core.ROOT))
    report = execution.read(summary / "validation.json")
    protocol = execution.read(summary / "protocol.json")
    paths = source_paths()
    sources = {k: core.sha(p) for k, p in paths.items()}
    require(
        report["source_sha256"] == sources
        and protocol == core.strict_json(validation.PROTOCOL.read_bytes())
    )
    require(report["status"] == "BATCH_COMPLETED" and report["quote_capture_fault"] is False)
    require([a["attempt"] for a in report["attempts"]] == [1, 2, 3])
    enrollment = private / "enrollment/events.jsonl"
    enrolled_hash = core.sha(enrollment)
    enrolled = load_journal(enrollment, enrolled_hash)
    require(len(enrolled) == 1 and enrolled[0]["kind"] == "frozen_before_capture")
    require(enrolled[0]["data"] == {"protocol": protocol, "sources_sha256": sources})
    require(all(core.sha(private / "enrollment" / name) == sha for name, sha in sources.items()))
    freeze = enrolled[0]["monotonic_ns"]
    tape = load_journal(private / "quotes/events.jsonl", report["private_quote_tape_sha256"])
    require(tape and all(r["kind"] in ("quote_request", "quote_receive") for r in tape))
    require(all(type(r["monotonic_ns"]) is int and r["monotonic_ns"] >= freeze for r in tape))
    require(all(a["monotonic_ns"] <= b["monotonic_ns"] for a, b in zip(tape, tape[1:])))
    quotes = [r for r in tape if r["kind"] == "quote_receive"]
    require(len(quotes) == report["received_quote_count"] and quotes)
    attempts = []
    clients, venue_orders, bills, trades = set(), set(), set(), set()
    previous_balance, previous_end = None, freeze
    checked = {
        enrollment: enrolled_hash,
        private / "quotes/events.jsonl": report["private_quote_tape_sha256"],
    }
    for item in report["attempts"]:
        number = item["attempt"]
        path = private / f"attempt-{number}/events.jsonl"
        rows = load_journal(path, item["private_journal_sha256"])
        checked[path] = item["private_journal_sha256"]
        require(item["status"] == "DEMO_SPOT_ROUND_TRIP")
        require(
            audit(path) == item["accounting_audit"]
            and item["accounting_audit"]["status"] == "RECONCILED"
        )
        require(validation.compare(path, quotes, protocol) == item["legs"])
        require(all(type(r["monotonic_ns"]) is int and r["monotonic_ns"] >= freeze for r in rows))
        require(all(a["monotonic_ns"] <= b["monotonic_ns"] for a, b in zip(rows, rows[1:])))
        require(rows[0]["monotonic_ns"] > previous_end)
        previous_end = rows[-1]["monotonic_ns"]
        initial = [r["data"] for r in rows if r["kind"] == "initial_available_balances"]
        terminal = [r["data"] for r in rows if r["kind"] == "terminal_available_balances"]
        require(len(initial) == len(terminal) == 1)
        opening_balance = {k: execution.dec(initial[0][k]) for k in ("BTC", "USDT")}
        require(previous_balance is None or opening_balance == previous_balance)
        previous_balance = {k: execution.dec(terminal[0][k]) for k in ("BTC", "USDT")}
        orders = []
        for intent in [r["data"] for r in rows if r["kind"] == "order_intent"]:
            cid = intent["clOrdId"]
            require(isinstance(cid, str) and cid and cid not in clients)
            clients.add(cid)
            sends = [r for r in rows if r["kind"] == "http_send" and r["data"]["clOrdId"] == cid]
            receives = [
                r for r in rows if r["kind"] == "http_receive" and r["data"]["clOrdId"] == cid
            ]
            states = [
                s
                for r in rows
                if r["kind"] == "order_status"
                for s in r["data"]
                if s.get("clOrdId") == cid
            ]
            require(len(sends) == len(receives) == 1 and states)
            state = states[-1]
            oid = state["ordId"]
            require(isinstance(oid, str) and oid and oid not in venue_orders)
            venue_orders.add(oid)
            family = "entry_fills" if intent["side"] == "buy" else "exit_fills"
            groups = [r["data"] for r in rows if r["kind"] == family]
            require(groups)
            fills = groups[-1]
            require(all(f["ordId"] == state["ordId"] for f in fills))
            for fill in fills:
                bill, trade = fill["billId"], (fill["instId"], fill["tradeId"])
                require(bill not in bills and trade not in trades)
                bills.add(bill)
                trades.add(trade)
            keys = ("side", "sz", "ordType", "instId", "tdMode") + (
                ("px",) if intent["side"] == "buy" else ("tgtCcy",)
            )
            orders.append(
                dict(
                    key=f"attempt-{number}-{intent['side']}",
                    intent={k: intent[k] for k in keys},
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
                net_balance_changes=item["accounting_audit"]["net_balance_changes"],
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
            created_at_utc=report["created_at_utc"],
            summary_sha256=core.sha(summary / "validation.json"),
            protocol_sha256=core.sha(summary / "protocol.json"),
            enrollment_sha256=enrolled_hash,
            quote_tape_sha256=report["private_quote_tape_sha256"],
            journal_sha256=[a["private_journal_sha256"] for a in report["attempts"]],
            source_sha256=sources,
            freeze_monotonic_ns=freeze,
            private_accounting_and_reference_rechecked=True,
            local_enrollment_only=True,
        ),
    )
    execution.evaluate(bundle)
    require(all(core.sha(p) == sha for p, sha in checked.items()))
    require(sources == {k: core.sha(p) for k, p in paths.items()})
    require(core.sha(summary / "validation.json") == bundle["provenance"]["summary_sha256"])
    require(core.sha(summary / "protocol.json") == bundle["provenance"]["protocol_sha256"])
    return bundle


def methods():
    return {
        **execution.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
        str(Path(brief.__file__).relative_to(core.ROOT)): core.sha(Path(brief.__file__)),
    }


def calculate(bundle):
    require(digest(bundle) == OBSERVATIONS_SHA256)
    p = bundle["provenance"]
    stamp = datetime.fromisoformat(p["created_at_utc"])
    require(stamp.utcoffset() is not None and stamp.utcoffset().total_seconds() == 0)
    require(p["source_sha256"] == {k: core.sha(v) for k, v in source_paths().items()})
    require(
        p["local_enrollment_only"] is True
        and p["private_accounting_and_reference_rechecked"] is True
    )
    require(
        type(p["freeze_monotonic_ns"]) is int
        and p["freeze_monotonic_ns"] < min(q["monotonic_ns"] for q in bundle["quotes"])
    )
    before = methods()
    old, new = execution.published(), execution.evaluate(bundle)
    require(old["accounting_reconciled"] and new["accounting_reconciled"])
    require(new["completed_round_trips"] == 3 and new["observed_orders"] == 6)
    require(before == methods())
    zero = execution.dec("0")
    opening_notional = sum(
        (
            execution.dec(f["fillSz"]) * execution.dec(f["fillPx"])
            for a in bundle["attempts"]
            for o in a["orders"]
            if o["intent"]["side"] == "buy"
            for f in o["fills"]
        ),
        zero,
    )
    totals = dict(
        opening_fill_notional_usdt=str(opening_notional),
        cash_change_usdt=str(
            sum((execution.dec(v["USDT"]) for v in new["native_balance_changes"]), zero)
        ),
        residual_btc=str(
            sum((execution.dec(v["BTC"]) for v in new["native_balance_changes"]), zero)
        ),
        signed_fee_changes={
            ccy: str(
                sum(
                    (
                        execution.dec(f["fee"])
                        for a in bundle["attempts"]
                        for o in a["orders"]
                        for f in o["fills"]
                        if f["feeCcy"] == ccy
                    ),
                    zero,
                )
            )
            for ccy in ("BTC", "USDT")
        },
    )
    return dict(
        kind="OBSERVED_CASH_SPOT_REPEAT_V1",
        conclusion="DESCRIPTIVE_EXECUTION_CHECK_ONLY",
        decision="DO_NOT_DEPLOY",
        evidence_kind="redacted_observed_demo",
        observed_created_at_utc=p["created_at_utc"],
        previous_batch=old,
        later_batch=new,
        later_batch_totals=totals,
        observations_sha256=digest(bundle),
        previous_inventory_sha256=core.sha(execution.PUBLICATION / "checksums.json"),
        methods=before,
        later_observed_orders=6,
        orders_submitted_by_verifier=0,
        new_market_alpha_observations=0,
        private_account_authentication_repeated_by_public_verifier=False,
        independent_enrollment_authenticated=False,
        target_perpetual_execution_validated=False,
        latency_calibrated=False,
        formal_conclusion_authorized=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        limitations=list(LIMITS),
    )


def render(r):
    def number(value):
        return "UNAVAILABLE" if value is None else f"{execution.dec(value):.6f}"

    text = "# Later observed cash-spot execution check\n\n**Three new demo round trips; perpetual validation remains unestablished. DO_NOT_DEPLOY.**\n\n"
    text += "The unchanged protocol was locally frozen before capture. The later batch completed all three attempts and reconciled fills, fees and native inventory/cash changes. Earlier and later batches remain separate.\n\n"
    text += "| Batch | Orders | Quotes | 50 ms evaluable errors | Mean signed price error (bps) | Max absolute error (bps) | Quantity / fee mismatches | HTTP RTT range (ms) |\n|---|---:|---:|---:|---:|---:|---|---|\n"
    for name, batch in (
        ("Earlier retained", r["previous_batch"]),
        ("Later observed", r["later_batch"]),
    ):
        ref = next(c for c in batch["assumed_delay_sensitivity"] if c["assumed_delay_ms"] == 50)
        rt = batch["local_http_round_trip_ms"]
        text += f"| {name} | {batch['observed_orders']} | {batch['quote_snapshots']} | {ref['evaluable_price_errors']} | {number(ref['mean_signed_error_bps'])} | {number(ref['maximum_absolute_error_bps'])} | {ref['quantity_mismatch_orders']} / {ref['fee_mismatch_orders']} | {rt['minimum']:.3f}–{rt['maximum']:.3f} |\n"
    totals = r["later_batch_totals"]
    text += f"\nLater batch opening filled notional: **{totals['opening_fill_notional_usdt']} USDT**. Net cash change: **{totals['cash_change_usdt']} USDT**; residual inventory: **{totals['residual_btc']} BTC**. Signed native fee changes: BTC {totals['signed_fee_changes']['BTC']}, USDT {totals['signed_fee_changes']['USDT']}. These are execution-rehearsal cash flows, not strategy returns.\n\n"
    text += "\n## All fixed delay sensitivities for the later batch\n\n| Assumed delay (ms) | Evaluable / submitted | Mean signed error (bps) | Max absolute error (bps) | Cutoffs after HTTP response |\n|---|---|---:|---:|---:|\n"
    for c in r["later_batch"]["assumed_delay_sensitivity"]:
        text += f"| {c['assumed_delay_ms']} | {c['evaluable_price_errors']} / {c['submitted_orders']} | {number(c['mean_signed_error_bps'])} | {number(c['maximum_absolute_error_bps'])} | {c['cutoffs_after_observed_http_response']} |\n"
    text += "\n## Interpretation\n\nA reconciled ledger is not exact fill prediction. Any price discrepancy remains an observed error; no acceptance tolerance was preregistered and none is fitted afterward. Zero quantity/fee errors do not establish market calibration. Preserve both batches and require target-matched, separately planned execution evidence.\n\n"
    text += "\n".join("- " + s for s in LIMITS) + "\n"
    return text, brief.html_document(text)


def write(bundle, out):
    out = permitted(out)
    require(not out.exists())
    r = calculate(bundle)
    out.mkdir(parents=True)
    core.save(out / "observations.json", bundle)
    core.save(out / "result.json", r)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(out):
    out = permitted(out)
    names = {"observations.json", "result.json", "README.md", "report.html"}
    require(out.is_dir() and {p.name for p in out.iterdir()} == names | {"checksums.json"})
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(execution.read(out / "checksums.json") == {n: core.sha(out / n) for n in names})
    bundle = execution.read(out / "observations.json")
    require(core.sha(out / "observations.json") == OBSERVATIONS_SHA256)
    r = calculate(bundle)
    require(execution.read(out / "result.json") == r)
    md, page = render(r)
    require((out / "README.md").read_text() == md and (out / "report.html").read_text() == page)
    return r


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("export", "verify", "audit-private"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--private-root", type=Path)
    parser.add_argument("--summary", type=Path)
    a = parser.parse_args(argv)
    try:
        if a.mode == "verify":
            require(a.private_root is None and a.summary is None)
            verify(a.out)
        else:
            require(a.private_root is not None and a.summary is not None)
            bundle = extract(a.private_root, a.summary)
            if a.mode == "export":
                write(bundle, a.out)
            else:
                verify(a.out)
                require(execution.read(a.out / "observations.json") == bundle)
        print("VERIFIED_SCOPED_SPOT_CHECK; no perpetual or deployment clearance.")
        return 0
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, DemoError):
        print("BLOCKED_SPOT_REPEAT: source, accounting or publication did not verify.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

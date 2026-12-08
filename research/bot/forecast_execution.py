"""Matched, conditional taker economics of completed supplied forecast comparisons."""

import argparse
from base64 import b64decode
import csv
from decimal import Decimal, localcontext
import html
import io
import math
from pathlib import Path

from research.bot import core, forecast_packet, design_restore

KIND = "MATCHED_FORECAST_EXECUTION_V1"
MAX_QUOTES = 2000000
FIELDS = (
    "opportunity_id",
    "decision_time_ms",
    "quote_status",
    "missing_reason",
    "decision_quote_time_ms",
    "decision_bid",
    "decision_ask",
    "entry_quote_time_ms",
    "entry_bid",
    "entry_ask",
    "entry_bid_size",
    "entry_ask_size",
    "exit_quote_time_ms",
    "exit_bid",
    "exit_ask",
    "exit_bid_size",
    "exit_ask_size",
)
PLAN_FIELDS = {
    "schema_version",
    "quantity_base",
    "fee_bps_per_fill",
    "threshold_bps",
    "delay_ms",
    "max_quote_age_ms",
}
LIMITS = [
    "Retrospective supplied-evidence diagnostic. Settings are byte-bound for replay, not authenticated as chosen before outcomes were inspected. No parameter selection or statistical inference is performed.",
    "Both forecasts use the same fixed sign/threshold policy, quantity, quotes, latency and fees. Zero is the do-nothing control. Lower forecast error does not imply positive decision value.",
    "Horizon is measured from decision, not arrival. Labels must equal decision-mid to exit-mid returns within 0.00001 bps. Matching identities, declared clocks and hashes do not authenticate source provenance or actual information delivery.",
    "Each opportunity is an independent hypothetical round trip with identical base quantity. Opportunities may overlap. Sums are diagnostic utilities, not a funded portfolio, return, Sharpe ratio, capacity estimate or actual execution P&L.",
    "Displayed BBO depth is only a necessary condition. No competition, replenishment, market impact or actual fill probability is identified. Missing, stale or insufficient-depth evidence is unknown utility, never a zero-cost rejected trade or a silently dropped loss.",
    "Gross utility already includes both spread crossings in bid/ask prices; commissions are deducted once on each fill's own notional. Funding, borrowing, extra slippage and other costs are not modeled. Net is conditional on these omissions.",
    "All declared opportunities remain. Full eligible means are withheld if either active policy has unknown utility. Excluded forecast rows and missing quote coverage block a complete-evidence disposition, even when both policies abstain.",
    "A positive incremental difference can coexist with losses against doing nothing. No result authorizes advancement, orders, deployment or changes to the original forecast verdict.",
]


def require(ok):
    if not ok:
        raise ValueError("Invalid matched forecast execution evidence")


def number(value, lower=Decimal(0), upper=Decimal("1e15")):
    require(type(value) is str and 0 < len(value) <= 80 and value.strip() == value)
    n = Decimal(value)
    require(n.is_finite() and lower <= n <= upper)
    return n


def integer(value):
    require(type(value) is str and value.isascii() and value.isdecimal() and len(value) <= 16)
    n = int(value)
    require(0 <= n <= 9007199254740991)
    return n


def methods():
    return {
        **forecast_packet.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
    }


def action(prediction, threshold):
    return 1 if prediction >= threshold else (-1 if prediction <= -threshold else 0)


def utility(side, q, plan):
    if side == 0:
        return dict(
            action=0,
            status="ABSTAIN",
            gross_quote=0.0,
            fees_quote=0.0,
            net_quote=0.0,
            net_bps=0.0,
            gross_bps=0.0,
            fee_bps=0.0,
        )
    if isinstance(q, str):
        return dict(
            action=side,
            status=q,
            gross_quote=None,
            fees_quote=None,
            net_quote=None,
            net_bps=None,
            gross_bps=None,
            fee_bps=None,
        )
    entry = q["entry_ask"] if side == 1 else q["entry_bid"]
    exit_price = q["exit_bid"] if side == 1 else q["exit_ask"]
    entry_size = q["entry_ask_size"] if side == 1 else q["entry_bid_size"]
    exit_size = q["exit_bid_size"] if side == 1 else q["exit_ask_size"]
    quantity = Decimal(plan["quantity_base"])
    if min(entry_size, exit_size) < quantity:
        return utility(side, "UNKNOWN_INSUFFICIENT_DEPTH", plan)
    gross = quantity * side * (exit_price - entry)
    fees = quantity * (entry + exit_price) * Decimal(plan["fee_bps_per_fill"]) / 10000
    net = gross - fees
    reference = quantity * (q["decision_bid"] + q["decision_ask"]) / 2
    return dict(
        action=side,
        status="QUOTED_FULL_DEPTH",
        entry_price=float(entry),
        exit_price=float(exit_price),
        gross_quote=float(gross),
        fees_quote=float(fees),
        net_quote=float(net),
        net_bps=float(net / reference * 10000),
        gross_bps=float(gross / reference * 10000),
        fee_bps=float(fees / reference * 10000),
    )


def quoted(row, forecast, horizon, plan):
    status = row["quote_status"]
    if status == "MISSING":
        require(1 <= len(row["missing_reason"]) <= 200 and all(row[k] == "" for k in FIELDS[4:]))
        return "UNKNOWN_MISSING_QUOTES"
    require(status == "AVAILABLE" and row["missing_reason"] == "")
    q = {k: integer(row[k]) if k.endswith("_time_ms") else number(row[k]) for k in FIELDS[4:]}
    for prefix in ("decision", "entry", "exit"):
        require(0 < q[prefix + "_bid"] <= q[prefix + "_ask"])
    decision = integer(row["decision_time_ms"])
    times = dict(decision=decision, entry=decision + plan["delay_ms"], exit=decision + horizon)
    ages = [times[p] - q[p + "_quote_time_ms"] for p in times]
    require(all(age >= 0 for age in ages))  # Future quotes are integrity errors, not stale inputs.
    if max(ages) > plan["max_quote_age_ms"]:
        return "UNKNOWN_STALE_QUOTES"
    decision_mid = (q["decision_bid"] + q["decision_ask"]) / 2
    exit_mid = (q["exit_bid"] + q["exit_ask"]) / 2
    target = (exit_mid / decision_mid - 1) * 10000
    require(abs(target - number(forecast["target_bps"], Decimal("-1e15"))) <= Decimal("0.00001"))
    return q


def analyze(packet_bytes, quote_bytes, metadata_bytes, plan_bytes):
    """Validate sources before producing descriptive policy utilities; no account APIs."""
    try:
        require(type(quote_bytes) is bytes and 0 < len(quote_bytes) <= MAX_QUOTES)
        require(type(metadata_bytes) is bytes and 0 < len(metadata_bytes) <= 65536)
        require(type(plan_bytes) is bytes and 0 < len(plan_bytes) <= 4096)
        before = methods()
        verified = forecast_packet.replay(packet_bytes)
        packet = core.strict_json(packet_bytes)
        forecast_bytes = b64decode(packet["inputs"]["csv_base64"], validate=True)
        meta = core.strict_json(b64decode(packet["inputs"]["metadata_base64"], validate=True))
        quote_meta = core.strict_json(metadata_bytes)
        require(
            design_restore.equivalent(
                quote_meta,
                dict(
                    schema_version=1,
                    forecast_csv_sha256=forecast_packet.digest(forecast_bytes),
                    instrument=meta["instrument"],
                    clock=meta["clock"],
                    evidence_kind=meta["evidence_kind"],
                    horizon_ms=meta["horizon_ms"],
                    quantity_unit="base_asset",
                ),
            )
        )
        plan = core.strict_json(plan_bytes)
        require(
            type(plan) is dict
            and set(plan) == PLAN_FIELDS
            and type(plan["schema_version"]) is int
            and plan["schema_version"] == 1
        )
        require(number(plan["quantity_base"], upper=Decimal("1e6")) > 0)
        number(plan["fee_bps_per_fill"], upper=Decimal(10000))
        threshold = number(plan["threshold_bps"], upper=Decimal("1e6"))
        require(threshold > 0)
        for key in ("delay_ms", "max_quote_age_ms"):
            require(type(plan[key]) is int and 0 < plan[key] <= 60000)
        horizon = meta["horizon_ms"]
        require(plan["delay_ms"] < horizon)
        forecasts = list(csv.DictReader(io.StringIO(forecast_bytes.decode("utf-8-sig"))))
        reader = csv.DictReader(io.StringIO(quote_bytes.decode("utf-8-sig"), newline=""))
        require(reader.fieldnames == list(FIELDS))
        rows = []
        observed_quotes = {}
        for i, row in enumerate(reader):
            require(
                i < len(forecasts)
                and set(row) == set(FIELDS)
                and all(type(v) is str for v in row.values())
            )
            f = forecasts[i]
            require(
                row["opportunity_id"] == f["opportunity_id"]
                and row["decision_time_ms"] == f["decision_time_ms"]
            )
            base = dict(
                opportunity_id=f["opportunity_id"], decision_time_ms=int(f["decision_time_ms"])
            )
            if f["eligible"] == "0":
                require(
                    row["quote_status"] == "EXCLUDED"
                    and row["missing_reason"] == f["exclusion_reason"]
                    and all(row[k] == "" for k in FIELDS[4:])
                )
                rows.append(dict(**base, status="FORECAST_EXCLUDED", policies=None))
                continue
            with localcontext() as ctx:
                ctx.prec = 40
                q = quoted(row, f, horizon, plan)
                # Reused quote timestamps cannot describe contradictory books.
                if row["quote_status"] == "AVAILABLE":
                    for prefix in ("decision", "entry", "exit"):
                        stamp = integer(row[prefix + "_quote_time_ms"])
                        values = {
                            side: Decimal(row[prefix + "_" + side]) for side in ("bid", "ask")
                        }
                        if prefix != "decision":
                            values.update(
                                {
                                    side + "_size": Decimal(row[prefix + "_" + side + "_size"])
                                    for side in ("bid", "ask")
                                }
                            )
                        previous = observed_quotes.setdefault(stamp, {})
                        require(
                            all(
                                key not in previous or previous[key] == value
                                for key, value in values.items()
                            )
                        )
                        previous.update(values)
                policies = {
                    p: utility(action(Decimal(f[p + "_prediction_bps"]), threshold), q, plan)
                    for p in ("baseline", "candidate")
                }
            rows.append(
                dict(
                    **base, status=q if isinstance(q, str) else "MATCHED_QUOTES", policies=policies
                )
            )
        require(len(rows) == len(forecasts) and len(rows) > 0)
        eligible = [r for r in rows if r["policies"] is not None]
        paired = [
            r for r in eligible if all(p["net_quote"] is not None for p in r["policies"].values())
        ]
        complete = len(paired) == len(eligible) and bool(eligible)
        summaries = {}
        for name in ("baseline", "candidate"):
            known = [
                r["policies"][name]
                for r in eligible
                if r["policies"][name]["net_quote"] is not None
            ]
            summaries[name] = dict(
                active_opportunities=sum(r["policies"][name]["action"] != 0 for r in eligible),
                known_utilities=len(known),
                unknown_utilities=len(eligible) - len(known),
                known_net_sum_quote=math.fsum(p["net_quote"] for p in known),
                mean_net_bps=math.fsum(r["policies"][name]["net_bps"] for r in paired) / len(paired)
                if complete
                else None,
            )
            for measure in ("gross_bps", "fee_bps"):
                summaries[name]["mean_" + measure] = (
                    math.fsum(r["policies"][name][measure] for r in paired) / len(paired)
                    if complete
                    else None
                )
        summaries["do_nothing"] = dict(
            mean_net_bps=0.0, mean_gross_bps=0.0, mean_fee_bps=0.0, active_opportunities=0
        )
        delta = (
            math.fsum(
                r["policies"]["candidate"]["net_bps"] - r["policies"]["baseline"]["net_bps"]
                for r in paired
            )
            / len(paired)
            if complete
            else None
        )
        evidence_complete = (
            complete
            and len(eligible) == len(rows)
            and all(r["status"] == "MATCHED_QUOTES" for r in rows)
        )
        disposition = "INCOMPLETE_MATCHED_EVIDENCE"
        if evidence_complete:
            disposition = (
                "NO_OBSERVED_INCREMENTAL_VALUE"
                if delta <= 0
                else (
                    "INCREMENTAL_BUT_NONPOSITIVE_VS_ABSTAIN"
                    if summaries["candidate"]["mean_net_bps"] <= 0
                    else "POSITIVE_CONDITIONAL_QUOTED_VALUE_ONLY"
                )
            )
        require(before == methods())
        return dict(
            schema_version=1,
            kind=KIND,
            disposition=disposition,
            evidence_kind=verified["evidence_kind"],
            original_forecast_verdict=verified["conclusion"],
            instrument=meta["instrument"],
            clock=meta["clock"],
            horizon_ms=horizon,
            plan=plan,
            source_sha256={
                k: forecast_packet.digest(v)
                for k, v in dict(
                    packet=packet_bytes,
                    quotes=quote_bytes,
                    quote_metadata=metadata_bytes,
                    plan=plan_bytes,
                ).items()
            },
            methods=methods(),
            total_opportunities=len(rows),
            eligible_opportunities=len(eligible),
            excluded_opportunities=len(rows) - len(eligible),
            paired_known_utilities=len(paired),
            unknown_paired_utilities=len(eligible) - len(paired),
            complete_quote_evidence=evidence_complete,
            policies=summaries,
            mean_paired_incremental_bps=delta,
            opportunities=rows,
            statistical_inference_performed=False,
            actual_fills_validated=False,
            new_market_observations=0,
            account_actions_performed=0,
            formal_conclusion_authorized=False,
            research_advancement_authorized=False,
            deployment_authorized=False,
            limitations=list(LIMITS),
        )
    except (
        core.StudyError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        UnicodeError,
        csv.Error,
        RecursionError,
    ):
        raise core.StudyError(
            "BLOCKED_FORECAST_EXECUTION",
            "Matched identities, full calendars, causal quotes, matching targets and valid settings are required. No economic result is issued.",
        ) from None


def render(r):
    text = f"# Matched forecast execution diagnostic\n\n**{r['disposition']}**\n\n"
    text += f"Evidence: {r['evidence_kind']}. Original forecast verdict: {r['original_forecast_verdict']}.\n\n"
    text += f"Total opportunities: {r['total_opportunities']}; eligible: {r['eligible_opportunities']}; paired utilities known: {r['paired_known_utilities']}; unknown: {r['unknown_paired_utilities']}.\n\n"
    text += "| Fixed policy | Active opportunities | Gross bps | Fee bps | Net bps / eligible opportunity |\n|---|---:|---:|---:|---:|\n"
    for name, p in r["policies"].items():
        v = "WITHHELD" if p["mean_net_bps"] is None else f"{p['mean_net_bps']:.6f}"
        gross = "WITHHELD" if p["mean_gross_bps"] is None else f"{p['mean_gross_bps']:.6f}"
        fee = "WITHHELD" if p["mean_fee_bps"] is None else f"{p['mean_fee_bps']:.6f}"
        text += f"| {name} | {p['active_opportunities']} | {gross} | {fee} | {v} |\n"
    delta = (
        "WITHHELD"
        if r["mean_paired_incremental_bps"] is None
        else f"{r['mean_paired_incremental_bps']:.6f}"
    )
    text += f"\nPaired candidate minus baseline: {delta} bps / eligible opportunity.\n\n"
    text += "All bps use the same quantity × decision midpoint denominator per opportunity. Costs use each fill's own notional. Exit occurs at decision + horizon.\n\n"
    text += "\n".join("- " + s for s in LIMITS) + "\n"
    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Matched forecast execution</title><style>body{max-width:70em;margin:2em auto;padding:0 1em;font:16px system-ui}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><pre>'
        + html.escape(text)
        + "</pre></html>"
    )
    return text, page


FILES = dict(
    packet="packet.json",
    quotes="quotes.csv",
    quote_metadata="quote-metadata.json",
    plan="plan.json",
)


def read(path, limit):
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= limit)
    raw = path.read_bytes()
    require(len(raw) <= limit)
    return raw


def write(inputs, out):
    r = analyze(inputs["packet"], inputs["quotes"], inputs["quote_metadata"], inputs["plan"])
    out = Path(out).resolve()
    require(not out.exists())
    # Original bytes may be private. Supplied evidence never writes into the checkout.
    forecast_packet.permitted(out, r["evidence_kind"])
    out.mkdir(parents=True, mode=0o700)
    for key, name in FILES.items():
        (out / name).write_bytes(inputs[key])
    core.save(out / "result.json", r)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(out):
    try:
        out = Path(out)
        require(out.is_dir() and not out.is_symlink())
        expected = set(FILES.values()) | {
            "result.json",
            "README.md",
            "report.html",
            "checksums.json",
        }
        require({p.name for p in out.iterdir()} == expected)
        limits = dict(
            packet=forecast_packet.MAX_PACKET_BYTES,
            quotes=MAX_QUOTES,
            quote_metadata=65536,
            plan=4096,
        )
        inputs = {k: read(out / name, limits[k]) for k, name in FILES.items()}
        r = analyze(inputs["packet"], inputs["quotes"], inputs["quote_metadata"], inputs["plan"])
        require(design_restore.equivalent(core.strict_json(read(out / "result.json", 20000000)), r))
        md, page = render(r)
        require(
            read(out / "README.md", 65536).decode() == md
            and read(out / "report.html", 65536).decode() == page
        )
        hashes = {name: core.sha(out / name) for name in expected - {"checksums.json"}}
        require(
            design_restore.equivalent(core.strict_json(read(out / "checksums.json", 65536)), hashes)
        )
        return r
    except (core.StudyError, OSError, ValueError, KeyError, TypeError, UnicodeError):
        raise core.StudyError(
            "BLOCKED_FORECAST_EXECUTION",
            "Saved sources and all recomputed economic outputs must verify.",
        ) from None


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    for key in FILES:
        run.add_argument("--" + key.replace("_", "-"), type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    check = commands.add_parser("verify")
    check.add_argument("--out", type=Path, required=True)
    a = cli.parse_args(argv)
    try:
        if a.command == "verify":
            r = verify(a.out)
        else:
            limits = dict(
                packet=forecast_packet.MAX_PACKET_BYTES,
                quotes=MAX_QUOTES,
                quote_metadata=65536,
                plan=4096,
            )
            r = write({k: read(getattr(a, k), limit) for k, limit in limits.items()}, a.out)
        print(r["disposition"] + "; conditional quoted utility only; no deployment authorized.")
        return 0
    except (core.StudyError, OSError, ValueError, KeyError, TypeError):
        print(
            "BLOCKED_FORECAST_EXECUTION: valid matched evidence and a fresh private output directory are required."
        )
        return 2


def from_upload(value):
    """Bounded in-memory workbench intake; bytes are not retained by this endpoint."""
    try:
        limits = dict(
            packet=forecast_packet.MAX_PACKET_BYTES,
            quotes=MAX_QUOTES,
            quote_metadata=65536,
            plan=4096,
        )
        require(type(value) is dict and set(value) == {k + "_base64" for k in limits})
        inputs = {}
        for key, limit in limits.items():
            text = value[key + "_base64"]
            require(type(text) is str and 0 < len(text) <= 4 * ((limit + 2) // 3))
            inputs[key] = b64decode(text, validate=True)
            require(0 < len(inputs[key]) <= limit)
        return analyze(inputs["packet"], inputs["quotes"], inputs["quote_metadata"], inputs["plan"])
    except (core.StudyError, ValueError, TypeError, KeyError, RecursionError):
        raise core.StudyError(
            "BLOCKED_FORECAST_EXECUTION",
            "Upload the four bounded matched input files. No economic result is issued.",
        ) from None


if __name__ == "__main__":
    raise SystemExit(main())

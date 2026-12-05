"""Paired keep/cancel economics over a finite, shared set of supplied scenarios."""

import argparse
from decimal import Decimal
from html import escape
import math
from pathlib import Path

from research import maker_opportunity
from research.bot import core, maker_lifecycle

PUBLICATION = core.ROOT / "reports/maker_policy_20261205"
EXAMPLE = Path(__file__).with_name("examples") / "maker-policy-synthetic.json"
POLICIES = ("always_keep", "local", "candidate")
require = maker_lifecycle.require
LIMIT = 4_000_000


def numeric(value, low=None, high=None):
    decimal = maker_lifecycle.number(value)
    result = float(decimal)
    # Distinct accepted price levels must not collapse in the float FIFO mechanism.
    require(Decimal(str(result)) == decimal)
    require((low is None or result >= low) and (high is None or result <= high))
    return result


def integer(value, low=0, high=1_000_000):
    require(type(value) is int and low <= value <= high)
    return value


def evaluate(bundle):
    require(
        isinstance(bundle, dict)
        and set(bundle)
        == {
            "schema_version",
            "family",
            "evidence_kind",
            "instrument",
            "quantity_unit",
            "quote_currency",
            "calendar",
            "horizon_ms",
            "max_endpoint_quote_age_ms",
            "minimum_incremental_bps",
            "scenarios",
            "opportunities",
        }
    )
    require(type(bundle["schema_version"]) is int and bundle["schema_version"] == 1)
    require(bundle["family"] == "maker_policy_scenarios_v1")
    require(bundle["evidence_kind"] in ("synthetic", "user_supplied_counterfactual"))
    require(bundle["instrument"] in ("BTC-USDT", "BTC-USDT-SWAP"))
    require(bundle["quantity_unit"] == "BTC" and bundle["quote_currency"] == "USDT")
    cal = bundle["calendar"]
    require(isinstance(cal, dict) and set(cal) == {"start_ms", "end_ms", "grid_ms"})
    start, end, grid = (integer(cal[k], high=2**63 - 1) for k in ("start_ms", "end_ms", "grid_ms"))
    require(grid > 0 and end > start and (end - start) % grid == 0)
    n = (end - start) // grid
    require(0 < n <= 1000)
    horizon = integer(bundle["horizon_ms"], 1, 60_000)
    max_age = integer(bundle["max_endpoint_quote_age_ms"], 0, horizon)
    hurdle = numeric(bundle["minimum_incremental_bps"], 0, 10000)
    scenarios = bundle["scenarios"]
    require(isinstance(scenarios, list) and 0 < len(scenarios) <= 10)
    ids = []
    for s in scenarios:
        require(
            isinstance(s, dict)
            and set(s)
            == {
                "id",
                "queue_ahead_fraction",
                "cancellation_ahead_fraction",
                "effective_cancel_delay_ms",
                "trade_before_cancel",
                "maker_fee_bps_charge",
                "cancel_request_cost_bps",
            }
        )
        ids.append(maker_lifecycle.identifier(s["id"]))
        numeric(s["queue_ahead_fraction"], 0, 1)
        numeric(s["cancellation_ahead_fraction"], 0, 1)
        numeric(s["maker_fee_bps_charge"], -100, 100)
        numeric(s["cancel_request_cost_bps"], 0, 1000)
        require(type(s["trade_before_cancel"]) is bool)
        if s["effective_cancel_delay_ms"] is not None:
            integer(s["effective_cancel_delay_ms"])
    require(len(set(ids)) == len(ids))
    rows = bundle["opportunities"]
    require(isinstance(rows, list) and len(rows) == n)
    seen, validated, total_events = set(), [], 0
    for index, row in enumerate(rows):
        require(
            isinstance(row, dict)
            and set(row)
            == {
                "opportunity_id",
                "decision_time_ms",
                "feature_cutoff_ms",
                "side",
                "quoted_price_usdt",
                "requested_qty_btc",
                "displayed_depth_btc",
                "coverage_end_offset_ms",
                "endpoint_mid_usdt",
                "endpoint_quote_age_ms",
                "local_action",
                "candidate_action",
                "events",
            }
        )
        oid = maker_lifecycle.identifier(row["opportunity_id"])
        require(oid not in seen)
        seen.add(oid)
        require(integer(row["decision_time_ms"], high=2**63 - 1) == start + index * grid)
        require(integer(row["feature_cutoff_ms"], high=2**63 - 1) <= row["decision_time_ms"])
        require(
            row["side"] in ("bid", "ask")
            and row["local_action"] in ("KEEP", "CANCEL")
            and row["candidate_action"] in ("KEEP", "CANCEL")
        )
        price, quantity = (
            numeric(row["quoted_price_usdt"], 1e-12),
            numeric(row["requested_qty_btc"], 1e-8),
        )
        depth = numeric(row["displayed_depth_btc"], 0)
        coverage = (
            None
            if row["coverage_end_offset_ms"] is None
            else integer(row["coverage_end_offset_ms"])
        )
        mid = None if row["endpoint_mid_usdt"] is None else numeric(row["endpoint_mid_usdt"], 1e-12)
        age = (
            None if row["endpoint_quote_age_ms"] is None else integer(row["endpoint_quote_age_ms"])
        )
        raw_events = row["events"]
        require(isinstance(raw_events, list))
        total_events += len(raw_events)
        require(total_events <= 50_000 and total_events * len(scenarios) <= 200_000)
        events, previous = [], -1
        for event in raw_events:
            require(isinstance(event, dict) and event.get("kind") in ("trade", "queue_cancel"))
            side_field = "aggressor" if event["kind"] == "trade" else "side"
            require(
                set(event)
                == {"kind", "local_ts", "price", "quantity_btc", "quantity_unit", side_field}
            )
            require(event["quantity_unit"] == "BTC")
            require(
                event[side_field]
                in (("buy", "sell") if side_field == "aggressor" else ("bid", "ask"))
            )
            t = integer(event["local_ts"])
            require(t >= previous and (coverage is None or t <= coverage))
            previous = t
            events.append(
                dict(
                    event,
                    price=numeric(event["price"], 1e-12),
                    quantity_btc=numeric(event["quantity_btc"], 1e-8),
                )
            )
        validated.append(
            dict(
                row=row,
                price=price,
                quantity=quantity,
                depth=depth,
                mid=mid,
                events=events,
                covered=coverage is not None
                and coverage >= horizon
                and mid is not None
                and age is not None
                and age <= max_age,
            )
        )
    missing = sum(not r["covered"] for r in validated)
    worlds = []
    for s in scenarios:
        utilities = {p: [] for p in POLICIES}
        parts = {
            control: {
                key: []
                for key in (
                    "avoided_adverse_bps",
                    "missed_profitable_bps",
                    "cancel_request_cost_bps",
                )
            }
            for control in ("local", "always_keep")
        }
        for v in validated:
            if not v["covered"]:
                continue
            row, price, qty = v["row"], v["price"], v["quantity"]
            delay = s["effective_cancel_delay_ms"]
            outcome = maker_opportunity.compare_cancel(
                v["events"],
                side=row["side"],
                price=price,
                quantity_btc=qty,
                queue_ahead_btc=v["depth"] * numeric(s["queue_ahead_fraction"]),
                cancel_request_ms=0,
                cancel_latency_ms=horizon + 1 if delay is None else delay,
                horizon_ms=horizon,
                coverage_end_ms=row["coverage_end_offset_ms"],
                future_mid=v["mid"],
                maker_fee_bps=numeric(s["maker_fee_bps_charge"]),
                cancellation_ahead_fraction=numeric(s["cancellation_ahead_fraction"]),
                trade_before_cancel=s["trade_before_cancel"],
            )
            notional = price * qty
            cost = notional * numeric(s["cancel_request_cost_bps"]) / 10000
            keep = outcome["keep"]["mark_to_mid_usdt"]
            cancel_before_cost = outcome["cancel"]["mark_to_mid_usdt"]
            lost_value = keep - cancel_before_cost
            avoided, missed = max(-lost_value, 0), max(lost_value, 0)
            actions = dict(
                always_keep="KEEP", local=row["local_action"], candidate=row["candidate_action"]
            )
            values = {
                p: keep if a == "KEEP" else cancel_before_cost - cost for p, a in actions.items()
            }
            for policy in POLICIES:
                utilities[policy].append(values[policy] / notional * 10000)
            for control in parts:
                direction = int(actions["candidate"] == "CANCEL") - int(
                    actions[control] == "CANCEL"
                )
                components = dict(
                    avoided_adverse_bps=direction * avoided / notional * 10000,
                    missed_profitable_bps=-direction * missed / notional * 10000,
                    cancel_request_cost_bps=-direction * cost / notional * 10000,
                )
                require(
                    math.isclose(
                        math.fsum(components.values()),
                        (values["candidate"] - values[control]) / notional * 10000,
                        rel_tol=1e-9,
                        abs_tol=1e-9,
                    )
                )
                for key, value in components.items():
                    parts[control][key].append(value)
        means = None if missing else {p: math.fsum(values) / n for p, values in utilities.items()}
        comparisons = (
            None
            if missing
            else {
                control: dict(
                    mean_incremental_bps=math.fsum(
                        a - b for a, b in zip(utilities["candidate"], utilities[control])
                    )
                    / n,
                    attribution={
                        key: math.fsum(values) / n for key, values in parts[control].items()
                    },
                )
                for control in parts
            }
        )
        worlds.append(
            dict(
                id=s["id"],
                assumptions=s,
                covered_opportunities=n - missing,
                policy_mean_marked_utility_bps=means,
                comparisons=comparisons,
            )
        )
    envelope = (
        None
        if missing
        else {
            control: dict(
                lower=min(w["comparisons"][control]["mean_incremental_bps"] for w in worlds),
                upper=max(w["comparisons"][control]["mean_incremental_bps"] for w in worlds),
            )
            for control in ("local", "always_keep")
        }
    )
    passing = (
        None
        if missing
        else sum(
            all(
                w["comparisons"][c]["mean_incremental_bps"] > hurdle
                for c in ("local", "always_keep")
            )
            for w in worlds
        )
    )
    finding = (
        "INSUFFICIENT_EVIDENCE"
        if missing
        else "POSITIVE_ON_SUPPLIED_SCENARIOS_ONLY"
        if passing == len(worlds)
        else "NO_SUPPLIED_SCENARIO_CLEARS_BOTH_CONTROLS"
        if passing == 0
        else "ASSUMPTION_SENSITIVE"
    )
    return dict(
        status="SYNTHETIC_MECHANICS_ONLY"
        if bundle["evidence_kind"] == "synthetic"
        else "CONDITIONAL_SCENARIO_EVALUATION",
        scenario_finding=finding,
        instrument=bundle["instrument"],
        evidence_kind=bundle["evidence_kind"],
        total_opportunities=n,
        missing_valuation_opportunities=missing,
        scenarios=worlds,
        incremental_scenario_envelope_bps=envelope,
        minimum_incremental_bps=hurdle,
        scenarios_clearing_both_controls=passing,
        denominator="Equal-opportunity mean; each utility divided by that opportunity's requested quote notional",
        scope="Conditional marked inventory utility on the same supplied exogenous tape and joint scenarios. Not realized trading PnL, exhaustive identified bounds, a confidence interval, empirical maker savings or an approved study. Independent hypothetical opportunities, not a self-financing portfolio. Initial quote placement, source/feature authenticity, market impact, funding, margin, liquidation and production fill calibration remain unestablished.",
        models_fitted=False,
        statistical_inference_performed=False,
        identified_bounds_established=False,
        economic_value_established=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        new_observations_acquired=0,
        orders_submitted=0,
    )


def methods():
    return dict(
        evaluator=core.sha(Path(__file__)),
        mechanism=core.sha(Path(maker_opportunity.__file__)),
        schema=core.sha(Path(maker_lifecycle.__file__)),
    )


def render(result):
    text = (
        "# Paired maker policy scenario economics\n\n**"
        + result["scenario_finding"]
        + "**\n\n"
        + result["scope"]
        + "\n\n"
    )
    text += f"Evidence: {result['evidence_kind']}; instrument: {result['instrument']}; declared opportunities: {result['total_opportunities']}; unavailable valuations: {result['missing_valuation_opportunities']}.\n\n"
    text += "| Joint scenario | Candidate − local (bps) | Candidate − always keep (bps) |\n|---|---:|---:|\n"
    for w in result["scenarios"]:
        values = (
            ["Unavailable"] * 2
            if w["comparisons"] is None
            else [
                f"{w['comparisons'][c]['mean_incremental_bps']:+.6f}"
                for c in ("local", "always_keep")
            ]
        )
        text += "| " + w["id"] + " | " + " | ".join(values) + " |\n"
    text += "\n| Joint scenario / control | Avoided adverse fills | Missed profitable fills | Cancel request costs |\n|---|---:|---:|---:|\n"
    for w in result["scenarios"]:
        if w["comparisons"] is not None:
            for control, comparison in w["comparisons"].items():
                values = [f"{value:+.6f}" for value in comparison["attribution"].values()]
                text += "| " + w["id"] + " / " + control + " | " + " | ".join(values) + " |\n"
    text += "\nAttribution is signed candidate minus control in bps per requested notional; fill value includes the declared maker fee or rebate. Positive incremental utility alone does not establish positive absolute utility.\n"
    text += (
        "\nAll scenarios and both controls are retained. Finite scenario envelopes are not identified bounds or statistical intervals. Missing valuation blocks all aggregate comparisons, not just the missing row. Fees apply to modeled filled notional; explicit cancel costs apply to requests even when ineffective.\n\n```json\n"
        + core.encoded(result).decode()
        + "```\n"
    )
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Maker policy economics</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def run(source, out):
    source, out = Path(source), Path(out)
    body, digest = maker_lifecycle.read_input(source)
    bundle = core.strict_json(body)
    if isinstance(bundle, dict) and bundle.get("evidence_kind") == "user_supplied_counterfactual":
        require(not out.resolve().is_relative_to(core.ROOT))
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "started.json", dict(source_sha256=digest, methods=methods()))
    try:
        result = evaluate(bundle)
        require(core.sha(source) == digest)
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        result = dict(
            status="BLOCKED_INTEGRITY",
            scenario_finding="BLOCKED_INTEGRITY",
            scope="Inputs did not verify; no partial aggregate is available.",
            evidence_kind="unverified",
            instrument="unverified",
            total_opportunities=None,
            missing_valuation_opportunities=None,
            scenarios=[],
            economic_value_established=False,
            deployment_authorized=False,
        )
    core.save(out / "result.json", result)
    text, html = render(result)
    (out / "report.md").write_text(text)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def verify(out, source):
    out = Path(out)
    require(not out.is_symlink() and out.is_dir())
    expected = {"started.json", "result.json", "report.md", "report.html"}
    require({p.name for p in out.iterdir()} == expected | {"checksums.json"})
    require(
        all(not p.is_symlink() and p.is_file() and p.stat().st_size <= LIMIT for p in out.iterdir())
    )
    inventory = core.strict_json((out / "checksums.json").read_bytes())
    require(
        set(inventory) == expected
        and all(core.sha(out / name) == h for name, h in inventory.items())
    )
    body, digest = maker_lifecycle.read_input(source)
    require(
        core.strict_json((out / "started.json").read_bytes())
        == dict(source_sha256=digest, methods=methods())
    )
    result = evaluate(core.strict_json(body))
    require(result == core.strict_json((out / "result.json").read_bytes()))
    text, html = render(result)
    require(text == (out / "report.md").read_text() and html == (out / "report.html").read_text())
    require(core.sha(Path(source)) == digest)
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
        print(result["scenario_finding"])
        return 2 if result["status"] == "BLOCKED_INTEGRITY" else 0
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        print("BLOCKED_INTEGRITY: Preserve the original bundle and use a fresh private output.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

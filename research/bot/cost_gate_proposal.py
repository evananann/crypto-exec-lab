"""Decision-input-only cost hurdle proposal; no new-policy outcome evaluation."""

import argparse
from base64 import b64decode
import csv
from decimal import Decimal
from fractions import Fraction
from html import escape
import io
from pathlib import Path

from research.bot import core, design_restore, released_execution as parent

SPEC = core.ROOT / "research/bot/examples/predecision-cost-gate-v1.json"
SPEC_SHA256 = "358e35c4a60715d5ece23a961546507d8d0b8c478925de7964660dde44489d5d"
PUBLICATION = core.ROOT / "reports/cost_gate_proposal_20261210"
INPUTS = {
    "decision_time_ms",
    "quote_available_ns",
    "feature_cutoff_ms",
    "bid",
    "ask",
    "prediction_bps",
}
FIELDS = (
    "day",
    "opportunity_id",
    "policy",
    "reference_action",
    "proposed_action",
    "status",
    "decision_time_ms",
    "quote_available_ns",
    "feature_cutoff_ms",
    "bid",
    "ask",
    "prediction_bps",
    "buy_hurdle_bps",
    "sell_hurdle_bps",
    "implied_net_bps",
    "net_numerator",
    "net_denominator",
)
LIMITS = [
    "Unregistered proposal motivated by already-inspected losses, not prospective registration, an improved strategy, a new holdout or independent validation. Original protocols, decisions and actions remain unchanged.",
    "The same rule and fee/spread assumptions apply to both forecasts. It uses a point forecast, current BBO and declared commission rate. A positive implied quote-model utility is conditional feasibility, not a calibrated expectation or evidence of a trading edge.",
    "Entry is assumed at the decision BBO with no price drift. Future absolute half-spread is assumed equal to the current half-spread. Actual 50 ms arrival prices, exit quotes, target returns and realized fees are never inputs to the action calculator. No hypothetical fill is executed.",
    "No uncertainty or extra-impact reserve is fitted: the illustrative margin is explicitly zero. Quantity is a reference base-asset amount, not a depth, venue-filter, inventory, funding, leverage or fill-probability guarantee.",
    "The parent artifact is reverified for provenance, including its old results, but the proposal audit projects only decision inputs into the calculator. New-policy P&L, markouts, avoided losses, performance rankings and statistical inference are not calculated.",
    "Original archived forecast eligibility depends on future label availability. This retained projection cannot reconstruct unavailable forecasts or establish a deployable online opportunity set. Exact decision-book admission times and original feature cutoffs are retained; actual model delivery and independent clocks remain unauthenticated.",
    "Only nonzero finite forecasts with valid decision quotes can be considered. Unavailable information has an unknown action, not an invented abstention. Unknown states and the do-nothing control remain in the full calendar.",
    "Buy and sell hurdles differ because expected entry and exit notionals differ. Decisions use exact rational signs and strictly positive net value; displayed decimal hurdles are rounded and never determine a boundary decision.",
    "Retained action changes are development mechanics, not economic evidence. A new finite test plan must declare untouched data, fair controls, full opportunities, costs and uncertainty before evaluation. No enrollment, automatic tuning, order submission or deployment is authorized.",
]


def require(ok):
    if not ok:
        raise ValueError("Cost-gate proposal did not verify")


def rational(text):
    require(type(text) is str and 0 < len(text) <= 80 and text.strip() == text)
    d = Decimal(text)
    require(
        d.is_finite() and -50 <= d.as_tuple().exponent <= 50 and d.copy_abs() <= Decimal("1e15")
    )
    return Fraction(d)


def specification():
    require(core.sha(SPEC) == SPEC_SHA256)
    return core.strict_json(SPEC.read_bytes())


def decide(inputs, fee_bps="5", minimum_net_bps="0", max_age_ms=2000):
    """No eligibility mask, target, arrival, exit, realized fee or P&L is accepted."""
    require(type(inputs) is dict and set(inputs) == INPUTS)
    for key in ("decision_time_ms", "quote_available_ns", "feature_cutoff_ms"):
        require(type(inputs[key]) is int and 0 <= inputs[key] <= 10**16)
    require(type(max_age_ms) is int and 0 < max_age_ms <= 60000)
    fee, minimum = rational(fee_bps), rational(minimum_net_bps)
    require(0 <= fee < 10000 and minimum >= 0)
    age = inputs["decision_time_ms"] * parent.NS - inputs["quote_available_ns"]
    require(age > 0 and inputs["feature_cutoff_ms"] <= inputs["decision_time_ms"])
    if age > max_age_ms * parent.NS:
        return dict(
            action=None,
            status="UNAVAILABLE_STALE_DECISION_QUOTE",
            buy_hurdle_bps=None,
            sell_hurdle_bps=None,
            implied_net_bps=None,
            net_numerator=None,
            net_denominator=None,
        )
    bid, ask, p = (rational(inputs[key]) for key in ("bid", "ask", "prediction_bps"))
    require(0 < bid <= ask)
    mid, half = (bid + ask) / 2, (ask - bid) / 2
    rate = fee / 10000
    spread_bps = (ask - bid) / mid * 10000
    buy = (spread_bps + 2 * fee + minimum) / (1 - rate)
    sell = (spread_bps + 2 * fee + minimum) / (1 + rate)
    base = dict(buy_hurdle_bps=float(buy), sell_hurdle_bps=float(sell))
    if p == 0:
        return dict(
            **base,
            action=0,
            status="ABSTAIN_ZERO_FORECAST",
            implied_net_bps=None,
            net_numerator=None,
            net_denominator=None,
        )
    side = 1 if p > 0 else -1
    entry = ask if side == 1 else bid
    expected_mid = mid * (1 + p / 10000)
    expected_exit = expected_mid - side * half
    if expected_mid <= half:
        return dict(
            **base,
            action=None,
            status="UNAVAILABLE_NONPOSITIVE_MODEL_EXIT_BOOK",
            implied_net_bps=None,
            net_numerator=None,
            net_denominator=None,
        )
    net = (side * (expected_exit - entry) - rate * (entry + expected_exit)) / mid * 10000
    passed = net > minimum
    return dict(
        **base,
        action=side if passed else 0,
        status="PASS_CONDITIONAL_COST_HURDLE" if passed else "ABSTAIN_COST_HURDLE",
        implied_net_bps=float(net),
        net_numerator=str(net.numerator),
        net_denominator=str(net.denominator),
    )


def decision_input(forecast, witness, prediction_field):
    """Projection is explicit: future witnesses/labels cannot enter the calculator."""
    q = witness["source_quotes"].get("decision")
    if forecast["eligible"] != "1" or q is None:
        return None
    return dict(
        decision_time_ms=int(forecast["decision_time_ms"]),
        quote_available_ns=q["available_ns"],
        feature_cutoff_ms=int(forecast["feature_cutoff_ms"]),
        bid=q["bid"],
        ask=q["ask"],
        prediction_bps=forecast[prediction_field],
    )


def methods():
    return {
        **parent.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
        str(SPEC.relative_to(core.ROOT)): core.sha(SPEC),
    }


def audit(source=parent.PUBLICATION):
    source = Path(source)
    before = methods()
    old = parent.verify(source)
    require(core.sha(source / "checksums.json") == core.sha(parent.PUBLICATION / "checksums.json"))
    spec = specification()
    require(
        spec["fee_bps_per_fill"] == old["plan"]["fee_bps_per_fill"]
        and spec["quantity_base"] == old["plan"]["quantity_base"]
    )
    rows, sessions = [], []
    for s in old["sessions"]:
        day = s["day"]
        packet = core.strict_json((source / (day + "-packet.json")).read_bytes())
        forecasts = list(
            csv.DictReader(io.StringIO(b64decode(packet["inputs"]["csv_base64"]).decode()))
        )
        witnesses = [
            core.strict_json(line)
            for line in (source / (day + "-lineage.jsonl")).read_bytes().splitlines()
        ]
        groups = {name: [] for name in ("baseline", "candidate", "do_nothing")}
        for f, w, outcome in zip(
            forecasts, witnesses, s["execution"]["opportunities"], strict=True
        ):
            require(f["opportunity_id"] == w["opportunity_id"] == outcome["opportunity_id"])
            for name in groups:
                reference = (
                    0
                    if name == "do_nothing"
                    else (outcome["policies"][name]["action"] if outcome["policies"] else None)
                )
                projected = (
                    None if name == "do_nothing" else decision_input(f, w, name + "_prediction_bps")
                )
                if name == "do_nothing":
                    result = dict(action=0, status="DO_NOTHING_CONTROL")
                elif projected is None:
                    result = dict(action=None, status="UNAVAILABLE_FORECAST_OR_DECISION_QUOTE")
                else:
                    result = decide(
                        projected,
                        spec["fee_bps_per_fill"],
                        spec["minimum_implied_net_bps"],
                        spec["max_decision_quote_age_ms"],
                    )
                row = dict.fromkeys(FIELDS, "")
                row.update(
                    day=day,
                    opportunity_id=f["opportunity_id"],
                    policy=name,
                    reference_action=reference,
                    proposed_action=result["action"],
                    status=result["status"],
                )
                if projected is not None:
                    row.update(projected)
                for key in (
                    "buy_hurdle_bps",
                    "sell_hurdle_bps",
                    "implied_net_bps",
                    "net_numerator",
                    "net_denominator",
                ):
                    row[key] = result.get(key)
                rows.append(row)
                groups[name].append(row)
        policies = {}
        for name, group in groups.items():
            policies[name] = dict(
                opportunities=len(group),
                reference_active=sum(r["reference_action"] not in (None, 0) for r in group),
                proposed_active=sum(r["proposed_action"] not in (None, 0) for r in group),
                unknown_actions=sum(r["proposed_action"] is None for r in group),
                changed_known_actions=sum(
                    r["reference_action"] is not None
                    and r["proposed_action"] is not None
                    and r["reference_action"] != r["proposed_action"]
                    for r in group
                ),
            )
        sessions.append(dict(day=day, policies=policies))
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    require(before == methods())
    return dict(
        schema_version=1,
        kind="PREDECISION_COST_GATE_ACTION_AUDIT_V1",
        status="UNREGISTERED_PROPOSAL_ACTIONS_ONLY",
        specification=spec,
        sessions=sessions,
        source_manifest_sha256=core.sha(source / "checksums.json"),
        methods=methods(),
        original_eligibility_future_dependent=True,
        new_policy_outcomes_scored=False,
        statistical_inference_performed=False,
        new_market_observations=0,
        models_fitted=False,
        original_policies_modified=False,
        new_campaign_enrolled=False,
        account_actions_performed=0,
        research_advancement_authorized=False,
        deployment_authorized=False,
        formal_conclusion_authorized=False,
        limitations=list(LIMITS),
    ), stream.getvalue()


def render(r):
    md = "# Predecision static-quote cost gate proposal\n\n**UNREGISTERED — ACTION AUDIT ONLY. No new-policy performance or deployment claim.**\n\n"
    md += "| Date | Policy | Calendar | Nominal reference actions | Proposal actions | Unknown | Changed known actions |\n|---|---|---:|---:|---:|---:|---:|\n"
    html_rows = []
    for s in r["sessions"]:
        for name, p in s["policies"].items():
            cells = [
                s["day"],
                name,
                *[
                    str(p[k])
                    for k in (
                        "opportunities",
                        "reference_active",
                        "proposed_active",
                        "unknown_actions",
                        "changed_known_actions",
                    )
                ],
            ]
            md += "| " + " | ".join(cells) + " |\n"
            html_rows.append(
                "<tr>" + "".join("<td>" + escape(c) + "</td>" for c in cells) + "</tr>"
            )
    md += "\nA changed action is not a measured saving. New-policy P&L, avoided losses and benchmark improvement are not evaluated. Original frozen study verdicts remain unchanged.\n\n"
    md += "\n".join("- " + text for text in LIMITS) + "\n"
    page = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Predecision cost-gate proposal</title><style>body{max-width:75em;margin:2em auto;padding:0 1em;font:16px system-ui;line-height:1.5;overflow-wrap:anywhere}.scroll{overflow-x:auto}table{border-collapse:collapse;min-width:850px}th,td{padding:.5em;text-align:left;border-bottom:1px solid #ccc}</style><h1>Predecision static-quote cost gate proposal</h1><p><strong>UNREGISTERED — ACTION AUDIT ONLY. No new-policy performance or deployment claim.</strong></p><div class="scroll" tabindex="0" aria-label="All dates, actions and controls"><table><thead><tr>'
    page += "".join(
        "<th>" + h + "</th>"
        for h in (
            "Date",
            "Policy",
            "Calendar",
            "Nominal reference actions",
            "Proposal actions",
            "Unknown",
            "Changed known actions",
        )
    )
    page += (
        "</tr></thead><tbody>"
        + "".join(html_rows)
        + "</tbody></table></div><p>Scroll sideways on narrow screens. A changed action is not a measured saving. No new-policy P&amp;L or avoided-loss estimate is calculated.</p><ul>"
        + "".join("<li>" + escape(text) + "</li>" for text in LIMITS)
        + "</ul></html>"
    )
    return md, page


def write(source, out):
    r, trace = audit(source)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "result.json", r)
    (out / "proposal.json").write_bytes(SPEC.read_bytes())
    (out / "actions.csv").write_text(trace)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(out, source=parent.PUBLICATION):
    out = Path(out)
    names = {"result.json", "proposal.json", "actions.csv", "README.md", "report.html"}
    require(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()} == names | {"checksums.json"}
    )
    for name in names | {"checksums.json"}:
        parent.forecast_execution.read(out / name, 5000000)
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {n: core.sha(out / n) for n in names}
    )
    r, trace = audit(source)
    require(design_restore.equivalent(core.strict_json((out / "result.json").read_bytes()), r))
    require(
        (out / "proposal.json").read_bytes() == SPEC.read_bytes()
        and (out / "actions.csv").read_text() == trace
    )
    md, page = render(r)
    require((out / "README.md").read_text() == md and (out / "report.html").read_text() == page)
    return r


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, default=parent.PUBLICATION)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--compare-published", action="store_true")
    a = cli.parse_args(argv)
    try:
        r = verify(a.out, a.source) if a.verify else write(a.source, a.out)
        if a.compare_published:
            require(
                r == verify(PUBLICATION)
                and {p.name: p.read_bytes() for p in a.out.iterdir()}
                == {p.name: p.read_bytes() for p in PUBLICATION.iterdir()}
            )
        print("UNREGISTERED_PROPOSAL_ACTIONS_ONLY; no outcomes scored or deployment authorized.")
        return 0
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
        print(
            "BLOCKED_COST_GATE_PROPOSAL: matching decision inputs, sources, methods and outputs required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

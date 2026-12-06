"""Conditional cancellation-cost budgets with unchanged policies and execution worlds."""

import argparse
import copy
from html import escape
import math
from pathlib import Path

from research.bot import core, maker_case as case, maker_economics as bridge

require = bridge.require
EPSILON = 1e-9
DOMAIN = (0.0, 1000.0)
CONTROLS = case.decision.CONTROLS


def feasible(constraints):
    """Intersect affine strict screen inequalities over the declared bounded domain."""
    require(constraints)
    lower, upper = DOMAIN
    lower_open = upper_open = False
    limits = []
    impossible = False
    for c in constraints:
        a, b, hurdle = (
            case.decision.number(c[k]) for k in ("intercept_bps", "slope", "hurdle_bps")
        )
        if b == 0:
            passes = a - hurdle > EPSILON
            impossible |= not passes
            limits.append(dict(id=c["id"], kind="COST_INDEPENDENT", clears_screen=passes))
            continue
        bound = (hurdle + EPSILON - a) / b
        limits.append(
            dict(id=c["id"], kind="STRICT_LOWER" if b > 0 else "STRICT_UPPER", cost_bps=bound)
        )
        if b > 0 and bound >= lower:
            lower, lower_open = bound, True
        elif b < 0 and bound <= upper:
            upper, upper_open = bound, True
    empty = impossible or lower > upper or (lower == upper and (lower_open or upper_open))
    return dict(
        status="NO_FEASIBLE_COST_IN_DOMAIN" if empty else "CONDITIONAL_FEASIBLE_INTERVAL",
        lower_bps=None if empty else lower,
        upper_bps=None if empty else upper,
        lower_open=None if empty else lower_open,
        upper_open=None if empty else upper_open,
        constraint_limits=limits,
    )


def derive(bundle, verified):
    n = verified["actions_defined"]
    actions = verified["decisions"]
    require(n > 0 and n == len(actions))
    cancel_counts = {
        "candidate": sum(d["candidate_action"] == "CANCEL" for d in actions),
        "local": sum(d["local_action"] == "CANCEL" for d in actions),
        "always_keep": 0,
    }
    slopes = {c: (cancel_counts[c] - cancel_counts["candidate"]) / n for c in CONTROLS}
    absolute_slope = -cancel_counts["candidate"] / n
    zero = copy.deepcopy(bundle)
    for s in zero["economics"]["scenarios"]:
        s["cancel_request_cost_bps"] = "0"
    zero_result = bridge.evaluate(zero)
    relative_constraints, absolute_constraints, worlds = [], [], []
    missing = verified["economics"]["missing_valuation_opportunities"] > 0
    hurdle = verified["economics"]["minimum_incremental_bps"]
    for parent, free in zip(
        verified["economics"]["scenarios"], zero_result["economics"]["scenarios"]
    ):
        require(parent["id"] == free["id"])
        cost = bridge.economic.numeric(parent["assumptions"]["cancel_request_cost_bps"])
        if missing:
            require(parent["comparisons"] is None and free["comparisons"] is None)
            worlds.append(
                dict(
                    id=parent["id"],
                    original_cost_bps=cost,
                    candidate_intercept_bps=None,
                    candidate_slope=absolute_slope,
                    incremental_intercepts_bps=None,
                    incremental_slopes=slopes,
                )
            )
            continue
        intercepts = {c: free["comparisons"][c]["mean_incremental_bps"] for c in CONTROLS}
        absolute = free["policy_mean_marked_utility_bps"]["candidate"]
        require(
            math.isclose(
                absolute + absolute_slope * cost,
                parent["policy_mean_marked_utility_bps"]["candidate"],
                rel_tol=0,
                abs_tol=EPSILON,
            )
        )
        for c in CONTROLS:
            require(
                math.isclose(
                    intercepts[c] + slopes[c] * cost,
                    parent["comparisons"][c]["mean_incremental_bps"],
                    rel_tol=0,
                    abs_tol=EPSILON,
                )
            )
            relative_constraints.append(
                dict(
                    id=parent["id"] + ":" + c,
                    intercept_bps=intercepts[c],
                    slope=slopes[c],
                    hurdle_bps=hurdle,
                )
            )
        absolute_constraints.append(
            dict(
                id=parent["id"] + ":candidate",
                intercept_bps=absolute,
                slope=absolute_slope,
                hurdle_bps=0.0,
            )
        )
        worlds.append(
            dict(
                id=parent["id"],
                original_cost_bps=cost,
                candidate_intercept_bps=absolute,
                candidate_slope=absolute_slope,
                incremental_intercepts_bps=intercepts,
                incremental_slopes=slopes,
            )
        )
    result = dict(
        status="NOT_ESTIMABLE" if missing else "CONDITIONAL_CANCEL_COST_FRONTIER",
        evidence_kind=verified["evidence_kind"],
        total_opportunities=n,
        cancel_intents=cancel_counts,
        cost_domain_bps=list(DOMAIN),
        numerical_guard_bps=EPSILON,
        incremental_hurdle_bps=hurdle,
        scenarios=worlds,
        relative_cost_interval=None if missing else feasible(relative_constraints),
        absolute_cost_interval=None if missing else feasible(absolute_constraints),
        deployment_authorized=False,
        formal_conclusion_authorized=False,
        statistical_inference_performed=False,
        orders_submitted=0,
        new_observations_acquired=0,
        scope="Hypothetical cancellation request cost in bps of each opportunity requested notional, charged once per CANCEL intent, including unsuccessful cancellations. One common cost replaces only that parameter across all supplied worlds; policies, fees, quantities, queue and effective-cancel assumptions remain fixed. Equal opportunity weights, not aggregate cash profit. The all-world relative interval requires both controls; absolute marked utility is a separate question. Strict limits include a 1e-9 bps numerical guard, not confidence intervals, identified bounds, a calibrated exchange fee or evidence of an executable strategy. Lower cost does not create empirical evidence or qualify a candidate.",
    )
    result["at_zero_cost"] = at_cost(result, 0.0)
    return result


def at_cost(result, cost):
    cost = case.decision.number(cost)
    require(DOMAIN[0] <= cost <= DOMAIN[1])
    worlds = []
    for w in result["scenarios"]:
        if w["candidate_intercept_bps"] is None:
            worlds.append(
                dict(
                    id=w["id"],
                    candidate_utility_bps=None,
                    incremental_bps=None,
                    relative_screen="MISSING_OUTCOME",
                    absolute_screen="MISSING_OUTCOME",
                )
            )
            continue
        value = w["candidate_intercept_bps"] + w["candidate_slope"] * cost
        deltas = {
            c: w["incremental_intercepts_bps"][c] + w["incremental_slopes"][c] * cost
            for c in CONTROLS
        }
        states = [
            case.decision.screen(deltas[c], result["incremental_hurdle_bps"], EPSILON)
            for c in CONTROLS
        ]
        worlds.append(
            dict(
                id=w["id"],
                candidate_utility_bps=value,
                incremental_bps=deltas,
                relative_screen=case.decision.combine(states),
                absolute_screen=case.decision.screen(value, 0, EPSILON),
            )
        )
    return dict(
        cost_bps=cost,
        scenarios=worlds,
        relative_screen=case.decision.robustness([w["relative_screen"] for w in worlds]),
        absolute_screen=case.decision.robustness([w["absolute_screen"] for w in worlds]),
    )


def methods():
    return dict(
        case.methods(), **{str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))}
    )


def from_case(source):
    source = Path(source)
    summary = case.verify(source)
    inventory = core.sha(source / "checksums.json")
    bindings = methods()
    bundle = core.strict_json(case.read(source / "bundle.json", bridge.economic.LIMIT))
    result = derive(bundle, bridge.verify(source / "economics", source / "bundle.json"))
    require(inventory == core.sha(source / "checksums.json") and bindings == methods())
    result.update(
        source_case_inventory_sha256=inventory,
        methods=bindings,
        source_case_disposition=summary["disposition"],
    )
    return result


def render(result):
    text = "# Conditional maker cancellation-cost frontier\n\n" + result["scope"] + "\n\n"
    text += f"Evidence: **{result['evidence_kind']}**. Source case: **{result['source_case_disposition']}**.\n\n"
    text += "## All supplied worlds\n\n"
    for title, key in [
        ("Incremental utility versus both controls", "relative_cost_interval"),
        ("Positive absolute marked utility", "absolute_cost_interval"),
    ]:
        interval = result[key]
        text += (
            title
            + ": **"
            + ("NOT_ESTIMABLE" if interval is None else interval["status"])
            + "**.\n\n"
        )
        if interval and interval["status"] == "CONDITIONAL_FEASIBLE_INTERVAL":
            text += f"Cost interval: {'(' if interval['lower_open'] else '['}{interval['lower_bps']:.12g}, {interval['upper_bps']:.12g}{')' if interval['upper_open'] else ']'} bps. Strict endpoints cannot be rounded into eligibility.\n\n"
    text += "## Zero cancellation request cost\n\n"
    text += f"Relative screen: **{result['at_zero_cost']['relative_screen']}**. Absolute screen: **{result['at_zero_cost']['absolute_screen']}**.\n\n"
    text += (
        "The zero-cost comparison removes only cancellation request charges. Maker fees, missed fills, queue assumptions and cancel delays remain. Changing these assumptions after inspection does not restore an unseen evaluation set.\n\n```json\n"
        + core.encoded(result).decode()
        + "```\n"
    )
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Maker cancellation-cost frontier</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def run(source, out):
    source, out = Path(source), Path(out)
    require(not out.resolve().is_relative_to(source.resolve()))
    result = from_case(source)
    if result["evidence_kind"] != "synthetic":
        require(not out.resolve().is_relative_to(core.ROOT))
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "result.json", result)
    md, html = render(result)
    (out / "report.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def verify(source, folder):
    folder = Path(folder)
    names = {"result.json", "report.md", "report.html"}
    require(
        folder.is_dir()
        and not folder.is_symlink()
        and {p.name for p in folder.iterdir()} == names | {"checksums.json"}
    )
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= bridge.economic.LIMIT
            for p in folder.iterdir()
        )
    )
    receipts = core.strict_json((folder / "checksums.json").read_bytes())
    require(set(receipts) == names and all(core.sha(folder / n) == h for n, h in receipts.items()))
    result = from_case(source)
    require(result == core.strict_json((folder / "result.json").read_bytes()))
    md, html = render(result)
    require(
        md == (folder / "report.md").read_text() and html == (folder / "report.html").read_text()
    )
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case", type=Path, required=True)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--verify", type=Path)
    args = cli.parse_args()
    try:
        result = verify(args.case, args.verify) if args.verify else run(args.case, args.out)
        print(result["status"])
        return 0
    except bridge.causal.ERRORS:
        print("BLOCKED_FRONTIER: verified case and fresh private output required.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

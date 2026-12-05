"""Verified economic research screens; relative value is separate from absolute utility."""

import argparse
from html import escape
import math
from pathlib import Path

from research.bot import core, maker_economics as bridge

POLICY = Path(__file__).with_name("examples") / "maker-research-screen.json"
PUBLICATION = core.ROOT / "reports/maker_research_decision_20261206"
CONTROLS = ("local", "always_keep")
require = bridge.require


def policy():
    p = core.strict_json(POLICY.read_bytes())
    require(
        set(p)
        == {
            "schema_version",
            "policy_id",
            "status",
            "primary_question",
            "secondary_question",
            "absolute_hurdle_bps",
            "incremental_hurdle",
            "numeric_boundary_bps",
            "controls",
            "require_all_supplied_scenarios",
            "empirical_admission_enabled",
        }
    )
    require(type(p["schema_version"]) is int and p["schema_version"] == 1)
    require(
        p["policy_id"] == "maker-economic-research-screen-v1"
        and p["status"] == "RESEARCH_SCREEN_NOT_REGISTRATION"
    )
    require(
        p["absolute_hurdle_bps"] == "0"
        and p["incremental_hurdle"] == "verified_input_minimum_incremental_bps"
    )
    require(p["numeric_boundary_bps"] == "0.000000001" and p["controls"] == list(CONTROLS))
    require(
        p["require_all_supplied_scenarios"] is True and p["empirical_admission_enabled"] is False
    )
    require(
        all(
            isinstance(p[k], str) and 0 < len(p[k]) <= 500
            for k in ("primary_question", "secondary_question")
        )
    )
    return p


def number(value):
    require(type(value) in (int, float) and math.isfinite(value))
    return float(value)


def screen(value, hurdle, epsilon):
    delta = number(value) - number(hurdle)
    require(type(epsilon) is float and math.isfinite(epsilon) and epsilon > 0)
    return "PASS" if delta > epsilon else "FAIL" if delta < -epsilon else "NUMERICAL_BOUNDARY"


def combine(states):
    require(
        states
        and all(s in ("PASS", "FAIL", "NUMERICAL_BOUNDARY", "MISSING_OUTCOME") for s in states)
    )
    return (
        "MISSING_OUTCOME"
        if "MISSING_OUTCOME" in states
        else "FAIL"
        if "FAIL" in states
        else "NUMERICAL_BOUNDARY"
        if "NUMERICAL_BOUNDARY" in states
        else "PASS"
    )


def robustness(states):
    require(
        states
        and all(s in ("PASS", "FAIL", "NUMERICAL_BOUNDARY", "MISSING_OUTCOME") for s in states)
    )
    if "MISSING_OUTCOME" in states:
        return "NOT_ESTIMABLE"
    if all(s == "PASS" for s in states):
        return "ALL_SUPPLIED_SCENARIOS_PASS"
    if all(s == "FAIL" for s in states):
        return "ALL_SUPPLIED_SCENARIOS_FAIL"
    if "PASS" in states and "FAIL" in states:
        return "ASSUMPTION_SENSITIVE"
    return "NUMERICAL_BOUNDARY_UNRESOLVED"


def assess(verified):
    p = policy()
    expected = {
        "synthetic": "SYNTHETIC_DRAFT_ECONOMIC_MECHANICS_ONLY",
        "user_supplied_counterfactual": "CONDITIONAL_DRAFT_ECONOMIC_REPLAY",
    }
    kind = verified["evidence_kind"]
    require(kind in expected and verified["status"] == expected[kind])
    require(verified["proposal_status"] == "DRAFT_NOT_REGISTERED")
    e = verified["economics"]
    require(
        isinstance(e, dict)
        and e["total_opportunities"] == verified["actions_defined"]
        and e["total_opportunities"] > 0
    )
    worlds = e["scenarios"]
    require(
        isinstance(worlds, list)
        and 0 < len(worlds) <= 10
        and len({w["id"] for w in worlds}) == len(worlds)
    )
    epsilon = float(p["numeric_boundary_bps"])
    incremental = number(e["minimum_incremental_bps"])
    require(incremental >= 0)
    result = []
    for w in worlds:
        if w["comparisons"] is None or w["policy_mean_marked_utility_bps"] is None:
            require(
                w["comparisons"] is None
                and w["policy_mean_marked_utility_bps"] is None
                and e["missing_valuation_opportunities"] > 0
            )
            result.append(
                dict(
                    id=w["id"],
                    candidate_utility_bps=None,
                    incremental_bps=None,
                    relative_control_screens=None,
                    incremental_screen="MISSING_OUTCOME",
                    absolute_screen="MISSING_OUTCOME",
                )
            )
            continue
        require(e["missing_valuation_opportunities"] == 0)
        means = w["policy_mean_marked_utility_bps"]
        comparisons = w["comparisons"]
        require(set(means) == {"candidate", *CONTROLS} and set(comparisons) == set(CONTROLS))
        candidate = number(means["candidate"])
        deltas = {c: number(comparisons[c]["mean_incremental_bps"]) for c in CONTROLS}
        for c in CONTROLS:
            require(
                math.isclose(candidate - number(means[c]), deltas[c], rel_tol=0, abs_tol=epsilon)
            )
        relative = {c: screen(deltas[c], incremental, epsilon) for c in CONTROLS}
        result.append(
            dict(
                id=w["id"],
                candidate_utility_bps=candidate,
                incremental_bps=deltas,
                relative_control_screens=relative,
                incremental_screen=combine(list(relative.values())),
                absolute_screen=screen(candidate, 0, epsilon),
            )
        )
    relative = robustness([w["incremental_screen"] for w in result])
    absolute = robustness([w["absolute_screen"] for w in result])
    reasons = [
        "NONEMPIRICAL_EVIDENCE_CLASS",
        "PROPOSAL_NOT_REGISTERED",
        "NO_OUT_OF_TIME_ECONOMIC_INFERENCE",
    ]
    if relative == "ASSUMPTION_SENSITIVE":
        reasons.append("INCREMENTAL_CLEARANCE_DEPENDS_ON_SUPPLIED_ASSUMPTIONS")
    elif relative == "ALL_SUPPLIED_SCENARIOS_FAIL":
        reasons.append("NO_SUPPLIED_SCENARIO_CLEARS_BOTH_RELATIVE_HURDLES")
    if absolute == "ALL_SUPPLIED_SCENARIOS_FAIL":
        reasons.append("NEGATIVE_ABSOLUTE_MARKED_UTILITY_IN_ALL_SUPPLIED_SCENARIOS")
    if relative == "NOT_ESTIMABLE":
        reasons.append("MISSING_EXECUTION_OR_VALUATION_COVERAGE")
    if "NUMERICAL_BOUNDARY_UNRESOLVED" in (relative, absolute):
        reasons.append("NUMERICAL_BOUNDARY_REQUIRES_RESOLUTION")
    return dict(
        status="RESEARCH_SCREEN_ONLY",
        policy=p,
        evidence_kind=kind,
        evidence_class="SYNTHETIC_DEMONSTRATION"
        if kind == "synthetic"
        else "UNVERIFIED_COUNTERFACTUAL",
        research_disposition="DO_NOT_ADVANCE_FROM_CURRENT_EVIDENCE",
        incremental_screen=relative,
        absolute_marked_utility_screen=absolute,
        scenarios=result,
        reason_codes=reasons,
        source_scenario_finding=e["scenario_finding"],
        proposal_id=verified["proposal_id"],
        actions_defined=verified["actions_defined"],
        joint_feature_opportunities=verified["joint_feature_opportunities"],
        incremental_hurdle_bps=incremental,
        numerical_boundary_bps=epsilon,
        formal_conclusion_authorized=False,
        economic_value_established=False,
        statistical_inference_performed=False,
        candidate_selected_for_forward_evaluation=False,
        deployment_authorized=False,
        new_observations_acquired=0,
        orders_submitted=0,
        next_evidence=[
            "A separately registered prospective economic protocol and complete opportunity calendar",
            "Target-matched maker orders, effective cancel/fill outcomes, fees and inventory",
            "Justified counterfactual identification and appropriate dependent-data inference",
        ],
        scope="Two separate conditional questions: incremental marked utility versus both controls, and positive absolute marked utility. Negative absolute utility does not disprove incremental information value. Finite supplied worlds are not confidence intervals, identified bounds or an unseen holdout. Neither supported evidence class has an empirical admission path; even all-positive screens cannot select a candidate or authorize trading.",
    )


def methods():
    return dict(
        bridge.methods(),
        **{str(p.relative_to(core.ROOT)): core.sha(p) for p in (Path(__file__), POLICY)},
    )


def render(r):
    text = (
        "# Economic research decision screen\n\n**"
        + r["research_disposition"]
        + "**\n\n"
        + r["scope"]
        + "\n\n"
    )
    text += f"Evidence: {r['evidence_class']}. Incremental screen: **{r['incremental_screen']}**. Absolute marked utility: **{r['absolute_marked_utility_screen']}**.\n\n"
    text += "| Supplied scenario | Candidate marked utility (bps) | Both relative hurdles | Absolute utility hurdle |\n|---|---:|---|---|\n"
    for w in r["scenarios"]:
        value = (
            "Unavailable"
            if w["candidate_utility_bps"] is None
            else f"{w['candidate_utility_bps']:+.6f}"
        )
        text += f"| {w['id']} | {value} | {w['incremental_screen']} | {w['absolute_screen']} |\n"
    text += (
        "\nThe absolute screen answers a different question from incremental decision value. No statistical or deployment approval follows from either.\n\nReasons:\n"
        + "".join("- " + code + "\n" for code in r["reason_codes"])
    )
    text += "\n```json\n" + core.encoded(r).decode() + "```\n"
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Economic research decision</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def source_receipt(run, bundle):
    return dict(
        bridge_inventory_sha256=core.sha(Path(run) / "checksums.json"),
        bundle_sha256=core.sha(Path(bundle)),
    )


def run(out, bridge_run=None, bundle=None):
    out = Path(out)
    bridge_run = Path(bridge_run) if bridge_run is not None else bridge.PUBLICATION / "run"
    bundle = Path(bundle) if bundle is not None else bridge.EXAMPLE
    require(not out.resolve().is_relative_to(bridge_run.resolve()))
    verified = bridge.verify(bridge_run, bundle)
    if verified["evidence_kind"] != "synthetic":
        require(not out.resolve().is_relative_to(core.ROOT))
    receipt = source_receipt(bridge_run, bundle)
    bindings = methods()
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "started.json", dict(source=receipt, methods=bindings))
    r = assess(verified)
    require(source_receipt(bridge_run, bundle) == receipt and methods() == bindings)
    core.save(out / "result.json", r)
    md, html = render(r)
    (out / "report.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(folder, bridge_run=None, bundle=None):
    folder = Path(folder)
    bridge_run = Path(bridge_run) if bridge_run is not None else bridge.PUBLICATION / "run"
    bundle = Path(bundle) if bundle is not None else bridge.EXAMPLE
    names = {"started.json", "result.json", "report.md", "report.html"}
    require(
        not folder.is_symlink()
        and folder.is_dir()
        and {p.name for p in folder.iterdir()} == names | {"checksums.json"}
    )
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size < bridge.economic.LIMIT
            for p in folder.iterdir()
        )
    )
    checks = core.strict_json((folder / "checksums.json").read_bytes())
    require(set(checks) == names and all(core.sha(folder / k) == v for k, v in checks.items()))
    source = source_receipt(bridge_run, bundle)
    require(
        core.strict_json((folder / "started.json").read_bytes())
        == dict(source=source, methods=methods())
    )
    r = assess(bridge.verify(bridge_run, bundle))
    require(r == core.strict_json((folder / "result.json").read_bytes()))
    md, html = render(r)
    require(
        md == (folder / "report.md").read_text() and html == (folder / "report.html").read_text()
    )
    require(source_receipt(bridge_run, bundle) == source)
    return r


def published():
    r = verify(PUBLICATION / "run")
    require(r["evidence_kind"] == "synthetic")
    return r


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--verify", type=Path)
    cli.add_argument("--bridge-run", type=Path)
    cli.add_argument("--bundle", type=Path)
    cli.add_argument("--published", action="store_true")
    args = cli.parse_args()
    try:
        if args.published:
            require(all(v is None for v in (args.out, args.verify, args.bridge_run, args.bundle)))
            r = published()
        else:
            require((args.out is None) != (args.verify is None))
            require((args.bridge_run is None) == (args.bundle is None))
            r = (
                run(args.out, args.bridge_run, args.bundle)
                if args.out
                else verify(args.verify, args.bridge_run, args.bundle)
            )
        print(r["research_disposition"])
        return 0
    except bridge.causal.ERRORS:
        print(
            "BLOCKED_INTEGRITY: verified economic evidence and a fresh private output are required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

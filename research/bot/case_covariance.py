"""Premeasurement covariance-bound plans for the original five private-case contrasts."""

import argparse
from fractions import Fraction as F
import math
from pathlib import Path
import re

from research.bot import brief, core, dependence_bound as bound, model_case as case

DEFAULT = dict(
    variance_upper_bps2=0.5,
    correlation_decay_upper=0.8,
    minimum_effect_bps=0,
    anticipated_effect_bps=0.25,
    family_alpha=0.05,
    family_power=0.8,
)
MAX_CASE_POINTS = 1000
LIMITS = [
    "Intervals are conditional on unverified uniform population variance/covariance bounds and one fixed plan chosen independently of evaluation. Local stage order and hashes do not authenticate prior inspection, plan creation time, independent registration or complete selection history.",
    "For every one of the five fixed utility contrasts assume Var(X_t) <= v and absolute Cov(X_t,X_(t+k)) <= v*rho^k. Rho is per original calendar grid step. No population variance or dependence bound is fitted, authenticated or qualified from these observations.",
    "The target is each fixed-calendar average expected quoted-utility difference. Chebyshev plus the five-comparison union bound is conditional finite-sample mathematics, not bootstrap calibration, effective sample size, future profitability or an optional-stopping guarantee.",
    "The original full calendar, original fee and five fixed contrasts remain. One unknown pair withholds all family intervals. Known abstention stays zero; missing utility is never replaced by zero or dropped. Serialized parent policy utilities define the arithmetic input; paired means use exact rational differences of their decimal serializations.",
    "All three fixed variance stresses (1, 2 and 4 times the declared bound) remain. The base scenario is the predeclared primary conditional calculation; wider stresses are sensitivity checks, not separately fitted bounds or extra evidence. No favorable scenario or new model is selected.",
    "The prospective power calculation additionally assumes all true average improvements exceed the hurdle by the anticipated gap. It never substitutes observed improvements for that anticipation. An unmet budget is retained, not permission to extend the evaluation or bypass the original 1,000-row case limit.",
    "Synthetic inputs remain method checks. Supplied cases remain unauthenticated quoted counterfactuals; these artifacts do not establish target fills, execution calibration, untouched evaluation, host qualification or market coverage. Original bootstrap plans and descriptive decisions are unchanged.",
    "Only the selected sidecar plan is verified. Other plans, studies, prior inspections and unpublished searches are not audited. Conditional positive lower bounds never grant a formal market conclusion, research advancement, enrollment, orders or deployment.",
]


def require(ok):
    if not ok:
        raise core.StudyError(
            "BLOCKED_CASE_COVARIANCE",
            "The original case pin, premeasurement covariance plan, full calendar or conditional calculation did not verify. Preserve original evidence and plans.",
        )


def pin(value):
    require(type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value))
    return value


def payload(summary, config):
    require(type(config) is dict and set(config) == set(DEFAULT))
    calendar = summary["declared_trial_request"]["calendar"]
    request = bound.validate(
        dict(
            schema_version=1,
            evidence_kind="synthetic_assumptions"
            if summary["evidence_kind"] == "synthetic"
            else "user_supplied_assumptions",
            opportunity_grid_ms=calendar["grid_ms"],
            evaluation_points=(calendar["end_ms"] - calendar["start_ms"]) // calendar["grid_ms"],
            **config,
        )
    )
    require(request["evaluation_points"] <= MAX_CASE_POINTS)
    design = bound.evaluate(request)
    return dict(
        kind="PRIVATE_PREMEASUREMENT_COVARIANCE_PLAN_V1",
        decision_stage_id=summary["decision_stage_id"],
        model_id=summary["model_id"],
        journal_id=summary["journal_id"],
        trial_request=summary["declared_trial_request"],
        settings=dict(config),
        bound_request=request,
        conditional_design=design,
        contrasts=[list(c) for c in case.models.trial.CONTRASTS],
        primary_variance_multiplier=1,
        methods={
            **case.methods(),
            **design["methods"],
            str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
        },
        assumptions_qualified=False,
        creation_time_authenticated=False,
        independent_registration=False,
        complete_plan_selection_history=False,
    )


def prepare(root, expected_stage, config, plan):
    root, plan = case.private(root), case.private(plan)
    require(case.load_marker(root / "decided.json")["stage_id"] == pin(expected_stage))
    require(
        not (root / "measurement-intake.csv").exists() and not (root / "completed.json").exists()
    )
    before = case.snapshot(root)
    summary = case.verify(root)
    require(
        summary["state"] == "DECISIONS_PINNED_AWAITING_MEASUREMENTS"
        and summary["decision_stage_id"] == expected_stage
    )
    require(not plan.exists() and not plan.resolve().is_relative_to(root.resolve()))
    value = payload(summary, config)
    require(case.snapshot(root) == before)
    plan.mkdir(parents=True, mode=0o700)
    core.save(plan / "draft.json", value)
    require(case.snapshot(root) == before)
    marker = dict(plan_id=case.digest(value), payload_sha256=core.sha(plan / "draft.json"))
    core.save(plan / "plan.json", marker)
    return dict(plan_id=marker["plan_id"], payload=value)


def load_plan(root, plan, expected_plan=None, summary=None):
    plan = case.private(plan)
    require(plan.is_dir() and {p.name for p in plan.iterdir()} == {"draft.json", "plan.json"})
    marker = core.strict_json(case.body(plan / "plan.json"))
    require(type(marker) is dict and set(marker) == {"plan_id", "payload_sha256"})
    if expected_plan is not None:
        require(marker["plan_id"] == pin(expected_plan))
    raw = case.body(plan / "draft.json")
    require(marker["payload_sha256"] == case.models.trial.digest(raw))
    value = core.strict_json(raw)
    require(type(value) is dict and "settings" in value)
    require(marker["plan_id"] == case.digest(value))
    summary = case.verify(case.private(root)) if summary is None else summary
    require(
        summary["decision_stage_id"] is not None and value == payload(summary, value["settings"])
    )
    return dict(plan_id=marker["plan_id"], payload=value)


def calculate(matrix, request):
    r = bound.validate(request)
    require(type(matrix) is list and 1 <= len(matrix) <= MAX_CASE_POINTS)
    require(
        len(matrix) == r["evaluation_points"]
        and all(type(row) is list and len(row) == bound.FAMILY for row in matrix)
    )
    require(all(value is None or isinstance(value, F) for row in matrix for value in row))
    unknown = [sum(row[i] is None for row in matrix) for i in range(bound.FAMILY)]
    means = [
        None if unknown[i] else sum((row[i] for row in matrix), F(0)) / len(matrix)
        for i in range(bound.FAMILY)
    ]
    design = bound.evaluate(r)
    scenarios = []
    for budget in design["scenarios"]:
        multiplier = budget["variance_multiplier"]
        interval = bound.interval(
            means,
            len(matrix),
            bound.q(r["variance_upper_bps2"]) * multiplier,
            bound.q(r["correlation_decay_upper"]),
            bound.q(r["family_alpha"]),
        )
        # The endpoints are rounded outward by the unchanged theorem engine.
        clears = (
            None
            if interval["intervals"] is None
            else all(
                F.from_float(pair[0]) > bound.q(r["minimum_effect_bps"])
                for pair in interval["intervals"]
            )
        )
        scenarios.append(dict(**budget, **interval, conditional_lower_bounds_clear_hurdle=clears))
    primary = scenarios[0]
    finding = (
        "WITHHELD_INCOMPLETE_FAMILY"
        if primary["intervals"] is None
        else "CONDITIONAL_POSITIVE_LOWER_BOUNDS"
        if primary["conditional_lower_bounds_clear_hurdle"]
        else "CONDITIONAL_HURDLE_NOT_CLEARED"
    )
    return dict(
        conditional_finding=finding,
        opportunities=len(matrix),
        primary_variance_multiplier=1,
        contrasts=[
            dict(
                candidate=a,
                control=b,
                unknown_pairs=unknown[i],
                mean_difference_bps=None if means[i] is None else float(means[i]),
                exact_mean=None
                if means[i] is None
                else [str(means[i].numerator), str(means[i].denominator)],
            )
            for i, (a, b) in enumerate(case.models.trial.CONTRASTS)
        ],
        scenarios=scenarios,
        conditional_design=design,
        all_stresses_clear_hurdle=None
        if primary["intervals"] is None
        else all(s["conditional_lower_bounds_clear_hurdle"] for s in scenarios),
        effective_sample_size=None,
        assumptions_qualified=False,
        formal_conclusion_authorized=False,
    )


def inspect(root, expected_stage, plan, expected_plan):
    root, plan = case.private(root), case.private(plan)
    require(case.load_marker(root / "completed.json")["stage_id"] == pin(expected_stage))
    marker = core.strict_json(case.body(plan / "plan.json"))
    require(type(marker) is dict and marker.get("plan_id") == pin(expected_plan))
    before, plan_before = case.snapshot(root), case.snapshot(plan)
    summary = case.verify(root)
    require(summary["completion_stage_id"] == expected_stage)
    frozen = load_plan(root, plan, expected_plan, summary)
    raw = core.strict_json(case.body(root / "result/result.json"))
    matrix = []
    for row in raw["opportunities"]:
        values = []
        for a, b in case.models.trial.CONTRASTS:
            left, right = row["policies"][a]["net_bps"], row["policies"][b]["net_bps"]
            values.append(None if left is None or right is None else F(str(left)) - F(str(right)))
        matrix.append(values)
    analysis = calculate(matrix, frozen["payload"]["bound_request"])
    for current, old in zip(analysis["contrasts"], raw["contrasts"], strict=True):
        require(
            (current["candidate"], current["control"]) == (old["candidate"], old["control"])
            and current["unknown_pairs"] == old["unknown_pairs"]
        )
        a, b = current["mean_difference_bps"], old["mean_difference_bps"]
        require(
            a is None
            and b is None
            or a is not None
            and b is not None
            and math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-9)
        )
    require(case.snapshot(root) == before and case.snapshot(plan) == plan_before)
    return dict(
        kind="PRIVATE_CASE_CONDITIONAL_COVARIANCE_V1",
        finding="SYNTHETIC_METHOD_CHECK_ONLY"
        if summary["evidence_kind"] == "synthetic"
        else "CONDITIONAL_UNQUALIFIED_ASSUMPTIONS",
        decision="DO_NOT_DEPLOY",
        evidence_kind=summary["evidence_kind"],
        plan_id=expected_plan,
        completion_stage_id=expected_stage,
        model_id=summary["model_id"],
        journal_id=summary["journal_id"],
        analysis=analysis,
        next_action="Preserve the fixed case and all conditional results. Independently justify assumptions, selection and a feasible new evaluation design; qualify source/execution evidence before any formal advancement.",
        methods=frozen["payload"]["methods"],
        assumptions_qualified=False,
        independent_registration=False,
        creation_time_authenticated=False,
        complete_plan_selection_history=False,
        formal_conclusion_authorized=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        case_protocol_changed=False,
        account_actions_performed=0,
        new_observations=0,
        limitations=list(LIMITS),
    )


def render(r):
    a = r["analysis"]
    text = f"# Private case: conditional covariance bounds\n\n**{r['finding']} / DO_NOT_DEPLOY**\n\nConditional finding: {a['conditional_finding']}. Population assumptions and plan-selection independence are unqualified.\n\n{r['next_action']}\n\n"
    config = a["conditional_design"]["request"]
    text += f"Fixed calendar: {a['opportunities']} opportunities on a {config['opportunity_grid_ms']} ms grid. Declared variance upper bound: {config['variance_upper_bps2']} bps squared; per-grid covariance decay: {config['correlation_decay_upper']}; family alpha: {config['family_alpha']}. Hurdle: {config['minimum_effect_bps']} bps. Anticipated average effect for planning only: {config['anticipated_effect_bps']} bps; conditional family power target: {config['family_power']}.\n\n"
    text += "| Candidate | Control | Unknown pairs | Mean difference (bps) |\n|---|---|---:|---:|\n"
    for c in a["contrasts"]:
        text += (
            "| "
            + " | ".join(
                str(c[k]) if c[k] is not None else "WITHHELD"
                for k in ("candidate", "control", "unknown_pairs", "mean_difference_bps")
            )
            + " |\n"
        )
    text += "\nEach interval family is conditional on its declared population bound. The base variance multiplier is the fixed primary calculation; all stresses remain.\n\n| Variance multiplier | Radius (bps) | Five lower bounds clear hurdle? | Required points | Budget sufficient under assumptions? |\n|---|---:|---|---:|---|\n"
    for s in a["scenarios"]:
        text += (
            "| "
            + " | ".join(
                "WITHHELD" if s[k] is None else str(s[k])
                for k in (
                    "variance_multiplier",
                    "radius_bps",
                    "conditional_lower_bounds_clear_hurdle",
                    "required_points",
                    "budget_satisfies_conditional_design",
                )
            )
            + " |\n"
        )
    text += (
        "\nFull interval endpoints, exact paired means, pins and method hashes are retained in JSON. No empirically constant sample creates a zero-width population interval.\n\n"
        + "\n".join("- " + item for item in LIMITS)
        + "\n"
    )
    return text, brief.html_document(text)


def write(root, expected_stage, plan, expected_plan, out):
    root, plan, out = case.private(root), case.private(plan), case.private(out)
    require(
        not out.exists()
        and not out.resolve().is_relative_to(root.resolve())
        and not out.resolve().is_relative_to(plan.resolve())
    )
    result = inspect(root, expected_stage, plan, expected_plan)
    md, page = render(result)
    out.mkdir(parents=True, mode=0o700)
    core.save(out / "covariance.json", result)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def verify(root, expected_stage, plan, expected_plan, out):
    out = case.private(out)
    require(
        out.is_dir()
        and {p.name for p in out.iterdir()}
        == {"covariance.json", "README.md", "report.html", "checksums.json"}
    )
    raw = {p.name: case.body(p) for p in out.iterdir()}
    require(
        core.strict_json(raw["checksums.json"])
        == {n: case.models.trial.digest(v) for n, v in raw.items() if n != "checksums.json"}
    )
    result = inspect(root, expected_stage, plan, expected_plan)
    md, page = render(result)
    require(
        core.strict_json(raw["covariance.json"]) == result
        and raw["README.md"].decode() == md
        and raw["report.html"].decode() == page
    )
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "audit", "verify"))
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--expected-stage", required=True)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--expected-plan")
    parser.add_argument("--settings", type=Path)
    parser.add_argument("--out", type=Path)
    a = parser.parse_args(argv)
    try:
        if a.mode == "prepare":
            require(a.settings is not None and a.out is None and a.expected_plan is None)
            frozen = prepare(
                a.case, a.expected_stage, core.strict_json(case.body(a.settings)), a.plan
            )
            print("FROZEN_LOCAL_COVARIANCE_PLAN " + frozen["plan_id"])
        else:
            require(a.settings is None and a.out is not None and a.expected_plan is not None)
            (write if a.mode == "audit" else verify)(
                a.case, a.expected_stage, a.plan, a.expected_plan, a.out
            )
        print("VERIFIED_PRIVATE_CASE_COVARIANCE: conditional assumptions only; DO_NOT_DEPLOY.")
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        RecursionError,
        core.StudyError,
    ):
        print(
            "BLOCKED_PRIVATE_CASE_COVARIANCE: original case, plan or conditional calculation did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

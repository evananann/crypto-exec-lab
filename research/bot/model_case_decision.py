"""One source-verified conclusion and next action for a completed private research case."""

import argparse
import math
from pathlib import Path
import re

from research.bot import brief, core, model_case as case, model_case_economics as economics
from research.bot import model_case_uncertainty as uncertainty

LIMITS = [
    "This memo combines one original case, its fixed-decision economic audit and only the explicitly selected uncertainty plan. It does not generate a new hypothesis, fit a candidate, admit outcomes, retune policies or choose a favorable fee scenario.",
    "All five original-fee comparisons and all calendar opportunities remain. An observed benchmark failure is a descriptive finding on this case, not proof of negative population expectancy. Positive means or exploratory intervals are not formal evidence or trading clearance.",
    "An unselected plan is reported as NOT_SUPPLIED, not as proof that no plan exists. A requested plan must verify against the original completion; invalid or mismatched evidence blocks the memo rather than falling back to an unplanned analysis.",
    "Source, historical delivery, independent registration, untouched evaluation, dependence calibration and target-matched execution cannot be established by these local artifacts. The memo does not certify an operator or host as unqualified; it records evidence not established by this case.",
    "Case-history reuse and external or deleted experiments are not audited by this memo. Independent replications, effective sample size and global selection history remain unknown; repeated reports are not new evidence.",
    "Quoted utilities and fee boundaries retain the parent midpoint denominator, full-calendar weights, missing outcomes and own-leg commission assumptions. Overlapping opportunities are not a funded portfolio or verified fills. Synthetic inputs remain method checks.",
    "Exports remain private, omit raw prices, targets, features, hypothesis context and absolute source paths, and reverify against original sources and caller pins. No formal conclusion, advancement, collection, account action or deployment is authorized.",
]


def require(ok):
    if not ok:
        raise core.StudyError(
            "BLOCKED_CASE_DECISION",
            "The original completion, requested plan or combined decision evidence did not verify. Preserve the case and original pins.",
        )


def disposition(means, exploratory):
    """The complete original five-contrast screen, never a selected favorable pair."""
    if any(v is None for v in means):
        return (
            "INCOMPLETE_MEASUREMENTS",
            "RECONCILE_MEASUREMENT_GAPS",
            "Preserve the full calendar and unknown utilities. Investigate the missing evidence; do not drop opportunities or replace unknown losses with zero.",
        )
    if any(v <= 0 for v in means):
        return (
            "OBSERVED_BENCHMARK_NOT_CLEARED",
            "DO_NOT_ADVANCE_THIS_CASE",
            "At least one fixed original-fee comparison does not improve. Diagnose it on explicitly labelled development evidence; do not extend, replace or relabel this evaluation until it passes.",
        )
    if exploratory is None or exploratory["full_family_lower_bounds_clear_hurdle"] is None:
        return (
            "DESCRIPTIVE_POSITIVE_MEANS_INSUFFICIENT_SUPPORT",
            "PLAN_SEPARATE_UNTOUCHED_EVALUATION",
            "Positive observed means lack complete planned uncertainty support. Preserve this result and justify a separate future design before its measurement intake; do not retrofit a plan to this completed case.",
        )
    if exploratory["full_family_lower_bounds_clear_hurdle"] is False:
        return (
            "EXPLORATORY_FAMILY_HURDLE_NOT_CLEARED",
            "WITHHOLD_ADVANCEMENT",
            "The planned exploratory family screen is not cleared. This is not proof of a zero or negative population effect; preserve every comparison and avoid outcome-driven extensions.",
        )
    return (
        "EXPLORATORY_POSITIVE_SCREEN_ONLY",
        "INDEPENDENT_EVIDENCE_REVIEW_REQUIRED",
        "The observed means and selected exploratory screen are positive. Independent timing, untouched evidence, a justified dependence design and target-matched execution validation remain required before any formal advancement decision.",
    )


def build(root, expected_stage, plan=None, expected_plan=None):
    root = case.private(root)
    require(type(expected_stage) is str and re.fullmatch(r"[0-9a-f]{64}", expected_stage))
    require((plan is None) == (expected_plan is None))
    require(case.load_marker(root / "completed.json")["stage_id"] == expected_stage)
    before = case.snapshot(root)
    summary = case.verify(root)
    require(summary["completion_stage_id"] == expected_stage)
    eco = economics.inspect(root, expected_stage)
    interval = None if plan is None else uncertainty.inspect(root, plan, expected_plan)
    if interval is not None:
        require(interval["completion_stage_id"] == expected_stage)
    require(
        eco["completion_stage_id"] == expected_stage
        and eco["model_id"] == summary["model_id"]
        and eco["journal_id"] == summary["journal_id"]
    )
    original = summary["analysis"]
    pairs = original["contrasts"]
    require([(c["candidate"], c["control"]) for c in pairs] == list(case.models.trial.CONTRASTS))
    if interval is not None:
        for left, right in zip(pairs, interval["analysis"]["contrasts"], strict=True):
            a, b = left["mean_difference_bps"], right["mean_difference_bps"]
            require((left["candidate"], left["control"]) == (right["candidate"], right["control"]))
            require(
                a is None
                and b is None
                or a is not None
                and b is not None
                and math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-9)
            )
    means = [c["mean_difference_bps"] for c in pairs]
    finding, action, explanation = disposition(
        means, None if interval is None else interval["analysis"]
    )
    synthetic = summary["evidence_kind"] == "synthetic"
    absolute = original["policies"]["cross_cost_gate"]["mean_net_bps"]
    incremental = next(
        c["mean_difference_bps"]
        for c in pairs
        if (c["candidate"], c["control"]) == ("cross_cost_gate", "local_cost_gate")
    )
    require(case.snapshot(root) == before)
    methods = {
        **eco["methods"],
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
    }
    if interval is not None:
        methods.update(interval["methods"])
    return dict(
        kind="PRIVATE_CASE_DECISION_MEMO_V1",
        question=case.QUESTION,
        conclusion="SYNTHETIC_METHOD_CHECK_ONLY" if synthetic else finding,
        descriptive_finding=finding,
        research_action="VALIDATE_WITH_GENUINE_QUALIFIED_EVIDENCE" if synthetic else action,
        next_action="This invented case checks mechanics only. Preserve its result; genuine evidence with independent timing, a justified future design and execution validation is required to study the economic hypothesis."
        if synthetic
        else explanation,
        descriptive_next_action=explanation,
        evidence_kind=summary["evidence_kind"],
        evidence_scope="One completed local private case; unauthenticated chronology and source; no global history or live execution audit",
        pins={
            k: summary[k]
            for k in (
                "trained_stage_id",
                "decision_stage_id",
                "model_id",
                "origin_id",
                "journal_id",
                "completion_stage_id",
            )
        },
        plan_id=expected_plan,
        uncertainty_selection="NOT_SUPPLIED"
        if interval is None
        else "EXPLICIT_ORIGINAL_PLAN_VERIFIED",
        opportunities=original["total_opportunities"],
        complete_measurement_coverage=original["complete_measurement_coverage"],
        policies=original["policies"],
        contrasts=pairs,
        economic_readout=dict(
            original_fee_bps_per_fill=eco["original_fee_bps_per_fill"],
            absolute_cross_mean_bps=absolute,
            cross_minus_local_mean_bps=incremental,
            accounting_state=economics.accounting_state(absolute, incremental),
            all_original_contrast_means_positive=None
            if any(v is None for v in means)
            else all(v > 0 for v in means),
            policies=eco["policies"],
            contrasts=eco["contrasts"],
            fixed_fee_scenarios=eco["scenarios"],
        ),
        exploratory_uncertainty=None if interval is None else interval["analysis"],
        unmet_formal_evidence_requirements=[
            "Independent registration and authenticated chronology/source/forecast delivery",
            "Untouched evaluation and complete selection/reuse history",
            "Qualified acquisition and empirically justified dependence, uncertainty and power design",
            "Target-instrument fill, fee, inventory and execution-error validation",
        ],
        reuse_audit="NOT_CHECKED_BY_THIS_MEMO",
        independent_replications=None,
        effective_sample_size=None,
        source_inventory_sha256=case.digest(before),
        methods=methods,
        source_authentication_established=False,
        formal_conclusion_authorized=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        account_actions_performed=0,
        new_observations=0,
        decision="DO_NOT_DEPLOY",
        limitations=list(LIMITS),
    )


def render(r):
    def number(v):
        return "WITHHELD" if v is None else f"{v:.6f}"

    e = r["economic_readout"]
    text = f"# Private research decision memo\n\n**{r['conclusion']} · DO_NOT_DEPLOY**\n\n"
    text += "## Question and scope\n\n" + r["question"] + "\n\n" + r["evidence_scope"] + "\n\n"
    text += f"Opportunities: {r['opportunities']}. Complete quoted measurement coverage: {r['complete_measurement_coverage']}. Original commission: {e['original_fee_bps_per_fill']} bps per fill.\n\n"
    text += (
        "## Conclusion and next action\n\n"
        + r["research_action"]
        + ": "
        + r["next_action"]
        + "\n\n"
    )
    text += "Descriptive fixed-family finding: " + r["descriptive_finding"] + ".\n\n"
    text += f"Absolute cross cost-gate mean: **{number(e['absolute_cross_mean_bps'])} bps/opportunity**. Paired cross minus local cost-gate: **{number(e['cross_minus_local_mean_bps'])} bps/opportunity**.\n\n"
    text += (
        "Accounting state: "
        + e["accounting_state"]
        + ". Relative improvement is separate from positive absolute value; all five original comparisons remain required.\n\n"
    )
    text += "## Original-fee comparison family\n\n| Candidate minus control | Paired mean bps | Unknown pairs |\n|---|---:|---:|\n"
    for c in r["contrasts"]:
        text += f"| {c['candidate']} minus {c['control']} | {number(c['mean_difference_bps'])} | {c['unknown_pairs']} |\n"
    text += "\n## Planned uncertainty\n\n"
    if r["exploratory_uncertainty"] is None:
        text += "NOT_SUPPLIED. No selected plan was audited. This does not establish whether another saved plan exists; no retrospective analysis plan is created.\n"
    else:
        a = r["exploratory_uncertainty"]
        text += f"Original plan `{r['plan_id']}`. Status: {a['status']}; complete declared clock blocks: {a['complete_clock_blocks']}. Nominal five-comparison family alpha: 0.05.\n\n"
        text += "| Candidate minus control | Exploratory 99% marginal interval (bps) | Status |\n|---|---|---|\n"
        for c in a["contrasts"]:
            bounds = (
                "WITHHELD"
                if c["interval"] is None
                else f"[{c['interval'][0]:.6f}, {c['interval'][1]:.6f}]"
            )
            text += f"| {c['candidate']} minus {c['control']} | {bounds} | {c['status']} |\n"
    text += (
        "\n## Requirements not established by this case\n\n"
        + "\n".join("- " + v for v in r["unmet_formal_evidence_requirements"])
        + "\n\n"
    )
    text += "Reuse history is not audited by this memo. Independent replications and effective sample size remain unknown.\n\n"
    text += (
        "Completion pin: `"
        + r["pins"]["completion_stage_id"]
        + "`. Source inventory: `"
        + r["source_inventory_sha256"]
        + "`.\n\n"
    )
    text += "## Interpretation limits\n\n" + "\n".join("- " + s for s in LIMITS) + "\n"
    return text, brief.html_document(text)


def write(root, expected_stage, out, plan=None, expected_plan=None):
    root, out = case.private(root), case.private(out)
    require(not out.exists() and not out.resolve().is_relative_to(root.resolve()))
    require(plan is None or not out.resolve().is_relative_to(case.private(plan).resolve()))
    r = build(root, expected_stage, plan, expected_plan)
    out.mkdir(parents=True, mode=0o700)
    core.save(out / "decision.json", r)
    md, page = render(r)
    (out / "MEMO.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(root, expected_stage, out, plan=None, expected_plan=None):
    out = case.private(out)
    require(
        out.is_dir()
        and {p.name for p in out.iterdir()}
        == {"decision.json", "MEMO.md", "report.html", "checksums.json"}
    )
    raw = {p.name: case.body(p) for p in out.iterdir()}
    require(
        core.strict_json(raw["checksums.json"])
        == {n: case.models.trial.digest(v) for n, v in raw.items() if n != "checksums.json"}
    )
    r = build(root, expected_stage, plan, expected_plan)
    require(core.strict_json(raw["decision.json"]) == r)
    md, page = render(r)
    require(raw["MEMO.md"].decode() == md and raw["report.html"].decode() == page)
    return r


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("audit", "verify"))
    cli.add_argument("--case", type=Path, required=True)
    cli.add_argument("--expected-stage", required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--plan", type=Path)
    cli.add_argument("--expected-plan")
    a = cli.parse_args(argv)
    try:
        (write if a.mode == "audit" else verify)(
            a.case, a.expected_stage, a.out, a.plan, a.expected_plan
        )
        print("VERIFIED_PRIVATE_CASE_DECISION; DO_NOT_DEPLOY.")
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        RecursionError,
        UnicodeError,
    ):
        print("BLOCKED_CASE_DECISION: preserve original private evidence and pins.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

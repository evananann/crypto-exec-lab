"""Conditional evaluation-budget planning, separate from observed inference and enrollment."""

import argparse
import math
from pathlib import Path
from statistics import NormalDist

from research.bot import core, brief, uncertainty

EXAMPLE = Path(__file__).with_name("examples") / "design-budget-synthetic.json"
PUBLICATION = core.ROOT / "reports/design_budget_example_20261208"
MULTIPLIERS = (1.0, 1.5, 2.0)
FIELDS = {
    "schema_version",
    "evidence_kind",
    "metric",
    "label_horizon_ms",
    "block_ms",
    "evaluation_budget_ms",
    "candidate_count",
    "minimum_reduction",
    "anticipated_reduction",
    "development_block_sd",
    "family_alpha",
    "family_power",
}
LIMITS = [
    "Planning only: inputs are hypothetical or caller-supplied assumptions. No outcomes are read, no variance is estimated, and no experiment is enrolled or executed.",
    "The normal-means approximation assumes independent, stationary, equally weighted complete block means with a known worst-comparison standard deviation. Neither independence, stationarity, variance nor normal approximation is verified.",
    "The anticipated reduction must hold separately against local-only and zero for every declared candidate. A favorable average across controls is insufficient. The supplied SD is assumed to upper-bound every paired comparison.",
    "Alpha is Bonferroni allocated across two-sided intervals for the full two-controls-per-candidate family. Failure probability is also union-bound allocated across comparisons to target the all-comparison power bound; comparison independence is not assumed.",
    "Block duration covering the label horizon is only a necessary design guard; overlapping labels, serial dependence and cross-block regime shifts can invalidate the independent-block approximation. Longer blocks are not automatically independent.",
    "Budget counts complete evaluation blocks only, assuming complete eligible coverage. Training, warm-up, label completion, missing blocks, outages and operational qualification require additional collection time. No calendar finish date is promised.",
    "The minimum reporting floor of 20 blocks matches the current exploratory evaluator. It is not a power or coverage guarantee. This planner does not establish power for the actual percentile-bootstrap implementation.",
    "All three fixed noise multipliers are retained; no candidate, block length or favorable scenario is selected. Development variance estimation and selection uncertainty are not quantified.",
    "MAE reductions have bps units and MSE reductions have bps-squared units. These are forecast-loss hurdles, not net returns, transaction-cost budgets or proof of trading value.",
    "A saved local design and its hashes establish reproducibility, not independent preregistration, untouched data, authenticated provenance, formal power, research advancement or deployment readiness.",
]


def require(ok):
    if not ok:
        raise core.StudyError(
            "INVALID_DESIGN_ASSUMPTIONS",
            "Provide the exact planning schema, finite assumptions, a positive improvement above the hurdle and a block covering the label horizon.",
        )


def validate(request):
    require(isinstance(request, dict) and set(request) == FIELDS)
    require(type(request["schema_version"]) is int and request["schema_version"] == 1)
    require(request["evidence_kind"] in ("synthetic", "user_supplied_assumptions"))
    require(request["metric"] in ("mae", "mse"))
    for key, low, high in [
        ("label_horizon_ms", 1, 86400000),
        ("block_ms", 1, 86400000),
        ("evaluation_budget_ms", 1, 366 * 86400000),
        ("candidate_count", 1, 20),
    ]:
        require(type(request[key]) is int and low <= request[key] <= high)
    require(request["block_ms"] >= request["label_horizon_ms"])
    for key, low, high in [
        ("minimum_reduction", 0, 1e6),
        ("anticipated_reduction", 1e-12, 1e6),
        ("development_block_sd", 1e-12, 1e6),
        ("family_alpha", 0.001, 0.1),
        ("family_power", 0.5, 0.99),
    ]:
        x = request[key]
        require(type(x) in (int, float) and math.isfinite(x) and low <= x <= high)
    require(request["anticipated_reduction"] - request["minimum_reduction"] >= 1e-12)
    return dict(request)


def methods():
    paths = (Path(__file__), Path(core.__file__), Path(brief.__file__), Path(uncertainty.__file__))
    return {str(p.relative_to(core.ROOT)): core.sha(p) for p in paths}


def power_bound(blocks, effect_gap, sd, critical, comparisons):
    if blocks == 0:
        return dict(marginal_detection_probability=0.0, all_comparison_power_lower_bound=0.0)
    marginal = NormalDist().cdf(math.sqrt(blocks) * effect_gap / sd - critical)
    return dict(
        marginal_detection_probability=marginal,
        all_comparison_power_lower_bound=max(0.0, 1 - comparisons * (1 - marginal)),
    )


def evaluate(request):
    r = validate(request)
    m = 2 * r["candidate_count"]
    normal = NormalDist()
    z_alpha = normal.inv_cdf(1 - r["family_alpha"] / (2 * m))
    marginal_power = 1 - (1 - r["family_power"]) / m
    z_power = normal.inv_cdf(marginal_power)
    gap = r["anticipated_reduction"] - r["minimum_reduction"]
    available = r["evaluation_budget_ms"] // r["block_ms"]
    scenarios = []
    for multiplier in MULTIPLIERS:
        sd = r["development_block_sd"] * multiplier
        # Required count targets a UNION-BOUND lower bound for all comparisons,
        # not per-comparison power or a product assuming independent controls.
        analytic = math.ceil(((z_alpha + z_power) * sd / gap) ** 2)
        required = max(uncertainty.MIN_BLOCKS, analytic)
        at_budget = power_bound(available, gap, sd, z_alpha, m)
        scenarios.append(
            dict(
                sd_multiplier=multiplier,
                assumed_block_sd=sd,
                analytic_blocks_required=analytic,
                blocks_required_with_reporting_floor=required,
                evaluation_span_ms=required * r["block_ms"],
                complete_blocks_in_budget=available,
                blocks_short_of_design=max(0, required - available),
                meets_conditional_design=available >= required,
                minimum_anticipated_reduction_for_budget=None
                if available == 0
                else r["minimum_reduction"] + (z_alpha + z_power) * sd / math.sqrt(available),
                at_budget=at_budget,
                at_required_blocks=power_bound(required, gap, sd, z_alpha, m),
            )
        )
    return dict(
        schema_version=1,
        status="CONDITIONAL_PLANNING_ONLY",
        request=r,
        question="How many evaluation blocks might a declared forecast improvement require?",
        unit="bps_mae_reduction" if r["metric"] == "mae" else "bps_squared_mse_reduction",
        comparison_family_size=m,
        controls=["local_only", "zero"],
        two_sided_family_alpha=r["family_alpha"],
        critical_normal_quantile=z_alpha,
        marginal_power_required=marginal_power,
        power_normal_quantile=z_power,
        improvement_above_hurdle=gap,
        minimum_reporting_blocks=uncertainty.MIN_BLOCKS,
        scenarios=scenarios,
        methods=methods(),
        limitations=list(LIMITS),
        all_scenarios_meet_conditional_design=all(s["meets_conditional_design"] for s in scenarios),
        outcomes_read=0,
        observations_acquired=0,
        candidate_selection_performed=False,
        formal_power_established=False,
        block_independence_verified=False,
        development_variance_authenticated=False,
        holdout_enrolled=False,
        experiment_executed=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        next_action="Use a separate sealed development pilot to justify the worst-comparison block SD and dependence length. Freeze the complete candidate/control family and an untouched evaluation calendar before outcomes. Qualify acquisition and execution separately; do not enroll or stop a campaign based only on this approximation.",
    )


def render(result):
    r = result["request"]
    text = "# Plan an economically meaningful next forecast experiment\n\n"
    text += "**Conditional planning only. No experiment or holdout is enrolled.**\n\n"
    text += f"Evidence class: {r['evidence_kind']}. Units: {result['unit']}. Anticipated reduction {r['anticipated_reduction']} versus hurdle {r['minimum_reduction']}, for every one of {result['comparison_family_size']} candidate/control comparisons.\n\n"
    text += f"Two-sided family alpha: {r['family_alpha']}; target all-comparison power bound: {r['family_power']}. Normal approximation with Bonferroni alpha and union-bound failure allocation. These inputs are assumptions, not validated power.\n\n"
    text += "| SD multiplier | Assumed block SD | Blocks required, including reporting floor | Evaluation hours required | Complete blocks in budget | Conditional power lower bound at budget | Budget meets design? |\n|---|---:|---:|---:|---:|---:|---|\n"
    for s in result["scenarios"]:
        text += f"| {s['sd_multiplier']} | {s['assumed_block_sd']:.6g} | {s['blocks_required_with_reporting_floor']} | {s['evaluation_span_ms'] / 3600000:.6f} | {s['complete_blocks_in_budget']} | {s['at_budget']['all_comparison_power_lower_bound']:.6f} | {s['meets_conditional_design']} |\n"
    text += "\nComplete evaluation span excludes training, warm-up, final-label completion and operational gaps. No finish date or guaranteed sample sufficiency is established.\n\n"
    text += "## Calculation\n\nFor m comparisons, zα = Φ⁻¹(1 − α/(2m)) and zβ = Φ⁻¹(1 − (1 − power)/m). Required blocks = ceil(((zα + zβ) × block_SD / (anticipated_reduction − hurdle))²), subject to the separate 20-block reporting floor. The all-comparison power lower bound is max(0, 1 − m × (1 − marginal_power)).\n\n"
    text += "## Next action\n\n" + result["next_action"] + "\n\n## Limits\n\n"
    text += "\n".join("- " + v for v in LIMITS) + "\n"
    return text, brief.html_document(text).replace(
        "<title>Research decision brief</title>", "<title>Conditional experiment design</title>"
    )


def write(request, out):
    result = evaluate(request)
    out = Path(out)
    if out.resolve().is_relative_to(core.ROOT):
        parts = out.resolve().relative_to(core.ROOT).parts
        require(result["request"]["evidence_kind"] == "synthetic")
        require(
            (len(parts) > 2 and parts[:2] == ("data", "raw"))
            or (len(parts) == 2 and parts[0] == "reports")
        )
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    core.save(out / "request.json", result["request"])
    core.save(out / "result.json", result)
    md, html = render(result)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def verify(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    expected = {"request.json", "result.json", "README.md", "report.html"}
    require({p.name for p in out.iterdir()} == expected | {"checksums.json"})
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {n: core.sha(out / n) for n in expected}
    )
    r = evaluate(core.strict_json((out / "request.json").read_bytes()))
    require(core.strict_json((out / "result.json").read_bytes()) == r)
    md, html = render(r)
    require((out / "README.md").read_text() == md and (out / "report.html").read_text() == html)
    return r


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="mode", required=True)
    p = commands.add_parser("plan")
    p.add_argument("--request", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("verify")
    p.add_argument("--out", type=Path, required=True)
    args = cli.parse_args(argv)
    if args.mode == "plan":
        require(args.request.is_file() and args.request.stat().st_size <= 16384)
        r = write(core.strict_json(args.request.read_bytes()), args.out)
    else:
        r = verify(args.out)
    print(
        f"{r['status']}: {r['comparison_family_size']} comparisons; all three noise scenarios retained; no enrollment or formal power established."
    )


if __name__ == "__main__":
    main()

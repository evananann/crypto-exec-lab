"""Optional premeasurement plans and exploratory paired clock-block case intervals."""

import argparse
import math
from pathlib import Path
import re

import numpy as np

from research.bot import brief, core, model_case as case

MIN_BLOCKS = 20
MAX_DRAWS = 2_000_000
FAMILY_ALPHA = 0.05
DEFAULT = dict(block_ms=10000, replications=2000, seed=42, minimum_effect_bps=0)
LIMITS = [
    "Exploratory conditional uncertainty only. The separate plan is accepted only while the pinned case awaits measurements, but local hashes and stage order do not authenticate creation time, prior inspection, unseen data or independent preregistration.",
    "All five original contrasts are retained at the original fee and original decisions. Shared nonoverlapping clock-block draws preserve pairing and comparison dependence. No candidate, fee, block length or favorable interval is selected.",
    "Two-sided percentile intervals allocate alpha=0.05 across the fixed five-comparison family by Bonferroni. Their conditional coverage depends on the bootstrap assumptions; nominal family allocation does not establish finite-sample coverage or correct external searches, repeated looks or other cases.",
    "The original full equal-weight calendar is retained. Any unknown member of the contrast family withholds all resampling. No missing row is dropped or converted to zero; known abstention remains zero under the original utility contract.",
    "Blocks must cover the five-second horizon, align to the declared grid and divide the complete calendar. Twenty blocks is an administrative floor, not effective sample size, independence, power or a coverage guarantee. Stationarity and adequate dependence capture are unverified.",
    "An empirical constant block series withholds its interval rather than reporting a zero-width population-confidence claim. Other nondegenerate contrasts may retain exploratory intervals, but an unsupported contrast prevents a full-family positive screen.",
    "Synthetic cases remain invented method checks. Supplied cases and declared clocks remain unauthenticated; quoted utility is not actual fills, an inventory-constrained return series or execution calibration. Reused data do not become independent replications.",
    "Plans and results are private and immutable. No retrospective plan is created for an already completed or partially scored case; old cases and verdicts remain unchanged. Formal conclusions, research advancement and deployment remain unauthorized.",
]


def require(ok):
    if not ok:
        raise core.StudyError(
            "BLOCKED_CASE_UNCERTAINTY",
            "The original case pin, premeasurement plan, full calendar or exploratory interval audit did not verify. Preserve original cases and plans.",
        )


def settings(value, request):
    require(type(value) is dict and set(value) == set(DEFAULT))
    for k, lo, hi in (
        ("block_ms", 5000, 86400000),
        ("replications", 1000, 10000),
        ("seed", 0, 2**32 - 1),
    ):
        require(type(value[k]) is int and lo <= value[k] <= hi)
    effect = value["minimum_effect_bps"]
    require(type(effect) in (int, float) and math.isfinite(effect) and 0 <= effect <= 1000)
    cal = request["calendar"]
    span = cal["end_ms"] - cal["start_ms"]
    require(value["block_ms"] % cal["grid_ms"] == 0 and span % value["block_ms"] == 0)
    require(span // value["block_ms"] * value["replications"] <= MAX_DRAWS)
    return dict(value)


def payload(summary, config):
    return dict(
        kind="PRIVATE_PREMEASUREMENT_UNCERTAINTY_PLAN_V1",
        decision_stage_id=summary["decision_stage_id"],
        model_id=summary["model_id"],
        journal_id=summary["journal_id"],
        trial_request=summary["declared_trial_request"],
        settings=settings(config, summary["declared_trial_request"]),
        contrasts=[list(c) for c in case.models.trial.CONTRASTS],
        family_alpha=FAMILY_ALPHA,
        numpy_version=np.__version__,
        methods={
            **case.methods(),
            str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
        },
        creation_time_authenticated=False,
        independent_registration=False,
    )


def prepare(root, expected_stage, config, plan):
    root, plan = case.private(root), case.private(plan)
    require(type(expected_stage) is str and re.fullmatch(r"[0-9a-f]{64}", expected_stage))
    require(case.load_marker(root / "decided.json")["stage_id"] == expected_stage)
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
    p = payload(summary, config)
    require(case.snapshot(root) == before)
    result = dict(plan_id=case.digest(p), payload=p)
    plan.mkdir(parents=True, mode=0o700)
    core.save(plan / "draft.json", p)
    require(case.snapshot(root) == before)
    core.save(
        plan / "plan.json",
        dict(plan_id=result["plan_id"], payload_sha256=core.sha(plan / "draft.json")),
    )
    return result


def load_plan(root, plan, expected_plan=None, summary=None):
    plan = case.private(plan)
    require(plan.is_dir() and {p.name for p in plan.iterdir()} == {"draft.json", "plan.json"})
    marker = core.strict_json(case.body(plan / "plan.json"))
    raw = case.body(plan / "draft.json")
    require(
        type(marker) is dict
        and set(marker) == {"plan_id", "payload_sha256"}
        and marker["payload_sha256"] == case.models.trial.digest(raw)
    )
    r = dict(plan_id=marker["plan_id"], payload=core.strict_json(raw))
    require(
        type(r) is dict
        and set(r) == {"plan_id", "payload"}
        and r["plan_id"] == case.digest(r["payload"])
    )
    require(expected_plan is None or expected_plan == r["plan_id"])
    summary = case.verify(case.private(root)) if summary is None else summary
    require(
        summary["decision_stage_id"] is not None
        and r["payload"] == payload(summary, r["payload"]["settings"])
    )
    return r


def resample(matrix, config, calendar):
    """One original-fee full-calendar vector and one shared draw family."""
    config = settings(config, dict(calendar=calendar))
    n = (calendar["end_ms"] - calendar["start_ms"]) // calendar["grid_ms"]
    require(len(matrix) == n and all(len(row) == 5 for row in matrix))
    size = config["block_ms"] // calendar["grid_ms"]
    count = n // size
    result = dict(
        method="paired_fixed_clock_block_percentile_bootstrap",
        settings=config,
        calendar_opportunities=n,
        block_points=size,
        complete_clock_blocks=count,
        minimum_blocks=MIN_BLOCKS,
        family_alpha=FAMILY_ALPHA,
        comparison_count=5,
        marginal_interval_level=1 - FAMILY_ALPHA / 5,
        resampling_performed=False,
        full_family_lower_bounds_clear_hurdle=None,
        contrasts=[],
    )
    unknown = sum(any(v is None for v in row) for row in matrix)
    result["opportunities_with_any_unknown_contrast"] = unknown
    for column, (candidate, control) in enumerate(case.models.trial.CONTRASTS):
        values = [row[column] for row in matrix]
        require(all(v is None or type(v) in (float, int) and math.isfinite(v) for v in values))
        missing = sum(v is None for v in values)
        result["contrasts"].append(
            dict(
                candidate=candidate,
                control=control,
                unknown_pairs=missing,
                mean_difference_bps=None if missing else math.fsum(values) / n,
                status="NOT_RUN_UNKNOWN_FAMILY" if unknown else "NOT_RUN_TOO_FEW_BLOCKS",
                interval=None,
                bootstrap_se=None,
            )
        )
    if unknown or count < MIN_BLOCKS:
        result["status"] = "NOT_RUN_UNKNOWN_FAMILY" if unknown else "NOT_RUN_TOO_FEW_BLOCKS"
        return result
    blocks = np.asarray(matrix, dtype=np.float64).reshape(count, size, 5).mean(axis=1)
    valid = np.any(blocks != blocks[0], axis=0)
    if not bool(np.any(valid)):
        for c in result["contrasts"]:
            c["status"] = "NOT_RUN_DEGENERATE_BLOCKS"
        result["status"] = "NOT_RUN_DEGENERATE_FAMILY"
        return result
    rng = np.random.default_rng(config["seed"])
    indices = rng.integers(0, count, size=(config["replications"], count))
    draws = blocks[indices].mean(axis=1)
    tail = FAMILY_ALPHA / (2 * 5)
    for i, c in enumerate(result["contrasts"]):
        if not valid[i]:
            c["status"] = "NOT_RUN_DEGENERATE_BLOCKS"
            continue
        bounds = np.quantile(draws[:, i], [tail, 1 - tail])
        if bounds[0] >= bounds[1]:
            c["status"] = "NOT_RUN_DEGENERATE_RESAMPLES"
            continue
        c.update(
            status="EXPLORATORY_INTERVAL_ONLY",
            interval=[float(v) for v in bounds],
            bootstrap_se=float(np.std(draws[:, i], ddof=1)),
        )
    all_reported = all(c["interval"] is not None for c in result["contrasts"])
    result.update(
        resampling_performed=True,
        status="EXPLORATORY_FAMILY_INTERVALS" if all_reported else "PARTIAL_DEGENERATE_FAMILY",
        full_family_lower_bounds_clear_hurdle=all(
            c["interval"][0] > config["minimum_effect_bps"] for c in result["contrasts"]
        )
        if all_reported
        else None,
    )
    return result


def inspect(root, plan, expected_plan):
    root = case.private(root)
    # A wrong caller plan pin fails before numerical case verification.
    p = case.private(plan)
    original = core.strict_json(case.body(p / "plan.json"))
    require(
        type(original) is dict
        and type(expected_plan) is str
        and re.fullmatch(r"[0-9a-f]{64}", expected_plan)
        and original.get("plan_id") == expected_plan
    )
    before = case.snapshot(root)
    plan_before = case.snapshot(p)
    summary = case.verify(root)
    require(summary["state"] in ("COMPLETED_DESCRIPTIVE", "COMPLETED_WITH_UNKNOWNS"))
    frozen = load_plan(root, plan, expected_plan, summary)
    raw = core.strict_json(case.body(root / "result/result.json"))
    matrix = []
    for row in raw["opportunities"]:
        matrix.append(
            [
                None
                if row["policies"][a]["net_bps"] is None or row["policies"][b]["net_bps"] is None
                else row["policies"][a]["net_bps"] - row["policies"][b]["net_bps"]
                for a, b in case.models.trial.CONTRASTS
            ]
        )
    analysis = resample(
        matrix, frozen["payload"]["settings"], summary["declared_trial_request"]["calendar"]
    )
    for c, old in zip(analysis["contrasts"], raw["contrasts"], strict=True):
        require(c["unknown_pairs"] == old["unknown_pairs"])
        require(
            c["mean_difference_bps"] is None
            and old["mean_difference_bps"] is None
            or c["mean_difference_bps"] is not None
            and math.isclose(
                c["mean_difference_bps"], old["mean_difference_bps"], rel_tol=1e-10, abs_tol=1e-9
            )
        )
    require(case.snapshot(root) == before and case.snapshot(p) == plan_before)
    return dict(
        kind="PRIVATE_CASE_PLANNED_UNCERTAINTY_V1",
        plan_id=expected_plan,
        completion_stage_id=summary["completion_stage_id"],
        evidence_kind=summary["evidence_kind"],
        finding="SYNTHETIC_METHOD_CHECK_ONLY"
        if summary["evidence_kind"] == "synthetic"
        else "EXPLORATORY_UNAUTHENTICATED_QUOTED_UTILITY",
        analysis=analysis,
        methods=frozen["payload"]["methods"],
        numpy_version=np.__version__,
        full_measurement_coverage=raw["complete_measurement_coverage"],
        creation_time_authenticated=False,
        independent_registration=False,
        formal_conclusion_authorized=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        account_actions_performed=0,
        new_observations=0,
        decision="DO_NOT_DEPLOY",
        limitations=list(LIMITS),
    )


def render(r):
    a = r["analysis"]
    text = f"# Planned exploratory case uncertainty\n\n**{r['finding']} · DO_NOT_DEPLOY**\n\n"
    text += f"Plan: `{r['plan_id']}`. Status: {a['status']}. Calendar opportunities: {a['calendar_opportunities']}; complete declared clock blocks: {a['complete_clock_blocks']}.\n\n"
    text += "Units: original-fee quoted net bps per full-calendar opportunity. Five fixed comparisons; Bonferroni nominal family alpha 0.05, 99% two-sided marginal percentile intervals. No formal coverage or independence claim.\n\n"
    text += "| Candidate minus control | Mean difference | Exploratory interval | Status |\n|---|---:|---|---|\n"
    for c in a["contrasts"]:
        mean = "WITHHELD" if c["mean_difference_bps"] is None else f"{c['mean_difference_bps']:.6f}"
        interval = (
            "WITHHELD"
            if c["interval"] is None
            else f"[{c['interval'][0]:.6f}, {c['interval'][1]:.6f}]"
        )
        text += f"| {c['candidate']} minus {c['control']} | {mean} | {interval} | {c['status']} |\n"
    text += "\n" + "\n".join("- " + s for s in LIMITS) + "\n"
    return text, brief.html_document(text)


def write(root, plan, expected_plan, out):
    root, plan, out = case.private(root), case.private(plan), case.private(out)
    require(
        not out.exists()
        and not out.resolve().is_relative_to(root.resolve())
        and not out.resolve().is_relative_to(plan.resolve())
    )
    r = inspect(root, plan, expected_plan)
    out.mkdir(parents=True, mode=0o700)
    core.save(out / "uncertainty.json", r)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(root, plan, expected_plan, out):
    out = case.private(out)
    require(
        out.is_dir()
        and {p.name for p in out.iterdir()}
        == {"uncertainty.json", "README.md", "report.html", "checksums.json"}
    )
    raw = {p.name: case.body(p) for p in out.iterdir()}
    require(
        core.strict_json(raw["checksums.json"])
        == {n: case.models.trial.digest(v) for n, v in raw.items() if n != "checksums.json"}
    )
    r = inspect(root, plan, expected_plan)
    require(core.strict_json(raw["uncertainty.json"]) == r)
    md, page = render(r)
    require(raw["README.md"].decode() == md and raw["report.html"].decode() == page)
    return r


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="mode", required=True)
    for mode in ("prepare", "audit", "verify"):
        p = sub.add_parser(mode)
        p.add_argument("--case", required=True, type=Path)
        p.add_argument("--plan", required=True, type=Path)
        if mode == "prepare":
            p.add_argument("--expected-stage", required=True)
            p.add_argument("--settings", required=True, type=Path)
        else:
            p.add_argument("--expected-plan", required=True)
            p.add_argument("--out", required=True, type=Path)
    a = cli.parse_args(argv)
    try:
        if a.mode == "prepare":
            result = prepare(
                a.case, a.expected_stage, core.strict_json(case.body(a.settings)), a.plan
            )
            print("FROZEN_LOCAL_EXPLORATORY_PLAN " + result["plan_id"])
        else:
            (write if a.mode == "audit" else verify)(a.case, a.plan, a.expected_plan, a.out)
            print("VERIFIED_EXPLORATORY_UNCERTAINTY; DO_NOT_DEPLOY.")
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
        print("BLOCKED_CASE_UNCERTAINTY: preserve private cases, plans and original pins.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

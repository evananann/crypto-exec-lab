"""Compare conditional design assumptions with a saved forecast specification, without scoring."""

import argparse
from decimal import Decimal
import hashlib
from pathlib import Path

from research.bot import core, decisions, challengers, design_budget, brief

LIMITS = [
    "Specification review only. Source bytes and frozen methods are verified, but forecast rows, outcomes, alignment, eligibility and actual complete blocks are not parsed or scored.",
    "A matching declared calendar is not proof of delivered observations, independent blocks, authenticated variance, actual power, source completeness or out-of-time evaluation.",
    "The normal-model design remains distinct from the evaluator's exploratory percentile bootstrap. Matching settings cannot validate the bootstrap's power or coverage.",
    "Candidate count and frozen input hashes are checked. The original design does not preregister model identities, code, training procedure, hypothesis search history or a genuinely unseen calendar.",
    "Planning power is an assumption, not a requirement enforced by the empirical evaluator. Anticipated effect and development SD have no measured counterparts in the protocol and are not validated by this review.",
    "The review never edits a plan, extends a calendar, drops a candidate, prepares a replacement, runs a study, enrolls a holdout or enables trading. A mismatch requires an explicit new design or protocol; preserve old attempts.",
]


def require(ok):
    if not ok:
        raise core.StudyError(
            "BLOCKED_DESIGN_REVIEW",
            "The bounded request, supported frozen forecast protocol or retained review did not verify.",
        )


def digest(value):
    return hashlib.sha256(core.encoded(value)).hexdigest()


def methods():
    modules = (design_budget, core, decisions, challengers, brief)
    paths = [Path(__file__), *(Path(m.__file__) for m in modules)]
    return {str(p.relative_to(core.ROOT)): core.sha(p) for p in paths}


def review(request, protocol):
    plan = design_budget.evaluate(request)
    require(isinstance(protocol, dict))
    product = protocol.get("product")
    if product == challengers.PRODUCT:
        challengers.validate(protocol)
        contracts = [c["protocol"] for c in protocol["candidates"]]
    elif product == decisions.PRODUCT:
        decisions.validate(protocol)
        contracts = [protocol]
    else:
        raise core.StudyError(
            "UNSUPPORTED_DESIGN_PROTOCOL",
            "Review supports frozen CSV forecast benchmark or challenger specifications only; no market fitting, cost-study substitution or automatic conversion.",
        )
    require(
        all(
            c["evaluation"]["source"] == "csv" and c["evaluation"]["data_state"] == "ATTACHED"
            for c in contracts
        )
    )
    r = plan["request"]
    checks = []

    def check(name, expected, actual):
        labels = {
            "candidate_count": "Candidate count",
            "comparison_family_size": "Comparison family size",
            "controls": "Controls",
            "metric": "Primary loss",
            "target_horizon_ms": "Target horizon (ms)",
            "family_alpha": "Two-sided family alpha",
            "interval_requested": "Interval analysis requested",
            "block_ms": "Block duration (ms)",
            "minimum_reduction": "Required loss reduction",
            "evaluation_span_ms": "Evaluation span (ms)",
            "complete_planned_blocks": "Complete planned block boundaries",
        }
        parts = name.split(":")
        label = labels[parts[-1]]
        if len(parts) == 2:
            label = "Candidate " + parts[0].split("_")[-1] + ": " + label
        checks.append(
            dict(
                name=name, label=label, planned=expected, frozen=actual, matched=expected == actual
            )
        )

    check("candidate_count", r["candidate_count"], len(contracts))
    check(
        "comparison_family_size",
        plan["comparison_family_size"],
        contracts[0]["policy"]["family_size"],
    )
    for i, c in enumerate(contracts):
        e = c["evaluation"]
        policy = c["policy"]
        meta = e["metadata"]
        inf = e["inference"]
        prefix = f"candidate_{i + 1}:"
        check(prefix + "controls", ["baseline", "zero"], policy["benchmarks"])
        check(prefix + "metric", r["metric"], e["parameters"]["metric"])
        check(prefix + "target_horizon_ms", r["label_horizon_ms"], e["parameters"]["horizon_ms"])
        # Decimal strings preserve explicit settings without making 1-.95 a
        # spurious mismatch against .05 due to binary floating subtraction.
        check(
            prefix + "family_alpha",
            str(Decimal(str(r["family_alpha"])).normalize()),
            str((Decimal(1) - Decimal(str(policy["familywise_confidence"]))).normalize()),
        )
        check(prefix + "interval_requested", True, inf is not None)
        check(prefix + "block_ms", r["block_ms"], None if inf is None else inf["block_ms"])
        check(
            prefix + "minimum_reduction",
            str(Decimal(str(r["minimum_reduction"])).normalize()),
            str(Decimal(str(policy["minimum_effect"])).normalize()),
        )
        cal = meta["calendar"]
        span = cal["end_ms"] - cal["start_ms"]
        check(prefix + "evaluation_span_ms", r["evaluation_budget_ms"], span)
        check(prefix + "complete_planned_blocks", True, span % r["block_ms"] == 0)
    matched = all(c["matched"] for c in checks)
    budget_ok = plan["all_scenarios_meet_conditional_design"]
    status = (
        "DESIGN_PROTOCOL_MISMATCH"
        if not matched
        else "SPECIFICATION_MATCH_ONLY"
        if budget_ok
        else "MATCHED_BUT_CONDITIONAL_BUDGET_SHORTFALL"
    )
    return dict(
        schema_version=1,
        status=status,
        request=r,
        planning=plan,
        checks=checks,
        planning_assumptions_kind=r["evidence_kind"],
        frozen_evidence_kinds=sorted(
            {c["evaluation"]["metadata"]["evidence_kind"] for c in contracts}
        ),
        specification_matched=matched,
        all_noise_scenarios_fit_budget=budget_ok,
        protocol_content_sha256=digest(protocol),
        request_content_sha256=digest(r),
        frozen_protocol_kind=product,
        methods=methods(),
        limitations=list(LIMITS),
        outcome_values_parsed=0,
        outcome_alignment_checked=False,
        eligible_coverage_verified=False,
        study_executed=False,
        protocol_modified=False,
        holdout_enrolled=False,
        formal_power_established=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        next_action="Keep the frozen inputs and all prior attempts. Resolve each displayed mismatch through an explicit new design or protocol before evaluation. Even a complete specification match still needs actual data-quality, coverage, dependence, provenance and untouched-evaluation checks; it grants no research advancement.",
    )


def display(value):
    if value is None:
        return "Not requested"
    if type(value) is bool:
        return "Yes" if value else "No"
    if isinstance(value, list):
        return "; ".join(display(v) for v in value)
    return {"mae": "MAE", "mse": "MSE", "baseline": "Local-only", "zero": "Predict zero"}.get(
        str(value), str(value)
    )


def render(result):
    text = "# Does the frozen study match its design assumptions?\n\n"
    text += (
        "**"
        + result["status"]
        + "**. This is a specification review, not a study result or power validation.\n\n"
    )
    text += f"Planning assumptions: {result['planning_assumptions_kind']}. Frozen source evidence class: {', '.join(result['frozen_evidence_kinds'])}. These are separate caller declarations, not authenticated provenance.\n\n"
    text += "| Setting | Planned | Frozen specification | Matches? |\n|---|---|---|---|\n"
    for row in result["checks"]:
        text += f"| {row['label']} | {display(row['planned'])} | {display(row['frozen'])} | {display(row['matched'])} |\n"
    text += (
        "\nAll noise scenarios fit the conditional budget: "
        + str(result["all_noise_scenarios_fit_budget"])
        + ".\n\n"
    )
    text += "## Next action\n\n" + result["next_action"] + "\n\n## Limits\n\n"
    text += "\n".join("- " + v for v in result["limitations"]) + "\n"
    return text, brief.html_document(text).replace(
        "<title>Research decision brief</title>", "<title>Design specification review</title>"
    )


def write(request, protocol, out):
    result = review(request, protocol)
    out = Path(out)
    if out.resolve().is_relative_to(core.ROOT):
        parts = out.resolve().relative_to(core.ROOT).parts
        require(
            request["evidence_kind"] == "synthetic"
            and result["frozen_evidence_kinds"] == ["synthetic"]
        )
        require(len(parts) > 2 and parts[:2] == ("data", "raw"))
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    core.save(out / "request.json", result["request"])
    core.save(out / "result.json", result)
    md, html = render(result)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def verify(out, protocol):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    names = {"request.json", "result.json", "README.md", "report.html"}
    require({p.name for p in out.iterdir()} == names | {"checksums.json"})
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {n: core.sha(out / n) for n in names}
    )
    r = review(core.strict_json((out / "request.json").read_bytes()), protocol)
    require(core.strict_json((out / "result.json").read_bytes()) == r)
    md, html = render(r)
    require((out / "README.md").read_text() == md and (out / "report.html").read_text() == html)
    return r


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["review", "verify"])
    cli.add_argument("--protocol", type=Path, required=True)
    cli.add_argument("--request", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    a = cli.parse_args(argv)
    try:
        require(
            a.protocol.is_file()
            and not a.protocol.is_symlink()
            and a.protocol.stat().st_size <= core.MAX_BYTES
        )
        p = core.strict_json(a.protocol.read_bytes())
        if a.mode == "review":
            require(
                a.request is not None and a.request.is_file() and a.request.stat().st_size <= 4096
            )
            r = write(core.strict_json(a.request.read_bytes()), p, a.out)
        else:
            require(a.request is None)
            r = verify(a.out, p)
        print(r["status"] + ": specification review only; no evaluation or enrollment.")
        return 0
    except (
        core.StudyError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        RecursionError,
    ):
        print(
            "BLOCKED_DESIGN_REVIEW: request, frozen source or retained review did not verify. Preserve existing records."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

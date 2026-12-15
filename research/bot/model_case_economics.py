"""Conditional fee economics for a pinned completed private case; decisions stay fixed."""

import argparse
import csv
from decimal import Decimal
from fractions import Fraction
import io
import math
from pathlib import Path
import re

from research.bot import brief, core, model_case as case

FEES = ("0", "1", "2.5", "5", "10")
LIMITS = [
    "Conditional accounting on one caller-pinned completed case, not new evidence, inference, a portfolio return or an execution validation. Synthetic cases remain method checks; supplied cases remain unauthenticated descriptive evidence.",
    "Every original policy action, quote, depth requirement, latency, horizon and calendar opportunity stays fixed. Changing commission does not rerun the cost gate or forecasts. It is a sensitivity of the original decisions, not a backtest of a newly optimized fee-aware strategy.",
    "Means use the entire original calendar, including abstentions. Any unknown active utility withholds the affected policy and contrast curves at every fee. Unknown outcomes are never dropped, filled with zero or extrapolated from surviving opportunities.",
    "The denominator is quantity times the decision midpoint, as in the original trial. Both recorded spread crossings are embedded in price-only utility; they are not deducted twice. Commission applies to each leg's own notional, so its exposure factor is not assumed to be two.",
    "A paired fee-exposure difference can be negative: a less active candidate may improve relative to its control as fees rise while still losing in absolute terms. Signed equality boundaries and strict inequality directions are retained; no fee scenario or policy is selected as optimal.",
    "A signed negative boundary is not an available rebate, maker fee tier or executable strategy. Fixed nonnegative commission scenarios are hypothetical and exclude funding, borrow, competition, impact, partial fills and liquidation economics.",
    "Quoted depth and price availability do not establish fills or scalable capacity. Overlapping five-second opportunities are not independent replications or an inventory-constrained portfolio. Local hashes and declared clocks do not authenticate chronology or unseen data.",
    "The audit reads and rechecks existing case arithmetic only. It does not change cases, admit new measurements, refit candidates, contact accounts, qualify collection, authorize advancement or permit deployment. Use the separate case-history audit to inspect retained reuse.",
]


def require(ok):
    if not ok:
        raise core.StudyError(
            "BLOCKED_CASE_ECONOMICS",
            "The original completion pin, complete private case or conditional accounting did not verify. Preserve the original case and pins.",
        )


def rational(value):
    return Fraction(Decimal(value))


def parse(raw):
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))


def quoted_pair(side, label, decision):
    entry = rational(label["entry_ask" if side == 1 else "entry_bid"])
    exit_price = rational(label["exit_bid" if side == 1 else "exit_ask"])
    reference = (rational(decision["bid"]) + rational(decision["ask"])) / 2
    return (10000 * side * (exit_price - entry) / reference, (entry + exit_price) / reference)


def curve(values):
    """Equal full-calendar mean a - b*f; None is never a zero observation."""
    unknown = sum(v is None for v in values)
    if unknown:
        return dict(
            opportunities=len(values),
            unknown_utilities=unknown,
            coefficients=None,
            price_only_mean_bps=None,
            commission_exposure_factor=None,
            equality_fee_bps_per_fill=None,
            positive_mean_condition="WITHHELD",
        )
    require(bool(values))
    a = sum((v[0] for v in values), Fraction()) / len(values)
    b = sum((v[1] for v in values), Fraction()) / len(values)
    condition = (
        "FEE_STRICTLY_BELOW_BOUNDARY"
        if b > 0
        else "FEE_STRICTLY_ABOVE_BOUNDARY"
        if b < 0
        else "ALL_NONNEGATIVE_FEES"
        if a > 0
        else "NO_STRICTLY_POSITIVE_MEAN"
    )
    return dict(
        opportunities=len(values),
        unknown_utilities=0,
        coefficients=dict(
            # Exact conversion avoids Python's decimal-string digit limit
            # without relaxing that process-wide protection.
            price_only=[str(Decimal(a.numerator)), str(Decimal(a.denominator))],
            exposure=[str(Decimal(b.numerator)), str(Decimal(b.denominator))],
        ),
        price_only_mean_bps=float(a),
        commission_exposure_factor=float(b),
        equality_fee_bps_per_fill=float(a / b) if b else None,
        positive_mean_condition=condition,
    )


def value(c, fee):
    if c["coefficients"] is None:
        return None
    a, b = (
        Fraction(*(int(Decimal(v)) for v in c["coefficients"][k]))
        for k in ("price_only", "exposure")
    )
    return float(a - b * rational(str(fee)))


def accounting_state(absolute, incremental):
    if absolute is None or incremental is None:
        return "INCOMPLETE_QUOTED_ECONOMICS"
    if absolute > 0 and incremental > 0:
        return "POSITIVE_ABSOLUTE_AND_INCREMENTAL_QUOTED_MEANS_ONLY"
    if incremental > 0:
        return "INCREMENTAL_IMPROVEMENT_WITHOUT_POSITIVE_ABSOLUTE_VALUE"
    if absolute > 0:
        return "POSITIVE_ABSOLUTE_WITHOUT_INCREMENTAL_IMPROVEMENT"
    return "NONPOSITIVE_ABSOLUTE_AND_NO_INCREMENTAL_IMPROVEMENT"


def inspect(root, expected_stage):
    root = case.private(root)
    require(type(expected_stage) is str and re.fullmatch(r"[0-9a-f]{64}", expected_stage))
    # Check the caller's completion pin before opening numerical case inputs.
    require(case.load_marker(root / "completed.json")["stage_id"] == expected_stage)
    before = case.snapshot(root)
    summary = case.verify(root)
    require(
        summary["completion_stage_id"] == expected_stage
        and summary["state"] in ("COMPLETED_DESCRIPTIVE", "COMPLETED_WITH_UNKNOWNS")
    )
    trial = case.models.trial
    result = core.strict_json(case.body(root / "result/result.json"))
    labels = parse(case.body(root / "result/labels.csv"))
    decisions = parse(case.body(root / "origin/journal/decisions.csv"))
    contract = core.strict_json(case.body(root / "origin/journal/contract.json"))
    base_fee = contract["fee_bps_per_fill"]
    rows = {name: [] for name in trial.POLICIES}
    for label, decision, opportunity in zip(
        labels, decisions, result["opportunities"], strict=True
    ):
        for name in trial.POLICIES:
            utility = opportunity["policies"][name]
            side = utility["action"]
            if utility["net_bps"] is None:
                pair = None
            elif side == 0:
                pair = (Fraction(), Fraction())
            else:
                require(side in (-1, 1) and utility["status"] == "QUOTED_FULL_DEPTH")
                pair = quoted_pair(side, label, decision)
                require(
                    math.isclose(
                        float(pair[0] - pair[1] * rational(str(base_fee))),
                        utility["net_bps"],
                        rel_tol=1e-10,
                        abs_tol=1e-9,
                    )
                )
            rows[name].append(pair)
    policies = {name: curve(values) for name, values in rows.items()}
    for name, c in policies.items():
        c["active_intents"] = result["policies"][name]["active_intents"]
    contrasts = []
    for candidate, control in trial.CONTRASTS:
        pairs = [
            None if a is None or b is None else (a[0] - b[0], a[1] - b[1])
            for a, b in zip(rows[candidate], rows[control], strict=True)
        ]
        contrasts.append(dict(candidate=candidate, control=control, **curve(pairs)))
    for name, c in policies.items():
        original = result["policies"][name]["mean_net_bps"]
        require(
            (original is None and value(c, base_fee) is None)
            or (
                original is not None
                and value(c, base_fee) is not None
                and math.isclose(original, value(c, base_fee), rel_tol=1e-10, abs_tol=1e-9)
            )
        )
    for c, old in zip(contrasts, result["contrasts"], strict=True):
        original = old["mean_difference_bps"]
        require(
            (original is None and value(c, base_fee) is None)
            or (
                original is not None
                and value(c, base_fee) is not None
                and math.isclose(original, value(c, base_fee), rel_tol=1e-10, abs_tol=1e-9)
            )
        )
    incremental = next(
        c
        for c in contrasts
        if c["candidate"] == "cross_cost_gate" and c["control"] == "local_cost_gate"
    )
    scenarios = []
    for fee in FEES:
        absolute, delta = value(policies["cross_cost_gate"], fee), value(incremental, fee)
        scenarios.append(
            dict(
                fee_bps_per_fill=float(fee),
                policy_means_bps={n: value(c, fee) for n, c in policies.items()},
                paired_mean_differences_bps=[
                    dict(candidate=c["candidate"], control=c["control"], mean_bps=value(c, fee))
                    for c in contrasts
                ],
                accounting_state=accounting_state(absolute, delta),
            )
        )
    require(case.snapshot(root) == before)
    return dict(
        kind="PRIVATE_CASE_FIXED_DECISION_ECONOMICS_V1",
        completion_stage_id=expected_stage,
        model_id=summary["model_id"],
        journal_id=summary["journal_id"],
        evidence_kind=summary["evidence_kind"],
        finding="SYNTHETIC_METHOD_CHECK_ONLY"
        if summary["evidence_kind"] == "synthetic"
        else "DESCRIPTIVE_CONDITIONAL_QUOTED_ECONOMICS",
        opportunities=result["total_opportunities"],
        complete_measurement_coverage=result["complete_measurement_coverage"],
        original_fee_bps_per_fill=float(base_fee),
        denominator="Quantity times decision midpoint; equal full-calendar opportunity weights",
        policies=policies,
        contrasts=contrasts,
        scenarios=scenarios,
        source_inventory_sha256=case.digest(before),
        methods={
            **case.methods(),
            str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
        },
        decisions_recomputed_for_scenarios=False,
        measurements_admitted=0,
        statistical_inference_performed=False,
        new_observations=0,
        account_actions_performed=0,
        research_advancement_authorized=False,
        deployment_authorized=False,
        decision="DO_NOT_DEPLOY",
        limitations=list(LIMITS),
    )


def render(r):
    def number(v):
        return "WITHHELD" if v is None else f"{v:.6f}"

    md = (
        "# Fixed-decision economics of a private model case\n\n**"
        + r["finding"]
        + " · DO_NOT_DEPLOY**\n\n"
    )
    md += f"Completion pin: `{r['completion_stage_id']}`. Full calendar: {r['opportunities']} opportunities. Original per-fill fee: {r['original_fee_bps_per_fill']} bps.\n\n"
    md += "All values are quoted bps per calendar opportunity, normalized by quantity times decision midpoint. Net(f) = price-only mean − commission exposure × f. Decisions stay fixed at every fee.\n\n"
    md += "| Policy | Price-only bps | Commission exposure | Equality fee per fill | Positive-mean condition |\n|---|---:|---:|---:|---|\n"
    for name, c in r["policies"].items():
        md += f"| {name} | {number(c['price_only_mean_bps'])} | {number(c['commission_exposure_factor'])} | {number(c['equality_fee_bps_per_fill'])} | {c['positive_mean_condition']} |\n"
    md += "\n| Paired contrast | Price-only difference | Exposure difference | Equality fee per fill | Positive-difference condition |\n|---|---:|---:|---:|---|\n"
    for c in r["contrasts"]:
        md += f"| {c['candidate']} minus {c['control']} | {number(c['price_only_mean_bps'])} | {number(c['commission_exposure_factor'])} | {number(c['equality_fee_bps_per_fill'])} | {c['positive_mean_condition']} |\n"
    md += "\n## Fixed fee scenarios\n\n| Fee per fill (bps) | Cross cost-gate mean | Cross minus local cost-gate | Accounting state |\n|---|---:|---:|---|\n"
    for s in r["scenarios"]:
        delta = next(
            c["mean_bps"]
            for c in s["paired_mean_differences_bps"]
            if c["candidate"] == "cross_cost_gate" and c["control"] == "local_cost_gate"
        )
        md += f"| {s['fee_bps_per_fill']} | {number(s['policy_means_bps']['cross_cost_gate'])} | {number(delta)} | {s['accounting_state']} |\n"
    md += "\n" + "\n".join("- " + s for s in LIMITS) + "\n"
    return md, brief.html_document(md)


def write(root, expected_stage, out):
    root, out = case.private(root), case.private(out)
    require(not out.exists() and not out.resolve().is_relative_to(root.resolve()))
    r = inspect(root, expected_stage)
    out.mkdir(parents=True, mode=0o700)
    core.save(out / "economics.json", r)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(root, expected_stage, out):
    out = case.private(out)
    require(
        out.is_dir()
        and {p.name for p in out.iterdir()}
        == {"economics.json", "README.md", "report.html", "checksums.json"}
    )
    raw = {p.name: case.body(p) for p in out.iterdir()}
    require(
        core.strict_json(raw["checksums.json"])
        == {n: case.models.trial.digest(v) for n, v in raw.items() if n != "checksums.json"}
    )
    r = inspect(root, expected_stage)
    require(core.strict_json(raw["economics.json"]) == r)
    md, page = render(r)
    require(raw["README.md"].decode() == md and raw["report.html"].decode() == page)
    return r


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("audit", "verify"))
    cli.add_argument("--case", required=True, type=Path)
    cli.add_argument("--expected-stage", required=True)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args(argv)
    try:
        (write if args.mode == "audit" else verify)(args.case, args.expected_stage, args.out)
        print("VERIFIED_CONDITIONAL_CASE_ECONOMICS; decisions fixed; DO_NOT_DEPLOY.")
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
        print(
            "BLOCKED_CASE_ECONOMICS: preserve the private case, completion pin and original export."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

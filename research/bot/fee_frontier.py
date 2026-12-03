"""Conditional commission budgets on the original fixed recorded-book scenarios."""

import argparse
from html import escape
import math
from pathlib import Path

from research.bot import core
from research.roadmap.latency_cost import DELAYS, FEES

SOURCE = core.ROOT / "reports/latency_cost_20261124"
METRIC = "roundtrip_entry_notional_bps"
LIMITATIONS = [
    "Already-inspected post-release counterfactuals on an ex-post common set; no new holdout, independent trades or population claim.",
    "Returns use entry notional and equal observed-date weights. Missing slots are not zero returns; overlapping signals are not independent trades.",
    "Both recorded spread crosses are already embedded in price-only return. Additional cost is a hypothetical round-trip penalty, not another automatic spread deduction.",
    "Commission applies to entry and exit notionals. The slope is not assumed to be exactly two; the signed boundary is not an available account fee tier.",
    "Changing fees keeps recorded prices, eligibility and fills fixed. Races, depth competition, impact, funding and margin remain uncalibrated.",
    "MAE improvements cannot be inserted as gross trading returns. This calculator does not evaluate maker rebates or authorize deployment.",
    "No delay, fee or phase is selected as an optimum. Historical holdout results are already inspected.",
]


def finite(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Finite numeric scenario values required.")
    return value


def phase_curves(phase):
    cells = phase["cells"]
    if set(cells) != {f"{d}/{f}" for d in DELAYS for f in FEES}:
        raise ValueError("Retain the complete original delay/fee family.")
    dates = set(cells["0/0"]["daily_values"])
    if not dates or len(dates) != phase["occupied_days"]:
        raise ValueError("Observed-date coverage differs.")
    curves = []
    for delay in DELAYS:
        zero = finite(cells[f"{delay}/0"]["equal_day_mean"][METRIC])
        slope = zero - finite(cells[f"{delay}/1"]["equal_day_mean"][METRIC])
        if slope <= 0:
            raise ValueError("Positive entry-plus-exit commission exposure is required.")
        fixed = []
        for fee in FEES:
            cell = cells[f"{delay}/{fee}"]
            if cell["occupied_days"] != len(dates) or set(cell["daily_values"]) != dates:
                raise ValueError("Fee/delay cells do not use identical observed dates.")
            value = finite(cell["equal_day_mean"][METRIC])
            if not math.isclose(value, zero - slope * fee, rel_tol=1e-10, abs_tol=1e-10):
                raise ValueError(
                    "Original fee cells do not reconcile to a fixed-price affine curve."
                )
            fixed.append(dict(fee_bps_per_fill=fee, mean_net_bps=value))
        curves.append(
            dict(
                delay_ms=delay,
                price_only_mean_bps=zero,
                commission_exposure_factor=slope,
                break_even_fee_bps_per_fill=zero / slope,
                original_fixed_cells=fixed,
            )
        )
    return curves


def scenario(curve, fee_bps_per_fill=5, additional_cost_bps=0):
    core.number(fee_bps_per_fill, "fee_bps_per_fill", 0, 1000)
    core.number(additional_cost_bps, "additional_cost_bps", 0, 10000)
    gross = finite(curve["price_only_mean_bps"])
    factor = finite(curve["commission_exposure_factor"])
    if factor <= 0:
        raise ValueError("Positive commission exposure required.")
    net = gross - factor * fee_bps_per_fill - additional_cost_bps
    return dict(
        delay_ms=curve["delay_ms"],
        fee_bps_per_fill=fee_bps_per_fill,
        additional_roundtrip_cost_bps=additional_cost_bps,
        conditional_mean_net_bps=net,
        fee_budget_bps_per_fill=(gross - additional_cost_bps) / factor,
        additional_cost_capacity_bps_before_extra=gross - factor * fee_bps_per_fill,
        above_zero_on_recorded_common_set=net > 1e-12,
    )


def published():
    from research.autolab.controller import latency_reproduction
    from research.roadmap.latency_publication import verify_inputs

    hashes = core.strict_json((SOURCE / "checksums.json").read_bytes())
    for name in (
        "analysis.json",
        "session-results.json",
        "protocol.json",
        "progress.json",
        "resumed-source-protocol.json",
    ):
        path = SOURCE / name
        if path.is_symlink() or core.sha(path) != hashes[name]:
            raise ValueError("Original execution supplement changed.")
    receipt = latency_reproduction({})
    report, _ = verify_inputs(SOURCE)
    phases = {}
    for name in ("development", "holdout", "full"):
        p = report["phases"][name]
        phases[name] = dict(
            planned_slots=p["planned_slots"],
            available_slots=p["supplement_available_slots"],
            observed_dates=p["occupied_days"],
            overlapping_signals=p["common_opportunities"],
            curves=phase_curves(p),
        )
    return dict(
        status="VERIFIED_CONDITIONAL_FEE_FRONTIER",
        phases=phases,
        source_analysis_sha256=core.sha(SOURCE / "analysis.json"),
        implementation_sha256=core.sha(Path(__file__)),
        reproduction=receipt,
        denominator="Entry-price notional; equal observed-date mean",
        quantity_btc=report["protocol"]["quantity_btc"],
        exit_horizon_from_signal_ms=report["protocol"]["exit_horizon_from_signal_ms"],
        original_scientific_conclusion=report["original_scientific_conclusion"],
        decision="DO_NOT_DEPLOY",
        new_observations=0,
        models_fitted=False,
        statistical_inference_performed=False,
        deployment_authorized=False,
        formal_conclusion_authorized=False,
        limitations=LIMITATIONS,
    )


def write(out, fee=5, extra=0):
    result = published()
    for phase in result["phases"].values():
        phase["scenario"] = [scenario(c, fee, extra) for c in phase["curves"]]
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "result.json", result)
    text = "# Conditional execution fee frontier\n\n**DO NOT DEPLOY.** No new observations or statistical inference.\n\n"
    text += "net(f, extra) = price-only mean − commission exposure × f − extra. All returns and extra costs use entry-notional bps; f is bps on each fill.\n\n"
    for name, phase in result["phases"].items():
        text += f"## {name}\n\n{phase['available_slots']}/{phase['planned_slots']} slots, {phase['observed_dates']} observed dates, {phase['overlapping_signals']} overlapping signals. Historical holdout results are already inspected.\n\n"
        text += "| Delay ms | Price-only mean bps | Commission factor | Fee budget/filled side bps | Scenario net bps |\n|---:|---:|---:|---:|---:|\n"
        for c, s in zip(phase["curves"], phase["scenario"]):
            text += f"| {c['delay_ms']} | {c['price_only_mean_bps']:.6f} | {c['commission_exposure_factor']:.9f} | {s['fee_budget_bps_per_fill']:.6f} | {s['conditional_mean_net_bps']:.6f} |\n"
    text += f"\nAssumed commission: {fee} bps per fill. Additional round-trip cost: {extra} bps. Signed negative fee budgets require rebates; they are never clipped to zero.\n\n"
    text += "\n".join("- " + v for v in LIMITATIONS) + "\n"
    (out / "report.md").write_text(text)
    (out / "report.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Conditional fee frontier</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>"
    )
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--fee-bps-per-fill", type=float, default=5)
    cli.add_argument("--additional-cost-bps", type=float, default=0)
    args = cli.parse_args()
    try:
        print(write(args.out, args.fee_bps_per_fill, args.additional_cost_bps)["status"])
        return 0
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, core.StudyError):
        print("BLOCKED_INTEGRITY: Source arithmetic or scenario settings did not verify.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

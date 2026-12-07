"""Fixed zero-versus-50ms economic contrast on the verified recorded-book common set."""

import argparse
import math
from pathlib import Path

from research.bot import core, brief, fee_frontier as frontier
from research.roadmap.latency_cost import COMPONENTS, DELAYS, FEES

REFERENCE_MS = 50
ALTERNATIVE_MS = 0
PRIMARY_FEE = 5
TOLERANCE = 1e-9
METRIC = "roundtrip_signal_mid_bps"
FIELDS = tuple(COMPONENTS) + (METRIC, "roundtrip_entry_notional_bps")
PUBLICATION = core.ROOT / "reports/latency_value_20261207"
CONTENT = {"result.json", "report.md", "report.html", "README.md"}
LIMITS = [
    "Descriptive fixed contrast on already-inspected, ex-post common opportunities, not a new registered experiment, untouched holdout or identified causal latency effect.",
    "All additive contributions use signal-mid notional. The separate entry-notional returns are retained but never inserted into this waterfall or subtracted from signal-notional components.",
    "Each observed day receives equal weight; within each day the original available-session means are equally weighted. Signals overlap; missing slots are not zero outcomes and counts are not independent trades.",
    "Zero-delay replay uses only quotes available by the original signal record. It is a hypothetical recorded-book benchmark, not achievable transport, race performance, actual fill probability or a best possible execution bound.",
    "Gross endpoint movement and exit quotes are held fixed. Changing arrival also changes entry spread and entry fee, so the net gain is not simply the latency-drag component.",
    "All six original delays, four fee assumptions and three phases remain visible. Historical holdout data are already inspected; no delay, phase or fee tier is selected as a winner.",
    "Algebraic break-even fees hold prices, fills, depth eligibility and weights fixed. They are not an available account fee tier, maker rebate, price-impact model or funding/margin reconciliation.",
    "Saved original replay outputs are verified and reaggregated. This report does not replay raw market tapes, submit orders, acquire new observations or establish population significance.",
]


def require(ok):
    if not ok:
        raise ValueError("Fixed latency economic contrast did not reconcile.")


def close(a, b):
    return math.isclose(a, b, rel_tol=0, abs_tol=TOLERANCE)


def finite(value):
    return frontier.finite(value)


def mean(values):
    values = list(values)
    require(bool(values))
    return math.fsum(values) / len(values)


def check_values(row, fee):
    require(isinstance(row, dict) and set(FIELDS) <= set(row))
    for key in FIELDS:
        finite(row[key])
    require(all(row[k] >= 0 for k in ("entry_spread", "exit_spread", "entry_fee", "exit_fee")))
    require(close(row[METRIC], row["gross_mid_move"] - math.fsum(row[k] for k in COMPONENTS[1:])))
    if fee == 0:
        require(row["entry_fee"] == row["exit_fee"] == 0)


def phase_result(p):
    # Also retain the existing entry-notional affine-cell checks independently.
    frontier.phase_curves(p)
    cells = p["cells"]
    dates = sorted(cells["0/0"]["daily_values"])
    require(
        all(
            type(p[k]) is int
            for k in ("occupied_days", "supplement_available_slots", "planned_slots")
        )
    )
    require(
        0
        < p["occupied_days"]
        == len(dates)
        <= p["supplement_available_slots"]
        <= p["planned_slots"]
    )
    require(type(p["common_opportunities"]) is int and p["common_opportunities"] > 0)
    for delay in DELAYS:
        for fee in FEES:
            cell = cells[f"{delay}/{fee}"]
            require(set(cell["daily_values"]) == set(dates))
            for row in [cell["equal_day_mean"], *cell["daily_values"].values()]:
                check_values(row, fee)
                if delay == 0:
                    require(close(row["latency_drag"], 0))
            for key in FIELDS:
                require(
                    close(
                        cell["equal_day_mean"][key],
                        mean(cell["daily_values"][d][key] for d in dates),
                    )
                )
            for d in dates:
                row = cell["daily_values"][d]
                reference = cells[f"50/{fee}"]["daily_values"][d]
                for key in ("gross_mid_move", "exit_spread", "exit_fee"):
                    require(close(row[key], reference[key]))
                for key in COMPONENTS[:4]:
                    require(close(row[key], cells[f"{delay}/0"]["daily_values"][d][key]))
                for key in ("entry_fee", "exit_fee"):
                    require(close(row[key], fee * cells[f"{delay}/1"]["daily_values"][d][key]))
    rows = []
    for delay in DELAYS:
        for fee in FEES:
            values = cells[f"{delay}/{fee}"]["equal_day_mean"]
            rows.append(
                dict(
                    delay_ms=delay,
                    fee_bps_per_fill=fee,
                    net_signal_mid_bps=values[METRIC],
                    net_entry_notional_bps=values["roundtrip_entry_notional_bps"],
                    components={k: values[k] for k in COMPONENTS},
                )
            )
    comparisons = []
    for fee in FEES:
        reference = cells[f"{REFERENCE_MS}/{fee}"]
        alternative = cells[f"{ALTERNATIVE_MS}/{fee}"]
        a, b = reference["equal_day_mean"], alternative["equal_day_mean"]
        contributions = {"gross_move_change": b["gross_mid_move"] - a["gross_mid_move"]}
        contributions.update({k + "_saving": a[k] - b[k] for k in COMPONENTS[1:]})
        gain = b[METRIC] - a[METRIC]
        require(close(gain, math.fsum(contributions.values())))
        daily = []
        for d in dates:
            x, y = reference["daily_values"][d], alternative["daily_values"][d]
            delta = y[METRIC] - x[METRIC]
            bridge = (
                y["gross_mid_move"]
                - x["gross_mid_move"]
                + math.fsum(x[k] - y[k] for k in COMPONENTS[1:])
            )
            require(close(delta, bridge))
            daily.append(
                dict(
                    day=d,
                    reference_net_signal_mid_bps=x[METRIC],
                    zero_delay_net_signal_mid_bps=y[METRIC],
                    difference_signal_mid_bps=delta,
                )
            )
        require(close(gain, mean(d["difference_signal_mid_bps"] for d in daily)))
        coefficient = math.fsum(
            cells["0/1"]["equal_day_mean"][k] for k in ("entry_fee", "exit_fee")
        )
        require(coefficient > 0)
        comparisons.append(
            dict(
                fee_bps_per_fill=fee,
                reference_net_signal_mid_bps=a[METRIC],
                zero_delay_net_signal_mid_bps=b[METRIC],
                difference_signal_mid_bps=gain,
                contributions_signal_mid_bps=contributions,
                remaining_zero_delay_shortfall_bps=max(0, -b[METRIC]),
                fraction_reference_shortfall_recovered=gain / (-a[METRIC])
                if a[METRIC] < -TOLERANCE
                else None,
                zero_delay_break_even_fee_bps_per_fill=cells["0/0"]["equal_day_mean"][METRIC]
                / coefficient,
                daily_paired_differences=daily,
            )
        )
    return dict(
        planned_slots=p["planned_slots"],
        available_slots=p["supplement_available_slots"],
        observed_dates=p["occupied_days"],
        overlapping_signals=p["common_opportunities"],
        status_counts=p["status_counts"],
        all_original_cells=rows,
        fixed_contrasts=comparisons,
    )


def derive(report):
    require(set(report["phases"]) == {"development", "holdout", "full"})
    protocol = report["protocol"]
    require(tuple(protocol["delays_ms"]) == DELAYS and tuple(protocol["fees_bps_per_side"]) == FEES)
    require(
        protocol["exit_horizon_from_signal_ms"] == 1000
        and protocol["quantity_btc"] == "0.001"
        and protocol["maximum_quote_age_ms"] == 2000
        and protocol["trigger_usd"] == 2
    )
    require(report["deployment_authorized"] is False)
    phases = {
        name: phase_result(report["phases"][name]) for name in ("development", "holdout", "full")
    }
    primary = next(
        c for c in phases["full"]["fixed_contrasts"] if c["fee_bps_per_fill"] == PRIMARY_FEE
    )
    zero = primary["zero_delay_net_signal_mid_bps"]
    decision = (
        "ZERO_DELAY_STILL_BELOW_QUOTED_HURDLE"
        if zero < -TOLERANCE
        else "NUMERICAL_BOUNDARY"
        if abs(zero) <= TOLERANCE
        else "ZERO_DELAY_QUOTED_SURPLUS_ONLY"
    )
    return dict(
        status="VERIFIED_CONDITIONAL_LATENCY_VALUE",
        question="Would zero-delay recorded-book entry rescue the fixed 50ms taker case at 5 bps commission per fill?",
        conditional_finding=decision,
        reference_delay_ms=REFERENCE_MS,
        alternative_delay_ms=ALTERNATIVE_MS,
        primary_fee_bps_per_fill=PRIMARY_FEE,
        primary=primary,
        phases=phases,
        denominator="Signal-mid notional bps; equal observed-day means of equal available-session means",
        original_scientific_conclusion=report["original_scientific_conclusion"],
        historical_holdout_already_inspected=True,
        numerical_guard_bps=TOLERANCE,
        new_observations=0,
        orders_submitted=0,
        models_fitted=False,
        statistical_inference_performed=False,
        population_latency_effect_established=False,
        execution_validated=False,
        candidate_selected=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        retained_trading_decision="DO_NOT_DEPLOY",
        limitations=LIMITS,
    )


def methods():
    return {
        str(p.relative_to(core.ROOT)): core.sha(p)
        for p in (
            Path(__file__),
            Path(core.__file__),
            Path(frontier.__file__),
            Path(brief.__file__),
        )
    }


def build():
    paths = [
        frontier.SOURCE / name
        for name in ("analysis.json", "session-results.json", "protocol.json", "checksums.json")
    ]
    require(all(p.is_file() and not p.is_symlink() for p in paths))
    before = {str(p.relative_to(core.ROOT)): core.sha(p) for p in paths}
    bindings = methods()
    verified = frontier.published()
    require(verified["source_analysis_sha256"] == core.sha(frontier.SOURCE / "analysis.json"))
    require((frontier.SOURCE / "analysis.json").stat().st_size <= core.MAX_BYTES)
    report = core.strict_json((frontier.SOURCE / "analysis.json").read_bytes())
    result = derive(report)
    require(
        before == {str(p.relative_to(core.ROOT)): core.sha(p) for p in paths}
        and bindings == methods()
    )
    result.update(
        source_sha256=before, methods=bindings, source_verification=verified["reproduction"]
    )
    return result


def render(r):
    p = r["primary"]
    coverage = r["phases"]["full"]
    finding = (
        "Removing the modeled entry delay does not clear the quoted fee hurdle on the recorded common set."
        if r["conditional_finding"] == "ZERO_DELAY_STILL_BELOW_QUOTED_HURDLE"
        else "The zero-delay quoted case needs its numerical and execution scope inspected; no advancement is authorized."
    )
    text = "# Can faster execution rescue this taker signal?\n\n**" + finding + "**\n\n"
    text += f"At the fixed {r['primary_fee_bps_per_fill']} bps commission per fill, moving from 50ms to zero delay changes the signal-notional mean from {p['reference_net_signal_mid_bps']:+.6f} to {p['zero_delay_net_signal_mid_bps']:+.6f} bps: {p['difference_signal_mid_bps']:+.6f} bps. The zero-delay shortfall is {p['remaining_zero_delay_shortfall_bps']:.6f} bps.\n\n"
    text += f"Coverage: {coverage['available_slots']}/{coverage['planned_slots']} planned slots, {coverage['observed_dates']} observed dates, {coverage['overlapping_signals']} overlapping signals on the ex-post common set. These are not independent executed trades.\n\nDenominator: {r['denominator']}. Separate entry-notional returns are preserved in result.json and are not used in the additive bridge.\n\n"
    text += "## Fixed primary contrast: net-change bridge\n\n| Component | Contribution to zero-minus-50ms net (bps) |\n|---|---:|\n"
    for key, v in p["contributions_signal_mid_bps"].items():
        text += f"| {key.replace('_', ' ')} | {v:+.9f} |\n"
    text += f"| Total reconciled net change | {p['difference_signal_mid_bps']:+.9f} |\n\n"
    if p["fraction_reference_shortfall_recovered"] is not None:
        text += f"This recovers {100 * p['fraction_reference_shortfall_recovered']:.3f}% of the reference conditional mean shortfall. This ratio is not an account return or a causal execution-effect estimate.\n\n"
    text += f"Zero-delay algebraic break-even commission: {p['zero_delay_break_even_fee_bps_per_fill']:.6f} bps per fill on these fixed paths and weights; not an available account fee tier.\n\n"
    text += "## All original phase, delay and fee scenarios\n\n| Phase (already inspected) | Delay ms | Fee bps/fill | Net on signal-mid notional bps |\n|---|---:|---:|---:|\n"
    for name, phase in r["phases"].items():
        for row in phase["all_original_cells"]:
            text += f"| {name} | {row['delay_ms']} | {row['fee_bps_per_fill']} | {row['net_signal_mid_bps']:+.6f} |\n"
    text += (
        "\n## Research and operational decision\n\nRetain DO NOT DEPLOY. "
        + (
            "Faster engineering alone does not fix the observed fee gap in this recorded replay. "
            if r["conditional_finding"] == "ZERO_DELAY_STILL_BELOW_QUOTED_HURDLE"
            else "A quoted surplus or numerical boundary does not establish executable economic value. "
        )
        + "This is a retrospective conditional diagnosis, not proof about every latency strategy or an identified live-fill effect. Retain the original scientific disposition: "
        + r["original_scientific_conclusion"]
        + ".\n\n"
    )
    text += (
        "\n".join("- " + v for v in r["limitations"])
        + "\n\nSource: [original latency/cost replay](https://github.com/evananann/crypto-exec-lab/tree/main/reports/latency_cost_20261124). Saved outputs are reaggregated; raw tapes are not replayed by this report.\n"
    )
    html = brief.html_document(text).replace(
        "<title>Research decision brief</title>", "<title>Economic value of lower latency</title>"
    )
    return text, html


def write(out):
    out = Path(out)
    resolved = out.resolve()
    if resolved.is_relative_to(core.ROOT):
        parts = resolved.relative_to(core.ROOT).parts
        require(
            (len(parts) > 2 and parts[:2] == ("data", "raw"))
            or (len(parts) == 2 and parts[0] == "reports")
        )
    result = build()
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    core.save(out / "result.json", result)
    md, html = render(result)
    for name in ("report.md", "README.md"):
        (out / name).write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {k: core.sha(out / k) for k in CONTENT})
    return result


def verify(out):
    out = Path(out)
    require(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()} == CONTENT | {"checksums.json"}
    )
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    receipts = core.strict_json((out / "checksums.json").read_bytes())
    require(receipts == {name: core.sha(out / name) for name in CONTENT})
    result = build()
    require(result == core.strict_json((out / "result.json").read_bytes()))
    md, html = render(result)
    require(
        all((out / name).read_text() == md for name in ("report.md", "README.md"))
        and (out / "report.html").read_text() == html
    )
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    for action in ("export", "verify"):
        cli = sub.add_parser(action)
        cli.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    try:
        r = write(a.out) if a.action == "export" else verify(a.out)
        print(r["conditional_finding"] + "; retained decision: " + r["retained_trading_decision"])
        return 0
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        print("BLOCKED_LATENCY_VALUE: fixed source, units, scenario grid or report did not verify.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

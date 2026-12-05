"""Attribute conditional maker value to decision modes on the full opportunity set."""

import argparse
import copy
from html import escape
import math
from pathlib import Path

from research.bot import core, maker_economics as bridge, maker_research_decision as screen

PUBLICATION = core.ROOT / "reports/maker_attribution_20261206"
CONTROLS = screen.CONTROLS
MODES = bridge.proposal.MODES
require = bridge.require


def attribute(bundle, verified):
    """Replay each original opportunity, then reconcile mode contributions to its parent."""
    rows = bundle["economics"]["opportunities"]
    decisions = verified["decisions"]
    require(len(rows) == len(decisions) == verified["actions_defined"] and rows)
    n = len(rows)
    details = []
    for row, decision in zip(rows, decisions):
        require(row["opportunity_id"] == decision["opportunity_id"] and decision["mode"] in MODES)
        case = {k: copy.deepcopy(v) for k, v in bundle["economics"].items() if k != "opportunities"}
        item = copy.deepcopy(row)
        item.update(
            {k: decision[k] for k in ("feature_cutoff_ms", "local_action", "candidate_action")}
        )
        grid = case["calendar"]["grid_ms"]
        case["calendar"] = dict(
            start_ms=row["decision_time_ms"], end_ms=row["decision_time_ms"] + grid, grid_ms=grid
        )
        case["opportunities"] = [item]
        replay = bridge.economic.evaluate(case)
        details.append(
            dict(
                opportunity_id=row["opportunity_id"],
                decision_time_ms=row["decision_time_ms"],
                mode=decision["mode"],
                side=row["side"],
                local_action=decision["local_action"],
                candidate_action=decision["candidate_action"],
                valuation_available=replay["missing_valuation_opportunities"] == 0,
                scenarios=replay["scenarios"],
            )
        )
    worlds = []
    for index, parent in enumerate(verified["economics"]["scenarios"]):
        groups = []
        for mode in MODES:
            members = [d for d in details if d["mode"] == mode]
            count = len(members)
            missing = sum(not d["valuation_available"] for d in members)
            controls = {}
            for control in CONTROLS:
                parts = [
                    d["scenarios"][index]["comparisons"][control]
                    for d in members
                    if d["valuation_available"]
                ]
                total = None if missing else math.fsum(p["mean_incremental_bps"] for p in parts)
                components = (
                    None
                    if missing
                    else {
                        key: math.fsum(p["attribution"][key] for p in parts) / n
                        for key in (
                            "avoided_adverse_bps",
                            "missed_profitable_bps",
                            "cancel_request_cost_bps",
                        )
                    }
                )
                if total is not None:
                    require(
                        math.isclose(
                            math.fsum(components.values()), total / n, rel_tol=0, abs_tol=1e-9
                        )
                    )
                controls[control] = dict(
                    contribution_bps_per_all_opportunities=None if total is None else total / n,
                    within_mode_mean_bps=None if total is None or count == 0 else total / count,
                    component_contributions_bps=components,
                )
            # Both missing-state modes deliberately copy the local action. Any value
            # versus always-keep there is shared protection, not a Binance increment.
            if mode != "CROSS_VENUE_AVAILABLE":
                require(all(d["candidate_action"] == d["local_action"] for d in members))
                if not missing:
                    require(
                        abs(controls["local"]["contribution_bps_per_all_opportunities"]) <= 1e-9
                    )
            groups.append(
                dict(
                    mode=mode,
                    opportunities=count,
                    missing_valuations=missing,
                    action_disagreements=sum(
                        d["candidate_action"] != d["local_action"] for d in members
                    ),
                    controls=controls,
                )
            )
        reconciled = {}
        for control in CONTROLS:
            contributions = [
                g["controls"][control]["contribution_bps_per_all_opportunities"] for g in groups
            ]
            value = None if any(v is None for v in contributions) else math.fsum(contributions)
            expected = (
                None
                if parent["comparisons"] is None
                else parent["comparisons"][control]["mean_incremental_bps"]
            )
            require(
                (value is None and expected is None)
                or (
                    value is not None
                    and expected is not None
                    and math.isclose(value, expected, rel_tol=0, abs_tol=1e-9)
                )
            )
            reconciled[control] = value
        worlds.append(dict(id=parent["id"], groups=groups, reconciled_incremental_bps=reconciled))
    return dict(
        status="CONDITIONAL_MODE_ATTRIBUTION",
        evidence_kind=verified["evidence_kind"],
        total_opportunities=n,
        modes=list(MODES),
        scenarios=worlds,
        opportunity_trace=details,
        research_screen=screen.assess(verified),
        inference_performed=False,
        new_observations_acquired=0,
        orders_submitted=0,
        scope="Descriptive accounting within supplied joint scenarios, not a causal estimate of Binance information value. Mode membership is observational. Contributions use the full opportunity denominator and sum to each source comparison; within-mode means use their own count and must not be added. Maker charges are already embedded in avoided/missed marked value. Missing valuations are unknown, never zero. Shared fallback protection versus always-keep is not cross-venue alpha. No independent evidence, confidence intervals, candidate selection or trading permission is created.",
    )


def methods():
    return dict(
        screen.methods(), **{str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))}
    )


def render(result):
    text = "# Maker decision-mode contribution report\n\n" + result["scope"] + "\n\n"
    text += f"Evidence: **{result['evidence_kind']}**. Opportunities: **{result['total_opportunities']}**.\n\n"
    text += "| Scenario | Mode | N | Missing valuations | Action differences | vs local (bps/all opportunities) | vs always-keep (bps/all opportunities) |\n|---|---|---:|---:|---:|---:|---:|\n"

    def fmt(v):
        return "Unknown" if v is None else f"{v:+.6f}"

    for w in result["scenarios"]:
        for g in w["groups"]:
            values = [
                fmt(g["controls"][c]["contribution_bps_per_all_opportunities"]) for c in CONTROLS
            ]
            text += f"| {w['id']} | {g['mode']} | {g['opportunities']} | {g['missing_valuations']} | {g['action_disagreements']} | {values[0]} | {values[1]} |\n"
    text += (
        "\nFull per-opportunity replay, component decomposition and research screen:\n\n```json\n"
        + core.encoded(result).decode()
        + "```\n"
    )
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Maker mode attribution</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def run(out, bridge_run=None, bundle=None):
    source = Path(bridge_run) if bridge_run is not None else bridge.PUBLICATION / "run"
    bundle = Path(bundle) if bundle is not None else bridge.EXAMPLE
    out = Path(out)
    require(not out.resolve().is_relative_to(source.resolve()))
    verified = bridge.verify(source, bundle)
    if verified["evidence_kind"] != "synthetic":
        require(not out.resolve().is_relative_to(core.ROOT))
    receipt, bindings = screen.source_receipt(source, bundle), methods()
    result = attribute(core.strict_json(bundle.read_bytes()), verified)
    require(receipt == screen.source_receipt(source, bundle) and bindings == methods())
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "started.json", dict(source=receipt, methods=bindings))
    core.save(out / "result.json", result)
    md, html = render(result)
    (out / "report.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def verify(folder, bridge_run=None, bundle=None):
    folder = Path(folder)
    source = Path(bridge_run) if bridge_run is not None else bridge.PUBLICATION / "run"
    bundle = Path(bundle) if bundle is not None else bridge.EXAMPLE
    names = {"started.json", "result.json", "report.md", "report.html"}
    require(
        not folder.is_symlink()
        and folder.is_dir()
        and {p.name for p in folder.iterdir()} == names | {"checksums.json"}
    )
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size < bridge.economic.LIMIT * 10
            for p in folder.iterdir()
        )
    )
    checks = core.strict_json((folder / "checksums.json").read_bytes())
    require(set(checks) == names and all(core.sha(folder / k) == v for k, v in checks.items()))
    receipt, bindings = screen.source_receipt(source, bundle), methods()
    require(
        core.strict_json((folder / "started.json").read_bytes())
        == dict(source=receipt, methods=bindings)
    )
    verified = bridge.verify(source, bundle)
    result = attribute(core.strict_json(bundle.read_bytes()), verified)
    require(result == core.strict_json((folder / "result.json").read_bytes()))
    md, html = render(result)
    require(
        md == (folder / "report.md").read_text() and html == (folder / "report.html").read_text()
    )
    require(receipt == screen.source_receipt(source, bundle) and bindings == methods())
    return result


def published():
    result = verify(PUBLICATION / "run")
    require(result["evidence_kind"] == "synthetic")
    return result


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
            result = published()
        else:
            require(
                (args.out is None) != (args.verify is None)
                and (args.bridge_run is None) == (args.bundle is None)
            )
            result = (
                run(args.out, args.bridge_run, args.bundle)
                if args.out
                else verify(args.verify, args.bridge_run, args.bundle)
            )
        print(result["status"])
        return 0
    except bridge.causal.ERRORS:
        print("BLOCKED_INTEGRITY: verified source and a fresh private output are required.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Freeze uploaded maker evidence for review, then execute the supported private case."""

import argparse
import hashlib
from pathlib import Path

from research.bot import core, maker_case as case, maker_economics as bridge

require = bridge.require
NAMES = {"request.json", "bundle.json", "review.json"}


def methods():
    return dict(
        case.methods(), **{str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))}
    )


def private_output(kind, out):
    if kind != "synthetic" and Path(out).resolve().is_relative_to(core.ROOT):
        raise core.StudyError(
            "PRIVATE_STORE_REQUIRED",
            "Counterfactual uploads need a store outside the repository. Restart with --store ../private-maker-store; preserve existing runs.",
        )


def review(request_bytes, bundle_bytes):
    """Inspect declared headers and the calendar only; never evaluate fills or labels."""
    request, bundle = case.contract(request_bytes, bundle_bytes)
    bridge.causal.fields(
        bundle, "schema_version family proposal_sha256 clock_id quote_streams economics"
    )
    require(type(bundle["schema_version"]) is int and bundle["schema_version"] == 1)
    require(
        bundle["family"] == "maker_fallback_economics_v1"
        and bundle["proposal_sha256"] == core.sha(bridge.proposal.SPEC)
    )
    clock = bridge.maker_lifecycle.identifier(bundle["clock_id"])
    bridge.causal.fields(bundle["quote_streams"], "local leader")
    for role, stream in bundle["quote_streams"].items():
        bridge.causal.fields(stream, "venue instrument market clock_id quotes")
        identity = (
            ("OKX", "BTC-USDT-SWAP", "perpetual")
            if role == "local"
            else ("BINANCE", "BTCUSDT", "perpetual")
        )
        require(tuple(stream[k] for k in ("venue", "instrument", "market")) == identity)
        require(
            stream["clock_id"] == clock
            and isinstance(stream["quotes"], list)
            and len(stream["quotes"]) <= 10000
        )
    e = bundle["economics"]
    bridge.causal.fields(
        e,
        "schema_version family evidence_kind instrument quantity_unit quote_currency calendar horizon_ms max_endpoint_quote_age_ms minimum_incremental_bps scenarios opportunities",
    )
    require(
        type(e["schema_version"]) is int
        and e["schema_version"] == 1
        and e["family"] == "maker_policy_scenarios_v1"
    )
    spec, _ = bridge.proposal.specification()
    require(
        e["instrument"] == spec["instrument"]
        and e["quantity_unit"] == "BTC"
        and e["quote_currency"] == "USDT"
    )
    bridge.causal.fields(e["calendar"], "start_ms end_ms grid_ms")
    start, end, grid = (
        bridge.economic.integer(e["calendar"][k], high=2**63 - 1)
        for k in ("start_ms", "end_ms", "grid_ms")
    )
    require(grid > 0 and end > start and (end - start) % grid == 0)
    count = (end - start) // grid
    require(
        0 < count <= 1000
        and isinstance(e["opportunities"], list)
        and len(e["opportunities"]) == count
    )
    ids = []
    for i, row in enumerate(e["opportunities"]):
        require(isinstance(row, dict) and row["side"] in ("bid", "ask"))
        ids.append(bridge.maker_lifecycle.identifier(row["opportunity_id"]))
        require(
            type(row["decision_time_ms"]) is int and row["decision_time_ms"] == start + i * grid
        )
    require(len(set(ids)) == count)
    horizon = bridge.economic.integer(e["horizon_ms"], 1, 60_000)
    bridge.economic.integer(e["max_endpoint_quote_age_ms"], 0, horizon)
    bridge.economic.numeric(e["minimum_incremental_bps"], 0, 10000)
    scenarios = e["scenarios"]
    require(isinstance(scenarios, list) and 0 < len(scenarios) <= 10)
    scenario_ids = []
    for s in scenarios:
        bridge.causal.fields(
            s,
            "id queue_ahead_fraction cancellation_ahead_fraction effective_cancel_delay_ms trade_before_cancel maker_fee_bps_charge cancel_request_cost_bps",
        )
        scenario_ids.append(bridge.maker_lifecycle.identifier(s["id"]))
        for k in ("queue_ahead_fraction", "cancellation_ahead_fraction"):
            bridge.economic.numeric(s[k], 0, 1)
        bridge.economic.numeric(s["maker_fee_bps_charge"], -100, 100)
        bridge.economic.numeric(s["cancel_request_cost_bps"], 0, 1000)
        require(type(s["trade_before_cancel"]) is bool)
        if s["effective_cancel_delay_ms"] is not None:
            bridge.economic.integer(s["effective_cancel_delay_ms"])
    require(len(set(scenario_ids)) == len(scenario_ids))
    return dict(
        status="READY_FOR_EXPLORATORY_REVIEW",
        template_id=case.TEMPLATE,
        tested_question=case.QUESTION,
        user_hypothesis_context=request["hypothesis"],
        minimum_incremental_bps=request["minimum_incremental_bps"],
        controls=list(case.decision.CONTROLS),
        evidence_kind=e["evidence_kind"],
        evidence_sha256=request["evidence_sha256"],
        request_sha256=hashlib.sha256(request_bytes).hexdigest(),
        instrument=e["instrument"],
        quantity_unit=e["quantity_unit"],
        quote_currency=e["quote_currency"],
        clock_id=clock,
        calendar=e["calendar"],
        opportunities=count,
        horizon_ms=horizon,
        max_endpoint_quote_age_ms=e["max_endpoint_quote_age_ms"],
        scenarios=scenarios,
        declared_quote_counts={k: len(v["quotes"]) for k, v in bundle["quote_streams"].items()},
        methods=methods(),
        protocol_status="EXPLORATORY_NOT_REGISTERED",
        outcomes_evaluated=False,
        source_authenticity_established=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        orders_submitted=0,
        scope="Review of declared headers, units, assumptions and opportunity calendar, not complete content validation, receipt-clock qualification or source authentication. Features, tape events, endpoint outcomes and economic results have not been evaluated. Execution performs full content validation. User text is context for the fixed supported question. Uploaded counterfactuals remain unverified and cannot establish empirical information value; preparation does not preregister unseen data.",
    )


def prepare(hypothesis, bundle_bytes, out):
    require(isinstance(bundle_bytes, bytes) and len(bundle_bytes) <= bridge.economic.LIMIT)
    bundle = core.strict_json(bundle_bytes)
    request = dict(
        schema_version=1,
        template_id=case.TEMPLATE,
        hypothesis=hypothesis,
        minimum_incremental_bps=str(bundle["economics"]["minimum_incremental_bps"]),
        evidence_sha256=hashlib.sha256(bundle_bytes).hexdigest(),
    )
    request_bytes = core.encoded(request)
    result = review(request_bytes, bundle_bytes)
    private_output(result["evidence_kind"], out)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    (out / "request.json").write_bytes(request_bytes)
    (out / "bundle.json").write_bytes(bundle_bytes)
    core.save(out / "review.json", result)
    core.save(out / "checksums.json", {name: core.sha(out / name) for name in NAMES})
    return result


def verify(folder):
    folder = Path(folder)
    require(
        folder.is_dir()
        and not folder.is_symlink()
        and {p.name for p in folder.iterdir()} == NAMES | {"checksums.json"}
    )
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= bridge.economic.LIMIT
            for p in folder.iterdir()
        )
    )
    receipts = core.strict_json((folder / "checksums.json").read_bytes())
    require(
        set(receipts) == NAMES
        and all(core.sha(folder / name) == value for name, value in receipts.items())
    )
    result = review(
        case.read(folder / "request.json", 16384),
        case.read(folder / "bundle.json", bridge.economic.LIMIT),
    )
    require(result == core.strict_json((folder / "review.json").read_bytes()))
    require(receipts == {name: core.sha(folder / name) for name in NAMES})
    return result


def execute(folder, out):
    folder, out = Path(folder), Path(out)
    require(not out.resolve().is_relative_to(folder.resolve()))
    prepared = verify(folder)
    private_output(prepared["evidence_kind"], out)
    reused = out.exists()
    result = (
        case.verify(out)
        if reused
        else case.run(folder / "request.json", folder / "bundle.json", out)
    )
    require(case.read(out / "request.json", 16384) == case.read(folder / "request.json", 16384))
    require(
        case.read(out / "bundle.json", bridge.economic.LIMIT)
        == case.read(folder / "bundle.json", bridge.economic.LIMIT)
    )
    require(verify(folder) == prepared)
    return dict(result=result, reused=reused)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--hypothesis", required=True)
    p.add_argument("--bundle", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("verify")
    p.add_argument("--intake", type=Path, required=True)
    p = sub.add_parser("run")
    p.add_argument("--intake", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        if args.action == "prepare":
            r = prepare(args.hypothesis, case.read(args.bundle, bridge.economic.LIMIT), args.out)
            print(r["status"])
        elif args.action == "verify":
            print(verify(args.intake)["status"])
        else:
            print(execute(args.intake, args.out)["result"]["disposition"])
        return 0
    except (core.StudyError, *bridge.causal.ERRORS):
        print(
            "BLOCKED_INTAKE: supported evidence, a verified review and a private store are required. Preserve incomplete attempts."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

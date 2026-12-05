"""Conditional economic replay of the versioned fallback draft; never live trading."""

import argparse
import copy
from decimal import Decimal, localcontext
from html import escape
from pathlib import Path

from research.bot import (
    core,
    maker_decisions as causal,
    maker_lifecycle,
    maker_policy as economic,
    maker_proposal as proposal,
)

EXAMPLE = Path(__file__).with_name("examples") / "maker-economics-synthetic.json"
PUBLICATION = core.ROOT / "reports/maker_economics_20261206"
require = proposal.require


def feature_at(quotes, role, cutoff, rule):
    start = causal.point(quotes, cutoff - rule["window_ms"], rule["max_quote_age_ms"])
    end = causal.point(quotes, cutoff, rule["max_quote_age_ms"])
    history = dict(start=start, end=end)
    if start is None or end is None:
        state = proposal.Feature(False, None, (role + ":MISSING_OR_STALE_BOUNDARY",))
    elif start["segment_id"] != end["segment_id"]:
        state = proposal.Feature(False, None, (role + ":DISCONTINUOUS_WINDOW",))
    else:
        state = proposal.Feature(
            True, (Decimal(end["mid_usdt"]) / Decimal(start["mid_usdt"]) - 1) * 10000
        )
    return state, history


def decision_at(time, side, streams, rule):
    """Decision-only inputs: no execution tape, horizon mark, fee or fill scenario."""
    cutoff = time - rule["receipt_guard_ms"]
    require(cutoff >= rule["window_ms"])
    local, local_history = feature_at(streams["local"], "local", cutoff, rule)
    leader, leader_history = feature_at(streams["leader"], "leader", cutoff, rule)
    return dict(
        feature_cutoff_ms=cutoff,
        source_quotes=dict(local=local_history, leader=leader_history),
        local_feature=local.record(),
        leader_feature=leader.record(),
        **proposal.decide(local, leader, side, rule),
    )


def evaluate(bundle):
    with localcontext() as ctx:
        ctx.prec = 80
        return _evaluate(bundle)


def _evaluate(bundle):
    causal.fields(bundle, "schema_version family proposal_sha256 clock_id quote_streams economics")
    require(type(bundle["schema_version"]) is int and bundle["schema_version"] == 1)
    require(bundle["family"] == "maker_fallback_economics_v1")
    require(bundle["proposal_sha256"] == core.sha(proposal.SPEC))
    spec, rule = proposal.specification()
    clock = maker_lifecycle.identifier(bundle["clock_id"])
    causal.fields(bundle["quote_streams"], "local leader")
    streams = {
        role: causal.stream(value, clock, role) for role, value in bundle["quote_streams"].items()
    }
    case = copy.deepcopy(bundle["economics"])
    require(isinstance(case, dict) and case.get("instrument") == spec["instrument"])
    rows = case.get("opportunities")
    require(isinstance(rows, list) and 0 < len(rows) <= 1000)
    decisions = []
    for row in rows:
        require(
            isinstance(row, dict)
            and not {"local_action", "candidate_action", "feature_cutoff_ms"} & set(row)
        )
        time = economic.integer(row["decision_time_ms"], high=2**63 - 1)
        d = decision_at(time, row["side"], streams, rule)
        decisions.append(
            dict(opportunity_id=row["opportunity_id"], decision_time_ms=time, side=row["side"], **d)
        )
        row.update(
            local_action=d["local_action"],
            candidate_action=d["candidate_action"],
            feature_cutoff_ms=d["feature_cutoff_ms"],
        )
    result = economic.evaluate(case)
    return dict(
        status="SYNTHETIC_DRAFT_ECONOMIC_MECHANICS_ONLY"
        if case["evidence_kind"] == "synthetic"
        else "CONDITIONAL_DRAFT_ECONOMIC_REPLAY",
        evidence_kind=case["evidence_kind"],
        proposal_id=spec["proposal_id"],
        proposal_status=spec["status"],
        proposal_sha256=bundle["proposal_sha256"],
        clock_id=clock,
        actions_defined=len(rows),
        joint_feature_opportunities=sum(
            d["local_feature"]["available"] and d["leader_feature"]["available"] for d in decisions
        ),
        mode_counts={m: sum(d["mode"] == m for d in decisions) for m in proposal.MODES},
        decisions=decisions,
        economics=result,
        economic_value_established=False,
        formal_conclusion_authorized=False,
        candidate_selected_for_forward_evaluation=False,
        source_authenticity_established=False,
        clock_alignment_verified=False,
        statistical_inference_performed=False,
        models_fitted=False,
        new_observations_acquired=0,
        independent_replication_increment=0,
        orders_submitted=0,
        deployment_authorized=False,
        scope="Conditional marked utility from supplied quote histories and the same supplied trade tape/scenarios for every policy. Missing-state cancellation intents remain subject to cancel latency, queue uncertainty, maker charges and missed profitable fills. Not authenticated fills, identified savings, realized portfolio PnL, an unseen holdout or an approved trading study. Complete actions do not repair missing outcome coverage; positive incremental utility does not imply profitable absolute utility.",
    )


def methods():
    return dict(
        proposal.bindings(),
        **{str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))},
        **causal.methods(),
    )


def render(result):
    text = (
        "# Draft policy → conditional economics\n\n**"
        + result["status"]
        + "**\n\n"
        + result["scope"]
        + "\n\n"
    )
    text += f"Defined actions: {result.get('actions_defined')}; jointly available feature opportunities: {result.get('joint_feature_opportunities')}.\n\n"
    if result["economics"] is not None:
        text += economic.render(result["economics"])[0] + "\n"
    text += (
        "\nDecision/source trace and evidence limits:\n\n```json\n"
        + core.encoded(result).decode()
        + "```\n"
    )
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Conditional draft economics</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def run(source, out):
    source, out = Path(source), Path(out)
    body, digest = maker_lifecycle.read_input(source)
    bundle = core.strict_json(body)
    if not (
        isinstance(bundle, dict)
        and isinstance(bundle.get("economics"), dict)
        and bundle["economics"].get("evidence_kind") == "synthetic"
    ):
        require(not out.resolve().is_relative_to(core.ROOT))
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "started.json", dict(input_sha256=digest, methods=methods()))
    try:
        result = evaluate(bundle)
        require(core.sha(source) == digest)
    except causal.ERRORS:
        result = dict(
            status="BLOCKED_INTEGRITY",
            scope="Input integrity failed; no partial decision or economic estimate is available.",
            economics=None,
            economic_value_established=False,
            deployment_authorized=False,
        )
    core.save(out / "result.json", result)
    md, html = render(result)
    (out / "report.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def verify(folder, source):
    folder = Path(folder)
    names = {"started.json", "result.json", "report.md", "report.html"}
    require(
        not folder.is_symlink()
        and folder.is_dir()
        and {p.name for p in folder.iterdir()} == names | {"checksums.json"}
    )
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size < economic.LIMIT
            for p in folder.iterdir()
        )
    )
    checks = core.strict_json((folder / "checksums.json").read_bytes())
    require(set(checks) == names and all(core.sha(folder / k) == v for k, v in checks.items()))
    body, digest = maker_lifecycle.read_input(source)
    require(
        core.strict_json((folder / "started.json").read_bytes())
        == dict(input_sha256=digest, methods=methods())
    )
    result = evaluate(core.strict_json(body))
    require(result == core.strict_json((folder / "result.json").read_bytes()))
    md, html = render(result)
    require(
        md == (folder / "report.md").read_text() and html == (folder / "report.html").read_text()
    )
    require(core.sha(Path(source)) == digest)
    return result


def published():
    result = verify(PUBLICATION / "run", EXAMPLE)
    require(result["status"] == "SYNTHETIC_DRAFT_ECONOMIC_MECHANICS_ONLY")
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--bundle", type=Path)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--verify", type=Path)
    cli.add_argument("--published", action="store_true")
    args = cli.parse_args()
    try:
        if args.published:
            require(args.bundle is None and args.out is None and args.verify is None)
        else:
            require(args.bundle is not None and ((args.out is None) != (args.verify is None)))
        r = (
            published()
            if args.published
            else verify(args.verify, args.bundle)
            if args.verify
            else run(args.bundle, args.out)
        )
        print(
            r["status"]
            + (" / " + r["economics"]["scenario_finding"] if r["economics"] is not None else "")
        )
        return 2 if r["status"] == "BLOCKED_INTEGRITY" else 0
    except causal.ERRORS:
        print("BLOCKED_INTEGRITY: preserve inputs and use a fresh private output.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

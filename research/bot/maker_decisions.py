"""Causal, unfitted reference rules feeding the conditional maker policy evaluator."""

import argparse
from bisect import bisect_right
import copy
from decimal import Decimal, localcontext
from html import escape
from pathlib import Path

from research import maker_opportunity
from research.bot import core, maker_lifecycle, maker_policy

EXAMPLE = Path(__file__).with_name("examples") / "maker-decisions-synthetic.json"
PUBLICATION = core.ROOT / "reports/maker_decisions_20261205"
ERRORS = (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError)


def require(condition):
    if not condition:
        raise ValueError("Causal maker decision input did not verify.")


def fields(value, names):
    require(isinstance(value, dict) and set(value) == set(names.split()))


def decimal(value, low=Decimal(0), high=Decimal("1000000000000")):
    number = maker_lifecycle.number(value)
    require(low <= number <= high)
    return number


def recipe(value):
    fields(
        value,
        "status window_ms receipt_guard_ms max_quote_age_ms cancel_threshold_bps leader_gap_weight",
    )
    require(value["status"] == "REFERENCE_RULE_NOT_REGISTERED")
    maker_policy.integer(value["window_ms"], 1, 60_000)
    maker_policy.integer(value["receipt_guard_ms"], 1, 60_000)
    maker_policy.integer(value["max_quote_age_ms"], 0, 60_000)
    require(decimal(value["cancel_threshold_bps"], high=Decimal(10000)) > 0)
    decimal(value["leader_gap_weight"], high=Decimal(10))


def stream(value, clock, role):
    fields(value, "venue instrument market clock_id quotes")
    identity = (
        ("OKX", "BTC-USDT-SWAP", "perpetual")
        if role == "local"
        else ("BINANCE", "BTCUSDT", "perpetual")
    )
    require(tuple(value[k] for k in ("venue", "instrument", "market")) == identity)
    require(value["clock_id"] == clock)
    quotes = value["quotes"]
    require(isinstance(quotes, list) and len(quotes) <= 10000)
    previous, segments, ids, times = None, set(), set(), []
    for q in quotes:
        fields(q, "quote_id receive_time_ms segment_id sequence bid_usdt ask_usdt")
        qid = maker_lifecycle.identifier(q["quote_id"])
        segment = maker_lifecycle.identifier(q["segment_id"])
        require(qid not in ids)
        ids.add(qid)
        time = maker_policy.integer(q["receive_time_ms"], high=2**63 - 1)
        maker_policy.integer(q["sequence"], high=2**63 - 1)
        require(0 < decimal(q["bid_usdt"]) < decimal(q["ask_usdt"]))
        if previous is not None:
            # Coarse-clock ties cannot establish within-stream receipt ordering here.
            require(time > previous["receive_time_ms"])
            if segment == previous["segment_id"]:
                require(q["sequence"] > previous["sequence"])
            else:
                require(segment not in segments)
        segments.add(segment)
        times.append(time)
        previous = q
    return dict(quotes=quotes, times=times)


def point(quotes, cutoff, max_age):
    index = bisect_right(quotes["times"], cutoff) - 1
    if index < 0:
        return None
    q = quotes["quotes"][index]
    age = cutoff - q["receive_time_ms"]
    if age > max_age:
        return None
    return dict(
        quote_id=q["quote_id"],
        receive_time_ms=q["receive_time_ms"],
        sequence=q["sequence"],
        segment_id=q["segment_id"],
        age_ms=age,
        mid_usdt=str((decimal(q["bid_usdt"]) + decimal(q["ask_usdt"])) / 2),
    )


def decision(decision_time, side, streams, rule):
    """No tape, endpoint, fill, fee or other outcome field enters this function."""
    cutoff = decision_time - rule["receipt_guard_ms"]
    require(cutoff >= rule["window_ms"] and side in ("bid", "ask"))
    history = {}
    missing = []
    for role, quotes in streams.items():
        start = point(quotes, cutoff - rule["window_ms"], rule["max_quote_age_ms"])
        end = point(quotes, cutoff, rule["max_quote_age_ms"])
        history[role] = dict(start=start, end=end)
        if start is None or end is None:
            missing.append(role + ":MISSING_OR_STALE_BOUNDARY")
        elif start["segment_id"] != end["segment_id"]:
            missing.append(role + ":DISCONTINUOUS_WINDOW")
    if missing:
        return dict(
            feature_cutoff_ms=cutoff,
            status="UNAVAILABLE",
            reasons=missing,
            source_quotes=history,
            local_action=None,
            candidate_action=None,
        )
    returns = {
        role: (Decimal(h["end"]["mid_usdt"]) / Decimal(h["start"]["mid_usdt"]) - 1) * 10000
        for role, h in history.items()
    }
    gap = returns["leader"] - returns["local"]
    sign = Decimal(-1) if side == "bid" else Decimal(1)
    local_adverse = sign * returns["local"]
    candidate_adverse = sign * (returns["local"] + decimal(rule["leader_gap_weight"]) * gap)
    threshold = decimal(rule["cancel_threshold_bps"])
    return dict(
        status="AVAILABLE",
        feature_cutoff_ms=cutoff,
        source_quotes=history,
        local_return_bps=str(returns["local"]),
        leader_return_bps=str(returns["leader"]),
        leader_minus_local_return_bps=str(gap),
        local_adverse_score_bps=str(local_adverse),
        candidate_adverse_score_bps=str(candidate_adverse),
        local_action="CANCEL" if local_adverse >= threshold else "KEEP",
        candidate_action="CANCEL" if candidate_adverse >= threshold else "KEEP",
    )


def evaluate(bundle):
    with localcontext() as context:
        context.prec = 80
        return _evaluate(bundle)


def _evaluate(bundle):
    fields(bundle, "schema_version family clock_id policy_recipe quote_streams economics")
    require(type(bundle["schema_version"]) is int and bundle["schema_version"] == 1)
    require(bundle["family"] == "causal_maker_decisions_v1")
    clock = maker_lifecycle.identifier(bundle["clock_id"])
    rule = bundle["policy_recipe"]
    recipe(rule)
    fields(bundle["quote_streams"], "local leader")
    streams = {role: stream(value, clock, role) for role, value in bundle["quote_streams"].items()}
    economic = copy.deepcopy(bundle["economics"])
    require(isinstance(economic, dict) and economic.get("instrument") == "BTC-USDT-SWAP")
    rows = economic.get("opportunities")
    require(isinstance(rows, list) and 0 < len(rows) <= 1000)
    decisions = []
    for row in rows:
        require(
            isinstance(row, dict)
            and not {"local_action", "candidate_action", "feature_cutoff_ms"} & set(row)
        )
        time = maker_policy.integer(row["decision_time_ms"], high=2**63 - 1)
        d = decision(time, row["side"], streams, rule)
        decisions.append(
            dict(opportunity_id=row["opportunity_id"], decision_time_ms=time, side=row["side"], **d)
        )
        # Placeholders only permit full schema validation; never publish their utility.
        row.update(
            local_action=d["local_action"] or "KEEP",
            candidate_action=d["candidate_action"] or "KEEP",
            feature_cutoff_ms=d["feature_cutoff_ms"],
        )
    result = maker_policy.evaluate(economic)
    missing = sum(d["status"] != "AVAILABLE" for d in decisions)
    return dict(
        status="BLOCKED_CAUSAL_FEATURES"
        if missing
        else "SYNTHETIC_CAUSAL_POLICY_MECHANICS_ONLY"
        if economic["evidence_kind"] == "synthetic"
        else "CONDITIONAL_CAUSAL_POLICY_REPLAY",
        policy_status="REFERENCE_RULE_NOT_REGISTERED",
        recipe=rule,
        evidence_kind=economic["evidence_kind"],
        instrument=economic["instrument"],
        clock_id=clock,
        total_opportunities=len(rows),
        unavailable_decisions=missing,
        decisions=decisions,
        economics=None if missing else result,
        economic_value_established=False,
        source_authenticity_established=False,
        clock_alignment_verified=False,
        models_fitted=False,
        statistical_inference_performed=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        new_observations_acquired=0,
        orders_submitted=0,
        scope="Unfitted reference rules on supplied common-clock quote receipts. Stream identity, continuity and clock alignment are declarations, not authenticated capture. No automatic threshold search, registration, empirical maker savings or trading authorization. Future tape and endpoint marks enter economics only; queue and cancellation outcomes remain conditional scenarios.",
    )


def methods():
    bindings = {
        name: core.sha(Path(module.__file__))
        for name, module in dict(
            economics=maker_policy,
            mechanism=maker_opportunity,
            schema=maker_lifecycle,
            serialization=core,
        ).items()
    }
    return dict(decisions=core.sha(Path(__file__)), **bindings)


def render(result):
    text = (
        "# Causal maker policy replay\n\n**"
        + result["status"]
        + "**\n\n"
        + result["scope"]
        + "\n\n"
    )
    text += "| Opportunity | Receipt cutoff (ms) | Local action | Candidate action |\n|---|---:|---|---|\n"
    for d in result["decisions"]:
        text += f"| {d['opportunity_id']} | {d['feature_cutoff_ms']} | {d['local_action'] or 'Unavailable'} | {d['candidate_action'] or 'Unavailable'} |\n"
    if result["economics"] is not None:
        text += "\n" + maker_policy.render(result["economics"])[0]
    text += (
        "\nComplete feature/source trace:\n\n```json\n" + core.encoded(result).decode() + "```\n"
    )
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Causal maker policy replay</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def run(source, out):
    source, out = Path(source), Path(out)
    body, digest = maker_lifecycle.read_input(source)
    bundle = core.strict_json(body)
    # Only explicit synthetic fixtures may produce public repository artifacts.
    if not (
        isinstance(bundle, dict)
        and isinstance(bundle.get("economics"), dict)
        and bundle["economics"].get("evidence_kind") == "synthetic"
    ):
        require(not out.resolve().is_relative_to(core.ROOT))
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "started.json", dict(source_sha256=digest, methods=methods()))
    try:
        result = evaluate(bundle)
        require(core.sha(source) == digest)
    except ERRORS:
        result = dict(
            status="BLOCKED_INTEGRITY",
            scope="Input integrity failed; no policy or economic result is available.",
            decisions=[],
            economics=None,
            economic_value_established=False,
            deployment_authorized=False,
        )
    core.save(out / "result.json", result)
    text, html = render(result)
    (out / "report.md").write_text(text)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def verify(out, source):
    out = Path(out)
    require(not out.is_symlink() and out.is_dir())
    expected = {"started.json", "result.json", "report.md", "report.html"}
    require({p.name for p in out.iterdir()} == expected | {"checksums.json"})
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= maker_policy.LIMIT
            for p in out.iterdir()
        )
    )
    checks = core.strict_json((out / "checksums.json").read_bytes())
    require(
        set(checks) == expected
        and all(core.sha(out / name) == value for name, value in checks.items())
    )
    body, digest = maker_lifecycle.read_input(source)
    require(
        core.strict_json((out / "started.json").read_bytes())
        == dict(source_sha256=digest, methods=methods())
    )
    result = evaluate(core.strict_json(body))
    require(result == core.strict_json((out / "result.json").read_bytes()))
    text, html = render(result)
    require(text == (out / "report.md").read_text() and html == (out / "report.html").read_text())
    require(core.sha(Path(source)) == digest)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--bundle", type=Path, required=True)
    output = cli.add_mutually_exclusive_group(required=True)
    output.add_argument("--out", type=Path)
    output.add_argument("--verify", type=Path)
    args = cli.parse_args()
    try:
        r = verify(args.verify, args.bundle) if args.verify else run(args.bundle, args.out)
        print(r["status"])
        return 2 if r["status"] == "BLOCKED_INTEGRITY" else 0
    except ERRORS:
        print("BLOCKED_INTEGRITY: retain source and use a fresh private output.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

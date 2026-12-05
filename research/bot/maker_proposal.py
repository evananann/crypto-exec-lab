"""Versioned offline fallback policy proposal; complete actions are not economic evidence."""

import argparse
from dataclasses import dataclass
from decimal import Decimal, localcontext
import hashlib
from html import escape
import json
from pathlib import Path

from research.bot import core, maker_development as development, maker_shadow as shadow

SPEC = Path(__file__).with_name("examples") / "maker-fallback-v2.json"
PUBLICATION = core.ROOT / "reports/maker_proposal_20261206"
MODES = ("LOCAL_RISK_CANCEL", "LEADER_FALLBACK_TO_LOCAL", "CROSS_VENUE_AVAILABLE")
require = shadow.require


@dataclass(frozen=True)
class Feature:
    available: bool
    return_bps: Decimal | None
    reasons: tuple[str, ...] = ()

    def __post_init__(self):
        require(type(self.available) is bool and type(self.reasons) is tuple)
        require(all(isinstance(r, str) and 0 < len(r) <= 200 for r in self.reasons))
        if self.available:
            require(
                isinstance(self.return_bps, Decimal)
                and self.return_bps.is_finite()
                and not self.reasons
            )
        else:
            require(self.return_bps is None and bool(self.reasons))

    def record(self):
        return dict(
            available=self.available,
            return_bps=None if self.return_bps is None else str(self.return_bps),
            reasons=list(self.reasons),
        )


def local_decision(local, side, rule):
    require(isinstance(local, Feature) and side in ("bid", "ask"))
    if not local.available:
        return "CANCEL", None
    score = (Decimal(-1) if side == "bid" else Decimal(1)) * local.return_bps
    return ("CANCEL" if score >= Decimal(rule["cancel_threshold_bps"]) else "KEEP"), score


def decide(local, leader, side, rule):
    """No future mark, fill, fee, queue or notional is an input to this rule."""
    require(isinstance(leader, Feature))
    with localcontext() as ctx:
        ctx.prec = 80
        action, score = local_decision(local, side, rule)
        if not local.available:
            mode, candidate, candidate_score = MODES[0], action, None
        elif not leader.available:
            mode, candidate, candidate_score = MODES[1], action, score
        else:
            mode = MODES[2]
            gap = leader.return_bps - local.return_bps
            candidate_score = (Decimal(-1) if side == "bid" else Decimal(1)) * (
                local.return_bps + Decimal(rule["leader_gap_weight"]) * gap
            )
            candidate = (
                "CANCEL" if candidate_score >= Decimal(rule["cancel_threshold_bps"]) else "KEEP"
            )
        return dict(
            mode=mode,
            local_action=action,
            candidate_action=candidate,
            always_keep_action="KEEP",
            local_score_bps=None if score is None else str(score),
            candidate_score_bps=None if candidate_score is None else str(candidate_score),
        )


def feature(row, role):
    reasons = tuple(r for r in row["reasons"] if r.startswith(role + ":"))
    if reasons:
        return Feature(False, None, reasons)
    h = row["source_quotes"][role]
    with localcontext() as ctx:
        ctx.prec = 80
        value = (
            (Decimal(h["end"]["bid"]) + Decimal(h["end"]["ask"]))
            / (Decimal(h["start"]["bid"]) + Decimal(h["start"]["ask"]))
            - 1
        ) * 10000
    return Feature(True, value)


def specification():
    spec = core.strict_json(SPEC.read_bytes())
    rule = development.reference_rule()
    require(
        set(spec)
        == {
            "schema_version",
            "proposal_id",
            "version",
            "status",
            "instrument",
            "question",
            "parent_recipe_sha256",
            "parent_failure_sha256",
            "controls",
            "behavior",
            "parameter_changes",
            "orders_authorized",
            "collection_authorized",
            "registration_requirements",
        }
    )
    require(
        type(spec["schema_version"]) is int
        and spec["schema_version"] == 1
        and type(spec["version"]) is int
        and spec["version"] == 2
    )
    require(
        spec["proposal_id"] == "maker-local-fallback-v2"
        and spec["status"] == "DRAFT_NOT_REGISTERED"
        and spec["instrument"] == "BTC-USDT-SWAP"
    )
    require(isinstance(spec["question"], str) and 0 < len(spec["question"]) <= 1000)
    require(spec["parent_recipe_sha256"] == hashlib.sha256(core.encoded(rule)).hexdigest())
    require(spec["parent_failure_sha256"] == core.sha(shadow.PUBLICATION / "run/result.json"))
    require(spec["controls"] == ["LOCAL_ONLY_WITH_SAME_LOCAL_RISK_CANCEL", "ALWAYS_KEEP"])
    require(
        spec["behavior"]
        == dict(
            local_unavailable="CANCEL_BOTH",
            leader_unavailable="COPY_LOCAL_ACTION",
            both_available="PARENT_CROSS_VENUE_FORMULA",
        )
    )
    require(
        spec["parameter_changes"] == {}
        and spec["orders_authorized"] is False
        and spec["collection_authorized"] is False
    )
    require(
        isinstance(spec["registration_requirements"], list)
        and len(spec["registration_requirements"]) >= 5
        and all(isinstance(s, str) and 0 < len(s) <= 500 for s in spec["registration_requirements"])
    )
    return spec, rule


def bindings():
    paths = [
        "research/bot/maker_proposal.py",
        str(SPEC.relative_to(core.ROOT)),
        "research/bot/maker_development.py",
    ]
    paths.extend(
        str((shadow.PUBLICATION / "run" / name).relative_to(core.ROOT))
        for name in ("checksums.json", "result.json", *(d + ".jsonl" for d in shadow.DAYS))
    )
    return dict(shadow.bindings(), **{name: core.sha(core.ROOT / name) for name in paths})


def audit_rows(rows, rule):
    decisions = []
    for index, row in enumerate(rows, 1):
        local, leader = feature(row, "local"), feature(row, "leader")
        decisions.append(
            dict(
                opportunity_id=row["opportunity_id"],
                decision_time_ns=row["decision_time_ns"],
                feature_cutoff_ns=row["feature_cutoff_ns"],
                side=row["side"],
                parent_line_1based=index,
                local_feature=local.record(),
                leader_feature=leader.record(),
                **decide(local, leader, row["side"], rule),
            )
        )
    return decisions


def summary(rows):
    return dict(
        total_opportunities=len(rows),
        defined_action_pairs=len(rows),
        jointly_available_features=sum(
            r["local_feature"]["available"] and r["leader_feature"]["available"] for r in rows
        ),
        modes={mode: sum(r["mode"] == mode for r in rows) for mode in MODES},
        local_cancels=sum(r["local_action"] == "CANCEL" for r in rows),
        candidate_cancels=sum(r["candidate_action"] == "CANCEL" for r in rows),
        always_keep_cancels=0,
        disagreements=sum(r["local_action"] != r["candidate_action"] for r in rows),
    )


def assemble(sessions, spec, rule):
    return dict(
        status="PROPOSED_POLICY_ACTION_AUDIT_ONLY",
        registration_status="DRAFT_NOT_REGISTERED",
        proposal=spec,
        reference_recipe=rule,
        sessions=sessions,
        total_opportunities=sum(s["total_opportunities"] for s in sessions.values()),
        jointly_available_features=sum(s["jointly_available_features"] for s in sessions.values()),
        parent_readiness_decision="BLOCKED_FEATURE_COVERAGE",
        economic_result=None,
        economic_value_established=False,
        information_quality_improved=False,
        candidate_selected_for_forward_evaluation=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        new_observations_acquired=0,
        independent_replication_increment=0,
        models_fitted=False,
        orders_submitted=0,
        scope="Retrospective draft-policy action audit on the same inspected public quotes. Missing local features produce a shared hypothetical cancellation; missing leader features copy the local decision. Defined actions do not repair missing information, prove effective cancellations or establish maker savings. Always keep remains a control. No candidate selection, future registration, economic inference or execution is authorized.",
    )


def render(result):
    text = (
        "# Draft fallback policy action audit\n\n**DRAFT_NOT_REGISTERED — NO ECONOMIC RESULT**\n\n"
        + result["scope"]
        + "\n\n"
    )
    text += "| Session | Planned / defined action pairs | Both features available | Shared local-risk cancellations | Leader fallback | Cross-venue branch | Local cancels | Candidate cancels | Different actions |\n|---|---:|---:|---:|---:|---:|---:|---:|---:|\n"
    for day in shadow.DAYS:
        s = result["sessions"][day]
        text += f"| {day} | {s['defined_action_pairs']} / {s['total_opportunities']} | {s['jointly_available_features']} | {s['modes'][MODES[0]]} | {s['modes'][MODES[1]]} | {s['modes'][MODES[2]]} | {s['local_cancels']} | {s['candidate_cancels']} | {s['disagreements']} |\n"
    text += (
        "\nFeature coverage stays separate from action completeness. Cancellation can lose profitable fills; no request acknowledgment or source quote identifies a counterfactual fill. All source opportunities remain in the denominator.\n\n```json\n"
        + core.encoded(result).decode()
        + "```\n"
    )
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Draft fallback policy</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def calculate(shadow_run):
    shadow_run = Path(shadow_run)
    parent = shadow.published(shadow_run)
    require(
        core.sha(shadow_run / "checksums.json")
        == core.sha(shadow.PUBLICATION / "run/checksums.json")
    )
    spec, rule = specification()
    require(parent["policy_recipe"] == rule and parent["decision"] == "BLOCKED_FEATURE_COVERAGE")
    output = {}
    for day in shadow.DAYS:
        rows = [
            core.strict_json(line)
            for line in (shadow_run / (day + ".jsonl")).read_bytes().splitlines()
        ]
        output[day] = audit_rows(rows, rule)
        require(len(output[day]) == parent["sessions"][day]["diagnostics"]["total_opportunities"])
        require(
            summary(output[day])["jointly_available_features"]
            == parent["sessions"][day]["diagnostics"]["available_decisions"]
        )
        for before, after in zip(rows, output[day]):
            if before["status"] == "AVAILABLE":
                require(after["mode"] == MODES[2])
                require(all(after[k] == before[k] for k in ("local_action", "candidate_action")))
                require(
                    Decimal(after["local_score_bps"]) == Decimal(before["local_adverse_score_bps"])
                    and Decimal(after["candidate_score_bps"])
                    == Decimal(before["candidate_adverse_score_bps"])
                )
    return assemble({day: summary(rows) for day, rows in output.items()}, spec, rule), output


def run(out, shadow_run=None):
    out = Path(out)
    source = Path(shadow_run) if shadow_run is not None else shadow.PUBLICATION / "run"
    original = bindings()
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "started.json", dict(bindings=original))
    result, rows = calculate(source)
    require(bindings() == original)
    for day, values in rows.items():
        with (out / (day + ".jsonl")).open("xb") as dest:
            for row in values:
                dest.write(json.dumps(row, sort_keys=True, allow_nan=False).encode() + b"\n")
    core.save(out / "result.json", result)
    md, html = render(result)
    (out / "report.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def published(folder=None):
    folder = Path(folder) if folder is not None else PUBLICATION / "run"
    names = {
        "started.json",
        "result.json",
        "report.md",
        "report.html",
        *(d + ".jsonl" for d in shadow.DAYS),
    }
    require(
        not folder.is_symlink()
        and folder.is_dir()
        and {p.name for p in folder.iterdir()} == names | {"checksums.json"}
    )
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size < 4_000_000
            for p in folder.iterdir()
        )
    )
    checks = core.strict_json((folder / "checksums.json").read_bytes())
    require(set(checks) == names and all(core.sha(folder / k) == v for k, v in checks.items()))
    require(core.strict_json((folder / "started.json").read_bytes()) == dict(bindings=bindings()))
    result, rows = calculate(shadow.PUBLICATION / "run")
    require(result == core.strict_json((folder / "result.json").read_bytes()))
    for day, values in rows.items():
        require(
            values
            == [
                core.strict_json(line)
                for line in (folder / (day + ".jsonl")).read_bytes().splitlines()
            ]
        )
    md, html = render(result)
    require(
        md == (folder / "report.md").read_text() and html == (folder / "report.html").read_text()
    )
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--shadow-run", type=Path)
    cli.add_argument("--published", action="store_true")
    cli.add_argument("--compare-published", action="store_true")
    args = cli.parse_args()
    try:
        require(args.published != bool(args.out))
        require(not args.published or args.shadow_run is None)
        result = published() if args.published else run(args.out, args.shadow_run)
        if args.compare_published:
            require(not args.published and result == published())
            require(
                core.strict_json((args.out / "checksums.json").read_bytes())
                == core.strict_json((PUBLICATION / "run/checksums.json").read_bytes())
            )
        print(result["registration_status"])
        return 0
    except shadow.ERRORS:
        print("BLOCKED_INTEGRITY: no proposal action audit or advancement is available.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

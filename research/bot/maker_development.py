"""Training-calendar timing frontiers, without policy selection or economic labels."""

import argparse
from bisect import bisect_right
from decimal import Decimal
from html import escape
import json
from pathlib import Path
import tempfile

from research.bot import core, maker_decisions, maker_shadow as shadow

DAYS = shadow.DAYS
NS = shadow.NS
PLAN = Path(__file__).with_name("examples") / "maker-development-plan.json"
PUBLICATION = core.ROOT / "reports/maker_development_20261206"
TIMING_FIELDS = {
    "available_ns",
    "receive_ns",
    "session",
    "segment_sha256",
    "raw_line_1based",
    "uncompressed_byte_offset",
}
BOUNDARIES = ("local:start", "local:end", "leader:start", "leader:end")
require = shadow.require


def bindings():
    names = (
        "research/bot/maker_development.py",
        str(PLAN.relative_to(core.ROOT)),
        "reports/maker_shadow_20261205/run/result.json",
    )
    return dict(shadow.bindings(), **{name: core.sha(core.ROOT / name) for name in names})


def reference_rule():
    # Read only the retained recipe/status as lineage metadata; do not replay
    # or use the parent's evaluation statistics in the numerical calculation.
    rule = core.strict_json(maker_decisions.EXAMPLE.read_bytes())["policy_recipe"]
    parent = core.strict_json((shadow.PUBLICATION / "run/result.json").read_bytes())
    require(parent["policy_recipe"] == rule and parent["decision"] == "BLOCKED_FEATURE_COVERAGE")
    return rule


def project(books):
    """Remove prices, sizes, fees, actions and every other non-timing field."""
    return {
        role: [{field: getattr(q, field) for field in TIMING_FIELDS} for q in books[venue]]
        for role, venue in (("local", "okx"), ("leader", "binance"))
    }


def validate_quote(q):
    require(isinstance(q, dict) and set(q) == TIMING_FIELDS)
    for name in ("available_ns", "receive_ns", "raw_line_1based", "uncompressed_byte_offset"):
        require(type(q[name]) is int and 0 <= q[name] < 2**63)
    require(q["receive_ns"] <= q["available_ns"] and q["raw_line_1based"] > 0)
    require(isinstance(q["session"], str) and 0 < len(q["session"]) <= 200)
    require(
        isinstance(q["segment_sha256"], str)
        and len(q["segment_sha256"]) == 64
        and all(c in "0123456789abcdef" for c in q["segment_sha256"])
    )


def requirement(boundaries, cutoff, rule, extents):
    reasons = []
    ages = []
    require(set(boundaries) == set(BOUNDARIES))
    for key in BOUNDARIES:
        role, boundary = key.split(":")
        target = cutoff - (rule["window_ms"] * NS if boundary == "start" else 0)
        q = boundaries[key]
        extent = extents[role]
        if q is None:
            require(extent["first"] is None or target < extent["first"])
            reasons.append(key + ":BEFORE_FIRST_QUOTE")
            continue
        require(set(q) == TIMING_FIELDS | {"age_ns", "admission_age_ns"})
        validate_quote({k: v for k, v in q.items() if k in TIMING_FIELDS})
        require(type(q["age_ns"]) is int and type(q["admission_age_ns"]) is int)
        require(extent["first"] <= q["available_ns"] <= extent["last"])
        require(q["admission_age_ns"] == target - q["available_ns"] and q["admission_age_ns"] >= 0)
        require(q["age_ns"] == target - q["receive_ns"] and q["age_ns"] >= 0)
        ages.append(q["age_ns"])
        if target > extent["last"]:
            reasons.append(key + ":AFTER_TRAINING_QUOTE_EXTENT")
    for role in ("local", "leader"):
        a, b = boundaries[role + ":start"], boundaries[role + ":end"]
        if a is not None and b is not None and a["session"] != b["session"]:
            reasons.append(role + ":CONNECTION_BOUNDARY")
    return dict(reasons=reasons, minimum_receipt_age_ns=None if reasons else max(ages))


def analyze(timelines, calendar, rule):
    """All computations use timing-only admissions strictly before training end."""
    shadow.market.calendar(calendar)
    maker_decisions.recipe(rule)
    n = (calendar["end_ms"] - calendar["start_ms"]) // calendar["grid_ms"]
    require(n <= 1000 and calendar["end_ms"] * NS < 2**63 and set(timelines) == {"local", "leader"})
    limit = calendar["end_ms"] * NS
    selected = {}
    for role, quotes in timelines.items():
        require(isinstance(quotes, list) and len(quotes) <= 2_000_000)
        require(
            all(
                isinstance(q, dict)
                and type(q.get("available_ns")) is int
                and 0 <= q["available_ns"] < 2**63
                for q in quotes
            )
        )
        # The source loader verifies the whole archive; this numerical boundary
        # ignores held-out timing payloads before reading their other fields.
        rows = [
            q for q in quotes if type(q.get("available_ns")) is int and q["available_ns"] < limit
        ]
        for q in rows:
            validate_quote(q)
        require(all(a["available_ns"] <= b["available_ns"] for a, b in zip(rows, rows[1:])))
        selected[role] = rows
    keys = {role: [q["available_ns"] for q in rows] for role, rows in selected.items()}
    extents = {
        role: dict(
            first=ks[0] if ks else None, last=ks[-1] if ks else None, retained_quotes=len(ks)
        )
        for role, ks in keys.items()
    }
    result = []
    for t in range(calendar["start_ms"], calendar["end_ms"], calendar["grid_ms"]):
        cutoff = (t - rule["receipt_guard_ms"]) * NS
        boundaries = {}
        for key in BOUNDARIES:
            role, boundary = key.split(":")
            target = cutoff - (rule["window_ms"] * NS if boundary == "start" else 0)
            i = bisect_right(keys[role], target) - 1
            q = selected[role][i] if i >= 0 else None
            boundaries[key] = (
                None
                if q is None
                else dict(
                    q, age_ns=target - q["receive_ns"], admission_age_ns=target - q["available_ns"]
                )
            )
        result.append(
            dict(
                decision_time_ns=t * NS,
                feature_cutoff_ns=cutoff,
                boundaries=boundaries,
                **requirement(boundaries, cutoff, rule, extents),
            )
        )
    return result, extents


def same_quote(row, role):
    a, b = row["boundaries"][role + ":start"], row["boundaries"][role + ":end"]
    keys = ("segment_sha256", "raw_line_1based", "uncompressed_byte_offset", "available_ns")
    return a is not None and b is not None and all(a[k] == b[k] for k in keys)


def summarize(rows, targets, reference_age_ns):
    require(isinstance(targets, list) and targets == sorted(set(targets)) and targets)
    require(all(type(p) is int and 0 < p <= 100 for p in targets))
    n = len(rows)
    require(n > 0 and type(reference_age_ns) is int and reference_age_ns >= 0)
    require(
        all(
            r["minimum_receipt_age_ns"] is None
            or (type(r["minimum_receipt_age_ns"]) is int and r["minimum_receipt_age_ns"] >= 0)
            for r in rows
        )
    )
    ages = sorted(
        r["minimum_receipt_age_ns"] for r in rows if r["minimum_receipt_age_ns"] is not None
    )
    frontier = []
    for pct in targets:
        required = (n * pct + 99) // 100
        budget = ages[required - 1] if required <= len(ages) else None
        frontier.append(
            dict(
                target_pct=pct,
                required_timestamps=required,
                minimum_receipt_age_ns=budget,
                covered_at_budget=None if budget is None else bisect_right(ages, budget),
                same_quote_timestamps=None
                if budget is None
                else {
                    role: sum(
                        same_quote(r, role)
                        for r in rows
                        if r["minimum_receipt_age_ns"] is not None
                        and r["minimum_receipt_age_ns"] <= budget
                    )
                    for role in ("local", "leader")
                },
            )
        )
    return dict(
        planned_timestamps=n,
        structurally_available_timestamps=len(ages),
        irreducible_missing_timestamps=n - len(ages),
        reference_covered_timestamps=bisect_right(ages, reference_age_ns),
        reference_age_ns=reference_age_ns,
        frontier=frontier,
    )


def assemble(sessions, rule):
    return dict(
        status="TRAINING_TIMING_FRONTIER_ONLY",
        selection_status="NO_RECIPE_SELECTED",
        policy_recipe_unchanged=True,
        reference_recipe=rule,
        sessions=sessions,
        parent_readiness_decision="BLOCKED_FEATURE_COVERAGE",
        selected_recipe=None,
        heldout_evaluation_performed=False,
        data_previously_inspected=True,
        economic_result=None,
        economic_value_established=False,
        models_fitted=False,
        statistical_inference_performed=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        new_observations_acquired=0,
        independent_replication_increment=0,
        orders_submitted=0,
        scope="Retrospective mechanical development on original training timestamps only. Integrity verification reads complete archives; calculations use timing-only admissions before training end. Coverage targets illustrate availability trade-offs, not acceptance SLAs, economically optimal quote ages or predictive value. Evaluation calendars and previously published results are unchanged. No new policy is selected, advanced or deployed.",
    )


def ms(value):
    return "Unreachable" if value is None else format(Decimal(value) / NS, ".3f")


def render(result):
    text = (
        "# Training-window quote-age frontier\n\n**NO_RECIPE_SELECTED**\n\n"
        + result["scope"]
        + "\n\n"
    )
    text += "| Session | Planned training times | Pass current 20 ms gate | Irreducibly missing |\n|---|---:|---:|---:|\n"
    for day in DAYS:
        s = result["sessions"][day]["summary"]
        text += f"| {day} | {s['planned_timestamps']} | {s['reference_covered_timestamps']} | {s['irreducible_missing_timestamps']} |\n"
    text += "\n| Session | Illustrative coverage target | Minimum receipt-age budget (ms) | Covered timestamps at budget | Same quote at both boundaries: local / leader |\n|---|---:|---:|---:|---:|\n"
    for day in DAYS:
        for f in result["sessions"][day]["summary"]["frontier"]:
            text += f"| {day} | {f['target_pct']}% | {ms(f['minimum_receipt_age_ns'])} | {f['covered_at_budget'] if f['covered_at_budget'] is not None else 'Unavailable'} | {str(f['same_quote_timestamps']['local']) + ' / ' + str(f['same_quote_timestamps']['leader']) if f['same_quote_timestamps'] is not None else 'Unavailable'} |\n"
    text += (
        "\nBudgets use the full planned timestamp denominator, not a filtered subset. Displayed milliseconds are rounded; exact nanoseconds determine coverage. Same-quote counts identify exact reused source quotes, which make that venue's return feature zero by construction; counts can overlap. A larger age budget does not establish informative or executable quotes.\n\n```json\n"
        + core.encoded(result).decode()
        + "```\n"
    )
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Training timing frontier</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def run(archives, out):
    archives, out = Path(archives), Path(out)
    plan = core.strict_json(PLAN.read_bytes())
    require(
        plan["days"] == list(DAYS)
        and plan["economic_estimation"] is False
        and plan["heldout_evaluation"] is False
    )
    rule = reference_rule()
    original = bindings()
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "started.json", dict(plan=plan, bindings=original))
    sessions = {}
    with tempfile.TemporaryDirectory() as temp:
        for day in DAYS:
            books, source, _, archive = shadow.restore(
                archives / day / "qualification.tar.gz", day, Path(temp) / day
            )
            raw = (Path(temp) / day / "protocol.json").read_bytes()
            config = core.strict_json(raw)["evaluation"]["config"]
            train, test = config["train"], config["test"]
            require(train["end_ms"] + config["embargo_ms"] <= test["start_ms"])
            (out / (day + "-protocol.json")).write_bytes(raw)
            rows, extents = analyze(project(books), train, rule)
            sessions[day] = dict(
                training_calendar=train,
                evaluation_calendar_not_scored=test,
                archive=archive,
                recording=source,
                timing_extents=extents,
                summary=summarize(
                    rows, plan["coverage_targets_pct"], rule["max_quote_age_ms"] * NS
                ),
            )
            with (out / (day + ".jsonl")).open("xb") as dest:
                for row in rows:
                    dest.write(json.dumps(row, sort_keys=True, allow_nan=False).encode() + b"\n")
    require(bindings() == original)
    result = assemble(sessions, rule)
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
        *(d + suffix for d in DAYS for suffix in (".jsonl", "-protocol.json")),
    }
    require(not folder.is_symlink() and folder.is_dir())
    require({p.name for p in folder.iterdir()} == names | {"checksums.json"})
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size < 4_000_000
            for p in folder.iterdir()
        )
    )
    checks = core.strict_json((folder / "checksums.json").read_bytes())
    require(set(checks) == names and all(core.sha(folder / k) == v for k, v in checks.items()))
    plan = core.strict_json(PLAN.read_bytes())
    require(
        core.strict_json((folder / "started.json").read_bytes())
        == dict(plan=plan, bindings=bindings())
    )
    result = core.strict_json((folder / "result.json").read_bytes())
    require(set(result["sessions"]) == set(DAYS))
    rule = reference_rule()
    sessions = {}
    for day in DAYS:
        s = result["sessions"][day]
        index = core.strict_json((shadow.publication(day) / "archive-members.json").read_bytes())
        archive = core.strict_json((shadow.publication(day) / "archive.json").read_bytes())
        require(
            s["archive"]
            == dict(
                archive_sha256=archive["sha256"],
                verified_members=len(index),
                release_tag=archive["release_tag"],
            )
        )
        protocol = folder / (day + "-protocol.json")
        require(core.sha(protocol) == index["source/protocol.json"])
        config = core.strict_json(protocol.read_bytes())["evaluation"]["config"]
        train, test = config["train"], config["test"]
        require(s["training_calendar"] == train and s["evaluation_calendar_not_scored"] == test)
        require(train["end_ms"] + config["embargo_ms"] <= test["start_ms"])
        require(set(s["timing_extents"]) == {"local", "leader"})
        for extent in s["timing_extents"].values():
            require(set(extent) == {"first", "last", "retained_quotes"})
            require(type(extent["retained_quotes"]) is int and extent["retained_quotes"] >= 0)
            if extent["retained_quotes"] == 0:
                require(extent["first"] is None and extent["last"] is None)
            else:
                require(type(extent["first"]) is int and type(extent["last"]) is int)
                require(0 <= extent["first"] <= extent["last"] < train["end_ms"] * NS)
        rows = [
            core.strict_json(line) for line in (folder / (day + ".jsonl")).read_bytes().splitlines()
        ]
        require(
            [r["decision_time_ns"] for r in rows]
            == list(range(train["start_ms"] * NS, train["end_ms"] * NS, train["grid_ms"] * NS))
        )
        hashes = {v for k, v in index.items() if k.startswith("spool/") and k.endswith(".jsonl.gz")}
        for row in rows:
            cutoff = row["decision_time_ns"] - rule["receipt_guard_ms"] * NS
            require(row["feature_cutoff_ns"] == cutoff)
            for q in row["boundaries"].values():
                if q is not None:
                    require(
                        q["segment_sha256"] in hashes and q["available_ns"] < train["end_ms"] * NS
                    )
            require(
                row
                == dict(
                    decision_time_ns=row["decision_time_ns"],
                    feature_cutoff_ns=cutoff,
                    boundaries=row["boundaries"],
                    **requirement(row["boundaries"], cutoff, rule, s["timing_extents"]),
                )
            )
        sessions[day] = dict(
            s, summary=summarize(rows, plan["coverage_targets_pct"], rule["max_quote_age_ms"] * NS)
        )
    require(assemble(sessions, rule) == result)
    md, html = render(result)
    require(
        md == (folder / "report.md").read_text() and html == (folder / "report.html").read_text()
    )
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archives", type=Path)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--published", action="store_true")
    cli.add_argument("--compare-published", action="store_true")
    args = cli.parse_args()
    try:
        require(args.published != bool(args.archives and args.out))
        r = published() if args.published else run(args.archives, args.out)
        if args.compare_published:
            require(not args.published and r == published())
            require(
                core.strict_json((args.out / "checksums.json").read_bytes())
                == core.strict_json((PUBLICATION / "run/checksums.json").read_bytes())
            )
        print(r["selection_status"])
        return 0
    except shadow.ERRORS:
        print(
            "BLOCKED_INTEGRITY: preserve source and incomplete output; no calibration or policy selection is available."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

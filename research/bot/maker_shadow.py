"""Source-backed, outcome-free reference policy diagnostics on all released sessions."""

import argparse
from bisect import bisect_right
from collections import Counter
from decimal import Decimal, localcontext
import hashlib
from html import escape
import json
from pathlib import Path
import tarfile
import tempfile

from research.bot import core, maker_decisions, market
from research.roadmap import archive_transfer

DAYS = ("2026-12-02", "2026-12-03", "2026-12-04")
PLAN = Path(__file__).with_name("examples") / "maker-shadow-plan.json"
PUBLICATION = core.ROOT / "reports/maker_shadow_20261205"
NS = 1_000_000
ERRORS = (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError)


def require(value):
    if not value:
        raise ValueError("Released policy diagnostic did not verify.")


def publication(day):
    require(day in DAYS)
    return core.ROOT / ("reports/forecast_replication_" + day.replace("-", ""))


def bindings():
    paths = set(
        market.METHODS
        + [
            "research/bot/maker_shadow.py",
            "research/bot/maker_decisions.py",
            "research/bot/maker_policy.py",
            "research/bot/maker_lifecycle.py",
            "research/roadmap/archive_transfer.py",
        ]
    )
    paths.update(str(p.relative_to(core.ROOT)) for p in (PLAN, maker_decisions.EXAMPLE))
    for day in DAYS:
        paths.update(
            str((publication(day) / name).relative_to(core.ROOT))
            for name in ("archive.json", "archive-members.json")
        )
    return {name: core.sha(core.ROOT / name) for name in sorted(paths)}


def restore(archive, day, out):
    archive, out = Path(archive), Path(out)
    expected = core.strict_json((publication(day) / "archive.json").read_bytes())
    index = core.strict_json((publication(day) / "archive-members.json").read_bytes())
    require(not archive.is_symlink() and archive.is_file())
    require(0 < archive.stat().st_size == expected["bytes"] <= 32_000_000)
    require(core.sha(archive) == expected["sha256"])
    archive_transfer.checked_archive(archive)
    with tarfile.open(archive, "r:gz") as saved:
        require({m.name for m in saved.getmembers()} == set(index))
        for m in saved.getmembers():
            with saved.extractfile(m) as body:
                require(hashlib.file_digest(body, "sha256").hexdigest() == index[m.name])
        out.mkdir()
        (out / "spool").mkdir()
        (out / "metadata").mkdir()
        for m in saved.getmembers():
            if m.name.startswith("spool/"):
                target = out / "spool" / Path(m.name).name
            elif m.name.startswith("source/metadata--"):
                target = out / "metadata" / m.name.removeprefix("source/metadata--")
            elif m.name == "source/protocol.json":
                target = out / "protocol.json"
            else:
                continue
            with saved.extractfile(m) as source, target.open("xb") as dest:
                dest.write(source.read())
    config = core.strict_json((out / "protocol.json").read_bytes())["evaluation"]["config"]
    require(config["mode"] == "sealed_spool")
    market.calendar(config["test"])
    config.update(spool=str(out / "spool"), metadata=str(out / "metadata"))
    books, source = market.bounded_spool(config)
    require(core.sha(archive) == expected["sha256"])
    return (
        books,
        source,
        config["test"],
        dict(
            archive_sha256=expected["sha256"],
            verified_members=len(index),
            release_tag=expected["release_tag"],
        ),
    )


def select(books, keys, cutoff, max_age):
    """Keep exact original writer admission nanoseconds and the raw-line witness."""
    i = bisect_right(keys, cutoff) - 1
    if i < 0:
        return None, "BEFORE_FIRST_QUOTE"
    b = books[i]
    trace = b.trace() | dict(age_ns=cutoff - b.receive_ns, admission_age_ns=cutoff - b.available_ns)
    reason = (
        "AFTER_QUOTE_EXTENT"
        if cutoff > keys[-1]
        else "STALE_QUOTE"
        if trace["age_ns"] > max_age
        else None
    )
    return trace, reason


def score(history, side, rule):
    """Same reference formula, evaluated in native-nanosecond source traces."""
    with localcontext() as ctx:
        ctx.prec = 80
        returns = {
            role: (
                (
                    (Decimal(h["end"]["bid"]) + Decimal(h["end"]["ask"]))
                    / (Decimal(h["start"]["bid"]) + Decimal(h["start"]["ask"]))
                )
                - 1
            )
            * 10000
            for role, h in history.items()
        }
        sign = Decimal(-1) if side == "bid" else Decimal(1)
        gap = returns["leader"] - returns["local"]
        local = sign * returns["local"]
        candidate = sign * (returns["local"] + Decimal(rule["leader_gap_weight"]) * gap)
        threshold = Decimal(rule["cancel_threshold_bps"])
        return dict(
            local_return_bps=str(returns["local"]),
            leader_return_bps=str(returns["leader"]),
            leader_minus_local_return_bps=str(gap),
            local_adverse_score_bps=str(local),
            candidate_adverse_score_bps=str(candidate),
            local_action="CANCEL" if local >= threshold else "KEEP",
            candidate_action="CANCEL" if candidate >= threshold else "KEEP",
        )


def traces(books, calendar, rule):
    maker_decisions.recipe(rule)
    market.calendar(calendar)
    require(0 < (calendar["end_ms"] - calendar["start_ms"]) // calendar["grid_ms"] <= 1000)
    require(set(books) == {"okx", "binance"} and all(books.values()))
    for rows in books.values():
        require(all(a.available_ns <= b.available_ns for a, b in zip(rows, rows[1:])))
    keys = {v: [b.available_ns for b in rows] for v, rows in books.items()}
    result = []
    for t in range(calendar["start_ms"], calendar["end_ms"], calendar["grid_ms"]):
        cutoff = (t - rule["receipt_guard_ms"]) * NS
        history, reasons = {}, []
        for role, venue in (("local", "okx"), ("leader", "binance")):
            history[role] = {}
            for boundary, stamp in (("start", cutoff - rule["window_ms"] * NS), ("end", cutoff)):
                point, reason = select(
                    books[venue], keys[venue], stamp, rule["max_quote_age_ms"] * NS
                )
                history[role][boundary] = point
                if reason:
                    reasons.append(role + ":" + boundary + ":" + reason)
            h = history[role]
            if all(h.values()) and h["start"]["session"] != h["end"]["session"]:
                reasons.append(role + ":CONNECTION_BOUNDARY")
        for side in ("bid", "ask"):
            row = dict(
                opportunity_id=f"{t}:{side}",
                decision_time_ns=t * NS,
                side=side,
                feature_cutoff_ns=cutoff,
                source_quotes=history,
                status="UNAVAILABLE" if reasons else "AVAILABLE",
                reasons=reasons,
            )
            row.update(
                dict(local_action=None, candidate_action=None)
                if reasons
                else score(history, side, rule)
            )
            result.append(row)
    return result


def summarize(rows):
    sides = {}
    reasons = Counter()
    for side in ("bid", "ask"):
        chosen = [r for r in rows if r["side"] == side]
        available = [r for r in chosen if r["status"] == "AVAILABLE"]
        sides[side] = dict(
            total=len(chosen),
            available=len(available),
            unavailable=len(chosen) - len(available),
            local_cancels=sum(r["local_action"] == "CANCEL" for r in available),
            candidate_cancels=sum(r["candidate_action"] == "CANCEL" for r in available),
            disagreements=sum(r["local_action"] != r["candidate_action"] for r in available),
        )
        for row in chosen:
            reasons.update(row["reasons"])
    ages = {}
    # Both sides share features: describe ages once per timestamp, including stale quotes.
    for role in ("local", "leader"):
        for boundary in ("start", "end"):
            values = sorted(
                r["source_quotes"][role][boundary]["age_ns"]
                for r in rows
                if r["side"] == "bid" and r["source_quotes"][role][boundary] is not None
            )
            ages[role + ":" + boundary] = dict(
                observed_timestamps=len(values),
                p50_ns=None if not values else values[(len(values) * 50 + 99) // 100 - 1],
                p90_ns=None if not values else values[(len(values) * 90 + 99) // 100 - 1],
                p99_ns=None if not values else values[(len(values) * 99 + 99) // 100 - 1],
                maximum_ns=max(values) if values else None,
            )
    return dict(
        boundary_age_nearest_rank=ages,
        total_opportunities=len(rows),
        available_decisions=sum(s["available"] for s in sides.values()),
        unavailable_decisions=sum(s["unavailable"] for s in sides.values()),
        by_side=sides,
        reason_counts=dict(sorted(reasons.items())),
    )


def assemble(sessions, rule):
    missing = sum(s["diagnostics"]["unavailable_decisions"] for s in sessions.values())
    return dict(
        status="RETROSPECTIVE_BBO_POLICY_DIAGNOSTIC_ONLY",
        decision="BLOCKED_FEATURE_COVERAGE" if missing else "FEATURE_MECHANICS_OBSERVED_ONLY",
        policy_recipe=rule,
        sessions=sessions,
        unavailable_decisions=missing,
        total_opportunities=sum(s["diagnostics"]["total_opportunities"] for s in sessions.values()),
        original_campaign_conclusion="OBSERVED_BENCHMARK_FAILURE",
        economic_result=None,
        economic_value_established=False,
        formal_conclusion_authorized=False,
        statistical_inference_performed=False,
        models_fitted=False,
        clock_alignment_verified=False,
        venue_authenticity_established=False,
        new_observations_acquired=0,
        independent_replication_increment=0,
        orders_submitted=0,
        deployment_authorized=False,
        scope="Same inspected public BBO recordings, all three dates, both sides and complete original evaluation calendars. Descriptive action/coverage counts only; bid/ask pairs are not independent replications. No future marks, executions, fill estimates, fees or PnL are computed. Source admission clocks and raw-line provenance are retained; independent physical timing and venue authenticity are not established.",
    )


def render(result):
    text = (
        "# Source-backed maker policy diagnostics\n\n**"
        + result["decision"]
        + "**\n\n"
        + result["scope"]
        + "\n\n"
    )
    text += "| Session / side | Planned | Available | Missing | Local cancels | Candidate cancels | Different actions |\n|---|---:|---:|---:|---:|---:|---:|\n"
    for day in DAYS:
        s = result["sessions"][day]
        for side in ("bid", "ask"):
            values = s["diagnostics"]["by_side"][side]
            text += (
                "| "
                + day
                + " / "
                + side
                + " | "
                + " | ".join(
                    str(values[k])
                    for k in (
                        "total",
                        "available",
                        "unavailable",
                        "local_cancels",
                        "candidate_cancels",
                        "disagreements",
                    )
                )
                + " |\n"
            )
    text += (
        "\nCancellation counts describe available decisions only; the missing denominator stays visible. No quote change is treated as a fill. The original forecast rejection is unchanged.\n\n```json\n"
        + core.encoded(result).decode()
        + "```\n"
    )
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Source-backed policy diagnostics</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def run(archives, out):
    archives, out = Path(archives), Path(out)
    plan = core.strict_json(PLAN.read_bytes())
    require(plan["days"] == list(DAYS) and plan["economic_estimation"] is False)
    rule = core.strict_json(maker_decisions.EXAMPLE.read_bytes())["policy_recipe"]
    original = bindings()
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "started.json", dict(plan=plan, source_and_method_bindings=original))
    sessions = {}
    with tempfile.TemporaryDirectory() as temp:
        for day in DAYS:
            books, source, calendar, archive = restore(
                archives / day / "qualification.tar.gz", day, Path(temp) / day
            )
            (out / (day + "-protocol.json")).write_bytes(
                (Path(temp) / day / "protocol.json").read_bytes()
            )
            rows = traces(books, calendar, rule)
            sessions[day] = dict(
                calendar=calendar,
                archive=archive,
                recording=source,
                diagnostics=summarize(rows),
                quote_extents_ns={
                    role: dict(
                        first=books[v][0].available_ns,
                        last=books[v][-1].available_ns,
                        session=books[v][0].session,
                    )
                    for role, v in (("local", "okx"), ("leader", "binance"))
                },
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


def check_trace(row, rule, extents, segment_hashes):
    require(type(row["decision_time_ns"]) is int and row["decision_time_ns"] % NS == 0)
    require(row["side"] in ("bid", "ask"))
    require(row["opportunity_id"] == f"{row['decision_time_ns'] // NS}:{row['side']}")
    cutoff = row["decision_time_ns"] - rule["receipt_guard_ms"] * NS
    require(row["feature_cutoff_ns"] == cutoff)
    require(set(row["source_quotes"]) == {"local", "leader"})
    reasons = []
    for role in ("local", "leader"):
        h = row["source_quotes"][role]
        require(set(h) == {"start", "end"})
        extent = extents[role]
        for boundary in ("start", "end"):
            q = h[boundary]
            target = cutoff - (rule["window_ms"] * NS if boundary == "start" else 0)
            if q is None:
                require(target < extent["first"])
                reasons.append(role + ":" + boundary + ":BEFORE_FIRST_QUOTE")
                continue
            require(
                set(q)
                == {
                    "available_ns",
                    "receive_ns",
                    "session",
                    "bid",
                    "ask",
                    "bid_qty",
                    "ask_qty",
                    "segment_sha256",
                    "raw_line_1based",
                    "uncompressed_byte_offset",
                    "age_ns",
                    "admission_age_ns",
                }
            )
            for name in (
                "available_ns",
                "receive_ns",
                "raw_line_1based",
                "uncompressed_byte_offset",
                "age_ns",
                "admission_age_ns",
            ):
                require(type(q[name]) is int and q[name] >= 0)
            require(q["raw_line_1based"] > 0 and q["receive_ns"] <= q["available_ns"])
            require(extent["first"] <= q["available_ns"] <= extent["last"])
            require(q["session"] == extent["session"] and q["segment_sha256"] in segment_hashes)
            require(
                q["age_ns"] == target - q["receive_ns"]
                and q["age_ns"] >= 0
                and q["admission_age_ns"] == target - q["available_ns"]
                and q["admission_age_ns"] >= 0
            )
            require(0 < Decimal(q["bid"]) < Decimal(q["ask"]))
            require(Decimal(q["bid_qty"]) >= 0 and Decimal(q["ask_qty"]) >= 0)
            if target > extent["last"]:
                reasons.append(role + ":" + boundary + ":AFTER_QUOTE_EXTENT")
            elif q["age_ns"] > rule["max_quote_age_ms"] * NS:
                reasons.append(role + ":" + boundary + ":STALE_QUOTE")
        if all(h.values()) and h["start"]["session"] != h["end"]["session"]:
            reasons.append(role + ":CONNECTION_BOUNDARY")
    expected = dict(
        opportunity_id=row["opportunity_id"],
        decision_time_ns=row["decision_time_ns"],
        side=row["side"],
        feature_cutoff_ns=cutoff,
        source_quotes=row["source_quotes"],
        status="UNAVAILABLE" if reasons else "AVAILABLE",
        reasons=reasons,
    )
    expected.update(
        dict(local_action=None, candidate_action=None)
        if reasons
        else score(row["source_quotes"], row["side"], rule)
    )
    require(row == expected)


def published(folder=None):
    """Retained calculation replay; full raw-line membership requires archive replay."""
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
    require(
        core.strict_json((folder / "started.json").read_bytes())
        == dict(plan=core.strict_json(PLAN.read_bytes()), source_and_method_bindings=bindings())
    )
    result = core.strict_json((folder / "result.json").read_bytes())
    require(set(result["sessions"]) == set(DAYS))
    rule = core.strict_json(maker_decisions.EXAMPLE.read_bytes())["policy_recipe"]
    sessions = {}
    for day in DAYS:
        s = result["sessions"][day]
        index = core.strict_json((publication(day) / "archive-members.json").read_bytes())
        archive = core.strict_json((publication(day) / "archive.json").read_bytes())
        require(
            s["archive"]
            == dict(
                archive_sha256=archive["sha256"],
                verified_members=len(index),
                release_tag=archive["release_tag"],
            )
        )
        require(core.sha(folder / (day + "-protocol.json")) == index["source/protocol.json"])
        calendar = core.strict_json((folder / (day + "-protocol.json")).read_bytes())["evaluation"][
            "config"
        ]["test"]
        require(s["calendar"] == calendar)
        market.calendar(calendar)
        rows = [
            core.strict_json(line) for line in (folder / (day + ".jsonl")).read_bytes().splitlines()
        ]
        expected = [
            (t * NS, side)
            for t in range(calendar["start_ms"], calendar["end_ms"], calendar["grid_ms"])
            for side in ("bid", "ask")
        ]
        require([(r["decision_time_ns"], r["side"]) for r in rows] == expected)
        segment_hashes = {
            value
            for key, value in index.items()
            if key.startswith("spool/") and key.endswith(".jsonl.gz")
        }
        require(set(s["quote_extents_ns"]) == {"local", "leader"})
        for extent in s["quote_extents_ns"].values():
            require(
                s["recording"]["start_ns"]
                <= extent["first"]
                <= extent["last"]
                <= s["recording"]["end_ns"]
            )
        for row in rows:
            check_trace(row, rule, s["quote_extents_ns"], segment_hashes)
        for bid, ask in zip(rows[::2], rows[1::2]):
            require(bid["source_quotes"] == ask["source_quotes"])
        sessions[day] = dict(s, diagnostics=summarize(rows))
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
        result = published() if args.published else run(args.archives, args.out)
        if args.compare_published:
            require(not args.published and result == published())
            require(
                core.strict_json((args.out / "checksums.json").read_bytes())
                == core.strict_json((PUBLICATION / "run/checksums.json").read_bytes())
            )
        print(result["decision"])
        return 0
    except ERRORS:
        print(
            "BLOCKED_SOURCE: preserve inputs and incomplete outputs; no policy or economic conclusion is available."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Quoted execution diagnostic on all three exact closed-campaign Release archives."""

import argparse
from base64 import b64decode
import csv
from html import escape
import io
from pathlib import Path
import tarfile
import tempfile

from research.bot import (
    core,
    decisions,
    design_restore,
    forecast_packet,
    forecast_execution,
    market,
    maker_shadow,
)

PLAN = core.ROOT / "research/bot/examples/released-forecast-execution-plan.json"
PLAN_SHA256 = "7164a09fedc65cf02dbd5a03c2aeb759549a2d09f8d0daf4c01e2e43902a1c69"
PUBLICATION = core.ROOT / "reports/released_execution_20261208"
DAYS = maker_shadow.DAYS
NS = market.NS
LIMITS = [
    "Retrospective diagnostic of all three already-inspected closed campaign dates. No new holdout, independent replication, model fitting, recipe selection or statistical inference.",
    "Each date contributes its original 130-second evaluation calendar at one-second spacing, not a full trading day. The 390 five-second labels overlap and do not constitute 390 independent trades.",
    "One illustrative rule is fixed across dates: 0.001 BTC, 50 ms arrival delay, 5 bps commission per fill and 10 bps forecast threshold (the nominal commission-only round-trip hurdle). The 2000 ms quote-age ceiling matches the original source study, not the synthetic example's 500 ms. No outcome-driven sensitivity grid is run.",
    "The original public archive and every member are hash-checked before normalization. Only OKX BTC-USDT-SWAP books are used for execution; original before/after instrument metadata converts contract quantities to BTC. Checksums do not authenticate exchange messages or UTC accuracy.",
    "Sampling uses original writer-admission nanoseconds strictly before each decision, arrival and decision-relative exit. Exact nanosecond freshness is checked before conservative ceiling conversion to the millisecond intake. Raw timestamps are retained in lineage and never rewritten in the source.",
    "Original archived predictions and metadata are reused unchanged and their metrics checked against the parent. The portable comparison is a new descriptive two-control calculation without intervals; it does not replace the parent's six-comparison campaign protocol or verdict.",
    "Quoted utility is conditional on immediate full BBO availability, not a verified fill. Missing or insufficient-depth active pairs withhold full means. Funding, borrowing, queue competition and extra impact are unmodeled. Opportunities overlap; no portfolio returns, Sharpe or drawdown are inferred.",
    "Artifact verification recomputes forecast and economic arithmetic from the retained derived inputs. Only the archive replay command reopens original tapes and verifies the raw-line lineage. The original-source CI job performs that separate check.",
    "The original campaign remains closed at OBSERVED_BENCHMARK_FAILURE / DO_NOT_DEPLOY. This report provides no promotion, order, deployment or host-qualification permission.",
]


def require(ok):
    if not ok:
        raise ValueError("Released execution diagnostic did not verify")


def plan():
    require(core.sha(PLAN) == PLAN_SHA256)
    return core.strict_json(PLAN.read_bytes())


def methods():
    paths = {Path(__file__), PLAN}
    for day in DAYS:
        root = maker_shadow.publication(day)
        paths.update(
            root / name
            for name in (
                "archive.json",
                "archive-members.json",
                "first-session.json" if day == DAYS[0] else f"session-{day}.json",
            )
        )
    return {
        **forecast_execution.methods(),
        **maker_shadow.bindings(),
        **{str(p.relative_to(core.ROOT)): core.sha(p) for p in paths},
    }


def serialize(rows):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=forecast_execution.FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode()


def quote_ledger(books, forecasts, settings):
    """Sampling is outcome-independent and retains every forecast opportunity."""
    features = market.Features(books, {"max_quote_age_ms": settings["max_quote_age_ms"]})
    rows, lineage = [], []
    for f in forecasts:
        t = int(f["decision_time_ms"])
        row = dict.fromkeys(forecast_execution.FIELDS, "")
        row.update(opportunity_id=f["opportunity_id"], decision_time_ms=str(t))
        witness = dict(opportunity_id=f["opportunity_id"], source_quotes={})
        if f["eligible"] == "0":
            row.update(quote_status="EXCLUDED", missing_reason=f["exclusion_reason"])
        else:
            missing = []
            for role, when in (
                ("decision", t),
                ("entry", t + settings["delay_ms"]),
                ("exit", t + 5000),
            ):
                b = features.at("okx", when)
                witness["source_quotes"][role] = (
                    None
                    if b is None
                    else dict(
                        evaluation_time_ns=when * NS, age_ns=when * NS - b.available_ns, **b.trace()
                    )
                )
                if b is None:
                    missing.append(role + "_unavailable")
                    continue
                # features.at rejects exact-boundary, future, stale and post-extent samples.
                row[role + "_quote_time_ms"] = str((b.available_ns + NS - 1) // NS)
                row[role + "_bid"], row[role + "_ask"] = str(b.bid), str(b.ask)
                if role != "decision":
                    row[role + "_bid_size"], row[role + "_ask_size"] = (
                        str(b.bid_qty),
                        str(b.ask_qty),
                    )
            if missing:
                row.update(quote_status="MISSING", missing_reason="|".join(missing))
                for key in forecast_execution.FIELDS[4:]:
                    row[key] = ""
            else:
                row.update(quote_status="AVAILABLE")
        rows.append(row)
        lineage.append(witness)
    return serialize(rows), lineage


def packet(data, metadata, root):
    root.mkdir()
    (root / "data.csv").write_bytes(data)
    (root / "metadata.json").write_bytes(metadata)
    p = decisions.prepare(
        forecast_packet.QUESTION,
        core.FAMILIES[0],
        "csv",
        dict(metric="mae", horizon_ms=5000),
        root / "data.csv",
        root / "metadata.json",
        None,
    )
    core.save(root / "protocol.json", p)
    decisions.run(root / "protocol.json", root / "run")
    return core.encoded(forecast_packet.export(root / "run"))


def summary(day, execution):
    root = maker_shadow.publication(day)
    original = core.strict_json(
        (root / ("first-session.json" if day == DAYS[0] else f"session-{day}.json")).read_bytes()
    )
    archive = core.strict_json((root / "archive.json").read_bytes())
    members = core.strict_json((root / "archive-members.json").read_bytes())
    return dict(
        day=day,
        archive=dict(
            archive_sha256=archive["sha256"],
            verified_members=len(members),
            release_tag=archive["release_tag"],
        ),
        original_campaign_session_verdict=original["conclusion"],
        forecast_metrics=original["metrics"],
        execution=execution,
    )


def session(archive, day, root):
    books, _, calendar, _ = maker_shadow.restore(archive, day, root / "original")
    with tarfile.open(archive, "r:gz") as saved:
        data = saved.extractfile("source/study--evaluation--evaluation--predictions.csv").read()
        metadata = saved.extractfile("source/study--evaluation--evaluation--metadata.json").read()
    meta = core.strict_json(metadata)
    require(
        meta["calendar"] == calendar
        and meta["horizon_ms"] == 5000
        and meta["clock"] == "recorded_writer_time_ms"
        and meta["instrument"] == "BTC-USDT-SWAP"
        and meta["evidence_kind"] == "user_supplied"
    )
    settings = plan()
    forecasts = list(csv.DictReader(io.StringIO(data.decode())))
    quotes, lineage = quote_ledger(books, forecasts, settings)
    raw_packet = packet(data, metadata, root / "derivative")
    quote_meta = core.encoded(
        dict(
            schema_version=1,
            forecast_csv_sha256=forecast_packet.digest(data),
            instrument=meta["instrument"],
            clock=meta["clock"],
            evidence_kind=meta["evidence_kind"],
            horizon_ms=5000,
            quantity_unit="base_asset",
        )
    )
    inputs = dict(
        packet=raw_packet, quotes=quotes, quote_metadata=quote_meta, plan=PLAN.read_bytes()
    )
    result = forecast_execution.analyze(raw_packet, quotes, quote_meta, inputs["plan"])
    old = core.strict_json(
        (
            maker_shadow.publication(day)
            / ("first-session.json" if day == DAYS[0] else f"session-{day}.json")
        ).read_bytes()
    )
    metrics = core.strict_json(raw_packet)["expected"]["evaluation"]["metrics"]
    require(
        metrics == old["metrics"] and result["total_opportunities"] == old["total_opportunities"]
    )
    return summary(day, result), inputs, lineage


def check_lineage(raw, quote_bytes, day):
    """Check derivation consistency; source-line content still needs the raw archive."""
    members = core.strict_json(
        (maker_shadow.publication(day) / "archive-members.json").read_bytes()
    )
    segments = {
        sha
        for name, sha in members.items()
        if name.startswith("spool/") and name.endswith(".jsonl.gz")
    }
    require(segments)
    lines = [core.strict_json(line) for line in raw.splitlines()]
    quotes = list(csv.DictReader(io.StringIO(quote_bytes.decode())))
    require(len(lines) == len(quotes))
    settings = plan()
    for witness, row in zip(lines, quotes, strict=True):
        require(
            set(witness) == {"opportunity_id", "source_quotes"}
            and witness["opportunity_id"] == row["opportunity_id"]
        )
        traces = witness["source_quotes"]
        if row["quote_status"] == "EXCLUDED":
            require(traces == {})
            continue
        require(set(traces) == {"decision", "entry", "exit"})
        missing = []
        for role, offset in (("decision", 0), ("entry", settings["delay_ms"]), ("exit", 5000)):
            q = traces[role]
            if q is None:
                missing.append(role + "_unavailable")
                continue
            require(
                set(q)
                == {
                    "evaluation_time_ns",
                    "age_ns",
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
                }
            )
            for key in (
                "evaluation_time_ns",
                "age_ns",
                "available_ns",
                "receive_ns",
                "raw_line_1based",
                "uncompressed_byte_offset",
            ):
                require(type(q[key]) is int and q[key] >= 0)
            require(
                q["evaluation_time_ns"] == (int(row["decision_time_ms"]) + offset) * NS
                and q["age_ns"] == q["evaluation_time_ns"] - q["available_ns"]
                and 0 < q["age_ns"] <= settings["max_quote_age_ms"] * NS
                and q["receive_ns"] <= q["available_ns"]
                and q["raw_line_1based"] > 0
                and q["segment_sha256"] in segments
                and type(q["session"]) is str
                and 0 < len(q["session"]) <= 200
            )
            for key in ("bid", "ask", "bid_qty", "ask_qty"):
                forecast_execution.number(q[key])
            if row["quote_status"] == "AVAILABLE":
                require(
                    row[role + "_quote_time_ms"] == str((q["available_ns"] + NS - 1) // NS)
                    and row[role + "_bid"] == q["bid"]
                    and row[role + "_ask"] == q["ask"]
                )
                if role != "decision":
                    require(
                        row[role + "_bid_size"] == q["bid_qty"]
                        and row[role + "_ask_size"] == q["ask_qty"]
                    )
        require(
            (not missing and row["quote_status"] == "AVAILABLE")
            or (
                missing
                and row["quote_status"] == "MISSING"
                and row["missing_reason"] == "|".join(missing)
            )
        )


def assemble(sessions):
    require([s["day"] for s in sessions] == list(DAYS))
    return dict(
        schema_version=1,
        kind="RELEASED_FORECAST_EXECUTION_DIAGNOSTIC_V1",
        status="RETAINED_DATA_QUOTED_DIAGNOSTIC",
        sessions=sessions,
        plan=plan(),
        methods=methods(),
        new_market_observations=0,
        models_fitted=False,
        statistical_inference_performed=False,
        account_actions_performed=0,
        actual_fills_validated=False,
        deployment_authorized=False,
        research_advancement_authorized=False,
        formal_conclusion_authorized=False,
        limitations=list(LIMITS),
    )


def render(r):
    md = "# Retained forecasts under matched quoted execution costs\n\n"
    md += "**Retrospective diagnostic — DO NOT DEPLOY. All three original dates retained.**\n\n"
    md += "| Date | Policy | Active / total | Known pairs | Gross bps / opportunity | Fee bps / opportunity | Net bps / opportunity |\n|---|---|---:|---:|---:|---:|---:|\n"
    html_rows, dispositions = [], []
    for s in r["sessions"]:
        e = s["execution"]
        for name, p in e["policies"].items():
            values = [
                "WITHHELD" if p[key] is None else f"{p[key]:.6f}"
                for key in ("mean_gross_bps", "mean_fee_bps", "mean_net_bps")
            ]
            md += (
                f"| {s['day']} | {name} | {p['active_opportunities']} / {e['total_opportunities']} | {e['paired_known_utilities']} / {e['eligible_opportunities']} | "
                + " | ".join(values)
                + " |\n"
            )
            cells = [
                s["day"],
                name,
                f"{p['active_opportunities']} / {e['total_opportunities']}",
                f"{e['paired_known_utilities']} / {e['eligible_opportunities']}",
                *values,
            ]
            html_rows.append(
                "<tr>" + "".join("<td>" + escape(v) + "</td>" for v in cells) + "</tr>"
            )
        dispositions.append(
            f"{s['day']}: {e['disposition']}; excluded forecast rows: {e['excluded_opportunities']}; unknown active pairs: {e['unknown_paired_utilities']}."
        )
    md += "\n" + "\n\n".join(dispositions) + "\n\n"
    md += "No pooling across dates, significance test, annualization or portfolio return. Original archived models and predictions are unchanged.\n\n"
    md += "\n".join("- " + line for line in LIMITS) + "\n"
    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Retained forecast execution</title><style>body{max-width:80em;margin:2em auto;padding:0 1em;font:16px system-ui;line-height:1.5;overflow-wrap:anywhere}table{border-collapse:collapse;min-width:850px}th,td{padding:.6em;border-bottom:1px solid #ccc;text-align:left}.table{overflow-x:auto}</style><h1>Retained forecasts under matched quoted execution costs</h1><p><strong>Retrospective diagnostic — DO NOT DEPLOY. All three original dates retained.</strong></p><p>0.001 BTC; 50 ms arrival delay; 5 bps commission per fill; fixed 10 bps forecast threshold; 2000 ms maximum quote age.</p><div class="table" tabindex="0" aria-label="All dates and three fixed policy controls"><table><thead><tr>'
        + "".join(
            "<th>" + v + "</th>"
            for v in (
                "Date",
                "Policy",
                "Active / total",
                "Known pairs",
                "Gross bps / opportunity",
                "Fee bps / opportunity",
                "Net bps / opportunity",
            )
        )
        + "</tr></thead><tbody>"
        + "".join(html_rows)
        + "</tbody></table></div><p>Scroll sideways on narrow screens. All bps are per eligible opportunity, including abstentions; these are not per-trade or portfolio returns.</p>"
        + "".join("<p>" + escape(v) + "</p>" for v in dispositions)
        + "<h2>Interpretation and limits</h2><ul>"
        + "".join("<li>" + escape(v) + "</li>" for v in LIMITS)
        + "</ul></html>"
    )
    return md, page


def write(archives, out):
    before = methods()
    plan()
    # Validate the full input set before creating any claimed output.
    paths = {day: Path(archives) / day / "qualification.tar.gz" for day in DAYS}
    for day, path in paths.items():
        expected = core.strict_json((maker_shadow.publication(day) / "archive.json").read_bytes())
        require(
            path.is_file()
            and not path.is_symlink()
            and path.stat().st_size == expected["bytes"]
            and core.sha(path) == expected["sha256"]
        )
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    sessions = []
    with tempfile.TemporaryDirectory() as directory:
        for day in DAYS:
            root = Path(directory) / day
            root.mkdir()
            result, inputs, lineage = session(paths[day], day, root)
            sessions.append(result)
            for key, name in forecast_execution.FILES.items():
                (out / (day + "-" + name)).write_bytes(inputs[key])
            (out / (day + "-lineage.jsonl")).write_bytes(
                b"".join(core.encoded(row).replace(b"\n", b"") + b"\n" for row in lineage)
            )
    require(before == methods())
    result = assemble(sessions)
    core.save(out / "result.json", result)
    md, page = render(result)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def verify(out):
    """Artifact-level arithmetic verification; raw lineage needs separate archive replay."""
    try:
        out = Path(out)
        require(out.is_dir() and not out.is_symlink())
        names = {day + "-" + name for day in DAYS for name in forecast_execution.FILES.values()}
        names |= {day + "-lineage.jsonl" for day in DAYS} | {
            "result.json",
            "README.md",
            "report.html",
        }
        require({p.name for p in out.iterdir()} == names | {"checksums.json"})
        for name in names | {"checksums.json"}:
            forecast_execution.read(out / name, 20000000)
        require(
            core.strict_json((out / "checksums.json").read_bytes())
            == {n: core.sha(out / n) for n in names}
        )
        stored = core.strict_json((out / "result.json").read_bytes())
        sessions = []
        for s, day in zip(stored["sessions"], DAYS, strict=True):
            require(s["day"] == day)
            inputs = {
                k: (out / (day + "-" + n)).read_bytes() for k, n in forecast_execution.FILES.items()
            }
            require(inputs["plan"] == PLAN.read_bytes())
            fresh = forecast_execution.analyze(
                inputs["packet"], inputs["quotes"], inputs["quote_metadata"], inputs["plan"]
            )
            require(design_restore.equivalent(s["execution"], fresh))
            require(design_restore.equivalent(s, summary(day, fresh)))
            packet_value = core.strict_json(inputs["packet"])
            members = core.strict_json(
                (maker_shadow.publication(day) / "archive-members.json").read_bytes()
            )
            for key, member in (
                ("csv_base64", "predictions.csv"),
                ("metadata_base64", "metadata.json"),
            ):
                require(
                    forecast_packet.digest(b64decode(packet_value["inputs"][key]))
                    == members["source/study--evaluation--evaluation--" + member]
                )
            require(packet_value["expected"]["evaluation"]["metrics"] == s["forecast_metrics"])
            check_lineage((out / (day + "-lineage.jsonl")).read_bytes(), inputs["quotes"], day)
            sessions.append(summary(day, fresh))
        fresh = assemble(sessions)
        require(design_restore.equivalent(stored, fresh))
        md, page = render(fresh)
        require((out / "README.md").read_text() == md and (out / "report.html").read_text() == page)
        return fresh
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
        raise core.StudyError(
            "BLOCKED_RELEASED_EXECUTION",
            "Retained sources, current methods and recomputed outputs must verify.",
        ) from None


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archives", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--compare-published", action="store_true")
    a = cli.parse_args(argv)
    try:
        require(a.verify != bool(a.archives))
        r = verify(a.out) if a.verify else write(a.archives, a.out)
        if a.compare_published:
            expected = verify(PUBLICATION)
            require(design_restore.equivalent(r, expected))
            require(
                {p.name: p.read_bytes() for p in a.out.iterdir()}
                == {p.name: p.read_bytes() for p in PUBLICATION.iterdir()}
            )
        print(r["status"] + "; all three dates retained; no deployment authorized.")
        return 0
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
        print(
            "BLOCKED_RELEASED_EXECUTION: exact public archives, fixed recipe and matching outputs required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Strictly predecision model features from the three original released tapes."""

import argparse
from bisect import bisect_left
from collections import Counter
from html import escape
from pathlib import Path
import re
import tempfile

from research.bot import core, design_restore, maker_shadow as source, prelabel_models as models

PUBLICATION = core.ROOT / "reports/source_model_features_20261210"
RULE = dict(
    kind="PREDECISION_QUOTE_FEATURES_V1",
    lookback_ms=1000,
    receipt_guard_ms=1,
    maximum_quote_age_ms=2000,
    age_clock="both callback receipt and writer admission",
    selection="last original quote strictly before each information deadline; no future-extent gate",
    local_momentum="10000 * (current OKX midpoint / past OKX midpoint - 1)",
    local_imbalance="(current OKX bid BTC size - ask BTC size) / sum of both BTC sizes",
    leader_momentum="10000 * (current Binance midpoint / past Binance midpoint - 1)",
    exported_precision="6 decimal places, exact integer HALF_EVEN; no clipping",
    processing_or_forecast_delivery_times_invented=False,
)
FIELDS = (
    "opportunity_id",
    "decision_time_ms",
    "decision_status",
    "missing_reason",
    "information_cutoff_ns",
    "max_source_available_ns",
    "quote_available_ns",
    "bid",
    "ask",
    "local_momentum_bps",
    "local_imbalance",
    "leader_momentum_bps",
)
ROLES = {
    "local_current": ("okx", 0),
    "local_lookback": ("okx", 1000),
    "leader_current": ("binance", 0),
    "leader_lookback": ("binance", 1000),
}
QUOTE_FIELDS = {
    "normalized_venue_position_1based",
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
LIMITS = [
    "Same three already-inspected closed-campaign archives and original 130-second calendars; 390 opportunities, not three full trading days or new independent observations.",
    "The fixed one-second lookback, one-millisecond receipt guard, two-second age ceilings and top-book imbalance definition are a new unregistered feature recipe. They are not the original model's spread feature or 100 ms leader lag; no old result is replaced.",
    "Feature values and availability depend only on selected predeadline quotes. No target, future quote, forecast, fill or outcome is used to exclude an opportunity. Valid future suffixes and missing later targets do not change a prefix feature row.",
    "The archive and metadata are sealed retrospective integrity checks, not online operational qualification. Whole-recording faults can block source loading. No future-extent check is used to decide feature availability; source completeness and feature eligibility are distinct.",
    "Quote availability is original single-writer admission, after callback receipt/enqueue. Freshness checks both callback and admission ages so queue delay cannot make an old received quote fresh again. Neither is an authenticated exchange-time or UTC-accuracy measurement.",
    "Selected raw segment hashes, line numbers, offsets, prices, normalized BTC sizes and exact nanoseconds are retained. Derived verification checks witness consistency and feature arithmetic only; original archive replay is required to prove quote selection and original-line membership.",
    "Actual feature computation and forecast delivery were not recorded. Their times remain null and this packet is deliberately not a ready-to-predict model FEATURES CSV. No timing row or model prediction is fabricated to bridge that gap.",
    "No models are fitted or scored, no policies selected, no alpha, fee-adjusted P&L, inference or new holdout is reported. The original closed campaign remains OBSERVED_BENCHMARK_FAILURE / DO_NOT_DEPLOY.",
    "This closes a source-to-feature calculation gap only. Authenticated source clocks, witnessed model/feature delivery, untouched evaluation, target execution calibration and a qualified collection host remain open. No enrollment, advancement or deployment is authorized.",
]


def require(ok):
    if not ok:
        raise ValueError("Original-source model features did not verify")


def contexts():
    result = {}
    for day in source.DAYS:
        root = source.publication(day)
        archive = core.strict_json((root / "archive.json").read_bytes())
        members = core.strict_json((root / "archive-members.json").read_bytes())
        protocol = source.PUBLICATION / "run" / (day + "-protocol.json")
        require(core.sha(protocol) == members["source/protocol.json"])
        config = core.strict_json(protocol.read_bytes())["evaluation"]["config"]
        require(config["mode"] == "sealed_spool")
        source.market.calendar(config["test"])
        result[day] = dict(
            calendar=config["test"],
            archive_sha256=archive["sha256"],
            verified_members=len(members),
            release_tag=archive["release_tag"],
            segment_hashes=sorted(
                v for k, v in members.items() if k.startswith("spool/") and k.endswith(".jsonl.gz")
            ),
        )
    return result


def methods():
    return {
        **models.methods(),
        **source.bindings(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
        **{
            str(
                (source.PUBLICATION / "run" / (day + "-protocol.json")).relative_to(core.ROOT)
            ): core.sha(source.PUBLICATION / "run" / (day + "-protocol.json"))
            for day in source.DAYS
        },
    }


def integer(v, lower=0, upper=9007199254740991):
    require(type(v) is int and lower <= v <= upper)
    return v


def number(v):
    return models.trial.proposal.rational(v)


def quote(q):
    require(type(q) is dict and set(q) == QUOTE_FIELDS)
    integer(q["available_ns"])
    integer(q["receive_ns"])
    require(q["receive_ns"] <= q["available_ns"])
    require(type(q["session"]) is str and 0 < len(q["session"]) <= 256)
    require(type(q["segment_sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", q["segment_sha256"]))
    integer(q["raw_line_1based"], 1, source.market.MAX_RECORDS)
    integer(q["normalized_venue_position_1based"], 1)
    integer(q["uncompressed_byte_offset"], 0, source.market.MAX_UNCOMPRESSED)
    bid, ask, bsize, asize = (number(q[k]) for k in ("bid", "ask", "bid_qty", "ask_qty"))
    require(0 < bid <= ask and bsize >= 0 and asize >= 0)
    return bid, ask, bsize, asize


def rounded(value):
    scaled = abs(value) * 10**6
    whole, remainder = divmod(scaled.numerator, scaled.denominator)
    if 2 * remainder > scaled.denominator or (2 * remainder == scaled.denominator and whole % 2):
        whole += 1
    return ("-" if value < 0 and whole else "") + f"{whole // 10**6}.{whole % 10**6:06d}"


def feature_row(t, selected):
    """Arithmetic from four original witnesses; no target or forecast inputs."""
    integer(t, RULE["lookback_ms"] + RULE["receipt_guard_ms"], 9000000000)
    require(type(selected) is dict and set(selected) == set(ROLES))
    deadline = (t - RULE["receipt_guard_ms"]) * source.NS
    reasons = []
    for role, (_, past) in ROLES.items():
        q = selected[role]
        when = deadline - past * source.NS
        if q is None:
            reasons.append(role + ":NO_PRIOR_QUOTE")
            continue
        quote(q)
        require(q["available_ns"] < when)
        if (
            max(when - q["receive_ns"], when - q["available_ns"])
            > RULE["maximum_quote_age_ms"] * source.NS
        ):
            reasons.append(role + ":STALE_QUOTE")
    for prefix in ("local", "leader"):
        a, b = (selected[prefix + "_" + s] for s in ("current", "lookback"))
        if a is not None and b is not None and a["session"] != b["session"]:
            reasons.append(prefix + ":CONNECTION_BOUNDARY")
    row = dict.fromkeys(FIELDS, "")
    row.update(opportunity_id=f"writer-{t}", decision_time_ms=str(t))
    if not reasons:
        lc, lo, bc, bo = (
            quote(selected[k])
            for k in ("local_current", "local_lookback", "leader_current", "leader_lookback")
        )
        if lc[2] + lc[3] == 0:
            reasons.append("local:ZERO_TOP_DEPTH")
        else:
            values = dict(
                local_momentum_bps=10000 * ((lc[0] + lc[1]) / (lo[0] + lo[1]) - 1),
                local_imbalance=(lc[2] - lc[3]) / (lc[2] + lc[3]),
                leader_momentum_bps=10000 * ((bc[0] + bc[1]) / (bo[0] + bo[1]) - 1),
            )
            if any(abs(v) > (1 if k == "local_imbalance" else 1000) for k, v in values.items()):
                reasons.append("MODEL_INPUT_OUT_OF_RANGE")
            else:
                local = selected["local_current"]
                row.update(
                    information_cutoff_ns=str(deadline),
                    max_source_available_ns=str(max(q["available_ns"] for q in selected.values())),
                    quote_available_ns=str(local["available_ns"]),
                    bid=local["bid"],
                    ask=local["ask"],
                    **{k: rounded(v) for k, v in values.items()},
                )
    row.update(
        decision_status="MISSING" if reasons else "AVAILABLE", missing_reason="|".join(reasons)
    )
    return row


def extract(books, calendar):
    source.market.calendar(calendar)
    require(0 < (calendar["end_ms"] - calendar["start_ms"]) // calendar["grid_ms"] <= 1000)
    require(set(books) == {"okx", "binance"})
    keys = {}
    for venue, rows in books.items():
        keys[venue] = [b.available_ns for b in rows]
        require(all(a <= b for a, b in zip(keys[venue], keys[venue][1:])))
    records = []
    for t in range(calendar["start_ms"], calendar["end_ms"], calendar["grid_ms"]):
        cutoff = (t - RULE["receipt_guard_ms"]) * source.NS
        selected = {}
        for role, (venue, past) in ROLES.items():
            # No comparison against the tape's final time: the future extent is not a feature.
            i = bisect_left(keys[venue], cutoff - past * source.NS) - 1
            selected[role] = (
                None
                if i < 0
                else dict(books[venue][i].trace(), normalized_venue_position_1based=i + 1)
            )
        row = feature_row(t, selected)
        records.append(
            dict(
                row=row,
                information_deadline_ns=cutoff,
                source_quotes=selected,
                feature_available_ns=None,
                forecast_available_ns=None,
            )
        )
    return records


def consistent_witnesses(records):
    """Check replay consistency among retained witnesses, not unwitnessed tape lines."""
    known = {venue: {} for venue in ("okx", "binance")}
    for r in records:
        for role, (venue, _) in ROLES.items():
            q = r["source_quotes"][role]
            if q is not None:
                index = q["normalized_venue_position_1based"]
                require(known[venue].setdefault(index, q) == q)
    ordered = {venue: [q for _, q in sorted(points.items())] for venue, points in known.items()}
    for venue, points in ordered.items():
        require(all(a["available_ns"] <= b["available_ns"] for a, b in zip(points, points[1:])))
    keys = {venue: [q["available_ns"] for q in points] for venue, points in ordered.items()}
    for r in records:
        for role, (venue, past) in ROLES.items():
            when = r["information_deadline_ns"] - past * source.NS
            i = bisect_left(keys[venue], when) - 1
            expected = None if i < 0 else ordered[venue][i]
            require(r["source_quotes"][role] == expected)


def summarize(records):
    require(bool(records))
    reasons = Counter()
    for r in records:
        reasons.update(r["row"]["missing_reason"].split("|") if r["row"]["missing_reason"] else [])
    return dict(
        opportunities=len(records),
        available=sum(r["row"]["decision_status"] == "AVAILABLE" for r in records),
        missing=sum(r["row"]["decision_status"] == "MISSING" for r in records),
        missing_reasons=dict(sorted(reasons.items())),
        fixed_endpoint_examples=[records[i]["row"] for i in sorted({0, len(records) - 1})],
        feature_delivery_observed=False,
        forecast_delivery_observed=False,
        model_runner_input_ready=False,
    )


def result(sessions):
    return dict(
        kind="RETAINED_SOURCE_MODEL_FEATURES_V1",
        status="INSPECTED_SOURCE_FEATURE_CALCULATION_ONLY",
        recipe=RULE,
        source_contexts=contexts(),
        methods=methods(),
        sessions=sessions,
        total_opportunities=sum(s["opportunities"] for s in sessions.values()),
        available_opportunities=sum(s["available"] for s in sessions.values()),
        model_runner_input_ready=False,
        feature_delivery_observed=False,
        forecast_delivery_observed=False,
        models_fitted=False,
        forecasts_generated=False,
        statistical_inference_performed=False,
        new_market_observations=0,
        account_actions_performed=0,
        research_advancement_authorized=False,
        deployment_authorized=False,
        source_clock_authenticated=False,
        limitations=list(LIMITS),
    )


def render(r):
    example_headers = [
        "Original window",
        "Writer time ms",
        "Local momentum bps",
        "Local imbalance",
        "Leader momentum bps",
        "Feature state",
    ]
    examples = [
        [
            day,
            row["decision_time_ms"],
            *(
                row[k] or "UNKNOWN"
                for k in ("local_momentum_bps", "local_imbalance", "leader_momentum_bps")
            ),
            row["decision_status"],
        ]
        for day, s in r["sessions"].items()
        for row in s["fixed_endpoint_examples"]
    ]
    headers = [
        "Original window",
        "Calendar opportunities",
        "Features available",
        "Features missing",
        "Model-input readiness",
    ]
    rows = [
        [
            day,
            str(s["opportunities"]),
            str(s["available"]),
            str(s["missing"]),
            "BLOCKED: delivery times not recorded",
        ]
        for day, s in r["sessions"].items()
    ]
    md = "# Original-source predecision model features\n\n**Retrospective feature calculation only. No forecasts, new policy outcomes or live timing claims.**\n\n"
    md += (
        "| "
        + " | ".join(headers)
        + " |\n|"
        + "---|" * len(headers)
        + "\n"
        + "".join("| " + " | ".join(row) + " |\n" for row in rows)
    )
    md += "\nLocal and leader midpoint momentum use the same fixed one-second window, ending one millisecond before decision. Local imbalance uses normalized OKX top-book BTC sizes. Targets are not admitted.\n\n"
    md += (
        "## Fixed endpoint examples\n\nFirst and last scheduled opportunities per window, not selected by feature value. All rows remain in the CSV and witness files.\n\n| "
        + " | ".join(example_headers)
        + " |\n|"
        + "---|" * len(example_headers)
        + "\n"
        + "".join("| " + " | ".join(row) + " |\n" for row in examples)
        + "\n"
    )
    md += "\n".join("- " + v for v in LIMITS) + "\n"
    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Original-source model features</title><style>'
        + models.trial.STYLE
        + '</style><h1>Original-source predecision model features</h1><p><strong>Retrospective feature calculation only. No forecasts, new policy outcomes or live timing claims.</strong></p><p>Fixed one-second local/leader midpoint momentum and OKX top-book imbalance, with a one-millisecond predecision guard. Feature and forecast delivery times remain unknown.</p><div class="scroll" tabindex="0"><table><thead><tr>'
    )
    page += "".join("<th>" + escape(v) + "</th>" for v in headers) + "</tr></thead><tbody>"
    page += (
        "".join(
            "<tr>" + "".join("<td>" + escape(v) + "</td>" for v in row) + "</tr>" for row in rows
        )
        + "</tbody></table></div>"
    )
    page += (
        '<h2>Fixed endpoint examples</h2><p>First and last scheduled opportunities per window, not selected by feature value. All rows remain in the CSV and witness files.</p><div class="scroll" tabindex="0"><table><thead><tr>'
        + "".join("<th>" + escape(v) + "</th>" for v in example_headers)
        + "</tr></thead><tbody>"
    )
    page += (
        "".join(
            "<tr>" + "".join("<td>" + escape(v) + "</td>" for v in row) + "</tr>"
            for row in examples
        )
        + "</tbody></table></div><ul>"
    )
    page += "".join("<li>" + escape(v) + "</li>" for v in LIMITS) + "</ul></html>"
    return md, page


def write(archives, out):
    out = Path(out)
    require(not out.exists())
    out.mkdir(parents=True, mode=0o700)
    sessions = {}
    expected = contexts()
    with tempfile.TemporaryDirectory() as directory:
        for day in source.DAYS:
            books, _, calendar, _ = source.restore(
                Path(archives) / day / "qualification.tar.gz", day, Path(directory) / day
            )
            require(calendar == expected[day]["calendar"])
            records = extract(books, calendar)
            (out / (day + "-features.csv")).write_bytes(
                models.csv_bytes([r["row"] for r in records], FIELDS)
            )
            (out / (day + "-witness.jsonl")).write_bytes(
                b"".join(core.encoded(r).replace(b"\n", b"") + b"\n" for r in records)
            )
            sessions[day] = summarize(records)
    r = result(sessions)
    core.save(out / "result.json", r)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    require(design_restore.equivalent(verify(out), r))
    return r


def verify(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    names = {
        day + suffix for day in source.DAYS for suffix in ("-features.csv", "-witness.jsonl")
    } | {"result.json", "README.md", "report.html"}
    require({p.name for p in out.iterdir()} == names | {"checksums.json"})
    for name in names | {"checksums.json"}:
        models.trial.execution.read(out / name, 8000000)
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {name: core.sha(out / name) for name in names}
    )
    sessions = {}
    for day, c in contexts().items():
        records = []
        times = range(c["calendar"]["start_ms"], c["calendar"]["end_ms"], c["calendar"]["grid_ms"])
        raw_rows = (out / (day + "-witness.jsonl")).read_bytes().splitlines()
        require(len(raw_rows) == len(times))
        for raw, t in zip(raw_rows, times, strict=True):
            r = core.strict_json(raw)
            require(
                type(r) is dict
                and set(r)
                == {
                    "row",
                    "information_deadline_ns",
                    "source_quotes",
                    "feature_available_ns",
                    "forecast_available_ns",
                }
            )
            require(r["feature_available_ns"] is None and r["forecast_available_ns"] is None)
            require(r["information_deadline_ns"] == (t - RULE["receipt_guard_ms"]) * source.NS)
            row = feature_row(t, r["source_quotes"])
            require(design_restore.equivalent(row, r["row"]))
            for q in r["source_quotes"].values():
                if q is not None:
                    require(q["segment_sha256"] in c["segment_hashes"])
            records.append(r)
        require(
            (out / (day + "-features.csv")).read_bytes()
            == models.csv_bytes([r["row"] for r in records], FIELDS)
        )
        consistent_witnesses(records)
        sessions[day] = summarize(records)
    fresh = result(sessions)
    require(design_restore.equivalent(core.strict_json((out / "result.json").read_bytes()), fresh))
    md, page = render(fresh)
    require((out / "README.md").read_text() == md and (out / "report.html").read_text() == page)
    return fresh


def compare(out):
    out = Path(out)
    verify(out)
    verify(PUBLICATION)
    require(
        {p.name: p.read_bytes() for p in out.iterdir()}
        == {p.name: p.read_bytes() for p in PUBLICATION.iterdir()}
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--compare-published", action="store_true")
    a = parser.parse_args(argv)
    try:
        if a.verify:
            require(a.archives is None and not a.compare_published)
            verify(a.out)
            print(
                "DERIVED_FEATURE_ARITHMETIC_VERIFIED; original selection requires archive replay."
            )
        else:
            require(a.archives is not None)
            write(a.archives, a.out)
            if a.compare_published:
                compare(a.out)
            print(
                "ORIGINAL_ARCHIVE_FEATURE_REPLAY_COMPLETE; inspected data only; delivery timing remains unknown."
            )
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        RecursionError,
        UnicodeError,
    ):
        print(
            "BLOCKED_SOURCE_MODEL_FEATURES: original archives or internally consistent witnesses required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

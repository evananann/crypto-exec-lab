"""Reproduce causal L1 microstructure features from pinned original quote archives."""

import argparse
from bisect import bisect_left
from collections import Counter
import gzip
import hashlib
import io
import json
from pathlib import Path
import tempfile
import zlib

from research.bot import core, brief, causal_microstructure as adapter

base = adapter.base
PUBLICATION = core.ROOT / "reports/causal_microstructure_v1"
MAX_UNPACKED = 128 * 1024 * 1024
LIMITS = [
    "Development feature arithmetic on the same three inspected 130-second calendars and 390 overlapping target opportunities. The quote witnesses are reused observations, not new independent samples or a holdout.",
    "One-second windows, a one-millisecond decision guard and two-second age/gap ceilings are explicit development settings. They are not qualified maker freshness limits, measured compute delays or calibrated execution latency.",
    "OFI describes changes in the observed normalized L1 quote stream. It is not aggressor trade flow, cancellation volume, L2/L5/L10 imbalance, VPIN or an estimate of exact queue position. Undetected feed omissions remain possible; an observed gap is not proof of missing exchange messages.",
    "A boundary predecessor and every observed update in [L,C) enter OFI. Normalized OFI uses the update-weighted mean side depth, including the anchor; it is not time-weighted or a probability. Microprice is an L1 size-weighted proxy, not a fitted fair-value estimate.",
    "BTC quantities are supplied by the existing contemporaneous instrument-metadata normalization. The reusable adapter requires an explicit unit declaration and cannot authenticate that declaration or convert unknown contract quantities itself.",
    "Snapshot and window availability are separate for each venue. Unknown units, stale or zero depth, missing boundary history, connection changes and observed update gaps remain explicit. No opportunity or unavailable feature is silently dropped, zero-filled, clipped or forward-filled through an invalid window.",
    "Compressed shared quote tapes retain every normalized position between the first required boundary predecessor and the final strict cutoff. Derived verification checks their internal arithmetic and witnesses. The separate original-archive replay is required to prove raw-line membership, selection and completeness relative to those source archives.",
    "Source availability means recorded writer admission after callback receipt. Actual feature computation and forecast delivery were not recorded; both remain null. Clock authentication, physical one-way latency and live model-input readiness are not established.",
    "No target or forecast enters the adapter. No model is fitted or selected, no execution utility or profitability is estimated, no statistical inference or account action occurs, and no original study or no-deploy verdict is replaced.",
]


def canonical(value):
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def methods():
    return {
        **base.methods(),
        **{
            str(p.relative_to(core.ROOT)): core.sha(p)
            for p in (
                Path(__file__),
                Path(adapter.__file__),
                Path(brief.__file__),
            )
        },
    }


def streams_from_books(books, calendar, context):
    result = {}
    for venue, rows in books.items():
        keys = [q.available_ns for q in rows]
        first = (
            calendar["start_ms"] - adapter.RULE["receipt_guard_ms"] - adapter.RULE["lookback_ms"]
        ) * adapter.NS
        last = (
            calendar["end_ms"] - calendar["grid_ms"] - adapter.RULE["receipt_guard_ms"]
        ) * adapter.NS
        a, b = max(0, bisect_left(keys, first) - 1), bisect_left(keys, last)
        result[venue] = dict(
            venue=venue,
            instrument=adapter.IDENTITIES[venue],
            market="perpetual",
            quantity_unit="BTC",
            clock_id="archive:" + context["archive_sha256"],
            quotes=[
                dict(rows[i].trace(), normalized_venue_position_1based=i + 1) for i in range(a, b)
            ],
        )
    return adapter.prepared(result, calendar)


def packed(raw):
    body = io.BytesIO()
    with gzip.GzipFile(fileobj=body, mode="wb", filename="", mtime=0, compresslevel=9) as stream:
        stream.write(raw)
    return body.getvalue()


def unpacked(path):
    try:
        with gzip.open(path, "rb") as stream:
            raw = stream.read(MAX_UNPACKED + 1)
    except (OSError, EOFError, zlib.error):
        raise ValueError("Invalid bounded quote tape") from None
    adapter.require(0 < len(raw) <= MAX_UNPACKED)
    return raw


def derived(streams, calendar, context):
    adapter.require(
        all(
            s["quantity_unit"] == "BTC" and s["clock_id"] == "archive:" + context["archive_sha256"]
            for s in streams.values()
        )
    )
    selected = adapter.prepared(streams, calendar)
    adapter.require(selected == streams)
    for stream in streams.values():
        for q in stream["quotes"]:
            adapter.require(q["segment_sha256"] in context["segment_hashes"])
    records = adapter.extract(streams, calendar)
    sessions = {}
    for role in ("local", "leader"):
        entry = {}
        for group in ("snapshot", "window"):
            reasons = Counter()
            for r in records:
                reasons.update(filter(None, r[role][group + "_reason"].split("|")))
            entry[group] = dict(
                available=sum(r[role][group + "_status"] == "AVAILABLE" for r in records),
                missing=sum(r[role][group + "_status"] == "MISSING" for r in records),
                missing_reasons=dict(sorted(reasons.items())),
            )
        sessions[role] = entry
    raw = canonical(streams)
    summary = dict(
        opportunities=len(records),
        roles=sessions,
        retained_quote_rows={v: len(s["quotes"]) for v, s in streams.items()},
        canonical_quote_tape_sha256=hashlib.sha256(raw).hexdigest(),
        fixed_endpoint_examples=[adapter.flat(records[i]) for i in sorted({0, len(records) - 1})],
    )
    outputs = {
        "features.csv": base.models.csv_bytes([adapter.flat(r) for r in records], adapter.FIELDS),
        "audit.jsonl": b"".join(canonical(r) for r in records),
    }
    return summary, outputs


def result(sessions):
    return dict(
        kind="RETAINED_CAUSAL_L1_MICROSTRUCTURE_V1",
        status="DEVELOPMENT_FEATURE_CALCULATION_ONLY",
        recipe=adapter.RULE,
        source_contexts=base.contexts(),
        methods=methods(),
        sessions=sessions,
        total_opportunities=sum(s["opportunities"] for s in sessions.values()),
        retained_quote_rows=sum(sum(s["retained_quote_rows"].values()) for s in sessions.values()),
        new_market_observations=0,
        account_actions_performed=0,
        feature_delivery_observed=False,
        forecast_delivery_observed=False,
        model_runner_input_ready=False,
        source_clock_authenticated=False,
        models_fitted=False,
        forecasts_generated=False,
        statistical_inference_performed=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        raw_archive_replay_required=True,
        limitations=list(LIMITS),
    )


def render(r):
    text = "# Causal L1 OFI and microprice feature adapter\n\n**Development feature calculation only. DO_NOT_DEPLOY.**\n\n"
    text += "| Retained recording | Opportunities | Local microprice | Local OFI | Leader microprice | Leader OFI |\n|---|---:|---:|---:|---:|---:|\n"
    for day, s in r["sessions"].items():
        values = [
            day,
            s["opportunities"],
            *[
                s["roles"][role][group]["available"]
                for role in ("local", "leader")
                for group in ("snapshot", "window")
            ],
        ]
        text += "| " + " | ".join(map(str, values)) + " |\n"
    text += f"\nAll {r['total_opportunities']} scheduled opportunities remain. The {r['retained_quote_rows']:,} retained quote witnesses reuse the original recordings; they are not independent new observations. Availability is a feature contract, not a forecast or execution result.\n\n"
    text += "## Timing and arithmetic\n\nAt decision t, C=(t−1 ms), L=C−1 s. Select a boundary quote strictly before L; include every admitted update in [L,C), preserving writer order at equal timestamps. Select the current quote strictly before C. Microprice and OFI have separate status and reason fields per venue.\n\n"
    text += "Microprice = (ask × bid BTC size + bid × ask BTC size) / total BTC size. OFI sums signed bid/ask price-and-size transitions from the boundary predecessor through every observed window update. Momentum and imbalance remain alongside them. Prices are USDT/BTC, raw OFI is BTC, normalized OFI is dimensionless, and spread/microprice offset/momentum are bps.\n\n"
    text += "## Research decision\n\nThe adapter supports a separately reviewed future feature experiment. This report measures coverage and verifies arithmetic only. No favorable feature, model or horizon is selected. The original campaign, model ablation and no-deploy decisions remain unchanged.\n\n"
    text += "\n".join("- " + s for s in LIMITS) + "\n"
    return text, brief.html_document(text)


def finish(out, sessions):
    r = result(sessions)
    md, page = render(r)
    for name, raw in {
        "result.json": core.encoded(r),
        "README.md": md.encode(),
        "report.html": page.encode(),
    }.items():
        (out / name).write_bytes(raw)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def write(archives, out):
    out = Path(out)
    adapter.require(not out.exists())
    before = methods()
    out.mkdir(parents=True)
    sessions = {}
    with tempfile.TemporaryDirectory() as tmp:
        for day, context in base.contexts().items():
            books, _, calendar, _ = base.source.restore(
                Path(archives) / day / "qualification.tar.gz",
                day,
                Path(tmp) / day,
            )
            adapter.require(calendar == context["calendar"])
            streams = streams_from_books(books, calendar, context)
            sessions[day], outputs = derived(streams, calendar, context)
            tape = canonical(streams)
            adapter.require(len(tape) <= MAX_UNPACKED)
            (out / (day + "-quotes.json.gz")).write_bytes(packed(tape))
            for name, raw in outputs.items():
                (out / (day + "-" + name)).write_bytes(raw)
    adapter.require(before == methods())
    return finish(out, sessions)


def verify(out):
    out = Path(out)
    adapter.require(out.is_dir() and not out.is_symlink())
    names = {
        day + suffix
        for day in base.source.DAYS
        for suffix in (
            "-quotes.json.gz",
            "-features.csv",
            "-audit.jsonl",
        )
    } | {"result.json", "README.md", "report.html"}
    adapter.require({p.name for p in out.iterdir()} == names | {"checksums.json"})
    for name in names | {"checksums.json"}:
        p = out / name
        adapter.require(
            p.is_file() and not p.is_symlink() and 0 < p.stat().st_size <= core.MAX_BYTES
        )
    adapter.require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {n: core.sha(out / n) for n in names}
    )
    before = methods()
    sessions = {}
    for day, context in base.contexts().items():
        raw = unpacked(out / (day + "-quotes.json.gz"))
        streams = core.strict_json(raw)
        adapter.require(canonical(streams) == raw)
        sessions[day], outputs = derived(streams, context["calendar"], context)
        for name, data in outputs.items():
            adapter.require((out / (day + "-" + name)).read_bytes() == data)
    r = result(sessions)
    md, page = render(r)
    for name, raw in {
        "result.json": core.encoded(r),
        "README.md": md.encode(),
        "report.html": page.encode(),
    }.items():
        adapter.require((out / name).read_bytes() == raw)
    adapter.require(before == methods())
    return r


def compare(out):
    verify(out)
    verify(PUBLICATION)
    for p in PUBLICATION.iterdir():
        if p.name == "checksums.json":
            continue
        other = Path(out) / p.name
        adapter.require(
            unpacked(p) == unpacked(other)
            if p.name.endswith(".gz")
            else p.read_bytes() == other.read_bytes()
        )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("write", "verify", "replay"))
    p.add_argument("--archives", type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args(argv)
    try:
        if a.mode == "verify":
            verify(a.out)
            print(
                "VERIFIED_DERIVED_CAUSAL_MICROSTRUCTURE: arithmetic only; original archive replay remains separate."
            )
        else:
            adapter.require(a.archives is not None)
            write(a.archives, a.out)
            if a.mode == "replay":
                compare(a.out)
            print(
                "VERIFIED_ORIGINAL_CAUSAL_MICROSTRUCTURE: pinned archives replayed; development features only."
            )
        return 0
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError, EOFError):
        print(
            "BLOCKED_CAUSAL_MICROSTRUCTURE: source, units, timing, budget or arithmetic did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

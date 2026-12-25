"""Source-bound temporal stability report; no recalibration or promotion."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from research.marketdata import phase_stability as trial, phase_stability_audit as audit

PUBLICATION = trial.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "phase-stability-bindings.json"
BINDINGS_SHA256 = "4f088a0ab287aae716dbf9aab84367bca3d08ce40fea9757b92da380ddb76c36"
MARKER = "VERIFIED_PHASE_STABILITY: 6 continuous 60s legs; 7200 shared buckets; 21600 decisions; fixed 50/5/20ms gates and 30s metadata TTL; no rephasing or promotion."


def outputs(out):
    trial.check(sha256(BINDINGS.read_bytes()).hexdigest() == BINDINGS_SHA256)
    trial.check(
        trial.fingerprint(out / "source") == trial.l2.decode(BINDINGS.read_bytes())["files_sha256"]
    )
    prior = trial.short.PUBLICATION / "result.json"
    trial.check(sha256(prior.read_bytes()).hexdigest() == trial.PLAN["development_result_sha256"])
    result = audit.inspect(out / "source")
    segments, drift, metadata = [], [], []
    for leg in result["legs"]:
        for i, counts in enumerate(leg["segment_counts"]):
            segments.append(
                dict(
                    leg=leg["leg"],
                    segment=i,
                    start_seconds=i * 10,
                    end_seconds=(i + 1) * 10,
                    status_counts=counts,
                )
            )
        for row in leg["phase_diagnostics"]:
            drift.append(dict(leg=leg["leg"], **row))
        root = out / "source" / f"leg-{leg['leg']:02d}"
        path = root / "metadata.jsonl.gz"
        if path.exists():
            for row in trial.read_rows(path):
                e = row["event"]
                metadata.append(
                    dict(
                        leg=leg["leg"],
                        metadata_id=e["metadata_id"],
                        used=row["used"],
                        status=e["status"],
                        scheduled_ns=e["scheduled_ns"],
                        request_started_ns=e.get("request_started_ns"),
                        response_received_ns=e.get("response_received_ns"),
                        available_ns=e["available_ns"],
                        payload_sha256=sha256(
                            trial.base64.b64decode(e["payload_base64"], validate=True)
                        ).hexdigest()
                        if e["status"] == "OK"
                        else None,
                        error_class=e["error_class"],
                    )
                )
    displacements = [row["medoid_shift_ns"] for row in drift if row["medoid_shift_ns"] is not None]
    base = Path(__file__).resolve().parents[2]
    result.update(
        evidence_kind="fresh_six_minute_fixed_phase_engineering_observations",
        clock_samples=sum(leg["clock_diagnostics"]["samples"] for leg in result["legs"]),
        periodic_clock_samples=sum(
            leg["clock_diagnostics"].get("periodic_samples", 0) for leg in result["legs"]
        ),
        capture_cli_exit_code=trial.l2.decode(BINDINGS.read_bytes())["capture_cli"]["exit_code"],
        source_bindings_sha256=BINDINGS_SHA256,
        development_result_sha256=trial.PLAN["development_result_sha256"],
        publication_methods={
            str(p.relative_to(base)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), BINDINGS, Path(audit.__file__))
        },
        observed_drift_segments=len(displacements),
        segments_exceeding_headroom=sum(row["medoid_exceeds_headroom"] is True for row in drift),
        maximum_absolute_medoid_shift_ns=max((abs(d) for d in displacements), default=None),
        decision=(
            "The predefined descriptive persistence screen passes on these six one-minute runs. This is conditional engineering evidence only; preserve all controls and repeat on a qualified host before any promotion."
            if result["descriptive_persistence_screen"]
            else "The predefined descriptive persistence screen fails. A single frozen warm-up phase is not shown to provide a persistent advantage over both controls throughout these runs. Preserve all results; do not retune or promote on this evidence."
        ),
    )
    text = [
        "# Longer-run stability of frozen phase calibration",
        "",
        "**Six fresh continuous one-minute runs; no rephasing; original timing gates and metadata TTL.**",
        "",
        "## Design fixed before collection",
        "",
        "Each leg has the same two-second warm-up, last-16 admitted receipt-phase medoid, fixed 10 ms headroom, minimum eight updates, 250 ms startup lead and phase controls as the earlier short experiment. The phase is frozen once for all sixty evaluation seconds. There is no segment reset of the book, feature cache, connection, phase or native sequence.",
        "",
        "Three independent continuous workers observe a common source stream and 1,200 polls each, retaining all six launch-order permutations, dispatch rotation and predefined baseline dithers. Every policy polls once in each common 50 ms bucket; their actual scheduled timestamps differ. These are not paired identical-time economic opportunities. The unchanged decision method is called with a local slot index modulo 200; explicit global_slot and segment fields retain every calendar identity without resetting state.",
        "",
        "The interval, actual start/finish deadline and receipt-age gates remain **50 ms / 5 ms / 20 ms**. The original metadata age budget remains **30 seconds**. A new continuous runner and bounded gzip journals apply symmetrically to all controls; historical short/long runtime comparisons are not causal effects.",
        "",
        "Metadata GETs run separately from source reception every twenty seconds. Observed completion must precede worker application, all validated contract terms must be unchanged, and book/quote/feature timestamps cannot refresh. Changed terms invalidate the cache and abort the worker; missing required metadata eventually fails the original age gate. All GET attempts, including unused terminal results, are retained. No expiry budget is extended and the source connection is not restarted to renew metadata.",
        "",
        "The plan/runtime hashes precede all six once-only captures. Input bindings were made after inspection. No outcome-driven retries, duration changes, rolling recalibration, headroom tuning or dropped slots are permitted.",
        "",
        "## Entire legs",
        "",
        "| Leg | Unshifted READY / missed | Fixed +25 ms READY / missed | Calibrated READY / missed |",
        "|---|---:|---:|---:|",
    ]
    for leg in result["legs"]:
        text.append(
            f"| {leg['leg']} | "
            + " | ".join(
                f"{leg['status_counts'][p].get('READY', 0)} / {leg['status_counts'][p].get('MISSED_SLOT', 0)}"
                for p in trial.POLICIES
            )
            + " |"
        )
    text += [
        "",
        "| Status over 7,200 shared buckets | Unshifted | Fixed +25 ms | Calibrated |",
        "|---|---:|---:|---:|",
    ]
    for status in sorted(set().union(*(set(result["status_counts"][p]) for p in trial.POLICIES))):
        text.append(
            "| "
            + status
            + " | "
            + " | ".join(str(result["status_counts"][p].get(status, 0)) for p in trial.POLICIES)
            + " |"
        )
    text += [
        "",
        "## Time segments pooled across the six legs",
        "",
        "Each cell has a fixed denominator of 1,200. These time slices are dependent views of six runs, not 36 independent trials.",
        "",
        "| Seconds since evaluation start | Unshifted READY / missed | Fixed +25 ms READY / missed | Calibrated READY / missed |",
        "|---|---:|---:|---:|",
    ]
    for i, counts in enumerate(result["segments"]):
        text.append(
            f"| {i * 10}–{(i + 1) * 10} | "
            + " | ".join(
                f"{counts[p].get('READY', 0)} / {counts[p].get('MISSED_SLOT', 0)}"
                for p in trial.POLICIES
            )
            + " |"
        )
    text += [
        "",
        "| First-to-last ten-second READY change | Count / 1,200 | Percentage points |",
        "|---|---:|---:|",
    ]
    for p in trial.POLICIES:
        delta = result["first_last_ready_change"][p]
        text.append(f"| {p} | {delta:+d} | {delta * 100 / 1200:+.4f} |")
    text += [
        "",
        f"Predefined descriptive persistence screen passed: **{result['descriptive_persistence_screen']}**. It requires complete/equivalent runs, calibrated pooled READY exceeding both controls in every one of the six time segments, and a full-run gain over unshifted in at least four legs. Every miss remains a separate endpoint; no utility weights, non-inferiority margin, bootstrap significance or stationarity claim is fitted after collection.",
        "",
        f"All {result['matched_computed_frames']} shared computed book/feature states have {result['exact_feature_matches']} exact matches. The full 21,600-decision budget remains. All actions are NO_ORDER. Original indexed compressed worker traces retain every actual start, completion, selection, quote age, global slot, segment and selected event.",
        "",
        "## Receipt-phase drift and metadata",
        "",
        "| Leg | Segment (s) | Admitted receipts | Signed medoid shift (ms) | Absolute residual p95 (ms) | Medoid outside 10 ms headroom |",
        "|---|---|---:|---:|---:|---|",
    ]
    for row in drift:
        shift = (
            "—" if row["medoid_shift_ns"] is None else f"{row['medoid_shift_ns'] / 1000000:+.6f}"
        )
        p95 = row["residual_abs_ns"]["p95"]
        residual = "—" if p95 is None else f"{p95 / 1000000:.6f}"
        text.append(
            f"| {row['leg']} | {row['segment'] * 10}–{(row['segment'] + 1) * 10} | {row['admitted_receipts']} | {shift} | {residual} | {row['medoid_exceeds_headroom']} |"
        )
    text += [
        "",
        f"The diagnostic observes {result['observed_drift_segments']} segment medoids; {result['segments_exceeding_headroom']} exceed the fixed 10 ms planning headroom. This retrospective phase analysis never changes a schedule. Signed displacement is circular modulo 50 ms in [-25 ms,25 ms); it is neither cumulative clock drift nor one-way network latency. Medoids can hide tail jitter; actual READY and missed decisions remain authoritative.",
        "",
        f"Metadata attempts retained: {result['metadata_attempts']}; used in the common worker stream: {result['metadata_used']}. Every raw response, observed availability, dispatch and worker application is replayed, preserving the 30 s expiry limit. Renewals preserve the current book and cannot supply a newly received quote or repair a stale feature.",
        "",
        "## Clock-replay correction",
        "",
        "All original start/periodic/end samples are retained and checked. The frozen collector completed six captures, then its original CLI post-capture replay failed because it assumed only two clock records. capture-cli.json retains that outcome. A separately versioned offline auditor corrects only clock-row validation/counting; frozen capture code, data, phases, deadlines and all other reconstruction checks remain. No capture was rerun or sample cropped.",
        "",
        "## Conclusion and limits",
        "",
        result["decision"],
        "",
        "Six one-minute same-host runs are longer engineering observations, not multi-day host qualification, independent statistical samples or production reliability evidence. Source phase/jitter and shared CPU/OS/IPC effects are uncontrolled. Software compression/control instrumentation changed for all new policies, so old short-run totals are not a causal before/after control. Native cadence and clock diagnostics remain limitations.",
        "",
        "NTP availability: "
        + str(sum(leg["clock_diagnostics"]["ntp_available_samples"] for leg in result["legs"]))
        + "/"
        + str(sum(leg["clock_diagnostics"]["samples"] for leg in result["legs"]))
        + ". No UTC, always-on host, cross-venue timing, financial holdout, forecast utility, fills or economic edge is qualified. No production policy is selected.",
        "",
    ]

    def encode(rows):
        return b"".join(trial.native.encoded(row) + b"\n" for row in rows)

    return {
        "result.json": trial.shadow.source.encoded(result),
        "README.md": "\n".join(text).encode(),
        "segments.jsonl": encode(segments),
        "phase-drift.jsonl": encode(drift),
        "metadata-audit.jsonl": encode(metadata),
        "capture-cli.json": trial.native.encoded(
            trial.l2.decode(BINDINGS.read_bytes())["capture_cli"]
        ),
    }


def write(out):
    out = Path(out)
    trial.check(
        out.is_dir() and not out.is_symlink() and {p.name for p in out.iterdir()} == {"source"}
    )
    for name, body in outputs(out).items():
        with (out / name).open("xb") as stream:
            stream.write(body)
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }
    (out / "checksums.json").write_bytes(trial.native.encoded(checks))


def verify(out):
    out = Path(out)
    trial.check(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()}
        == {
            "source",
            "result.json",
            "README.md",
            "segments.jsonl",
            "phase-drift.jsonl",
            "metadata-audit.jsonl",
            "capture-cli.json",
            "checksums.json",
        }
    )
    paths = list(out.rglob("*"))
    trial.check(len(paths) <= 190 and all(not p.is_symlink() for p in paths))
    trial.check(sum(p.stat().st_size for p in paths if p.is_file()) <= 280000000)
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in paths
        if p.is_file() and p.name != "checksums.json"
    }
    trial.check(checks == trial.l2.decode((out / "checksums.json").read_bytes()))
    expected = outputs(out)
    trial.check(all((out / name).read_bytes() == body for name, body in expected.items()))
    return json.loads(expected["result.json"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["write", "verify"])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.mode == "write":
            write(args.out)
        else:
            verify(args.out)
        print(MARKER)
        return 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        ArithmeticError,
        StopIteration,
        EOFError,
        trial.zlib.error,
    ):
        print(
            "BLOCKED_PHASE_STABILITY_REPORT: original inputs, metadata renewal, frozen phase or continuous timing did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

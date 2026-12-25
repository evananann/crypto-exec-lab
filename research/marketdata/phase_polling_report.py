"""Recompute the fresh warm-up-calibrated immediate-polling experiment offline."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from research.marketdata import phase_polling as trial

PUBLICATION = trial.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "phase-polling-bindings.json"
BINDINGS_SHA256 = "f5b344ca89e183af44f3fff5bea4f6a78e33f1e8ec3638f7ffd165830d3552c2"
MARKER = "VERIFIED_PHASE_POLLING: 1200 shared buckets; 3600 immediate decisions; fixed 50/5/20ms gates; warm-up-only phase; no promotion."


def outputs(out):
    trial.check(sha256(BINDINGS.read_bytes()).hexdigest() == BINDINGS_SHA256)
    trial.check(
        trial.fingerprint(out / "source") == trial.l2.decode(BINDINGS.read_bytes())["files_sha256"]
    )
    prior = trial.previous.PUBLICATION / "result.json"
    trial.check(sha256(prior.read_bytes()).hexdigest() == trial.PLAN["development_result_sha256"])
    result = trial.inspect(out / "source")
    calendar, buckets, calibration = [], [], []
    for leg in result["legs"]:
        index = leg["leg"]
        if "schedule" not in leg:
            continue
        w = leg["schedule"]["window_start_ns"]
        events = {}
        for policy in trial.POLICIES:
            trace = trial.read_rows(
                out / "source" / f"leg-{index:02d}" / policy / "candidate.jsonl"
            )
            events[policy] = [r for r in trace if r["kind"] in ("decision", "unobserved")]
            for e in events[policy]:
                calendar.append(
                    dict(
                        leg=index,
                        policy=policy,
                        bucket=e["slot"],
                        bucket_start_ns=w + e["slot"] * trial.INTERVAL,
                        bucket_end_ns=w + (e["slot"] + 1) * trial.INTERVAL,
                        **e,
                    )
                )
        for slot in range(trial.LIMITS["slots"]):
            buckets.append(
                dict(
                    leg=index,
                    bucket=slot,
                    bucket_start_ns=w + slot * trial.INTERVAL,
                    bucket_end_ns=w + (slot + 1) * trial.INTERVAL,
                    identical_timestamps=False,
                    policies={
                        p: {
                            k: events[p][slot].get(k)
                            for k in (
                                "scheduled_ns",
                                "status",
                                "selected_feature_event_id",
                                "action",
                            )
                        }
                        for p in trial.POLICIES
                    },
                )
            )
        for row in leg["calibration"]["selected"]:
            calibration.append(
                dict(
                    leg=index,
                    cutoff_ns=leg["calibration"]["cutoff_ns"],
                    frozen_at_ns=leg["schedule"]["frozen_at_ns"],
                    **row,
                )
            )
    base = Path(__file__).resolve().parents[2]
    result.update(
        evidence_kind="fresh_fixed_budget_causal_schedule_engineering_trial",
        source_bindings_sha256=BINDINGS_SHA256,
        development_result_sha256=trial.PLAN["development_result_sha256"],
        publication_methods={
            str(p.relative_to(base)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), BINDINGS)
        },
        decision="Retain unshifted immediate polling as the existing research reference and preserve the calibrated/fixed-shift calendars as measured experimental policies. Coverage alone is not production, host, forecast or economic qualification. No production policy is selected.",
    )
    text = [
        "# Causal phase calibration under immediate polling",
        "",
        "**Fresh same-stream controls; unchanged immediate worker and timing limits; no orders.**",
        "",
        "## Question and design",
        "",
        "Does choosing the polling phase from earlier admitted receipt times improve READY coverage, without waiting at a decision or relaxing a gate? Earlier fixed-limit diagnosis identified source/calendar phase mismatch, and reducing awaiting from 4 ms to 2 ms added no pooled READY over immediate polling. This is a new scheduling experiment; old findings are unchanged.",
        "",
        "The plan and runtime source hashes preceded six fresh legs. Every leg retains a fixed two-second warm-up followed by a ten-second evaluation window and 200 polls per policy. The last sixteen admitted APPLIED receipt phases before the warm-up cutoff determine a circular L1 medoid (numeric tie-break); fixed 10 ms processing headroom gives a target phase. A minimum of eight updates is required. Missing calibration fails visibly rather than substituting a guessed phase. No evaluation prices, statuses or future messages enter calibration.",
        "",
        "Before evaluation, the phase is frozen. A 250 ms startup lead and six predefined baseline dithers admit the buffered warm-up stream to three independent copies of the unchanged fast immediate worker. Controls are the unshifted calendar and a fixed +25 ms shift. All launch-order permutations and rotating dispatch are retained. All use the original 50 ms cadence, +5 ms actual start/finish deadline and 20 ms receipt-age limit.",
        "",
        "**Fairness unit: a shared 50 ms bucket, not an identical timestamp.** Each policy polls once inside each of the same 200 buckets, with the same input stream, features and elapsed observation window. Phase is the intentional treatment. These are not identical-time economic opportunities and bucket pair cells are not paired trading returns. No historical slot is shifted or relabeled. Actual source receipt, completion and selection times remain authoritative.",
        "",
        "## All fresh results",
        "",
        "| Leg | First launched | Unshifted READY / missed | Fixed +25 ms READY / missed | Calibrated READY / missed |",
        "|---|---|---:|---:|---:|",
    ]
    for leg in result["legs"]:
        cells = [
            f"{leg['status_counts'][p].get('READY', 0)} / {leg['status_counts'][p].get('MISSED_SLOT', 0)}"
            for p in trial.POLICIES
        ]
        text.append(
            f"| {leg['leg']} | {trial.PLAN['launch_orders'][leg['leg']][0]} | "
            + " | ".join(cells)
            + " |"
        )
    text += [
        "",
        "| Status over 1,200 buckets | Unshifted | Fixed +25 ms | Calibrated |",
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
        f"All {result['matched_computed_frames']} shared computed states have {result['exact_feature_matches']} exact feature matches. The complete 3,600-decision budget, all stale/missing/missed slots and every launch order remain. All decisions submit NO_ORDER. Bucket cross-tabs, actual timestamps and selected event identities are retained in result.json and bucket-comparisons.jsonl.",
        "",
        f"Predefined descriptive coverage screen passed: **{result['descriptive_coverage_screen']}**. It requires calibrated pooled READY to exceed both controls and a gain over unshifted in at least four of six legs, with complete runs and exact shared feature states. Misses are reported separately: this screen assigns no utility trade-off or production permission.",
        "",
        "## Frozen calibration",
        "",
        "| Leg | Admitted warm-up updates | Selected | Unshifted offset (ms) | Fixed offset (ms) | Calibrated offset (ms) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for leg in result["legs"]:
        if "calibration" in leg:
            c, s = leg["calibration"], leg["schedule"]
            text.append(
                f"| {leg['leg']} | {c['admitted_updates']} | {len(c['selected'])} | "
                + " | ".join(f"{s['offsets_ns'][p] / 1000000:.6f}" for p in trial.POLICIES)
                + " |"
            )
    text += [
        "",
        "Admission replay uses native validation only to identify APPLIED warm-up messages. It does not compute counterfactual earlier feature availability. The exact received phases and strict cutoff are retained in calibration-updates.jsonl. Runtime feature completion in all three real workers is independently measured and replayed against the original raw frames. The warm-up stream is buffered before fanout equally for all workers; all-packet latency summaries include that intentional buffer. Evaluation-receipt latency summaries are separate.",
        "",
        "## Limits and decision",
        "",
        "These six short runs share host CPU/OS/IPC and uncontrolled source jitter. Calibration is causal and chronological, but the design does not identify isolated-production causality or statistical significance. At native 100 ms publication cadence, a 50 ms polling grid need not have a fresh update in every bucket. The calibrated phase is a forecast of receipt timing, not a freshness guarantee. Late or stale actual decisions still fail unchanged gates.",
        "",
        "The warm-up, startup lead and calendar origins differ from prior studies; historical READY rates are not a causal before/after comparison. All contemporaneous controls and per-leg results remain, including unfavorable legs. No result-driven retries, headroom sweeps, post-evaluation rephasing or discarded slots are permitted. Input bindings were created after inspection; the plan and runtime method hashes were saved before capture.",
        "",
        "NTP availability: "
        + str(sum(leg["clock_diagnostics"]["ntp_available_samples"] for leg in result["legs"]))
        + "/"
        + str(sum(leg["clock_diagnostics"]["samples"] for leg in result["legs"]))
        + ". No UTC, always-on host, cross-venue delivery, financial holdout, forecast utility, maker fills or economic edge is qualified.",
        "",
        result["decision"],
        "",
    ]

    def encode(rows):
        return b"".join(trial.native.encoded(row) + b"\n" for row in rows)

    return {
        "result.json": trial.shadow.source.encoded(result),
        "README.md": "\n".join(text).encode(),
        "calendar.jsonl": encode(calendar),
        "bucket-comparisons.jsonl": encode(buckets),
        "calibration-updates.jsonl": encode(calibration),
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
            "calendar.jsonl",
            "bucket-comparisons.jsonl",
            "calibration-updates.jsonl",
            "checksums.json",
        }
    )
    paths = list(out.rglob("*"))
    trial.check(len(paths) <= 170 and all(not p.is_symlink() for p in paths))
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
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ArithmeticError, StopIteration):
        print(
            "BLOCKED_PHASE_POLLING_REPORT: original inputs, causal calibration, calendars or fixed gates did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

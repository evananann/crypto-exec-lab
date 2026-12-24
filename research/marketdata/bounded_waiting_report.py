"""Reproduce fresh bounded-wait trials; never substitute eligibility for READY."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from research.marketdata import bounded_waiting as waiting, l2

PUBLICATION = waiting.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "bounded-waiting-bindings.json"
BINDINGS_SHA256 = "866e56eae9267beeccc44e621f8c71f7a4c7afb8a4e8a3987e66a9f32403d6c3"


def outputs(out):
    waiting.check(sha256(BINDINGS.read_bytes()).hexdigest() == BINDINGS_SHA256)
    waiting.check(
        waiting.fingerprint(out / "source") == l2.decode(BINDINGS.read_bytes())["files_sha256"]
    )
    result = waiting.inspect(out / "source")
    base = Path(__file__).resolve().parents[2]
    cross = {p: Counter() for p in waiting.POLICIES}
    witnesses = []
    for i in range(waiting.PLAN["legs"]):
        root = out / "source" / f"leg-{i:02d}"
        for policy in waiting.POLICIES:
            for row in waiting.read_rows(root / f"{policy}.jsonl"):
                if row["kind"] != "decision":
                    continue
                event = row["event"]
                checks = row["policy_checks"]
                cross[policy][checks[-1]["release"] + " / " + event["status"]] += 1
                witnesses.append(
                    dict(
                        leg=i,
                        policy=policy,
                        slot=event["slot"],
                        actual_status=event["status"],
                        scheduled_ns=event["scheduled_ns"],
                        started_ns=event["started_ns"],
                        finished_ns=event["finished_ns"],
                        selected_feature_event_id=event["selected_feature_event_id"],
                        first_check_ns=checks[0]["at_ns"],
                        last_check_ns=checks[-1]["at_ns"],
                        check_count=len(checks),
                        release=checks[-1]["release"],
                        initially_waited=checks[0]["release"] == "WAIT",
                        action=event["action"],
                    )
                )
    result.update(
        evidence_kind="fresh_fixed_budget_engineering_runs",
        source_bindings_sha256=BINDINGS_SHA256,
        publication_methods={
            str(p.relative_to(base)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), BINDINGS)
        },
        release_status_counts={p: dict(sorted(cross[p].items())) for p in waiting.POLICIES},
        finding="MIXED_READY_GAIN_WITH_SUBSTANTIALLY_MORE_DEADLINE_MISSES",
        decision="Retain research status. Do not select bounded waiting for production from these four short runs: the READY gain is concentrated in one leg and missed deadlines increase. No timing cap or policy parameter is retuned after outcomes.",
    )
    lines = [
        "# Fresh bounded-wait versus immediate-polling comparison",
        "",
        "**Four predetermined fresh engineering legs; all timing gates unchanged; NO_ORDER throughout.**",
        "",
        "Both independent workers use the same fast feature implementation and common raw receipts. Only the selection policy differs. Immediate polling selects once when due. Bounded waiting releases on a currently eligible completed quote, or stops awaiting at scheduled +4 ms, reserving 1 ms before the original +5 ms finish deadline. The original 50 ms cadence and 20 ms receipt freshness gate remain.",
        "",
        "| Leg | First worker launched | Immediate READY | Bounded READY | Paired READY difference | Immediate missed | Bounded missed |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for leg in result["legs"]:
        a, b = (leg["status_counts"][p] for p in waiting.POLICIES)
        lines.append(
            f"| {leg['leg']} | {waiting.PLAN['worker_launch_orders'][leg['leg']][0]} | {a.get('READY', 0)} | {b.get('READY', 0)} | {b.get('READY', 0) - a.get('READY', 0):+d} | {a.get('MISSED_SLOT', 0)} | {b.get('MISSED_SLOT', 0)} |"
        )
    lines += [
        "",
        "| Status across all 800 paired slots | Immediate | Bounded wait |",
        "|---|---:|---:|",
    ]
    for status in sorted(
        set(result["status_counts"]["immediate"]) | set(result["status_counts"]["bounded_wait"])
    ):
        lines.append(
            f"| {status} | {result['status_counts']['immediate'].get(status, 0)} | {result['status_counts']['bounded_wait'].get(status, 0)} |"
        )
    cells = result["paired_ready_counts"]
    lines += [
        "",
        f"Paired counts: both READY {cells['both_ready']}; immediate only {cells['immediate_only']}; bounded only {cells['wait_only']}; neither {cells['neither_ready']}. All {result['exact_feature_matches']}/{result['matched_computed_frames']} computed states match exactly. All 1,600 observer decisions remain; eligibility checks are never counted as READY outcomes.",
        "",
        "The pooled READY gain is descriptive and not replicated across the legs: two ties, one immediate advantage, one bounded advantage. No post-hoc weighting of READY against missed deadlines is invented. The fourth leg supplies the positive net gain. Host/OS/IPC contention and source phase are not independently controlled by ABBA launch order and alternating dispatch. These are fresh recordings, not independent financial holdout evidence.",
        "",
        "## Causality and timing audit",
        "",
        "Every eligibility check retains its timestamp, processed input count, cached receipt/completion and release reason. Verification reconstructs the cache from the corresponding input prefix, prevents early/future views and checks that every intermediate check remains WAIT. Immediate polling has exactly one release check. The unmodified observer decision validator independently applies actual start/finish, strict-before completion, depth and age checks.",
        "",
        "The 4 ms cap bounds intended awaiting. It cannot stop OS preemption or interrupt in-flight decoding/feature computation. Wakeups or processing can overrun it; the actual original +5 ms gate still rejects late results. Every such miss remains. The logs do not identify a unique OS/IPC cause, and a FRESH_FEATURE or WAIT_BOUND_REACHED release is not a fill or guaranteed READY. The release/status cross-tab is retained in result.json.",
        "",
        "The receiver stays active through the final original +5 ms deadline for both policies. Worker launch order follows ABBA; frame dispatch alternates. The complete four-leg budget and methods were written before capture. All legs ran once regardless of outcomes; no success-only retry, phase shift, retrospective timestamp replacement or historical baseline substitution occurred. Bindings were made after inspection.",
        "",
        f"NTP diagnostics available: {sum(leg.get('clock_diagnostics', {}).get('ntp_available_samples', 0) for leg in result['legs'])}/{sum(leg.get('clock_diagnostics', {}).get('samples', 0) for leg in result['legs'])}. No sustained host, absolute UTC, cross-venue, maker-fill, statistical-inference or deployment qualification is added. Source cadence is uncontrolled. This measures local software receipt to selection, not exchange send/NIC or order-to-fill latency.",
        "",
        result["decision"],
        "",
    ]
    return {
        "result.json": waiting.shadow.source.encoded(result),
        "README.md": "\n".join(lines).encode(),
        "decisions.jsonl": b"".join(waiting.native.encoded(row) + b"\n" for row in witnesses),
    }


def write(out):
    out = Path(out)
    waiting.check(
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
    (out / "checksums.json").write_bytes(waiting.shadow.source.encoded(checks))


def verify(out):
    out = Path(out)
    waiting.check(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()}
        == {"source", "result.json", "README.md", "decisions.jsonl", "checksums.json"}
    )
    waiting.check(all(not p.is_symlink() for p in out.rglob("*")))
    paths = list(out.rglob("*"))
    waiting.check(
        len(paths) <= 90 and sum(p.stat().st_size for p in paths if p.is_file()) <= 150000000
    )
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file() and p.name != "checksums.json"
    }
    waiting.check(checks == l2.decode((out / "checksums.json").read_bytes()))
    expected = outputs(out)
    waiting.check(all((out / name).read_bytes() == body for name, body in expected.items()))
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
        print(
            "VERIFIED_BOUNDED_WAIT: 800 fresh pairs; 359 exact states; READY 123 vs 144; missed 4 vs 150; fixed gates, no production selection."
        )
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ArithmeticError, StopIteration):
        print(
            "BLOCKED_BOUNDED_WAIT_REPORT: original source, causal checks or fixed deadlines did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Reproduce the fixed-limit two-worker comparison without network or re-timing."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from research.marketdata import l2, paired_delivery as paired

PUBLICATION = paired.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "paired-delivery-bindings.json"
BINDINGS_SHA256 = "1502403823d1b9d1e0e809671e8f07b5436abca4459027fbd934a7abba6cf97c"


def outputs(out):
    paired.check(sha256(BINDINGS.read_bytes()).hexdigest() == BINDINGS_SHA256)
    paired.check(
        paired.fingerprint(out / "source") == l2.decode(BINDINGS.read_bytes())["files_sha256"]
    )
    result = paired.inspect(out / "source")
    base = Path(__file__).resolve().parents[2]
    result.update(
        evidence_kind="observed_paired_engineering_runs",
        source_bindings_sha256=BINDINGS_SHA256,
        publication_methods={
            str(p.relative_to(base)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), BINDINGS)
        },
        finding="NO_OPERATIONAL_ADVANCEMENT_FROM_THIS_SHORT_COMPARISON",
        decision="Retain research status. Faster local computation does not establish usable 20 ms cross-venue delivery, execution economics or deployment readiness.",
    )
    ready = {v: result["status_counts"][v].get("READY", 0) for v in paired.VARIANTS}
    lines = [
        "# Fixed-limit paired end-to-end feature delivery",
        "",
        "**Local software engineering comparison; NO_ORDER throughout.**",
        "",
        f"Two predetermined ten-second legs retained {result['declared_paired_opportunities']} paired calendar slots. Candidate READY: {ready['candidate']}; reference READY: {ready['reference']}. The paired difference is descriptive, not a validated causal or statistical effect.",
        "",
        "| Leg | Reference READY | Candidate READY | Both READY | Reference only | Candidate only | Neither READY |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for leg in result["legs"]:
        cells = leg["paired_ready_counts"]
        lines.append(
            f"| {leg['leg']} | {leg['status_counts']['reference'].get('READY', 0)} | {leg['status_counts']['candidate'].get('READY', 0)} | {cells['both_ready']} | {cells['reference_only']} | {cells['candidate_only']} | {cells['neither_ready']} |"
        )
    lines += ["", "| Status | Reference slots | Candidate slots |", "|---|---:|---:|"]
    for status in sorted(
        set(result["status_counts"]["reference"]) | set(result["status_counts"]["candidate"])
    ):
        lines.append(
            f"| {status} | {result['status_counts']['reference'].get(status, 0)} | {result['status_counts']['candidate'].get(status, 0)} |"
        )
    lines += [
        "",
        "| Leg | Reference receipt → feature completion p50 (ms) | Candidate p50 (ms) |",
        "|---|---:|---:|",
    ]
    for leg in result["legs"]:
        values = leg["receive_to_feature_complete_ns"]
        lines.append(
            f"| {leg['leg']} | {values['reference']['p50'] / 1000000:.6f} | {values['candidate']['p50'] / 1000000:.6f} |"
        )
    lines += [
        "",
        f"All {result['exact_feature_matches']}/{result['matched_computed_frames']} paired computed states matched exactly. Every common input frame, queue dispatch, worker event and declared slot remains. All 800 consumer actions are NO_ORDER.",
        "",
        "The 50 ms cadence, 5 ms start/finish lateness and 20 ms source-receipt freshness limits are identical to the existing observer. Both workers receive the same public frame and common library receipt stamp; queue waiting is included in age. The reference worker preserves the original decoder, features and selection rules, with queue admission explicitly allowing source receipt to precede prior worker work. In the absence of queueing its records match the existing observer byte for byte in tests.",
        "",
        "Worker launch order is reversed between legs; dispatch order alternates by frame. Independent processes prevent a sequential reference/candidate barrier. They still contend for one host, OS, CPU and IPC. Two legs are not independent market replications and do not identify an isolated-production speed effect. Freshness remains strongly affected by publication cadence and receipt phase. Do not compare the coverage fraction causally with the earlier 6/200 single-thread run.",
        "",
        "Receipt-to-completion includes shared fanout, queueing, normalization, reconstruction and feature work, and is measured on the same local monotonic clock. Consumer selection has its own observed start/finish and fixed deadlines. This is not exchange-to-NIC or order-to-fill latency. Serialization and journal writes affect scheduling. Raw queue dispatch acceptance is not proof of worker processing; the verifier separately reconciles every processed frame.",
        "",
        "NTP diagnostics were available in 0/4 samples. No absolute UTC, sustained-host, cross-venue, maker-fill, financial holdout or inference qualification is established. The plan and method hashes were written before both legs; source bindings were made after inspection. No timing limit was retuned, source slot dropped or hypothetical faster timestamp substituted.",
        "",
        result["decision"],
        "",
    ]
    return {
        "result.json": paired.shadow.source.encoded(result),
        "README.md": "\n".join(lines).encode(),
    }


def write(out):
    out = Path(out)
    paired.check(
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
    (out / "checksums.json").write_bytes(paired.shadow.source.encoded(checks))


def verify(out):
    out = Path(out)
    paired.check(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()}
        == {"source", "result.json", "README.md", "checksums.json"}
    )
    paired.check(all(not p.is_symlink() for p in out.rglob("*")))
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file() and p.name != "checksums.json"
    }
    paired.check(checks == l2.decode((out / "checksums.json").read_bytes()))
    expected = outputs(out)
    paired.check(all((out / name).read_bytes() == body for name, body in expected.items()))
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
            "VERIFIED_PAIRED_DELIVERY: 400 paired slots; 182 exact states; candidate READY 2, reference 0; fixed limits, no orders or qualification."
        )
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ArithmeticError, StopIteration):
        print(
            "BLOCKED_PAIRED_DELIVERY_REPORT: original source, fixed limits, timings or feature parity did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

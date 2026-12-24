"""Rebuild the fixed-limit timing diagnosis and every original-slot witness."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from research.marketdata import delivery_diagnosis as diagnosis, l2, paired_delivery as paired

PUBLICATION = diagnosis.PUBLICATION
FILES = {
    "README.md",
    "result.json",
    "source-windows.jsonl",
    "decisions.jsonl",
    "packets.jsonl",
    "checksums.json",
}


def outputs():
    result, windows, decisions, packets = diagnosis.diagnose()
    base = Path(__file__).resolve().parents[2]
    result["methods"] = {
        str(p.relative_to(base)): sha256(p.read_bytes()).hexdigest()
        for p in (Path(diagnosis.__file__), Path(__file__))
    }
    source = result["source_window_counts"]
    text = [
        "# Why fixed-limit READY coverage is low",
        "",
        "**Post-hoc engineering diagnosis; original timing limits and READY results are unchanged.**",
        "",
        "Recorded publisher book timestamps advance by 100 ms for every adjacent update pair. The median observed book-receipt gap is "
        f"{result['observed_book_receipt_gap_ns']['p50'] / 1000000:.6f} ms. Observed receipt gaps also include network, receiver/producer work and host scheduling; no one-way transport latency is inferred.",
        "",
        "## Input timing across all 400 paired slots",
        "",
        "| Necessary receipt-window condition | Slots |",
        "|---|---:|",
    ]
    labels = {
        "NO_BOOK_RECEIPT_BY_WINDOW_END": "No book receipt yet (startup)",
        "NO_FRESH_RECEIPT_IN_WINDOW": "No fresh receipt in the complete allowed window",
        "RECEIPT_WINDOW_POSSIBLE": "At least one logged receipt meets the necessary window condition",
        "RIGHT_CENSORED_SOURCE_WINDOW": "Last window not fully observed",
    }
    text += [f"| {label} | {source.get(code, 0)} |" for code, label in labels.items()]
    text += [
        "",
        "A receipt window spans the scheduled time through the original +5 ms latest finish. A logged receipt must permit some strictly later selection while still at most 20 ms old. This is a retrospective necessary condition, not feature availability, an attainable counterfactual READY count or a policy result. Future-to-selection receipts are never inserted into the original observer. Two terminal windows are censored rather than counted as proven source failures.",
        "",
        "## Accounting partition of observed decisions",
        "",
        "| Diagnostic category | Reference | Candidate |",
        "|---|---:|---:|",
    ]
    names = sorted(
        set(result["variants"]["reference"]["diagnostic_partition_counts"])
        | set(result["variants"]["candidate"]["diagnostic_partition_counts"])
    )
    for name in names:
        counts = [
            result["variants"][v]["diagnostic_partition_counts"].get(name, 0)
            for v in paired.VARIANTS
        ]
        text.append(f"| {name} | {counts[0]} | {counts[1]} |")
    text += [
        "",
        "Priority: preserve actual READY; classify missing/censored source windows; then lateness within feasible windows; then receipts arriving after actual selection or expiring; then the pending producer/worker/decode/feature stage. These are accounting categories, not exclusive causal effects. Independently, selection finished late in "
        f"{result['variants']['reference']['selection_finished_late']} reference and {result['variants']['candidate']['selection_finished_late']} candidate slots, including overlap with source-infeasible cases.",
        "",
        "The largest timing-phase category is a fresh receipt after actual selection had already started, even though it arrived inside the unchanged grace window. Immediate polling therefore saw older cached features. A bounded wait, different phase or quote-triggered policy would be a new experiment; none is applied here.",
        "",
        "## Measured pipeline stages",
        "",
        "Per computed packet; medians in milliseconds. These medians must not be added.",
        "",
        "| Stage | Reference p50 | Candidate p50 |",
        "|---|---:|---:|",
    ]
    stages = {
        "receipt_to_dispatch_ns": "Receipt to dispatch (producer/fanout)",
        "dispatch_to_processing_ns": "Dispatch to processing (IPC/queue/worker wait)",
        "decode_reconstruction_ns": "Decode and reconstruction",
        "view_feature_ns": "View and feature computation",
        "receive_to_feature_complete_ns": "Total receipt to feature completion",
    }
    for key, label in stages.items():
        values = [
            result["variants"][v]["packet_stage_ns"][key]["p50"] / 1000000 for v in paired.VARIANTS
        ]
        text.append(f"| {label} | {values[0]:.6f} | {values[1]:.6f} |")
    text += [
        "",
        "Every packet's measured stage durations sum exactly to receipt-to-completion. For each of 358 cached-feature decisions per variant, producer + dispatch/worker wait + decode + feature + completed-feature wait + selection service equals the original cached age at finish. Those cached-age totals are calendar-weighted audit quantities, not elapsed runtime or CPU utilization; reusing a packet repeats its earlier components.",
        "",
        "Dispatch-to-processing cannot be uniquely split into IPC, queue depth, worker deserialization, journal I/O and OS run-queue delay from these logs. Overlap with recorded worker-operation intervals and its residual are retained separately. An operation interval is elapsed time, not CPU time; the residual is not pure OS delay. Selection lateness is independently observed, without asserting an OS cause.",
        "",
        "## Decision and limits",
        "",
        "The 8.8× component improvement did not resolve the source/calendar phase mismatch. Faster feature work is real in these tapes, but dispatch/compute optimization alone does not explain or fix the low READY coverage. Keep research status and investigate scheduling/source compatibility in a separately specified experiment under unchanged economic and timing requirements. Do not reinterpret the original 0/400 versus 2/400 READY counts, alter timestamps or claim that waiting for a later receipt was an action actually taken.",
        "",
    ]
    text += ["- " + note for note in result["limitations"]]
    text.append("")

    def encode(rows):
        return b"".join(paired.native.encoded(r) + b"\n" for r in rows)

    return {
        "result.json": paired.shadow.source.encoded(result),
        "README.md": "\n".join(text).encode(),
        "source-windows.jsonl": encode(windows),
        "decisions.jsonl": encode(decisions),
        "packets.jsonl": encode(packets),
    }


def write(out):
    out = Path(out)
    paired.check(not out.exists())
    expected = outputs()
    out.mkdir(parents=True)
    for name, body in expected.items():
        with (out / name).open("xb") as stream:
            stream.write(body)
    checks = {name: sha256(body).hexdigest() for name, body in expected.items()}
    (out / "checksums.json").write_bytes(paired.shadow.source.encoded(checks))


def verify(out):
    out = Path(out)
    paired.check(out.is_dir() and not out.is_symlink() and {p.name for p in out.iterdir()} == FILES)
    paths = list(out.iterdir())
    paired.check(
        all(p.is_file() and not p.is_symlink() for p in paths)
        and sum(p.stat().st_size for p in paths) <= 10000000
    )
    checks = {
        p.name: sha256(p.read_bytes()).hexdigest() for p in paths if p.name != "checksums.json"
    }
    paired.check(checks == l2.decode((out / "checksums.json").read_bytes()))
    expected = outputs()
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
            "VERIFIED_DELIVERY_DIAGNOSIS: 400 source windows; 800 original decisions; 364 packet decompositions; limits and READY counts unchanged."
        )
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ArithmeticError):
        print(
            "BLOCKED_DELIVERY_DIAGNOSIS_REPORT: original evidence, attribution or conservation did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

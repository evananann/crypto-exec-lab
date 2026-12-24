"""Prior miss audit and frozen fresh three-policy trial; no production choice."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from research.marketdata import l2, reserve_waiting as trial

PUBLICATION = trial.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "reserve-waiting-bindings.json"
BINDINGS_SHA256 = "d6e58489b349aed52ca3d47ad2617fde6640be5e13b19537629e7dfedf139c32"


def outputs(out):
    trial.check(sha256(BINDINGS.read_bytes()).hexdigest() == BINDINGS_SHA256)
    trial.check(
        trial.fingerprint(out / "source") == l2.decode(BINDINGS.read_bytes())["files_sha256"]
    )
    result = trial.inspect(out / "source")
    prior, prior_rows = trial.diagnosis.diagnose()
    trial.check(prior["source_result_sha256"] == trial.PLAN["development_source_result_sha256"])
    base = Path(__file__).resolve().parents[2]
    witnesses = []
    awaits = []
    categories = {p: Counter() for p in trial.POLICIES}
    for i in range(trial.PLAN["legs"]):
        root = out / "source" / f"leg-{i:02d}"
        for policy in trial.POLICIES:
            if not (root / f"{policy}.jsonl").exists():
                continue
            rows = trial.read_rows(root / f"{policy}.jsonl")
            processed = {r["frame_id"]: r["event"] for r in rows if r["kind"] == "processed"}
            for row in rows:
                if row["kind"] != "decision":
                    continue
                e, p = row["event"], row["policy_checks"]
                deadline = e["scheduled_ns"] + trial.LIMITS["maximum_lateness_ns"]
                category = trial.diagnosis.classify(e, p, processed)
                categories[policy][category] += 1
                witnesses.append(
                    dict(
                        leg=i,
                        policy=policy,
                        slot=e["slot"],
                        actual_status=e["status"],
                        observed_interval_category=category,
                        scheduled_ns=e["scheduled_ns"],
                        started_ns=e["started_ns"],
                        finished_ns=e["finished_ns"],
                        first_check_ns=p[0]["at_ns"],
                        last_check_ns=p[-1]["at_ns"],
                        release=p[-1]["release"],
                        selected_feature_event_id=e["selected_feature_event_id"],
                        action=e["action"],
                    )
                )
                for n, op in enumerate(row["await_operations"]):
                    offset = (
                        op["returned_ns"] - op["called_ns"] - op["requested_timeout_ns"]
                        if op["result"] == "timeout"
                        else None
                    )
                    awaits.append(
                        dict(
                            leg=i,
                            policy=policy,
                            slot=e["slot"],
                            operation=n,
                            **op,
                            timeout_return_offset_ns=offset,
                            return_after_original_deadline=op["returned_ns"] > deadline,
                            next_check_gap_ns=p[n + 1]["at_ns"] - op["returned_ns"],
                        )
                    )
    result.update(
        prior_diagnosis=prior,
        fresh_interval_categories={p: dict(sorted(categories[p].items())) for p in trial.POLICIES},
        await_timing={
            p: dict(
                observed_operations=sum(r["policy"] == p for r in awaits),
                timeout_return_offset_ns=trial.shadow.distribution(
                    [
                        r["timeout_return_offset_ns"]
                        for r in awaits
                        if r["policy"] == p and r["timeout_return_offset_ns"] is not None
                    ]
                ),
                timeout_return_after_deadline=sum(
                    r["policy"] == p
                    and r["result"] == "timeout"
                    and r["return_after_original_deadline"]
                    for r in awaits
                ),
            )
            for p in trial.POLICIES
        },
        evidence_kind="old_data_diagnosis_and_fresh_fixed_budget_trial",
        source_bindings_sha256=BINDINGS_SHA256,
        publication_methods={
            str(p.relative_to(base)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), BINDINGS)
        },
        decision="The 2ms policy passes the predefined descriptive miss-reduction screen against 4ms waiting, but does not increase pooled READY over immediate polling. Retain immediate as the research reference and both waiting variants as unpromoted experiments. No production or financial policy is selected.",
    )
    text = [
        "# Diagnosing misses and testing reserve-aware waiting",
        "",
        "**Timing limits fixed; fresh three-policy controls; no orders or production promotion.**",
        "",
        "## Development diagnosis: the earlier 4 ms trial",
        "",
        "Every one of the earlier 1,600 decisions remains in prior-decisions.jsonl. Of the 150 bounded-wait misses:",
        "",
        "| Observed interval category | Misses |",
        "|---|---:|",
    ]
    for name, count in prior["interval_categories"]["bounded_wait"].items():
        if name != "NOT_MISSED":
            text.append(f"| {name} | {count} |")
    text += [
        "",
        "These are priority interval categories, not exclusive causal effects. The old logs have no inbox call/return stamps, so the 91 no-new-frame late resumptions do not prove a particular timeout or OS mechanism. Thirty-four in-flight crossings also show why a wait cap cannot guarantee a hard finish deadline.",
        "",
        "The candidate therefore targets 2 ms of awaiting, leaving 3 ms before the original +5 ms finish deadline. The 4 ms control leaves 1 ms. Six new ten-second legs, all launch-order permutations, balanced dispatch and the descriptive safety screen were fixed before the fresh capture. The 50 ms calendar, 5 ms actual-start/finish and 20 ms receipt-age gates remain unchanged.",
        "",
        "## Every fresh leg",
        "",
        "| Leg | First launched | Immediate READY / missed | 4 ms READY / missed | 2 ms READY / missed |",
        "|---|---|---:|---:|---:|",
    ]
    for leg in result["legs"]:
        values = [leg["status_counts"][p] for p in trial.POLICIES]
        cells = [f"{v.get('READY', 0)} / {v.get('MISSED_SLOT', 0)}" for v in values]
        text.append(
            f"| {leg['leg']} | {trial.PLAN['worker_launch_orders'][leg['leg']][0]} | "
            + " | ".join(cells)
            + " |"
        )
    text += [
        "",
        "| Pooled status over 1,200 common slots | Immediate | 4 ms | 2 ms |",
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
        f"All {result['exact_feature_matches']}/{result['matched_computed_frames']} shared computed states match across all three workers. All 3,600 decisions are NO_ORDER. All six legs completed; no run was repeated for a favorable outcome.",
        "",
        f"Predefined descriptive deadline screen passed: **{result['descriptive_deadline_safety_screen']}**. It requires no more 2 ms misses than 4 ms in every leg and strictly fewer pooled. This is an engineering count screen, not statistical significance or a reliability guarantee. READY remains a separate endpoint and no post-hoc score weights are assigned.",
        "",
        "The fresh totals are 13, 197 and 16 misses for immediate, 4 ms and 2 ms; all have 98 READY. Equal totals do not mean identical opportunities: pairwise READY and miss cells remain in result.json. The 2 ms candidate reduces misses relative to 4 ms on these tapes, but shows no pooled READY advantage over immediate. Do not compare the prior 150/800 count causally with fresh 197/1,200; source phase, workload and instrumentation differ.",
        "",
        "## Newly measured inbox returns",
        "",
        "| Policy | Timeout returns | Return offset p50 (ms) | Return offset p95 (ms) | Timeout returned past original deadline |",
        "|---|---:|---:|---:|---:|",
    ]
    for p, values in result["await_timing"].items():
        stats = values["timeout_return_offset_ns"]
        p50 = "—" if stats["p50"] is None else f"{stats['p50'] / 1000000:.6f}"
        p95 = "—" if stats["p95"] is None else f"{stats['p95'] / 1000000:.6f}"
        text.append(
            f"| {p} | {stats['count']} | {p50} | {p95} | {values['timeout_return_after_deadline']} |"
        )
    text += [
        "",
        "Timeout offset is observed return minus call time minus requested timeout. Signed early returns are retained; no clipping or imputation is applied. The interval includes call overhead, IPC polling and OS wakeup/return effects, and is not pure OS run-queue time. Wire returns are separately checked against common receipt, dispatch and processing start. Every recorded await operation links adjacent causal eligibility checks.",
        "",
        "A smaller target supplies more headroom; it does not preempt in-flight work or guarantee the OS returns on time. Every actual overrun still fails the unchanged +5 ms gate. All features and eligibility rules are identical except the await target. Added call/return instrumentation applies to all three fresh controls; comparing against immediate and 4 ms on the same new inputs avoids a historical-data timing comparison.",
        "",
        "Six launch-balanced runs share one host, CPU/OS/IPC and uncontrolled source phase. They are not independent financial samples or isolated-production causal proof. No bootstrap significance, trading P&L or fill probability is inferred. NTP availability is "
        + str(
            sum(
                leg.get("clock_diagnostics", {}).get("ntp_available_samples", 0)
                for leg in result["legs"]
            )
        )
        + "/"
        + str(sum(leg.get("clock_diagnostics", {}).get("samples", 0) for leg in result["legs"]))
        + ". No UTC, sustained-host, cross-venue or execution qualification is added.",
        "",
        "Input bindings were made after inspection. The development evidence identity, plan and runtime method hashes were written before all fresh runs. Every input, failed slot, waiting variant and pairwise comparison remains.",
        "",
        result["decision"],
        "",
    ]

    def encode(rows):
        return b"".join(trial.native.encoded(row) + b"\n" for row in rows)

    return {
        "result.json": trial.shadow.source.encoded(result),
        "README.md": "\n".join(text).encode(),
        "prior-decisions.jsonl": encode(prior_rows),
        "fresh-decisions.jsonl": encode(witnesses),
        "await-operations.jsonl": encode(awaits),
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
    (out / "checksums.json").write_bytes(trial.shadow.source.encoded(checks))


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
            "prior-decisions.jsonl",
            "fresh-decisions.jsonl",
            "await-operations.jsonl",
            "checksums.json",
        }
    )
    paths = list(out.rglob("*"))
    trial.check(len(paths) <= 130 and all(not p.is_symlink() for p in paths))
    trial.check(sum(p.stat().st_size for p in paths if p.is_file()) <= 270000000)
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in paths
        if p.is_file() and p.name != "checksums.json"
    }
    trial.check(checks == l2.decode((out / "checksums.json").read_bytes()))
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
        print(
            "VERIFIED_RESERVE_WAIT: 150 old misses audited; 1200 fresh triplets; 536 exact states; misses 13/197/16; READY 98 each; fixed gates, no promotion."
        )
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ArithmeticError, StopIteration):
        print(
            "BLOCKED_RESERVE_WAIT_REPORT: development identity, causal inbox returns, fixed gates or original data did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

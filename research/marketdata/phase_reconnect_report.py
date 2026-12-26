"""Source-bound fresh-session and planned-reconnect phase experiment."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import zlib

from research.marketdata import phase_reconnect as trial, phase_reconnect_audit as audit

PUBLICATION = trial.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "phase-reconnect-bindings.json"
BINDINGS_SHA256 = "8512885516f3648fc561819697ba95f1a167a31df97a7111685bbabca653216d"
MARKER = "VERIFIED_PHASE_RECONNECT: 6 fresh sessions; 6 planned cutovers; 7200 buckets; 21600 decisions; gaps retained; fixed 50/5/20ms and 30s metadata gates; no rephasing or promotion."


def outputs(out):
    trial.check(sha256(BINDINGS.read_bytes()).hexdigest() == BINDINGS_SHA256)
    bindings = trial.l2.decode(BINDINGS.read_bytes())
    trial.check(trial.fingerprint(out / "source") == bindings["files_sha256"])
    prior = trial.base.PUBLICATION / "result.json"
    trial.check(sha256(prior.read_bytes()).hexdigest() == trial.PLAN["development_result_sha256"])
    result = audit.inspect(out / "source")
    admissions, segments, reconnects, recovery = [], [], [], []
    for leg in result["legs"]:
        index = leg["leg"]
        admissions.extend(dict(leg=index, **row) for row in leg["admission"])
        for i, counts in enumerate(leg["segment_counts"]):
            segments.append(
                dict(
                    leg=index,
                    segment=i,
                    start_seconds=i * 10,
                    end_seconds=(i + 1) * 10,
                    status_counts=counts,
                )
            )
        for life in leg["lifecycle"]:
            reconnects.append(dict(leg=index, **life))
        for policy, entry in leg["recovery"].items():
            recovery.append(
                dict(
                    leg=index,
                    policy=policy,
                    first_snapshot_feature_age_ns=entry["completed_ns"] - entry["received_ns"],
                    first_snapshot_feature_within_age_gate=entry["completed_ns"]
                    - entry["received_ns"]
                    <= trial.LIMITS["maximum_feature_age_ns"],
                    **entry,
                )
            )
    base = Path(__file__).resolve().parents[2]
    result.update(
        evidence_kind="fresh_sessions_with_preannounced_planned_reconnects",
        source_bindings_sha256=BINDINGS_SHA256,
        development_result_sha256=trial.PLAN["development_result_sha256"],
        publication_methods={
            str(p.relative_to(base)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), BINDINGS)
        },
        clock_samples=sum(leg["clock_diagnostics"]["samples"] for leg in result["legs"]),
        periodic_clock_samples=sum(
            leg["clock_diagnostics"].get("periodic_samples", 0) for leg in result["legs"]
        ),
        capture_cli=bindings["capture_cli"],
        calibrated_post_losing_sessions=[
            leg["leg"]
            for leg in result["legs"]
            if leg["half_counts"]["calibrated"]["post"].get("READY", 0)
            < leg["half_counts"]["unshifted"]["post"].get("READY", 0)
        ],
        calibrated_post_minus_pre_ready=result["half_counts"]["post"]["calibrated"].get("READY", 0)
        - result["half_counts"]["pre"]["calibrated"].get("READY", 0),
        snapshot_features_past_age_limit=sum(
            not row["first_snapshot_feature_within_age_gate"] for row in recovery
        ),
        decision=(
            "The predeclared post-reconnect descriptive screen passes on these sessions. This supports further engineering testing of the frozen phase, with all gap slots retained. It does not qualify unannounced outage handling, isolated reconnect causality, a production policy or financial value."
            if result["descriptive_post_reconnect_screen"]
            else "The predeclared post-reconnect descriptive screen fails. These sessions do not establish a portable frozen-phase advantage through reconnects. Retain all controls and failures; do not retune, automatically recalibrate or promote on these outcomes."
        ),
    )
    text = [
        "# Frozen phase across fresh sessions and planned reconnects",
        "",
        "**Six once-only fresh sessions; a scheduled cutover at +30 s; every slot retained.**",
        "",
        "## Question and fixed design",
        "",
        "Does warm-up-only phase calibration retain a relative coverage advantage in new sessions and after a controlled reconnect? Each session has two seconds of warm-up and sixty seconds of evaluation. The last sixteen admitted pre-cutoff receipt phases, circular medoid, fixed 10 ms headroom, minimum eight updates and startup lead remain unchanged. A session gets one initial calibration; the phase is never re-estimated during or after its reconnect.",
        "",
        "The unshifted, fixed +25 ms and calibrated policies run in three independent identical workers on one common input stream. All six launch-order permutations, frame/control dispatch rotation and baseline dithers remain. Each policy keeps all 1,200 decisions in the common minute. Phase is the intentional treatment: corresponding buckets have different actual scheduled timestamps, not identical-time economic opportunities.",
        "",
        "Cadence, actual-start/finish lateness and receipt-age gates stay **50 ms / 5 ms / 20 ms**. Metadata expires after **30 s**, with unchanged-term GET renewals every twenty seconds. The book/feature/decision calculations and renewal semantics are reused. The new cutover handling and instrumentation apply equally to all three policies. Historical study totals are not causal before/after effects.",
        "",
        "## Cutover and snapshot safety",
        "",
        "One cutover at evaluation +30 s is announced before the first decision. At the beginning of the first attempt at/after that time, each worker records invalidation of its old book/cache. The producer closes the initial socket once, opens one new public connection and subscribes once. All clocks and calendars continue; no outage bucket is deleted, clock paused or recovery warm-up excluded. Actual socket timestamps and all raw connection identities are preserved.",
        "",
        "This is a **preannounced planned intervention**, not a claim about detecting an unannounced outage. The invalidation intent may precede physical socket closure. Retired queued frames stay in the journal as DISCONNECTED_SKIP and keep their wire identities; they cannot resurrect the old book or overwrite a newer cache. A new connection must deliver an admitted full snapshot. Post-cutover READY cannot select an old-connection feature. Changed terms, invalid snapshots and failed reconnects fail closed; there is no outcome-driven retry.",
        "",
        "Attempt start is measured when the single-threaded eligibility attempt begins, before checking the announced boundary; the completion clock remains live and includes the checks/work. A reserved first clock observation avoids a boundary-check/start race without backdating feature completion or admitting a queued future frame. Synthetic and boundary-race tests verify this ordering.",
        "",
        "## Whole sessions",
        "",
        "| Session | Unshifted READY / missed | Fixed +25 ms READY / missed | Calibrated READY / missed |",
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
        "| Pooled status / 7,200 | Unshifted | Fixed +25 ms | Calibrated |",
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
        "## Pre/post comparison with all gap slots",
        "",
        "Each half has 3,600 slots per policy. Post means the full final thirty seconds, including every missing, stale and missed outage/recovery slot. No recovery-conditioned denominator replaces this table.",
        "",
        "| Half / policy | READY | NO_VALID_FEATURE | MISSED_SLOT | STALE_FEATURE | Other / unobserved |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    known = {"READY", "NO_VALID_FEATURE", "MISSED_SLOT", "STALE_FEATURE"}
    for half in ["pre", "post"]:
        for p in trial.POLICIES:
            counts = result["half_counts"][half][p]
            text.append(
                f"| {half} / {p} | "
                + " | ".join(
                    str(counts.get(k, 0))
                    for k in ["READY", "NO_VALID_FEATURE", "MISSED_SLOT", "STALE_FEATURE"]
                )
                + f" | {sum(v for k, v in counts.items() if k not in known)} |"
            )
    text += [
        "",
        "| Post-half / session (600 slots) | Unshifted READY | Fixed-shift READY | Calibrated READY |",
        "|---|---:|---:|---:|",
    ]
    for leg in result["legs"]:
        text.append(
            f"| {leg['leg']} | "
            + " | ".join(str(leg["half_counts"][p]["post"].get("READY", 0)) for p in trial.POLICIES)
            + " |"
        )
    text += [
        "",
        "| Seconds since evaluation | Unshifted READY | Fixed-shift READY | Calibrated READY |",
        "|---|---:|---:|---:|",
    ]
    for i, segment in enumerate(result["segments"]):
        text.append(
            f"| {i * 10}–{(i + 1) * 10} | "
            + " | ".join(str(segment[p].get("READY", 0)) for p in trial.POLICIES)
            + " |"
        )
    text += [
        "",
        f"Predefined descriptive whole-session screen: **{result['descriptive_session_screen']}**. Post-reconnect screen: **{result['descriptive_post_reconnect_screen']}**. Each requires complete sessions and conditional exact feature parity, pooled calibrated READY above both controls and gains over unshifted in at least four sessions, using the corresponding full-minute or complete post-half. These are count screens, not independence, significance, non-inferiority or stationarity tests. Misses remain a separate endpoint.",
        "",
        "## Actual recovery observations",
        "",
        "| Session | Planned cutover→subscription (ms) | →new snapshot receipt (ms) | →calibrated feature complete (ms) | →first calibrated post READY (ms) |",
        "|---|---:|---:|---:|---:|",
    ]

    def ms(value):
        return "—" if value is None else f"{value / 1000000:.6f}"

    for leg in result["legs"]:
        life = leg["lifecycle"][0] if leg["lifecycle"] else None
        c = leg["recovery"].get("calibrated", {})
        planned = None if life is None else life["scheduled_ns"]
        values = [
            None
            if life is None or life["subscription_sent_ns"] is None
            else life["subscription_sent_ns"] - planned,
            None
            if planned is None or leg.get("first_new_snapshot_received_ns") is None
            else leg["first_new_snapshot_received_ns"] - planned,
            c.get("cutover_to_complete_ns"),
            c.get("cutover_to_first_ready_ns"),
        ]
        text.append(f"| {leg['leg']} | " + " | ".join(ms(v) for v in values) + " |")
    text += [
        "",
        "These elapsed observations use local software clocks, not exchange one-way latency. Recovery diagnostics never remove a slot from the pre/post totals. A scheduled-before-snapshot count is only a calendar diagnostic; the original actual-start/finish/age rules decide READY.",
        "",
        f"Conditional feature comparison: {result['exact_feature_matches']}/{result['matched_computed_frames']} exact common computed values. There are {result['noncommon_computed_frames']} raw frames with a computation in only a subset of workers. admissions.jsonl exposes every raw frame's connection, receipt and per-worker admission/computation status, including retired skips and missing processing. Equality on common frames is not a claim that every worker admitted every frame.",
        "",
        f"All {result['observer_decisions']} planned decisions remain. Every action is NO_ORDER. All initial/renewed metadata, lifecycle records, worker cutovers, original wire payloads, snapshot recovery and native sequence continuity are replayed. Renewal GET attempts: {result['metadata_attempts']}; used: {result['metadata_used']}. Initial preflights are separate. Clock samples retained: {result['clock_samples']}, including {result['periodic_clock_samples']} periodic samples.",
        "",
        "## Conclusion and limits",
        "",
        f"Calibrated post-minus-pre READY is {result['calibrated_post_minus_pre_ready']:+d} per 3,600 opportunities per half. Calibrated loses to unshifted after reconnect in sessions {result['calibrated_post_losing_sessions']}. A passed pooled count screen therefore does not imply uniform session portability or absence of deterioration.",
        "",
        f"Of eighteen initial post-reconnect snapshot computations, {result['snapshot_features_past_age_limit']} complete after the original 20 ms receipt-age gate has already elapsed. Full snapshot admission is not the same as a timely usable feature. Actual first READY may rely on a later delta; no initial snapshot is backdated or given a fresh timestamp.",
        "",
        result["decision"],
        "",
        "Session and reconnect variability are descriptive within six sequential short same-host sessions. There is no simultaneous no-reconnect arm, so pre/post changes do not isolate a causal reconnect effect. The deliberate socket intervention and preannounced cache gate do not qualify arbitrary transport failures, persistent-host operation, UTC accuracy, cross-venue timing, forecast utility, fills or economic edge. Keep all controls and experimental status. No production policy is selected.",
        "",
        "NTP availability is "
        + str(sum(leg["clock_diagnostics"]["ntp_available_samples"] for leg in result["legs"]))
        + "/"
        + str(result["clock_samples"])
        + ". The runtime plan, code and replay source hashes preceded capture. Input bindings were created after inspection. No phase/threshold/schedule was retuned and no session repeated for an outcome.",
        "",
    ]

    def encode(rows):
        return b"".join(trial.native.encoded(row) + b"\n" for row in rows)

    return {
        "result.json": trial.shadow.source.encoded(result),
        "README.md": "\n".join(text).encode(),
        "segments.jsonl": encode(segments),
        "admissions.jsonl": encode(admissions),
        "reconnects.jsonl": encode(reconnects),
        "recovery.jsonl": encode(recovery),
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
            "admissions.jsonl",
            "reconnects.jsonl",
            "recovery.jsonl",
            "checksums.json",
        }
    )
    paths = list(out.rglob("*"))
    trial.check(len(paths) <= 200 and all(not p.is_symlink() for p in paths))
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
        zlib.error,
    ):
        print(
            "BLOCKED_PHASE_RECONNECT_REPORT: original sessions, cutovers, snapshot lineage or timing gates did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

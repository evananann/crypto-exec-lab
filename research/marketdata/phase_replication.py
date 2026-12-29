"""Once-only fresh-batch replication of the immutable causal phase experiment."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
import time
import zlib

from research.marketdata import phase_recalibration as trial, phase_recalibration_audit as audit

check, strict_equal = trial.check, trial.strict_equal
POLICIES = trial.POLICIES
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/phase_replication_v1"
PLAN = {
    "kind": "CAUSAL_PHASE_FRESH_BATCH_REPLICATION_V1",
    "batches": 3,
    "sessions_per_batch": 6,
    "sessions": 18,
    "policies": ["frozen", "recalibrated"],
    "session_ns": 60000000000,
    "slots_per_session": 1200,
    "post_slots_per_session": 600,
    "interval_ns": 50000000,
    "maximum_lateness_ns": 5000000,
    "maximum_feature_age_ns": 20000000,
    "metadata_age_limit_ns": 30000000000,
    "metadata_refresh_interval_ns": 20000000000,
    "reconnect_offset_ns": 30000000000,
    "initial_calibration_ns": 2000000000,
    "post_calibration_ns": 2000000000,
    "activation_lead_ns": 250000000,
    "calibration_minimum_updates": 8,
    "calibration_maximum_updates": 16,
    "feature_headroom_ns": 10000000,
    "development_result_sha256": "5266bd22254416ebbb2360f39ed1490084eb9da4f25e23929b9d68a2b5afaff8",
    "maximum_paths": 600,
    "maximum_source_bytes": 780000000,
    "capture_order": [0, 1, 2],
    "launch_orders_each_batch": [
        ["frozen", "recalibrated"],
        ["recalibrated", "frozen"],
        ["recalibrated", "frozen"],
        ["frozen", "recalibrated"],
        ["frozen", "recalibrated"],
        ["recalibrated", "frozen"],
    ],
    "design": "Three consecutive fresh six-session batches, one planned +30s reconnect per session. Reuse the original capture, workers, calibration, metadata renewal and complete offline replay without modifying their code or global configuration. No mid-collection outcome inspection or retries; do not pool the earlier six sessions into the new endpoint.",
    "causality": "Both workers start at the same phase and validate the same proposal from processed inputs. Only new-connection native-admitted receipts in the fixed two-second post-subscription window enter the last-sixteen/minimum-eight medoid plus 10ms headroom. Apply only to future buckets beginning at least 250ms after parent freeze and after timely worker validation; otherwise keep the old phase. Never refresh quote/feature clocks.",
    "denominator": "Keep all original 1200 buckets per session, including all 600 post-reconnect slots: outage, snapshot, calibration, lead, transition, misses and fallback. No recovery-conditioned denominator or excluded session. Unhandled capture failures retain an explicit full unknown budget; a returned but mechanically unreplayable source blocks publication.",
    "cadence": "One poll in each original 50ms bucket. A single phase transition has spacing 50ms + new offset - old offset, strictly in (0,100ms); all other spacings stay 50ms. Actual start/finish +5ms and receipt-age 20ms gates stay fixed. Corresponding buckets need not have identical scheduled timestamps.",
    "primary": "New-only pooled full-post READY difference, all 10800 post slots per policy. Report every batch and session, positive/negative/tied counts, and largest positive session contribution to net gain without excluding it.",
    "replication_screen": "Complete equivalent sessions and timely activations; the unchanged original READY screen must pass separately in all three batches (pooled READY gain and at least four winning sessions in each six). No batch selection or pooled-only substitute for a failed batch.",
    "deadline_screen": "Report pooled post missed-slot non-worsening and each batch's unchanged deadline screen separately; consistent deadline screen requires all three batches. Never offset missed deadlines with READY gains in a weighted score.",
    "manifest": "This is an explicit standalone replication plan. Original nested leaf plans/code remain byte-identical, including the three disclosed inherited prose fields from the previous study; their explicit new policy fields and executable code define the reused two-worker design. No retrospective correction or assertion of independent timestamped preregistration.",
    "limits": "Consecutive batches on one unqualified software-clock host are not independent market regimes, multi-day validation, unannounced outage detection or a financial holdout. No inference, production selection, account actions or orders.",
    "orders_enabled": False,
}
STATUSES = {
    "READY",
    "MISSED_SLOT",
    "STALE_FEATURE",
    "NO_VALID_FEATURE",
    "FEATURE_NOT_READY",
    "INSUFFICIENT_DEPTH",
    "NOT_OBSERVED",
}


def methods():
    root = Path(__file__).resolve().parents[2]
    path = Path(__file__)
    return {**trial.methods(), str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest()}


def fingerprint(root):
    check(root.is_dir() and not root.is_symlink())
    paths = list(root.rglob("*"))
    check(len(paths) <= PLAN["maximum_paths"] and all(not p.is_symlink() for p in paths))
    files = sorted(p for p in paths if p.is_file())
    check(sum(p.stat().st_size for p in files) <= PLAN["maximum_source_bytes"])
    return {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in files}


def capture(root):
    root = Path(root)
    check(not root.exists() and sys.platform == "linux")
    root.mkdir(parents=True)
    (root / "plan.json").write_bytes(trial.native.encoded(PLAN))
    (root / "methods.json").write_bytes(trial.native.encoded(methods()))
    for batch in PLAN["capture_order"]:
        directory = root / f"batch-{batch:02d}"
        directory.mkdir()
        started = time.monotonic_ns()
        outcome, error = "RETURNED", None
        try:
            trial.capture(directory / "source")
        except Exception as exc:
            outcome, error = "RAISED", type(exc).__name__
        (directory / "status.json").write_bytes(
            trial.native.encoded(
                dict(
                    batch=batch,
                    outcome=outcome,
                    error_class=error,
                    started_ns=started,
                    finished_ns=time.monotonic_ns(),
                    clock_implementation=time.get_clock_info("monotonic").implementation,
                )
            )
        )


def counts(value, expected):
    check(type(value) is dict and set(value) <= STATUSES)
    check(all(type(n) is int and n >= 0 for n in value.values()))
    check(sum(value.values()) == expected)
    return Counter(value)


def summarize(legs):
    """Recompute budget and descriptive endpoints, never trust supplied screens."""
    check(type(legs) is list and len(legs) == PLAN["sessions_per_batch"])
    check([leg["leg"] for leg in legs] == list(range(PLAN["sessions_per_batch"])))
    halves = {h: {p: Counter() for p in POLICIES} for h in ("pre", "post")}
    whole = {p: Counter() for p in POLICIES}
    parity, activations, wins, completed = True, 0, 0, 0
    deltas = []
    for leg in legs:
        check(set(leg["status_counts"]) == set(POLICIES) == set(leg["half_counts"]))
        for p in POLICIES:
            total = counts(leg["status_counts"][p], 1200)
            check(set(leg["half_counts"][p]) == {"pre", "post"})
            pair = [counts(leg["half_counts"][p][h], 600) for h in ("pre", "post")]
            check(total == pair[0] + pair[1])
            whole[p].update(total)
            for h, c in zip(("pre", "post"), pair):
                halves[h][p].update(c)
        check(
            leg["outcome"]
            in {
                "COMPLETED",
                "RETAINED_FAILURE",
                "PREFLIGHT_FAILED",
                "CALIBRATION_OR_SETUP_FAILED",
                "CAPTURE_RAISED",
            }
        )
        for key in (
            "matched_computed_frames",
            "exact_feature_matches",
            "noncommon_computed_frames",
        ):
            check(type(leg[key]) is int and leg[key] >= 0)
        check(leg["exact_feature_matches"] <= leg["matched_computed_frames"])
        parity &= (
            leg["outcome"] == "COMPLETED"
            and leg["matched_computed_frames"] == leg["exact_feature_matches"]
        )
        if leg["outcome"] == "COMPLETED":
            completed += 1
            check(set(leg["controls"]) == set(POLICIES))
            for p in POLICIES:
                control = leg["controls"][p]
                check(type(control["applied"]) is bool and type(control["timely"]) is bool)
            check(leg["controls"]["frozen"]["applied"] is False)
        control = leg["controls"].get("recalibrated", {})
        applied = control.get("applied", False)
        check(type(applied) is bool)
        if applied:
            check(control["timely"] is True)
            activations += 1
        delta = leg["half_counts"]["recalibrated"]["post"].get("READY", 0) - leg["half_counts"][
            "frozen"
        ]["post"].get("READY", 0)
        deltas.append(delta)
        wins += delta > 0
    post = halves["post"]
    return dict(
        status_counts={p: dict(sorted(whole[p].items())) for p in POLICIES},
        half_counts={
            h: {p: dict(sorted(halves[h][p].items())) for p in POLICIES} for h in ("pre", "post")
        },
        equivalent_complete=bool(parity),
        completed_sessions=completed,
        timely_candidate_activations=activations,
        post_ready_winning_sessions=wins,
        post_ready_session_deltas=deltas,
        descriptive_post_reconnect_screen=bool(
            parity
            and activations == 6
            and wins >= 4
            and post["recalibrated"]["READY"] > post["frozen"]["READY"]
        ),
        descriptive_deadline_non_worsening_screen=bool(
            parity and post["recalibrated"]["MISSED_SLOT"] <= post["frozen"]["MISSED_SLOT"]
        ),
    )


def aggregate(batches):
    check(type(batches) is list and len(batches) == PLAN["batches"])
    check([b["batch"] for b in batches] == PLAN["capture_order"])
    halves = {
        h: {
            p: dict(
                sorted(sum((Counter(b["half_counts"][h][p]) for b in batches), Counter()).items())
            )
            for p in POLICIES
        }
        for h in ("pre", "post")
    }
    whole = {
        p: dict(sorted(sum((Counter(b["status_counts"][p]) for b in batches), Counter()).items()))
        for p in POLICIES
    }
    deltas = [d for b in batches for d in b["post_ready_session_deltas"]]
    check(len(deltas) == PLAN["sessions"])
    for h in halves.values():
        for p in POLICIES:
            counts(h[p], PLAN["sessions"] * 600)
    for p in POLICIES:
        counts(whole[p], PLAN["sessions"] * 1200)
    net = sum(deltas)
    check(
        net
        == halves["post"]["recalibrated"].get("READY", 0) - halves["post"]["frozen"].get("READY", 0)
    )
    largest = max([0, *deltas])
    complete = all(b["equivalent_complete"] for b in batches)
    return dict(
        status_counts=whole,
        half_counts=halves,
        post_ready_difference=net,
        post_ready_winning_sessions=sum(d > 0 for d in deltas),
        post_ready_losing_sessions=sum(d < 0 for d in deltas),
        post_ready_tied_sessions=sum(d == 0 for d in deltas),
        largest_positive_session_gain=largest,
        largest_positive_session_fraction_of_net_gain=None if net <= 0 else largest / net,
        descriptive_replication_screen=all(b["descriptive_post_reconnect_screen"] for b in batches),
        ready_screen_passing_batches=sum(b["descriptive_post_reconnect_screen"] for b in batches),
        pooled_deadline_non_worsening=complete
        and halves["post"]["recalibrated"].get("MISSED_SLOT", 0)
        <= halves["post"]["frozen"].get("MISSED_SLOT", 0),
        consistent_deadline_non_worsening=all(
            b["descriptive_deadline_non_worsening_screen"] for b in batches
        ),
        completed_sessions=sum(b["completed_sessions"] for b in batches),
        timely_candidate_activations=sum(b["timely_candidate_activations"] for b in batches),
        declared_buckets=PLAN["sessions"] * 1200,
        observer_decisions=PLAN["sessions"] * 1200 * len(POLICIES),
        post_slots_per_policy=PLAN["sessions"] * 600,
    )


def development():
    path = trial.PUBLICATION / "result.json"
    check(sha256(path.read_bytes()).hexdigest() == PLAN["development_result_sha256"])
    return json.loads(path.read_bytes())


def inspect(root):
    root = Path(root)
    before = fingerprint(root)
    check(
        {p.name for p in root.iterdir()}
        == {"plan.json", "methods.json", *[f"batch-{b:02d}" for b in PLAN["capture_order"]]}
    )
    strict_equal(trial.l2.decode((root / "plan.json").read_bytes()), PLAN)
    strict_equal(trial.l2.decode((root / "methods.json").read_bytes()), methods())
    old = development()
    seen = {identity for leg in old["legs"] for identity in leg["connections"].values()}
    batches, sessions, admissions, segments, controls = [], [], [], [], []
    previous = 0
    totals = Counter()
    for batch in PLAN["capture_order"]:
        directory = root / f"batch-{batch:02d}"
        check({p.name for p in directory.iterdir()} <= {"status.json", "source"})
        state = trial.l2.decode((directory / "status.json").read_bytes())
        check(state["batch"] == batch and type(state["batch"]) is int)
        start, finish = [trial.l2.integer(state[k]) for k in ("started_ns", "finished_ns")]
        check(previous <= start <= finish)
        previous = finish
        check(state["outcome"] in ("RETURNED", "RAISED"))
        if state["outcome"] == "RETURNED":
            check(state["error_class"] is None)
            result = audit.inspect(directory / "source")
            legs = result["legs"]
        else:
            check(type(state["error_class"]) is str and bool(state["error_class"]))
            legs = [audit.empty_leg(i, "CAPTURE_RAISED") for i in range(6)]
        summary = summarize(legs)
        if state["outcome"] == "RETURNED":
            for key in (
                "status_counts",
                "half_counts",
                "timely_candidate_activations",
                "post_ready_winning_sessions",
                "descriptive_post_reconnect_screen",
                "descriptive_deadline_non_worsening_screen",
            ):
                strict_equal(summary[key], result[key])
        batches.append(dict(batch=batch, capture=state, **summary))
        for leg in legs:
            index = batch * 6 + leg["leg"]
            if "connections" in leg:
                identities = set(leg["connections"].values())
                check(len(identities) == 2 and not (identities & seen))
                seen.update(identities)
                source = directory / "source" / f"leg-{leg['leg']:02d}"
                envelope = trial.l2.decode((source / "metadata-envelope.json").read_bytes())
                status = trial.l2.decode((source / "status.json").read_bytes())
                check(status["clock_implementation"] == state["clock_implementation"])
                check(
                    start
                    <= envelope["available_ns"]
                    <= leg["schedule"]["window_start_ns"]
                    <= leg["schedule"]["source_deadline_ns"]
                    <= finish
                )
                clock_rows = trial.prior.short.read_rows(source / "clock.jsonl")
                check(
                    start
                    <= clock_rows[0]["monotonic_ns"]
                    <= clock_rows[-1]["monotonic_ns"]
                    <= finish
                )
                for frame in trial.read_rows(source / "raw.jsonl.gz"):
                    check(start <= frame["received_ns"] <= finish)
            delta = summary["post_ready_session_deltas"][leg["leg"]]
            sessions.append(
                dict(
                    session=index,
                    batch=batch,
                    leg=leg["leg"],
                    outcome=leg["outcome"],
                    status_counts=leg["status_counts"],
                    half_counts=leg["half_counts"],
                    post_ready_difference=delta,
                    candidate_control=leg["controls"].get("recalibrated"),
                    recovery=leg["recovery"],
                )
            )
            admissions.extend(dict(session=index, batch=batch, **row) for row in leg["admission"])
            segments.extend(
                dict(session=index, batch=batch, segment=i, status_counts=row)
                for i, row in enumerate(leg["segment_counts"])
            )
            controls.extend(
                dict(session=index, batch=batch, policy=p, proposal=leg["proposal"], control=c)
                for p, c in leg["controls"].items()
            )
            for key in (
                "matched_computed_frames",
                "exact_feature_matches",
                "noncommon_computed_frames",
                "metadata_used",
                "metadata_attempts",
            ):
                totals[key] += leg[key]
            for key, leaf in (
                ("clock_samples", "samples"),
                ("periodic_clock_samples", "periodic_samples"),
                ("ntp_available_samples", "ntp_available_samples"),
            ):
                totals[key] += leg["clock_diagnostics"].get(leaf, 0)
            totals["completed_reconnects"] += (
                bool(leg["lifecycle"]) and leg["lifecycle"][0]["status"] == "COMPLETED"
            )
    combined = aggregate(batches)
    check(fingerprint(root) == before)
    return dict(
        kind=PLAN["kind"],
        source_files_sha256=before,
        batches=batches,
        sessions=sessions,
        admissions=admissions,
        segments=segments,
        controls=controls,
        **combined,
        **dict(totals),
        planned_reconnects=PLAN["sessions"],
        timing_limits={
            key: PLAN[key]
            for key in ("interval_ns", "maximum_lateness_ns", "maximum_feature_age_ns")
        },
        metadata_age_limit_ns=PLAN["metadata_age_limit_ns"],
        original_result_in_new_endpoint=False,
        statistical_inference_performed=False,
        host_qualified=False,
        clocks_qualified=False,
        new_financial_holdout=False,
        production_policy_selected=False,
        account_actions=0,
        economic_outcomes_computed=0,
        deployment_authorized=False,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["capture", "inspect"])
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.mode == "capture":
            capture(args.source)
        print(json.dumps(inspect(args.source), sort_keys=True, indent=2, allow_nan=False))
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
            "BLOCKED_PHASE_REPLICATION: original sources, complete budgets, causal controls, chronology or unchanged timing gates did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

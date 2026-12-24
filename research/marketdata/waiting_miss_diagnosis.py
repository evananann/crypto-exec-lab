"""Observed miss intervals in the earlier 4 ms trial; no invented OS cause."""

from collections import Counter
from hashlib import sha256

from research.marketdata import bounded_waiting as previous, bounded_waiting_report as original


def classify(event, probes, processed):
    deadline = event["scheduled_ns"] + previous.LIMITS["maximum_lateness_ns"]
    if event["status"] != "MISSED_SLOT":
        return "NOT_MISSED"
    if probes[0]["at_ns"] > deadline:
        return "LATE_AT_FIRST_CHECK"
    during = [
        v
        for i, v in processed.items()
        if probes[0]["processed_count"] < i <= probes[-1]["processed_count"]
        and v["processing_started_ns"] <= deadline < v["completed_ns"]
    ]
    if during:
        return "IN_FLIGHT_WORK_CROSSES_DEADLINE"
    if (
        probes[-1]["at_ns"] > deadline
        and probes[-1]["processed_count"] == probes[0]["processed_count"]
    ):
        return "NO_NEW_FRAME_RESUME_AFTER_DEADLINE"
    if probes[-1]["at_ns"] <= deadline:
        return "AFTER_FINAL_CHECK_CROSSES_DEADLINE"
    return "POST_WORK_OR_RESUME_GAP"


def diagnose():
    verified = original.verify(original.PUBLICATION)
    rows = []
    for leg in range(previous.PLAN["legs"]):
        root = original.PUBLICATION / "source" / f"leg-{leg:02d}"
        for policy in previous.POLICIES:
            trace = previous.read_rows(root / f"{policy}.jsonl")
            processed = {r["frame_id"]: r["event"] for r in trace if r["kind"] == "processed"}
            for row in trace:
                if row["kind"] != "decision":
                    continue
                e, p = row["event"], row["policy_checks"]
                deadline = e["scheduled_ns"] + previous.LIMITS["maximum_lateness_ns"]
                rows.append(
                    dict(
                        leg=leg,
                        policy=policy,
                        slot=e["slot"],
                        actual_status=e["status"],
                        observed_interval_category=classify(e, p, processed),
                        scheduled_ns=e["scheduled_ns"],
                        deadline_ns=deadline,
                        first_check_ns=p[0]["at_ns"],
                        last_check_ns=p[-1]["at_ns"],
                        started_ns=e["started_ns"],
                        finished_ns=e["finished_ns"],
                        processed_during_check_span=p[-1]["processed_count"]
                        - p[0]["processed_count"],
                        first_check_after_deadline=p[0]["at_ns"] > deadline,
                        last_check_after_deadline=p[-1]["at_ns"] > deadline,
                        after_final_check_ns=e["finished_ns"] - p[-1]["at_ns"],
                        action=e["action"],
                    )
                )
    counts = {
        p: dict(
            sorted(
                Counter(r["observed_interval_category"] for r in rows if r["policy"] == p).items()
            )
        )
        for p in previous.POLICIES
    }
    return dict(
        kind="PRIOR_BOUNDED_WAIT_MISS_DIAGNOSIS_V1",
        source_result_sha256=sha256(
            (original.PUBLICATION / "result.json").read_bytes()
        ).hexdigest(),
        observer_decisions=len(rows),
        interval_categories=counts,
        original_status_counts=verified["status_counts"],
        new_captures=0,
        timing_limits_modified=False,
        pure_os_queue_cause_identified=False,
        scope="Priority partition of observed intervals, not exclusive causal effects. Earlier logs lack inbox call/return times, so no-new-frame late resumption is not proof of a specific timeout/OS mechanism.",
    ), rows

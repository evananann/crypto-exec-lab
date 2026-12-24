"""Post-hoc timing attribution on the unchanged paired-observer tapes."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from research.marketdata import l2, paired_delivery as paired, paired_delivery_report as upstream

LIMITS = paired.LIMITS
NS_PER_MS = 1000000
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/delivery_timing_diagnosis_v1"
AGE_PARTS = (
    "receipt_to_dispatch_ns",
    "dispatch_to_processing_ns",
    "decode_reconstruction_ns",
    "view_feature_ns",
    "completed_feature_wait_ns",
    "selection_service_ns",
)


def receipt_window(receipts, scheduled_ns, observation_end_ns):
    """Necessary input-only condition over the entire allowed finish window.

    A later-validated receipt is not a feature available at decision time. This
    retrospective bound neither changes actual selection times nor imputes data.
    """
    scheduled = l2.integer(scheduled_ns)
    deadline = l2.integer(scheduled + LIMITS["maximum_lateness_ns"])
    l2.integer(observation_end_ns)
    eligible = []
    previous = -1
    ids = set()
    paired.check(len(receipts) <= paired.PLAN["maximum_source_frames"])
    for receipt in receipts:
        received = l2.integer(receipt["received_ns"])
        fid = l2.integer(receipt["frame_id"], minimum=1)
        paired.check(received >= previous and fid not in ids)
        previous = received
        ids.add(fid)
        if max(scheduled, received + 1) <= min(
            deadline, received + LIMITS["maximum_feature_age_ns"]
        ):
            eligible.append(fid)
    kind = (
        "RECEIPT_WINDOW_POSSIBLE"
        if eligible
        else "RIGHT_CENSORED_SOURCE_WINDOW"
        if deadline > observation_end_ns
        else "NO_BOOK_RECEIPT_BY_WINDOW_END"
        if not receipts or receipts[0]["received_ns"] >= deadline
        else "NO_FRESH_RECEIPT_IN_WINDOW"
    )
    return dict(
        kind=kind,
        scheduled_ns=scheduled,
        latest_finish_ns=deadline,
        fresh_frame_ids_in_deadline_window=eligible,
    )


def overlap_ns(start, end, operations):
    l2.integer(start)
    l2.integer(end)
    paired.check(start <= end)
    previous = -1
    total = 0
    for left, right in operations:
        l2.integer(left)
        l2.integer(right)
        paired.check(previous <= left <= right)
        previous = right
        total += max(0, min(end, right) - max(start, left))
    paired.check(0 <= total <= end - start)
    return total


def latest_before(receipts, cutoff):
    return next((r for r in reversed(receipts) if r["received_ns"] < cutoff), None)


def packet_stages(receipt, dispatch_ns, event, operations):
    r = l2.integer(receipt["received_ns"])
    a, p, b, c = [
        l2.integer(v)
        for v in (
            dispatch_ns,
            event["processing_started_ns"],
            event["book_read_ns"],
            event["completed_ns"],
        )
    ]
    paired.check(r <= a <= p <= b <= c)
    busy = overlap_ns(a, p, operations)
    return dict(
        receipt_to_dispatch_ns=a - r,
        dispatch_to_processing_ns=p - a,
        decode_reconstruction_ns=b - p,
        view_feature_ns=c - b,
        receive_to_feature_complete_ns=c - r,
        dispatch_wait_overlap_with_observed_operations_ns=busy,
        dispatch_wait_unattributed_ns=p - a - busy,
    )


def reason(row, window, receipts, events, dispatch):
    start, finish = row["started_ns"], row["finished_ns"]
    possible = window["kind"] == "RECEIPT_WINDOW_POSSIBLE"
    if row["status"] == "READY":
        paired.check(possible)
        return "READY"
    if not possible:
        return window["kind"]
    if finish > window["latest_finish_ns"]:
        return "SELECTION_LATE_WITH_RECEIPT_WINDOW"
    latest = latest_before(receipts, start)
    if latest is None or finish - latest["received_ns"] > LIMITS["maximum_feature_age_ns"]:
        future = [
            r
            for r in receipts
            if r["frame_id"] in window["fresh_frame_ids_in_deadline_window"]
            and r["received_ns"] >= start
        ]
        if future:
            return "FRESH_RECEIPT_AFTER_SELECTION_START"
        paired.check(latest is not None)
        return (
            "SOURCE_FRESHNESS_EXPIRED_DURING_SELECTION"
            if start - latest["received_ns"] <= LIMITS["maximum_feature_age_ns"]
            else "SOURCE_FRESHNESS_EXPIRED_BEFORE_SELECTION"
        )
    fid = latest["frame_id"]
    event = events[fid]
    if dispatch[fid] > start:
        return "PRODUCER_DISPATCH_PENDING"
    if event["processing_started_ns"] > start:
        return "DISPATCH_TO_WORKER_PENDING"
    if event["book_read_ns"] > start:
        return "DECODE_RECONSTRUCTION_PENDING"
    if event["completed_ns"] >= start:
        return "FEATURE_COMPLETION_PENDING_OR_EQUAL"
    if row["status"] == "INSUFFICIENT_DEPTH":
        return "INSUFFICIENT_DEPTH"
    raise ValueError("Unexplained cached-feature state")


def decision_diagnosis(row, window, receipts, events, dispatch, operations):
    s, t, f = [l2.integer(row[k]) for k in ("scheduled_ns", "started_ns", "finished_ns")]
    paired.check(s <= t <= f)
    paired.check(
        window["scheduled_ns"] == s
        and window["latest_finish_ns"] == s + LIMITS["maximum_lateness_ns"]
    )
    cached = row["candidate_event_id"]
    age = None
    if cached is not None:
        paired.check(type(cached) is str and cached.startswith("wire-"))
        fid = int(cached[5:])
        event = events[fid]
        receipt = next(r for r in receipts if r["frame_id"] == fid)
        stages = packet_stages(receipt, dispatch[fid], event, operations)
        paired.check(event["completed_ns"] <= t)
        age = {k: stages[k] for k in AGE_PARTS[:4]}
        age.update(completed_feature_wait_ns=t - event["completed_ns"], selection_service_ns=f - t)
        paired.check(
            sum(age.values()) == f - receipt["received_ns"] == row["feature_age_at_finish_ns"]
        )
    if row["status"] == "READY":
        paired.check(cached is not None and row["selected_feature_event_id"] == cached)
        paired.check(events[int(cached[5:])]["completed_ns"] < t)
        paired.check(
            row["feature_age_at_finish_ns"] <= LIMITS["maximum_feature_age_ns"]
            and f <= window["latest_finish_ns"]
        )
    busy = overlap_ns(s, t, operations)
    latest = latest_before(receipts, t)
    return dict(
        slot=row["slot"],
        actual_status=row["status"],
        scheduled_ns=s,
        actual_start_ns=t,
        actual_finish_ns=f,
        source_window_kind=window["kind"],
        diagnostic_partition=reason(row, window, receipts, events, dispatch),
        selected_feature_event_id=row["selected_feature_event_id"],
        cached_feature_event_id=cached,
        latest_book_receipt_before_start_frame_id=None if latest is None else latest["frame_id"],
        selection_started_late=t - s > LIMITS["maximum_lateness_ns"],
        selection_finished_late=f - s > LIMITS["maximum_lateness_ns"],
        selection_start_lateness_ns=t - s,
        selection_service_ns=f - t,
        selection_start_delay_overlap_with_observed_operations_ns=busy,
        selection_start_delay_unattributed_ns=t - s - busy,
        cached_feature_age_at_finish_ns=row["feature_age_at_finish_ns"],
        cached_feature_age_parts_ns=age,
        action=row["action"],
    )


def distributions(rows, fields):
    return {name: paired.shadow.distribution([r[name] for r in rows]) for name in fields}


def diagnose():
    verified = upstream.verify(upstream.PUBLICATION)
    paired.check(
        all(
            leg["outcome"] == "COMPLETED" and leg["feature_parity_passed"]
            for leg in verified["legs"]
        )
    )
    windows, decisions, packets, leg_summaries = [], [], [], []
    source_gaps, publisher_gaps = [], []
    for leg in range(paired.PLAN["legs"]):
        root = upstream.PUBLICATION / "source" / f"leg-{leg:02d}"
        frames = {r["frame_id"]: r for r in paired.read_rows(root / "raw.jsonl")}
        sent = {r["frame_id"]: r for r in paired.read_rows(root / "dispatch.jsonl")}
        traces = {v: paired.read_rows(root / f"{v}.jsonl") for v in paired.VARIANTS}
        state = l2.decode((root / "status.json").read_bytes())
        ends = state["anchor_ns"] + LIMITS["slots"] * LIMITS["interval_ns"]
        by_variant = {
            v: {
                r["frame_id"]: r["event"]
                for r in traces[v]
                if r["kind"] == "processed" and r["event"]["feature_packet"] is not None
            }
            for v in paired.VARIANTS
        }
        paired.check(set(by_variant["reference"]) == set(by_variant["candidate"]))
        ids = list(by_variant["reference"])
        receipts = [frames[i] for i in ids]
        source_gaps += [b["received_ns"] - a["received_ns"] for a, b in zip(receipts, receipts[1:])]
        publisher = [int(by_variant["reference"][i]["receipt"]["exchange_ts_ms"]) for i in ids]
        publisher_gaps += [b - a for a, b in zip(publisher, publisher[1:])]
        own_windows = []
        for slot in range(LIMITS["slots"]):
            scheduled = state["anchor_ns"] + (slot + 1) * LIMITS["interval_ns"]
            own_windows.append(
                dict(leg=leg, slot=slot, **receipt_window(receipts, scheduled, ends))
            )
        windows.extend(own_windows)
        for variant in paired.VARIANTS:
            trace = traces[variant]
            operations = [
                (r["event"]["processing_started_ns"], r["event"]["completed_ns"])
                if r["kind"] == "processed"
                else (r["started_ns"], r["finished_ns"])
                for r in trace
            ]
            dispatch = {fid: sent[fid]["dispatch_started_ns"][variant] for fid in ids}
            events = by_variant[variant]
            for fid, event in events.items():
                packets.append(
                    dict(
                        leg=leg,
                        variant=variant,
                        frame_id=fid,
                        received_ns=frames[fid]["received_ns"],
                        dispatch_started_ns=dispatch[fid],
                        processing_started_ns=event["processing_started_ns"],
                        feature_phase_started_ns=event["book_read_ns"],
                        completed_ns=event["completed_ns"],
                        **packet_stages(frames[fid], dispatch[fid], event, operations),
                    )
                )
            actual = [r for r in trace if r["kind"] == "decision"]
            paired.check(len(actual) == LIMITS["slots"])
            for row, window in zip(actual, own_windows, strict=True):
                decisions.append(
                    dict(
                        leg=leg,
                        variant=variant,
                        **decision_diagnosis(row, window, receipts, events, dispatch, operations),
                    )
                )
        leg_summaries.append(
            dict(
                leg=leg,
                observed_book_updates=len(receipts),
                source_windows=dict(sorted(Counter(w["kind"] for w in own_windows).items())),
            )
        )
    fields = (
        "receipt_to_dispatch_ns",
        "dispatch_to_processing_ns",
        "decode_reconstruction_ns",
        "view_feature_ns",
        "receive_to_feature_complete_ns",
        "dispatch_wait_overlap_with_observed_operations_ns",
        "dispatch_wait_unattributed_ns",
    )
    variants = {}
    for variant in paired.VARIANTS:
        d = [r for r in decisions if r["variant"] == variant]
        p = [r for r in packets if r["variant"] == variant]
        cached = [r for r in d if r["cached_feature_age_parts_ns"] is not None]
        totals = {k: sum(r["cached_feature_age_parts_ns"][k] for r in cached) for k in AGE_PARTS}
        paired.check(
            sum(totals.values()) == sum(r["cached_feature_age_at_finish_ns"] for r in cached)
        )
        variants[variant] = dict(
            decisions=len(d),
            actual_status_counts=dict(sorted(Counter(r["actual_status"] for r in d).items())),
            diagnostic_partition_counts=dict(
                sorted(Counter(r["diagnostic_partition"] for r in d).items())
            ),
            packet_stage_ns=distributions(p, fields),
            selection_timing_ns=distributions(
                d,
                (
                    "selection_start_lateness_ns",
                    "selection_service_ns",
                    "selection_start_delay_overlap_with_observed_operations_ns",
                    "selection_start_delay_unattributed_ns",
                ),
            ),
            selection_started_late=sum(r["selection_started_late"] for r in d),
            selection_finished_late=sum(r["selection_finished_late"] for r in d),
            cached_age_records=len(cached),
            cached_age_parts_total_ns=totals,
            cached_age_total_ns=sum(totals.values()),
            age_conservation_verified=True,
        )
        paired.strict_equal(
            variants[variant]["actual_status_counts"], verified["status_counts"][variant]
        )
        paired.check(len(d) == paired.PLAN["legs"] * LIMITS["slots"])
    result = dict(
        kind="FIXED_LIMIT_DELIVERY_TIMING_DIAGNOSIS_V1",
        analysis_scope="Post-hoc diagnostic decomposition of already inspected engineering tapes; no causal intervention, fresh run or inference.",
        source_publication="reports/paired_feature_delivery_v1",
        upstream_result_sha256=sha256(
            (upstream.PUBLICATION / "result.json").read_bytes()
        ).hexdigest(),
        fixed_observer_limits={
            k: LIMITS[k]
            for k in ("slots", "interval_ns", "maximum_lateness_ns", "maximum_feature_age_ns")
        },
        paired_opportunities=len(windows),
        observer_decisions=len(decisions),
        packet_records=len(packets),
        legs=leg_summaries,
        source_window_counts=dict(sorted(Counter(r["kind"] for r in windows).items())),
        observed_book_receipt_gap_ns=paired.shadow.distribution(source_gaps),
        publisher_book_timestamp_gap_ms=paired.shadow.distribution(publisher_gaps),
        publisher_nonpositive_gap_count=sum(v <= 0 for v in publisher_gaps),
        variants=variants,
        actual_ready_counts={
            v: verified["status_counts"][v].get("READY", 0) for v in paired.VARIANTS
        },
        actual_statuses_modified=False,
        timing_limits_modified=False,
        hypothetical_timestamps_substituted=False,
        retrospective_receipt_bound_is_policy_result=False,
        pure_ipc_queue_vs_os_delay_identified=False,
        exchange_to_receiver_latency_identified=False,
        clocks_qualified=False,
        statistical_inference_performed=False,
        optimized_path_selected_for_production=False,
        economic_outcomes_computed=0,
        account_actions=0,
        deployment_authorized=False,
        limitations=[
            "Receipt-window feasibility is a retrospective necessary condition using validated logged receipts through the original latest finish. It is not an actual READY result, a future feature, or a recommended policy change.",
            "No feasible logged receipt after the guaranteed source horizon is censored rather than attributed to cadence. No data is imputed and no timing limit is moved.",
            "Observed receipt gaps include publisher cadence, network, receiver polling, producer work and host scheduling. Publisher timestamp differences do not identify exchange-to-receiver one-way latency.",
            "Dispatch-to-processing includes IPC, queue wait, worker deserialization, journaling and OS scheduling. Operation-interval overlap is measured elapsed time, not CPU time; the residual cannot be assigned exclusively to the OS or queue.",
            "Diagnostic partition priority is explicit; late-selection flags and source conditions overlap. The partition is an accounting classification, not mutually exclusive causal effects. Stage medians are not additive; per-record durations and cached-age totals are.",
            "Two short same-host runs remain unqualified for sustained operation, independent inference, cross-venue execution or trading profitability.",
        ],
    )
    return result, windows, decisions, packets


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        print(json.dumps(diagnose()[0], sort_keys=True, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ArithmeticError):
        print(
            "BLOCKED_DELIVERY_DIAGNOSIS: original timings, fixed limits or attribution identity did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

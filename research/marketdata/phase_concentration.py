"""Retrospective, all-slot timing accounting for the frozen phase replication."""

import argparse
import base64
from bisect import bisect_left, bisect_right
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from research.marketdata import phase_replication_report as upstream
from research.marketdata.phase_stability import RenewableBooks, displacement

r = upstream.trial
trial = r.trial
check, strict_equal = r.check, r.strict_equal
INTERVAL, AGE, DEADLINE = 50000000, 20000000, 5000000
POLICIES = r.POLICIES
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/phase_concentration_v1"
INPUT_SHA256 = "2d731026e86232799b0804c17ba5b437a1070887f1d5a298eddf87edc1cfc819"
STAGES = (
    "receipt_scheduled",
    "cache_scheduled",
    "cache_started",
    "candidate_finished",
    "depth_qualified",
    "ready",
)
COMPONENTS = (
    "scheduled_receipt_opportunity",
    "recorded_completion_gap",
    "start_clock_drift",
    "decision_age_erosion",
    "depth_qualification",
    "deadline_qualification",
)
OP_KINDS = ("wire", "metadata", "calibration", "cutover")
SCOPES = ("whole", "pre", "post", "gap_calibration_lead", "post_activation")
PLAN = {
    "kind": "PHASE_GAIN_CONCENTRATION_DIAGNOSIS_V1",
    "input_result_sha256": INPUT_SHA256,
    "input_bindings_sha256": upstream.BINDINGS_SHA256,
    "retrospective": True,
    "sessions": 18,
    "buckets": 21600,
    "observer_decisions": 43200,
    "post_slots_per_policy": 10800,
    "interval_ns": INTERVAL,
    "maximum_lateness_ns": DEADLINE,
    "maximum_feature_age_ns": AGE,
    "metadata_age_limit_ns": 30000000000,
    "stages": list(STAGES),
    "components": list(COMPONENTS),
    "receipt_bound": "Native admission at captured receipt time with genuinely available unchanged-term metadata and planned connection retirement. Receipt availability is only a necessary input condition, never feature completion or executable READY. Reject malformed admissions. No view, feature values or future receipt enters this bound.",
    "cache_screen": "Read-only reconstruction from recorded feature completions, original cache replacement and planned cutover. A packet completed exactly at selection is in cache but not ready. The end screen holds the actual start candidate fixed; no later packet is substituted. Preserve recorded timestamps and every slot.",
    "accounting": "At each policy's own recorded schedule, receipt opportunity -> recorded completion-qualified timing cache -> actual start timing cache -> actual candidate fresh at finish -> depth qualification -> recorded READY. Differences telescope to the measured READY difference. The order is declared and attribution is order-dependent, observational accounting, not an isolated causal effect or realizable retiming backtest.",
    "delay_accounting": "Integrate disjoint recorded wire/metadata/calibration/cutover intervals intersecting scheduled-to-actual-start time. Remainder includes loop, journal, queue and OS time and is not labeled pure OS scheduling. Add decision service for exact finish lateness. Summed per-slot delay exposure can reuse intervals across late slots; it is not CPU utilization or wall-time consumption.",
    "denominator": "Keep all 1200 buckets per session and all 600 post-reconnect slots, including outage, snapshot, calibration, lead, transition, stale, missed and no-valid-feature decisions. Region and conditional latency summaries never replace the full post denominator. Missing/unobserved or unreconcilable records block diagnosis; none are silently dropped.",
    "concentration": "Report all eighteen sessions and both arms. Display phase changes and actual source cadence, receipt opportunity differences, availability losses and deadline differences. Top-two gain labels are retrospective, not a new predictive threshold or selected trading subset.",
    "limits": "No new market capture, threshold sweep, independent hypothesis test, policy tuning, financial holdout, production selection or account action. Preserve the original failed three-batch replication decision. Same-host recorded-completion screens do not identify counterfactual execution or separate pure queueing from OS scheduling.",
    "new_market_observations": 0,
    "orders_enabled": False,
}


def distribution(values, population=None):
    values = list(values)
    result = trial.shadow.distribution(values)
    result["missing"] = 0 if population is None else population - len(values)
    check(result["missing"] >= 0)
    return result


def active_connection(connections, cutover, instant):
    return connections["initial" if instant < cutover else "reconnected"]


class TimeIndex:
    def __init__(self, rows, field):
        self.rows, self.field = list(rows), field
        self.times = [trial.l2.integer(row[field]) for row in self.rows]
        check(all(a <= b for a, b in zip(self.times, self.times[1:])))

    def latest(self, instant, connections, cutover, *, inclusive=False):
        trial.l2.integer(instant)
        index = (bisect_right if inclusive else bisect_left)(self.times, instant) - 1
        if index < 0:
            return None
        row = self.rows[index]
        return (
            row
            if row["connection_id"] == active_connection(connections, cutover, instant)
            else None
        )


def receipt_stream(frames, metadata, envelope, renewals, connections, cutover):
    """Admission-only receipt bound. It never reads a book view or computes features."""
    decoder = RenewableBooks(
        metadata,
        metadata_available_ns=envelope["available_ns"],
        max_metadata_age_ns=30000000000,
        clock_id=envelope["clock_id"],
    )
    renewals = sorted(renewals, key=lambda x: x["available_ns"])
    cursor, retired, previous = 0, False, envelope["available_ns"]
    receipts, admission = [], []
    for fid, frame in enumerate(frames, 1):
        received = trial.l2.integer(frame["received_ns"])
        check(type(frame["frame_id"]) is int and frame["frame_id"] == fid and previous <= received)
        previous = received
        while cursor < len(renewals) and renewals[cursor]["available_ns"] <= received:
            renewal = renewals[cursor]
            decoder.renew(renewal["metadata"], renewal["available_ns"], renewal["available_ns"])
            cursor += 1
        if received >= cutover and not retired:
            decoder.invalidate()
            retired = True
        check(frame["connection_id"] in connections.values())
        if frame["connection_id"] != active_connection(connections, cutover, received):
            check(frame["connection_id"] == connections["initial"] and received >= cutover)
            status = "DISCONNECTED_SKIP"
        else:
            raw = base64.b64decode(frame["payload_base64"], validate=True)
            payload = trial.l2.decode(raw)
            if type(payload) is dict and payload.get("event") == "subscribe":
                check(
                    set(payload) <= {"event", "arg", "connId"}
                    and payload["arg"] == dict(channel="books", instId=trial.LIMITS["instrument"])
                )
                status = "SUBSCRIBED"
            else:
                receipt = decoder.apply(
                    raw,
                    event_id=f"wire-{fid}",
                    connection_id=frame["connection_id"],
                    received_ns=received,
                    available_ns=received,
                )
                status = receipt["status"]
                check(status != "REJECTED")
                if status == "APPLIED":
                    receipts.append(
                        dict(
                            frame_id=fid,
                            received_ns=received,
                            connection_id=frame["connection_id"],
                            source_kind=payload["action"],
                        )
                    )
        admission.append(dict(frame_id=fid, status=status))
    return receipts, admission


class Operations:
    def __init__(self, rows):
        self.rows = list(rows)
        previous = -1
        for start, finish, kind in self.rows:
            trial.l2.integer(start)
            trial.l2.integer(finish)
            check(previous <= start <= finish and kind in OP_KINDS)
            previous = finish
        self.ends = [row[1] for row in self.rows]

    def delay(self, scheduled, started, finished):
        for value in (scheduled, started, finished):
            trial.l2.integer(value)
        check(scheduled <= started <= finished)
        parts = {kind + "_ns": 0 for kind in OP_KINDS}
        index = bisect_right(self.ends, scheduled)
        while index < len(self.rows) and self.rows[index][0] < started:
            left, right, kind = self.rows[index]
            parts[kind + "_ns"] += max(0, min(started, right) - max(scheduled, left))
            index += 1
        busy = sum(parts.values())
        check(0 <= busy <= started - scheduled)
        parts.update(
            unattributed_start_wait_ns=started - scheduled - busy,
            decision_service_ns=finished - started,
        )
        check(sum(parts.values()) == finished - scheduled)
        return parts


def worker_trace(rows, frames, dispatch, policy):
    packets, decisions, operations = [], [], []
    last, processed = 0, 0
    for row in rows:
        kind = row["kind"]
        event = row["event"]
        check(kind in {"processed", "decision", "renewed", "recalibrated", "cutover"})
        if kind in {"processed", "renewed"}:
            start, finish = event["processing_started_ns"], event["completed_ns"]
            op_kind = "wire" if kind == "processed" else "metadata"
        else:
            start, finish = event["started_ns"], event["finished_ns"]
            op_kind = "calibration" if kind == "recalibrated" else "cutover"
        check(last <= trial.l2.integer(start) <= trial.l2.integer(finish))
        last = finish
        if kind == "decision":
            slot = len(decisions)
            check(
                row["global_slot"] == slot
                and event["slot"] == slot % 200
                and row["segment"] == slot // 200
            )
            check(event["action"] == "NO_ORDER")
            decisions.append(event)
        else:
            operations.append((start, finish, op_kind))
        if kind == "processed":
            processed += 1
            fid = row["frame_id"]
            check(fid == processed and fid <= len(frames))
            frame = frames[fid - 1]
            check(
                event["received_ns"] == frame["received_ns"]
                and event["connection_id"] == frame["connection_id"]
            )
            packet = event["feature_packet"]
            if packet is not None:
                sent = dispatch[row["dispatch_id"]]
                check(sent["event_type"] == "wire" and sent["source_id"] == fid)
                received, dispatched, read = (
                    frame["received_ns"],
                    sent["dispatch_started_ns"][policy],
                    event["book_read_ns"],
                )
                check(received <= dispatched <= start <= read <= finish)
                check(
                    packet["event_id"] == f"wire-{fid}"
                    and packet["received_ns"] == received
                    and packet["completed_ns"] == finish
                    and packet["connection_id"] == frame["connection_id"]
                )
                payload = trial.l2.decode(base64.b64decode(frame["payload_base64"], validate=True))
                packets.append(
                    dict(
                        frame_id=fid,
                        event_id=packet["event_id"],
                        received_ns=received,
                        dispatch_ns=dispatched,
                        processing_started_ns=start,
                        book_read_ns=read,
                        completed_ns=finish,
                        connection_id=frame["connection_id"],
                        depth_ok=all(v is not None for v in packet["values"]["imbalance"].values()),
                        source_kind=payload["action"],
                    )
                )
    check(len(decisions) == 1200 and processed == len(frames))
    return dict(packets=packets, decisions=decisions, operations=operations)


def time_eligible(packet, instant):
    return (
        packet is not None
        and packet["completed_ns"] < instant
        and 0 <= instant - packet["received_ns"] <= AGE
    )


def receipt_eligible(receipt, instant):
    return receipt is not None and 0 < instant - receipt["received_ns"] <= AGE


def decision_trace(event, receipt_index, packet_index, operations, connections, cutover):
    scheduled, started, finished = [
        trial.l2.integer(event[k]) for k in ("scheduled_ns", "started_ns", "finished_ns")
    ]
    check(scheduled <= started <= finished and event["action"] == "NO_ORDER")
    source = receipt_index.latest(scheduled, connections, cutover)
    cached_s = packet_index.latest(scheduled, connections, cutover, inclusive=True)
    candidate = packet_index.latest(started, connections, cutover, inclusive=True)
    check(event["candidate_event_id"] == (None if candidate is None else candidate["event_id"]))
    if candidate is None:
        check(
            event["candidate_completed_ns"] is None
            and event["candidate_received_ns"] is None
            and event["feature_age_ns"] is None
            and event["feature_age_at_finish_ns"] is None
        )
        expected = "MISSED_SLOT" if started - scheduled > DEADLINE else "NO_VALID_FEATURE"
        age_parts = None
    else:
        check(
            event["candidate_completed_ns"] == candidate["completed_ns"]
            and event["candidate_received_ns"] == candidate["received_ns"]
        )
        check(
            event["feature_age_ns"] == started - candidate["received_ns"]
            and event["feature_age_at_finish_ns"] == finished - candidate["received_ns"]
        )
        expected = (
            "MISSED_SLOT"
            if started - scheduled > DEADLINE
            else "FEATURE_NOT_READY"
            if candidate["completed_ns"] >= started
            else "STALE_FEATURE"
            if started - candidate["received_ns"] > AGE
            else "INSUFFICIENT_DEPTH"
            if not candidate["depth_ok"]
            else "READY"
        )
        age_parts = dict(
            receipt_to_dispatch_ns=candidate["dispatch_ns"] - candidate["received_ns"],
            dispatch_to_processing_ns=candidate["processing_started_ns"] - candidate["dispatch_ns"],
            decode_book_ns=candidate["book_read_ns"] - candidate["processing_started_ns"],
            feature_work_ns=candidate["completed_ns"] - candidate["book_read_ns"],
            completed_cache_wait_ns=started - candidate["completed_ns"],
            decision_service_ns=finished - started,
        )
        check(
            all(value >= 0 for value in age_parts.values())
            and sum(age_parts.values()) == event["feature_age_at_finish_ns"]
        )
    if finished - scheduled > DEADLINE:
        expected = "MISSED_SLOT"
    elif candidate is not None and finished - candidate["received_ns"] > AGE:
        expected = "STALE_FEATURE"
    check(expected == event["status"])
    start_ok = time_eligible(candidate, started)
    values = [
        receipt_eligible(source, scheduled),
        time_eligible(cached_s, scheduled),
        start_ok,
        start_ok and finished - candidate["received_ns"] <= AGE,
        start_ok and finished - candidate["received_ns"] <= AGE and candidate["depth_ok"],
        event["status"] == "READY",
    ]
    stages = {key: int(value) for key, value in zip(STAGES, values)}
    check(stages[STAGES[1]] <= stages[STAGES[0]])
    check(all(stages[STAGES[i + 1]] <= stages[STAGES[i]] for i in (2, 3, 4)))
    check(
        not start_ok
        or receipt_eligible(receipt_index.latest(started, connections, cutover), started)
    )
    check(stages["ready"] == int(stages["depth_qualified"] and finished - scheduled <= DEADLINE))
    return dict(
        scheduled_ns=scheduled,
        started_ns=started,
        finished_ns=finished,
        status=event["status"],
        stages=stages,
        source_frame_at_schedule=None if source is None else source["frame_id"],
        source_age_at_schedule_ns=None if source is None else scheduled - source["received_ns"],
        cache_frame_at_schedule=None if cached_s is None else cached_s["frame_id"],
        actual_candidate_frame=None if candidate is None else candidate["frame_id"],
        actual_candidate_age_at_finish_ns=event["feature_age_at_finish_ns"],
        candidate_age_parts_ns=age_parts,
        lateness_parts_ns=operations.delay(scheduled, started, finished),
    )


def components(counts):
    diff = [counts["recalibrated"][name] - counts["frozen"][name] for name in STAGES]
    parts = [diff[0], *[right - left for left, right in zip(diff, diff[1:])]]
    check(sum(parts) == diff[-1])
    return dict(zip(COMPONENTS, parts))


def region_summary(rows):
    result = dict(
        buckets=len(rows),
        status_counts={},
        stage_counts={},
        lateness_exposure_ns={},
        missed_slot_lateness_exposure_ns={},
    )
    for policy in POLICIES:
        observations = [row["policies"][policy] for row in rows]
        result["status_counts"][policy] = dict(
            sorted(Counter(o["status"] for o in observations).items())
        )
        result["stage_counts"][policy] = {
            name: sum(o["stages"][name] for o in observations) for name in STAGES
        }
        for field, selected in (
            ("lateness_exposure_ns", observations),
            (
                "missed_slot_lateness_exposure_ns",
                [o for o in observations if o["status"] == "MISSED_SLOT"],
            ),
        ):
            result[field][policy] = {
                name: sum(o["lateness_parts_ns"][name] for o in selected)
                for name in (
                    *[kind + "_ns" for kind in OP_KINDS],
                    "unattributed_start_wait_ns",
                    "decision_service_ns",
                )
            }
    result["components"] = components(result["stage_counts"])
    result["ready_difference"] = (
        result["stage_counts"]["recalibrated"]["ready"] - result["stage_counts"]["frozen"]["ready"]
    )
    result["paired_statuses"] = [
        dict(frozen=a, recalibrated=b, count=n)
        for (a, b), n in sorted(
            Counter(
                (row["policies"]["frozen"]["status"], row["policies"]["recalibrated"]["status"])
                for row in rows
            ).items()
        )
    ]
    check(
        sum(result["components"].values()) == result["ready_difference"]
        and sum(row["count"] for row in result["paired_statuses"]) == len(rows)
    )
    return result


def packet_distributions(packets, cutover):
    packets = [p for p in packets if p["received_ns"] >= cutover]
    fields = {
        "receipt_to_dispatch_ns": lambda p: p["dispatch_ns"] - p["received_ns"],
        "dispatch_to_processing_ns": lambda p: p["processing_started_ns"] - p["dispatch_ns"],
        "decode_book_ns": lambda p: p["book_read_ns"] - p["processing_started_ns"],
        "feature_work_ns": lambda p: p["completed_ns"] - p["book_read_ns"],
        "receipt_to_feature_ns": lambda p: p["completed_ns"] - p["received_ns"],
    }
    return {
        kind: {
            name: distribution(fn(p) for p in packets if kind == "all" or p["source_kind"] == kind)
            for name, fn in fields.items()
        }
        for kind in ("all", "snapshot", "update")
    }


def diagnose():
    check(sha256((upstream.PUBLICATION / "result.json").read_bytes()).hexdigest() == INPUT_SHA256)
    verified = upstream.verify(upstream.PUBLICATION)
    check(
        verified["completed_sessions"]
        == verified["completed_reconnects"]
        == verified["timely_candidate_activations"]
        == 18
        and verified["observer_decisions"] == 43200
    )
    all_rows, sessions, source_admissions = [], [], []
    for original in verified["sessions"]:
        sid, batch, leg = [original[k] for k in ("session", "batch", "leg")]
        root = upstream.PUBLICATION / "source" / f"batch-{batch:02d}/source/leg-{leg:02d}"
        frames = trial.read_rows(root / "raw.jsonl.gz")
        dispatch = {row["dispatch_id"]: row for row in trial.read_rows(root / "dispatch.jsonl.gz")}
        meta = trial.l2.decode((root / "metadata-response.json").read_bytes())
        env = trial.l2.decode((root / "metadata-envelope.json").read_bytes())
        conns = trial.l2.decode((root / "connections.json").read_bytes())
        calibration = trial.l2.decode((root / "calibration.json").read_bytes())
        proposal = trial.l2.decode((root / "recalibration.json").read_bytes())
        window = calibration["schedule"]["window_start_ns"]
        cutover = window + 30000000000
        renewals = [
            dict(
                metadata=trial.l2.decode(
                    base64.b64decode(row["event"]["payload_base64"], validate=True)
                ),
                available_ns=row["event"]["available_ns"],
            )
            for row in trial.read_rows(root / "metadata.jsonl.gz")
            if row["used"]
        ]
        receipts, admission = receipt_stream(frames, meta, env, renewals, conns, cutover)
        source_admissions.extend(dict(session=sid, **row) for row in admission)
        source_index = TimeIndex(receipts, "received_ns")
        traces = {
            p: worker_trace(trial.read_rows(root / p / "worker.jsonl.gz"), frames, dispatch, p)
            for p in POLICIES
        }
        packet_indices = {p: TimeIndex(traces[p]["packets"], "completed_ns") for p in POLICIES}
        operations = {p: Operations(traces[p]["operations"]) for p in POLICIES}
        rows = []
        activation = proposal["activation_bucket"]
        check(type(activation) is int and 600 <= activation < 1200)
        for slot in range(1200):
            observations = {
                p: decision_trace(
                    traces[p]["decisions"][slot],
                    source_index,
                    packet_indices[p],
                    operations[p],
                    conns,
                    cutover,
                )
                for p in POLICIES
            }
            for p in POLICIES:
                check(
                    window + slot * INTERVAL
                    <= observations[p]["scheduled_ns"]
                    < window + (slot + 1) * INTERVAL
                )
            if slot < activation:
                check(
                    observations["frozen"]["scheduled_ns"]
                    == observations["recalibrated"]["scheduled_ns"]
                )
            rows.append(
                dict(
                    session=sid,
                    batch=batch,
                    leg=leg,
                    slot=slot,
                    region="pre"
                    if slot < 600
                    else "gap_calibration_lead"
                    if slot < activation
                    else "post_activation",
                    policies=observations,
                )
            )
        regions = {
            scope: region_summary(
                rows
                if scope == "whole"
                else rows[:600]
                if scope == "pre"
                else rows[600:]
                if scope == "post"
                else [row for row in rows if row["region"] == scope]
            )
            for scope in SCOPES
        }
        for p in POLICIES:
            strict_equal(regions["whole"]["status_counts"][p], original["status_counts"][p])
            strict_equal(regions["post"]["status_counts"][p], original["half_counts"][p]["post"])
        check(regions["post"]["ready_difference"] == original["post_ready_difference"])
        post_receipts = [p for p in receipts if p["connection_id"] == conns["reconnected"]]
        check(post_receipts and post_receipts[0]["source_kind"] == "snapshot")
        gaps = [
            b["received_ns"] - a["received_ns"] for a, b in zip(post_receipts, post_receipts[1:])
        ]
        initial_medoid = calibration["calibration"]["receipt_phase_medoid_ns"]
        fitted_medoid = proposal["result"]["calibration"]["receipt_phase_medoid_ns"]
        shift = displacement(fitted_medoid, initial_medoid)
        sessions.append(
            dict(
                session=sid,
                batch=batch,
                leg=leg,
                activation_bucket=activation,
                phase_shift_ns=shift,
                phase_shift_abs_ns=abs(shift),
                initial_receipt_medoid_ns=initial_medoid,
                post_fit_receipt_medoid_ns=fitted_medoid,
                first_new_snapshot_delay_ns=post_receipts[0]["received_ns"] - cutover,
                post_source_cadence_ns=distribution(gaps),
                post_fit_residual_abs_ns=distribution(
                    abs(displacement(p["received_ns"] % INTERVAL, fitted_medoid))
                    for p in post_receipts
                ),
                packet_latencies_ns={
                    p: packet_distributions(traces[p]["packets"], cutover) for p in POLICIES
                },
                decision_timing_ns={
                    p: {
                        "finish_lateness_ns": distribution(
                            o["policies"][p]["finished_ns"] - o["policies"][p]["scheduled_ns"]
                            for o in rows[600:]
                        ),
                        "scheduled_source_age_ns": distribution(
                            [
                                o["policies"][p]["source_age_at_schedule_ns"]
                                for o in rows[600:]
                                if o["policies"][p]["source_age_at_schedule_ns"] is not None
                            ],
                            600,
                        ),
                        "candidate_finish_age_ns": distribution(
                            [
                                o["policies"][p]["actual_candidate_age_at_finish_ns"]
                                for o in rows[600:]
                                if o["policies"][p]["actual_candidate_age_at_finish_ns"] is not None
                            ],
                            600,
                        ),
                    }
                    for p in POLICIES
                },
                regions=regions,
            )
        )
        all_rows.extend(rows)
    regions = {
        scope: region_summary(
            all_rows
            if scope == "whole"
            else [row for row in all_rows if row["slot"] < 600]
            if scope == "pre"
            else [row for row in all_rows if row["slot"] >= 600]
            if scope == "post"
            else [row for row in all_rows if row["region"] == scope]
        )
        for scope in SCOPES
    }
    check(len(all_rows) == 21600 and regions["post"]["buckets"] == 10800)
    check(regions["post"]["ready_difference"] == verified["post_ready_difference"])
    ranked = sorted(
        sessions, key=lambda s: (-s["regions"]["post"]["ready_difference"], s["session"])
    )
    return dict(
        kind=PLAN["kind"],
        retrospective=True,
        input_result_sha256=INPUT_SHA256,
        input_bindings_sha256=upstream.BINDINGS_SHA256,
        declared_buckets=21600,
        observer_decisions=43200,
        post_slots_per_policy=10800,
        regions=regions,
        sessions=sessions,
        top_two_gain_sessions=[s["session"] for s in ranked[:2]],
        original_replication_screen=verified["descriptive_replication_screen"],
        original_ready_screen_passing_batches=verified["ready_screen_passing_batches"],
        original_pooled_deadline_non_worsening=verified["pooled_deadline_non_worsening"],
        bucket_rows=all_rows,
        source_admissions=source_admissions,
        new_market_observations=0,
        thresholds_swept=0,
        new_statistical_inference=False,
        financial_holdout_used=False,
        host_qualified=False,
        clocks_qualified=False,
        production_policy_selected=False,
        account_actions=0,
        deployment_authorized=False,
    )


def main():
    result = diagnose()
    result.pop("bucket_rows")
    result.pop("source_admissions")
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()

"""Offline verification of complete session/cutover calendars and lineage."""

import base64
from collections import Counter
from pathlib import Path

from research.marketdata import phase_recalibration as r
from research.marketdata.phase_recalibration import (
    Engine,
    INTERVAL,
    LIMITS,
    PLAN,
    POLICIES,
    SEGMENTS,
    TOTAL_SLOTS,
    check,
    fingerprint,
    l2,
    methods,
    native,
    read_rows,
    schedule,
    strict_equal,
    shadow,
)
from research.marketdata.phase_stability import phase_diagnostics
from research.marketdata.phase_polling import (
    calibrate as initial_calibrate,
    read_rows as read_clock_rows,
)
from research.marketdata.phase_stability_audit import verify_clock_rows


def empty_leg(leg, outcome):
    return dict(
        leg=leg,
        outcome=outcome,
        status_counts={p: dict(NOT_OBSERVED=TOTAL_SLOTS) for p in POLICIES},
        segment_counts=[
            {p: dict(NOT_OBSERVED=LIMITS["slots"]) for p in POLICIES} for _ in range(SEGMENTS)
        ],
        half_counts={
            p: {name: dict(NOT_OBSERVED=TOTAL_SLOTS // 2) for name in ("pre", "post")}
            for p in POLICIES
        },
        admission=[],
        lifecycle=[],
        cutovers={},
        recovery={},
        controls={},
        proposal=None,
        feature_output_counts={p: 0 for p in POLICIES},
        noncommon_computed_frames=0,
        matched_computed_frames=0,
        exact_feature_matches=0,
        common_source_frames=0,
        metadata_attempts=0,
        metadata_used=0,
        clock_diagnostics=dict(samples=0, periodic_samples=0),
    )


def inspect_leg(root, leg):
    pre = l2.decode((root / "preflight.json").read_bytes())
    if pre["status"] == "FAILED":
        check({p.name for p in root.iterdir()} <= {"preflight.json", "metadata-response.json"})
        return empty_leg(leg, "PREFLIGHT_FAILED")
    strict_equal(pre, dict(status="OK", error_class=None))
    state = l2.decode((root / "status.json").read_bytes())
    check(
        state["outcome"] in ("COMPLETED", "RETAINED_FAILURE")
        and (state["failure_class"] is None) == (state["outcome"] == "COMPLETED")
    )
    strict_equal(state["launch_order"], PLAN["launch_orders"][leg])
    frames = read_rows(root / "raw.jsonl.gz")
    dispatch = read_rows(root / "dispatch.jsonl.gz")
    meta_rows = read_rows(root / "metadata.jsonl.gz")
    check(
        type(state["raw_frames"]) is int
        and state["raw_frames"] == len(frames) <= PLAN["maximum_source_frames"]
    )
    check(type(state["dispatches"]) is int and state["dispatches"] == len(dispatch))
    if state["configured"] is False:
        check(
            state["outcome"] == "RETAINED_FAILURE"
            and not dispatch
            and not (root / "calibration.json").exists()
        )
        return empty_leg(leg, "CALIBRATION_OR_SETUP_FAILED")
    check(state["configured"] is True)
    names = {
        "preflight.json",
        "metadata-response.json",
        "metadata-preflight.json",
        "metadata-envelope.json",
        "status.json",
        "raw.jsonl.gz",
        "dispatch.jsonl.gz",
        "metadata.jsonl.gz",
        "clock.jsonl",
        "calibration.json",
        "connections.json",
        "lifecycle.jsonl.gz",
        *POLICIES,
    }
    proposal_path = root / "recalibration.json"
    proposal = l2.decode(proposal_path.read_bytes()) if proposal_path.exists() else None
    if proposal is not None:
        names.add("recalibration.json")
    check({p.name for p in root.iterdir()} == names)
    meta = l2.decode((root / "metadata-response.json").read_bytes())
    env = l2.decode((root / "metadata-envelope.json").read_bytes())
    first = l2.decode((root / "metadata-preflight.json").read_bytes())
    check(first["status"] == "OK" and first["error_class"] is None)
    check(
        l2.integer(first["request_started_ns"])
        <= l2.integer(first["response_received_ns"])
        <= l2.integer(first["available_ns"])
        == env["available_ns"]
    )
    check(
        base64.b64decode(first["payload_base64"], validate=True)
        == (root / "metadata-response.json").read_bytes()
    )
    connections = l2.decode((root / "connections.json").read_bytes())
    check(
        set(connections) == {"initial", "reconnected"}
        and connections["initial"] == env["clock_id"]
        and connections["initial"] != connections["reconnected"]
    )
    for identity in connections.values():
        native.identifier(identity)
    warmup = l2.integer(state["warmup_start_ns"])
    check(env["available_ns"] <= warmup and state["cutoff_ns"] == warmup + PLAN["warmup_ns"])
    clocks = state["ready_clocks"]
    check(
        set(clocks) == set(POLICIES)
        and all(
            c == dict(clock_implementation=state["clock_implementation"]) for c in clocks.values()
        )
    )
    last = env["available_ns"]
    for i, f in enumerate(frames, 1):
        check(
            type(f["frame_id"]) is int
            and f["frame_id"] == i
            and last <= l2.integer(f["received_ns"])
        )
        last = f["received_ns"]
        check(
            0
            < len(base64.b64decode(f["payload_base64"], validate=True))
            <= LIMITS["maximum_frame_bytes"]
        )
    frozen = l2.decode((root / "calibration.json").read_bytes())
    calibration = initial_calibrate(frames, meta, env, state["cutoff_ns"])
    strict_equal(frozen["calibration"], calibration)
    times = schedule(calibration, frozen["schedule"]["frozen_at_ns"], leg)
    strict_equal(frozen["schedule"], times)
    cutover_ns = times["window_start_ns"] + PLAN["reconnect_offset_ns"]
    lifecycle = read_rows(root / "lifecycle.jsonl.gz")
    check(len(lifecycle) <= 1)
    if state["outcome"] == "COMPLETED":
        check(len(lifecycle) == 1 and lifecycle[0]["status"] == "COMPLETED")
    if lifecycle:
        life = lifecycle[0]
        check(
            life["scheduled_ns"] == cutover_ns
            and life["old_connection_id"] == connections["initial"]
            and life["new_connection_id"] == connections["reconnected"]
        )
        check(life["status"] in ("COMPLETED", "FAILED"))
        check(cutover_ns <= l2.integer(life["close_started_ns"]))
        if life["status"] == "COMPLETED":
            stamps = [
                l2.integer(life[k])
                for k in [
                    "close_started_ns",
                    "close_finished_ns",
                    "connect_started_ns",
                    "connected_ns",
                    "subscription_sent_ns",
                ]
            ]
            check(all(a <= b for a, b in zip(stamps, stamps[1:])) and life["error_class"] is None)
    new_seen = False
    for f in frames:
        check(f["connection_id"] in connections.values())
        if f["connection_id"] == connections["reconnected"]:
            new_seen = True
            check(
                lifecycle
                and lifecycle[0]["status"] == "COMPLETED"
                and f["received_ns"] >= lifecycle[0]["subscription_sent_ns"]
            )
        else:
            check(not new_seen)
            if lifecycle:
                check(f["received_ns"] <= lifecycle[0]["close_started_ns"])
    check(len(meta_rows) <= PLAN["metadata_requests"])
    used = {}
    unused = False
    for i, row in enumerate(meta_rows, 1):
        e = row["event"]
        check(type(e["metadata_id"]) is int and e["metadata_id"] == i and type(row["used"]) is bool)
        check(e["scheduled_ns"] == env["available_ns"] + i * PLAN["metadata_refresh_interval_ns"])
        check(l2.integer(e["available_ns"]) >= e["scheduled_ns"])
        check(e["status"] in ("OK", "FAILED"))
        if e["status"] == "OK":
            check(
                e["error_class"] is None
                and e["scheduled_ns"]
                <= l2.integer(e["request_started_ns"])
                <= l2.integer(e["response_received_ns"])
                <= e["available_ns"]
            )
            body = base64.b64decode(e["payload_base64"], validate=True)
            check(len(body) <= 1000000)
            native.metadata(l2.decode(body))
        else:
            check(type(e["error_class"]) is str and row["used"] is False)
        if row["used"]:
            check(not unused and e["status"] == "OK")
            used[i] = e
        else:
            unused = True
    history = {0: dict(metadata=meta, available_ns=env["available_ns"])}
    history.update(
        {
            i: dict(
                metadata=l2.decode(base64.b64decode(e["payload_base64"])),
                available_ns=e["available_ns"],
            )
            for i, e in used.items()
        }
    )
    if proposal is not None:
        check(lifecycle and lifecycle[0]["status"] == "COMPLETED")
        check(proposal["result"]["earliest_ns"] == lifecycle[0]["subscription_sent_ns"])
        r.validate_proposal(proposal, frames, history, env, connections, times["window_start_ns"])
    if state["outcome"] == "COMPLETED":
        check(proposal is not None)
    phase_seen = False
    wire_count = 0
    metadata_seen = set()
    for i, sent in enumerate(dispatch, 1):
        check(
            type(sent["dispatch_id"]) is int
            and sent["dispatch_id"] == i
            and sent["event_type"] in ("wire", "metadata", "phase")
        )
        sid = sent["source_id"]
        if sent["event_type"] == "wire":
            wire_count += 1
            check(type(sid) is int and sid == wire_count <= len(frames))
            available = frames[sid - 1]["received_ns"]
        elif sent["event_type"] == "phase":
            check(not phase_seen and type(sid) is int and sid == 1 and proposal is not None)
            phase_seen = True
            available = proposal["frozen_at_ns"]
        else:
            check(type(sid) is int and sid in used and sid not in metadata_seen)
            metadata_seen.add(sid)
            available = used[sid]["available_ns"]
        order = list(POLICIES if i % 2 else reversed(POLICIES))
        strict_equal(sent["dispatch_order"], order)
        check(set(sent["dispatch_started_ns"]) <= set(POLICIES))
        check(
            all(
                l2.integer(at) >= max(available, times["frozen_at_ns"])
                for at in sent["dispatch_started_ns"].values()
            )
        )
        check(sent["accepted"] == order[: len(sent["accepted"])])
        if state["outcome"] == "COMPLETED":
            strict_equal(sent["accepted"], order)
    if state["outcome"] == "COMPLETED":
        check(wire_count == len(frames) and metadata_seen == set(used) and phase_seen)
    decisions, outputs, details = {}, {}, {}
    source_receipts = None
    admission = {f["frame_id"]: {} for f in frames}
    recovery = {}
    cutovers = {}
    controls = {}
    half_counts = {}
    first_snapshot = next(
        (
            f
            for f in frames
            if f["connection_id"] == connections["reconnected"]
            and l2.decode(base64.b64decode(f["payload_base64"], validate=True)).get("action")
            == "snapshot"
        ),
        None,
    )
    for p in POLICIES:
        directory = root / p
        check({f.name for f in directory.iterdir()} == {"worker.jsonl.gz", "status.json"})
        status = l2.decode((directory / "status.json").read_bytes())
        anchor = times["anchors_ns"][p]
        check(
            status["anchor_ns"] == anchor
            and status["clock_implementation"] == state["clock_implementation"]
        )
        check(
            status["outcome"] in ("COMPLETED", "RETAINED_FAILURE")
            and (status["failure_class"] is None) == (status["outcome"] == "COMPLETED")
        )
        engine = Engine(meta, env, connections, cutover_ns)
        calendar = r.Calendar(times["window_start_ns"], times["initial_offset_ns"], p)
        prefix = []
        worker_history = {0: history[0]}
        events, outputs[p], processed = [], {}, {}
        count = event_count = 0
        suffix = False
        halted = False
        renewals = []
        for row in read_rows(directory / "worker.jsonl.gz"):
            if row["kind"] == "cutover":
                check(not suffix and not halted and p not in cutovers)
                e = row["event"]
                engine.now = iter(e[k] for k in ["started_ns", "finished_ns"]).__next__
                strict_equal(e, engine.cutover())
                cutovers[p] = e
                continue
            if row["kind"] in ("processed", "renewed", "control_rejected", "recalibrated"):
                check(not suffix and not halted and row["dispatch_id"] == event_count + 1)
                event_count += 1
                check(event_count <= len(dispatch))
                sent = dispatch[event_count - 1]
                check(p in sent["dispatch_started_ns"])
                if row["kind"] == "processed":
                    count += 1
                    check(
                        sent["event_type"] == "wire"
                        and row["frame_id"] == sent["source_id"] == count <= len(frames)
                    )
                    f, e = frames[count - 1], row["event"]
                    check(e["processing_started_ns"] >= sent["dispatch_started_ns"][p])
                    engine.now = iter(
                        e[k] for k in ["processing_started_ns", "book_read_ns", "completed_ns"]
                    ).__next__
                    strict_equal(
                        e,
                        engine.wire(
                            base64.b64decode(f["payload_base64"], validate=True),
                            received_ns=f["received_ns"],
                            connection_id=f["connection_id"],
                        ),
                    )
                    prefix.append(f)
                    processed[count] = e
                    admission[count][p] = dict(
                        status=e["receipt"]["status"], computed=e["feature_packet"] is not None
                    )
                    if (
                        f["connection_id"] == connections["reconnected"]
                        and e["feature_packet"] is not None
                        and p not in recovery
                    ):
                        check(
                            l2.decode(base64.b64decode(f["payload_base64"], validate=True))[
                                "action"
                            ]
                            == "snapshot"
                        )
                        recovery[p] = dict(
                            frame_id=count,
                            received_ns=f["received_ns"],
                            completed_ns=e["completed_ns"],
                            cutover_to_complete_ns=e["completed_ns"] - cutover_ns,
                        )
                    if e["receipt"]["status"] == "REJECTED":
                        check(status["outcome"] == "RETAINED_FAILURE")
                        halted = True
                    if e["feature_packet"] is not None:
                        outputs[p][count] = native.encoded(e["feature_packet"]["values"])
                elif row["kind"] == "recalibrated":
                    check(
                        sent["event_type"] == "phase"
                        and row["proposal_id"] == sent["source_id"] == 1
                    )
                    e = row["event"]
                    check(
                        e["started_ns"] >= max(sent["dispatch_started_ns"][p], engine.last_finished)
                    )
                    r.validate_proposal(
                        proposal, prefix, worker_history, env, connections, calendar.window
                    )
                    strict_equal(
                        e, calendar.accept(proposal, len(events), e["started_ns"], e["finished_ns"])
                    )
                    engine.last_finished = e["finished_ns"]
                    check(p not in controls)
                    controls[p] = e
                else:
                    check(
                        sent["event_type"] == "metadata" and row["metadata_id"] == sent["source_id"]
                    )
                    m = used[row["metadata_id"]]
                    body = l2.decode(base64.b64decode(m["payload_base64"], validate=True))
                    if row["kind"] == "control_rejected":
                        check(
                            status["outcome"] == "RETAINED_FAILURE"
                            and sent["dispatch_started_ns"][p]
                            <= row["started_ns"]
                            <= row["finished_ns"]
                        )
                        engine.now = iter([row["started_ns"], row["finished_ns"]]).__next__
                        try:
                            engine.renew(body, m["available_ns"], m["metadata_id"])
                        except Exception as error:
                            check(type(error).__name__ == row["error_class"])
                        else:
                            check(False)
                        halted = True
                    else:
                        e = row["event"]
                        check(e["processing_started_ns"] >= sent["dispatch_started_ns"][p])
                        engine.now = iter(
                            e[k] for k in ["processing_started_ns", "completed_ns"]
                        ).__next__
                        strict_equal(e, engine.renew(body, m["available_ns"], m["metadata_id"]))
                        worker_history[m["metadata_id"]] = history[m["metadata_id"]]
                        renewals.append(e)
            else:
                slot = len(events)
                check(
                    slot < TOTAL_SLOTS
                    and type(row["global_slot"]) is int
                    and row["global_slot"] == slot
                    and row["segment"] == slot // LIMITS["slots"]
                )
                scheduled = calendar.at(slot)
                e = row["event"]
                if row["kind"] == "unobserved":
                    suffix = True
                    check(status["outcome"] == "RETAINED_FAILURE")
                    strict_equal(e, shadow.unobserved(slot % LIMITS["slots"], scheduled))
                else:
                    check(row["kind"] == "decision" and not suffix and not halted)
                    engine.now = iter(e[k] for k in ["started_ns", "finished_ns"]).__next__
                    strict_equal(e, engine.decision(slot % LIMITS["slots"], scheduled))
                check(
                    times["window_start_ns"] + slot * INTERVAL
                    <= scheduled
                    < times["window_start_ns"] + (slot + 1) * INTERVAL
                )
                events.append(e)
        check(
            len(events) == TOTAL_SLOTS
            and status["processed_frames"] == count
            and status["processed_dispatches"] == event_count
        )
        if status["outcome"] == "COMPLETED":
            check(
                count == len(frames)
                and event_count == len(dispatch)
                and p in cutovers
                and engine.cutover_done
            )
            check(p in recovery and p in controls)
        if p in recovery:
            first_ready = next(
                (e for e in events[TOTAL_SLOTS // 2 :] if e["status"] == "READY"), None
            )
            recovery[p]["first_post_ready_started_ns"] = (
                None if first_ready is None else first_ready["started_ns"]
            )
            recovery[p]["cutover_to_first_ready_ns"] = (
                None if first_ready is None else first_ready["started_ns"] - cutover_ns
            )
            recovery[p]["post_slots_before_snapshot_receipt"] = sum(
                e["scheduled_ns"] < recovery[p]["received_ns"] for e in events[TOTAL_SLOTS // 2 :]
            )
        decisions[p] = events
        half_counts[p] = {
            name: dict(sorted(Counter(e["status"] for e in events[lo:hi]).items()))
            for name, lo, hi in [
                ("pre", 0, TOTAL_SLOTS // 2),
                ("post", TOTAL_SLOTS // 2, TOTAL_SLOTS),
            ]
        }
        details[p] = dict(outcome=status["outcome"], renewal_count=len(renewals))
        if source_receipts is None:
            source_receipts = processed
    common = set.intersection(*(set(outputs[p]) for p in POLICIES))
    equal = sum(len({outputs[p][i] for p in POLICIES}) == 1 for i in common)
    clocks = read_clock_rows(root / "clock.jsonl")
    clock_diagnostics = verify_clock_rows(
        clocks, warmup, times["source_deadline_ns"], state["outcome"] == "COMPLETED"
    )
    return dict(
        leg=leg,
        outcome="COMPLETED"
        if state["outcome"] == "COMPLETED"
        and all(d["outcome"] == "COMPLETED" for d in details.values())
        else "RETAINED_FAILURE",
        status_counts={
            p: dict(sorted(Counter(e["status"] for e in decisions[p]).items())) for p in POLICIES
        },
        segment_counts=[
            {
                p: dict(
                    sorted(
                        Counter(
                            e["status"]
                            for e in decisions[p][i * LIMITS["slots"] : (i + 1) * LIMITS["slots"]]
                        ).items()
                    )
                )
                for p in POLICIES
            }
            for i in range(SEGMENTS)
        ],
        bucket_statuses={p: [e["status"] for e in decisions[p]] for p in POLICIES},
        calibration=calibration,
        proposal=proposal,
        controls=controls,
        schedule=times,
        policy_details=details,
        common_source_frames=len(frames),
        matched_computed_frames=len(common),
        exact_feature_matches=equal,
        phase_diagnostics=phase_diagnostics(
            frames, source_receipts, times["window_start_ns"], calibration
        ),
        metadata_attempts=len(meta_rows),
        metadata_used=len(used),
        clock_diagnostics=clock_diagnostics,
        connections=connections,
        lifecycle=lifecycle,
        cutovers=cutovers,
        recovery=recovery,
        first_new_snapshot_received_ns=None
        if first_snapshot is None
        else first_snapshot["received_ns"],
        half_counts=half_counts,
        feature_output_counts={p: len(outputs[p]) for p in POLICIES},
        noncommon_computed_frames=len(set.union(*(set(outputs[p]) for p in POLICIES)) - common),
        admission=[
            dict(
                frame_id=f["frame_id"],
                connection_id=f["connection_id"],
                received_ns=f["received_ns"],
                policies=admission[f["frame_id"]],
            )
            for f in frames
        ],
    )


def inspect(root):
    root = Path(root)
    before = fingerprint(root)
    check(
        {p.name for p in root.iterdir()}
        == {"plan.json", "methods.json", *[f"leg-{i:02d}" for i in range(PLAN["legs"])]}
    )
    strict_equal(l2.decode((root / "plan.json").read_bytes()), PLAN)
    strict_equal(l2.decode((root / "methods.json").read_bytes()), methods())
    legs = [inspect_leg(root / f"leg-{i:02d}", i) for i in range(PLAN["legs"])]
    check(fingerprint(root) == before)
    counts = {
        p: dict(sorted(sum((Counter(leg["status_counts"][p]) for leg in legs), Counter()).items()))
        for p in POLICIES
    }
    halves = {
        name: {
            p: dict(
                sorted(
                    sum((Counter(leg["half_counts"][p][name]) for leg in legs), Counter()).items()
                )
            )
            for p in POLICIES
        }
        for name in ["pre", "post"]
    }
    segments = [
        {
            p: dict(
                sorted(
                    sum((Counter(leg["segment_counts"][i][p]) for leg in legs), Counter()).items()
                )
            )
            for p in POLICIES
        }
        for i in range(SEGMENTS)
    ]
    parity = all(
        leg["outcome"] == "COMPLETED"
        and leg["matched_computed_frames"] == leg["exact_feature_matches"]
        for leg in legs
    )
    timely = all(leg["controls"].get("recalibrated", {}).get("applied", False) for leg in legs)
    wins = sum(
        leg["half_counts"]["recalibrated"]["post"].get("READY", 0)
        > leg["half_counts"]["frozen"]["post"].get("READY", 0)
        for leg in legs
    )
    post = (
        parity
        and timely
        and wins >= 4
        and halves["post"]["recalibrated"].get("READY", 0)
        > halves["post"]["frozen"].get("READY", 0)
    )
    deadline = parity and halves["post"]["recalibrated"].get("MISSED_SLOT", 0) <= halves["post"][
        "frozen"
    ].get("MISSED_SLOT", 0)
    return dict(
        kind=PLAN["kind"],
        source_files_sha256=before,
        legs=legs,
        status_counts=counts,
        half_counts=halves,
        segments=segments,
        declared_buckets=PLAN["legs"] * TOTAL_SLOTS,
        observer_decisions=PLAN["legs"] * TOTAL_SLOTS * len(POLICIES),
        matched_computed_frames=sum(leg["matched_computed_frames"] for leg in legs),
        exact_feature_matches=sum(leg["exact_feature_matches"] for leg in legs),
        noncommon_computed_frames=sum(leg["noncommon_computed_frames"] for leg in legs),
        timely_candidate_activations=sum(
            leg["controls"].get("recalibrated", {}).get("applied", False) for leg in legs
        ),
        post_ready_winning_sessions=wins,
        descriptive_deadline_non_worsening_screen=deadline,
        descriptive_post_reconnect_screen=post,
        planned_reconnects=PLAN["legs"],
        completed_reconnects=sum(
            bool(leg["lifecycle"]) and leg["lifecycle"][0]["status"] == "COMPLETED" for leg in legs
        ),
        phase_recalibrations_during_evaluation=sum(
            leg["controls"].get("recalibrated", {}).get("applied", False) for leg in legs
        ),
        identical_scheduled_timestamps=False,
        timing_limits={
            k: LIMITS[k] for k in ["interval_ns", "maximum_lateness_ns", "maximum_feature_age_ns"]
        },
        metadata_age_limit_ns=PLAN["metadata_age_limit_ns"],
        metadata_attempts=sum(leg["metadata_attempts"] for leg in legs),
        metadata_used=sum(leg["metadata_used"] for leg in legs),
        clocks_qualified=False,
        host_qualified=False,
        statistical_inference_performed=False,
        new_financial_holdout=False,
        production_policy_selected=False,
        economic_outcomes_computed=0,
        account_actions=0,
        deployment_authorized=False,
        scope="Six fresh paired same-host sessions, preannounced +30s reconnect, one bounded causal phase proposal; frozen worker validates the same control without applying it. Every original bucket remains, including outage, calibration, activation lead and fallback. A single transition changes inter-poll spacing, never bucket count or 5/20ms gates. Conditional feature parity exposes all admissions. No unannounced outage, qualified host, inference, economic result or production promotion is established.",
    )

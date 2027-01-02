"""Exact four-arm worker replay, rebuilding prefix evidence from native events.

This is an engineering audit, not evidence that the prospective study has run.
"""

import base64
from collections import Counter
from research.marketdata import four_arm_capture as r
from research.marketdata import execution_prefix as packets
from research.marketdata import execution_eligibility as execution
from research.marketdata.phase_cutover_audit import load, handshake_check, controls_from_lifecycle
from research.marketdata.phase_stability_audit import verify_clock_rows

check, strict_equal = r.check, r.strict_equal


def worker(
    path,
    policy,
    meta,
    env,
    connections,
    frozen,
    frames,
    dispatch,
    renewals,
    proposal,
    control_specs,
):
    engine = r.Engine(meta, env, connections, frozen["window_start_ns"] + 30000000000)
    calendar = r.Calendar(frozen["window_start_ns"], frozen["initial_offset_ns"], policy)
    ledger = packets.PrefixLedger(policy, env["clock_id"])
    events = []
    outputs = {}
    prefix = []
    history = {0: dict(metadata=meta, available_ns=env["available_ns"])}
    controls = []
    ineligible_computations = 0
    wire_id = 0
    dispatch_id = 0
    suffix = False
    halted = False
    control_id = 0
    feedback = []
    phase_events = []
    pending = None
    rows = r.read_rows(path / policy / "worker.jsonl.gz")
    status = load(path / policy / "status.json")
    check(status["anchor_ns"] == frozen["anchors_ns"][policy])
    for row in rows:
        kind = row["kind"]
        event = row.get("event", row)
        if pending is not None:
            check(kind == "deadline_feedback")
        if kind == "deadline_feedback":
            check(pending is not None and not suffix and not halted)
            previous_event, previous_slot = pending
            strict_equal(
                event,
                calendar.feedback(
                    previous_event,
                    previous_slot,
                    len(events),
                    event["started_ns"],
                    event["finished_ns"],
                ),
            )
            engine.last_finished = event["finished_ns"]
            feedback.append(event)
            pending = None
        elif kind == "cutover":
            check(not suffix)
            engine.now = iter([event["started_ns"], event["finished_ns"]]).__next__
            strict_equal(engine.cutover(), event)
        elif kind in ("decision", "unobserved"):
            slot = len(events)
            check(slot < 1200 and row["global_slot"] == slot and row["segment"] == slot // 200)
            scheduled = calendar.at(slot)
            if kind == "unobserved":
                check(status["outcome"] == "RETAINED_FAILURE")
                suffix = True
                strict_equal(event, r.shadow.unobserved(slot % 200, scheduled))
            else:
                check(not suffix and not halted)
                engine.now = iter([event["started_ns"], event["finished_ns"]]).__next__
                strict_equal(engine.decision(slot % 200, scheduled), event)
            check(
                frozen["window_start_ns"] + slot * 50000000
                <= scheduled
                < frozen["window_start_ns"] + (slot + 1) * 50000000
            )
            if kind == "decision":
                ledger.decision(slot, event)
            events.append(event)
            if kind == "decision" and calendar.feedback_due(event, slot):
                pending = (event, slot)
        else:
            check(not suffix and not halted and row["dispatch_id"] == dispatch_id + 1)
            dispatch_id += 1
            sent = dispatch[dispatch_id - 1]
            check(policy in sent["accepted"])
            lower = sent["dispatch_started_ns"][policy]
            if kind == "processed":
                wire_id += 1
                check(
                    sent["event_type"] == "wire" and sent["source_id"] == row["frame_id"] == wire_id
                )
                frame = frames[wire_id - 1]
                check(lower <= event["processing_started_ns"] and frame["received_ns"] <= lower)
                engine.now = iter(
                    [event[k] for k in ("processing_started_ns", "book_read_ns", "completed_ns")]
                ).__next__
                strict_equal(
                    event,
                    engine.wire(
                        base64.b64decode(frame["payload_base64"], validate=True),
                        received_ns=frame["received_ns"],
                        connection_id=frame["connection_id"],
                    ),
                )
                ledger.wire(wire_id, event)
                prefix.append(frame)
                if event["receipt"]["status"] == "REJECTED":
                    check(status["outcome"] == "RETAINED_FAILURE")
                    halted = True
                if event["feature_packet"] is not None:
                    outputs[wire_id] = r.native.encoded(event["feature_packet"]["values"])
                    ineligible_computations += not event["decision_eligible"]
            elif kind == "renewed":
                check(sent["event_type"] == "metadata")
                rid = sent["source_id"]
                update = renewals[rid]
                check(lower <= event["processing_started_ns"] and update["available_ns"] <= lower)
                engine.now = iter([event["processing_started_ns"], event["completed_ns"]]).__next__
                strict_equal(event, engine.renew(update["metadata"], update["available_ns"], rid))
                history[rid] = update
            elif kind == "control_rejected":
                check(sent["event_type"] == "metadata" and status["outcome"] == "RETAINED_FAILURE")
                rid = sent["source_id"]
                update = renewals[rid]
                check(lower <= row["started_ns"] <= row["finished_ns"])
                engine.now = iter([row["started_ns"], row["finished_ns"]]).__next__
                try:
                    engine.renew(update["metadata"], update["available_ns"], rid)
                except Exception as error:
                    check(type(error).__name__ == row["error_class"])
                else:
                    check(False)
                halted = True
            elif kind == "transport":
                check(sent["event_type"] == "transport" and sent["source_id"] == control_id + 1)
                spec = control_specs[control_id]
                control_id += 1
                control = event["control"]
                check(
                    control["era"] == spec["era"]
                    and control["reason"] == spec["reason"]
                    and control["connection_id"] == spec["connection_id"]
                )
                check(
                    spec["lower"] <= control["available_ns"] <= spec["upper"]
                    and control["available_ns"] <= lower <= event["started_ns"]
                )
                engine.now = iter([event["started_ns"], event["finished_ns"]]).__next__
                strict_equal(event, engine.recover(control))
                controls.append(control)
            elif kind == "recalibrated":
                check(
                    sent["event_type"] == "phase"
                    and sent["source_id"] == 1
                    and lower <= event["started_ns"]
                )
                check(proposal is not None and proposal["frozen_at_ns"] <= lower)
                r.validate_proposal(proposal, prefix, history, env, connections, calendar.window)
                check(row["proposal_id"] == sent["source_id"])
                check(engine.last_finished <= event["started_ns"])
                exported = r.l2.integer(row["exported_ns"])
                assessment_started = r.l2.integer(row["assessment_started_ns"])
                check(event["started_ns"] <= exported <= assessment_started <= event["finished_ns"])
                schedule = dict(
                    window_start_ns=calendar.window, initial_offset_ns=calendar.initial_offset
                )
                packet = ledger.export(proposal, schedule, exported)
                strict_equal(packet, row["prefix_packet"])
                calendar.assess(proposal)
                score = execution.assess(packet, proposal, schedule)
                strict_equal(score, row["execution_assessment"])
                calendar.prepare_control(proposal, len(events), score, assessment_started)
                strict_equal(
                    event,
                    calendar.accept_control(
                        proposal,
                        len(events),
                        event["started_ns"],
                        event["finished_ns"],
                        score,
                        assessment_started,
                    ),
                )
                phase_events.append(event)
                engine.last_finished = event["finished_ns"]
            else:
                check(False)
    check(
        pending is None
        and len(events) == 1200
        and wire_id == status["processed_frames"]
        and dispatch_id == status["processed_dispatches"]
    )
    if status["outcome"] == "COMPLETED":
        check(
            wire_id == len(frames)
            and dispatch_id == len(dispatch)
            and control_id == len(control_specs)
        )
    return events, outputs, controls, status, phase_events, feedback, ineligible_computations


def attempt(path, session):
    """Audit a capture attempt without dropping missing or gap buckets."""
    check(type(session) is int and 0 <= session < 24)
    empty = dict(
        session=session,
        batch=session // 8,
        outcome="INCOMPLETE",
        failure_class=None,
        feature_parity=False,
        forecast=dict(status="UNAVAILABLE"),
        post_ready_difference=0,
        post_receipt_opportunity_difference=None,
        half_counts={p: {h: dict(NOT_OBSERVED=600) for h in ("pre", "post")} for p in r.POLICIES},
        connections=[],
        handshakes=[],
        lifecycle=[],
        matched=0,
        exact=0,
        noncommon=0,
        noncommon_details=[],
        clock_diagnostics=dict(samples=0, periodic_samples=0, ntp_available_samples=0),
        phase_controls={},
        ineligible_computations={p: 0 for p in r.POLICIES},
        deadline_feedback={},
        rows=[dict(slot=i, policies={p: "NOT_OBSERVED" for p in r.POLICIES}) for i in range(1200)],
    )
    if not (path / "preflight.json").exists():
        check(False)
    pre = load(path / "preflight.json")
    if pre["status"] != "OK":
        empty["failure_class"] = pre.get("error_class", "PREFLIGHT_FAILED")
        return empty
    state = load(path / "status.json")
    empty["failure_class"] = state["failure_class"]
    handshakes = r.read_rows(path / "handshakes.jsonl.gz")
    groups = handshake_check(handshakes)
    lifecycle = r.read_rows(path / "lifecycle.jsonl.gz")
    calibration_path = path / "calibration.json"
    known_deadline = (
        load(calibration_path)["schedule"]["source_deadline_ns"]
        if calibration_path.exists()
        else None
    )
    specs = controls_from_lifecycle(lifecycle, groups, known_deadline)
    empty.update(handshakes=handshakes, lifecycle=lifecycle)
    connections = load(path / "connections.json")
    empty["connections"] = sorted(
        set(connections.values()) | {x["new_connection_id"] for x in lifecycle}
    )
    check(set(state["ready_clocks"]) == set(r.POLICIES))
    check(
        all(
            v == dict(clock_implementation=state["clock_implementation"])
            for v in state["ready_clocks"].values()
        )
    )
    for policy in r.POLICIES:
        check(
            load(path / policy / "status.json")["clock_implementation"]
            == state["clock_implementation"]
        )
    if not state["configured"]:
        return empty
    meta = load(path / "metadata-response.json")
    env = load(path / "metadata-envelope.json")
    first = load(path / "metadata-preflight.json")
    check(
        first["available_ns"] == env["available_ns"]
        and base64.b64decode(first["payload_base64"], validate=True)
        == (path / "metadata-response.json").read_bytes()
    )
    frames = r.read_rows(path / "raw.jsonl.gz")
    dispatch = r.read_rows(path / "dispatch.jsonl.gz")
    check(state["raw_frames"] == len(frames) and state["dispatches"] == len(dispatch))
    previous = env["available_ns"]
    for i, frame in enumerate(frames, 1):
        check(
            type(frame["frame_id"]) is int
            and frame["frame_id"] == i
            and previous <= r.l2.integer(frame["received_ns"])
        )
        previous = frame["received_ns"]
        check(frame["connection_id"] in empty["connections"])
    for i, sent in enumerate(dispatch, 1):
        order = r.dispatch_order(i, session)
        check(
            sent["dispatch_id"] == i
            and sent["dispatch_order"] == order
            and sent["accepted"] == order[: len(sent["accepted"])]
        )
    fit = load(path / "calibration.json")
    frozen = fit["schedule"]
    leg = session
    strict_equal(fit["calibration"], r.prior.short.calibrate(frames, meta, env, state["cutoff_ns"]))
    strict_equal(frozen, r.schedule(fit["calibration"], frozen["frozen_at_ns"], leg))
    check(state["launch_order"] == r.PLAN["launch_orders"][leg])
    renewals = {}
    for row in r.read_rows(path / "metadata.jsonl.gz"):
        if row["used"]:
            update = row["event"]
            check(update["status"] == "OK")
            renewals[update["metadata_id"]] = dict(
                metadata=r.l2.decode(base64.b64decode(update["payload_base64"], validate=True)),
                available_ns=update["available_ns"],
            )
    proposal = load(path / "recalibration.json") if (path / "recalibration.json").exists() else None
    results = {
        p: worker(
            path, p, meta, env, connections, frozen, frames, dispatch, renewals, proposal, specs
        )
        for p in r.POLICIES
    }
    for p in r.POLICIES:
        strict_equal(results["frozen"][2], results[p][2])
    complete = state["outcome"] == "COMPLETED" and all(
        results[p][3]["outcome"] == "COMPLETED" for p in r.POLICIES
    )
    diagnostics = verify_clock_rows(
        r.prior.short.read_rows(path / "clock.jsonl"),
        state["warmup_start_ns"],
        frozen["source_deadline_ns"],
        complete,
    )
    sets = [set(results[p][1]) for p in r.POLICIES]
    common = set.intersection(*sets)
    exact = sum(
        all(results[p][1][i] == results["frozen"][1][i] for p in r.POLICIES) for i in common
    )
    noncommon = len(set.union(*sets) - common)
    empty.update(
        outcome="COMPLETED" if complete else "INCOMPLETE",
        feature_parity=exact == len(common) and noncommon == 0,
        matched=len(common),
        exact=exact,
        noncommon=noncommon,
        clock_diagnostics=diagnostics,
        half_counts={
            p: {
                h: dict(Counter(e["status"] for e in results[p][0][lo:hi]))
                for h, lo, hi in (("pre", 0, 600), ("post", 600, 1200))
            }
            for p in r.POLICIES
        },
        phase_controls={p: results[p][4] for p in r.POLICIES},
        deadline_feedback={p: results[p][5] for p in r.POLICIES},
        ineligible_computations={p: results[p][6] for p in r.POLICIES},
        rows=[
            dict(slot=i, policies={p: results[p][0][i]["status"] for p in r.POLICIES})
            for i in range(1200)
        ],
    )
    return empty


def verify_qualification(root):
    """Require the exact pre-capture method/plan manifest before source audit."""
    root = r.Path(root)
    manifest = load(root / "manifest.json")
    check(manifest["purpose"] == "ENGINEERING_QUALIFICATION_ONLY")
    check(manifest["study_started"] is False and manifest["capture_ready"] is False)
    check(manifest["orders_enabled"] is False)
    strict_equal(manifest["plan"], r.PLAN)
    strict_equal(manifest["methods"], r.methods())
    status = load(root / "qualification-status.json")
    check(status["stopped"] is True and not status["timed_out"] and status["exitcode"] == 0)
    check(status["original_slots_per_arm"] == 1200)
    check(status["study_started"] is False and status["capture_ready"] is False)
    return attempt(root / "source", manifest["attempt"])

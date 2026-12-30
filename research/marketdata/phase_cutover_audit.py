"""Exact event replay for the FIFO cutover three-arm deadline-guard trial."""

import base64
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from research.marketdata import phase_cutover_capture as r, phase_prediction_audit as scoring
from research.marketdata.phase_stability_audit import verify_clock_rows

check, strict_equal = r.check, r.strict_equal


def load(path):
    return r.l2.decode(Path(path).read_bytes())


def handshake_check(rows):
    groups = []
    for row in rows:
        check(row["started_ns"] <= row["finished_ns"])
        check(
            set(row)
            <= {
                "kind",
                "phase",
                "attempt",
                "started_ns",
                "finished_ns",
                "status",
                "error_class",
                "http_status",
                "retry_after_seconds",
                "delay_seconds",
                "retry",
                "subscription_sent_ns",
                "retry_after_supported",
            }
        )
        if row["attempt"] == 0:
            groups.append([])
        check(groups and row["attempt"] == len(groups[-1]) and row["attempt"] < 3)
        if groups[-1]:
            prev = groups[-1][-1]
            check(prev["retry"] is True and prev["phase"] == row["phase"])
            check(row["started_ns"] >= prev["finished_ns"] + int(prev["delay_seconds"] * 1e9))
        if row["status"] == "CONNECTED":
            check(row["started_ns"] <= row["subscription_sent_ns"] <= row["finished_ns"])
            check(row["retry"] is False and row["error_class"] is None)
        else:
            check(row["status"] == "FAILED" and type(row["error_class"]) is str)
            if row["retry"]:
                check(row["attempt"] < 2 and row["http_status"] not in (401, 403, 404))
                check(
                    row["http_status"] in r.transport.POLICY["retryable_http"]
                    or row["error_class"]
                    in (
                        "TimeoutError",
                        "ConnectionError",
                        "ConnectionResetError",
                        "ConnectionAbortedError",
                        "BrokenPipeError",
                        "WebSocketTimeoutException",
                    )
                )
                check(row.get("retry_after_supported", True))
                ra = row["retry_after_seconds"]
                check(ra is None or 0 <= ra <= 10)
                check(
                    row["delay_seconds"]
                    == max(r.transport.POLICY["backoff_seconds"][row["attempt"]], ra or 0)
                )
        groups[-1].append(row)
    return groups


def controls_from_lifecycle(lifecycle, groups, deadline=None):
    check(lifecycle and lifecycle[0]["reason"] == "INITIAL")
    group_index = 0
    controls = []
    post = False
    recoveries = 0
    seen = set()
    for i, event in enumerate(lifecycle):
        attempts = []
        if (
            group_index < len(groups)
            and groups[group_index][0]["started_ns"] <= event["finished_ns"]
        ):
            attempts = groups[group_index]
            group_index += 1
        bound = event["started_ns"] + 15000000000 if i == 0 else deadline
        if not attempts:
            check(
                i > 0
                and bound is not None
                and event["finished_ns"] >= bound
                and event["status"] == "FAILED"
            )
            check(event["subscription_sent_ns"] is None)
            era = "post" if post or event["reason"] == "PLANNED" else "initial"
            controls.append(
                dict(
                    event=event,
                    era=era,
                    reason="DISCONNECT",
                    connection_id=None,
                    lower=event["started_ns"],
                    upper=event["started_ns"],
                )
            )
            if event["reason"] == "PLANNED":
                check(not post)
                post = True
            else:
                recoveries += 1
            continue
        if bound is not None:
            check(all(a["started_ns"] < bound for a in attempts))
        if attempts[-1]["retry"]:
            check(
                bound is not None and event["finished_ns"] >= bound and event["status"] == "FAILED"
            )
        check(event["reason"] == attempts[0]["phase"])
        check(
            event["started_ns"]
            <= attempts[0]["started_ns"]
            <= attempts[-1]["finished_ns"]
            <= event["finished_ns"]
        )
        success = attempts[-1]["status"] == "CONNECTED"
        check((event["status"] == "CONNECTED") == success)
        if success:
            check(event["subscription_sent_ns"] == attempts[-1]["subscription_sent_ns"])
            check(event["new_connection_id"] not in seen)
            seen.add(event["new_connection_id"])
        else:
            check(event["subscription_sent_ns"] is None)
        if event["reason"] == "PLANNED":
            check(not post)
            post = True
        elif i:
            check(event["reason"] in ("UPGRADE_64008", "PEER_CLOSED"))
            recoveries += 1
        if i:
            era = "post" if post else "initial"
            controls.append(
                dict(
                    event=event,
                    era=era,
                    reason="DISCONNECT",
                    connection_id=None,
                    lower=event["started_ns"],
                    upper=event["started_ns"],
                )
            )
            if success:
                controls.append(
                    dict(
                        event=event,
                        era=era,
                        reason="CONNECTED",
                        connection_id=event["new_connection_id"],
                        lower=attempts[-1]["finished_ns"],
                        upper=event["finished_ns"],
                    )
                )
    check(recoveries <= 2 and group_index == len(groups))
    return controls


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
                calendar.assess(proposal)
                strict_equal(
                    event,
                    calendar.accept(
                        proposal, len(events), event["started_ns"], event["finished_ns"]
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


def leaf(path, session):
    empty = dict(
        session=session,
        batch=session // 6,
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
        rows=[],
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
        order = r.dispatch_order(i)
        check(
            sent["dispatch_id"] == i
            and sent["dispatch_order"] == order
            and sent["accepted"] == order[: len(sent["accepted"])]
        )
    fit = load(path / "calibration.json")
    frozen = fit["schedule"]
    leg = session % 6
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
    clocks = r.prior.short.read_rows(path / "clock.jsonl")
    diagnostics = verify_clock_rows(
        clocks, state["warmup_start_ns"], frozen["source_deadline_ns"], complete
    )
    sets = [set(results[p][1]) for p in r.POLICIES]
    common = set.intersection(*sets)
    equal = sum(
        all(results[p][1][i] == results["frozen"][1][i] for p in r.POLICIES) for i in common
    )
    noncommon = len(set.union(*sets) - common)
    noncommon_details = []
    for frame_id in sorted(set.union(*sets) - common):
        arms = {}
        for p in r.POLICIES:
            journal = r.read_rows(path / p / "worker.jsonl.gz")
            wires = [
                x["event"]
                for x in journal
                if x["kind"] == "processed" and x["frame_id"] == frame_id
            ]
            check(len(wires) == 1)
            wire = wires[0]
            cutovers = [x["event"] for x in journal if x["kind"] == "cutover"]
            check(len(cutovers) == 1)
            arms[p] = dict(
                computed=frame_id in results[p][1],
                receipt_status=wire["receipt"]["status"],
                processing_started_ns=wire["processing_started_ns"],
                completed_ns=wire["completed_ns"],
                cutover=cutovers[0],
            )
        noncommon_details.append(dict(frame_id=frame_id, policies=arms))
    forecast = (
        dict(status="UNAVAILABLE") if proposal is None else scoring.forecast(proposal, frozen)
    )
    halves = {
        p: {
            h: dict(sorted(Counter(e["status"] for e in results[p][0][lo:hi]).items()))
            for h, lo, hi in [("pre", 0, 600), ("post", 600, 1200)]
        }
        for p in r.POLICIES
    }
    # Secondary receipt opportunity uses actual admitted physical-generation
    # receipts and source retirement boundaries, never worker completions.
    receipts = []
    decoder = r.prior.base.RenewableBooks(
        meta,
        metadata_available_ns=env["available_ns"],
        max_metadata_age_ns=30000000000,
        clock_id=env["clock_id"],
    )
    renewal_list = sorted(renewals.values(), key=lambda x: x["available_ns"])
    cursor = 0
    retire = {}
    for event in lifecycle[1:]:
        retire[event["old_connection_id"]] = min(
            retire.get(event["old_connection_id"], 2**63 - 1), event["started_ns"]
        )
    for event in lifecycle:
        if (
            event["subscription_sent_ns"] is not None
            and event["subscription_sent_ns"] < frozen["window_start_ns"] + 30000000000
        ):
            retire[event["new_connection_id"]] = min(
                retire.get(event["new_connection_id"], 2**63 - 1),
                frozen["window_start_ns"] + 30000000000,
            )
    for frame in frames:
        received = frame["received_ns"]
        raw = base64.b64decode(frame["payload_base64"], validate=True)
        body = r.l2.decode(raw)
        while cursor < len(renewal_list) and renewal_list[cursor]["available_ns"] <= received:
            item = renewal_list[cursor]
            decoder.renew(item["metadata"], item["available_ns"], item["available_ns"])
            cursor += 1
        if r.transport.upgrade(raw):
            decoder.invalidate()
            retire[frame["connection_id"]] = min(
                retire.get(frame["connection_id"], 2**63 - 1), received
            )
            continue
        if received >= retire.get(frame["connection_id"], 2**63 - 1):
            decoder.invalidate()
            continue
        if type(body) is dict and body.get("event") == "subscribe":
            continue
        result = decoder.apply(
            raw,
            event_id=f"wire-{frame['frame_id']}",
            connection_id=frame["connection_id"],
            received_ns=received,
            available_ns=received,
        )
        check(result["status"] != "REJECTED")
        if result["status"] == "APPLIED":
            receipts.append((received, frame["connection_id"]))
    import bisect

    times = [x[0] for x in receipts]
    bucket_rows = []
    for slot in range(1200):
        observations = {}
        for p in r.POLICIES:
            event = results[p][0][slot]
            scheduled = event["scheduled_ns"]
            index = bisect.bisect_left(times, scheduled) - 1
            fresh = False
            if index >= 0:
                received, cid = receipts[index]
                fresh = 0 < scheduled - received <= 20000000 and scheduled < retire.get(
                    cid, 2**63 - 1
                )
            observations[p] = dict(
                status=event["status"], scheduled_ns=scheduled, receipt_fresh_at_schedule=fresh
            )
        bucket_rows.append(
            dict(
                session=session,
                slot=slot,
                policies=observations,
                predicted_ready_difference=None
                if forecast["status"] != "AVAILABLE"
                else 0.0
                if slot < 600
                else forecast["post_bucket_predictions"][slot - 600],
            )
        )
    delta = sum(
        (x["policies"]["recalibrated"]["status"] == "READY")
        - (x["policies"]["frozen"]["status"] == "READY")
        for x in bucket_rows[600:]
    )
    receipt_delta = sum(
        int(x["policies"]["recalibrated"]["receipt_fresh_at_schedule"])
        - int(x["policies"]["frozen"]["receipt_fresh_at_schedule"])
        for x in bucket_rows[600:]
    )
    return dict(
        **{
            **empty,
            "outcome": "COMPLETED" if complete else "INCOMPLETE",
            "feature_parity": equal == len(common),
            "forecast": forecast,
            "post_ready_difference": delta,
            "post_receipt_opportunity_difference": receipt_delta,
            "half_counts": halves,
            "phase_controls": {p: results[p][4] for p in r.POLICIES},
            "ineligible_computations": {p: results[p][6] for p in r.POLICIES},
            "deadline_feedback": {p: results[p][5] for p in r.POLICIES},
            "matched": len(common),
            "exact": equal,
            "noncommon": noncommon,
            "noncommon_details": noncommon_details,
            "clock_diagnostics": diagnostics,
            "rows": bucket_rows,
        }
    )


def inspect(root):
    root = Path(root)
    fingerprint = r.prediction.replication.fingerprint(root)
    strict_equal(load(root / "plan.json"), r.PLAN)
    strict_equal(load(root / "methods.json"), r.methods())
    check(
        {x.name for x in root.iterdir()}
        == {"plan.json", "methods.json", *[f"session-{i:02d}" for i in range(18)]}
    )
    prior = Path(__file__).resolve().parents[2] / "reports/phase_deadline_v1"
    check(
        sha256((prior / "result.json").read_bytes()).hexdigest() == r.PLAN["previous_result_sha256"]
    )
    # All previous transport connections include earlier prediction trial IDs.
    seen = scoring.previous_connections()
    previous = load(prior / "result.json")
    for s in previous["sessions"]:
        seen.update(s["connections"])
    transport = prior.parent / "phase_transport_v1"
    check(
        sha256((transport / "result.json").read_bytes()).hexdigest()
        == r.previous.PLAN["previous_result_sha256"]
    )
    for s in load(transport / "result.json")["sessions"]:
        seen.update(s["connections"])
    older = prior.parent / "phase_prediction_v1"
    older_result = load(older / "result.json")
    for sid in range(18):
        name = f"source/batch-{sid // 6:02d}/source/leg-{sid % 6:02d}/connections.json"
        raw = (older / "source" / name).read_bytes()
        check(sha256(raw).hexdigest() == older_result["source_files_sha256"][name])
        seen.update(json.loads(raw).values())
    sessions = []
    all_rows = []
    previous_source_end = 0
    for sid in range(18):
        session = leaf(root / f"session-{sid:02d}", sid)
        path = root / f"session-{sid:02d}"
        if (path / "metadata-preflight.json").exists():
            first = load(path / "metadata-preflight.json")
            check(
                previous_source_end
                <= first["request_started_ns"]
                <= first["response_received_ns"]
                <= first["available_ns"]
            )
            if (path / "clock.jsonl").exists():
                clocks = r.prior.short.read_rows(path / "clock.jsonl")
                check(clocks and first["available_ns"] <= clocks[0]["monotonic_ns"])
                previous_source_end = clocks[-1]["monotonic_ns"]
            if session["outcome"] == "COMPLETED":
                check(
                    load(path / "calibration.json")["schedule"]["source_deadline_ns"]
                    <= previous_source_end
                )
        check(not (set(session["connections"]) & seen))
        seen.update(session["connections"])
        rows = session.pop("rows")
        if not rows:
            rows = [
                dict(
                    session=sid,
                    slot=i,
                    predicted_ready_difference=None,
                    policies={
                        p: dict(
                            status="NOT_OBSERVED", scheduled_ns=None, receipt_fresh_at_schedule=None
                        )
                        for p in r.POLICIES
                    },
                )
                for i in range(1200)
            ]
        check(len(rows) == 1200)
        all_rows.extend(rows)
        sessions.append(session)
    check(r.prediction.replication.fingerprint(root) == fingerprint)
    halves = {
        h: {
            p: dict(
                sorted(sum((Counter(s["half_counts"][p][h]) for s in sessions), Counter()).items())
            )
            for p in r.POLICIES
        }
        for h in ("pre", "post")
    }
    for half in halves.values():
        for counts in half.values():
            check(sum(counts.values()) == 10800)
    deadline_batches = []
    for batch in range(3):
        group = sessions[batch * 6 : batch * 6 + 6]
        counts = {
            p: sum(s["half_counts"][p]["post"].get("MISSED_SLOT", 0) for s in group)
            for p in r.POLICIES
        }
        complete = all(s["outcome"] == "COMPLETED" for s in group)
        deadline_batches.append(
            dict(
                batch=batch,
                complete=complete,
                post_misses=counts,
                non_worsening=complete and counts["recalibrated"] <= counts["frozen"],
            )
        )
    return dict(
        kind=r.PLAN["kind"],
        source_files_sha256=fingerprint,
        sessions=sessions,
        policy_screen=screen(sessions),
        half_counts=halves,
        slot_rows=all_rows,
        declared_buckets=21600,
        observer_decisions=64800,
        post_slots_per_policy=10800,
        completed_sessions=sum(s["outcome"] == "COMPLETED" for s in sessions),
        matched_computed_frames=sum(s["matched"] for s in sessions),
        exact_feature_matches=sum(s["exact"] for s in sessions),
        noncommon_computed_frames=sum(s["noncommon"] for s in sessions),
        post_ready_difference=halves["post"]["recalibrated"].get("READY", 0)
        - halves["post"]["frozen"].get("READY", 0),
        pooled_deadline_non_worsening=all(s["outcome"] == "COMPLETED" for s in sessions)
        and halves["post"]["recalibrated"].get("MISSED_SLOT", 0)
        <= halves["post"]["frozen"].get("MISSED_SLOT", 0),
        timing_limits=dict(
            interval_ns=50000000, maximum_lateness_ns=5000000, maximum_feature_age_ns=20000000
        ),
        metadata_age_limit_ns=30000000000,
        deadline_batches=deadline_batches,
        consistent_deadline_non_worsening=all(b["non_worsening"] for b in deadline_batches),
        clock_samples=sum(s["clock_diagnostics"]["samples"] for s in sessions),
        periodic_clock_samples=sum(s["clock_diagnostics"]["periodic_samples"] for s in sessions),
        ntp_available_samples=sum(
            s["clock_diagnostics"].get("ntp_available_samples", 0) for s in sessions
        ),
        host_qualified=False,
        clocks_qualified=False,
        deployment_authorized=False,
        previous_predictive_status="INCONCLUSIVE_INCOMPLETE",
        original_replication_screen=False,
        orders_enabled=False,
        production_policy_selected=False,
        financial_holdout_used=False,
        statistical_inference_performed=False,
        account_actions=0,
    )


def screen(sessions):
    """Frozen conjunction, never a gain/deadline weighted score."""
    check(len(sessions) == 18 and [s["session"] for s in sessions] == list(range(18)))
    batches = []
    for batch in range(3):
        group = sessions[batch * 6 : (batch + 1) * 6]
        complete = all(s["outcome"] == "COMPLETED" for s in group)
        equivalent = all(s["feature_parity"] and s["noncommon"] == 0 for s in group)
        ready = {
            p: sum(s["half_counts"][p]["post"].get("READY", 0) for s in group) for p in r.POLICIES
        }
        misses = {
            p: sum(s["half_counts"][p]["post"].get("MISSED_SLOT", 0) for s in group)
            for p in r.POLICIES
        }
        activations = sum(
            any(e["applied"] for e in s["phase_controls"].get("guarded", [])) for s in group
        )
        rollbacks = sum(
            any(e["rollback_bucket"] is not None for e in s["deadline_feedback"].get("guarded", []))
            for s in group
        )
        gain = ready["guarded"] > ready["frozen"]
        safe = {p: misses["guarded"] <= misses[p] for p in ("frozen", "recalibrated")}
        batches.append(
            dict(
                batch=batch,
                complete=complete,
                equivalent=equivalent,
                post_ready=ready,
                post_misses=misses,
                guarded_activations=activations,
                guarded_rollbacks=rollbacks,
                ready_improves_frozen=gain,
                deadline_non_worsening=safe,
                passes=complete and equivalent and activations > 0 and gain and all(safe.values()),
            )
        )
    eligible = all(
        b["complete"] and b["equivalent"] and b["guarded_activations"] > 0 for b in batches
    )
    return dict(
        status="INCONCLUSIVE"
        if not eligible
        else "DESCRIPTIVE_SUPPORT"
        if all(b["passes"] for b in batches)
        else "NOT_SUPPORTED",
        batches=batches,
        passes=eligible and all(b["passes"] for b in batches),
        formal_inference=False,
        policy_promoted=False,
    )

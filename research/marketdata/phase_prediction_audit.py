"""Offline scoring of the pre-capture receipt-phase predictor on every fresh slot."""

import base64
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import fmean

from research.marketdata import phase_prediction as p, phase_concentration as d

r, trial = p.replication, p.trial
check, strict_equal = p.check, p.strict_equal
POLICIES = trial.POLICIES


def forecast(proposal, schedule):
    """Evaluate the unchanged formula with a cross-version stable total.

    CPython 3.12 changed builtin sum(float). Keep the original pre-capture
    function/source intact, but implement the declared mathematical sum using
    fsum at the publication boundary. No inputs, weights or thresholds change.
    """
    result = p.forecast(proposal, schedule)
    if result["status"] == "AVAILABLE":
        stable = math.fsum(result["post_bucket_predictions"])
        check(
            math.isclose(
                stable, result["predicted_full_post_ready_difference"], rel_tol=2e-13, abs_tol=1e-10
            )
        )
        result["predicted_full_post_ready_difference"] = stable
    return result


def ranks(values):
    """Average ranks for ties; no random tie breaking."""
    order = sorted(range(len(values)), key=values.__getitem__)
    ranked = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        for k in range(i, j):
            ranked[order[k]] = (i + j - 1) / 2 + 1
        i = j
    return ranked


def metrics(predictions, actual):
    check(len(predictions) == len(actual) and len(actual) > 0)
    check(all(type(v) in (int, float) and math.isfinite(v) for v in [*predictions, *actual]))
    x, y = ranks(predictions), ranks(actual)
    dx, dy = [v - fmean(x) for v in x], [v - fmean(y) for v in y]
    variance = sum(v * v for v in dx) * sum(v * v for v in dy)
    corr = None if variance == 0 else sum(a * b for a, b in zip(dx, dy)) / math.sqrt(variance)
    error = [a - b for a, b in zip(predictions, actual)]
    mae = fmean(abs(e) for e in error)
    baseline = fmean(abs(v) for v in actual)

    def sign(x):
        return (x > 0) - (x < 0)

    return dict(
        sessions=len(actual),
        prediction_mae=mae,
        zero_baseline_mae=baseline,
        mae_improvement_over_zero=baseline - mae,
        mean_signed_error=fmean(error),
        predicted_total=math.fsum(predictions),
        actual_total=sum(actual),
        spearman_average_ties=corr,
        rank_variance_available=variance > 0,
        exact_sign_agreements_including_ties=sum(
            sign(a) == sign(b) for a, b in zip(predictions, actual)
        ),
        positive_prediction_sessions=sum(v > 0 for v in predictions),
        negative_prediction_sessions=sum(v < 0 for v in predictions),
        zero_prediction_sessions=sum(v == 0 for v in predictions),
    )


def screen(sessions):
    """Frozen descriptive rule: unavailability blocks, no favorable subset."""
    check(len(sessions) == 18 and [s["session"] for s in sessions] == list(range(18)))
    for i, session in enumerate(sessions):
        check(type(session["session"]) is int and type(session["batch"]) is int)
        check(session["batch"] == i // 6 and type(session["feature_parity"]) is bool)
        check(
            type(session["post_ready_difference"]) is int
            and abs(session["post_ready_difference"]) <= 600
        )
        if session["post_receipt_opportunity_difference"] is not None:
            check(type(session["post_receipt_opportunity_difference"]) is int)
            check(abs(session["post_receipt_opportunity_difference"]) <= 600)
    complete = all(
        s["outcome"] == "COMPLETED"
        and s["forecast"]["status"] == "AVAILABLE"
        and s["feature_parity"]
        for s in sessions
    )
    if not complete:
        return dict(
            status="INCONCLUSIVE_INCOMPLETE",
            all_sessions_available=False,
            ready=None,
            receipt_opportunity=None,
            batches=[],
        )
    forecasts = [s["forecast"]["predicted_full_post_ready_difference"] for s in sessions]
    ready = metrics(forecasts, [s["post_ready_difference"] for s in sessions])
    receipt = metrics(forecasts, [s["post_receipt_opportunity_difference"] for s in sessions])
    batches = [
        dict(
            batch=i,
            ready=metrics(
                forecasts[i * 6 : i * 6 + 6],
                [s["post_ready_difference"] for s in sessions[i * 6 : i * 6 + 6]],
            ),
            receipt_opportunity=metrics(
                forecasts[i * 6 : i * 6 + 6],
                [s["post_receipt_opportunity_difference"] for s in sessions[i * 6 : i * 6 + 6]],
            ),
        )
        for i in range(3)
    ]
    if not ready["rank_variance_available"]:
        status = "INCONCLUSIVE_NO_RANK_VARIATION"
    else:
        supported = (
            ready["spearman_average_ties"] > 0
            and ready["mae_improvement_over_zero"] > 0
            and all(b["ready"]["mae_improvement_over_zero"] > 0 for b in batches)
        )
        status = "DESCRIPTIVE_SUPPORT" if supported else "SCREEN_FAILED"
    return dict(
        status=status,
        all_sessions_available=True,
        ready=ready,
        receipt_opportunity=receipt,
        batches=batches,
    )


def previous_connections():
    root = Path(__file__).resolve().parents[2] / "reports/phase_replication_v1"
    body = (root / "result.json").read_bytes()
    check(sha256(body).hexdigest() == p.PLAN["input_replication_result_sha256"])
    result = json.loads(body)
    check(result["descriptive_replication_screen"] is False)
    identities = set()
    for batch in range(3):
        for leg in range(6):
            name = f"batch-{batch:02d}/source/leg-{leg:02d}/connections.json"
            raw = (root / "source" / name).read_bytes()
            check(sha256(raw).hexdigest() == result["source_files_sha256"][name])
            identities.update(json.loads(raw).values())
    check(len(identities) == 36)
    earlier = r.development()  # hash-bound original six-session reference
    identities.update(
        identity for leg in earlier["legs"] for identity in leg["connections"].values()
    )
    check(len(identities) == 48)
    diagnosis = Path(__file__).resolve().parents[2] / "reports/phase_concentration_v1/result.json"
    check(sha256(diagnosis.read_bytes()).hexdigest() == p.PLAN["input_diagnosis_result_sha256"])
    return identities


def envelope_check(start, finish, available, schedule, complete):
    """Audit observed clocks, never pretend a future deadline was observed.

    The immutable replication wrapper requires planned deadline <= batch end
    even for early failures. Report that exact obstruction, keeping the primary
    prediction test blocked, while independently replaying partial leaf records.
    """
    for value in (
        start,
        finish,
        available,
        schedule["frozen_at_ns"],
        schedule["window_start_ns"],
        schedule["source_deadline_ns"],
    ):
        trial.l2.integer(value)
    check(start <= available <= schedule["frozen_at_ns"] <= finish)
    check(available <= schedule["window_start_ns"] <= schedule["source_deadline_ns"])
    beyond = schedule["source_deadline_ns"] > finish
    if complete:
        check(not beyond)
    return beyond


def replay_source(root):
    """Failure-aware accounting; original leaf replay and all gates unchanged.

    This does not convert a blocked legacy wrapper into an approved experiment.
    Completeness is still mandatory, including every unavailable session.
    """
    before = r.fingerprint(root)
    check(
        {x.name for x in root.iterdir()}
        == {"plan.json", "methods.json", *[f"batch-{b:02d}" for b in range(3)]}
    )
    strict_equal(trial.l2.decode((root / "plan.json").read_bytes()), r.PLAN)
    strict_equal(trial.l2.decode((root / "methods.json").read_bytes()), r.methods())
    previous, batches, sessions, obstructions = 0, [], [], []
    totals = Counter()
    operational_failures = []
    for batch in range(3):
        directory = root / f"batch-{batch:02d}"
        check({x.name for x in directory.iterdir()} <= {"source", "status.json"})
        state = trial.l2.decode((directory / "status.json").read_bytes())
        start, finish = [trial.l2.integer(state[k]) for k in ("started_ns", "finished_ns")]
        check(
            type(state["batch"]) is int and state["batch"] == batch and previous <= start <= finish
        )
        previous = finish
        check(state["outcome"] in ("RETURNED", "RAISED"))
        if state["outcome"] == "RETURNED":
            check(state["error_class"] is None)
            # The exact old leaf validator accepts terminal rejected frames and
            # requires the remaining original decision suffix to be unobserved.
            result = r.audit.inspect(directory / "source")
            legs = result["legs"]
        else:
            check(type(state["error_class"]) is str and bool(state["error_class"]))
            legs = [r.audit.empty_leg(i, "CAPTURE_RAISED") for i in range(6)]
        summary = r.summarize(legs)
        batches.append(dict(batch=batch, capture=state, **summary))
        for leg in legs:
            sid = batch * 6 + leg["leg"]
            path = directory / "source" / f"leg-{leg['leg']:02d}"
            if "schedule" in leg:
                env = trial.l2.decode((path / "metadata-envelope.json").read_bytes())
                state_leg = trial.l2.decode((path / "status.json").read_bytes())
                check(state_leg["clock_implementation"] == state["clock_implementation"])
                beyond = envelope_check(
                    start,
                    finish,
                    env["available_ns"],
                    leg["schedule"],
                    leg["outcome"] == "COMPLETED",
                )
                if beyond:
                    obstructions.append(
                        dict(
                            session=sid,
                            kind="PLANNED_DEADLINE_AFTER_EARLY_BATCH_FINISH",
                            planned_deadline_ns=leg["schedule"]["source_deadline_ns"],
                            batch_finish_ns=finish,
                        )
                    )
            if (path / "clock.jsonl").exists():
                for row in trial.prior.short.read_rows(path / "clock.jsonl"):
                    check(start <= trial.l2.integer(row["monotonic_ns"]) <= finish)
            if (path / "raw.jsonl.gz").exists():
                for frame in trial.read_rows(path / "raw.jsonl.gz"):
                    check(start <= trial.l2.integer(frame["received_ns"]) <= finish)
            if leg["outcome"] != "COMPLETED":
                parent = (
                    trial.l2.decode((path / "status.json").read_bytes())
                    if (path / "status.json").exists()
                    else {}
                )
                notice = None
                raw_path = path / "raw.jsonl.gz"
                if raw_path.exists():
                    for frame in trial.read_rows(raw_path):
                        payload = trial.l2.decode(
                            base64.b64decode(frame["payload_base64"], validate=True)
                        )
                        if type(payload) is dict and payload.get("event") == "notice":
                            notice = {k: payload.get(k) for k in ("event", "code", "msg")}
                operational_failures.append(
                    dict(
                        session=sid,
                        outcome=leg["outcome"],
                        failure_class=parent.get("failure_class"),
                        configured=parent.get("configured", False),
                        source_notice=notice,
                    )
                )
            for policy in POLICIES:
                journal = path / policy / "worker.jsonl.gz"
                if journal.exists():
                    for row in trial.read_rows(journal):
                        if row["kind"] == "unobserved":
                            continue
                        for field in (
                            "processing_started_ns",
                            "book_read_ns",
                            "completed_ns",
                            "started_ns",
                            "finished_ns",
                        ):
                            value = row.get("event", row).get(field)
                            if value is not None:
                                check(start <= trial.l2.integer(value) <= finish)
            sessions.append(
                dict(
                    session=sid,
                    batch=batch,
                    leg=leg["leg"],
                    outcome=leg["outcome"],
                    status_counts=leg["status_counts"],
                    half_counts=leg["half_counts"],
                    post_ready_difference=summary["post_ready_session_deltas"][leg["leg"]],
                    candidate_control=leg["controls"].get("recalibrated"),
                    feature_parity=leg["matched_computed_frames"] == leg["exact_feature_matches"],
                )
            )
            for key in (
                "matched_computed_frames",
                "exact_feature_matches",
                "noncommon_computed_frames",
                "metadata_used",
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
    check(r.fingerprint(root) == before)
    return dict(
        **r.aggregate(batches),
        **dict(totals),
        batches=batches,
        sessions=sessions,
        legacy_wrapper_status="BLOCKED_EARLY_TERMINATION_ENVELOPE"
        if obstructions
        else "NO_ENVELOPE_OBSTRUCTION",
        legacy_wrapper_obstructions=obstructions,
        operational_failures=operational_failures,
        timing_limits={
            k: p.PLAN[k] for k in ("interval_ns", "maximum_lateness_ns", "maximum_feature_age_ns")
        },
        metadata_age_limit_ns=30000000000,
    )


def inspect(root):
    root = Path(root)
    check(root.is_dir() and not root.is_symlink())
    before = r.fingerprint(root)
    check(
        {x.name for x in root.iterdir()} == {"plan.json", "methods.json", "capture.json", "source"}
    )
    strict_equal(trial.l2.decode((root / "plan.json").read_bytes()), p.PLAN)
    strict_equal(trial.l2.decode((root / "methods.json").read_bytes()), p.methods())
    capture = trial.l2.decode((root / "capture.json").read_bytes())
    check(capture["returned"] is True and capture["per_session_predictions_written_live"] is False)
    began, finished = [trial.l2.integer(capture[k]) for k in ("started_ns", "finished_ns")]
    check(began <= finished)
    # Replay the unchanged full source admission, book/features, proposal and
    # all worker decisions before reading outcomes into the new comparison.
    verified = replay_source(root / "source")
    for b in verified["batches"]:
        check(began <= b["capture"]["started_ns"] <= b["capture"]["finished_ns"] <= finished)
        check(b["capture"]["clock_implementation"] == capture["clock_implementation"])
    seen = previous_connections()
    all_rows, sessions = [], []
    for original in verified["sessions"]:
        sid, batch, leg = [original[k] for k in ("session", "batch", "leg")]
        path = root / "source" / f"batch-{batch:02d}/source/leg-{leg:02d}"
        session_forecast = dict(status="UNAVAILABLE", reason="NO_REPLAYABLE_PROPOSAL")
        available_source = original["outcome"] == "COMPLETED"
        if (path / "connections.json").exists():
            conns = trial.l2.decode((path / "connections.json").read_bytes())
            check(set(conns) == {"initial", "reconnected"} and len(set(conns.values())) == 2)
            for identity in conns.values():
                trial.native.identifier(identity)
            check(not (set(conns.values()) & seen))
            seen.update(conns.values())
        calibration = None
        if (path / "calibration.json").exists():
            calibration = trial.l2.decode((path / "calibration.json").read_bytes())
            if (path / "recalibration.json").exists():
                proposal = trial.l2.decode((path / "recalibration.json").read_bytes())
                session_forecast = forecast(proposal, calibration["schedule"])
        decisions = {policy: {} for policy in POLICIES}
        for policy in POLICIES:
            journal = path / policy / "worker.jsonl.gz"
            if journal.exists():
                for row in trial.read_rows(journal):
                    if row["kind"] in ("decision", "unobserved"):
                        slot = row["global_slot"]
                        check(
                            type(slot) is int and 0 <= slot < 1200 and slot not in decisions[policy]
                        )
                        decisions[policy][slot] = row["event"]
                if calibration is not None:
                    check(set(decisions[policy]) == set(range(1200)))
        receipt_index, cutover = None, None
        if available_source:
            window = calibration["schedule"]["window_start_ns"]
            cutover = window + 30000000000
            meta = trial.l2.decode((path / "metadata-response.json").read_bytes())
            env = trial.l2.decode((path / "metadata-envelope.json").read_bytes())
            renewals = [
                dict(
                    metadata=trial.l2.decode(
                        base64.b64decode(row["event"]["payload_base64"], validate=True)
                    ),
                    available_ns=row["event"]["available_ns"],
                )
                for row in trial.read_rows(path / "metadata.jsonl.gz")
                if row["used"]
            ]
            frames = trial.read_rows(path / "raw.jsonl.gz")
            receipts, _ = d.receipt_stream(frames, meta, env, renewals, conns, cutover)
            receipt_index = d.TimeIndex(receipts, "received_ns")
        session_rows = []
        for slot in range(1200):
            observations = {}
            for policy in POLICIES:
                event = decisions[policy].get(slot)
                status = "NOT_OBSERVED" if event is None else event["status"]
                check(status in r.STATUSES)
                scheduled = None if event is None else event["scheduled_ns"]
                fresh, source_age, source_id = None, None, None
                if receipt_index is not None:
                    check(
                        type(scheduled) is int
                        and window + slot * p.INTERVAL
                        <= scheduled
                        < window + (slot + 1) * p.INTERVAL
                    )
                    packet = receipt_index.latest(scheduled, conns, cutover)
                    fresh = d.receipt_eligible(packet, scheduled)
                    if packet is not None:
                        source_age = scheduled - packet["received_ns"]
                        source_id = packet["frame_id"]
                observations[policy] = dict(
                    status=status,
                    scheduled_ns=scheduled,
                    receipt_fresh_at_schedule=fresh,
                    source_age_at_schedule_ns=source_age,
                    source_frame_at_schedule=source_id,
                )
            prediction = (
                None
                if session_forecast["status"] != "AVAILABLE"
                else (
                    0.0 if slot < 600 else session_forecast["post_bucket_predictions"][slot - 600]
                )
            )
            activation = session_forecast.get("nominal_activation_bucket", 1200)
            row = dict(
                session=sid,
                batch=batch,
                leg=leg,
                slot=slot,
                region="pre"
                if slot < 600
                else "gap_calibration_lead"
                if slot < activation
                else "post_activation",
                predicted_ready_difference=prediction,
                policies=observations,
            )
            session_rows.append(row)
        for policy in POLICIES:
            total = dict(
                sorted(Counter(row["policies"][policy]["status"] for row in session_rows).items())
            )
            strict_equal(total, original["status_counts"][policy])
            for half, subset in [("pre", session_rows[:600]), ("post", session_rows[600:])]:
                strict_equal(
                    dict(
                        sorted(Counter(row["policies"][policy]["status"] for row in subset).items())
                    ),
                    original["half_counts"][policy][half],
                )
        source_delta = (
            None
            if not available_source
            else sum(
                int(row["policies"]["recalibrated"]["receipt_fresh_at_schedule"])
                - int(row["policies"]["frozen"]["receipt_fresh_at_schedule"])
                for row in session_rows[600:]
            )
        )
        actual_delta = sum(
            (row["policies"]["recalibrated"]["status"] == "READY")
            - (row["policies"]["frozen"]["status"] == "READY")
            for row in session_rows[600:]
        )
        check(actual_delta == original["post_ready_difference"])
        session = dict(
            session=sid,
            batch=batch,
            leg=leg,
            outcome=original["outcome"],
            forecast=session_forecast,
            feature_parity=available_source and original["feature_parity"],
            post_ready_difference=actual_delta,
            post_receipt_opportunity_difference=source_delta,
            half_counts=original["half_counts"],
            candidate_control=original["candidate_control"],
        )
        sessions.append(session)
        all_rows.extend(session_rows)
    check(len(all_rows) == 21600 and len(sessions) == 18)
    scoring = screen(sessions)
    check(r.fingerprint(root) == before)
    return dict(
        kind=p.PLAN["kind"],
        source_files_sha256=before,
        sessions=sessions,
        predictive_screen=scoring,
        declared_buckets=21600,
        observer_decisions=43200,
        post_slots_per_policy=10800,
        slot_rows=all_rows,
        original_replication_screen=False,
        old_results_in_new_endpoint=False,
        timing_limits=verified["timing_limits"],
        metadata_age_limit_ns=verified["metadata_age_limit_ns"],
        status_counts=verified["status_counts"],
        half_counts=verified["half_counts"],
        post_ready_difference=verified["post_ready_difference"],
        fresh_ready_replication_screen=verified["descriptive_replication_screen"],
        ready_screen_passing_batches=verified["ready_screen_passing_batches"],
        pooled_deadline_non_worsening=verified["pooled_deadline_non_worsening"],
        consistent_deadline_non_worsening=verified["consistent_deadline_non_worsening"],
        completed_sessions=verified["completed_sessions"],
        completed_reconnects=verified["completed_reconnects"],
        timely_candidate_activations=verified["timely_candidate_activations"],
        matched_computed_frames=verified["matched_computed_frames"],
        exact_feature_matches=verified["exact_feature_matches"],
        noncommon_computed_frames=verified["noncommon_computed_frames"],
        metadata_used=verified["metadata_used"],
        clock_samples=verified["clock_samples"],
        periodic_clock_samples=verified["periodic_clock_samples"],
        ntp_available_samples=verified["ntp_available_samples"],
        legacy_wrapper_status=verified["legacy_wrapper_status"],
        legacy_wrapper_obstructions=verified["legacy_wrapper_obstructions"],
        failure_accounting_added_after_capture=True,
        operational_failures=verified["operational_failures"],
        forecast_available_sessions=sum(s["forecast"]["status"] == "AVAILABLE" for s in sessions),
        unobserved_decision_slots_per_policy={
            policy: verified["status_counts"][policy].get("NOT_OBSERVED", 0) for policy in POLICIES
        },
        unobserved_post_slots_per_policy={
            policy: verified["half_counts"]["post"][policy].get("NOT_OBSERVED", 0)
            for policy in POLICIES
        },
        per_session_predictions_written_live=False,
        thresholds_swept=0,
        statistical_inference_performed=False,
        host_qualified=False,
        clocks_qualified=False,
        financial_holdout_used=False,
        production_policy_selected=False,
        account_actions=0,
        deployment_authorized=False,
    )

"""Prospective timing-only eligibility estimator; no collector or policy actions.

Synthetic/contract implementation only. Clock consistency is checked here;
source authenticity, native admission and packet reconstruction require a future
capture adapter plus independent exact replay. No live readiness is claimed.
"""

from fractions import Fraction

from research.marketdata import phase_prediction_audit as receipt

INTERVAL, AGE, DEADLINE = 50000000, 20000000, 5000000
check = receipt.check


def integer(value):
    check(type(value) is int and value >= 0)
    return value


def ratio(value):
    return [value.numerator, value.denominator]


def proposal_key(proposal):
    source = proposal["result"]
    return dict(
        connection_id=source["connection_id"],
        cutoff_ns=source["cutoff_ns"],
        earliest_ns=source["earliest_ns"],
        frozen_at_ns=proposal["frozen_at_ns"],
        activation_bucket=proposal["activation_bucket"],
        activation_ns=proposal["activation_ns"],
        new_offset_ns=proposal["new_offset_ns"],
        selected_ids_receipts=[
            [r["frame_id"], r["received_ns"]] for r in source["calibration"]["selected"]
        ],
    )


def assess(packet, proposal, schedule):
    """Pair every selected feature lag with every frozen-phase prefix poll cost.

    Uses only original-prefix timings complete by the unchanged two-second
    cutoff. Unknowns make the model unavailable, never invented zeros. This
    uniform cross-product is a frozen phase-invariance/independence assumption,
    not a causal reconstruction of unobserved counterfactual scheduling.
    """
    legacy = receipt.forecast(proposal, schedule)
    if legacy["status"] != "AVAILABLE":
        return dict(
            status="UNAVAILABLE", reason="NO_VALID_FUTURE_PROPOSAL", model_gate_positive=False
        )
    check(
        set(packet)
        == {
            "schema_version",
            "worker_id",
            "clock_id",
            "cutoff_ns",
            "assembled_ns",
            "frames",
            "polls",
        }
    )
    check(packet["schema_version"] == "execution-prefix-v1")
    check(
        all(type(packet[k]) is str and 0 < len(packet[k]) <= 128 for k in ("worker_id", "clock_id"))
    )
    cutoff = integer(packet["cutoff_ns"])
    assembled = integer(packet["assembled_ns"])
    check(cutoff == proposal["result"]["cutoff_ns"] and cutoff <= assembled)
    earliest = proposal["result"]["earliest_ns"]
    selected = proposal["result"]["calibration"]["selected"]
    check(
        type(proposal["result"]["connection_id"]) is str
        and bool(proposal["result"]["connection_id"])
    )
    check(type(packet["frames"]) is list and len(packet["frames"]) == len(selected))
    window, offset = schedule["window_start_ns"], schedule["initial_offset_ns"]
    slots = [i for i in range(600, 1200) if earliest <= window + i * INTERVAL + offset < cutoff]
    check(len(slots) == 40)
    check(type(packet["polls"]) is list and len(packet["polls"]) == len(slots))
    missing_frames, ineligible_frames, missing_polls = [], [], []
    lags = []
    intervals = []
    last_frame_finish = 0
    for row, source in zip(packet["frames"], selected):
        check(
            type(row) is dict
            and set(row)
            == {
                "frame_id",
                "received_ns",
                "processing_started_ns",
                "completed_ns",
                "connection_id",
                "decision_eligible",
                "depth_sufficient",
            }
        )
        fid = integer(row["frame_id"])
        received = integer(row["received_ns"])
        check(fid == source["frame_id"] and received == source["received_ns"])
        check(row["connection_id"] == proposal["result"]["connection_id"])
        values = (
            row["processing_started_ns"],
            row["completed_ns"],
            row["decision_eligible"],
            row["depth_sufficient"],
        )
        if all(v is None for v in values):
            missing_frames.append(fid)
            continue
        check(
            all(v is not None for v in values)
            and type(row["decision_eligible"]) is bool
            and type(row["depth_sufficient"]) is bool
        )
        started, completed = integer(values[0]), integer(values[1])
        check(earliest <= received <= started <= completed <= cutoff)
        check(last_frame_finish <= started)
        last_frame_finish = completed
        intervals.append((started, completed))
        if not row["decision_eligible"]:
            ineligible_frames.append(fid)
        lags.append((received, completed - received, row["depth_sufficient"]))
    costs = []
    last_poll_finish = 0
    for row, slot in zip(packet["polls"], slots):
        check(
            type(row) is dict and set(row) == {"slot", "scheduled_ns", "started_ns", "finished_ns"}
        )
        check(type(row["slot"]) is int and row["slot"] == slot)
        scheduled = integer(row["scheduled_ns"])
        check(scheduled == window + slot * INTERVAL + offset)
        started, finished = row["started_ns"], row["finished_ns"]
        if started is None and finished is None:
            missing_polls.append(slot)
            continue
        started, finished = integer(started), integer(finished)
        check(scheduled <= started <= finished <= cutoff)
        check(last_poll_finish <= started)
        last_poll_finish = finished
        check(all(max(started, a) >= min(finished, b) for a, b in intervals))
        costs.append((started - scheduled, finished - scheduled))
    base = dict(
        proposal_key=proposal_key(proposal),
        selected_frames=len(selected),
        expected_prefix_polls=len(slots),
        missing_frame_ids=missing_frames,
        ineligible_frame_ids=ineligible_frames,
        missing_poll_slots=missing_polls,
        cutoff_ns=cutoff,
        assembled_ns=assembled,
        timing_limits=dict(
            interval_ns=INTERVAL, maximum_lateness_ns=DEADLINE, maximum_feature_age_ns=AGE
        ),
        actions_enabled=False,
    )
    if missing_frames or missing_polls or ineligible_frames:
        return dict(
            **base,
            status="UNAVAILABLE",
            reason="INCOMPLETE_OR_INELIGIBLE_PREFIX",
            model_gate_positive=False,
        )
    n, k = len(lags), len(costs)
    counts = {p: 0 for p in legacy["phase_ns"]}
    for phase, q in legacy["phase_ns"].items():
        for received, lag, depth in lags:
            wait = (q - received) % INTERVAL
            for start_cost, finish_cost in costs:
                ready = (
                    depth
                    and wait > 0
                    and start_cost <= DEADLINE
                    and finish_cost <= DEADLINE
                    and lag < wait + start_cost
                    and wait + finish_cost <= AGE
                )
                counts[phase] += ready
    span = selected[-1]["received_ns"] - selected[0]["received_ns"]
    rate = min(Fraction(1), Fraction(INTERVAL * (n - 1), span))
    active = 1200 - proposal["activation_bucket"]
    per_bucket = rate * Fraction(counts["recalibrated"] - counts["frozen"], n * k)
    total = per_bucket * active
    timely = assembled < proposal["activation_ns"]
    return dict(
        **base,
        status="AVAILABLE",
        reason="TIMELY" if timely else "LATE_ASSESSMENT",
        modeled_ready_pairs=counts,
        pair_denominator=n * k,
        rate=ratio(rate),
        per_active_bucket=ratio(per_bucket),
        full_post_forecast=ratio(total),
        active_post_buckets=active,
        nominal_activation_bucket=proposal["activation_bucket"],
        model_gate_positive=total > 0 and timely,
        forecast_is_model_not_counterfactual_observation=True,
    )


def activation_allowed(assessment, proposal, next_slot, started_ns, finished_ns):
    """Pure future-adapter contract, not a calendar mutation or source attestation."""
    check(type(next_slot) is int and 0 <= next_slot <= 1200)
    started, finished = integer(started_ns), integer(finished_ns)
    check(started <= finished)
    if assessment["status"] != "AVAILABLE":
        return False
    check(assessment["proposal_key"] == proposal_key(proposal))
    check(assessment["assembled_ns"] <= started)
    return bool(
        assessment["model_gate_positive"]
        and next_slot <= proposal["activation_bucket"]
        and finished < proposal["activation_ns"]
    )

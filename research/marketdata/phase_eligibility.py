"""Retrospective receipt-geometry explanation; never a policy or threshold search."""

from collections import Counter
from fractions import Fraction
from hashlib import sha256
import math
from pathlib import Path

from research.marketdata import phase_cutover_report as previous
from research.marketdata import phase_prediction_audit as original

INPUT_SHA256 = "923560a0cbc6d9e3f1220a9eba3218443fb58d523d8c93322eac088125c0a5d3"
INTERVAL, AGE = 50000000, 20000000
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/phase_eligibility_v1"
check, strict_equal = previous.check, previous.strict_equal


def rational(value):
    return [value.numerator, value.denominator]


def geometry(proposal, schedule):
    """Inputs contain only the pre-activation proposal and original schedule.

    Derive the mathematical count independently using integer hit tests and
    rational factors. Compare with the frozen float forecast; do not replace it.
    """
    forecast = original.forecast(proposal, schedule)
    if forecast["status"] != "AVAILABLE":
        return dict(status="UNAVAILABLE", reason=forecast["reason"], receipts=[])
    selected = proposal["result"]["calibration"]["selected"]
    rows = []
    counts = Counter()
    for row in selected:
        ages = {p: (q - row["received_ns"]) % INTERVAL for p, q in forecast["phase_ns"].items()}
        hits = {p: 0 < age <= AGE for p, age in ages.items()}
        transition = (
            "BOTH_FRESH"
            if all(hits.values())
            else "GAINED"
            if hits["recalibrated"]
            else "LOST"
            if hits["frozen"]
            else "BOTH_OUTSIDE"
        )
        counts[transition] += 1
        rows.append(
            dict(
                frame_id=row["frame_id"],
                received_ns=row["received_ns"],
                circular_age_ns=ages,
                fresh=hits,
                transition=transition,
            )
        )
    n = len(rows)
    span = selected[-1]["received_ns"] - selected[0]["received_ns"]
    raw_rate = Fraction(INTERVAL * (n - 1), span)
    rate = min(Fraction(1), raw_rate)
    net = counts["GAINED"] - counts["LOST"]
    active = 1200 - proposal["activation_bucket"]
    delta = rate * Fraction(net, n)
    total = delta * active
    check(rate > 0 and active > 0)
    check(
        math.isclose(
            float(total),
            forecast["predicted_full_post_ready_difference"],
            rel_tol=2e-13,
            abs_tol=1e-10,
        )
    )
    for slot, weight in enumerate(forecast["post_bucket_predictions"], 600):
        expected = Fraction(0) if slot < proposal["activation_bucket"] else delta
        check(math.isclose(float(expected), weight, rel_tol=2e-13, abs_tol=1e-12))
    for p in forecast["phase_ns"]:
        check(sum(r["fresh"][p] for r in rows) == forecast["alignment_hits"][p])
    category = (
        "POSITIVE_NET_HITS"
        if net > 0
        else "NEGATIVE_NET_HITS"
        if net < 0
        else "ZERO_IDENTICAL_HIT_MASK"
        if counts["GAINED"] == counts["LOST"] == 0
        else "ZERO_CANCELLED_HIT_CHANGES"
    )
    return dict(
        status="AVAILABLE",
        category=category,
        receipts=rows,
        selected_receipts=n,
        phase_ns=forecast["phase_ns"],
        signed_shortest_phase_shift_ns=(
            (forecast["phase_ns"]["recalibrated"] - forecast["phase_ns"]["frozen"] + INTERVAL // 2)
            % INTERVAL
        )
        - INTERVAL // 2,
        hit_counts=forecast["alignment_hits"],
        transitions={k: counts[k] for k in ("BOTH_FRESH", "BOTH_OUTSIDE", "GAINED", "LOST")},
        net_hits=net,
        frozen_saturated=forecast["alignment_hits"]["frozen"] == n,
        prefix_span_ns=span,
        raw_rate=rational(raw_rate),
        rate=rational(rate),
        rate_cap_engaged=raw_rate > 1,
        activation_bucket=proposal["activation_bucket"],
        active_post_buckets=active,
        per_active_bucket=rational(delta),
        full_post_forecast=rational(total),
        original_forecast=forecast["predicted_full_post_ready_difference"],
        latest_input_ns=forecast["latest_input_ns"],
        prefix_cutoff_ns=forecast["prefix_cutoff_ns"],
    )


def explain(root=previous.PUBLICATION):
    root = Path(root)
    check(sha256((root / "result.json").read_bytes()).hexdigest() == INPUT_SHA256)
    # Full source, original clocks, all native book and policy events reverify.
    reference = previous.verify(root)
    sessions, receipts, slots = [], [], []
    original_slots = previous.artifacts.read_compressed(root / "slot-audit.jsonl.gz", 21600)
    for s in reference["sessions"]:
        sid = s["session"]
        path = root / "source" / f"session-{sid:02d}"
        if not (path / "calibration.json").exists() or not (path / "recalibration.json").exists():
            g = dict(status="UNAVAILABLE", reason="MISSING_PREFIX", receipts=[])
        else:
            g = geometry(
                previous.audit.load(path / "recalibration.json"),
                previous.audit.load(path / "calibration.json")["schedule"],
            )
        receipt_rows = g.pop("receipts")
        receipts.extend(dict(session=sid, **x) for x in receipt_rows)
        sessions.append(
            dict(
                session=sid,
                batch=sid // 6,
                geometry=g,
                recorded_guarded_controls=s["phase_controls"].get("guarded", []),
                recorded_post_counts=s["half_counts"]["guarded"]["post"],
            )
        )
        for row in original_slots[sid * 1200 : (sid + 1) * 1200]:
            check(row["session"] == sid)
            slot = row["slot"]
            value = (
                None
                if g["status"] != "AVAILABLE"
                else [0, 1]
                if slot < g["activation_bucket"]
                else g["per_active_bucket"]
            )
            slots.append(
                dict(
                    **row,
                    prefix_geometry_category=g.get("category", "UNAVAILABLE"),
                    exact_predicted_increment=value,
                )
            )
    check(len(sessions) == 18 and len(slots) == 21600)
    available = [s["geometry"] for s in sessions if s["geometry"]["status"] == "AVAILABLE"]
    categories = Counter(g["category"] for g in available)
    zero = [g for g in available if g["net_hits"] == 0]
    summary = dict(
        kind="RECEIPT_ELIGIBILITY_DIAGNOSIS_V1",
        declared_sessions=18,
        available_prefixes=len(available),
        categories=dict(sorted(categories.items())),
        zero_saturated=sum(g["frozen_saturated"] for g in zero),
        zero_partial=len(zero) - sum(g["frozen_saturated"] for g in zero),
        rate_cap_engaged_sessions=sum(g["rate_cap_engaged"] for g in available),
        unavailable_prefixes=18 - len(available),
        nonzero_phase_shifts=sum(g["signed_shortest_phase_shift_ns"] != 0 for g in available),
        source_result_sha256=sha256((root / "result.json").read_bytes()).hexdigest(),
        reference_policy_screen=reference["policy_screen"],
        reference_completed_sessions=reference["completed_sessions"],
        reference_common_computations=reference["matched_computed_frames"],
        reference_noncommon_computations=reference["noncommon_computed_frames"],
        retrospective=True,
        new_sessions=0,
        thresholds_swept=0,
        statistical_inference_performed=False,
        production_policy_selected=False,
        orders_enabled=False,
        financial_holdout_used=False,
        timing_limits=reference["timing_limits"],
        declared_buckets=21600,
        observer_decisions=64800,
        post_slots_per_policy=10800,
    )
    return summary, sessions, receipts, slots

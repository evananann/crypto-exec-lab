"""Pre-capture receipt-only forecasts for fresh paired phase sessions.

The formula is fixed before capture. Per-session forecasts are reconstructed
from the causally bounded proposal prefix offline, not emitted by a live model.
The original workers, source capture and their timing limits are unchanged.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import time

from research.marketdata import phase_replication as replication

trial = replication.trial
check, strict_equal = trial.check, trial.strict_equal
INTERVAL, AGE = 50000000, 20000000
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/phase_prediction_v1"
PLAN = {
    "kind": "FRESH_RECEIPT_ALIGNMENT_PREDICTION_V1",
    "sessions": 18,
    "batches": 3,
    "sessions_per_batch": 6,
    "slots_per_session": 1200,
    "post_slots_per_session": 600,
    "interval_ns": INTERVAL,
    "maximum_lateness_ns": 5000000,
    "maximum_feature_age_ns": AGE,
    "metadata_age_limit_ns": 30000000000,
    "input_diagnosis_result_sha256": "dc2a53f163b7e2b74918937367348d934611bf9c0757628225e9ffe3a9130a0b",
    "input_replication_result_sha256": "2d731026e86232799b0804c17ba5b437a1070887f1d5a298eddf87edc1cfc819",
    "design": "Three once-only fresh six-session batches using unmodified phase_replication.capture and its immutable two-worker capture/replay. Each 60s session has one planned +30s reconnect. Both arms validate the same proposal; only the candidate applies it. No new production policy, tuning, retry, early stopping or additional session follows outcome inspection.",
    "prefix": "Only the proposal's same new-connection native-admitted last sixteen/minimum eight receipts inside the fixed two-second subscription calibration window. Original metadata/sequence admission and proposal validation run in full offline replay. No future receipt, actual feature completion, READY, deadline, realized activation success or previous fresh-session outcome enters the forecast.",
    "alignment": "For each selected receipt R and absolute scheduled poll phase q, hit=1 iff 0 < (q - R mod 50ms) <= 20ms. Average hits separately at the original frozen phase and proposed candidate phase. Multiply their difference by min(1, 50ms * (N-1)/(last_R-first_R)), the capped calibration mean update rate per bucket. No fitted coefficient, outcome-derived cutoff or feature-completion surrogate.",
    "forecast": "The fixed alignment-rate difference forecasts expected incremental READY count, deliberately treating receipt opportunity as an optimistic proxy for executable readiness. Give each of the 600 original post buckets weight zero before nominal proposal activation and the same predicted difference after it. Sum all 600 weights for the session forecast. Retain the entire outage/calibration/lead region and all future gaps; never normalize by observed READY or recovery. Missing/invalid proposal produces an unavailable forecast, not an invented zero prediction.",
    "baseline": "Constant zero incremental READY in every bucket; no gain from recalibration. No baseline trained on these or earlier outcomes.",
    "primary": "Full-post per-session actual READY(candidate)-READY(frozen), all 600 slots per arm. Compare the frozen count forecast's mean absolute error with zero-forecast MAE over all 18 planned sessions. Also report signed bias, exact sign agreement including ties, Spearman average-tie rank correlation, every batch and session, and concentration without dropping large gains.",
    "mechanism": "Report actual full-post receipt-fresh-at-schedule difference from independent native admission as a secondary target. It is never an input to predictions. Full pre/post and per-bucket statuses remain; actual READY uses recorded worker clocks/depth/deadlines only.",
    "screen": "Descriptive predictive support requires 18 complete equivalent sessions with available forecasts, positive prediction and outcome rank variance, positive Spearman correlation, lower READY MAE than zero overall and in each of the three fixed batches. Insufficient variation or unavailable records are inconclusive, not success. All other misses are a failed screen. Report deadline non-worsening separately; no READY/deadline tradeoff or p-value.",
    "chronology": "Save this explicit plan and method hashes before starting the first capture; use the previously frozen algorithm unchanged. Reconstruct each forecast offline from its pre-activation input prefix and nominal activation horizon. This is a prospective formula test, not a claim that predictions were written live or independently timestamped preregistration. Nested old parent/leaf plans remain byte-identical, including disclosed legacy prose. This plan defines the fresh prediction endpoint.",
    "limits": "Receipt-only scores ignore processing, queuing, start drift, depth and feature completion; a positive forecast need not be executable. Phase stability, representative calibration cadence and non-overlapping fresh-input windows are modeling assumptions. Rate saturation is explicit. Consecutive sessions on one unqualified software-clock host are dependent and not independent market regimes or financial holdout. Keep recalibration experimental regardless of this engineering screen. Earlier failed replication remains failed.",
    "orders_enabled": False,
    "production_policy_selected": False,
}


def forecast(proposal, schedule):
    """Pure receipt-prefix forecast; no worker, outcome or later frame argument."""
    check(type(proposal) is dict and type(schedule) is dict)
    result = proposal["result"]
    activation = proposal["activation_bucket"]
    if result["status"] != "OK" or activation is None:
        return dict(status="UNAVAILABLE", reason="NO_VALID_FUTURE_PROPOSAL")
    check(type(activation) is int and 600 <= activation < 1200)
    window = trial.l2.integer(schedule["window_start_ns"])
    old_offset = trial.l2.integer(schedule["initial_offset_ns"])
    new_offset = trial.l2.integer(proposal["new_offset_ns"])
    check(old_offset < INTERVAL and new_offset < INTERVAL)
    cutoff = trial.l2.integer(result["cutoff_ns"])
    earliest = trial.l2.integer(result["earliest_ns"])
    check(cutoff - earliest == 2000000000)
    check(cutoff <= proposal["calculation_started_ns"] <= proposal["frozen_at_ns"])
    check(proposal["activation_ns"] == window + activation * INTERVAL)
    check(proposal["activation_ns"] >= proposal["frozen_at_ns"] + 250000000)
    selected = result["calibration"]["selected"]
    check(type(selected) is list and 8 <= len(selected) <= 16)
    ids = [row["frame_id"] for row in selected]
    times = [trial.l2.integer(row["received_ns"]) for row in selected]
    check(all(type(i) is int and i > 0 for i in ids))
    check(all(a < b for a, b in zip(ids, ids[1:])))
    check(all(a <= b for a, b in zip(times, times[1:])) and times[0] < times[-1])
    check(all(earliest <= t < cutoff for t in times))
    check(all(row["phase_ns"] == t % INTERVAL for row, t in zip(selected, times)))
    phases = {
        "frozen": (window + old_offset) % INTERVAL,
        "recalibrated": (window + new_offset) % INTERVAL,
    }
    hits = {p: sum(0 < (q - t) % INTERVAL <= AGE for t in times) for p, q in phases.items()}
    # A rate cap avoids forecasts > one decision per bucket during clustered
    # input. It does not assert that overlapping receipt windows are executable.
    rate = min(1.0, INTERVAL * (len(times) - 1) / (times[-1] - times[0]))
    delta = rate * (hits["recalibrated"] - hits["frozen"]) / len(times)
    weights = [0.0 if slot < activation else delta for slot in range(600, 1200)]
    return dict(
        status="AVAILABLE",
        prefix_cutoff_ns=cutoff,
        latest_input_ns=times[-1],
        selected_frame_ids=ids,
        phase_ns=phases,
        alignment_hits=hits,
        selected_receipts=len(times),
        mean_update_rate_per_bucket_capped=rate,
        predicted_difference_per_active_bucket=delta,
        nominal_activation_bucket=activation,
        post_bucket_predictions=weights,
        predicted_full_post_ready_difference=sum(weights),
    )


def methods():
    root = Path(__file__).resolve().parents[2]
    path = Path(__file__)
    return {
        **replication.methods(),
        str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest(),
    }


def capture(root):
    root = Path(root)
    check(not root.exists())
    root.mkdir(parents=True)
    (root / "plan.json").write_bytes(trial.native.encoded(PLAN))
    (root / "methods.json").write_bytes(trial.native.encoded(methods()))
    began = time.monotonic_ns()
    # No diagnostics or outcome read between sessions/batches, no retries.
    replication.capture(root / "source")
    (root / "capture.json").write_bytes(
        trial.native.encoded(
            dict(
                started_ns=began,
                finished_ns=time.monotonic_ns(),
                clock_implementation=time.get_clock_info("monotonic").implementation,
                returned=True,
                per_session_predictions_written_live=False,
            )
        )
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    args = parser.parse_args(argv)
    capture(args.source)
    print(
        json.dumps(
            dict(status="CAPTURE_RETURNED", source=str(args.source), outcomes_inspected=False),
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

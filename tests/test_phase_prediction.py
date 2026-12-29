"""Prospective receipt-only forecasts use bounded prefixes and fixed gates."""

from copy import deepcopy
import unittest

from research.marketdata import phase_prediction as p


def inputs(old_phase=5000000, new_phase=20000000, receipt_phase=10000000, n=16):
    window = 1000000000000
    earliest = window + 30000000000
    selected = [
        dict(
            frame_id=i + 1,
            received_ns=earliest + receipt_phase + i * 100000000,
            phase_ns=receipt_phase,
        )
        for i in range(n)
    ]
    proposal = dict(
        result=dict(
            status="OK",
            earliest_ns=earliest,
            cutoff_ns=earliest + 2000000000,
            calibration=dict(selected=selected),
        ),
        activation_bucket=650,
        activation_ns=window + 650 * p.INTERVAL,
        calculation_started_ns=earliest + 2000000000,
        frozen_at_ns=earliest + 2001000000,
        new_offset_ns=new_phase,
    )
    schedule = dict(window_start_ns=window, initial_offset_ns=old_phase)
    return proposal, schedule


class ForecastTests(unittest.TestCase):
    def test_receipt_alignment_can_predict_gain_with_fixed_timing(self):
        value = p.forecast(*inputs())
        self.assertEqual(value["alignment_hits"], dict(frozen=0, recalibrated=16))
        self.assertEqual(value["mean_update_rate_per_bucket_capped"], 0.5)
        self.assertEqual(value["predicted_full_post_ready_difference"], 275)
        self.assertEqual(len(value["post_bucket_predictions"]), 600)
        self.assertEqual(value["post_bucket_predictions"][:50], [0.0] * 50)
        self.assertEqual(value["post_bucket_predictions"][50:], [0.5] * 550)

    def test_same_schedule_forecasts_zero_without_removing_gap_slots(self):
        value = p.forecast(*inputs(new_phase=5000000))
        self.assertEqual(value["predicted_full_post_ready_difference"], 0.0)
        self.assertEqual(len(value["post_bucket_predictions"]), 600)

    def test_negative_receipt_opportunity_is_retained(self):
        value = p.forecast(*inputs(old_phase=20000000, new_phase=5000000))
        self.assertEqual(value["predicted_full_post_ready_difference"], -275)

    def test_receipt_age_zero_is_unavailable_twenty_ms_is_inclusive(self):
        value = p.forecast(*inputs(old_phase=10000000, new_phase=30000000))
        self.assertEqual(value["alignment_hits"], dict(frozen=0, recalibrated=16))
        value = p.forecast(*inputs(new_phase=30000001))
        self.assertEqual(value["alignment_hits"]["recalibrated"], 0)

    def test_only_eight_to_sixteen_receipts_are_accepted(self):
        for n in (7, 17):
            with self.assertRaises(ValueError):
                p.forecast(*inputs(n=n))
        self.assertEqual(p.forecast(*inputs(n=8))["selected_receipts"], 8)

    def test_future_receipt_or_wrong_phase_or_duplicate_fails(self):
        for mutate in (
            lambda x: x[-1].update(received_ns=1032000000000),
            lambda x: x[-1].update(phase_ns=0),
            lambda x: x[-1].update(frame_id=1),
            lambda x: x.reverse(),
        ):
            proposal, schedule = inputs()
            mutate(proposal["result"]["calibration"]["selected"])
            with self.assertRaises(ValueError):
                p.forecast(proposal, schedule)

    def test_preactivation_input_and_future_only_lead_are_enforced(self):
        for mutate in (
            lambda x: x.update(activation_bucket=599),
            lambda x: x.update(activation_ns=x["activation_ns"] - 1),
            lambda x: x.update(frozen_at_ns=x["activation_ns"] - 249999999),
            lambda x: x["result"].update(cutoff_ns=x["result"]["cutoff_ns"] + 1),
        ):
            proposal, schedule = inputs()
            mutate(proposal)
            with self.assertRaises(ValueError):
                p.forecast(proposal, schedule)

    def test_outcomes_and_future_frames_cannot_change_forecast(self):
        proposal, schedule = inputs()
        expected = p.forecast(proposal, schedule)
        altered = deepcopy(proposal)
        altered.update(
            ready_difference=999,
            applied=False,
            future_frames=[dict(received_ns=9999999999999)],
            worker_completion_ns=1,
        )
        self.assertEqual(p.forecast(altered, schedule), expected)

    def test_missing_proposal_is_unavailable_not_zero_forecast(self):
        proposal, schedule = inputs()
        proposal["result"]["status"] = "FAILED"
        self.assertEqual(p.forecast(proposal, schedule)["status"], "UNAVAILABLE")
        proposal["result"]["status"] = "OK"
        proposal["activation_bucket"] = None
        self.assertEqual(p.forecast(proposal, schedule)["status"], "UNAVAILABLE")

    def test_capture_plan_keeps_original_timing_limits_and_exposes_scope(self):
        for key in (
            "interval_ns",
            "maximum_lateness_ns",
            "maximum_feature_age_ns",
            "metadata_age_limit_ns",
            "sessions",
            "batches",
            "slots_per_session",
        ):
            self.assertEqual(p.PLAN[key], p.replication.PLAN[key])
        self.assertFalse(p.PLAN["orders_enabled"])
        self.assertFalse(p.PLAN["production_policy_selected"])
        self.assertIn("not emitted by a live model", p.__doc__)
        self.assertIn("each of the three", p.PLAN["screen"])


if __name__ == "__main__":
    unittest.main()

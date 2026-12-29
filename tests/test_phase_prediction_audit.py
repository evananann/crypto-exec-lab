"""Fixed prospective scoring cannot turn ties, failures or a losing batch into support."""

from copy import deepcopy
import math
import unittest

from research.marketdata import phase_prediction_audit as a


def sessions():
    return [
        dict(
            session=i,
            batch=i // 6,
            outcome="COMPLETED",
            feature_parity=True,
            forecast=dict(status="AVAILABLE", predicted_full_post_ready_difference=i + 1.0),
            post_ready_difference=i + 1,
            post_receipt_opportunity_difference=i + 2,
        )
        for i in range(18)
    ]


class ScoringTests(unittest.TestCase):
    def test_average_ranks_handle_ties_and_negative_values(self):
        self.assertEqual(a.ranks([3, -1, 3, 0]), [3.5, 1.0, 3.5, 2.0])
        self.assertEqual(a.ranks([0, 0, 0]), [2.0, 2.0, 2.0])

    def test_metrics_count_exact_signs_including_ties(self):
        m = a.metrics([-2, 0, 4], [-1, 0, 2])
        self.assertEqual(m["exact_sign_agreements_including_ties"], 3)
        self.assertEqual(m["prediction_mae"], 1)
        self.assertEqual(m["zero_baseline_mae"], 1)
        self.assertEqual(m["mean_signed_error"], 1 / 3)
        self.assertAlmostEqual(m["spearman_average_ties"], 1)

    def test_rank_undefined_is_not_zero_or_significance(self):
        m = a.metrics([0, 0], [1, -1])
        self.assertIsNone(m["spearman_average_ties"])
        self.assertFalse(m["rank_variance_available"])
        values = sessions()
        for s in values:
            s["forecast"]["predicted_full_post_ready_difference"] = 0
        self.assertEqual(a.screen(values)["status"], "INCONCLUSIVE_NO_RANK_VARIATION")

    def test_nonfinite_empty_boolean_or_unaligned_values_fail(self):
        for x, y in (
            ([], []),
            ([1], [1, 2]),
            ([float("nan")], [1]),
            ([math.inf], [0]),
            ([True], [1]),
        ):
            with self.assertRaises(ValueError):
                a.metrics(x, y)

    def test_support_requires_all_three_batches_and_positive_rank(self):
        result = a.screen(sessions())
        self.assertEqual(result["status"], "DESCRIPTIVE_SUPPORT")
        self.assertEqual(result["ready"]["sessions"], 18)
        self.assertEqual(len(result["batches"]), 3)
        self.assertTrue(all(b["ready"]["mae_improvement_over_zero"] > 0 for b in result["batches"]))

    def test_pooled_error_improvement_cannot_hide_bad_batch(self):
        values = sessions()
        for s in values[:6]:
            s["forecast"]["predicted_full_post_ready_difference"] = 0
        result = a.screen(values)
        self.assertGreater(result["ready"]["mae_improvement_over_zero"], 0)
        self.assertEqual(result["status"], "SCREEN_FAILED")
        self.assertEqual(result["batches"][0]["ready"]["mae_improvement_over_zero"], 0)

    def test_opposite_ranking_is_retained_and_fails(self):
        values = sessions()
        for s in values:
            s["forecast"]["predicted_full_post_ready_difference"] = 18 - s["session"]
        result = a.screen(values)
        self.assertLess(result["ready"]["spearman_average_ties"], 0)
        self.assertEqual(result["status"], "SCREEN_FAILED")

    def test_unavailable_forecast_or_parity_failure_blocks_all_scoring(self):
        original = sessions()
        for mutate in (
            lambda s: s.update(outcome="RETAINED_FAILURE"),
            lambda s: s.update(feature_parity=False),
            lambda s: s["forecast"].update(status="UNAVAILABLE"),
        ):
            values = deepcopy(original)
            mutate(values[3])
            result = a.screen(values)
            self.assertEqual(result["status"], "INCONCLUSIVE_INCOMPLETE")
            self.assertIsNone(result["ready"])
            self.assertEqual(result["batches"], [])

    def test_missing_duplicate_or_reordered_session_cannot_be_selected_out(self):
        values = sessions()
        for invalid in (
            values[:-1],
            values + [values[-1]],
            list(reversed(values)),
            values[:3] + [values[2]] + values[4:],
        ):
            with self.assertRaises(ValueError):
                a.screen(invalid)

    def test_mislabeled_batches_boolean_parity_or_impossible_counts_fail(self):
        for mutate in (
            lambda s: s.update(batch=2),
            lambda s: s.update(feature_parity="yes"),
            lambda s: s.update(post_ready_difference=601),
            lambda s: s.update(post_receipt_opportunity_difference=True),
        ):
            values = sessions()
            mutate(values[0])
            with self.assertRaises(ValueError):
                a.screen(values)

    def test_publication_forecast_uses_stable_sum_without_changing_weights(self):
        from test_phase_prediction import inputs

        proposal, schedule = inputs()
        selected = proposal["result"]["calibration"]["selected"]
        selected[-1]["received_ns"] += 1
        selected[-1]["phase_ns"] += 1
        raw = a.p.forecast(proposal, schedule)
        stable = a.forecast(proposal, schedule)
        self.assertEqual(stable["post_bucket_predictions"], raw["post_bucket_predictions"])
        self.assertEqual(
            stable["predicted_full_post_ready_difference"],
            math.fsum(raw["post_bucket_predictions"]),
        )
        self.assertAlmostEqual(
            stable["predicted_full_post_ready_difference"],
            raw["predicted_full_post_ready_difference"],
            places=10,
        )

    def test_early_termination_is_reported_not_approved_as_complete(self):
        schedule = dict(frozen_at_ns=120, window_start_ns=150, source_deadline_ns=250)
        self.assertTrue(a.envelope_check(100, 200, 110, schedule, False))
        with self.assertRaises(ValueError):
            a.envelope_check(100, 200, 110, schedule, True)
        self.assertFalse(a.envelope_check(100, 300, 110, schedule, True))

    def test_partial_envelope_still_rejects_future_or_invalid_actual_clocks(self):
        schedule = dict(frozen_at_ns=120, window_start_ns=150, source_deadline_ns=250)
        for available, changed in (
            (99, schedule),
            (201, schedule),
            (110, dict(schedule, frozen_at_ns=201)),
            (130, schedule),
            (110, dict(schedule, source_deadline_ns=149)),
        ):
            with self.assertRaises(ValueError):
                a.envelope_check(100, 200, available, changed, False)

    def test_previous_connection_identity_reference_is_bound(self):
        self.assertEqual(len(a.previous_connections()), 48)


if __name__ == "__main__":
    unittest.main()

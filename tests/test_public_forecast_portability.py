"""Declared numeric precision never relaxes evidence identity or decisions."""

import unittest

from research.verification.public_forecast_replay import ABSOLUTE_FLOAT_TOLERANCE, compare


class PublicForecastPortabilityTests(unittest.TestCase):
    def test_small_floating_point_delta_is_reported_with_a_fixed_absolute_bound(self):
        self.assertEqual(ABSOLUTE_FLOAT_TOLERANCE, 1e-12)
        actual = {
            "metric": [1.0 + 1e-13, -0.25],
            "verdict": "OBSERVED_BENCHMARK_FAILURE",
            "count": 130,
        }
        expected = {"metric": [1.0, -0.25], "verdict": "OBSERVED_BENCHMARK_FAILURE", "count": 130}
        difference = compare(actual, expected)
        self.assertGreater(difference, 0)
        self.assertLess(difference, ABSOLUTE_FLOAT_TOLERANCE)

    def test_larger_or_relative_only_numeric_differences_fail(self):
        for a, b in (
            (1.0 + 1e-9, 1.0),
            (1000000000.01, 1000000000.0),
            (float("nan"), 1.0),
            (float("inf"), 1.0),
        ):
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                compare(a, b)

    def test_types_counts_categories_inventory_and_order_are_exact(self):
        for a, b in (
            (True, 1),
            (130, 131),
            (130.0, 130),
            ("FURTHER_RESEARCH_ONLY", "OBSERVED_BENCHMARK_FAILURE"),
            ({"a": 1}, {"a": 1, "b": 2}),
            ([1, 2], [2, 1]),
            ([1], [1, 2]),
            (None, 0),
        ):
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                compare(a, b)
        self.assertEqual(compare({"a": [None, True, 130, 0.0]}, {"a": [None, True, 130, 0.0]}), 0)

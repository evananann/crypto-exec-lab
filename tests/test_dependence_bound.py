"""Independent finite-state and rational checks for conditional covariance bounds."""

from contextlib import redirect_stdout
from fractions import Fraction as F
from itertools import product
import io
import math
import unittest

from research.bot import core, dependence_bound as b


def example():
    return core.strict_json(b.EXAMPLE.read_bytes())


class BoundTests(unittest.TestCase):
    def test_finite_state_chain_variance_matches_exact_covariance_sum(self):
        # Exhaust all stationary +/-1 paths, weighting each transition exactly.
        for n in (1, 2, 5):
            for rho in (F(0), F(1, 2), F(4, 5)):
                mass = mean = second = F(0)
                for path in product((-1, 1), repeat=n):
                    weight = F(1, 2)
                    for left, right in zip(path, path[1:]):
                        weight *= (1 + rho * left * right) / 2
                    value = F(sum(path), n)
                    mass += weight
                    mean += weight * value
                    second += weight * value * value
                exact = (n + 2 * sum((n - k) * rho**k for k in range(1, n))) / n**2
                self.assertEqual((mass, mean, second), (1, 0, exact))
                self.assertLessEqual(second, b.variance_bound(n, F(1), rho))

    def test_common_and_individual_shocks_give_all_five_claimed_variances(self):
        from research.bot.case_bootstrap_diagnostic import contrasts

        observations = [
            contrasts([F(state[0] + state[i + 1], 2) for i in range(4)])
            for state in product((-1, 1), repeat=5)
        ]
        for j in range(5):
            self.assertEqual(sum(x[j] for x in observations), 0)
            self.assertEqual(sum(x[j] ** 2 for x in observations) / 32, F(1, 2))
        # Five claims are dependent, so a cross-claim independence shortcut is invalid.
        self.assertTrue(all(x[4] == x[2] + x[3] for x in observations))

    def test_required_points_are_exact_minima_for_all_fixed_stresses(self):
        r = b.evaluate(example())
        for multiplier, expected in ((1, 16200), (2, 32400), (4, 64800)):
            row = r["scenarios"][int(math.log2(multiplier))]
            self.assertEqual(row["required_points"], expected)
            self.assertTrue(row["exact_requirement_verified"])
            self.assertTrue(row["predecessor_fails"])
            self.assertEqual(row["opportunity_span_ms"], expected * 10000)
        self.assertEqual(
            b.evaluate({**example(), "correlation_decay_upper": 0})["scenarios"][0][
                "required_points"
            ],
            1800,
        )
        self.assertFalse(r["all_stresses_meet_design"])
        self.assertEqual(r["outcomes_read"], 0)
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        for key in (
            "holdout_enrolled",
            "covariance_assumptions_validated",
            "formal_power_established",
            "market_coverage_validated",
            "deployment_authorized",
            "original_case_protocol_changed",
        ):
            self.assertIs(r[key], False)

    def test_exact_design_condition_agrees_with_squared_radical_inequality(self):
        # alpha=beta=1/4 makes the threshold sqrt(80*V), with rational square.
        for n in (1, 3, 20, 80, 81):
            for gap in (F(1, 10), F(1), F(2), F(20)):
                actual = b.clears_design(n, F(1), F(0), gap, F(1, 4), F(3, 4))
                self.assertEqual(actual, gap**2 >= 80 * b.variance_bound(n, F(1), F(0)))
        self.assertEqual(b.required_points(F(1), F(0), F(1), F(1, 4), F(3, 4)), 80)

    def test_design_cap_and_single_point_are_explicit(self):
        tiny = b.evaluate({**example(), "anticipated_effect_bps": 1e-12})
        self.assertTrue(all(s["required_points"] is None for s in tiny["scenarios"]))
        self.assertTrue(all(s["opportunity_span_ms"] is None for s in tiny["scenarios"]))
        huge = b.evaluate({**example(), "anticipated_effect_bps": 1000000})
        self.assertTrue(
            all(
                s["required_points"] == 1 and s["predecessor_fails"] is None
                for s in huge["scenarios"]
            )
        )

    def test_outward_radius_and_endpoints_include_exact_rational_interval(self):
        for value in (F(1, 3), F(1, 10**20), F(10**12), F(1, 36)):
            upper = b.sqrt_upper(value)
            self.assertGreaterEqual(F.from_float(upper) ** 2, value)
            self.assertLess(F.from_float(math.nextafter(upper, 0)) ** 2, value)
        centers = [F(1, 10), F(-1, 3), F(10**15) + F(1, 3), F(0), F(1, 7)]
        result = b.interval(centers, 16200, F(1, 2), F(4, 5), F(1, 20))
        radius = F.from_float(result["radius_bps"])
        for center, (lo, hi) in zip(centers, result["intervals"], strict=True):
            self.assertLessEqual(F.from_float(lo), center - radius)
            self.assertGreaterEqual(F.from_float(hi), center + radius)

    def test_unknown_family_member_withholds_every_interval(self):
        result = b.interval([F(0), F(0), None, F(0), F(0)], 120, F(1, 2), F(4, 5), F(1, 20))
        self.assertEqual(result["status"], "WITHHELD_UNKNOWN_MEAN")
        self.assertIsNone(result["intervals"])

    def test_schema_rejects_outcomes_and_invalid_assumptions(self):
        for changes in (
            {"schema_version": True},
            {"evaluation_points": True},
            {"correlation_decay_upper": 1},
            {"variance_upper_bps2": 0},
            {"anticipated_effect_bps": 0},
            {"family_power": 1},
            {"family_alpha": float("nan")},
            {"variance_upper_bps2": float("inf")},
            {"outcomes": []},
            {"evidence_kind": "market_validated"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                b.evaluate({**example(), **changes})
        for value in (F(0), F(-1), F(1, 10**1000)):
            with self.assertRaises(ValueError):
                b.sqrt_upper(value)
        with self.assertRaises(ValueError):
            b.interval([None] * 5, 0, F(1), F(0), F(1, 20))

    def test_grid_changes_duration_without_claiming_new_covariance_evidence(self):
        first = b.evaluate(example())
        second = b.evaluate({**example(), "opportunity_grid_ms": 20000})
        for x, y in zip(first["scenarios"], second["scenarios"], strict=True):
            self.assertEqual(x["required_points"], y["required_points"])
            self.assertEqual(2 * x["opportunity_span_ms"], y["opportunity_span_ms"])
        self.assertIn("per-grid-step", " ".join(second["limitations"]))

    def test_cli_sanitizes_missing_file(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(b.main(["--request", "/nonexistent/private-file"]), 2)
        self.assertNotIn("/nonexistent", output.getvalue())


if __name__ == "__main__":
    unittest.main()

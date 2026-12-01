"""Loss identities and leakage controls, checked without market outcome attribution."""

from copy import deepcopy
from decimal import Decimal
import unittest
from unittest.mock import patch

import numpy as np

from research.autolab import error_attribution as study


def example():
    y = np.array([10.0, 0.0, 0.0, 0.0])
    return y, dict(
        local=np.zeros(4),
        zero=np.zeros(4),
        training_mean=np.zeros(4),
        local_plus_binance_lag_0=np.ones(4),
    )


class AttributionTests(unittest.TestCase):
    def test_training_thresholds_ignore_evaluation_and_unavailable_targets(self):
        data = dict(
            target=np.array([0.0, 1.0, 2.0, 3.0, 999.0, float("nan")]),
            eligible=np.array([True, True, True, True, True, False]),
            phase=np.array([1, 1, 1, 1, 3, 1]),
        )
        first = study.cutoffs(data)
        data["target"][4] = -1e20
        second = study.cutoffs(data)
        self.assertEqual(first, second)
        self.assertEqual(first["training_points"], 4)
        self.assertAlmostEqual(first["p90_bps"], 2.7)
        self.assertAlmostEqual(first["p99_bps"], 2.97)
        data["eligible"][:] = False
        with self.assertRaisesRegex(ValueError, "training targets"):
            study.cutoffs(data)

    def test_squared_improvement_can_coexist_with_absolute_deterioration(self):
        y, predictions = example()
        with patch("numpy.linalg.solve", side_effect=AssertionError("no fitting")):
            result = study.attribute(y, predictions, [1.0, 5.0])
        pair = result["comparisons"]["local_plus_binance_lag_0_vs_local"]
        # Independent exact Decimal oracle: (100 - (81+1+1+1))/4 = 4.
        oracle_mse = (Decimal(100) - sum(Decimal(x) ** 2 for x in (9, 1, 1, 1))) / 4
        oracle_mae = (Decimal(10) - sum(Decimal(x) for x in (9, 1, 1, 1))) / 4
        self.assertEqual(pair["overall"]["mse_improvement_bps_squared"], float(oracle_mse))
        self.assertEqual(pair["overall"]["mae_improvement_bps"], float(oracle_mae))
        ordinary = pair["groups"]["ordinary"]
        extreme = pair["groups"]["extreme"]
        self.assertEqual(ordinary["mae_contribution_bps"], -0.75)
        self.assertEqual(extreme["mae_contribution_bps"], 0.25)
        self.assertEqual(ordinary["mse_contribution_bps_squared"], -0.75)
        self.assertEqual(extreme["mse_contribution_bps_squared"], 4.75)
        self.assertEqual(
            sum(g["mse_alignment_contribution_bps_squared"] for g in pair["groups"].values()), 5.0
        )
        self.assertEqual(
            sum(g["mse_adjustment_penalty_bps_squared"] for g in pair["groups"].values()), 1.0
        )

    def test_empty_bins_stay_empty_and_conditional_means_are_not_added(self):
        y, p = example()
        result = study.attribute(y, p, [1.0, 5.0])
        self.assertEqual(result["groups"]["large"]["points"], 0)
        self.assertIsNone(result["groups"]["large"]["models"]["local"]["mae_bps"])
        self.assertEqual(result["groups"]["large"]["models"]["local"]["mae_contribution_bps"], 0.0)
        contribution = sum(
            g["models"]["local"]["mae_contribution_bps"] for g in result["groups"].values()
        )
        self.assertEqual(contribution, 2.5)
        self.assertEqual(result["groups"]["extreme"]["models"]["local"]["mae_bps"], 10.0)

    def test_boundaries_and_duplicate_cutoffs_keep_declared_partition(self):
        y = np.array([-5.0, -1.0, 0.0, 1.0, 5.0, 6.0])
        p = {n: np.zeros(len(y)) for n in ("local", "zero", "training_mean")}
        result = study.attribute(y, p, [1.0, 5.0])
        self.assertEqual([g["points"] for g in result["groups"].values()], [3, 2, 1])
        result = study.attribute(y, p, [0.0, 0.0])
        self.assertEqual(result["groups"]["large"]["points"], 0)

    def test_invalid_vectors_and_cutoffs_fail_closed(self):
        y, p = example()
        for edges in ([5, 1], [-1, 1], [0, float("nan")]):
            with self.assertRaises(ValueError):
                study.attribute(y, p, edges)
        p["zero"] = np.zeros(3)
        with self.assertRaisesRegex(ValueError, "aligned finite"):
            study.attribute(y, p, [1, 5])
        y, p = example()
        y[0] = float("nan")
        with self.assertRaises(ValueError):
            study.attribute(y, p, [1, 5])

    def test_corrupted_contributions_do_not_pass_conservation(self):
        y, p = example()
        result = study.attribute(y, p, [1, 5])
        changed = deepcopy(result)
        changed["comparisons"]["local_plus_binance_lag_0_vs_local"]["groups"]["ordinary"][
            "mse_contribution_bps_squared"
        ] += 1
        with self.assertRaises(ValueError):
            study.conserve(changed)

    def test_protocol_pins_existing_data_and_explicit_posthoc_scope(self):
        value = study.protocol()
        self.assertEqual(value["threshold_rule"]["quantiles"], [0.9, 0.99])
        self.assertIn("Post-hoc", value["scope"])
        self.assertEqual(len(value["windows"]), 3)
        self.assertFalse(value["deployment_authorized"])


class PublishedAttributionTests(unittest.TestCase):
    def test_actual_report_reproduces_without_fitting(self):
        from pathlib import Path
        from research.autolab import native_forecast as engine

        folder = Path(__file__).resolve().parents[1] / "reports/error_attribution_20261201"
        with patch.object(engine, "fit", side_effect=AssertionError("no model fitting")):
            with patch("numpy.linalg.solve", side_effect=AssertionError("no fitting solve")):
                value = study.verify_published(folder)
        self.assertEqual(value["windows_verified"], 3)
        self.assertTrue(value["blocked_date_retained"])
        self.assertEqual(value["new_market_observations"], 0)

    def test_changed_protocol_copy_fails_before_recomputation(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "protocol.json").write_bytes(study.PROTOCOL.read_bytes() + b" ")
            with patch.object(study, "compute", side_effect=AssertionError("hash check first")):
                with self.assertRaisesRegex(ValueError, "protocol copy changed"):
                    study.verify_published(folder)

"""Chronological ablation tests with synthetic prices only."""

import unittest
from unittest.mock import patch
import numpy as np
from research.autolab import native_forecast as study
from research.autolab.native_grid import design, query_grids, DTYPE


def synthetic():
    spec = design()
    _, grids = query_grids(spec)
    arrays = {}
    for venue, grid in grids.items():
        rows = np.zeros(len(grid), dtype=DTYPE)
        rows["query_ms"] = grid
        rows["event_ms"] = grid - 1
        rows["line"] = np.arange(len(grid)) + 1
        rows["bid"] = 100 + np.sin((grid - grid[0]) / 10000) * 0.01
        rows["ask"] = rows["bid"] + 0.001
        rows["state"] = 1
        arrays[venue] = rows
    return spec, arrays


class ForecastTests(unittest.TestCase):
    def test_boundary_common_support_and_missing_target(self):
        spec, arrays = synthetic()
        data = study.build_features(arrays["okx"], arrays["binance"], spec)
        self.assertFalse(data["eligible"][0])
        self.assertTrue(data["eligible"][6])
        self.assertFalse(data["eligible"][43200 - 10])
        self.assertFalse(data["eligible"][43200])
        self.assertTrue(data["eligible"][43206])
        arrays["binance"]["state"][
            np.searchsorted(arrays["binance"]["query_ms"], data["times"][100] - 100)
        ] = 2
        arrays["okx"]["state"][
            np.searchsorted(arrays["okx"]["query_ms"], data["times"][200] + 5000)
        ] = 0
        changed = study.build_features(arrays["okx"], arrays["binance"], spec)
        self.assertFalse(changed["eligible"][100])
        self.assertFalse(changed["eligible"][200])
        self.assertTrue(np.all(changed["baseline"][~changed["eligible"]] == 0))

    def test_exact_queries_and_stale_or_future_quote_rejected(self):
        rows = np.zeros(2, dtype=DTYPE)
        rows["query_ms"] = [1000, 2000]
        rows["event_ms"] = [499, 2000]
        rows["bid"] = 99
        rows["ask"] = 101
        rows["state"] = 1
        _, valid, _ = study.quotes(rows, np.array([1000, 2000]), 500)
        self.assertFalse(np.any(valid))
        with self.assertRaises(ValueError):
            study.quotes(rows, np.array([1001]), 500)

    def test_zero_leader_nested_equivalence(self):
        rng = np.random.default_rng(25)
        x = rng.normal(size=(100, 3))
        y = x[:, 0] + rng.normal(size=100)
        local = study.fit(x, y)
        nested = np.column_stack([x, np.zeros((100, 2))])
        np.testing.assert_allclose(
            study.predict(local, x), study.predict(study.fit(nested, y), nested), atol=1e-12
        )

    def test_no_evaluation_label_leakage_and_no_refit_verifier(self):
        spec, arrays = synthetic()
        data = study.build_features(arrays["okx"], arrays["binance"], spec)
        first = study.evaluate(data, spec)
        data["target"][data["phase"] == 3] += 1000
        second = study.evaluate(data, spec)
        self.assertEqual(first["models"], second["models"])
        self.assertEqual(first["phases"]["train"], second["phases"]["train"])
        self.assertNotEqual(first["phases"]["evaluation"], second["phases"]["evaluation"])
        with patch.object(study, "fit", side_effect=AssertionError("no fitting")):
            verified = study.evaluate(data, spec, first["models"])
        self.assertEqual(second, verified)
        self.assertFalse(verified["statistical_inference_performed"])
        self.assertEqual(len(verified["phases"]["evaluation"]["paired_mae_improvement_bps"]), 4)

    def test_insufficient_support_blocks_every_fit(self):
        spec, arrays = synthetic()
        data = study.build_features(arrays["okx"], arrays["binance"], spec)
        data["eligible"][:] = False
        with patch.object(study, "fit", side_effect=AssertionError("blocked")):
            result = study.evaluate(data, spec)
        self.assertEqual(result["status"], "BLOCKED_INSUFFICIENT_COMMON_SUPPORT")
        self.assertNotIn("models", result)


class StoredModelAuditTests(unittest.TestCase):
    def test_training_equations_reject_modified_coefficients(self):
        spec, arrays = synthetic()
        data = study.build_features(arrays["okx"], arrays["binance"], spec)
        result = study.evaluate(data, spec)
        with patch.object(study, "fit", side_effect=AssertionError("no refitting")):
            study.verify_training_equations(data, spec, result["models"])
        result["models"]["local"]["beta"][0] += 0.01
        with self.assertRaisesRegex(ValueError, "normal equations"):
            study.verify_training_equations(data, spec, result["models"])

    def test_roundoff_tolerance_does_not_mask_material_changes(self):
        study.assert_close({"x": [1.0 + 1e-12]}, {"x": [1.0]})
        with self.assertRaises(ValueError):
            study.assert_close({"x": [1.001]}, {"x": [1.0]})
        with self.assertRaises(ValueError):
            study.assert_close(float("nan"), 1.0)
        with self.assertRaises(ValueError):
            study.assert_close(True, 1)


class PublishedPriceStudyTests(unittest.TestCase):
    def test_committed_evidence_reproduces_without_refit(self):
        from pathlib import Path

        folder = Path(__file__).resolve().parents[1] / "reports/native_forecast_20261130"
        with patch.object(study, "fit", side_effect=AssertionError("daily audit cannot refit")):
            result = study.verify_published(folder)
        self.assertTrue(result["arithmetic_verified"])
        self.assertFalse(result["refitted"])
        self.assertFalse(result["execution_value_computed"])

    def test_modified_derived_features_fail_before_evaluation(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import shutil

        original = Path(__file__).resolve().parents[1] / "reports/native_forecast_20261130"
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "publication"
            shutil.copytree(original, folder)
            with (folder / "features.npz").open("ab") as stream:
                stream.write(b"corruption")
            with patch.object(study, "evaluate", side_effect=AssertionError("hash gate first")):
                with self.assertRaisesRegex(ValueError, "bindings changed"):
                    study.verify_published(folder)

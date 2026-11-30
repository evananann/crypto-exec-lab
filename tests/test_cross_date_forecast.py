"""Fixed cross-date replication mechanics; synthetic outcomes are not evidence."""

from copy import deepcopy
import unittest
from unittest.mock import patch

import numpy as np

from research.autolab import cross_date_forecast as study
from research.autolab import native_forecast as engine, native_grid
from research.autolab.replication_sources import plan, profile_gate


def simple(n=100):
    data = dict(
        eligible=np.ones(n, dtype=bool),
        baseline=np.zeros((n, 3)),
        leader=np.zeros((4, n, 2)),
        target=np.full(n, 2.0),
        times=np.arange(n, dtype=np.int64) * 1000,
        rejection_names=np.array(["synthetic"]),
        rejection_masks=np.zeros((1, n), dtype=bool),
    )
    models = {"local": dict(center=[0.0] * 3, scale=[1.0] * 3, beta=[1.0, 0.0, 0.0, 0.0])}
    for lag in (0, 100, 500, 1000):
        models[f"local_plus_binance_lag_{lag}"] = dict(
            center=[0.0] * 5, scale=[1.0] * 5, beta=[2.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        )
    return data, models


class ReplicationTests(unittest.TestCase):
    def test_scores_use_fixed_models_without_refit_or_recentering(self):
        data, models = simple()
        original = deepcopy(models)
        with patch.object(engine, "fit", side_effect=AssertionError("no refit")):
            with patch("numpy.linalg.solve", side_effect=AssertionError("no fitting solve")):
                result = study.score_day(data, models, 0.25, 10)
                data["target"][:] = -2
                changed = study.score_day(data, models, 0.25, 10)
        self.assertEqual(models, original)
        self.assertEqual(result["losses"]["metrics"]["local"]["mae_bps"], 1.0)
        self.assertEqual(result["losses"]["metrics"]["local_plus_binance_lag_500"]["mae_bps"], 0.0)
        self.assertEqual(result["losses"]["metrics"]["training_mean"]["mae_bps"], 1.75)
        self.assertEqual(changed["losses"]["metrics"]["training_mean"]["mae_bps"], 2.25)
        self.assertEqual(len(result["hourly"]), 24)

    def test_empty_support_blocks_scoring(self):
        data, models = simple()
        data["eligible"][:] = False
        with patch.object(engine, "predict", side_effect=AssertionError("no predictions")):
            result = study.score_day(data, models, 0, 10)
        self.assertEqual(result["status"], "BLOCKED_INSUFFICIENT_COMMON_SUPPORT")
        self.assertNotIn("losses", result)

    def test_no_date_dropping_and_equal_date_aggregation(self):
        data, models = simple()
        scores = study.score_day(data, models, 0, 10)
        spec = plan()
        by_day = {d: deepcopy(scores) for d in spec["dates_utc"]}
        by_day[spec["dates_utc"][0]]["eligible_points"] = 10000
        by_day[spec["dates_utc"][0]]["losses"]["metrics"]["local"]["mae_bps"] = 4.0
        aggregate = study.aggregate(by_day, spec)
        self.assertEqual(aggregate["equal_date_metrics"]["local"]["mae_bps"], 2.0)
        by_day[spec["dates_utc"][1]]["status"] = "BLOCKED_INSUFFICIENT_COMMON_SUPPORT"
        self.assertEqual(study.aggregate(by_day, spec)["status"], "BLOCKED_INCOMPLETE_REPLICATION")
        by_day.pop(spec["dates_utc"][1])
        with self.assertRaisesRegex(ValueError, "every fixed date"):
            study.aggregate(by_day, spec)

    def test_actual_models_remain_bound_to_original_training(self):
        with patch.object(engine, "fit", side_effect=AssertionError("no refitting")):
            models, mean = study.frozen_models()
        self.assertEqual(len(models), 5)
        self.assertTrue(np.isfinite(mean))
        self.assertEqual(plan()["dates_utc"], ["2023-09-02", "2023-09-03", "2023-09-04"])
        self.assertEqual(
            study.day_design("2023-09-02")["splits_utc_hours"], {"replication": [0, 24]}
        )

    def test_feature_grid_date_and_mask_invariants(self):
        spec = study.day_design("2023-09-02")
        _, grids = native_grid.query_grids(spec)
        samples = {}
        for venue, grid in grids.items():
            rows = np.zeros(len(grid), dtype=native_grid.DTYPE)
            rows["query_ms"] = grid
            rows["event_ms"] = grid - 1
            rows["state"] = 1
            rows["bid"] = 99
            rows["ask"] = 101
            samples[venue] = rows
        features = engine.build_features(samples["okx"], samples["binance"], spec)
        study.feature_gate("2023-09-02", features)
        with self.assertRaisesRegex(ValueError, "calendar"):
            study.feature_gate("2023-09-03", features)
        features["eligible"][100] = False
        with self.assertRaisesRegex(ValueError, "rejection masks"):
            study.feature_gate("2023-09-02", features)

    def test_native_profile_gate_rejects_regression(self):
        profile = dict(
            inspection=dict(
                counts=dict(records=1, event_time_regressions=0), native_member_bytes=10
            ),
            zip_crc_checked=True,
        )
        profile_gate("binance", profile)
        profile["inspection"]["counts"]["event_time_regressions"] = 1
        with self.assertRaisesRegex(ValueError, "do not repair"):
            profile_gate("binance", profile)

    def test_source_commit_is_explicit_and_not_executable_input(self):
        with self.assertRaisesRegex(ValueError, "exact source-identity commit"):
            study.verify_committed_sources("main; echo unsafe")
        with self.assertRaisesRegex(ValueError, "exact source-identity commit"):
            study.verify_committed_sources("main")


class SourceIdentityTests(unittest.TestCase):
    def test_fixed_failure_is_preserved_not_replaced(self):
        import json

        value = json.loads(study.SOURCES.read_bytes())
        study.validate_source_manifest(value)
        first = value["dates"]["2023-09-02"]
        result = study.blocked_result("2023-09-02", first)
        self.assertIsNone(result["eligible_points"])
        self.assertEqual(result["evaluated_points"], 0)
        self.assertNotIn("losses", result)
        with self.assertRaisesRegex(ValueError, "silently dropped"):
            first["status"] = "SOURCE_STRUCTURE_PASSED"
            study.validate_source_manifest(value)

    def test_missing_date_cannot_be_hidden(self):
        import json

        value = json.loads(study.SOURCES.read_bytes())
        value["dates"].pop("2023-09-02")
        with self.assertRaisesRegex(ValueError, "date membership"):
            study.validate_source_manifest(value)


class PublishedReplicationTests(unittest.TestCase):
    def test_published_partial_result_verifies_without_solving(self):
        from pathlib import Path

        folder = Path(__file__).resolve().parents[1] / "reports/cross_date_forecast_20261130"
        with patch.object(engine, "fit", side_effect=AssertionError("no fitting")):
            with patch("numpy.linalg.solve", side_effect=AssertionError("no fitting solve")):
                result = study.verify_published(folder)
        self.assertEqual(result["status"], "BLOCKED_INCOMPLETE_REPLICATION")
        self.assertEqual(result["dates_verified"], 3)
        self.assertFalse(result["models_refitted"])

    def test_blocked_date_cannot_gain_a_feature_artifact(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import shutil

        original = Path(__file__).resolve().parents[1] / "reports/cross_date_forecast_20261130"
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "report"
            shutil.copytree(original, folder)
            (folder / "2023-09-02-features.npz").write_bytes(b"not an admitted experiment")
            with self.assertRaisesRegex(ValueError, "blocked date"):
                study.verify_published(folder)

"""Retrospective chronological fitting cannot consume evaluation targets."""

from contextlib import redirect_stdout
from copy import deepcopy
from fractions import Fraction
from http.server import ThreadingHTTPServer
import io
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener

import numpy as np

from research.bot import core, retained_model_ablation as study, server


class ModelAblationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = study.source_inputs()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def replace_targets(self, inputs, day):
        name = day + "-targets.csv"
        rows = study.rows(inputs[name])
        for row in rows:
            row["target_bps"] = "9.12345678901234567"
        inputs[name] = study.models.csv_bytes(rows, study.TARGET_FIELDS)

    def reindex(self, out):
        (out / "checksums.json").write_bytes(
            core.encoded({p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"})
        )

    def test_full_calendars_and_both_evaluation_dates_remain(self):
        _, records, r = study.calculate(self.inputs)
        self.assertEqual(len(records), 260)
        self.assertEqual(list(r["sessions"]), list(study.DAYS[1:]))
        self.assertEqual(r["training_rows"], 130)
        self.assertTrue(all(s["opportunities"] == 130 for s in r["sessions"].values()))
        self.assertFalse(r["independent_holdout"])
        self.assertEqual(r["trading_decision"], "DO_NOT_DEPLOY")

    def test_evaluation_targets_cannot_change_coefficients_model_id_or_predictions(self):
        a_model, a_rows, a_result = study.calculate(self.inputs)
        changed = dict(self.inputs)
        for day in study.DAYS[1:]:
            self.replace_targets(changed, day)
        b_model, b_rows, b_result = study.calculate(changed)
        self.assertEqual(a_model, b_model)
        self.assertEqual(a_result["model_id"], b_result["model_id"])
        for a, b in zip(a_rows, b_rows, strict=True):
            for policy in study.POLICIES:
                self.assertEqual(a[policy + "_prediction_bps"], b[policy + "_prediction_bps"])
        self.assertNotEqual(a_result["combined"]["metrics"], b_result["combined"]["metrics"])

    def test_training_targets_do_change_both_fitted_models(self):
        before, _, _ = study.calculate(self.inputs)
        changed = dict(self.inputs)
        self.replace_targets(changed, study.DAYS[0])
        after, _, _ = study.calculate(changed)
        for policy in ("local", "cross_venue"):
            self.assertNotEqual(before["coefficients"][policy], after["coefficients"][policy])

    def test_fits_numerically_agree_with_independent_numpy_ridge(self):
        training = study.aligned(self.inputs)[study.DAYS[0]]
        weights = study.fit(training)
        x = np.array([[float(v) for v in study.models.inputs(f)] for f, _ in training])
        y = np.array([float(v) for _, v in training])
        for policy, d in (("local", 3), ("cross_venue", 4)):
            z = x[:, :d]
            penalty = np.eye(d)
            penalty[0, 0] = 0
            expected = np.linalg.solve(z.T @ z + penalty, z.T @ y)
            actual = np.array([float(Fraction(int(n), int(q))) for n, q in weights[policy]])
            np.testing.assert_allclose(actual, expected, rtol=1e-10, atol=1e-10)

    def test_leader_feature_is_excluded_from_local_forecast(self):
        training = study.aligned(self.inputs)[study.DAYS[0]]
        weights = study.fit(training)
        row = deepcopy(training[0][0])
        before = study.predict(weights, row)
        row["leader_momentum_bps"] = "99.000000"
        after = study.predict(weights, row)
        self.assertEqual(before["local"], after["local"])
        self.assertNotEqual(before["cross_venue"], after["cross_venue"])
        self.assertEqual(after["zero"], "0.000000000000")

    def test_all_policies_use_identical_target_precision(self):
        _, records, _ = study.calculate(self.inputs)
        original = [
            r for day in study.DAYS[1:] for r in study.rows(self.inputs[day + "-targets.csv"])
        ]
        self.assertEqual([r["target_bps"] for r in records], [r["target_bps"] for r in original])

    def test_missing_duplicate_shifted_or_unavailable_rows_block_instead_of_pairwise_deletion(self):
        name = study.DAYS[1] + "-features.csv"
        original = study.rows(self.inputs[name])
        for mode in ("missing", "duplicate", "shifted", "unavailable", "future_source"):
            rows = deepcopy(original)
            if mode == "missing":
                rows.pop()
            elif mode == "duplicate":
                rows[1] = dict(rows[0])
            elif mode == "shifted":
                rows[0]["decision_time_ms"] = str(int(rows[0]["decision_time_ms"]) + 1)
            elif mode == "unavailable":
                rows[0]["decision_status"] = "MISSING"
            else:
                rows[0]["max_source_available_ns"] = rows[0]["information_cutoff_ns"]
            changed = dict(self.inputs)
            changed[name] = study.models.csv_bytes(rows, study.features.FIELDS)
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                study.calculate(changed)

    def test_nonfinite_extreme_or_invalid_targets_block(self):
        for value in ("NaN", "Infinity", "-Infinity", "1e-99999999", "1001", "1/2", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                study.number(value)

    def test_no_evaluation_refit_is_performed(self):
        with patch.object(study, "fit", wraps=study.fit) as fit:
            study.calculate(self.inputs)
        self.assertEqual(fit.call_count, 1)
        self.assertEqual(len(fit.call_args.args[0]), 130)

    def test_equal_predictions_have_zero_paired_difference(self):
        r = study.metrics(
            [
                dict(
                    target_bps="1",
                    zero_prediction_bps="0",
                    local_prediction_bps="0",
                    cross_venue_prediction_bps="0",
                )
            ]
        )
        self.assertEqual(r["cross_venue_mae_reduction_vs_local_bps"], "0.000000000000")
        self.assertFalse(r["observed_beats_both"])

    def test_independent_exact_loss_arithmetic(self):
        r = study.metrics(
            [
                dict(
                    target_bps="2",
                    zero_prediction_bps="0",
                    local_prediction_bps="1",
                    cross_venue_prediction_bps="1.5",
                ),
                dict(
                    target_bps="-2",
                    zero_prediction_bps="0",
                    local_prediction_bps="-1",
                    cross_venue_prediction_bps="-1.5",
                ),
            ]
        )
        self.assertEqual(r["metrics"]["cross_venue"]["mae_bps"], "0.500000000000")
        self.assertEqual(r["metrics"]["cross_venue"]["mse_bps_squared"], "0.250000000000")
        self.assertEqual(r["cross_venue_mae_reduction_vs_local_bps"], "0.500000000000")
        self.assertTrue(r["observed_beats_both"])

    def test_observed_mixed_session_result_is_not_pooled_into_success(self):
        _, _, r = study.calculate(self.inputs)
        self.assertTrue(r["combined"]["observed_beats_both"])
        self.assertFalse(r["sessions"][study.DAYS[1]]["observed_beats_both"])
        self.assertEqual(r["finding"], "DESCRIPTIVE_BENCHMARK_FAILURE")
        self.assertFalse(r["advancement_authorized"])

    def test_fresh_write_portable_verify_and_no_overwrite(self):
        out = self.root / "fresh"
        study.write(out)
        moved = self.root / "moved"
        shutil.move(out, moved)
        self.assertEqual(study.verify(moved)["evaluation_rows"], 260)
        with self.assertRaises(ValueError):
            study.write(moved)

    def test_reindexed_model_coefficient_tamper_is_rejected(self):
        out = self.root / "tamper"
        study.write(out)
        path = out / "model.json"
        model = core.strict_json(path.read_bytes())
        model["coefficients"]["local"][0] = ["0", "1"]
        path.write_bytes(core.encoded(model))
        self.reindex(out)
        with self.assertRaises(ValueError):
            study.verify(out)

    def test_reindexed_forecast_target_or_verdict_tamper_is_rejected(self):
        out = self.root / "tamper"
        study.write(out)
        original = (out / "result.json").read_bytes()
        r = core.strict_json(original)
        r["advancement_authorized"] = True
        (out / "result.json").write_bytes(core.encoded(r))
        self.reindex(out)
        with self.assertRaises(ValueError):
            study.verify(out)
        (out / "result.json").write_bytes(original)
        p = out / "predictions.csv"
        rows = study.rows(p.read_bytes())
        rows[0]["target_bps"] = "0"
        p.write_bytes(study.models.csv_bytes(rows, tuple(rows[0])))
        self.reindex(out)
        with self.assertRaises(ValueError):
            study.verify(out)

    def test_symlink_and_extra_file_block(self):
        out = self.root / "tamper"
        study.write(out)
        path = out / "recipe.json"
        path.unlink()
        path.symlink_to(study.PUBLICATION / "recipe.json")
        with self.assertRaises(ValueError):
            study.verify(out)
        path.unlink()
        path.write_bytes(core.encoded(study.RECIPE))
        (out / "extra").write_text("unexpected")
        with self.assertRaises(ValueError):
            study.verify(out)

    def test_cli_errors_are_sanitized(self):
        log = io.StringIO()
        with (
            patch.object(study, "verify", side_effect=ValueError("private input path")),
            redirect_stdout(log),
        ):
            self.assertEqual(study.main(["verify", "--out", str(self.root)]), 2)
        self.assertNotIn("private input path", log.getvalue())

    def test_publication_verifies_without_claiming_new_evidence(self):
        r = study.verify(study.PUBLICATION)
        self.assertEqual(r["new_market_observations"], 0)
        self.assertFalse(r["historical_model_delivery_authenticated"])
        self.assertEqual(r["trading_decision"], "DO_NOT_DEPLOY")

    def test_read_only_workbench_and_invalid_receipt(self):
        store = self.root / "store"
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
        Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        url = f"http://127.0.0.1:{http.server_port}/retained-model-ablation.html"
        opener = build_opener(ProxyHandler({}))
        with patch.object(study, "write", side_effect=AssertionError("read only")):
            with opener.open(url) as response:
                self.assertEqual(response.status, 200)
                self.assertIn(b"DO_NOT_DEPLOY", response.read())
        with patch.object(study, "verify", side_effect=ValueError("private data")):
            with self.assertRaises(HTTPError) as cm:
                opener.open(url)
            self.assertEqual(cm.exception.code, 409)
            self.assertNotIn(b"private data", cm.exception.read())
        self.assertEqual(list(store.iterdir()), [])


if __name__ == "__main__":
    unittest.main()

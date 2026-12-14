"""Training constants, paired complete calendars and exact error identities."""

from contextlib import redirect_stdout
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

from research.bot import core, constant_controls as study, server


def fraction(pair):
    return Fraction(int(pair[0]), int(pair[1]))


class ConstantControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = study.source_inputs()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def mutate(self, name, change):
        inputs = dict(self.inputs)
        rows = study.parent.rows(inputs[name])
        change(rows)
        inputs[name] = study.parent.models.csv_bytes(rows, tuple(rows[0]))
        return inputs

    def reindex(self, out):
        (out / "checksums.json").write_bytes(
            core.encoded({p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"})
        )

    def test_exact_training_mean_and_even_median_match_independent_numpy(self):
        training = study.parent.rows(self.inputs[study.INPUTS[0]])
        constants = study.constants(training)
        values = np.array([float(r["target_bps"]) for r in training])
        self.assertAlmostEqual(float(constants["training_mean"]), np.mean(values), places=11)
        self.assertAlmostEqual(float(constants["training_median"]), np.median(values), places=11)
        exact = sum((study.parent.number(r["target_bps"]) for r in training), Fraction()) / 130
        self.assertEqual(fraction(constants["exact_training_mean"]), exact)

    def test_evaluation_label_changes_cannot_change_constants_or_parent_forecasts(self):
        before, r0 = study.calculate(self.inputs)

        def change(rows):
            for row in rows:
                row["target_bps"] = "9.12345678901234567"

        after, r1 = study.calculate(self.mutate(study.INPUTS[1], change))
        self.assertEqual(r0["constants"], r1["constants"])
        for a, b in zip(before, after, strict=True):
            for policy in study.POLICIES:
                self.assertEqual(a[policy + "_prediction_bps"], b[policy + "_prediction_bps"])
        self.assertNotEqual(r0["combined"]["metrics"], r1["combined"]["metrics"])

    def test_training_changes_change_constants_without_refitting_parent(self):
        def change(rows):
            for row in rows:
                row["target_bps"] = "2"

        before, r0 = study.calculate(self.inputs)
        after, r1 = study.calculate(self.mutate(study.INPUTS[0], change))
        self.assertNotEqual(r0["constants"], r1["constants"])
        self.assertEqual(r1["constants"]["training_mean"], "2.000000000000")
        for a, b in zip(before, after, strict=True):
            for policy in study.parent.POLICIES:
                self.assertEqual(a[policy + "_prediction_bps"], b[policy + "_prediction_bps"])

    def test_every_parent_target_forecast_and_opportunity_is_preserved(self):
        records, r = study.calculate(self.inputs)
        original = study.parent.rows(self.inputs[study.INPUTS[1]])
        self.assertEqual(len(records), 260)
        for a, b in zip(records, original, strict=True):
            self.assertEqual({key: a[key] for key in b}, b)
        self.assertEqual(list(r["sessions"]), list(study.parent.DAYS[1:]))
        self.assertTrue(all(s["opportunities"] == 130 for s in r["sessions"].values()))

    def test_median_midpoint_rule_and_extreme_values_are_not_trimmed(self):
        training = [dict(target_bps=str(v)) for v in list(range(129)) + [1000]]
        result = study.constants(training)
        self.assertEqual(result["training_median"], "64.500000000000")
        self.assertEqual(
            fraction(result["exact_training_mean"]), Fraction(sum(range(129)) + 1000, 130)
        )
        with self.assertRaises(ValueError):
            study.constants(training[:-1])

    def test_exact_signed_error_bias_and_centered_error_identity(self):
        rows = [
            dict(target_bps="0", **{p + "_prediction_bps": str(v) for p in study.POLICIES})
            for v in (-1, -3)
        ]
        result = study.moments(rows)
        for p in study.POLICIES:
            m = result["metrics"][p]
            self.assertEqual(m["mean_signed_error_bps"], "-2.000000000000")
            self.assertEqual(m["mse_bps_squared"], "5.000000000000")
            self.assertEqual(m["squared_bias_bps_squared"], "4.000000000000")
            self.assertEqual(m["centered_error_bps_squared"], "1.000000000000")

    def test_all_exact_identities_hold_even_when_display_rounding_differs(self):
        _, r = study.calculate(self.inputs)
        for s in [*r["sessions"].values(), r["combined"]]:
            for p in study.POLICIES:
                v = s["metrics"][p]["exact_mse_identity"]
                self.assertEqual(
                    fraction(v["mse"]), fraction(v["squared_bias"]) + fraction(v["centered_error"])
                )
                v = s["mse_reduction_vs_zero"][p]["exact_reduction"]
                self.assertEqual(
                    fraction(v["total"]),
                    fraction(v["squared_bias"]) + fraction(v["centered_error"]),
                )

    def test_fixed_constants_cannot_change_centered_error_relative_to_zero(self):
        _, r = study.calculate(self.inputs)
        for s in [*r["sessions"].values(), r["combined"]]:
            for p in ("training_mean", "training_median"):
                self.assertEqual(
                    fraction(s["mse_reduction_vs_zero"][p]["exact_reduction"]["centered_error"]), 0
                )

    def test_loss_function_disagreement_keeps_original_mae_failure(self):
        _, r = study.calculate(self.inputs)
        s = r["sessions"][study.parent.DAYS[1]]["cross_venue_vs_controls"]["local"]
        self.assertFalse(s["descriptive_cross_venue_mae_lower"])
        self.assertTrue(s["descriptive_cross_venue_mse_lower"])
        self.assertEqual(r["parent_finding"], "DESCRIPTIVE_BENCHMARK_FAILURE")
        self.assertFalse(r["advancement_authorized"])

    def test_missing_reordered_duplicate_or_wrong_date_rows_block(self):
        for mode in ("missing", "reordered", "duplicate", "date", "future_time"):

            def change(rows):
                if mode == "missing":
                    rows.pop()
                elif mode == "reordered":
                    rows[0], rows[1] = rows[1], rows[0]
                elif mode == "duplicate":
                    rows[1] = dict(rows[0])
                elif mode == "date":
                    rows[0]["date"] = "2026-12-02"
                else:
                    rows[0]["decision_time_ms"] = str(int(rows[0]["decision_time_ms"]) + 1)

            with self.subTest(mode=mode), self.assertRaises(ValueError):
                study.calculate(self.mutate(study.INPUTS[1], change))

    def test_nonfinite_targets_or_predictions_block(self):
        for field in ("target_bps", "local_prediction_bps"):
            for value in ("NaN", "Infinity", "-Infinity", "1e-99999999"):

                def change(rows):
                    rows[0][field] = value

                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    study.calculate(self.mutate(study.INPUTS[1], change))

    def test_diagnostic_does_not_refit_parent_or_select_an_evaluation_control(self):
        with patch.object(study.parent, "fit", side_effect=AssertionError("no parent refit")):
            rows, r = study.calculate(self.inputs)
        self.assertEqual(set(r["combined"]["metrics"]), set(study.POLICIES))
        self.assertTrue(
            all(
                row["training_mean_prediction_bps"] == r["constants"]["training_mean"]
                for row in rows
            )
        )

    def test_actual_write_relocates_and_refuses_overwrite(self):
        out = self.root / "new"
        study.write(out)
        moved = self.root / "moved"
        shutil.move(out, moved)
        self.assertEqual(study.verify(moved)["combined"]["opportunities"], 260)
        with self.assertRaises(ValueError):
            study.write(moved)

    def test_reindexed_constant_forecast_and_parent_verdict_tampering_fail(self):
        out = self.root / "tamper"
        study.write(out)
        original = (out / "result.json").read_bytes()
        for change in (
            lambda r: r["constants"].update(training_mean="0"),
            lambda r: r.update(parent_finding="SUCCESS"),
            lambda r: r.update(deployment_authorized=True),
        ):
            r = core.strict_json(original)
            change(r)
            (out / "result.json").write_bytes(core.encoded(r))
            self.reindex(out)
            with self.assertRaises(ValueError):
                study.verify(out)
        (out / "result.json").write_bytes(original)
        path = out / "predictions.csv"
        rows = study.parent.rows(path.read_bytes())
        rows[0]["cross_venue_prediction_bps"] = "0"
        path.write_bytes(study.parent.models.csv_bytes(rows, tuple(rows[0])))
        self.reindex(out)
        with self.assertRaises(ValueError):
            study.verify(out)

    def test_reindexed_training_input_and_exact_decomposition_tampering_fail(self):
        out = self.root / "tamper"
        study.write(out)
        p = out / "result.json"
        r = core.strict_json(p.read_bytes())
        original = p.read_bytes()
        r["combined"]["metrics"]["cross_venue"]["exact_mse_identity"]["mse"] = ["0", "1"]
        p.write_bytes(core.encoded(r))
        self.reindex(out)
        with self.assertRaises(ValueError):
            study.verify(out)
        p.write_bytes(original)
        p = out / study.INPUTS[0]
        p.write_bytes(p.read_bytes().replace(b"0.100625", b"0.200625", 1))
        self.reindex(out)
        with self.assertRaises(ValueError):
            study.verify(out)

    def test_extra_file_symlink_and_sanitized_cli_failure(self):
        out = self.root / "tamper"
        study.write(out)
        p = out / "recipe.json"
        p.unlink()
        p.symlink_to(study.PUBLICATION / "recipe.json")
        with self.assertRaises(ValueError):
            study.verify(out)
        p.unlink()
        p.write_bytes(core.encoded(study.RECIPE))
        (out / "extra").write_text("unexpected")
        with self.assertRaises(ValueError):
            study.verify(out)
        log = io.StringIO()
        with (
            patch.object(study, "verify", side_effect=ValueError("private input")),
            redirect_stdout(log),
        ):
            self.assertEqual(study.main(["verify", "--out", str(out)]), 2)
        self.assertNotIn("private input", log.getvalue())

    def test_observed_publication_verifies_without_evidence_or_approval_claim(self):
        r = study.verify(study.PUBLICATION)
        self.assertEqual(r["new_market_observations"], 0)
        self.assertFalse(r["statistical_inference_performed"])
        self.assertFalse(r["deployment_authorized"])
        self.assertEqual(r["parent_trading_decision"], "DO_NOT_DEPLOY")

    def test_read_only_workbench_and_sanitized_invalid_artifact(self):
        store = self.root / "store"
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
        Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        url = f"http://127.0.0.1:{http.server_port}/constant-controls.html"
        opener = build_opener(ProxyHandler({}))
        with patch.object(study, "write", side_effect=AssertionError("read only")):
            with opener.open(url) as response:
                self.assertEqual(response.status, 200)
                self.assertIn(b"training_median", response.read())
        with patch.object(study, "verify", side_effect=ValueError("private input")):
            with self.assertRaises(HTTPError) as cm:
                opener.open(url)
            self.assertEqual(cm.exception.code, 409)
            self.assertNotIn(b"private input", cm.exception.read())
        self.assertEqual(list(store.iterdir()), [])


if __name__ == "__main__":
    unittest.main()

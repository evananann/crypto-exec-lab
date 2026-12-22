"""Matched feature ablations retain controls, data lineage and failed sessions."""

from contextlib import redirect_stdout
from copy import deepcopy
from fractions import Fraction as F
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

from research.bot import core, microstructure_ablation as study, server


class MicrostructureAblationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = study.source_inputs()
        cls.model, cls.records, cls.result = study.calculate(cls.inputs)
        cls.joined = study.aligned(cls.inputs)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def changed_csv(self, suffix, day, change):
        inputs = dict(self.inputs)
        name = day + suffix
        rows = study.parent.rows(inputs[name])
        change(rows)
        inputs[name] = study.parent.models.csv_bytes(rows, tuple(rows[0]))
        return inputs

    def reindex(self, out):
        (out / "checksums.json").write_bytes(
            core.encoded({p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"})
        )

    def test_recipe_retains_all_models_constants_and_comparisons(self):
        p = study.plan()
        self.assertEqual(core.sha(study.PLAN), study.PLAN_SHA256)
        self.assertEqual(len(p["models"]), 11)
        self.assertEqual(len(p["comparisons"]), 19)
        self.assertEqual(len({c["id"] for c in p["comparisons"]}), 19)
        self.assertEqual(p["constant_controls"], ["zero", "training_mean", "training_median"])
        for scope in [*self.result["sessions"].values(), self.result["combined"]]:
            self.assertEqual(len(scope["metrics"]), 14)
            self.assertEqual(len(scope["comparisons"]), 52)

    def test_unchanged_baseline_coefficients_and_predictions_match_parent_exactly(self):
        study.reference_parity(self.model, self.records)
        old = core.strict_json((study.parent.PUBLICATION / "result.json").read_bytes())
        for day in study.DAYS[1:]:
            for p, alias in [
                ("zero", "zero"),
                ("local", "local_base"),
                ("cross_venue", "cross_base"),
            ]:
                self.assertEqual(
                    old["sessions"][day]["metrics"][p],
                    self.result["sessions"][day]["metrics"][alias],
                )

    def test_training_constants_match_existing_report_without_refitting(self):
        old = core.strict_json((study.controls.PUBLICATION / "result.json").read_bytes())
        self.assertEqual(self.model["constants"], old["constants"])
        for name in ("training_mean", "training_median"):
            self.assertTrue(
                all(
                    r[name + "_prediction_bps"] == self.model["constants"][name]
                    for r in self.records
                )
            )

    def test_complete_evaluation_calendars_and_original_target_precision(self):
        expected = [
            r for d in study.DAYS[1:] for r in study.parent.rows(self.inputs[d + "-targets.csv"])
        ]
        self.assertEqual(len(self.records), 260)
        self.assertEqual(
            [r["target_bps"] for r in self.records], [r["target_bps"] for r in expected]
        )
        self.assertEqual(
            [r["opportunity_id"] for r in self.records], [r["opportunity_id"] for r in expected]
        )
        self.assertEqual(self.result["unique_training_rows"], 130)
        self.assertEqual(self.result["unique_evaluation_rows"], 260)
        self.assertEqual(self.result["stored_forecast_values"], 3640)
        self.assertTrue(all(s["opportunities"] == 130 for s in self.result["sessions"].values()))

    def test_numpy_reference_agrees_with_fits_all_forecasts_and_paired_losses(self):
        def matrix(day, columns):
            old = study.parent.rows(self.inputs[day + "-base.csv"])
            extra = study.parent.rows(self.inputs[day + "-microstructure.csv"])
            result = []
            for b, m in zip(old, extra, strict=True):
                values = {
                    "intercept": 1.0,
                    "local_momentum": float(b["local_momentum_bps"]) / 10,
                    "leader_momentum": float(b["leader_momentum_bps"]) / 10,
                    "local_imbalance": float(b["local_imbalance"]),
                    "local_ofi": float(m["local_ofi_per_mean_side_depth"]),
                    "leader_ofi": float(m["leader_ofi_per_mean_side_depth"]),
                    "local_microprice": float(m["local_microprice_offset_bps"]) / 10,
                    "leader_microprice": float(m["leader_microprice_offset_bps"]) / 10,
                }
                result.append([values[k] for k in columns])
            return np.array(result)

        y = np.array(
            [
                float(r["target_bps"])
                for r in study.parent.rows(self.inputs[study.DAYS[0] + "-targets.csv"])
            ]
        )
        targets = np.array([float(r["target_bps"]) for r in self.records])
        forecasts = {}
        for name, spec in self.model["models"].items():
            x = matrix(study.DAYS[0], spec["features"])
            penalty = np.eye(x.shape[1])
            penalty[0, 0] = 0
            expected = np.linalg.solve(x.T @ x + penalty, x.T @ y)
            actual = np.array([float(F(int(n), int(d))) for n, d in spec["coefficients"]])
            np.testing.assert_allclose(actual, expected, rtol=1e-9, atol=1e-10)
            forecasts[name] = np.concatenate(
                [matrix(d, spec["features"]) @ expected for d in study.DAYS[1:]]
            )
        forecasts.update(
            zero=np.zeros(260),
            training_mean=np.full(260, np.mean(y)),
            training_median=np.full(260, np.median(y)),
        )
        for name, values in forecasts.items():
            actual = [float(r[name + "_prediction_bps"]) for r in self.records]
            np.testing.assert_allclose(actual, values, rtol=0, atol=2e-10)
        scopes = [
            (self.result["sessions"][study.DAYS[1]], slice(0, 130)),
            (self.result["sessions"][study.DAYS[2]], slice(130, 260)),
            (self.result["combined"], slice(None)),
        ]
        for scope, selected in scopes:
            exact = {}
            for name, values in forecasts.items():
                errors = values[selected] - targets[selected]
                exact[name] = (np.mean(np.abs(errors)), np.mean(errors**2))
                observed = scope["metrics"][name]
                np.testing.assert_allclose(
                    [float(observed["mae_bps"]), float(observed["mse_bps_squared"])],
                    exact[name],
                    rtol=0,
                    atol=2e-11,
                )
            for c in scope["comparisons"].values():
                delta = np.array(exact[c["control"]]) - np.array(exact[c["candidate"]])
                observed = [float(c["mae_reduction_bps"]), float(c["mse_reduction_bps_squared"])]
                np.testing.assert_allclose(observed, delta, rtol=0, atol=2e-11)

    def test_bridge_controls_isolate_new_local_and_leader_features(self):
        models = study.plan()["models"]
        for bundle in ("ofi", "microprice", "both"):
            local = models["local_" + bundle]
            bridge = models["cross_local_" + bundle]
            full = models["cross_full_" + bundle]
            self.assertEqual(bridge, local + ["leader_momentum"])
            self.assertEqual(full[: len(bridge)], bridge)
            self.assertTrue(all(k.startswith("leader_") for k in full[len(bridge) :]))
            self.assertTrue(all(not k.startswith("leader_") for k in local))

    def test_evaluation_labels_change_metrics_not_model_id_or_any_forecast(self):
        inputs = dict(self.inputs)
        for day in study.DAYS[1:]:
            name = day + "-targets.csv"
            rows = study.parent.rows(inputs[name])
            for row in rows:
                row["target_bps"] = "9.12345678901234567"
            inputs[name] = study.parent.models.csv_bytes(rows, study.parent.TARGET_FIELDS)
        model, records, result = study.calculate(inputs)
        self.assertEqual(model, self.model)
        for a, b in zip(records, self.records, strict=True):
            self.assertEqual(
                {k: v for k, v in a.items() if k.endswith("_prediction_bps")},
                {k: v for k, v in b.items() if k.endswith("_prediction_bps")},
            )
        self.assertNotEqual(result["combined"]["metrics"], self.result["combined"]["metrics"])

    def test_evaluation_features_change_forecasts_without_training_refit(self):
        inputs = self.changed_csv(
            "-microstructure.csv",
            study.DAYS[1],
            lambda rows: rows[0].update(local_ofi_per_mean_side_depth="99.000000"),
        )
        model, records, _ = study.calculate(inputs)
        self.assertEqual(model, self.model)
        self.assertEqual(
            records[0]["local_base_prediction_bps"], self.records[0]["local_base_prediction_bps"]
        )
        self.assertNotEqual(
            records[0]["local_ofi_prediction_bps"], self.records[0]["local_ofi_prediction_bps"]
        )

    def test_training_feature_changes_only_affected_model_columns(self):
        inputs = self.changed_csv(
            "-microstructure.csv",
            study.DAYS[0],
            lambda rows: rows[0].update(local_ofi_per_mean_side_depth="99.000000"),
        )
        model, _, _ = study.calculate(inputs)
        for name in (
            "local_base",
            "cross_base",
            "local_microprice",
            "cross_local_microprice",
            "cross_full_microprice",
        ):
            self.assertEqual(model["models"][name], self.model["models"][name])
        self.assertNotEqual(model["models"]["local_ofi"], self.model["models"]["local_ofi"])

    def test_training_targets_change_models_and_constants(self):
        def change(rows):
            for row in rows:
                row["target_bps"] = "9.125"

        model, _, _ = study.calculate(self.changed_csv("-targets.csv", study.DAYS[0], change))
        self.assertNotEqual(model["constants"], self.model["constants"])
        self.assertTrue(all(model["models"][p] != self.model["models"][p] for p in model["models"]))

    def test_only_one_training_fit_pass_and_eleven_matched_solves(self):
        with (
            patch.object(study, "fit", wraps=study.fit) as fit,
            patch.object(study.parent.models, "solve", wraps=study.parent.models.solve) as solve,
        ):
            study.calculate(self.inputs)
        self.assertEqual(fit.call_count, 1)
        self.assertEqual(len(fit.call_args.args[0]), 130)
        self.assertEqual(solve.call_count, 11)
        expected = [study.parent.number(r["target_bps"]) for _, r in self.joined[study.DAYS[0]]]
        for call in solve.call_args_list:
            self.assertEqual(len(call.args[0]), 130)
            self.assertEqual(call.args[1], expected)

    def test_forecaster_rejects_target_fields_and_local_models_ignore_leader_values(self):
        feature = deepcopy(self.joined[study.DAYS[1]][0][0])
        before = study.predict(self.model, feature)
        feature.update(leader_ofi="99", leader_microprice="98")
        after = study.predict(self.model, feature)
        for name in self.model["models"]:
            if name.startswith("local_") or name.startswith("cross_local_") or name == "cross_base":
                self.assertEqual(before[name], after[name])
        self.assertNotEqual(before["cross_full_ofi"], after["cross_full_ofi"])
        feature["target_bps"] = "999"
        with self.assertRaises(ValueError):
            study.predict(self.model, feature)

    def test_missing_duplicate_shifted_unavailable_or_future_input_blocks_full_benchmark(self):
        def mutate(rows, mode):
            if mode == "missing":
                rows.pop()
            elif mode == "duplicate":
                rows[1] = dict(rows[0])
            elif mode == "shifted":
                rows[0]["decision_time_ms"] = str(int(rows[0]["decision_time_ms"]) + 1)
            elif mode == "unavailable":
                rows[0]["leader_window_status"] = "MISSING"
            elif mode == "future":
                rows[0]["local_max_source_available_ns"] = rows[0]["information_cutoff_ns"]
            elif mode == "drift":
                rows[0]["local_momentum_bps"] = "9.0"
            else:
                rows[0]["leader_ofi_per_mean_side_depth"] = "NaN"

        for mode in (
            "missing",
            "duplicate",
            "shifted",
            "unavailable",
            "future",
            "drift",
            "nonfinite",
        ):
            inputs = self.changed_csv(
                "-microstructure.csv", study.DAYS[1], lambda rows: mutate(rows, mode)
            )
            with (
                self.subTest(mode=mode),
                patch.object(study, "fit") as fit,
                self.assertRaises((ValueError, ArithmeticError)),
            ):
                study.calculate(inputs)
            fit.assert_not_called()

    def test_recipe_pin_blocks_before_source_or_numerical_reads(self):
        with (
            patch.object(study, "PLAN_SHA256", "0" * 64),
            patch.object(study.source, "verify") as verify,
        ):
            with self.assertRaises(ValueError):
                study.source_inputs()
            with self.assertRaises(ValueError):
                study.calculate(self.inputs)
        verify.assert_not_called()

    def test_exact_paired_sign_precedes_display_rounding(self):
        p = study.plan()
        row = {
            "target_bps": "0",
            **{
                name + "_prediction_bps": "0.000000000000"
                for name in p["constant_controls"] + list(p["models"])
            },
        }
        first = dict(row, local_base_prediction_bps="0.000000000001")
        c = study.metrics([first, row], p)["comparisons"]["leader_momentum_base"]
        self.assertEqual(c["mae_reduction_bps"], "0.000000000000")
        self.assertTrue(c["mae_lower"])

    def test_pooled_gain_does_not_override_failed_session_or_original_controls(self):
        r = self.result
        self.assertEqual(r["finding"], "NO_CONSISTENT_DEVELOPMENT_FEATURE_GAIN")
        self.assertTrue(r["combined"]["comparisons"]["new_leader_gain_ofi"]["mae_lower"])
        self.assertFalse(
            r["sessions"][study.DAYS[1]]["comparisons"]["new_leader_gain_ofi"]["mae_lower"]
        )
        self.assertTrue(
            all(f["beats_constants_both_sessions"] for f in r["model_screens"].values())
        )
        self.assertFalse(
            any(
                f["improves_parent_both_sessions"] or f["clears_descriptive_screen"]
                for f in r["model_screens"].values()
            )
        )
        for k in (
            "independent_holdout",
            "statistical_inference_performed",
            "model_selected",
            "formal_conclusion_authorized",
            "research_advancement_authorized",
            "deployment_authorized",
        ):
            self.assertIs(r[k], False)
        self.assertIsNone(r["effective_sample_size"])
        self.assertIsNone(r["independent_replications"])
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        self.assertEqual(r["new_market_observations"], 0)

    def test_report_is_stable_after_json_reopening_or_reordered_dictionaries(self):
        reopened = core.strict_json(core.encoded(self.result))
        reopened["sessions"] = dict(reversed(list(reopened["sessions"].items())))
        self.assertEqual(study.render(reopened), study.render(self.result))
        md, _ = study.render(reopened)
        self.assertIn("0/9 new models", md)
        self.assertIn("not a holdout", md)
        self.assertIn("| local_ofi | False | True | Not applicable | False |", md)

    def test_publication_recomputes_and_relocates_from_verified_inputs(self):
        with patch.object(study, "source_inputs", return_value=dict(self.inputs)):
            self.assertEqual(study.verify(study.PUBLICATION), self.result)
            out = self.root / "copy"
            shutil.copytree(study.PUBLICATION, out)
            self.assertEqual(study.verify(out), self.result)

    def test_reindexed_predictions_models_recipe_or_flags_cannot_change_conclusion(self):
        for name in ("predictions.csv", "models.json", "recipe.json", "result.json"):
            out = self.root / name.replace(".", "-")
            shutil.copytree(study.PUBLICATION, out)
            p = out / name
            if name == "predictions.csv":
                p.write_bytes(p.read_bytes().replace(b"0.000000000000", b"1.000000000000", 1))
            else:
                obj = core.strict_json(p.read_bytes())
                obj["unsupported_change"] = "do-not-trust"
                p.write_bytes(core.encoded(obj))
            self.reindex(out)
            with (
                patch.object(study, "source_inputs", return_value=dict(self.inputs)),
                self.subTest(name=name),
                self.assertRaises(ValueError),
            ):
                study.verify(out)

    def test_unknown_files_symlinks_and_existing_output_fail_closed(self):
        out = self.root / "copy"
        shutil.copytree(study.PUBLICATION, out)
        (out / "extra.txt").write_text("extra")
        with self.assertRaises(ValueError):
            study.verify(out)
        (out / "extra.txt").unlink()
        (out / "README.md").unlink()
        (out / "README.md").symlink_to(self.root / "private-do-not-read")
        with self.assertRaises(ValueError):
            study.verify(out)
        with patch.object(study, "source_inputs") as read, self.assertRaises(ValueError):
            study.write(out)
        read.assert_not_called()

    def test_cli_and_replay_source_arguments_preserve_exact_publication(self):
        out = self.root / "replayed"
        roots = [self.root / "micro", self.root / "base", self.root / "execution"]
        args = [
            "replay",
            "--out",
            str(out),
            "--microstructure-source",
            str(roots[0]),
            "--feature-source",
            str(roots[1]),
            "--execution-source",
            str(roots[2]),
        ]
        log = io.StringIO()
        with (
            patch.object(study, "source_inputs", return_value=dict(self.inputs)) as read,
            redirect_stdout(log),
        ):
            self.assertEqual(study.main(args), 0)
        read.assert_called_once_with(
            microstructure_root=roots[0], feature_root=roots[1], execution_root=roots[2]
        )
        self.assertIn("VERIFIED_DEVELOPMENT_MICROSTRUCTURE_ABLATION", log.getvalue())
        self.assertEqual(
            {p.name: p.read_bytes() for p in out.iterdir()},
            {p.name: p.read_bytes() for p in study.PUBLICATION.iterdir()},
        )
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(study.main(["verify", "--out", str(self.root / "private-missing")]), 2)
        self.assertNotIn(str(self.root), log.getvalue())

    def test_read_only_workbench_report_and_invalid_report_response(self):
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(self.root / "store"))
        Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        opener = build_opener(ProxyHandler({}))
        url = f"http://127.0.0.1:{http.server_port}/microstructure-ablation.html"
        with patch.object(study, "verify", return_value=deepcopy(self.result)) as verify:
            response = opener.open(url)
            self.assertEqual(response.status, 200)
            self.assertIn(b"NO_CONSISTENT_DEVELOPMENT_FEATURE_GAIN", response.read())
            verify.assert_called_once_with(study.PUBLICATION)
        with patch.object(study, "verify", side_effect=ValueError("private-do-not-leak")):
            with self.assertRaises(HTTPError) as caught:
                opener.open(url)
            self.assertEqual(caught.exception.code, 409)
            self.assertNotIn(b"private-do-not-leak", caught.exception.read())
        self.assertEqual(list((self.root / "store").iterdir()), [])


if __name__ == "__main__":
    unittest.main()

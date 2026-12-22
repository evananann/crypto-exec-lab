"""Training-only scaling must not change fixed evidence or use evaluation data."""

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

from research.bot import core, server, training_standardization as study


class StandardizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = study.source_inputs()
        cls.data = study.base.aligned(cls.inputs)
        cls.model, cls.records, cls.result = study.calculate(cls.inputs)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def changed_csv(self, day, suffix, mutate):
        inputs = dict(self.inputs)
        name = day + suffix
        rows = study.base.parent.rows(inputs[name])
        mutate(rows)
        inputs[name] = study.base.parent.models.csv_bytes(rows, tuple(rows[0]))
        return inputs

    def reindex(self, out):
        (out / "checksums.json").write_bytes(
            core.encoded({p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"})
        )

    def test_known_truth_population_variance_penalty_and_unscaled_intercept(self):
        training = deepcopy(self.data[study.DAYS[0]])
        names = study.plan()["standardized_feature_order"]
        for i, (feature, target) in enumerate(training):
            feature.update({name: "0" for name in names})
            feature["local_momentum"] = str(10 * i)
            target["target_bps"] = str(2 * i + 3)
        scaler, models = study.fit_standardized(training)
        c = scaler["columns"]["local_momentum"]
        self.assertEqual(study.rational(c["mean"]), F(129, 2))
        self.assertEqual(study.rational(c["population_variance"]), F(5633, 4))
        weights = [study.rational(p) for p in models["standardized_local_base"]["coefficients"]]
        self.assertEqual(weights, [F(522, 131), F(260, 131), F()])
        self.assertFalse(scaler["intercept_scaled"])
        self.assertNotIn("intercept", scaler["columns"])

    def test_scaler_parameters_match_independent_training_moments(self):
        features = [f for f, _ in self.data[study.DAYS[0]]]
        for name in study.plan()["standardized_feature_order"]:
            values = np.array([float(study.base.design(f, [name])[0]) for f in features])
            c = self.model["scaler"]["columns"][name]
            np.testing.assert_allclose(
                float(study.rational(c["mean"])), np.mean(values), rtol=1e-12, atol=1e-16
            )
            np.testing.assert_allclose(
                float(study.rational(c["population_variance"])),
                np.var(values, ddof=0),
                rtol=1e-12,
                atol=1e-18,
            )
        self.assertEqual(self.model["scaler"]["training_rows"], 130)
        self.assertEqual(self.model["scaler"]["ddof"], 0)

    def test_numpy_zscore_ridge_agrees_with_all_coefficients_forecasts_and_losses(self):
        def matrix(day, columns):
            old = study.base.parent.rows(self.inputs[day + "-base.csv"])
            extra = study.base.parent.rows(self.inputs[day + "-microstructure.csv"])
            rows = []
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
                rows.append([values[c] for c in columns])
            return np.array(rows)

        y = np.array(
            [
                float(r["target_bps"])
                for r in study.base.parent.rows(self.inputs[study.DAYS[0] + "-targets.csv"])
            ]
        )
        target = np.array([float(r["target_bps"]) for r in self.records])
        forecasts = {}
        for name, columns in study.plan()["models"].items():
            train = matrix(study.DAYS[0], columns)
            evaluation = np.concatenate([matrix(d, columns) for d in study.DAYS[1:]])
            if name.startswith("standardized_"):
                mean = np.mean(train[:, 1:], axis=0)
                std = np.std(train[:, 1:], axis=0, ddof=0)
                constant = np.ptp(train[:, 1:], axis=0) == 0
                std[constant] = 1
                z = np.column_stack([np.ones(130), (train[:, 1:] - mean) / std])
                ze = np.column_stack([np.ones(260), (evaluation[:, 1:] - mean) / std])
                z[:, 1:][:, constant] = 0
                ze[:, 1:][:, constant] = 0
                penalty = np.eye(z.shape[1])
                penalty[0, 0] = 0
                weights = np.linalg.solve(z.T @ z + penalty, z.T @ y)
                raw = weights[1:] / std
                raw[constant] = 0
                expected = np.r_[weights[0] - raw @ mean, raw]
                actual = [
                    float(study.rational(p))
                    for p in self.model["standardized_models"][name]["coefficients"]
                ]
                forecasts[name] = ze @ weights
            else:
                penalty = np.eye(train.shape[1])
                penalty[0, 0] = 0
                expected = np.linalg.solve(train.T @ train + penalty, train.T @ y)
                actual = [
                    float(study.rational(p))
                    for p in self.model["fixed_model"]["models"][name]["coefficients"]
                ]
                forecasts[name] = evaluation @ expected
            np.testing.assert_allclose(actual, expected, rtol=1e-8, atol=1e-9)
        forecasts.update(
            zero=np.zeros(260),
            training_mean=np.full(260, np.mean(y)),
            training_median=np.full(260, np.median(y)),
        )
        for name, values in forecasts.items():
            np.testing.assert_allclose(
                [float(r[name + "_prediction_bps"]) for r in self.records],
                values,
                rtol=0,
                atol=2e-9,
            )
        for scope, selection in [
            (self.result["sessions"][study.DAYS[1]], slice(0, 130)),
            (self.result["sessions"][study.DAYS[2]], slice(130, 260)),
            (self.result["combined"], slice(None)),
        ]:
            metrics = {}
            for name, values in forecasts.items():
                error = values[selection] - target[selection]
                metrics[name] = np.array([np.mean(abs(error)), np.mean(error**2)])
                observed = scope["metrics"][name]
                np.testing.assert_allclose(
                    [float(observed["mae_bps"]), float(observed["mse_bps_squared"])],
                    metrics[name],
                    rtol=0,
                    atol=2e-9,
                )
            for c in scope["comparisons"].values():
                expected = metrics[c["control"]] - metrics[c["candidate"]]
                np.testing.assert_allclose(
                    [float(c["mae_reduction_bps"]), float(c["mse_reduction_bps_squared"])],
                    expected,
                    rtol=0,
                    atol=2e-9,
                )

    def test_all_fixed_models_forecasts_and_comparisons_remain_identical(self):
        study.fixed_parity(self.model, self.records, self.result, self.inputs)
        old = core.strict_json((study.base.PUBLICATION / "result.json").read_bytes())
        self.assertEqual(self.result["fixed_scale_screens"], old["model_screens"])
        self.assertEqual(self.result["fixed_scale_finding"], old["finding"])

    def test_every_variant_control_and_paired_comparison_is_retained(self):
        p = study.plan()
        self.assertEqual(len(p["models"]), 22)
        self.assertEqual(len(p["comparisons"]), 58)
        self.assertEqual(len({c["id"] for c in p["comparisons"]}), 58)
        for scope in [*self.result["sessions"].values(), self.result["combined"]]:
            self.assertEqual(len(scope["metrics"]), 25)
            self.assertEqual(len(scope["comparisons"]), 124)
        self.assertEqual(self.result["stored_forecast_values"], 6500)
        self.assertEqual(self.result["unique_evaluation_rows"], 260)
        self.assertEqual(self.result["unique_training_rows"], 130)

    def test_evaluation_labels_cannot_change_scaler_weights_model_id_or_forecasts(self):
        inputs = dict(self.inputs)
        for day in study.DAYS[1:]:
            rows = study.base.parent.rows(inputs[day + "-targets.csv"])
            for row in rows:
                row["target_bps"] = "9.12345678901234567"
            inputs[day + "-targets.csv"] = study.base.parent.models.csv_bytes(
                rows, study.base.parent.TARGET_FIELDS
            )
        model, records, result = study.calculate(inputs)
        self.assertEqual(model, self.model)
        for a, b in zip(records, self.records, strict=True):
            self.assertEqual(
                {k: v for k, v in a.items() if k.endswith("_prediction_bps")},
                {k: v for k, v in b.items() if k.endswith("_prediction_bps")},
            )
        self.assertNotEqual(result["combined"]["metrics"], self.result["combined"]["metrics"])

    def test_evaluation_feature_shift_cannot_refit_scaler_or_models(self):
        inputs = self.changed_csv(
            study.DAYS[1],
            "-microstructure.csv",
            lambda rows: rows[0].update(local_microprice_offset_bps="9.000000"),
        )
        model, records, _ = study.calculate(inputs)
        self.assertEqual(model, self.model)
        self.assertNotEqual(
            records[0]["standardized_local_microprice_prediction_bps"],
            self.records[0]["standardized_local_microprice_prediction_bps"],
        )

    def test_scaler_uses_features_only_and_ignores_training_label_changes(self):
        training = deepcopy(self.data[study.DAYS[0]])
        for _, target in training:
            target["target_bps"] = "9.125"
        scaler, models = study.fit_standardized(training)
        self.assertEqual(scaler, self.model["scaler"])
        self.assertTrue(all(models[k] != self.model["standardized_models"][k] for k in models))

    def test_scaler_is_fitted_once_on_shared_training_features_only(self):
        with patch.object(study, "fit_scaler", wraps=study.fit_scaler) as fit:
            study.calculate(self.inputs)
        self.assertEqual(fit.call_count, 1)
        self.assertEqual(fit.call_args.args[0], [f for f, _ in self.data[study.DAYS[0]]])

    def test_affine_unit_changes_preserve_standardized_predictions_exactly(self):
        training = deepcopy(self.data[study.DAYS[0]])
        feature = deepcopy(self.data[study.DAYS[1]][0][0])

        def transform(f):
            for name, factor in [
                ("local_microprice", F(1000)),
                ("local_ofi", F(1, 1000)),
                ("leader_momentum", F(-2)),
            ]:
                f[name] = study.base.parent.exported(
                    study.base.parent.features.number(f[name]) * factor + 3
                )

        before = study.predict(self.model, feature)
        for f, _ in training:
            transform(f)
        transform(feature)
        _, models = study.fit_standardized(training)
        after = study.predict({"standardized_models": models}, feature)
        self.assertEqual(before, after)

    def test_zero_training_variance_is_not_refitted_when_evaluation_varies(self):
        training = deepcopy(self.data[study.DAYS[0]])
        for f, _ in training:
            f["local_microprice"] = "0"
        scaler, models = study.fit_standardized(training)
        self.assertTrue(scaler["columns"]["local_microprice"]["constant_in_training"])
        self.assertEqual(
            study.rational(scaler["columns"]["local_microprice"]["population_variance"]), 0
        )
        for spec in models.values():
            if "local_microprice" in spec["features"]:
                self.assertEqual(
                    study.rational(
                        spec["coefficients"][spec["features"].index("local_microprice")]
                    ),
                    0,
                )
        feature = deepcopy(self.data[study.DAYS[1]][0][0])
        before = study.predict({"standardized_models": models}, feature)
        feature["local_microprice"] = "999"
        self.assertEqual(before, study.predict({"standardized_models": models}, feature))

    def test_all_constant_features_reduce_to_training_mean_without_singular_fit(self):
        training = deepcopy(self.data[study.DAYS[0]])
        for feature, _ in training:
            feature.update({name: "0.125" for name in study.plan()["standardized_feature_order"]})
        scaler, models = study.fit_standardized(training)
        self.assertTrue(all(s["constant_in_training"] for s in scaler["columns"].values()))
        result = study.predict({"standardized_models": models}, self.data[study.DAYS[1]][0][0])
        self.assertEqual(
            set(result.values()), {self.model["fixed_model"]["constants"]["training_mean"]}
        )

    def test_leader_training_changes_cannot_change_local_scalers_or_local_models(self):
        training = deepcopy(self.data[study.DAYS[0]])
        for f, _ in training:
            f["leader_ofi"] = "9.0"
            f["leader_microprice"] = "8.0"
        scaler, models = study.fit_standardized(training)
        for name in study.plan()["standardized_feature_order"]:
            if name.startswith("local_"):
                self.assertEqual(scaler["columns"][name], self.model["scaler"]["columns"][name])
        for name in models:
            if name.startswith("standardized_local_"):
                self.assertEqual(models[name], self.model["standardized_models"][name])

    def test_missing_or_invalid_inputs_block_before_scaler_instead_of_becoming_constants(self):
        for field, value in [
            ("leader_window_status", "MISSING"),
            ("local_microprice_offset_bps", "NaN"),
            ("local_max_source_available_ns", "9999999999999999"),
        ]:
            inputs = self.changed_csv(
                study.DAYS[1], "-microstructure.csv", lambda rows: rows[0].update({field: value})
            )
            with (
                self.subTest(field=field),
                patch.object(study, "fit_scaler") as fit,
                self.assertRaises((ValueError, ArithmeticError)),
            ):
                study.calculate(inputs)
            fit.assert_not_called()
        feature = deepcopy(self.data[study.DAYS[0]][0][0])
        feature["target_bps"] = "9"
        with self.assertRaises(ValueError):
            study.fit_scaler([feature] * 130)

    def test_recipe_pin_blocks_before_opening_parent_data(self):
        with (
            patch.object(study, "PLAN_SHA256", "0" * 64),
            patch.object(study.base, "verify") as verify,
        ):
            with self.assertRaises(ValueError):
                study.source_inputs()
            with self.assertRaises(ValueError):
                study.calculate(self.inputs)
        verify.assert_not_called()

    def test_pooled_baseline_improvement_cannot_override_failed_session_or_select_scaling(self):
        r = self.result
        self.assertTrue(r["combined"]["comparisons"]["scaling_cross_base"]["mae_lower"])
        self.assertFalse(
            r["sessions"][study.DAYS[1]]["comparisons"]["scaling_cross_base"]["mae_lower"]
        )
        self.assertEqual(r["finding"], "NO_CONSISTENT_STANDARDIZATION_GAIN")
        self.assertFalse(
            any(
                s["improves_same_fixed_model_both_sessions"]
                for s in r["standardized_screens"].values()
            )
        )
        self.assertFalse(
            any(
                s["clears_joint_feature_screen"] is True for s in r["standardized_screens"].values()
            )
        )
        for k in (
            "independent_holdout",
            "statistical_inference_performed",
            "model_selected",
            "normalization_selected",
            "formal_conclusion_authorized",
            "research_advancement_authorized",
            "deployment_authorized",
        ):
            self.assertIs(r[k], False)
        self.assertEqual(r["new_market_observations"], 0)
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")

    def test_both_standardized_and_original_family_controls_are_required(self):
        r = self.result
        for old in study.plan()["fixed_models"]:
            if old in ("local_base", "cross_base"):
                continue
            name = "standardized_" + old
            family = "local_base" if old.startswith("local_") else "cross_base"
            c = r["combined"]["comparisons"]["standardized_vs_fixed_family_" + old]
            self.assertEqual((c["candidate"], c["control"]), (name, family))
            self.assertIn(
                "improves_standardized_family_both_sessions", r["standardized_screens"][name]
            )

    def test_json_reopening_and_reordered_dicts_preserve_all_report_columns(self):
        result = core.strict_json(core.encoded(self.result))
        result["sessions"] = dict(reversed(list(result["sessions"].items())))
        self.assertEqual(study.render(result), study.render(self.result))
        md, _ = study.render(result)
        self.assertIn("0/11 standardized models", md)
        self.assertIn("0/9 enriched models", md)
        self.assertIn("display approximations", md)

    def test_publication_recomputes_and_verifies_after_relocation(self):
        out = self.root / "copy"
        shutil.copytree(study.PUBLICATION, out)
        with patch.object(study, "source_inputs", return_value=dict(self.inputs)):
            self.assertEqual(study.verify(study.PUBLICATION), self.result)
            self.assertEqual(study.verify(out), self.result)

    def test_reindexed_scaler_coefficients_forecasts_or_flags_are_rejected(self):
        for name in ("models.json", "result.json", "predictions.csv", "recipe.json"):
            out = self.root / name.replace(".", "-")
            shutil.copytree(study.PUBLICATION, out)
            p = out / name
            if name == "models.json":
                model = core.strict_json(p.read_bytes())
                model["scaler"]["columns"]["local_microprice"]["mean"] = ["0", "1"]
                p.write_bytes(core.encoded(model))
            elif name == "predictions.csv":
                p.write_bytes(p.read_bytes().replace(b"0.000000000000", b"1.000000000000", 1))
            else:
                value = core.strict_json(p.read_bytes())
                value["unsupported_change"] = True
                p.write_bytes(core.encoded(value))
            self.reindex(out)
            with (
                patch.object(study, "source_inputs", return_value=dict(self.inputs)),
                self.subTest(name=name),
                self.assertRaises(ValueError),
            ):
                study.verify(out)

    def test_unknown_files_symlinks_and_existing_outputs_fail_closed(self):
        out = self.root / "copy"
        shutil.copytree(study.PUBLICATION, out)
        (out / "extra.txt").write_text("unexpected")
        with self.assertRaises(ValueError):
            study.verify(out)
        (out / "extra.txt").unlink()
        (out / "README.md").unlink()
        (out / "README.md").symlink_to(self.root / "private-do-not-read")
        with self.assertRaises(ValueError):
            study.verify(out)
        with patch.object(study, "source_inputs") as load, self.assertRaises(ValueError):
            study.write(out)
        load.assert_not_called()

    def test_cli_replay_reproduces_every_byte_and_masks_private_errors(self):
        out = self.root / "replayed"
        parent = self.root / "source-parent"
        log = io.StringIO()
        with (
            patch.object(study, "source_inputs", return_value=dict(self.inputs)) as load,
            redirect_stdout(log),
        ):
            code = study.main(["replay", "--parent-study", str(parent), "--out", str(out)])
        self.assertEqual(code, 0)
        load.assert_called_once_with(parent)
        self.assertEqual(
            {p.name: p.read_bytes() for p in out.iterdir()},
            {p.name: p.read_bytes() for p in study.PUBLICATION.iterdir()},
        )
        self.assertIn("VERIFIED_TRAINING_ONLY_STANDARDIZATION", log.getvalue())
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(study.main(["verify", "--out", str(self.root / "private-missing")]), 2)
        self.assertNotIn(str(self.root), log.getvalue())

    def test_read_only_verified_workbench_report_and_failed_verification(self):
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(self.root / "store"))
        Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        opener = build_opener(ProxyHandler({}))
        url = f"http://127.0.0.1:{http.server_port}/training-standardization.html"
        with patch.object(study, "verify", return_value=deepcopy(self.result)) as verify:
            response = opener.open(url)
            self.assertEqual(response.status, 200)
            self.assertIn(b"NO_CONSISTENT_STANDARDIZATION_GAIN", response.read())
            verify.assert_called_once_with(study.PUBLICATION)
        with patch.object(study, "verify", side_effect=ValueError("private-path-do-not-print")):
            with self.assertRaises(HTTPError) as caught:
                opener.open(url)
            self.assertEqual(caught.exception.code, 409)
            self.assertNotIn(b"private-path", caught.exception.read())
        self.assertEqual(list((self.root / "store").iterdir()), [])


if __name__ == "__main__":
    unittest.main()

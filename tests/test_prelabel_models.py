"""Model lineage, strict prelabel boundaries and complete policy handoffs."""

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
from urllib.request import ProxyHandler, build_opener

import numpy as np

from research.bot import core, cost_gate_trial as trial, prelabel_models as models, server


def reindex(out):
    (out / "checksums.json").write_bytes(
        core.encoded(
            {
                str(p.relative_to(out)): core.sha(p)
                for p in out.rglob("*")
                if p.is_file() and p != out / "checksums.json"
            }
        )
    )


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = core.strict_json((models.EXAMPLE / "request.json").read_bytes())
        self.training = (models.EXAMPLE / "training.csv").read_bytes()
        self.c = trial.contract(core.strict_json((trial.EXAMPLE / "request.json").read_bytes()))
        self.features = (models.EXAMPLE / "features.csv").read_bytes()
        self.rows = trial.parsed(self.features, models.FEATURES, self.c)
        self.model_path = self.root / "model.json"
        self.model = models.fit(self.config, self.training, self.model_path)

    def predict(self, rows=None, contract=None, model_path=None, pin=None):
        feature_path = self.root / "features.csv"
        feature_path.write_bytes(
            self.features if rows is None else models.csv_bytes(rows, models.FEATURES)
        )
        out = self.root / "origin"
        origin = models.predict(
            model_path or self.model_path,
            pin or self.model["model_id"],
            contract or self.c,
            feature_path,
            out,
        )
        return out, origin

    def test_exact_ridge_matches_independent_numpy_normal_equations(self):
        import csv

        rows = list(csv.DictReader(io.StringIO(self.training.decode())))
        x = np.array(
            [
                [
                    1,
                    float(r["local_momentum_bps"]) / 10,
                    float(r["local_imbalance"]),
                    float(r["leader_momentum_bps"]) / 10,
                ]
                for r in rows
            ]
        )
        y = np.array([float(r["target_bps"]) for r in rows])
        for name, d in (("baseline", 3), ("candidate", 4)):
            reference = np.linalg.solve(
                x[:, :d].T @ x[:, :d] + np.diag([0] + [1] * (d - 1)), x[:, :d].T @ y
            )
            actual = np.array(
                [
                    float(Fraction(int(n), int(q)))
                    for n, q in self.model["payload"]["coefficients"][name]
                ]
            )
            np.testing.assert_allclose(actual, reference, rtol=0, atol=1e-12)

    def test_fixed_recipe_has_no_evaluation_inputs_or_hyperparameter_choices(self):
        payload = self.model["payload"]
        self.assertEqual(payload["training_points"], 128)
        self.assertEqual(payload["recipe"]["ridge_penalty"], "1")
        self.assertEqual(len(payload["coefficients"]["baseline"]), 3)
        self.assertEqual(len(payload["coefficients"]["candidate"]), 4)
        self.assertNotIn("features.csv", str(payload.keys()))
        self.assertEqual(models.train(self.config, self.training), self.model)
        with self.assertRaises(ValueError):
            models.train(dict(self.config, penalty=0), self.training)

    def test_constant_features_have_a_defined_intercept_and_zero_slopes(self):
        coefficients = models.solve(
            [[Fraction(1), Fraction(0), Fraction(0)]] * 100, [Fraction(3)] * 100
        )
        self.assertEqual(coefficients, [["3", "1"], ["0", "1"], ["0", "1"]])

    def test_prediction_rounding_uses_explicit_half_even_ties(self):
        self.assertEqual(models.forecast([["1", "2000000000000"]], [Fraction(1)]), "0.000000000000")
        self.assertEqual(models.forecast([["3", "2000000000000"]], [Fraction(1)]), "0.000000000002")

    def test_rounding_either_side_of_tie_needs_no_decimal_working_precision(self):
        half = Fraction(1, 2 * 10**12)
        epsilon = Fraction(1, 10**100)
        for exact, expected in (
            (half - epsilon, "0.000000000000"),
            (half + epsilon, "0.000000000001"),
            (-half + epsilon, "0.000000000000"),
            (-half - epsilon, "-0.000000000001"),
        ):
            self.assertEqual(
                models.forecast([[str(exact.numerator), str(exact.denominator)]], [Fraction(1)]),
                expected,
            )

    def test_only_candidate_uses_leader_feature_at_prediction(self):
        first = models.decisions(self.model, self.c, self.features)
        rows = deepcopy(self.rows)
        rows[0]["leader_momentum_bps"] = "-10"
        changed = models.decisions(self.model, self.c, models.csv_bytes(rows, models.FEATURES))
        a, b = (trial.parsed(raw, trial.DECISIONS, self.c)[0] for raw in (first, changed))
        self.assertEqual(a["baseline_prediction_bps"], b["baseline_prediction_bps"])
        self.assertNotEqual(a["candidate_prediction_bps"], b["candidate_prediction_bps"])

    def test_training_label_delivery_must_precede_declared_cutoff(self):
        import csv

        rows = list(csv.DictReader(io.StringIO(self.training.decode())))
        rows[-1]["label_available_ns"] = str(self.config["training_cutoff_ms"] * trial.NS + 1)
        with self.assertRaises(ValueError):
            models.train(self.config, models.csv_bytes(rows, models.TRAIN))

    def test_training_future_features_or_wrong_target_horizon_are_rejected(self):
        import csv

        original = list(csv.DictReader(io.StringIO(self.training.decode())))
        for field, value in (
            ("feature_available_ns", str(int(original[0]["observation_time_ms"]) * trial.NS)),
            ("target_end_ms", original[0]["observation_time_ms"]),
        ):
            rows = deepcopy(original)
            rows[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                models.train(self.config, models.csv_bytes(rows, models.TRAIN))

    def test_training_rows_must_be_finite_ordered_and_sufficient(self):
        import csv

        original = list(csv.DictReader(io.StringIO(self.training.decode())))
        bad = deepcopy(original)
        bad[0]["target_bps"] = "NaN"
        for rows in (original[:99], original[::-1], bad):
            with self.assertRaises(ValueError):
                models.train(self.config, models.csv_bytes(rows, models.TRAIN))

    def test_serialized_model_must_fit_reader_budget_before_any_file_is_written(self):
        out = self.root / "oversized-model.json"
        with patch.object(trial, "MAX_BYTES", len(self.training) + 1):
            with self.assertRaises(ValueError):
                models.fit(self.config, self.training, out)
        self.assertFalse(out.exists())

    def test_feature_input_cannot_contain_evaluation_targets(self):
        rows = [dict(r, target_bps="15") for r in self.rows]
        with self.assertRaises(ValueError):
            models.decisions(
                self.model, self.c, models.csv_bytes(rows, (*models.FEATURES, "target_bps"))
            )

    def test_declared_feature_and_model_delivery_must_precede_forecast(self):
        late = deepcopy(self.rows)
        late[0]["feature_available_ns"] = str(int(late[0]["forecast_available_ns"]) + 1)
        before_model = deepcopy(self.rows)
        ready = self.config["model_available_ms"] * trial.NS
        before_model[0].update(
            feature_cutoff_ns=str(ready - 100),
            feature_available_ns=str(ready - 70),
            forecast_available_ns=str(ready - 50),
        )
        for rows in (late, before_model):
            with self.assertRaises(ValueError):
                models.decisions(self.model, self.c, models.csv_bytes(rows, models.FEATURES))

    def test_declared_training_embargo_is_required(self):
        config = dict(self.config, training_cutoff_ms=996000, model_available_ms=997000)
        model = models.train(config, self.training)
        with self.assertRaises(ValueError):
            models.decisions(model, self.c, self.features)

    def test_missing_features_remain_unknown_actions_on_full_calendar(self):
        rows = deepcopy(self.rows)
        rows[0].update({key: "" for key in models.FEATURES[4:]})
        rows[0].update(decision_status="MISSING", missing_reason="leader feature unavailable")
        raw = models.decisions(self.model, self.c, models.csv_bytes(rows, models.FEATURES))
        plans = trial.actions(self.c, raw)
        self.assertEqual(len(plans), 8)
        self.assertIsNone(plans[0]["actions"]["cross_nominal"])
        self.assertEqual(plans[0]["actions"]["do_nothing"], 0)

    def test_forged_model_with_updated_self_hash_still_fails_refitting(self):
        forged = deepcopy(self.model)
        forged["payload"]["coefficients"]["candidate"][0] = ["100", "1"]
        forged["model_id"] = trial.digest(core.encoded(forged["payload"]))
        with self.assertRaises(ValueError):
            models.verify_model(core.encoded(forged), forged["model_id"])

    def test_bad_model_pin_stops_before_features_are_read(self):
        with patch.object(trial.execution, "read", wraps=trial.execution.read) as reader:
            with self.assertRaises(ValueError):
                self.predict(pin="0" * 64)
        self.assertFalse(any(Path(c.args[0]).name == "features.csv" for c in reader.call_args_list))

    def test_origin_pin_precedes_model_and_feature_admission(self):
        out, origin = self.predict()
        with patch.object(trial.execution, "read", wraps=trial.execution.read) as reader:
            with self.assertRaises(ValueError):
                models.verify_origin(out, "0" * 64)
        self.assertEqual([Path(c.args[0]).name for c in reader.call_args_list], ["origin.json"])
        self.assertEqual(models.verify_origin(out, origin["origin_id"]), origin)

    def test_forged_origin_reindex_cannot_hide_changed_feature_derivation(self):
        out, origin = self.predict()
        rows = deepcopy(self.rows)
        rows[0]["leader_momentum_bps"] = "-10"
        raw = models.csv_bytes(rows, models.FEATURES)
        (out / "features.csv").write_bytes(raw)
        origin["payload"]["features_sha256"] = trial.digest(raw)
        origin["origin_id"] = trial.digest(core.encoded(origin["payload"]))
        (out / "origin.json").write_bytes(core.encoded(origin))
        reindex(out)
        with self.assertRaises(ValueError):
            models.verify_origin(out, origin["origin_id"])

    def test_both_measurement_cases_reuse_same_origin_and_do_not_refit(self):
        out, origin = self.predict()
        before = (out / "model.json").read_bytes()
        results = []
        for case in ("complete", "missing"):
            results.append(
                models.score(
                    out,
                    origin["origin_id"],
                    trial.EXAMPLE / ("labels-" + case + ".csv"),
                    self.root / case,
                )
            )
        self.assertEqual(results[0]["journal_id"], results[1]["journal_id"])
        self.assertEqual(before, (out / "model.json").read_bytes())
        self.assertEqual(len(results[1]["contrasts"]), 5)
        self.assertEqual(results[1]["total_opportunities"], 8)
        self.assertIsNone(results[1]["policies"]["cross_cost_gate"]["mean_net_bps"])
        self.assertFalse(results[0]["research_advancement_authorized"])
        self.assertFalse(results[0]["deployment_authorized"])

    def test_an_unrelated_scored_journal_cannot_claim_this_model_origin(self):
        out, origin = self.predict()
        with self.assertRaises(ValueError):
            models.verify_score(out, origin["origin_id"], trial.PUBLICATION / "complete")

    def test_origin_and_score_replay_after_relocation_and_training_file_removal(self):
        out, origin = self.predict()
        scored = self.root / "scored"
        models.score(out, origin["origin_id"], trial.EXAMPLE / "labels-complete.csv", scored)
        self.model_path.unlink()
        relocated = self.root / "relocated"
        shutil.move(out, relocated)
        result = models.verify_score(relocated, origin["origin_id"], scored)
        self.assertEqual(result["total_opportunities"], 8)

    def test_supplied_artifacts_are_private_and_timing_remains_unauthenticated(self):
        config = dict(self.config, evidence_kind="user_supplied", clock="declared_writer_time_ms")
        with self.assertRaises(ValueError):
            models.fit(config, self.training, core.ROOT / "data/raw/forbidden-model.json")
        model = models.train(config, self.training)
        self.assertFalse(model["payload"]["creation_time_authenticated"])
        self.assertFalse(model["payload"]["source_origin_authenticated"])

    def test_cli_fit_predict_score_and_verify(self):
        model_path = self.root / "cli-model.json"
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(
                models.main(
                    [
                        "fit",
                        "--request",
                        str(models.EXAMPLE / "request.json"),
                        "--training",
                        str(models.EXAMPLE / "training.csv"),
                        "--out",
                        str(model_path),
                    ]
                ),
                0,
            )
        model_id = log.getvalue().strip()
        cpath = self.root / "contract.json"
        core.save(cpath, self.c)
        log = io.StringIO()
        origin = self.root / "cli-origin"
        with redirect_stdout(log):
            self.assertEqual(
                models.main(
                    [
                        "predict",
                        "--model",
                        str(model_path),
                        "--expected-model-id",
                        model_id,
                        "--contract",
                        str(cpath),
                        "--features",
                        str(models.EXAMPLE / "features.csv"),
                        "--out",
                        str(origin),
                    ]
                ),
                0,
            )
        oid = log.getvalue().strip()
        result = self.root / "cli-result"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(
                models.main(
                    [
                        "score",
                        "--origin",
                        str(origin),
                        "--expected-origin-id",
                        oid,
                        "--labels",
                        str(trial.EXAMPLE / "labels-complete.csv"),
                        "--out",
                        str(result),
                    ]
                ),
                0,
            )
            self.assertEqual(
                models.main(
                    [
                        "verify-score",
                        "--origin",
                        str(origin),
                        "--expected-origin-id",
                        oid,
                        "--result",
                        str(result),
                    ]
                ),
                0,
            )
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(
                models.main(
                    ["verify-origin", "--origin", str(origin), "--expected-origin-id", "0" * 64]
                ),
                2,
            )
        self.assertIn("BLOCKED_MODEL_ORIGIN", log.getvalue())
        self.assertNotIn(str(self.root), log.getvalue())

    def test_public_demonstration_replays_both_cases_and_fixed_models(self):
        r = models.verify_demonstration(models.PUBLICATION)
        self.assertEqual(r["training_points"], 128)
        self.assertFalse(r["real_market_evidence"])
        page = (models.PUBLICATION / "report.html").read_text()
        self.assertEqual(page.count("<table>"), 5)
        self.assertIn("WITHHELD", page)

    def test_workbench_fixed_report_is_read_only(self):
        store = self.root / "store"
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
        Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        response = build_opener(ProxyHandler({})).open(
            f"http://127.0.0.1:{http.server_port}/prelabel-models.html"
        )
        self.assertEqual(response.status, 200)
        self.assertIn(b"Invented method demonstration only", response.read())
        self.assertEqual(list(store.iterdir()), [])


if __name__ == "__main__":
    unittest.main()

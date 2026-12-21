"""Training deletion diagnoses preserve controls, source rows and failed sessions."""

from collections import Counter
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from research.bot import core, training_stability as study


class TrainingStabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result, cls.models, cls.trace = study.calculate()
        cls.training = study.parent.aligned(study.parent.source_inputs())[study.parent.DAYS[0]]

    def test_full_reference_reproduces_parent_weights_metrics_and_predictions(self):
        parent = study.parent.PUBLICATION
        original = core.strict_json((parent / "result.json").read_bytes())
        model = core.strict_json((parent / "model.json").read_bytes())
        self.assertEqual(self.models[0]["coefficients"], model["coefficients"])
        self.assertEqual(self.result["variants"][0]["combined"], original["combined"])
        self.assertEqual(self.result["variants"][0]["sessions"], original["sessions"])
        rows = [{k: r[k] for k in study.FIELDS[1:]} for r in self.trace if r["variant"] == "full"]
        self.assertEqual(
            study.parent.models.csv_bytes(rows, study.FIELDS[1:]),
            (parent / "predictions.csv").read_bytes(),
        )

    def test_fixed_omissions_partition_training_and_retain_all_other_rows(self):
        all_ids = self.models[0]["retained_training_ids"]
        omitted = []
        for i, model in enumerate(self.models[1:]):
            expected = all_ids[i * 26 : (i + 1) * 26]
            self.assertEqual(model["omitted_training_ids"], expected)
            self.assertEqual(
                model["retained_training_ids"], [v for v in all_ids if v not in expected]
            )
            self.assertEqual(len(model["retained_training_ids"]), 104)
            omitted.extend(expected)
        self.assertEqual(omitted, all_ids)
        self.assertEqual(len(set(all_ids)), 130)

    def test_all_fits_reuse_identical_complete_evaluation_calendar_and_targets(self):
        grouped = {}
        for row in self.trace:
            grouped.setdefault(row["variant"], []).append(row)
        reference = None
        for rows in grouped.values():
            calendar = [
                (r["date"], r["opportunity_id"], r["decision_time_ms"], r["target_bps"])
                for r in rows
            ]
            self.assertEqual(
                Counter(r["date"] for r in rows), {d: 130 for d in study.parent.DAYS[1:]}
            )
            self.assertEqual(len(set(calendar)), 260)
            if reference is None:
                reference = calendar
            self.assertEqual(calendar, reference)
            self.assertTrue(all(r["zero_prediction_bps"] == "0.000000000000" for r in rows))
        self.assertEqual(len(grouped), 6)

    def test_deletion_fits_match_independent_ridge_calculation(self):
        for i, model in enumerate(self.models[1:]):
            retained = [r for j, r in enumerate(self.training) if not i * 26 <= j < (i + 1) * 26]
            x = np.array([[float(v) for v in study.parent.models.inputs(f)] for f, _ in retained])
            y = np.array([float(target) for _, target in retained])
            for policy, dimension in [("local", 3), ("cross_venue", 4)]:
                z = x[:, :dimension]
                penalty = np.eye(dimension)
                penalty[0, 0] = 0
                expected = np.linalg.solve(z.T @ z + penalty, z.T @ y)
                actual = [float(Fraction(int(n), int(d))) for n, d in model["coefficients"][policy]]
                np.testing.assert_allclose(actual, expected, rtol=1e-10, atol=1e-10)

    def test_fit_receives_training_rows_only_and_fits_both_models_identically(self):
        with patch.object(study.parent.models, "solve", wraps=study.parent.models.solve) as solve:
            study.fit(self.training[26:])
        self.assertEqual(solve.call_count, 2)
        local_x, local_y = solve.call_args_list[0].args
        cross_x, cross_y = solve.call_args_list[1].args
        self.assertEqual(local_y, cross_y)
        self.assertEqual(local_y, [target for _, target in self.training[26:]])
        self.assertEqual(local_x, [r[:3] for r in cross_x])
        with self.assertRaises(ValueError):
            study.fit(self.training[:103])

    def test_gain_keeps_sign_below_display_rounding_precision(self):
        rows = [
            dict(
                local_prediction_bps="0.000000000000001",
                cross_venue_prediction_bps="0",
                target_bps="0",
            )
        ]
        self.assertEqual(study.gain(rows), Fraction(1, 10**15))
        rows[0]["local_prediction_bps"], rows[0]["cross_venue_prediction_bps"] = (
            "0",
            "0.000000000000001",
        )
        self.assertEqual(study.gain(rows), -Fraction(1, 10**15))

    def test_pooled_stability_never_overrides_failed_sessions_or_authorizes_advancement(self):
        r = self.result
        self.assertEqual(r["finding"], "POOLED_GAIN_RETAINED_UNDER_FIXED_DELETIONS")
        self.assertEqual(r["omitted_fits_with_positive_pooled_gain"], 5)
        for v in r["variants"]:
            self.assertTrue(v["pooled_gain_positive"])
            self.assertLess(
                float(
                    v["sessions"][study.parent.DAYS[1]]["cross_venue_mae_reduction_vs_local_bps"]
                ),
                0,
            )
            self.assertFalse(v["per_session_parent_screen_cleared"])
        self.assertEqual(r["parent_finding"], "DESCRIPTIVE_BENCHMARK_FAILURE")
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        for key in (
            "independent_holdout",
            "formal_conclusion_authorized",
            "research_advancement_authorized",
            "deployment_authorized",
            "model_selected",
        ):
            self.assertIs(r[key], False)
        self.assertIsNone(r["independent_replications"])
        self.assertIsNone(r["effective_sample_size"])
        self.assertEqual(r["new_market_observations"], 0)

    def test_reused_memberships_are_distinct_from_unique_observations(self):
        r = self.result
        self.assertEqual((r["unique_training_rows"], r["unique_evaluation_rows"]), (130, 260))
        self.assertEqual((r["training_row_memberships"], r["prediction_rows"]), (650, 1560))
        self.assertEqual(r["paired_model_fits"], 6)
        self.assertEqual(len(self.trace), 1560)

    def test_recipe_pin_fails_before_any_source_load(self):
        with (
            patch.object(study, "PLAN_SHA256", "0" * 64),
            patch.object(study.parent, "verify") as verify,
        ):
            with self.assertRaises(ValueError):
                study.calculate()
        verify.assert_not_called()

    def test_publication_recomputes_after_relocation_and_rejects_reindexed_tamper(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "report"
            study.write(out)
            renamed = out.rename(Path(temp) / "relocated")
            self.assertEqual(study.verify(renamed), self.result)
            r = deepcopy(self.result)
            r["finding"] = "PROFITABLE"
            (renamed / "result.json").write_bytes(core.encoded(r))
            (renamed / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in renamed.iterdir() if p.name != "checksums.json"}
                )
            )
            with self.assertRaises(ValueError):
                study.verify(renamed)

    def test_publication_rejects_unknown_files_and_symlinks(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "report"
            study.write(out)
            (out / "extra.txt").write_text("unexpected")
            with self.assertRaises(ValueError):
                study.verify(out)
            (out / "extra.txt").unlink()
            (out / "README.md").unlink()
            (out / "README.md").symlink_to(study.parent.PUBLICATION / "README.md")
            with self.assertRaises(ValueError):
                study.verify(out)

    def test_checked_in_publication_and_source_bindings_verify(self):
        self.assertEqual(study.verify(study.PUBLICATION), self.result)
        self.assertEqual(self.result["methods"], study.methods())
        md, page = study.render(self.result)
        self.assertIn("not a trading return", md)
        self.assertIn("No significance", md)
        self.assertIn("DO_NOT_DEPLOY", page)


if __name__ == "__main__":
    unittest.main()

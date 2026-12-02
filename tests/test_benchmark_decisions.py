"""Benchmark failure, paired uncertainty, coverage and immutable API compatibility."""

import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, decisions

SETTINGS = dict(block_ms=5000, replications=500, seed=42, minimum_effect=0.0)


class BenchmarkDecisionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def contract(self, kind="positive", inference=True, metric="mae", exclude=False):
        data = self.root / "data.csv"
        meta = self.root / "metadata.json"
        with data.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=core.FORECAST_FIELDS, lineterminator="\n")
            writer.writeheader()
            for i in range(200):
                # Same within-block values preserve dependence; block effects vary.
                y = 1.0 + (i // 5) % 5 / 10
                b, c = (
                    (0.0, y * 0.5)
                    if kind == "positive"
                    else (y * 3, y * 2)
                    if kind == "weak_baseline"
                    else (y * 0.5, 0.0)
                )
                row = dict(
                    zip(
                        core.FORECAST_FIELDS,
                        [f"p-{i}", 1000000 + i * 1000, 1, "", 999999 + i * 1000, b, c, y],
                    )
                )
                if exclude and i == 0:
                    row.update({k: "" for k in core.FORECAST_FIELDS[4:]})
                    row.update(eligible=0, exclusion_reason="missing")
                writer.writerow(row)
        core.save(
            meta,
            dict(
                schema_version=1,
                family=core.FAMILIES[0],
                evidence_kind="synthetic",
                clock="synthetic_time_ms",
                instrument="SYNTHETIC",
                calendar=dict(start_ms=1000000, end_ms=1200000, grid_ms=1000),
                data_end_ms=1205000,
                model_training_end_ms=999000,
                horizon_ms=5000,
                limitations=["Invented mechanics test."],
            ),
        )
        return decisions.prepare(
            "Does the candidate improve a forecast?",
            source="csv",
            params=dict(metric=metric, horizon_ms=5000),
            data=data,
            meta=meta,
            inference=SETTINGS if inference else None,
        )

    def execute(self, p):
        path = self.root / "protocol.json"
        core.save(path, p)
        return decisions.run(path, self.root / "run")

    def test_original_capture_format_is_gated_after_training_and_ledger_audit(self):
        from tests.test_capture_qualification import fixture
        from tests.test_market_bridge import config

        fixture(self.root, seconds=800)
        p = decisions.prepare_market(config(self.root), family_size=6)
        path = self.root / "market-protocol.json"
        core.save(path, p)
        result = decisions.run(path, self.root / "market-run")
        self.assertTrue(result["models_fitted"], result)
        self.assertEqual(result["conclusion"], "OBSERVED_BENCHMARK_FAILURE")
        self.assertEqual(result["evaluation_conclusion"], "NUMERICALLY_EQUAL")
        self.assertEqual(set(result["benchmark_decision"]["benchmarks"]), {"baseline", "zero"})
        self.assertEqual(decisions.verify(self.root / "market-run"), result)

    def test_local_win_with_zero_failure_is_never_a_positive_verdict(self):
        result = self.execute(self.contract("weak_baseline"))
        self.assertEqual(result["conclusion"], "OBSERVED_BENCHMARK_FAILURE")
        gates = result["benchmark_decision"]["benchmarks"]
        self.assertTrue(gates["baseline"]["observed_clear"])
        self.assertFalse(gates["zero"]["observed_clear"])
        self.assertFalse(result["benchmark_decision"]["research_candidate"])
        self.assertFalse(result["deployment_authorized"])
        self.assertIn("zero", result["answer"])

    def test_positive_requires_both_adjusted_intervals(self):
        result = self.execute(self.contract())
        self.assertEqual(result["conclusion"], "FURTHER_RESEARCH_ONLY")
        interval = result["benchmark_decision"]["simultaneous_uncertainty"]
        self.assertEqual(interval["family_size"], 2)
        self.assertAlmostEqual(interval["per_comparison_confidence"], 0.975)
        self.assertTrue(all(v["lower"] > 0 for v in interval["intervals"].values()))
        self.assertFalse(result["formal_conclusion_authorized"])
        self.assertEqual(decisions.verify(self.root / "run"), result)

    def test_positive_points_without_uncertainty_are_inconclusive(self):
        result = self.execute(self.contract(inference=False))
        self.assertEqual(result["conclusion"], "INCONCLUSIVE_UNCERTAINTY")

    def test_incomplete_calendar_cannot_approve_or_reject_unseen_outcomes(self):
        result = self.execute(self.contract("weak_baseline", exclude=True))
        self.assertEqual(result["conclusion"], "INCONCLUSIVE_INCOMPLETE_COVERAGE")
        self.assertFalse(result["benchmark_decision"]["research_candidate"])

    def test_fails_local_even_when_zero_is_weaker(self):
        self.assertEqual(
            self.execute(self.contract("fails_local"))["conclusion"], "OBSERVED_BENCHMARK_FAILURE"
        )

    def test_mse_policy_uses_squared_bps(self):
        result = self.execute(self.contract(metric="mse"))
        self.assertEqual(result["benchmark_decision"]["primary_metric"], "mse_bps_squared")
        self.assertEqual(result["conclusion"], "FURTHER_RESEARCH_ONLY")

    def test_existing_raw_report_remains_available_and_unmodified(self):
        result = self.execute(self.contract("weak_baseline"))
        raw = core.verify_completed(self.root / "run/evaluation")
        self.assertEqual(raw["conclusion"], "EXPLORATORY_POSITIVE_INCREMENT")
        self.assertEqual(result["evaluation_conclusion"], raw["conclusion"])

    def test_source_changed_after_freeze_blocks_before_inference(self):
        p = self.contract()
        with (self.root / "data.csv").open("a") as f:
            f.write("\n")
        with patch.object(decisions, "paired_intervals", side_effect=AssertionError("inference")):
            self.assertEqual(self.execute(p)["conclusion"], "BLOCKED_INTEGRITY")

    def test_policy_source_change_invalidates_prepared_contract(self):
        p = self.contract()
        p["policy"]["policy_sha256"] = "0" * 64
        self.assertEqual(self.execute(p)["conclusion"], "BLOCKED_INTEGRITY")

    def test_cached_output_tampering_is_detected(self):
        self.execute(self.contract())
        (self.root / "run/result.json").write_text("{}")
        with self.assertRaises(core.StudyError):
            decisions.verify(self.root / "run")

    def test_more_declared_comparisons_widen_intervals_with_shared_draws(self):
        p = self.contract()["evaluation"]
        rows = core.ledger(p)
        raw = core.evaluate(p)
        two = decisions.assess(p, raw, decisions.policy(p["inference"], 2))[
            "simultaneous_uncertainty"
        ]
        six = decisions.assess(p, raw, decisions.policy(p["inference"], 6))[
            "simultaneous_uncertainty"
        ]
        self.assertEqual(len(rows), 200)
        for name in ("baseline", "zero"):
            self.assertLessEqual(six["intervals"][name]["lower"], two["intervals"][name]["lower"])
            self.assertGreaterEqual(
                six["intervals"][name]["upper"], two["intervals"][name]["upper"]
            )

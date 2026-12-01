"""Prespecified dependent-data inference gates and paired loss accounting."""

import csv
import json
from pathlib import Path
from random import Random
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, uncertainty
from tests import test_research_bot as bot_tests

SETTINGS = dict(block_ms=5000, replications=500, seed=42, minimum_effect=0.0)
CALENDAR = dict(start_ms=1_000_000, end_ms=1_200_000, grid_ms=1000)


class UncertaintyTests(unittest.TestCase):
    def evaluate(self, values, settings=None, calendar=None):
        return uncertainty.evaluate(
            values,
            calendar=calendar or CALENDAR,
            horizon_ms=5000,
            settings=settings or SETTINGS,
            total_opportunities=200,
            unit="mae_bps",
        )

    def test_positive_negative_and_hurdle_crossing(self):
        positive = [1 + (i // 5 % 5) / 10 for i in range(200)]
        pos = self.evaluate(positive)
        self.assertEqual(pos["status"], "EXPLORATORY_POSITIVE_INCREMENT")
        neg = self.evaluate([-x for x in positive])
        self.assertEqual(neg["status"], "EXPLORATORY_BELOW_REQUIRED_INCREMENT")
        self.assertEqual(
            self.evaluate(positive, dict(SETTINGS, minimum_effect=2))["status"],
            "EXPLORATORY_BELOW_REQUIRED_INCREMENT",
        )
        crossing = self.evaluate([(-1 if (i // 5) % 2 else 1) for i in range(200)])
        self.assertEqual(crossing["status"], "INCONCLUSIVE_INTERVAL_OVERLAPS_HURDLE")
        self.assertLess(crossing["ci_95"][0], 0)
        self.assertGreater(crossing["ci_95"][1], 0)
        self.assertFalse(pos["formal_conclusion_authorized"])

    def test_exact_reproducibility_and_no_global_rng_mutation(self):
        values = [i / 200 for i in range(200)]
        import random

        before = random.getstate()
        first = self.evaluate(values)
        self.assertEqual(self.evaluate(values), first)
        self.assertEqual(random.getstate(), before)
        self.assertNotEqual(self.evaluate(values, dict(SETTINGS, seed=1))["ci_95"], first["ci_95"])

    def test_preserve_dependence_instead_of_iid_row_sampling(self):
        values = [float((i // 5) % 2) for i in range(200)]
        result = self.evaluate(values)
        # Every resampled block has either five zeros or five ones. Independent
        # row resampling would understate this variance by about sqrt(5).
        self.assertGreater(result["bootstrap_se"], 0.06)
        self.assertLess(result["bootstrap_se"], 0.1)
        rng = Random(42)
        means = [sum(rng.randrange(2) for _ in range(40)) / 40 for _ in range(500)]
        ordered = sorted(means)
        # Independent binomial oracle: the block values here are exactly {0,1}.
        self.assertAlmostEqual(
            result["ci_95"][0], uncertainty.percentile(ordered, 0.025), delta=0.05
        )

    def test_incomplete_partial_small_and_degenerate_never_resample(self):
        with patch("research.bot.uncertainty.Random", side_effect=AssertionError("resampled")):
            for values, settings, expected in [
                ([1] * 199, SETTINGS, "NOT_RUN_INCOMPLETE_COVERAGE"),
                ([1] * 200, dict(SETTINGS, block_ms=6000), "NOT_RUN_PARTIAL_CLOCK_BLOCK"),
                ([1] * 200, dict(SETTINGS, block_ms=20000), "NOT_RUN_TOO_FEW_BLOCKS"),
                ([1] * 200, SETTINGS, "NOT_RUN_DEGENERATE_BLOCKS"),
            ]:
                result = self.evaluate(values, settings)
                self.assertEqual(result["status"], expected)
                self.assertIsNone(result["ci_95"])
                self.assertFalse(result["performed"])

    def test_contract_validation_and_computational_budget(self):
        for update in (
            {"block_ms": 1000},
            {"seed": True},
            {"replications": 499},
            {"minimum_effect": float("nan")},
            {"minimum_effect": -1},
        ):
            with self.subTest(update=update), self.assertRaises(ValueError):
                uncertainty.contract(dict(SETTINGS, **update), 5000, CALENDAR)
        with self.assertRaises(ValueError):
            uncertainty.contract(dict(SETTINGS, block_ms=5500), 5000, CALENDAR)
        with self.assertRaises(ValueError):
            uncertainty.contract(
                dict(SETTINGS, replications=10000), 5000, dict(CALENDAR, end_ms=101_000_000)
            )

    def test_nonfinite_values_and_calendar_denominator_rejected(self):
        with self.assertRaises(ValueError):
            self.evaluate([float("inf")] * 200)
        with self.assertRaises(ValueError):
            self.evaluate([1] * 200, calendar=dict(CALENDAR, end_ms=1_100_000))

    def test_percentile_interpolation(self):
        self.assertEqual(uncertainty.percentile([0, 10], 0.25), 2.5)


class BotIntervalIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data = self.root / "data.csv"
        self.meta = self.root / "metadata.json"
        rows = []
        # Unequal block effects, exactly one bps mean paired MAE reduction.
        for i in range(200):
            t = CALENDAR["start_ms"] + i * 1000
            reduction = 0.5 if (i // 5) % 2 else 1.5
            rows.append(
                dict(
                    zip(core.FORECAST_FIELDS, [f"event-{i}", t, 1, "", t - 1, 2, 2 - reduction, 0])
                )
            )
        with self.data.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=core.FORECAST_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        core.save(
            self.meta,
            dict(
                schema_version=1,
                family=core.FAMILIES[0],
                evidence_kind="synthetic",
                clock="synthetic_time_ms",
                instrument="SYNTHETIC",
                calendar=CALENDAR,
                data_end_ms=1_205_000,
                limitations=["Invented test data."],
                model_training_end_ms=999999,
                horizon_ms=5000,
            ),
        )

    def protocol(self, metric="mae"):
        return core.prepare(
            "Does the candidate improve a forecast?",
            source="csv",
            params=dict(metric=metric, horizon_ms=5000),
            data=self.data,
            meta=self.meta,
            inference=SETTINGS,
        )

    def execute(self, protocol):
        path = self.root / "protocol.json"
        core.save(path, protocol)
        return core.run(path, self.root / "run")

    def test_protocol_freezes_settings_method_and_primary_loss(self):
        p = self.protocol()
        self.assertEqual(p["inference"], SETTINGS)
        self.assertEqual(p["uncertainty_method_sha256"], core.sha(Path(uncertainty.__file__)))
        result = self.execute(p)
        self.assertTrue(result["statistical_inference_performed"])
        self.assertFalse(result["deployment_authorized"])
        self.assertEqual(result["conclusion"], "EXPLORATORY_POSITIVE_INCREMENT")
        self.assertEqual(result["paired_loss_reduction"], 1.0)
        self.assertEqual(result["uncertainty"]["mean_paired_loss_reduction"], 1.0)
        self.assertIn("Exploratory 95%", result["answer"])
        self.assertIn("SYNTHETIC", result["scope"])
        self.assertEqual(core.verify_completed(self.root / "run"), result)

    def test_mse_threshold_uses_squared_bps(self):
        result = self.execute(self.protocol("mse"))
        self.assertEqual(result["uncertainty"]["unit"], "mse_bps_squared")
        self.assertEqual(result["paired_loss_reduction"], 2.75)

    def test_exclusion_blocks_inference_without_dropping_calendar(self):
        rows = self.data.read_text().splitlines()
        rows[1] = "event-0,1000000,0,source missing,,,,"
        self.data.write_text("\n".join(rows) + "\n")
        result = self.execute(self.protocol())
        self.assertFalse(result["statistical_inference_performed"])
        self.assertEqual(result["uncertainty"]["status"], "NOT_RUN_INCOMPLETE_COVERAGE")
        self.assertEqual(result["total_opportunities"], 200)

    def test_invalid_feature_chronology_blocks_before_resampling(self):
        self.data.write_text(
            self.data.read_text().replace("event-0,1000000,1,,999999", "event-0,1000000,1,,1000001")
        )
        with patch("research.bot.uncertainty.Random", side_effect=AssertionError("resampled")):
            result = self.execute(self.protocol())
        self.assertEqual(result["conclusion"], "BLOCKED_DATA_QUALITY")
        self.assertFalse(result["statistical_inference_performed"])

    def test_bootstrap_module_change_invalidates_protocol(self):
        p = self.protocol()
        real = core.sha

        def changed(path):
            return "0" * 64 if path == Path(uncertainty.__file__) else real(path)

        with patch.object(core, "sha", side_effect=changed):
            self.assertEqual(self.execute(p)["conclusion"], "BLOCKED_INTEGRITY")

    def test_published_and_cost_intervals_are_not_silently_ignored(self):
        with self.assertRaises(core.StudyError):
            core.prepare(
                "Does a forecast improve?",
                params=dict(metric="mae", horizon_ms=5000),
                inference=SETTINGS,
            )
        with self.assertRaises(core.StudyError):
            core.prepare(
                "Does taker execution survive fees?",
                source="csv",
                params=dict(
                    horizon_ms=1000,
                    delay_ms=50,
                    fee_bps_per_fill=5,
                    quantity_base=0.001,
                    max_quote_age_ms=2000,
                    hurdle_bps=0,
                ),
                inference=SETTINGS,
            )


class IntervalHTTPTests(unittest.TestCase):
    setUp = bot_tests.ResearchBotHTTPTests.setUp
    stop = bot_tests.ResearchBotHTTPTests.stop
    request = bot_tests.ResearchBotHTTPTests.request
    payload = bot_tests.ResearchBotHTTPTests.payload

    def test_interval_settings_survive_prepare_run_and_reuse(self):
        payload = self.payload()
        payload["inference"] = SETTINGS
        code, raw = self.request("/prepare", payload)
        self.assertEqual(code, 200, raw)
        prepared = json.loads(raw)
        self.assertEqual(prepared["protocol"]["inference"], SETTINGS)
        code, raw = self.request("/run", dict(job_id=prepared["job_id"]))
        self.assertEqual(code, 200, raw)
        result = json.loads(raw)["result"]
        self.assertFalse(result["statistical_inference_performed"])
        self.assertEqual(result["uncertainty"]["status"], "NOT_RUN_TOO_FEW_BLOCKS")
        self.assertEqual(result["conclusion"], "INCONCLUSIVE_UNCERTAINTY")

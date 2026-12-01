"""Original-format capture fixtures and market-to-ledger boundary tests."""

import base64
import csv
import gzip
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, evidence, market
from tests.test_capture_qualification import fixture
from tests import test_research_bot as bot_tests


def config(root):
    return dict(
        schema_version=1,
        mode="sealed_spool",
        spool=str(root / "spool"),
        metadata=str(root / "metadata"),
        question="Does Binance improve a local OKX forecast?",
        train=dict(start_ms=10000, end_ms=400000, grid_ms=1000),
        test=dict(start_ms=410000, end_ms=700000, grid_ms=1000),
        horizon_ms=5000,
        lookback_ms=1000,
        leader_lag_ms=100,
        max_quote_age_ms=2000,
        embargo_ms=5000,
        metric="mae",
        evidence_kind="synthetic",
        inference=None,
    )


def alter_test_quotes(spool):
    path = next(spool.glob("*.jsonl.gz"))
    with gzip.open(path, "rt") as stream:
        rows = [json.loads(line) for line in stream]
    for row in rows:
        if row["writer_start_monotonic_ns"] < 410000 * market.NS:
            continue
        payload = json.loads(base64.b64decode(row["payload"]))
        if row["feed"] == "okx-bbo":
            payload["data"][0].update(bids=[["110", "100"]], asks=[["111", "100"]])
            row["payload"] = base64.b64encode(json.dumps(payload).encode()).decode()
    with gzip.open(path, "wt") as stream:
        for row in rows:
            stream.write(json.dumps(row) + "\n")
    manifest = next(spool.glob("*.manifest.json"))
    saved = json.loads(manifest.read_text())
    saved["sha256"] = core.sha(path)
    manifest.write_text(json.dumps(saved))


class MarketBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        fixture(self.root, seconds=800)
        self.config = config(self.root)

    def execute(self, suffix="one"):
        protocol = market.prepare(self.config)
        path = self.root / (suffix + "-protocol.json")
        core.save(path, protocol)
        return market.run(path, self.root / suffix)

    def test_real_spool_format_to_models_and_audited_prediction_ledger(self):
        result = self.execute()
        self.assertTrue(result["models_fitted"], result)
        self.assertEqual(result["evaluation_opportunities"], 290)
        self.assertEqual(result["eligible_opportunities"], 290)
        self.assertEqual(result["conclusion"], "NUMERICALLY_EQUAL")
        self.assertFalse(result["deployment_authorized"])
        self.assertFalse(result["formal_conclusion_authorized"])
        self.assertIn("SYNTHETIC", result["scope"])
        folder = self.root / "one"
        self.assertTrue((folder / "models.json").exists())
        self.assertTrue((folder / "evaluation-trace.jsonl").exists())
        with (folder / "evaluation/predictions.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 290)
        self.assertEqual(rows[0]["decision_time_ms"], "410000")
        self.assertEqual(
            core.verify_completed(folder / "evaluation/report")["metrics"], result["metrics"]
        )

    def test_saved_workflow_verifies_without_refit_and_detects_changed_model(self):
        result = self.execute()
        with patch.object(market.native_forecast, "fit", side_effect=AssertionError("refit")):
            self.assertEqual(market.verify(self.root / "one"), result)
        (self.root / "one/models.json").write_text("{}")
        with self.assertRaises(core.StudyError):
            market.verify(self.root / "one")

    def test_prepare_never_reads_outcomes_or_fits_and_run_requires_receipt(self):
        with patch.object(market, "bounded_spool", side_effect=AssertionError("read outcomes")):
            p = market.prepare(self.config)
        path = self.root / "p.json"
        core.save(path, p)
        original = market.spool_study

        def check(protocol, out):
            self.assertTrue((out / "protocol.json").exists())
            self.assertTrue((out / "started.json").exists())
            return original(protocol, out)

        with patch.object(market, "spool_study", side_effect=check):
            self.assertTrue(market.run(path, self.root / "run")["models_fitted"])

    def test_total_decompression_budget_precedes_inherited_verification(self):
        with (
            patch.object(market, "MAX_UNCOMPRESSED", 100),
            patch.object(
                market, "verify_spool", side_effect=AssertionError("inherited verifier ran first")
            ),
        ):
            result = self.execute()
        self.assertEqual(result["conclusion"], "BLOCKED_DATA_QUALITY")
        self.assertFalse((self.root / "one/models.json").exists())

    def test_missing_instrument_metadata_blocks_before_fitting(self):
        (self.root / "metadata/binance-before.json").unlink()
        with patch.object(market.native_forecast, "fit", side_effect=AssertionError("fit")):
            result = self.execute()
        self.assertEqual(result["conclusion"], "BLOCKED_INSTRUMENT_METADATA")

    def test_changed_segment_is_blocked_before_fitting(self):
        p = market.prepare(self.config)
        path = self.root / "p.json"
        core.save(path, p)
        with next((self.root / "spool").glob("*.jsonl.gz")).open("ab") as stream:
            stream.write(b"changed")
        with patch.object(market.native_forecast, "fit", side_effect=AssertionError("fit")):
            result = market.run(path, self.root / "run")
        self.assertEqual(result["conclusion"], "BLOCKED_INTEGRITY")

    def test_test_labels_do_not_change_training_or_models(self):
        self.execute("first")
        first = json.loads((self.root / "first/models.json").read_text())
        alter_test_quotes(self.root / "spool")
        result = self.execute("second")
        self.assertTrue(result["models_fitted"], result)
        second = json.loads((self.root / "second/models.json").read_text())
        self.assertEqual(first, second)
        self.assertGreater(result["metrics"]["zero"]["mae_bps"], 0)

    def test_connection_boundary_fails_before_fit(self):
        other = self.root / "other"
        other.mkdir()
        fixture(other, seconds=1100, mode="reconnect")
        self.config = config(other)
        with patch.object(market.native_forecast, "fit", side_effect=AssertionError("fit")):
            result = self.execute()
        self.assertEqual(result["conclusion"], "BLOCKED_RECORDING")

    def test_receive_regression_fails_without_timestamp_repair(self):
        other = self.root / "other"
        other.mkdir()
        fixture(other, seconds=1100, mode="receive_regression")
        self.config = config(other)
        with patch.object(market.native_forecast, "fit", side_effect=AssertionError("fit")):
            result = self.execute()
        self.assertEqual(result["conclusion"], "BLOCKED_RECORDING")

    def test_missing_and_stale_quotes_remain_calendar_rows(self):
        self.config["max_quote_age_ms"] = 1
        result = self.execute()
        self.assertEqual(result["conclusion"], "BLOCKED_INSUFFICIENT_TRAINING")
        self.assertFalse((self.root / "one/models.json").exists())

    def test_training_endpoint_labels_are_purged(self):
        self.execute()
        saved = json.loads((self.root / "one/models.json").read_text())
        self.assertLess(
            saved["training_label_end_ms"] + self.config["embargo_ms"],
            self.config["train"]["end_ms"],
        )
        self.assertLess(saved["training_label_end_ms"], self.config["test"]["start_ms"])
        self.assertGreater(saved["training_rejections"]["training_endpoint_embargo"], 0)

    def test_calendar_overlap_unsupported_config_and_inference_fail_closed(self):
        for update in (
            {"test": dict(start_ms=390000, end_ms=700000, grid_ms=1000)},
            {"horizon_ms": True},
            {"embargo_ms": 0},
            {"metric": "sharpe"},
            {"inference": dict(block_ms=1000, replications=500, seed=42, minimum_effect=0)},
        ):
            with self.subTest(update=update), self.assertRaises(core.StudyError):
                market.prepare(dict(self.config, **update))
        with self.assertRaises(core.StudyError):
            market.prepare(dict(schema_version=1, mode="retained_native", samples_dir="x", lag=500))

    def test_interrupted_run_not_overwritten(self):
        p = market.prepare(self.config)
        path = self.root / "p.json"
        core.save(path, p)
        (self.root / "run").mkdir()
        with self.assertRaises(FileExistsError):
            market.run(path, self.root / "run")

    def test_published_native_example_preserves_all_variants_without_fitting(self):
        samples = Path(market.__file__).with_name("examples") / "retained-native"
        p = market.prepare(dict(schema_version=1, mode="retained_native", samples_dir=str(samples)))
        path = self.root / "p.json"
        core.save(path, p)
        with patch.object(market.native_forecast, "fit", side_effect=AssertionError("refit")):
            result = market.run(path, self.root / "native")
        self.assertEqual(result["conclusion"], "INCONCLUSIVE_REUSED_NATIVE_EVIDENCE", result)
        self.assertFalse(result["models_fitted"])
        self.assertEqual([c["lag_ms"] for c in result["cases"]], [0, 100, 500, 1000])
        self.assertTrue(all(c["eligible_opportunities"] == 28614 for c in result["cases"]))
        self.assertTrue(all(c["paired_mae_reduction"] < 0 for c in result["cases"]))


class EvidenceTests(unittest.TestCase):
    def test_catalog_reports_existing_fills_without_fresh_authentication(self):
        with patch(
            "research.decision_study.okx_demo.Client", side_effect=AssertionError("network")
        ):
            result = evidence.catalog()
        self.assertEqual(result["demo"]["completed_round_trips"], 3)
        self.assertEqual(result["demo"]["fills"], 6)
        self.assertEqual(result["demo"]["quote_snapshots"], 55)
        self.assertFalse(result["fresh_account_authentication_checked"])
        self.assertFalse(result["deployment_authorized"])

    def test_read_only_auth_check_requests_only_account_config(self):
        with patch("research.decision_study.okx_demo.Client") as client:
            client.return_value.get.return_value = [{"private_identifier": "do not print"}]
            result = evidence.account_status("eea")
            client.return_value.get.assert_called_once_with("/api/v5/account/config")
        self.assertTrue(result["authenticated"])
        self.assertEqual(result["orders_submitted"], 0)
        self.assertNotIn("private_identifier", json.dumps(result))

    def test_evidence_endpoint_is_local_and_exposes_no_credentials(self):
        class Harness(unittest.TestCase):
            setUp = bot_tests.ResearchBotHTTPTests.setUp
            stop = bot_tests.ResearchBotHTTPTests.stop
            request = bot_tests.ResearchBotHTTPTests.request

        test = Harness()
        test.setUp()
        try:
            code, body = test.request("/evidence")
            self.assertEqual(code, 200, body)
            self.assertEqual(json.loads(body)["demo"]["fills"], 6)
            self.assertEqual(test.request("/evidence", origin="https://example.com")[0], 403)
        finally:
            test.doCleanups()

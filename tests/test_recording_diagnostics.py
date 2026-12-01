"""Outcome-free readiness, original-order witnesses and immutable recipe checks."""

import gzip
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, market, recordings
from tests.test_capture_qualification import fixture


def rewrite(spool, mutate):
    path = next(spool.glob("*.jsonl.gz"))
    with gzip.open(path, "rt") as stream:
        rows = [json.loads(line) for line in stream]
    mutate(rows)
    with gzip.open(path, "wt") as stream:
        for row in rows:
            stream.write(json.dumps(row) + "\n")
    manifest = next(spool.glob("*.manifest.json"))
    saved = json.loads(manifest.read_text())
    saved["sha256"] = core.sha(path)
    saved["records"] = len(rows)
    manifest.write_text(json.dumps(saved))


class RecordingDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.spool, self.metadata = fixture(self.root, seconds=800)

    def codes(self, report):
        return {item["code"] for item in report["issues"]}

    def audit(self):
        return recordings.assess(self.spool, self.metadata)

    def recipe(self, **updates):
        saved = core.strict_json(
            (Path(recordings.__file__).with_name("examples") / "recording-recipe.json").read_bytes()
        )
        saved["evidence_kind"] = "synthetic"
        saved.update(updates)
        path = self.root / "recipe.json"
        path.write_bytes(core.encoded(saved))
        return path

    def test_healthy_capture_diagnostics_never_fit_or_compute_targets(self):
        with (
            patch.object(market.native_forecast, "fit", side_effect=AssertionError("fit")),
            patch.object(market.Features, "point", side_effect=AssertionError("target")),
        ):
            report = self.audit()
        self.assertEqual(report["status"], "READY_FOR_EXPLORATORY_PLANNING", report)
        self.assertEqual(report["issues"], [])
        self.assertFalse(report["models_fitted"])
        self.assertEqual(report["outcomes_computed"], 0)
        self.assertFalse(report["formal_conclusion_authorized"])
        self.assertEqual(report["metrics"]["recognized_quotes"], {"binance": 800, "okx": 800})

    def test_missing_original_metadata_is_not_replaced_with_current_responses(self):
        (self.metadata / "binance-before.json").unlink()
        with patch(
            "research.roadmap.public_instruments.fetch",
            side_effect=AssertionError("current metadata"),
        ):
            report = self.audit()
        self.assertIn("METADATA_MISSING", self.codes(report))
        self.assertEqual(report["missing_metadata_files"], ["binance-before.json"])
        self.assertIn("current responses cannot qualify", report["issues"][0]["action"])

    def test_transport_error_has_specific_remedy_and_raw_witness(self):
        rewrite(self.spool, lambda rows: rows[5].update(kind="transport_error"))
        report = self.audit()
        self.assertIn("TRANSPORT_ERROR", self.codes(report))
        item = next(i for i in report["issues"] if i["code"] == "TRANSPORT_ERROR")
        self.assertEqual(item["first_witness"]["raw_line_1based"], 6)
        self.assertEqual(item["category"], "new_capture_required")
        self.assertIn("convenient prefix", item["action"])
        self.assertEqual(report["status"], "BLOCKED_RECORDING")

    def test_receive_regression_is_not_sorted_or_repaired(self):
        rewrite(self.spool, lambda rows: rows[6].update(receive_monotonic_ns=1))
        report = self.audit()
        self.assertIn("RECEIVE_REGRESSION", self.codes(report))
        self.assertIn(
            "Do not sort",
            next(i for i in report["issues"] if i["code"] == "RECEIVE_REGRESSION")["action"],
        )

    def test_bad_clock_types_and_invalid_record_produce_typed_issues(self):
        rewrite(self.spool, lambda rows: rows[3].update(receive_monotonic_ns=True))
        self.assertIn("INVALID_CLOCK", self.codes(self.audit()))
        rewrite(self.spool, lambda rows: rows[4].pop("writer_start_monotonic_ns"))
        self.assertIn("INVALID_RECORD", self.codes(self.audit()))

    def test_connection_change_and_capture_faults_stay_blocked(self):
        rewrite(self.spool, lambda rows: rows[12].update(connection_id="replacement"))
        status = next(self.spool.glob("*.status.json"))
        saved = json.loads(status.read_text())
        saved["faults"] = ["transport_error"]
        status.write_text(json.dumps(saved))
        codes = self.codes(self.audit())
        self.assertIn("CONNECTION_REPLACED", codes)
        self.assertIn("CAPTURE_FAULTS", codes)

    def test_budget_blocks_before_inherited_verifier(self):
        with (
            patch.object(market, "MAX_UNCOMPRESSED", 100),
            patch.object(
                recordings, "verify_spool", side_effect=AssertionError("unbounded verifier")
            ),
        ):
            report = self.audit()
        self.assertEqual(self.codes(report), {"READ_BUDGET_EXCEEDED"})
        self.assertEqual(report["status"], "BLOCKED_RECORDING")

    def test_changed_source_invalidates_saved_audit(self):
        recordings.write(self.spool, self.metadata, self.root / "audit")
        with next(self.spool.glob("*.jsonl.gz")).open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaises(core.StudyError):
            recordings.verify(self.root / "audit")

    def test_saved_audit_inventory_detects_tampering(self):
        result = recordings.write(self.spool, self.metadata, self.root / "audit")
        self.assertEqual(recordings.verify(self.root / "audit"), result)
        (self.root / "audit/report.md").write_text("changed")
        with self.assertRaises(core.StudyError):
            recordings.verify(self.root / "audit")

    def test_relative_recipe_becomes_exact_market_plan_and_runs(self):
        recordings.write(self.spool, self.metadata, self.root / "audit")
        recipe = self.recipe()
        with patch.object(market.native_forecast, "fit", side_effect=AssertionError("fit")):
            config = recordings.plan(self.root / "audit", recipe, self.root / "plan")
        receipt = json.loads((self.root / "plan/planning-receipt.json").read_text())
        self.assertEqual(receipt["anchor_ms"], 2000)
        self.assertEqual(config["train"], dict(start_ms=12000, end_ms=192000, grid_ms=1000))
        self.assertEqual(config["test"], dict(start_ms=202000, end_ms=332000, grid_ms=1000))
        self.assertFalse(receipt["formal_conclusion_authorized"])
        self.assertEqual(receipt["outcomes_computed"], 0)
        protocol = market.prepare(config)
        core.save(self.root / "market-protocol.json", protocol)
        result = market.run(self.root / "market-protocol.json", self.root / "study")
        self.assertTrue(result["models_fitted"], result)
        self.assertEqual(result["evaluation_opportunities"], 130)
        self.assertFalse(result["deployment_authorized"])

    def test_blocked_capture_cannot_generate_plan(self):
        (self.metadata / "okx-after.json").unlink()
        recordings.write(self.spool, self.metadata, self.root / "audit")
        with self.assertRaises(core.StudyError):
            recordings.plan(self.root / "audit", self.recipe(), self.root / "plan")
        self.assertFalse((self.root / "plan").exists())

    def test_short_and_outside_recipes_are_not_silently_trimmed(self):
        recordings.write(self.spool, self.metadata, self.root / "audit")
        for updates in (
            {"train_offsets_ms": [10000, 50000]},
            {"test_offsets_ms": [200000, 220000]},
            {"test_offsets_ms": [200000, 900000]},
            {"grid_ms": True},
        ):
            with self.subTest(updates=updates), self.assertRaises(core.StudyError):
                recordings.plan(self.root / "audit", self.recipe(**updates), self.root / "plan")
        self.assertFalse((self.root / "plan").exists())

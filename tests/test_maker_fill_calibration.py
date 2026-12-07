"""Fill forecast scores require complete, aligned, causally declared lifecycle data."""

import copy
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from research.bot import core, maker_fill_calibration as calibration


class FillCalibrationTests(unittest.TestCase):
    def setUp(self):
        self.pred = core.strict_json(calibration.EXAMPLE.read_bytes())
        self.source = core.strict_json(calibration.LIFECYCLE.read_bytes())

    def evaluate(self):
        return calibration.evaluate(self.pred, self.source)

    def test_known_scores_and_fixed_controls(self):
        r = self.evaluate()
        self.assertEqual(r["scored_orders"], 3)
        self.assertAlmostEqual(float(r["scores"]["candidate"]["brier_any_fill"]), 0.41 / 3)
        self.assertEqual(Decimal(r["scores"]["candidate"]["mae_fill_fraction"]), Decimal(".3"))
        self.assertAlmostEqual(float(r["scores"]["zero_fill"]["brier_any_fill"]), 2 / 3)
        self.assertAlmostEqual(float(r["scores"]["full_fill"]["brier_any_fill"]), 1 / 3)
        for control in ("zero_fill", "full_fill"):
            self.assertEqual(Decimal(r["scores"][control]["mae_fill_fraction"]), Decimal(".5"))

    def test_partial_fill_and_duplicate_notifications_are_reconciled_once(self):
        r = self.evaluate()
        self.assertEqual(r["duplicate_fill_notifications"], 1)
        self.assertEqual(r["order_diagnostics"][0]["observed_fill_fraction"], "0.5")
        self.assertEqual(r["order_diagnostics"][0]["observed_any_fill"], 1)
        self.assertEqual(r["order_diagnostics"][0]["terminal_state"], "canceled")

    def test_rejected_submission_stays_in_denominator(self):
        r = self.evaluate()
        self.assertEqual(r["declared_orders"], 3)
        self.assertEqual(r["rejected_orders"], 1)
        self.assertEqual(r["order_diagnostics"][2]["observed_fill_fraction"], "0")
        self.assertEqual(r["order_diagnostics"][2]["brier_error"], "0.16")

    def test_tied_and_late_predictions_are_rejected(self):
        for stamp in (1000000000, 1000000001):
            self.pred["predictions"][0]["local_prediction_ns"] = stamp
            with self.assertRaises(ValueError):
                self.evaluate()

    def test_session_clock_instrument_and_evidence_kind_must_match(self):
        for key, value in [
            ("session_id", "other"),
            ("clock", "venue_time_ms"),
            ("instrument", "BTC-USDT"),
            ("evidence_kind", "user_supplied"),
            ("environment", "production"),
        ]:
            with self.subTest(key=key):
                p = copy.deepcopy(self.pred)
                p[key] = value
                with self.assertRaises(ValueError):
                    calibration.evaluate(p, self.source)

    def test_missing_duplicate_and_unknown_prediction_ids_rejected(self):
        for rows in (
            self.pred["predictions"][:2],
            self.pred["predictions"][:2] + [self.pred["predictions"][0]],
            self.pred["predictions"][:2] + [dict(self.pred["predictions"][2], order_id="unknown")],
        ):
            p = copy.deepcopy(self.pred)
            p["predictions"] = rows
            with self.assertRaises(ValueError):
                calibration.evaluate(p, self.source)

    def test_probabilities_and_fractions_are_bounded_explicit_decimals(self):
        for key in ("probability_any_fill", "expected_fill_fraction"):
            for value in ("-0.1", "1.1", "NaN", True, 0.5):
                p = copy.deepcopy(self.pred)
                p["predictions"][0][key] = value
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    calibration.evaluate(p, self.source)

    def test_primary_metric_and_terminal_target_cannot_be_reinterpreted(self):
        for key, value in [
            ("primary_metric", "mae_fill_fraction"),
            ("target", "fill_within_50ms"),
            ("schema_version", True),
        ]:
            p = copy.deepcopy(self.pred)
            p[key] = value
            with self.assertRaises(ValueError):
                calibration.evaluate(p, self.source)
        self.pred["lifecycle_sha256"] = "not-a-prospective-input"
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_incomplete_lifecycle_is_not_scored_on_a_survivor_subset(self):
        self.source["events"] = [
            e
            for e in self.source["events"]
            if not (e["kind"] == "ack" and e["order_id"] == "maker-filled")
        ]
        r = self.evaluate()
        self.assertEqual(r["status"], "NOT_SCORABLE_INCOMPLETE_LIFECYCLE")
        self.assertEqual(r["scored_orders"], 0)
        self.assertEqual(r["declared_orders"], 3)
        self.assertIsNone(r["scores"])
        self.assertIsNone(r["reliability_bins"])
        self.assertEqual(r["missing_evidence"]["missing_ack_orders"], 1)

    def test_inconsistent_terminal_quantities_block_the_report(self):
        for e in self.source["events"]:
            if e["kind"] == "terminal" and e["order_id"] == "maker-partial":
                e["accFillSz"] = "0"
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_incoherent_model_heads_are_flagged_without_dropping_rows(self):
        self.pred["predictions"][0]["probability_any_fill"] = "0.2"
        self.pred["predictions"][0]["expected_fill_fraction"] = "0.9"
        r = self.evaluate()
        self.assertEqual(r["coherence_violations"], 1)
        self.assertEqual(r["scored_orders"], 3)
        self.assertFalse(r["order_diagnostics"][0]["internally_coherent"])

    def test_reliability_bins_keep_empty_rates_unknown_and_one_in_final_bin(self):
        for row, value in zip(self.pred["predictions"], ("0", "0.2", "1")):
            row["probability_any_fill"] = value
        bins = self.evaluate()["reliability_bins"]
        self.assertEqual([b["orders"] for b in bins], [1, 1, 0, 0, 1])
        self.assertIsNone(bins[2]["mean_predicted_probability"])
        self.assertIsNone(bins[2]["observed_any_fill_rate"])
        self.assertTrue(bins[4]["upper_inclusive"])
        self.assertFalse(bins[0]["upper_inclusive"])

    def test_prediction_order_does_not_change_joined_outcomes(self):
        before = self.evaluate()
        self.pred["predictions"].reverse()
        self.assertEqual(self.evaluate(), before)

    def test_venue_timestamps_are_not_subtracted_from_prediction_clock(self):
        before = self.evaluate()
        for e in self.source["events"]:
            if e["kind"] == "fill":
                e["venue_time_ms"] = 0
        after = self.evaluate()
        self.assertEqual(after, before)

    def test_descriptive_scores_never_validate_timing_or_economic_edge(self):
        r = self.evaluate()
        for key in (
            "out_of_time_validation_established",
            "prediction_creation_time_verified",
            "execution_model_validated",
            "formal_conclusion_authorized",
            "economic_value_established",
            "deployment_authorized",
        ):
            self.assertFalse(r[key])
        self.assertEqual(r["new_observations_acquired"], 0)
        encoded = core.encoded(r).decode()
        for private in self.source["declared_order_ids"] + [self.source["session_id"]]:
            self.assertNotIn(private, encoded)

    def test_source_objects_are_not_modified(self):
        p, s = copy.deepcopy(self.pred), copy.deepcopy(self.source)
        self.evaluate()
        self.assertEqual(self.pred, p)
        self.assertEqual(self.source, s)


class FillCalibrationArtifactTests(unittest.TestCase):
    def test_saved_outputs_recompute_and_reindexed_tampering_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            r = calibration.run(calibration.EXAMPLE, calibration.LIFECYCLE, out)
            self.assertEqual(calibration.verify(calibration.EXAMPLE, calibration.LIFECYCLE, out), r)
            r["execution_model_validated"] = True
            (out / "result.json").write_bytes(core.encoded(r))
            (out / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                )
            )
            with self.assertRaises(ValueError):
                calibration.verify(calibration.EXAMPLE, calibration.LIFECYCLE, out)

    def test_private_user_supplied_inputs_require_output_outside_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = core.strict_json(calibration.EXAMPLE.read_bytes())
            s = core.strict_json(calibration.LIFECYCLE.read_bytes())
            p["evidence_kind"] = s["evidence_kind"] = "user_supplied"
            pp = Path(tmp) / "predictions.json"
            sp = Path(tmp) / "source.json"
            pp.write_bytes(core.encoded(p))
            sp.write_bytes(core.encoded(s))
            with self.assertRaises(ValueError):
                calibration.run(pp, sp, core.ROOT / "reports/not-created-fill-calibration")
            out = Path(tmp) / "run"
            r = calibration.run(pp, sp, out)
            self.assertEqual(r["status"], "UNVERIFIED_FILL_PREDICTION_DIAGNOSTICS")
            self.assertEqual(calibration.verify(pp, sp, out), r)

    def test_output_cannot_change_a_sealed_source_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            pp = Path(tmp) / "predictions.json"
            sp = Path(tmp) / "source.json"
            pp.write_bytes(calibration.EXAMPLE.read_bytes())
            sp.write_bytes(calibration.LIFECYCLE.read_bytes())
            (Path(tmp) / "checksums.json").write_text("{}")
            with self.assertRaises(ValueError):
                calibration.run(pp, sp, Path(tmp) / "nested-run")

    def test_changed_prediction_source_and_rendered_outputs_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            pp = Path(tmp) / "predictions.json"
            pp.write_bytes(calibration.EXAMPLE.read_bytes())
            out = Path(tmp) / "run"
            calibration.run(pp, calibration.LIFECYCLE, out)
            p = core.strict_json(pp.read_bytes())
            p["predictions"][0]["probability_any_fill"] = "0.8"
            pp.write_bytes(core.encoded(p))
            with self.assertRaises(ValueError):
                calibration.verify(pp, calibration.LIFECYCLE, out)
            pp.write_bytes(calibration.EXAMPLE.read_bytes())
            (out / "report.html").write_text("changed")
            with self.assertRaises(ValueError):
                calibration.verify(pp, calibration.LIFECYCLE, out)

    def test_symlink_inputs_and_unexpected_artifact_files_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            alias = Path(tmp) / "alias"
            alias.symlink_to(calibration.EXAMPLE)
            with self.assertRaises(ValueError):
                calibration.read(alias)
            out = Path(tmp) / "run"
            calibration.run(calibration.EXAMPLE, calibration.LIFECYCLE, out)
            (out / "extra").write_text("unknown")
            with self.assertRaises(ValueError):
                calibration.verify(calibration.EXAMPLE, calibration.LIFECYCLE, out)


class FillCalibrationHTTPTests(unittest.TestCase):
    def test_read_only_example_origin_and_failed_source(self):
        from http.server import ThreadingHTTPServer
        from threading import Thread
        from unittest.mock import patch
        from urllib.error import HTTPError
        from urllib.request import Request, build_opener, ProxyHandler
        import json
        from research.bot.server import handler

        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "store"
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(store))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            url = f"http://127.0.0.1:{server.server_port}"
            try:
                with opener.open(url + "/maker-fill-calibration", timeout=20) as response:
                    r = json.load(response)
                self.assertEqual(r["scored_orders"], 3)
                self.assertFalse(r["execution_model_validated"])
                with opener.open(url + "/maker-fill-calibration.html", timeout=20) as response:
                    self.assertIn(b"terminal-fill prediction diagnostics", response.read())
                self.assertEqual(list(store.iterdir()), [])
                with self.assertRaises(HTTPError) as error:
                    opener.open(
                        Request(
                            url + "/maker-fill-calibration",
                            headers={"Origin": "https://example.com"},
                        )
                    )
                self.assertEqual(error.exception.code, 403)
                error.exception.close()
                with (
                    patch.object(
                        calibration, "example", side_effect=ValueError("private source detail")
                    ),
                    self.assertRaises(HTTPError) as error,
                ):
                    opener.open(url + "/maker-fill-calibration")
                self.assertEqual(error.exception.code, 400)
                self.assertNotIn(b"private source detail", error.exception.read())
                error.exception.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

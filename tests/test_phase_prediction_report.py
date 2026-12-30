"""Fresh publication is bound to the frozen forecast and complete original worker tape."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.marketdata import phase_prediction_report as report


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # One full independent offline replay per process, never a cached result
        # from capture. Rendering/network access are forbidden during verification.
        with patch.object(
            report, "render", side_effect=AssertionError("No rerender during verify")
        ):
            cls.result = report.verify(report.PUBLICATION)
        cls.rows = report.artifacts.read_compressed(
            report.PUBLICATION / "slot-audit.jsonl.gz", 21600
        )

    def test_all_original_slots_and_both_policy_statuses_are_retained(self):
        self.assertEqual(len(self.rows), 21600)
        self.assertEqual(self.result["observer_decisions"], 43200)
        self.assertEqual(self.result["post_slots_per_policy"], 10800)
        for session in range(18):
            rows = self.rows[session * 1200 : (session + 1) * 1200]
            self.assertEqual([row["slot"] for row in rows], list(range(1200)))
            self.assertTrue(all(row["session"] == session for row in rows))
            self.assertTrue(all(set(row["policies"]) == {"frozen", "recalibrated"} for row in rows))
            self.assertEqual(len(rows[600:]), 600)

    def test_forecasts_reconcile_to_all_post_buckets_and_keep_gap_region(self):
        for session in self.result["sessions"]:
            rows = self.rows[session["session"] * 1200 : (session["session"] + 1) * 1200]
            forecast = session["forecast"]
            if forecast["status"] == "AVAILABLE":
                self.assertAlmostEqual(
                    sum(r["predicted_ready_difference"] for r in rows[600:]),
                    forecast["predicted_full_post_ready_difference"],
                )
                gap = [r for r in rows if r["region"] == "gap_calibration_lead"]
                self.assertTrue(gap)
                self.assertTrue(all(r["predicted_ready_difference"] == 0 for r in gap))
                self.assertLess(forecast["latest_input_ns"], forecast["prefix_cutoff_ns"])
            actual = sum(
                (r["policies"]["recalibrated"]["status"] == "READY")
                - (r["policies"]["frozen"]["status"] == "READY")
                for r in rows[600:]
            )
            self.assertEqual(actual, session["post_ready_difference"])

    def test_screen_recomputed_without_changing_old_failed_result(self):
        self.assertEqual(
            report.audit.screen(self.result["sessions"]), self.result["predictive_screen"]
        )
        self.assertFalse(self.result["original_replication_screen"])
        self.assertFalse(self.result["old_results_in_new_endpoint"])
        self.assertFalse(self.result["per_session_predictions_written_live"])
        self.assertFalse(self.result["production_policy_selected"])
        self.assertFalse(self.result["statistical_inference_performed"])
        self.assertFalse(self.result["financial_holdout_used"])
        self.assertEqual(self.result["thresholds_swept"], 0)
        self.assertEqual(self.result["account_actions"], 0)
        self.assertFalse(self.result["deployment_authorized"])

    def test_original_timing_limits_never_relaxed(self):
        self.assertEqual(
            self.result["timing_limits"],
            dict(
                interval_ns=50000000, maximum_lateness_ns=5000000, maximum_feature_age_ns=20000000
            ),
        )
        self.assertEqual(self.result["metadata_age_limit_ns"], 30000000000)
        self.assertEqual(
            self.result["matched_computed_frames"], self.result["exact_feature_matches"]
        )

    def test_failed_capture_keeps_primary_inconclusive_and_missing_slots_visible(self):
        r = self.result
        self.assertEqual(r["completed_sessions"], 9)
        self.assertEqual(r["forecast_available_sessions"], 9)
        self.assertEqual(r["predictive_screen"]["status"], "INCONCLUSIVE_INCOMPLETE")
        self.assertIsNone(r["predictive_screen"]["ready"])
        self.assertEqual(
            r["unobserved_post_slots_per_policy"], dict(frozen=5400, recalibrated=5400)
        )
        self.assertEqual(r["legacy_wrapper_status"], "BLOCKED_EARLY_TERMINATION_ENVELOPE")
        self.assertTrue(r["failure_accounting_added_after_capture"])
        first = r["operational_failures"][0]
        self.assertEqual(first["session"], 9)
        self.assertEqual(first["source_notice"]["code"], "64008")
        self.assertEqual(len(r["operational_failures"]), 9)
        self.assertTrue(
            all(
                f["failure_class"] == "WebSocketBadStatusException"
                for f in r["operational_failures"][1:]
            )
        )

    def test_plot_is_bound_to_independently_recomputed_data(self):
        data = report.plot_data(self.result)
        digest = sha256(report.encoded(data)).hexdigest()
        svg = (report.PUBLICATION / "figures/prediction-vs-observed.svg").read_text()
        self.assertIn("plot_data_sha256=" + digest, svg)
        self.assertEqual(len(data["sessions"]), 18)

    def test_each_research_decision_keeps_adaptation_experimental(self):
        for status in ("DESCRIPTIVE_SUPPORT", "SCREEN_FAILED", "INCONCLUSIVE_NO_RANK_VARIATION"):
            r = deepcopy(self.result)
            r["predictive_screen"]["status"] = status
            text = report.decision(r)
            self.assertIn("keep recalibration experimental", text)
            self.assertIn("previous three-batch replication remains failed", text)
        r["predictive_screen"]["status"] = "SCREEN_FAILED"
        self.assertIn("not a validated predictor", report.decision(r))

    def test_source_checksum_tamper_and_symlink_fail_before_replay(self):
        # Construct only the directory surface needed to test pre-replay gates.
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            for name in report.FILES:
                if name in ("source", "figures"):
                    (out / name).mkdir()
                else:
                    (out / name).write_bytes(b"bad")
            with self.assertRaises((ValueError, json.JSONDecodeError)):
                report.verify(out)
            (out / "plan-link").symlink_to(report.PUBLICATION / "result.json")
            with self.assertRaises(ValueError):
                report.verify(out)

    def test_resealed_checksums_cannot_replace_pinned_artifacts(self):
        bound = report.bindings()
        actual = sha256((report.PUBLICATION / "slot-audit.jsonl.gz").read_bytes()).hexdigest()
        self.assertEqual(actual, bound["artifacts_sha256"]["slot-audit.jsonl.gz"])
        changed = deepcopy(bound)
        changed["artifacts_sha256"]["slot-audit.jsonl.gz"] = "0" * 64
        # Byte pin cannot be bypassed by changing an ordinary checksums.json.
        self.assertNotEqual(actual, changed["artifacts_sha256"]["slot-audit.jsonl.gz"])
        with patch.object(
            report.BINDINGS.__class__, "read_bytes", return_value=report.encoded(changed)
        ):
            with self.assertRaises(ValueError):
                report.bindings()


if __name__ == "__main__":
    unittest.main()

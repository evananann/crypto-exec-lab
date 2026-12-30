"""The published fresh endpoint retains every missing/recovery slot and raw pilot."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.marketdata import phase_transport_report as report


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(
            report.previous, "render", side_effect=AssertionError("No render in verify")
        ):
            cls.result = report.verify(report.PUBLICATION)
        cls.rows = report.artifacts.read_compressed(
            report.PUBLICATION / "slot-audit.jsonl.gz", 21600
        )

    def test_full_original_budget_and_half_counts_reconcile(self):
        self.assertEqual(len(self.rows), 21600)
        self.assertEqual(self.result["observer_decisions"], 43200)
        self.assertEqual(self.result["post_slots_per_policy"], 10800)
        for sid in range(18):
            rows = self.rows[sid * 1200 : (sid + 1) * 1200]
            self.assertEqual([r["slot"] for r in rows], list(range(1200)))
            self.assertTrue(all(r["session"] == sid for r in rows))
        for h in self.result["half_counts"].values():
            for counts in h.values():
                self.assertEqual(sum(counts.values()), 10800)

    def test_forecasts_use_only_bounded_prefix_and_keep_all_post_slots(self):
        for s in self.result["sessions"]:
            f = s["forecast"]
            rows = self.rows[s["session"] * 1200 : (s["session"] + 1) * 1200]
            if f["status"] == "AVAILABLE":
                self.assertLess(f["latest_input_ns"], f["prefix_cutoff_ns"])
                self.assertEqual(len(f["post_bucket_predictions"]), 600)
                self.assertAlmostEqual(
                    sum(x["predicted_ready_difference"] for x in rows[600:]),
                    f["predicted_full_post_ready_difference"],
                )
            else:
                self.assertTrue(all(x["predicted_ready_difference"] is None for x in rows))
            self.assertEqual(
                s["post_ready_difference"],
                sum(
                    (x["policies"]["recalibrated"]["status"] == "READY")
                    - (x["policies"]["frozen"]["status"] == "READY")
                    for x in rows[600:]
                ),
            )

    def test_screen_recomputed_and_old_trials_never_pooled(self):
        self.assertEqual(
            self.result["predictive_screen"], report.audit.scoring.screen(self.result["sessions"])
        )
        self.assertFalse(self.result["original_replication_screen"])
        self.assertEqual(self.result["previous_predictive_status"], "INCONCLUSIVE_INCOMPLETE")
        self.assertFalse(self.result["per_session_predictions_written_live"])
        self.assertFalse(self.result["production_policy_selected"])
        self.assertFalse(self.result["orders_enabled"])
        self.assertFalse(self.result["financial_holdout_used"])
        self.assertFalse(self.result["statistical_inference_performed"])
        self.assertEqual(self.result["completed_sessions"], 18)
        self.assertEqual(self.result["predictive_screen"]["status"], "DESCRIPTIVE_SUPPORT")
        self.assertFalse(self.result["consistent_deadline_non_worsening"])
        self.assertEqual(self.result["transport_summary"]["upgrade_recoveries_attempted"], 0)
        self.assertEqual(self.result["account_actions"], 0)

    def test_transport_policy_and_original_timing_gates_remain_fixed(self):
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
        for s in self.result["sessions"]:
            self.assertEqual(s["connections"], sorted(s["connections"]))
            groups = report.audit.handshake_check(s["handshakes"])
            self.assertTrue(all(len(group) <= 3 for group in groups))
            self.assertTrue(
                all(
                    not row["retry"]
                    for row in s["handshakes"]
                    if row["http_status"] in (401, 403, 404)
                )
            )

    def test_original_engineering_abort_is_retained_and_not_scored(self):
        abort = self.result["engineering_abort"]
        self.assertEqual(abort["commit"], "de62b38")
        self.assertFalse(abort["model_outcomes_inspected"])
        directory = report.PUBLICATION / "engineering-abort"
        self.assertTrue((directory / "source/plan.json").is_file())
        self.assertTrue((directory / "phase_transport.py").is_file())
        self.assertEqual(len(self.result["sessions"]), 18)
        self.assertEqual(self.result["frozen_capture_commit"], "c643faf")

    def test_plot_embeds_recomputed_numeric_binding(self):
        raw = (report.PUBLICATION / "plot-data.json").read_bytes()
        svg = (report.PUBLICATION / "figures/prediction-vs-observed.svg").read_bytes()
        self.assertIn(("plot_data_sha256=" + sha256(raw).hexdigest()).encode(), svg)
        self.assertEqual(len(json.loads(raw)["sessions"]), 18)
        self.assertTrue(all(line == line.rstrip() for line in svg.splitlines()))

    def test_binding_tamper_and_invalid_publication_fail_closed(self):
        bound = report.bindings()
        changed = deepcopy(bound)
        changed["artifacts_sha256"]["slot-audit.jsonl.gz"] = "0" * 64
        with patch.object(
            report.BINDINGS.__class__, "read_bytes", return_value=report.encoded(changed)
        ):
            with self.assertRaises(ValueError):
                report.bindings()
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                report.verify(Path(directory))


if __name__ == "__main__":
    unittest.main()

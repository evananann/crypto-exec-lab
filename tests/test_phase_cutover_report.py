"""Source-bound FIFO cutover replay, complete budgets, and fixed policy gates."""

import base64
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from research.marketdata import phase_cutover_report as report


class HistoricalBoundaryTests(unittest.TestCase):
    def test_actual_noncommon_frame_321_computes_in_all_three_original_schedules(self):
        root = report.previous.PUBLICATION / "source/session-01"
        load = report.audit.load
        metadata, env, connections, fit = [
            load(root / n)
            for n in (
                "metadata-response.json",
                "metadata-envelope.json",
                "connections.json",
                "calibration.json",
            )
        ]
        updates = {
            x["event"]["metadata_id"]: x["event"]
            for x in report.r.read_rows(root / "metadata.jsonl.gz")
            if x["used"]
        }
        outputs = []
        for arm in report.r.POLICIES:
            engine = report.r.Engine(
                metadata, env, connections, fit["schedule"]["window_start_ns"] + 30000000000
            )
            target = None
            for row in report.r.read_rows(root / arm / "worker.jsonl.gz"):
                event = row.get("event", row)
                if row["kind"] == "cutover":
                    engine.now = iter([event["started_ns"], event["finished_ns"]]).__next__
                    engine.cutover()
                elif row["kind"] == "renewed":
                    u = updates[row["metadata_id"]]
                    engine.now = iter(
                        [event["processing_started_ns"], event["completed_ns"]]
                    ).__next__
                    engine.renew(
                        report.r.l2.decode(base64.b64decode(u["payload_base64"])),
                        u["available_ns"],
                        u["metadata_id"],
                    )
                elif row["kind"] == "transport":
                    engine.now = iter([event["started_ns"], event["finished_ns"]]).__next__
                    engine.recover(event["control"])
                elif row["kind"] == "processed":
                    engine.now = iter(
                        [
                            event[k]
                            for k in ("processing_started_ns", "book_read_ns", "completed_ns")
                        ]
                    ).__next__
                    actual = engine.wire(
                        base64.b64decode(event["payload_base64"]),
                        received_ns=event["received_ns"],
                        connection_id=event["connection_id"],
                    )
                    if row["frame_id"] == 321:
                        target = actual
                        break
            self.assertIsNotNone(target)
            self.assertIsNotNone(target["feature_packet"])
            if arm == "frozen":
                self.assertFalse(target["decision_eligible"])
            outputs.append(target["feature_packet"]["values"])
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(outputs[1], outputs[2])


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(report, "render", side_effect=AssertionError("Verify never renders")):
            cls.result = report.verify(report.PUBLICATION)
        cls.rows = report.artifacts.read_compressed(
            report.PUBLICATION / "slot-audit.jsonl.gz", 21600
        )

    def test_every_bucket_policy_and_gap_survives(self):
        self.assertEqual(len(self.rows), 21600)
        self.assertEqual(self.result["observer_decisions"], 64800)
        self.assertEqual(self.result["post_slots_per_policy"], 10800)
        for sid in range(18):
            group = self.rows[sid * 1200 : (sid + 1) * 1200]
            self.assertEqual([x["slot"] for x in group], list(range(1200)))
            self.assertTrue(all(x["session"] == sid for x in group))
            self.assertTrue(all(set(x["policies"]) == set(report.r.POLICIES) for x in group))
        for half in self.result["half_counts"].values():
            for counts in half.values():
                self.assertEqual(sum(counts.values()), 10800)

    def test_screen_is_exact_frozen_conjunction_not_a_promotion(self):
        self.assertEqual(self.result["completed_sessions"], 18)
        self.assertEqual(self.result["matched_computed_frames"], 10912)
        self.assertEqual(self.result["exact_feature_matches"], 10912)
        self.assertEqual(self.result["noncommon_computed_frames"], 0)
        self.assertEqual(self.result["policy_screen"]["status"], "INCONCLUSIVE")
        self.assertEqual(self.result["policy_screen"]["batches"][0]["guarded_activations"], 0)
        self.assertEqual(
            {
                p: sum(s["ineligible_computations"][p] for s in self.result["sessions"])
                for p in report.r.POLICIES
            },
            {p: 1 for p in report.r.POLICIES},
        )
        self.assertEqual(self.result["policy_screen"], report.audit.screen(self.result["sessions"]))
        for b in self.result["policy_screen"]["batches"]:
            if b["passes"]:
                self.assertGreater(b["guarded_activations"], 0)
                self.assertGreater(b["post_ready"]["guarded"], b["post_ready"]["frozen"])
                for p in ("frozen", "recalibrated"):
                    self.assertLessEqual(b["post_misses"]["guarded"], b["post_misses"][p])
        for key in (
            "production_policy_selected",
            "orders_enabled",
            "financial_holdout_used",
            "statistical_inference_performed",
            "previous_trial_pooled",
        ):
            self.assertFalse(self.result[key])
        self.assertEqual(self.result["thresholds_swept"], 0)
        self.assertEqual(self.result["account_actions"], 0)

    def test_timing_gates_and_runtime_freeze_unchanged(self):
        self.assertEqual(
            self.result["timing_limits"],
            dict(
                interval_ns=50000000, maximum_lateness_ns=5000000, maximum_feature_age_ns=20000000
            ),
        )
        self.assertEqual(self.result["metadata_age_limit_ns"], 30000000000)
        self.assertEqual(self.result["frozen_capture_commit"], "66490d8")
        self.assertEqual(report.r.PLAN["phase_activation_lead_ns"], 250000000)
        self.assertEqual(report.r.PLAN["primary"], report.r.previous.PLAN["primary"])

    def test_original_discrepancy_and_full_prior_budget_remain(self):
        old = json.loads((report.PUBLICATION / "diagnosis.json").read_bytes())
        self.assertEqual(old["previous_policy_screen"]["status"], "INCONCLUSIVE")
        self.assertEqual(old["noncommon_details"][0]["frame_id"], 321)
        self.assertEqual(old["original_buckets_retained"], 21600)
        self.assertEqual(
            len(
                report.artifacts.read_compressed(
                    report.PUBLICATION / "diagnosis-slots.jsonl.gz", 43200
                )
            ),
            21600,
        )
        self.assertEqual(old["previous_result_sha256"], report.r.PLAN["previous_result_sha256"])

    def test_source_bindings_fail_closed_before_replay(self):
        with patch.object(report, "BINDINGS_SHA256", "0" * 64):
            with self.assertRaises(ValueError):
                report.outputs(report.PUBLICATION)
        with patch.object(report.r.prediction.replication, "fingerprint", return_value={}):
            with self.assertRaises(ValueError):
                report.outputs(report.PUBLICATION)

    def test_plot_compression_and_methods_are_bound(self):
        b = report.bindings()
        for name in report.ARTIFACTS:
            self.assertEqual(
                sha256((report.PUBLICATION / name).read_bytes()).hexdigest(),
                b["artifacts_sha256"][name],
            )
        self.assertIn(
            (
                "plot_data_sha256="
                + sha256((report.PUBLICATION / "plot-data.json").read_bytes()).hexdigest()
            ).encode(),
            (report.PUBLICATION / "figures/policy-comparison.svg").read_bytes(),
        )

    def test_feedback_remains_causal_and_once_only(self):
        for s in self.result["sessions"]:
            for arm, rows in s["deadline_feedback"].items():
                self.assertLessEqual(len(rows), 1)
                if arm != "guarded":
                    self.assertEqual(rows, [])
                for e in rows:
                    self.assertEqual(e["trigger_status"], "MISSED_SLOT")
                    self.assertLessEqual(e["observed_finished_ns"], e["started_ns"])
                    if e["rollback_bucket"] is not None:
                        self.assertGreaterEqual(e["rollback_ns"], e["finished_ns"] + 250000000)
                        self.assertGreater(e["rollback_bucket"], e["trigger_slot"])


if __name__ == "__main__":
    unittest.main()

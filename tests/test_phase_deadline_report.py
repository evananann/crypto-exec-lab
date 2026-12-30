"""All-slot audit, mandatory causal rollback and conservative publication gates."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.marketdata import phase_deadline_report as report


def batch_fixture():
    return [
        dict(
            session=i,
            outcome="COMPLETED",
            feature_parity=True,
            noncommon=0,
            half_counts={
                p: {"post": {"READY": 2 if p == "guarded" else 1, "MISSED_SLOT": 1}}
                for p in report.r.POLICIES
            },
            phase_controls={"guarded": [dict(applied=True)]},
            deadline_feedback={"guarded": []},
        )
        for i in range(18)
    ]


class ScreenTests(unittest.TestCase):
    def test_requires_ready_gain_and_both_deadline_controls_in_every_batch(self):
        self.assertTrue(report.audit.screen(batch_fixture())["passes"])
        for control in ("frozen", "recalibrated"):
            rows = batch_fixture()
            rows[6]["half_counts"][control]["post"]["MISSED_SLOT"] = 0
            score = report.audit.screen(rows)
            self.assertEqual(score["status"], "NOT_SUPPORTED")
            self.assertFalse(score["passes"])
            self.assertFalse(score["batches"][1]["deadline_non_worsening"][control])
        rows = batch_fixture()
        for s in rows[12:]:
            s["half_counts"]["guarded"]["post"]["READY"] = 1
        self.assertFalse(report.audit.screen(rows)["passes"])

    def test_absence_of_eligible_activation_is_inconclusive_not_safe_success(self):
        rows = batch_fixture()
        for s in rows[:6]:
            s["phase_controls"]["guarded"] = [dict(applied=False)]
        self.assertEqual(report.audit.screen(rows)["status"], "INCONCLUSIVE")

    def test_missing_or_nonequivalent_session_blocks_complete_budget_claim(self):
        for change in ("outcome", "feature_parity", "noncommon"):
            rows = batch_fixture()
            rows[0][change] = {"outcome": "INCOMPLETE", "feature_parity": False, "noncommon": 1}[
                change
            ]
            self.assertEqual(report.audit.screen(rows)["status"], "INCONCLUSIVE")
        with self.assertRaises(ValueError):
            report.audit.screen(batch_fixture()[:-1])


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(
            report, "render", side_effect=AssertionError("No rendering in verification")
        ):
            cls.result = report.verify(report.PUBLICATION)
        cls.rows = report.artifacts.read_compressed(
            report.PUBLICATION / "slot-audit.jsonl.gz", 21600
        )
        cls.old_rows = report.artifacts.read_compressed(
            report.PUBLICATION / "diagnosis-slots.jsonl.gz", 43200
        )
        cls.old = json.loads((report.PUBLICATION / "diagnosis.json").read_bytes())

    def test_every_original_bucket_and_all_three_decisions_remain(self):
        self.assertEqual(len(self.rows), 21600)
        self.assertEqual(self.result["observer_decisions"], 64800)
        for sid in range(18):
            group = self.rows[sid * 1200 : (sid + 1) * 1200]
            self.assertEqual([x["slot"] for x in group], list(range(1200)))
            self.assertTrue(all(x["session"] == sid for x in group))
            self.assertTrue(all(set(x["policies"]) == set(report.r.POLICIES) for x in group))
        for half in self.result["half_counts"].values():
            for counts in half.values():
                self.assertEqual(sum(counts.values()), 10800)
        self.assertEqual(self.result["post_slots_per_policy"], 10800)

    def test_fixed_limits_and_source_freeze(self):
        self.assertEqual(self.result["frozen_capture_commit"], "2406c6e")
        self.assertEqual(
            self.result["timing_limits"],
            dict(
                interval_ns=50000000, maximum_lateness_ns=5000000, maximum_feature_age_ns=20000000
            ),
        )
        self.assertEqual(self.result["metadata_age_limit_ns"], 30000000000)
        self.assertFalse(self.result["previous_trial_pooled"])
        for name in (
            "production_policy_selected",
            "orders_enabled",
            "financial_holdout_used",
            "statistical_inference_performed",
            "host_qualified",
            "clocks_qualified",
        ):
            self.assertFalse(self.result[name])
        self.assertEqual(self.result["thresholds_swept"], 0)
        self.assertEqual(self.result["account_actions"], 0)

    def test_retrospective_accounting_and_concentration_reconcile(self):
        self.assertEqual(len(self.old_rows), 43200)
        for x in self.old_rows:
            self.assertEqual(sum(x["op_parts"].values()), x["start_late_ns"])
            self.assertEqual(x["start_late_ns"] + x["service_ns"], x["finish_late_ns"])
            self.assertTrue(all(v >= 0 for v in x["op_parts"].values()))
        b = self.old["batches"][0]
        for p, count in (("frozen", 40), ("recalibrated", 44)):
            self.assertEqual(b["policies"][p]["start_over_deadline"], count)
            self.assertEqual(b["policies"][p]["service_only_over_deadline"], 0)
            self.assertEqual(b["policies"][p]["near_activation"], 0)
        self.assertEqual(
            [b[k] for k in ("both_missed", "frozen_only", "recalibrated_only")], [22, 18, 22]
        )
        self.assertEqual(
            [
                s["post_misses"]["recalibrated"] - s["post_misses"]["frozen"]
                for s in self.old["sessions"][:6]
            ],
            [0, -5, 4, 0, -1, 6],
        )
        self.assertFalse(self.old["causal_attribution_established"])
        self.assertFalse(self.old["exposure_is_wall_cpu_time"])

    def test_feedback_is_once_only_future_only_and_miss_triggered(self):
        total = 0
        for s in self.result["sessions"]:
            for p in report.r.POLICIES:
                feedback = s["deadline_feedback"][p]
                if p != "guarded":
                    self.assertEqual(feedback, [])
                self.assertLessEqual(len(feedback), 1)
                for e in feedback:
                    total += 1
                    self.assertEqual(e["trigger_status"], "MISSED_SLOT")
                    self.assertLessEqual(e["observed_finished_ns"], e["started_ns"])
                    self.assertLessEqual(e["started_ns"], e["finished_ns"])
                    self.assertGreaterEqual(e["rollback_ns"], e["finished_ns"] + 250000000)
                    self.assertGreaterEqual(e["rollback_bucket"], e["next_slot"])
                    self.assertGreater(e["rollback_bucket"], e["trigger_slot"])
        self.assertEqual(total, 5)

    def test_noncommon_cutover_frame_is_retained_and_blocks_the_screen(self):
        self.assertEqual(self.result["completed_sessions"], 18)
        self.assertEqual(self.result["matched_computed_frames"], 10933)
        self.assertEqual(self.result["exact_feature_matches"], 10933)
        self.assertEqual(self.result["noncommon_computed_frames"], 1)
        s = self.result["sessions"][1]
        detail = s["noncommon_details"][0]
        self.assertEqual(detail["frame_id"], 321)
        for p, e in detail["policies"].items():
            if p == "frozen":
                self.assertFalse(e["computed"])
                self.assertEqual(e["receipt_status"], "DISCONNECTED_SKIP")
                self.assertGreaterEqual(e["processing_started_ns"], e["cutover"]["finished_ns"])
            else:
                self.assertTrue(e["computed"])
                self.assertLess(e["processing_started_ns"], e["cutover"]["scheduled_ns"])
                self.assertLessEqual(e["completed_ns"], e["cutover"]["started_ns"])
        self.assertEqual(self.result["policy_screen"], report.audit.screen(self.result["sessions"]))
        self.assertEqual(self.result["policy_screen"]["status"], "INCONCLUSIVE")
        self.assertFalse(self.result["policy_screen"]["passes"])
        self.assertTrue(all(not b["passes"] for b in self.result["policy_screen"]["batches"]))

    def test_live_assessments_match_causal_prefix_and_every_gap_stays(self):
        self.assertTrue(self.result["forecast_assessments_written_live"])
        for s in self.result["sessions"]:
            forecast = s["forecast"]
            for p in report.r.POLICIES:
                e = s["phase_controls"][p][0]
                self.assertEqual(
                    e["forecast_assessment"]["predicted_full_post_ready_difference"],
                    forecast.get("predicted_full_post_ready_difference"),
                )
            group = self.rows[s["session"] * 1200 : (s["session"] + 1) * 1200]
            for slot, x in enumerate(group):
                for p, e in x["policies"].items():
                    self.assertIsInstance(e["scheduled_ns"], int)
                    self.assertIn(
                        e["status"], self.result["half_counts"]["pre" if slot < 600 else "post"][p]
                    )
        self.assertTrue(any(x["policies"]["guarded"]["status"] != "READY" for x in self.rows))

    def test_plot_and_compressed_files_are_bound(self):
        raw = (report.PUBLICATION / "plot-data.json").read_bytes()
        self.assertIn(
            ("plot_data_sha256=" + sha256(raw).hexdigest()).encode(),
            (report.PUBLICATION / "figures/policy-comparison.svg").read_bytes(),
        )
        self.assertEqual(set(report.bindings()["artifacts_sha256"]), report.ARTIFACTS)
        for name in report.ARTIFACTS:
            self.assertEqual(
                sha256((report.PUBLICATION / name).read_bytes()).hexdigest(),
                report.bindings()["artifacts_sha256"][name],
            )

    def test_binding_or_source_changes_fail_before_replay(self):
        with patch.object(report, "BINDINGS_SHA256", "0" * 64):
            with self.assertRaises(ValueError):
                report.outputs(report.PUBLICATION)
        with patch.object(report.r.prediction.replication, "fingerprint", return_value={}):
            with self.assertRaises(ValueError):
                report.outputs(report.PUBLICATION)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                report.verify(Path(directory))


class ReplayMutationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = report.PUBLICATION / "source/session-03"
        a = report.audit
        p = cls.path
        cls.journal = report.r.read_rows(p / "guarded/worker.jsonl.gz")
        state, fit, env = [
            a.load(p / name)
            for name in ("status.json", "calibration.json", "metadata-envelope.json")
        ]
        renewals = {}
        import base64

        for row in report.r.read_rows(p / "metadata.jsonl.gz"):
            if row["used"]:
                e = row["event"]
                renewals[e["metadata_id"]] = dict(
                    metadata=report.r.l2.decode(base64.b64decode(e["payload_base64"])),
                    available_ns=e["available_ns"],
                )
        specs = a.controls_from_lifecycle(
            report.r.read_rows(p / "lifecycle.jsonl.gz"),
            a.handshake_check(report.r.read_rows(p / "handshakes.jsonl.gz")),
            fit["schedule"]["source_deadline_ns"],
        )
        cls.args = (
            p,
            "guarded",
            a.load(p / "metadata-response.json"),
            env,
            a.load(p / "connections.json"),
            fit["schedule"],
            report.r.read_rows(p / "raw.jsonl.gz"),
            report.r.read_rows(p / "dispatch.jsonl.gz"),
            renewals,
            a.load(p / "recalibration.json"),
            specs,
        )

    def test_missing_forged_or_noncausal_feedback_and_changed_decision_fail(self):
        original = report.r.read_rows
        for mutation in ("remove", "past", "future_observation", "decision", "assessment"):
            rows = deepcopy(self.journal)
            index = next(i for i, x in enumerate(rows) if x["kind"] == "deadline_feedback")
            if mutation == "remove":
                del rows[index]
            elif mutation == "past":
                rows[index]["event"]["rollback_bucket"] = 0
            elif mutation == "future_observation":
                rows[index]["event"]["started_ns"] = (
                    rows[index]["event"]["observed_finished_ns"] - 1
                )
            elif mutation == "decision":
                rows[index - 1]["event"]["status"] = "READY"
            else:
                phase = next(x for x in rows if x["kind"] == "recalibrated")
                phase["event"]["forecast_assessment"]["predicted_full_post_ready_difference"] = (
                    999999
                )

            def changed(path):
                return rows if path == self.path / "guarded/worker.jsonl.gz" else original(path)

            with (
                self.subTest(mutation=mutation),
                patch.object(report.r, "read_rows", side_effect=changed),
            ):
                with self.assertRaises(ValueError):
                    report.audit.worker(*self.args)


if __name__ == "__main__":
    unittest.main()

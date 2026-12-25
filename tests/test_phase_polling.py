"""Warm-up-only calibration cannot rewrite observations or deadlines."""

from copy import deepcopy
from pathlib import Path
import unittest

from research.marketdata import phase_polling as p, reserve_waiting as prior

MS = 1000000


class CalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = prior.PUBLICATION / "source/leg-00"
        cls.frames = prior.read_rows(root / "raw.jsonl")
        cls.meta = p.l2.decode((root / "metadata-response.json").read_bytes())
        cls.env = p.l2.decode((root / "metadata-envelope.json").read_bytes())
        cls.cutoff = cls.frames[21]["received_ns"]

    def test_original_limits_and_three_unchanged_immediate_paths(self):
        self.assertEqual(p.LIMITS, prior.LIMITS)
        self.assertEqual(p.PLAN["feature_headroom_ns"], 10 * MS)
        self.assertEqual(p.PLAN["fixed_shift_ns"], 25 * MS)
        self.assertEqual(len({tuple(order) for order in p.PLAN["launch_orders"]}), 6)
        for policy in p.POLICIES:
            for rank in range(3):
                self.assertEqual(sum(order[rank] == policy for order in p.PLAN["launch_orders"]), 2)

    def test_circular_phase_medoid_handles_wrap_and_declared_tie(self):
        self.assertEqual(p.phase_medoid([49 * MS, 0, MS]), 0)
        self.assertEqual(p.phase_medoid([6 * MS, 7 * MS, 8 * MS]), 7 * MS)
        self.assertEqual(p.phase_medoid([0, 25 * MS]), 0)
        for bad in [[], [True], [-1], [50 * MS]]:
            with self.assertRaises(ValueError):
                p.phase_medoid(bad)

    def test_only_last_sixteen_admitted_updates_before_cutoff_enter_phase(self):
        c = p.calibrate(self.frames, self.meta, self.env, self.cutoff)
        self.assertEqual(len(c["selected"]), 16)
        self.assertGreaterEqual(c["admitted_updates"], 16)
        self.assertTrue(all(row["received_ns"] < self.cutoff for row in c["selected"]))
        self.assertNotIn(self.frames[21]["frame_id"], [row["frame_id"] for row in c["selected"]])
        self.assertEqual(
            c["target_poll_phase_ns"], (c["receipt_phase_medoid_ns"] + 10 * MS) % (50 * MS)
        )

    def test_future_payloads_and_outcomes_cannot_change_calibration(self):
        original = p.calibrate(self.frames, self.meta, self.env, self.cutoff)
        prefix = [deepcopy(f) for f in self.frames if f["received_ns"] < self.cutoff]
        changed = prefix + [
            dict(
                frame_id=999,
                received_ns=self.cutoff,
                payload_base64="not even base64",
                future_outcome="READY",
            )
        ]
        self.assertEqual(p.calibrate(changed, self.meta, self.env, self.cutoff), original)

    def test_insufficient_warmup_fails_instead_of_inventing_phase(self):
        with self.assertRaises(ValueError):
            p.calibrate(self.frames[:3], self.meta, self.env, self.cutoff)

    def test_new_native_rejection_cannot_silently_supply_a_phase(self):
        frames = deepcopy(self.frames)
        frames[2]["payload_base64"] = "e30="
        with self.assertRaises(ValueError):
            p.calibrate(frames, self.meta, self.env, self.cutoff)

    def test_all_policies_keep_one_poll_per_shared_bucket_and_fixed_cadence(self):
        calibration = p.calibrate(self.frames, self.meta, self.env, self.cutoff)
        for leg in range(6):
            s = p.schedule(calibration, self.cutoff + MS, leg)
            w = s["window_start_ns"]
            self.assertEqual(w, self.cutoff + MS + 250 * MS + p.PLAN["leg_dither_ns"][leg])
            for policy in p.POLICIES:
                slots = [s["anchors_ns"][policy] + (i + 1) * 50 * MS for i in range(200)]
                self.assertEqual(len(slots), 200)
                self.assertTrue(
                    all(w + i * 50 * MS <= t < w + (i + 1) * 50 * MS for i, t in enumerate(slots))
                )
                self.assertEqual({b - a for a, b in zip(slots, slots[1:])}, {50 * MS})
                self.assertGreaterEqual(s["source_deadline_ns"], slots[-1] + 5 * MS)
            self.assertEqual(
                (s["anchors_ns"]["calibrated"] + 50 * MS) % (50 * MS),
                calibration["target_poll_phase_ns"],
            )
            self.assertEqual(s["offsets_ns"]["fixed_shift"], 25 * MS)

    def test_freeze_cannot_predate_training_cutoff(self):
        calibration = p.calibrate(self.frames, self.meta, self.env, self.cutoff)
        with self.assertRaises(ValueError):
            p.schedule(calibration, self.cutoff - 1, 0)

    def test_failed_preflight_retains_full_budgets(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "plan.json").write_bytes(p.native.encoded(p.PLAN))
            (root / "methods.json").write_bytes(p.native.encoded(p.methods()))
            for i in range(6):
                d = root / f"leg-{i:02d}"
                d.mkdir()
                (d / "preflight.json").write_bytes(
                    p.native.encoded(dict(status="FAILED", error_class="HTTPError"))
                )
            result = p.inspect(root)
            for policy in p.POLICIES:
                self.assertEqual(result["status_counts"][policy], dict(NOT_OBSERVED=1200))
            self.assertFalse(result["descriptive_coverage_screen"])
            self.assertFalse(result["identical_scheduled_timestamps"])


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from research.marketdata import phase_polling_report as report

        cls.report = report
        cls.result = report.verify(report.PUBLICATION)

    def setUp(self):
        import tempfile

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def copy_source(self):
        import shutil

        target = self.root / "source"
        shutil.copytree(self.report.PUBLICATION / "source", target)
        return target

    def save(self, path, rows):
        path.write_bytes(b"".join(p.native.encoded(row) + b"\n" for row in rows))

    def test_all_fresh_results_and_unfavorable_legs_retained(self):
        r = self.result
        self.assertEqual((r["declared_buckets"], r["observer_decisions"]), (1200, 3600))
        self.assertEqual(
            r["status_counts"],
            dict(
                unshifted=dict(MISSED_SLOT=7, READY=256, STALE_FEATURE=937),
                fixed_shift=dict(MISSED_SLOT=10, READY=190, STALE_FEATURE=1000),
                calibrated=dict(MISSED_SLOT=4, READY=543, STALE_FEATURE=653),
            ),
        )
        self.assertEqual(r["matched_computed_frames"], 717)
        self.assertEqual(r["exact_feature_matches"], 717)
        self.assertTrue(all(leg["outcome"] == "COMPLETED" for leg in r["legs"]))
        self.assertEqual(
            [
                leg["status_counts"]["calibrated"].get("READY", 0)
                - leg["status_counts"]["unshifted"].get("READY", 0)
                for leg in r["legs"]
            ],
            [99, -1, 93, 95, -1, 2],
        )
        self.assertTrue(r["descriptive_coverage_screen"])

    def test_each_calibration_uses_only_pre_cutoff_updates_before_any_evaluation(self):
        for leg in self.result["legs"]:
            c, t = leg["calibration"], leg["schedule"]
            self.assertGreaterEqual(c["admitted_updates"], 8)
            self.assertEqual(len(c["selected"]), 16)
            self.assertLessEqual(c["cutoff_ns"], t["frozen_at_ns"])
            self.assertGreaterEqual(t["window_start_ns"] - t["frozen_at_ns"], 250 * MS)
            self.assertTrue(all(row["received_ns"] < c["cutoff_ns"] for row in c["selected"]))
            for policy in p.POLICIES:
                first = t["anchors_ns"][policy] + 50 * MS
                self.assertGreater(first, t["frozen_at_ns"])

    def test_actual_calendars_share_buckets_but_not_timestamps(self):
        self.assertFalse(self.result["identical_scheduled_timestamps"])
        path = self.report.PUBLICATION / "bucket-comparisons.jsonl"
        rows = [p.l2.decode(line) for line in path.read_bytes().splitlines()]
        self.assertEqual(len(rows), 1200)
        for row in rows:
            times = [r["scheduled_ns"] for r in row["policies"].values()]
            self.assertGreaterEqual(len(set(times)), 2)
            self.assertFalse(row["identical_timestamps"])
            self.assertTrue(
                all(row["bucket_start_ns"] <= at < row["bucket_end_ns"] for at in times)
            )
            self.assertTrue(all(r["action"] == "NO_ORDER" for r in row["policies"].values()))

    def test_every_ready_and_deadline_miss_reapplies_original_gates(self):
        count = ready = missed = 0
        for leg in self.result["legs"]:
            root = self.report.PUBLICATION / "source" / f"leg-{leg['leg']:02d}"
            for policy in p.POLICIES:
                rows = p.read_rows(root / policy / "candidate.jsonl")
                for e in rows:
                    if e["kind"] != "decision":
                        continue
                    count += 1
                    self.assertEqual(e["action"], "NO_ORDER")
                    if e["status"] == "READY":
                        ready += 1
                        self.assertLess(e["candidate_completed_ns"], e["started_ns"])
                        self.assertLessEqual(e["finished_ns"] - e["scheduled_ns"], 5 * MS)
                        self.assertLessEqual(e["finished_ns"] - e["candidate_received_ns"], 20 * MS)
                    if e["finished_ns"] - e["scheduled_ns"] > 5 * MS:
                        missed += 1
                        self.assertEqual(e["status"], "MISSED_SLOT")
        self.assertEqual((count, ready, missed), (3600, 989, 21))

    def test_common_source_covers_every_policy_final_original_deadline(self):
        for leg in self.result["legs"]:
            root = self.report.PUBLICATION / "source" / f"leg-{leg['leg']:02d}"
            clocks = p.read_rows(root / "clock.jsonl")
            self.assertGreaterEqual(
                clocks[-1]["monotonic_ns"], leg["schedule"]["source_deadline_ns"]
            )
            for policy in p.POLICIES:
                self.assertGreaterEqual(
                    leg["schedule"]["source_deadline_ns"],
                    leg["schedule"]["anchors_ns"][policy] + 200 * 50 * MS + 5 * MS,
                )

    def test_evaluation_frame_cannot_be_added_to_calibration(self):
        root = self.copy_source()
        path = root / "leg-00/calibration.json"
        data = p.l2.decode(path.read_bytes())
        data["calibration"]["selected"][-1]["received_ns"] = data["schedule"]["window_start_ns"] + 1
        path.write_bytes(p.native.encoded(data))
        with self.assertRaises(ValueError):
            p.inspect(root)

    def test_frozen_phase_cannot_be_shifted_after_the_run(self):
        root = self.copy_source()
        path = root / "leg-00/calibration.json"
        data = p.l2.decode(path.read_bytes())
        data["schedule"]["offsets_ns"]["calibrated"] += MS
        path.write_bytes(p.native.encoded(data))
        with self.assertRaises(ValueError):
            p.inspect(root)

    def test_missed_slot_cannot_disappear_from_denominator(self):
        root = self.copy_source()
        path = root / "leg-03/unshifted/candidate.jsonl"
        rows = p.read_rows(path)
        rows.pop(
            next(
                i
                for i, row in enumerate(rows)
                if row["kind"] == "decision" and row["status"] == "MISSED_SLOT"
            )
        )
        self.save(path, rows)
        with self.assertRaises(ValueError):
            p.inspect(root)

    def test_early_feature_availability_cannot_be_forged(self):
        root = self.copy_source()
        path = root / "leg-00/calibrated/candidate.jsonl"
        rows = p.read_rows(path)
        row = next(row for row in rows if row["kind"] == "decision" and row["status"] == "READY")
        row["candidate_completed_ns"] = row["started_ns"]
        self.save(path, rows)
        with self.assertRaises(ValueError):
            p.inspect(root)

    def test_source_dispatch_cannot_precede_receipt_or_calibration(self):
        root = self.copy_source()
        path = root / "leg-00/dispatch.jsonl"
        rows = p.read_rows(path)
        rows[0]["dispatch_started_ns"]["unshifted"] = 1
        self.save(path, rows)
        with self.assertRaises(ValueError):
            p.inspect(root)

    def test_plan_and_runtime_bindings_cannot_be_retuned(self):
        root = self.copy_source()
        for name in ["plan.json", "methods.json"]:
            path = root / name
            before = path.read_bytes()
            data = p.l2.decode(before)
            data["changed_after_run"] = True
            path.write_bytes(p.native.encoded(data))
            with self.assertRaises(ValueError):
                p.inspect(root)
            path.write_bytes(before)

    def test_reindexing_claims_does_not_bypass_recomputation(self):
        import shutil
        from hashlib import sha256

        root = self.root / "report"
        shutil.copytree(self.report.PUBLICATION, root)
        path = root / "result.json"
        data = p.l2.decode(path.read_bytes())
        data["production_policy_selected"] = True
        path.write_bytes(p.native.encoded(data))
        checks = p.l2.decode((root / "checksums.json").read_bytes())
        checks["result.json"] = sha256(path.read_bytes()).hexdigest()
        (root / "checksums.json").write_bytes(p.native.encoded(checks))
        with self.assertRaises(ValueError):
            self.report.verify(root)

    def test_calendar_record_cannot_be_reindexed_to_hide_a_miss(self):
        import shutil
        from hashlib import sha256

        root = self.root / "report"
        shutil.copytree(self.report.PUBLICATION, root)
        path = root / "calendar.jsonl"
        rows = [p.l2.decode(line) for line in path.read_bytes().splitlines()]
        row = next(row for row in rows if row["status"] == "MISSED_SLOT")
        row["status"] = "READY"
        self.save(path, rows)
        checks = p.l2.decode((root / "checksums.json").read_bytes())
        checks["calendar.jsonl"] = sha256(path.read_bytes()).hexdigest()
        (root / "checksums.json").write_bytes(p.native.encoded(checks))
        with self.assertRaises(ValueError):
            self.report.verify(root)

    def test_failed_calibration_keeps_every_declared_bucket(self):
        root = self.root / "source"
        root.mkdir()
        (root / "plan.json").write_bytes(p.native.encoded(p.PLAN))
        (root / "methods.json").write_bytes(p.native.encoded(p.methods()))
        for i in range(6):
            d = root / f"leg-{i:02d}"
            d.mkdir()
            (d / "preflight.json").write_bytes(
                p.native.encoded(dict(status="OK", error_class=None))
            )
            (d / "status.json").write_bytes(
                p.native.encoded(
                    dict(
                        outcome="RETAINED_FAILURE",
                        failure_class="ValueError",
                        launch_order=p.PLAN["launch_orders"][i],
                        configured=False,
                        raw_frames=0,
                    )
                )
            )
            (d / "raw.jsonl").write_bytes(b"")
            (d / "dispatch.jsonl").write_bytes(b"")
        result = p.inspect(root)
        self.assertTrue(
            all(result["status_counts"][policy] == dict(NOT_OBSERVED=1200) for policy in p.POLICIES)
        )
        self.assertFalse(result["descriptive_coverage_screen"])

    def test_coverage_screen_does_not_qualify_host_or_economics(self):
        r = self.result
        self.assertEqual(
            r["timing_limits"],
            dict(
                slots=200,
                interval_ns=50 * MS,
                maximum_lateness_ns=5 * MS,
                maximum_feature_age_ns=20 * MS,
            ),
        )
        self.assertTrue(r["shared_input_stream"])
        self.assertTrue(r["immediate_worker_unchanged"])
        for key in [
            "clocks_qualified",
            "host_qualified",
            "statistical_inference_performed",
            "new_financial_holdout",
            "production_policy_selected",
            "deployment_authorized",
        ]:
            self.assertIs(r[key], False)
        self.assertEqual(r["account_actions"], 0)
        self.assertEqual(r["economic_outcomes_computed"], 0)

    def test_symlinks_and_existing_output_rejected(self):
        root = self.copy_source()
        (root / "unexpected").symlink_to(root / "plan.json")
        with self.assertRaises(ValueError):
            p.inspect(root)
        with self.assertRaises(ValueError):
            self.report.write(self.report.PUBLICATION)

    def test_failure_message_does_not_leak_paths(self):
        from contextlib import redirect_stdout
        from io import StringIO

        text = StringIO()
        with redirect_stdout(text):
            code = self.report.main(["verify", "--out", str(self.root / "private")])
        self.assertEqual(code, 2)
        self.assertNotIn(str(self.root), text.getvalue())
        self.assertIn("BLOCKED_PHASE_POLLING_REPORT", text.getvalue())


if __name__ == "__main__":
    unittest.main()

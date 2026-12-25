"""Longer capture extends budgets, never quote/metadata age or deadline gates."""

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.marketdata import phase_stability as s, phase_stability_audit as a

MS = 1000000


class MechanicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = s.short.PUBLICATION / "source/leg-00"
        cls.meta = s.l2.decode((root / "metadata-response.json").read_bytes())
        cls.env = s.l2.decode((root / "metadata-envelope.json").read_bytes())
        cls.frames = s.short.read_rows(root / "raw.jsonl")

    def seeded(self):
        import base64

        engine = s.Engine(self.meta, self.env)
        snapshot = next(
            f
            for f in self.frames
            if s.l2.decode(base64.b64decode(f["payload_base64"])).get("action") == "snapshot"
        )
        r = snapshot["received_ns"]
        engine.now = iter([r + 1, r + 2, r + 3]).__next__
        e = engine.wire(
            base64.b64decode(snapshot["payload_base64"]),
            received_ns=r,
            connection_id=self.env["clock_id"],
        )
        self.assertEqual(e["receipt"]["status"], "APPLIED")
        return engine, snapshot

    def test_gates_preserved_while_duration_extends(self):
        self.assertEqual(s.LIMITS, s.short.LIMITS)
        self.assertEqual(s.TOTAL_SLOTS, 1200)
        self.assertEqual(s.PLAN["evaluation_ns"], 60000 * MS)
        self.assertEqual(s.PLAN["metadata_age_limit_ns"], 30000 * MS)
        self.assertEqual(s.PLAN["metadata_refresh_interval_ns"], 20000 * MS)
        for key in [
            "warmup_ns",
            "feature_headroom_ns",
            "maximum_calibration_updates",
            "minimum_calibration_updates",
            "launch_orders",
            "leg_dither_ns",
        ]:
            self.assertEqual(s.PLAN[key], s.short.PLAN[key])

    def test_phase_and_anchors_identical_to_short_run_but_horizon_longer(self):
        cutoff = self.frames[21]["received_ns"]
        c = s.short.calibrate(self.frames, self.meta, self.env, cutoff)
        a = s.short.schedule(c, cutoff + 1, 3)
        b = s.schedule(c, cutoff + 1, 3)
        self.assertEqual(a["anchors_ns"], b["anchors_ns"])
        self.assertEqual(a["offsets_ns"], b["offsets_ns"])
        self.assertEqual(b["source_deadline_ns"] - a["source_deadline_ns"], 50000 * MS)

    def test_signed_phase_displacement_wraps_at_half_period(self):
        self.assertEqual(s.displacement(MS, 49 * MS), 2 * MS)
        self.assertEqual(s.displacement(49 * MS, MS), -2 * MS)
        self.assertEqual(s.displacement(25 * MS, 0), -25 * MS)

    def test_metadata_renewal_preserves_book_packet_and_quote_age(self):
        engine, frame = self.seeded()
        packet = engine.packet
        before = engine.decoder.view(cutoff_ns=frame["received_ns"] + 10, max_age_ns=2**63 - 1)
        available = self.env["available_ns"] + 20000 * MS
        engine.now = iter([available + 1, available + 2]).__next__
        event = engine.renew(self.meta, available, 1)
        self.assertIs(engine.packet, packet)
        self.assertEqual(engine.packet["received_ns"], frame["received_ns"])
        self.assertEqual(engine.packet["completed_ns"], frame["received_ns"] + 3)
        after = engine.decoder.view(cutoff_ns=available + 3, max_age_ns=2**63 - 1)
        self.assertEqual(before, after)
        self.assertEqual(event["after"]["max_age_ns"], 30000 * MS)
        self.assertEqual(event["after"]["available_ns"], available)
        engine.now = iter([available + 10, available + 11]).__next__
        self.assertEqual(engine.decision(0, available + 9)["status"], "STALE_FEATURE")

    def test_expired_metadata_is_rejected_without_renewal(self):
        import base64

        engine, frame = self.seeded()
        following = next(f for f in self.frames if f["frame_id"] == frame["frame_id"] + 1)
        received = self.env["available_ns"] + 30000 * MS + 1
        engine.now = iter([received + 1, received + 2, received + 3]).__next__
        event = engine.wire(
            base64.b64decode(following["payload_base64"]),
            received_ns=received,
            connection_id=self.env["clock_id"],
        )
        self.assertEqual(event["receipt"]["reason"], "STALE_METADATA")
        self.assertIsNone(engine.packet)

    def test_real_renewal_admits_later_delta_without_snapshot_reset(self):
        import base64

        engine, frame = self.seeded()
        available = self.env["available_ns"] + 20000 * MS
        engine.now = iter([available + 1, available + 2]).__next__
        engine.renew(self.meta, available, 1)
        following = next(f for f in self.frames if f["frame_id"] == frame["frame_id"] + 1)
        received = self.env["available_ns"] + 31000 * MS
        engine.now = iter([received + 1, received + 2, received + 3]).__next__
        event = engine.wire(
            base64.b64decode(following["payload_base64"]),
            received_ns=received,
            connection_id=self.env["clock_id"],
        )
        self.assertEqual(event["receipt"]["status"], "APPLIED")
        self.assertEqual(engine.frame_count, 2)
        self.assertEqual(engine.decoder.metadata_summary()["max_age_ns"], 30000 * MS)

    def test_changed_terms_fail_closed_and_invalidate_old_cache(self):
        engine, _ = self.seeded()
        changed = deepcopy(self.meta)
        changed["data"][0]["ctVal"] = "0.02"
        available = self.env["available_ns"] + 20000 * MS
        engine.now = iter([available + 1, available + 2]).__next__
        with self.assertRaises(ValueError):
            engine.renew(changed, available, 1)
        self.assertIsNone(engine.packet)
        self.assertIsNone(engine.decoder.view(cutoff_ns=available + 3, max_age_ns=2**63 - 1))

    def test_future_metadata_cannot_be_applied_early(self):
        engine, _ = self.seeded()
        available = self.env["available_ns"] + 20000 * MS
        engine.now = iter([available - 1, available + 2]).__next__
        with self.assertRaises(ValueError):
            engine.renew(self.meta, available, 1)
        self.assertIsNone(engine.packet)

    def test_segment_index_wrap_does_not_reset_engine_or_phase(self):
        engine, frame = self.seeded()
        packet = engine.packet
        now = frame["received_ns"] + 1000 * MS
        for slot in [199, 0, 1]:
            engine.now = iter([now, now + 1]).__next__
            event = engine.decision(slot, now - 1)
            self.assertEqual(event["candidate_event_id"], packet["event_id"])
            self.assertIs(engine.packet, packet)
            self.assertEqual(engine.frame_count, 1)
            now += 50 * MS

    def test_gzip_roundtrip_and_truncation_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl.gz"
            journal = s.Journal(path)
            journal.write(dict(event=1))
            journal.write(dict(event=2))
            journal.close()
            self.assertEqual(s.read_rows(path), [dict(event=1), dict(event=2)])
            path.write_bytes(path.read_bytes()[:-5])
            with self.assertRaises((EOFError, OSError, ValueError)):
                s.read_rows(path)

    def test_gzip_expanded_budget_is_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl.gz"
            journal = s.Journal(path)
            journal.write(dict(payload="x" * 1000))
            journal.close()
            with patch.object(s, "MAX_EXPANDED_BYTES", 100):
                with self.assertRaises(ValueError):
                    s.read_rows(path)

    def test_drift_diagnosis_never_changes_the_frozen_calibration(self):
        calibration = dict(receipt_phase_medoid_ns=0)
        before = deepcopy(calibration)
        frames = [
            dict(frame_id=1, received_ns=MS),
            dict(frame_id=2, received_ns=10000 * MS + 15 * MS),
        ]
        processed = {i: dict(receipt=dict(status="APPLIED")) for i in [1, 2]}
        rows = s.phase_diagnostics(frames, processed, 0, calibration)
        self.assertEqual(rows[0]["medoid_shift_ns"], MS)
        self.assertEqual(rows[1]["medoid_shift_ns"], 15 * MS)
        self.assertTrue(rows[1]["medoid_exceeds_headroom"])
        self.assertIsNone(rows[2]["medoid_shift_ns"])
        self.assertEqual(calibration, before)


class ControlTests(unittest.TestCase):
    setUpClass = classmethod(MechanicsTests.setUpClass.__func__)
    seeded = MechanicsTests.seeded

    def test_metadata_loop_retains_failure_and_does_not_retry(self):
        from queue import Queue
        from unittest.mock import Mock

        stop = Mock()
        stop.wait.return_value = False
        results = Queue()
        with (
            patch.object(
                s.time, "monotonic_ns", side_effect=[20000 * MS, 40000 * MS, 40000 * MS + 5]
            ),
            patch.object(
                s,
                "fetch_metadata",
                side_effect=[
                    dict(status="OK", available_ns=20000 * MS + 1),
                    OSError("private detail"),
                ],
            ),
        ):
            s.metadata_loop(0, stop, results)
        first, second = results.get_nowait(), results.get_nowait()
        self.assertEqual((first["metadata_id"], first["scheduled_ns"]), (1, 20000 * MS))
        self.assertEqual((second["metadata_id"], second["scheduled_ns"]), (2, 40000 * MS))
        self.assertEqual(second["status"], "FAILED")
        self.assertEqual(second["error_class"], "OSError")
        self.assertNotIn("private detail", str(second))
        self.assertTrue(results.empty())

    def test_cancelled_metadata_loop_performs_no_request(self):
        from queue import Queue
        from unittest.mock import Mock

        stop = Mock()
        stop.wait.return_value = True
        results = Queue()
        with patch.object(s, "fetch_metadata") as fetch:
            s.metadata_loop(0, stop, results)
        fetch.assert_not_called()
        self.assertTrue(results.empty())

    def test_metadata_renewal_regression_fails_closed(self):
        engine, _ = self.seeded()
        first = self.env["available_ns"] + 20000 * MS
        engine.now = iter([first + 1, first + 2]).__next__
        engine.renew(self.meta, first, 1)
        engine.now = iter([first + 10, first + 11]).__next__
        with self.assertRaises(ValueError):
            engine.renew(self.meta, first - 1, 2)
        self.assertIsNone(engine.packet)

    def test_metadata_expiry_remains_exact_at_thirty_seconds_after_renewal(self):
        import base64

        for extra, expected in [(0, "APPLIED"), (1, "REJECTED")]:
            engine, frame = self.seeded()
            a = self.env["available_ns"] + 20000 * MS
            engine.now = iter([a + 1, a + 2]).__next__
            engine.renew(self.meta, a, 1)
            following = next(f for f in self.frames if f["frame_id"] == frame["frame_id"] + 1)
            received = a + 30000 * MS + extra
            engine.now = iter([received + 1, received + 2, received + 3]).__next__
            e = engine.wire(
                base64.b64decode(following["payload_base64"]),
                received_ns=received,
                connection_id=self.env["clock_id"],
            )
            self.assertEqual(e["receipt"]["status"], expected)


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from research.marketdata import phase_stability_report as report

        cls.report = report
        cls.result = report.verify(report.PUBLICATION)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def copy_source(self):
        import shutil

        target = self.root / "source"
        shutil.copytree(self.report.PUBLICATION / "source", target)
        return target

    def save(self, path, rows):
        path.unlink()
        journal = s.Journal(path)
        for row in rows:
            journal.write(row)
        journal.close()

    def test_full_long_run_budgets_and_all_time_slices_remain(self):
        result = self.result
        self.assertEqual((result["declared_buckets"], result["observer_decisions"]), (7200, 21600))
        self.assertEqual(len(result["legs"]), 6)
        self.assertEqual(len(result["segments"]), 6)
        self.assertEqual(result["matched_computed_frames"], result["exact_feature_matches"])
        self.assertGreater(result["matched_computed_frames"], 3000)
        self.assertTrue(all(leg["outcome"] == "COMPLETED" for leg in result["legs"]))
        for policy in s.POLICIES:
            self.assertEqual(sum(result["status_counts"][policy].values()), 7200)
            for segment in result["segments"]:
                self.assertEqual(sum(segment[policy].values()), 1200)
            self.assertEqual(
                result["first_last_ready_change"][policy],
                result["segments"][-1][policy].get("READY", 0)
                - result["segments"][0][policy].get("READY", 0),
            )

    def test_every_ready_and_missed_event_keeps_original_finish_and_age_gates(self):
        count = 0
        for leg in self.result["legs"]:
            root = self.report.PUBLICATION / "source" / f"leg-{leg['leg']:02d}"
            for policy in s.POLICIES:
                decisions = [
                    row
                    for row in s.read_rows(root / policy / "worker.jsonl.gz")
                    if row["kind"] == "decision"
                ]
                self.assertEqual(len(decisions), 1200)
                for row in decisions:
                    e = row["event"]
                    count += 1
                    self.assertEqual(e["action"], "NO_ORDER")
                    self.assertEqual(e["slot"], row["global_slot"] % 200)
                    self.assertEqual(row["segment"], row["global_slot"] // 200)
                    if e["status"] == "READY":
                        self.assertLess(e["candidate_completed_ns"], e["started_ns"])
                        self.assertLessEqual(e["finished_ns"] - e["scheduled_ns"], 5 * MS)
                        self.assertLessEqual(e["finished_ns"] - e["candidate_received_ns"], 20 * MS)
                    if e["finished_ns"] - e["scheduled_ns"] > 5 * MS:
                        self.assertEqual(e["status"], "MISSED_SLOT")
        self.assertEqual(count, 21600)

    def test_metadata_renews_only_itself_and_preserves_thirty_second_bound(self):
        renewals = 0
        for leg in self.result["legs"]:
            root = self.report.PUBLICATION / "source" / f"leg-{leg['leg']:02d}"
            env = s.l2.decode((root / "metadata-envelope.json").read_bytes())
            for policy in s.POLICIES:
                metadata_available = env["available_ns"]
                packet = None
                for row in s.read_rows(root / policy / "worker.jsonl.gz"):
                    if row["kind"] == "processed":
                        e = row["event"]
                        self.assertLessEqual(e["received_ns"] - metadata_available, 30000 * MS)
                        self.assertGreaterEqual(e["received_ns"], metadata_available)
                        if e["feature_packet"] is not None:
                            packet = e["feature_packet"]
                    elif row["kind"] == "renewed":
                        renewals += 1
                        e = row["event"]
                        self.assertEqual(e["before"]["max_age_ns"], 30000 * MS)
                        self.assertEqual(e["after"]["max_age_ns"], 30000 * MS)
                        self.assertEqual(s.terms(e["before"]), s.terms(e["after"]))
                        self.assertLessEqual(e["available_ns"], e["processing_started_ns"])
                        self.assertEqual(e["cached_event_id"], packet["event_id"])
                        self.assertEqual(e["cached_received_ns"], packet["received_ns"])
                        metadata_available = e["available_ns"]
        self.assertGreaterEqual(renewals, 36)
        self.assertEqual(renewals, self.result["metadata_used"] * 3)

    def test_phase_stays_fixed_across_all_segments(self):
        for leg in self.result["legs"]:
            root = self.report.PUBLICATION / "source" / f"leg-{leg['leg']:02d}"
            calibration = leg["calibration"]
            self.assertTrue(
                all(
                    r["received_ns"] < calibration["cutoff_ns"] <= leg["schedule"]["frozen_at_ns"]
                    for r in calibration["selected"]
                )
            )
            for policy in s.POLICIES:
                events = [
                    row
                    for row in s.read_rows(root / policy / "worker.jsonl.gz")
                    if row["kind"] == "decision"
                ]
                self.assertEqual([e["global_slot"] for e in events], list(range(1200)))
                origins = {
                    row["event"]["scheduled_ns"] - (row["global_slot"] + 1) * 50 * MS
                    for row in events
                }
                self.assertEqual(origins, {leg["schedule"]["anchors_ns"][policy]})
                self.assertEqual(
                    events[-1]["event"]["scheduled_ns"] - events[0]["event"]["scheduled_ns"],
                    59950 * MS,
                )
        self.assertEqual(self.result["phase_recalibrations_during_evaluation"], 0)

    def test_segment_drift_is_a_diagnostic_and_preserves_every_segment(self):
        self.assertEqual(self.result["observed_drift_segments"], 36)
        path = self.report.PUBLICATION / "phase-drift.jsonl"
        rows = [s.l2.decode(line) for line in path.read_bytes().splitlines()]
        self.assertEqual(len(rows), 36)
        self.assertEqual(
            self.result["segments_exceeding_headroom"],
            sum(r["medoid_exceeds_headroom"] is True for r in rows),
        )
        self.assertTrue(all(-25 * MS <= r["medoid_shift_ns"] < 25 * MS for r in rows))
        self.assertEqual(
            self.result["maximum_absolute_medoid_shift_ns"],
            max(abs(r["medoid_shift_ns"]) for r in rows),
        )

    def test_source_observation_covers_all_final_deadlines(self):
        for leg in self.result["legs"]:
            root = self.report.PUBLICATION / "source" / f"leg-{leg['leg']:02d}"
            clocks = s.short.read_rows(root / "clock.jsonl")
            self.assertGreaterEqual(
                clocks[-1]["monotonic_ns"], leg["schedule"]["source_deadline_ns"]
            )
            for policy in s.POLICIES:
                last = leg["schedule"]["anchors_ns"][policy] + 1200 * 50 * MS
                self.assertGreaterEqual(leg["schedule"]["source_deadline_ns"], last + 5 * MS)

    def test_altered_metadata_application_is_recomputed(self):
        root = self.copy_source()
        path = root / "leg-00/calibrated/worker.jsonl.gz"
        rows = s.read_rows(path)
        row = next(row for row in rows if row["kind"] == "renewed")
        row["event"]["cached_received_ns"] = row["event"]["available_ns"]
        self.save(path, rows)
        with self.assertRaises(ValueError):
            a.inspect(root)

    def test_segment_boundary_cannot_hide_an_omitted_slot(self):
        root = self.copy_source()
        path = root / "leg-00/unshifted/worker.jsonl.gz"
        rows = s.read_rows(path)
        rows.pop(
            next(
                i for i, r in enumerate(rows) if r["kind"] == "decision" and r["global_slot"] == 200
            )
        )
        self.save(path, rows)
        with self.assertRaises(ValueError):
            a.inspect(root)

    def test_post_evaluation_rephasing_is_rejected(self):
        root = self.copy_source()
        path = root / "leg-00/calibration.json"
        data = s.l2.decode(path.read_bytes())
        data["schedule"]["anchors_ns"]["calibrated"] += MS
        path.write_bytes(s.native.encoded(data))
        with self.assertRaises(ValueError):
            a.inspect(root)

    def test_changed_plan_cannot_extend_metadata_ttl(self):
        root = self.copy_source()
        path = root / "plan.json"
        data = s.l2.decode(path.read_bytes())
        data["metadata_age_limit_ns"] *= 2
        path.write_bytes(s.native.encoded(data))
        with self.assertRaises(ValueError):
            a.inspect(root)

    def test_reindexed_claims_still_require_full_recomputation(self):
        import shutil
        from hashlib import sha256

        root = self.root / "publication"
        shutil.copytree(self.report.PUBLICATION, root)
        path = root / "result.json"
        data = s.l2.decode(path.read_bytes())
        data["production_policy_selected"] = True
        path.write_bytes(s.native.encoded(data))
        checks = s.l2.decode((root / "checksums.json").read_bytes())
        checks["result.json"] = sha256(path.read_bytes()).hexdigest()
        (root / "checksums.json").write_bytes(s.native.encoded(checks))
        with self.assertRaises(ValueError):
            self.report.verify(root)

    def test_missing_source_journal_cannot_be_reindexed(self):
        root = self.copy_source()
        (root / "leg-00/metadata.jsonl.gz").unlink()
        with self.assertRaises((OSError, ValueError)):
            a.inspect(root)

    def test_failed_preflight_keeps_all_long_budgets(self):
        root = self.root / "source"
        root.mkdir()
        (root / "plan.json").write_bytes(s.native.encoded(s.PLAN))
        (root / "methods.json").write_bytes(s.native.encoded(s.methods()))
        for i in range(6):
            d = root / f"leg-{i:02d}"
            d.mkdir()
            (d / "preflight.json").write_bytes(
                s.native.encoded(dict(status="FAILED", error_class="HTTPError"))
            )
        result = a.inspect(root)
        self.assertEqual(result["observer_decisions"], 21600)
        for policy in s.POLICIES:
            self.assertEqual(result["status_counts"][policy], dict(NOT_OBSERVED=7200))
        self.assertFalse(result["descriptive_persistence_screen"])

    def test_no_promotions_or_time_limit_relaxation(self):
        r = self.result
        self.assertEqual(
            r["timing_limits"],
            dict(interval_ns=50 * MS, maximum_lateness_ns=5 * MS, maximum_feature_age_ns=20 * MS),
        )
        self.assertEqual(r["metadata_age_limit_ns"], 30000 * MS)
        self.assertFalse(r["identical_scheduled_timestamps"])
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

    def test_symlink_and_existing_output_rejected(self):
        root = self.copy_source()
        (root / "unexpected").symlink_to(root / "plan.json")
        with self.assertRaises(ValueError):
            a.inspect(root)
        with self.assertRaises(ValueError):
            self.report.write(self.report.PUBLICATION)

    def test_cli_error_keeps_private_path_out_of_output(self):
        from contextlib import redirect_stdout
        from io import StringIO

        text = StringIO()
        with redirect_stdout(text):
            code = self.report.main(["verify", "--out", str(self.root / "private")])
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED_PHASE_STABILITY_REPORT", text.getvalue())
        self.assertNotIn(str(self.root), text.getvalue())


class ClockAuditTests(unittest.TestCase):
    def rows(self):
        return [
            dict(phase=phase, monotonic_ns=stamp, ntp=dict(available=False))
            for phase, stamp in zip(
                ["before_session", "periodic", "periodic", "after_session"], [100, 200, 300, 400]
            )
        ]

    def test_all_periodic_samples_are_validated_and_counted(self):
        result = a.verify_clock_rows(self.rows(), 150, 350, True)
        self.assertEqual(result, dict(samples=4, periodic_samples=2, ntp_available_samples=0))

    def test_malformed_periodic_or_incomplete_end_is_rejected(self):
        for kind in ["regression", "phase", "noninteger", "early_end"]:
            rows = self.rows()
            if kind == "regression":
                rows[2]["monotonic_ns"] = 199
            elif kind == "phase":
                rows[1]["phase"] = "unrecognized"
            elif kind == "noninteger":
                rows[1]["monotonic_ns"] = True
            else:
                rows[-1]["monotonic_ns"] = 349
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                a.verify_clock_rows(rows, 150, 350, True)

    def test_offline_correction_changes_only_clock_specific_validation(self):
        import ast
        import inspect
        import textwrap

        def normalized(function):
            node = ast.parse(textwrap.dedent(inspect.getsource(function))).body[0]
            kept = []
            for statement in node.body:
                if isinstance(statement, ast.Return):
                    for keyword in statement.value.keywords:
                        if keyword.arg == "clock_diagnostics":
                            keyword.value = ast.Constant(value=None)
                    kept.append(statement)
                elif not any(
                    isinstance(n, ast.Name) and n.id in {"clocks", "clock_diagnostics"}
                    for n in ast.walk(statement)
                ):
                    kept.append(statement)
            node.body = kept
            return ast.dump(node, include_attributes=False)

        self.assertEqual(normalized(s.inspect_leg), normalized(a.inspect_leg))
        self.assertEqual(
            ast.dump(ast.parse(inspect.getsource(s.inspect)), include_attributes=False),
            ast.dump(ast.parse(inspect.getsource(a.inspect)), include_attributes=False),
        )


if __name__ == "__main__":
    unittest.main()

"""Retired sessions cannot leak a READY feature across a planned reconnect."""

from copy import deepcopy
from pathlib import Path
import json
import unittest
from unittest.mock import patch

from research.marketdata import phase_reconnect as r

MS = 1000000


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import base64

        root = r.short.PUBLICATION / "source/leg-00"
        cls.meta = r.l2.decode((root / "metadata-response.json").read_bytes())
        cls.env = r.l2.decode((root / "metadata-envelope.json").read_bytes())
        cls.frames = r.short.read_rows(root / "raw.jsonl")
        cls.snapshot = next(
            f
            for f in cls.frames
            if r.l2.decode(base64.b64decode(f["payload_base64"])).get("action") == "snapshot"
        )
        cls.connections = dict(initial=cls.env["clock_id"], reconnected="synthetic-new-connection")
        cls.cutover_ns = cls.snapshot["received_ns"] + 5000 * MS

    def seeded(self):
        import base64

        e = r.Engine(self.meta, self.env, self.connections, self.cutover_ns)
        received = self.snapshot["received_ns"]
        e.now = iter([received + 1, received + 2, received + 3]).__next__
        event = e.wire(
            base64.b64decode(self.snapshot["payload_base64"]),
            received_ns=received,
            connection_id=self.connections["initial"],
        )
        self.assertEqual(event["receipt"]["status"], "APPLIED")
        return e

    def cut(self, e):
        e.now = iter([self.cutover_ns, self.cutover_ns + 1]).__next__
        return e.cutover()

    def test_original_limits_phase_formula_and_fixed_interruption(self):
        self.assertEqual(r.LIMITS, r.base.LIMITS)
        self.assertEqual(r.TOTAL_SLOTS, 1200)
        self.assertEqual(r.PLAN["reconnect_offset_ns"], 30000 * MS)
        for key in [
            "warmup_ns",
            "feature_headroom_ns",
            "launch_orders",
            "leg_dither_ns",
            "metadata_age_limit_ns",
        ]:
            self.assertEqual(r.PLAN[key], r.base.PLAN[key])

    def test_cutover_clears_book_and_cache_without_resetting_wire_clock(self):
        e = self.seeded()
        old = e.packet
        event = self.cut(e)
        self.assertEqual(event["invalidated_event_id"], old["event_id"])
        self.assertIsNone(e.packet)
        self.assertIsNone(e.decoder.view(cutoff_ns=self.cutover_ns + 2, max_age_ns=2**63 - 1))
        self.assertEqual(e.frame_count, 1)
        self.assertEqual(e.active_connection, self.connections["reconnected"])
        e.now = iter([self.cutover_ns + 3, self.cutover_ns + 4]).__next__
        self.assertEqual(e.decision(0, self.cutover_ns)["status"], "NO_VALID_FEATURE")

    def test_retired_queued_frames_are_logged_without_recovering_old_book(self):
        import base64

        e = self.seeded()
        self.cut(e)
        received = self.snapshot["received_ns"] + 100 * MS
        e.now = iter([self.cutover_ns + 2, self.cutover_ns + 3, self.cutover_ns + 4]).__next__
        event = e.wire(
            base64.b64decode(self.snapshot["payload_base64"]),
            received_ns=received,
            connection_id=self.connections["initial"],
        )
        self.assertEqual(event["receipt"]["status"], "DISCONNECTED_SKIP")
        self.assertEqual(event["receipt"]["event_id"], "wire-2")
        self.assertIsNone(event["feature_packet"])
        self.assertIsNone(e.packet)

    def test_new_snapshot_is_required_before_post_cutover_ready(self):
        import base64

        e = self.seeded()
        self.cut(e)
        ack = dict(event="subscribe", arg=dict(channel="books", instId="BTC-USDT-SWAP"))
        received = self.cutover_ns + MS
        e.now = iter([received + 1, received + 2, received + 3]).__next__
        e.wire(
            r.native.encoded(ack),
            received_ns=received,
            connection_id=self.connections["reconnected"],
        )
        self.assertIsNone(e.packet)
        received += MS
        e.now = iter([received + 1, received + 2, received + 3]).__next__
        e.wire(
            base64.b64decode(self.snapshot["payload_base64"]),
            received_ns=received,
            connection_id=self.connections["reconnected"],
        )
        self.assertEqual(e.packet["connection_id"], self.connections["reconnected"])
        e.now = iter([received + 4, received + 5]).__next__
        self.assertEqual(e.decision(0, received + 4)["status"], "READY")

    def test_old_frame_cannot_overwrite_a_new_connections_packet(self):
        import base64

        e = self.seeded()
        self.cut(e)
        received = self.cutover_ns + MS
        e.now = iter([received + 1, received + 2, received + 3]).__next__
        e.wire(
            base64.b64decode(self.snapshot["payload_base64"]),
            received_ns=received,
            connection_id=self.connections["reconnected"],
        )
        new = e.packet
        e.now = iter([received + 10, received + 11, received + 12]).__next__
        dropped = e.wire(
            base64.b64decode(self.snapshot["payload_base64"]),
            received_ns=received + 9,
            connection_id=self.connections["initial"],
        )
        self.assertEqual(dropped["receipt"]["status"], "DISCONNECTED_SKIP")
        self.assertIs(e.packet, new)
        self.assertEqual(e.frame_count, 3)

    def test_new_connection_before_cutover_is_rejected(self):
        import base64

        e = self.seeded()
        with self.assertRaises(ValueError):
            e.wire(
                base64.b64decode(self.snapshot["payload_base64"]),
                received_ns=self.cutover_ns - 1,
                connection_id=self.connections["reconnected"],
            )

    def test_cutover_cannot_be_early_or_repeated(self):
        e = self.seeded()
        e.now = iter([self.cutover_ns - 1]).__next__
        with self.assertRaises(ValueError):
            e.cutover()
        self.cut(e)
        e.now = iter([self.cutover_ns + 2]).__next__
        with self.assertRaises(ValueError):
            e.cutover()

    def test_metadata_renewal_during_gap_cannot_restore_quote(self):
        e = self.seeded()
        self.cut(e)
        a = self.cutover_ns + MS
        e.now = iter([a + 1, a + 2]).__next__
        e.renew(self.meta, a, 1)
        self.assertIsNone(e.packet)
        self.assertIsNone(e.decoder.view(cutoff_ns=a + 3, max_age_ns=2**63 - 1))
        self.assertEqual(e.decoder.metadata_summary()["max_age_ns"], 30000 * MS)

    def test_old_cache_cannot_be_selected_by_a_post_cutover_attempt(self):
        e = self.seeded()
        e.now = iter([self.cutover_ns + 1, self.cutover_ns + 2]).__next__
        with self.assertRaises(ValueError):
            e.decision(0, self.cutover_ns)

    def test_prepare_preserves_measured_attempt_start_across_boundary_race(self):
        import base64

        e = self.seeded()

        class Journal:
            rows = []

            def write(self, row):
                self.rows.append(row)

        j = Journal()
        following = next(f for f in self.frames if f["frame_id"] == self.snapshot["frame_id"] + 1)
        with patch.object(
            r.time,
            "monotonic_ns",
            side_effect=[self.cutover_ns - 1, self.cutover_ns + 1, self.cutover_ns + 2],
        ):
            r.prepare(e, j)
            event = e.wire(
                base64.b64decode(following["payload_base64"]),
                received_ns=self.cutover_ns - 2,
                connection_id=self.connections["initial"],
            )
        self.assertEqual(event["processing_started_ns"], self.cutover_ns - 1)
        self.assertEqual(event["completed_ns"], self.cutover_ns + 2)
        self.assertFalse(e.cutover_done)
        with patch.object(
            r.time,
            "monotonic_ns",
            side_effect=[
                self.cutover_ns + 3,
                self.cutover_ns + 4,
                self.cutover_ns + 5,
                self.cutover_ns + 6,
                self.cutover_ns + 7,
            ],
        ):
            r.prepare(e, j)
            result = e.decision(0, self.cutover_ns)
        self.assertTrue(e.cutover_done)
        self.assertEqual(result["started_ns"], self.cutover_ns + 6)
        self.assertEqual(result["status"], "NO_VALID_FEATURE")
        self.assertEqual(len(j.rows), 1)

    def test_same_connection_identity_cannot_represent_a_reconnect(self):
        with self.assertRaises(ValueError):
            r.Engine(self.meta, self.env, dict(initial="same", reconnected="same"), self.cutover_ns)


def synthetic_session(root):
    """Known-truth synthetic clocks over retained wire examples; never evidence."""
    import base64
    import json

    EngineTests.setUpClass()
    meta = deepcopy(EngineTests.meta)
    epoch = 1000000000
    original_available = EngineTests.env["available_ns"]
    env = dict(clock_id="synthetic-phase-clock", available_ns=epoch)
    connections = dict(initial=env["clock_id"], reconnected="synthetic-phase-new")
    first = EngineTests.frames[0]["received_ns"] - original_available + epoch
    cutoff = first + r.PLAN["warmup_ns"]
    frames = []
    for source in EngineTests.frames:
        received = source["received_ns"] - original_available + epoch
        if received >= cutoff:
            break
        frames.append(
            dict(
                frame_id=len(frames) + 1,
                received_ns=received,
                payload_base64=source["payload_base64"],
                connection_id=connections["initial"],
            )
        )
    c = r.short.calibrate(frames, meta, env, cutoff)
    times = r.schedule(c, cutoff + MS, 0)
    cutover = times["window_start_ns"] + r.PLAN["reconnect_offset_ns"]
    ack = r.native.encoded(
        dict(event="subscribe", arg=dict(channel="books", instId=r.LIMITS["instrument"]))
    )
    for raw, received in [
        (ack, cutover + 6 * MS),
        (base64.b64decode(EngineTests.snapshot["payload_base64"]), cutover + 7 * MS),
    ]:
        frames.append(
            dict(
                frame_id=len(frames) + 1,
                received_ns=received,
                payload_base64=base64.b64encode(raw).decode(),
                connection_id=connections["reconnected"],
            )
        )
    root.mkdir()

    def save(path, value):
        path.write_bytes(r.native.encoded(value))

    def journal(path, rows):
        writer = r.Journal(path)
        for row in rows:
            writer.write(row)
        writer.close()

    body = r.native.encoded(meta)
    save(root / "metadata-response.json", meta)
    save(root / "metadata-envelope.json", env)
    save(
        root / "metadata-preflight.json",
        dict(
            request_started_ns=epoch - 2,
            response_received_ns=epoch - 1,
            available_ns=epoch,
            payload_base64=base64.b64encode(body).decode(),
            status="OK",
            error_class=None,
        ),
    )
    save(root / "preflight.json", dict(status="OK", error_class=None))
    save(root / "connections.json", connections)
    save(root / "calibration.json", dict(calibration=c, schedule=times))
    journal(root / "raw.jsonl.gz", frames)
    journal(
        root / "lifecycle.jsonl.gz",
        [
            dict(
                scheduled_ns=cutover,
                old_connection_id=connections["initial"],
                new_connection_id=connections["reconnected"],
                close_started_ns=cutover + MS,
                close_finished_ns=cutover + 2 * MS,
                connect_started_ns=cutover + 3 * MS,
                connected_ns=cutover + 4 * MS,
                subscription_sent_ns=cutover + 5 * MS,
                status="COMPLETED",
                error_class=None,
            )
        ],
    )
    metadata = []
    stream = [dict(kind="wire", sid=f["frame_id"], at=f["received_ns"], frame=f) for f in frames]
    for i in range(1, 4):
        due = epoch + i * 20000 * MS
        m = dict(
            metadata_id=i,
            scheduled_ns=due,
            request_started_ns=due,
            response_received_ns=due + 1,
            available_ns=due + 2,
            payload_base64=base64.b64encode(body).decode(),
            status="OK",
            error_class=None,
        )
        metadata.append(dict(used=True, event=m))
        stream.append(dict(kind="metadata", sid=i, at=m["available_ns"], metadata=m))
    stream.sort(key=lambda e: e["at"])
    dispatch = []
    for i, e in enumerate(stream, 1):
        order = r.PLAN["launch_orders"][(i - 1) % 6]
        at = max(e["at"], times["frozen_at_ns"]) + (i + 1) * 100
        dispatch.append(
            dict(
                dispatch_id=i,
                event_type=e["kind"],
                source_id=e["sid"],
                dispatch_order=order,
                dispatch_started_ns={p: at + order.index(p) for p in r.POLICIES},
                accepted=order,
            )
        )
    journal(root / "dispatch.jsonl.gz", dispatch)
    journal(root / "metadata.jsonl.gz", metadata)
    for policy in r.POLICIES:
        directory = root / policy
        directory.mkdir()
        engine = r.Engine(meta, env, connections, cutover)
        anchor = times["anchors_ns"][policy]
        rows = []
        index = slot = 0
        while index < len(stream) or slot < 1200:
            next_input = (
                dispatch[index]["dispatch_started_ns"][policy] + 20
                if index < len(stream)
                else 2**63 - 1
            )
            next_slot = anchor + (slot + 1) * 50 * MS if slot < 1200 else 2**63 - 1
            is_input = next_input <= next_slot
            started = max(min(next_input, next_slot), engine.last_finished + 1)
            if started >= cutover and not engine.cutover_done:
                engine.now = iter([started, started + 1]).__next__
                rows.append(dict(kind="cutover", event=engine.cutover()))
                started += 2
            engine.now = iter([started, started + 1, started + 2]).__next__
            if is_input:
                event = stream[index]
                if event["kind"] == "wire":
                    f = event["frame"]
                    value = engine.wire(
                        base64.b64decode(f["payload_base64"]),
                        received_ns=f["received_ns"],
                        connection_id=f["connection_id"],
                    )
                    rows.append(
                        dict(
                            kind="processed",
                            dispatch_id=index + 1,
                            frame_id=f["frame_id"],
                            event=value,
                        )
                    )
                else:
                    m = event["metadata"]
                    rows.append(
                        dict(
                            kind="renewed",
                            dispatch_id=index + 1,
                            metadata_id=m["metadata_id"],
                            event=engine.renew(meta, m["available_ns"], m["metadata_id"]),
                        )
                    )
                index += 1
            else:
                rows.append(
                    dict(
                        kind="decision",
                        global_slot=slot,
                        segment=slot // 200,
                        event=engine.decision(slot % 200, next_slot),
                    )
                )
                slot += 1
        journal(directory / "worker.jsonl.gz", rows)
        save(
            directory / "status.json",
            dict(
                outcome="COMPLETED",
                failure_class=None,
                anchor_ns=anchor,
                processed_frames=len(frames),
                processed_dispatches=len(stream),
                clock_implementation="synthetic",
            ),
        )
    clocks = [
        dict(phase=phase, monotonic_ns=stamp, ntp=dict(available=False, reason="synthetic test"))
        for phase, stamp in [
            ("before_session", epoch),
            ("periodic", epoch + 30000 * MS),
            ("periodic", epoch + 60000 * MS),
            ("after_session", times["source_deadline_ns"] + MS),
        ]
    ]
    (root / "clock.jsonl").write_text("".join(json.dumps(row) + "\n" for row in clocks))
    save(
        root / "status.json",
        dict(
            outcome="COMPLETED",
            failure_class=None,
            warmup_start_ns=first,
            cutoff_ns=cutoff,
            configured=True,
            raw_frames=len(frames),
            dispatches=len(dispatch),
            launch_order=r.PLAN["launch_orders"][0],
            ready_clocks={p: dict(clock_implementation="synthetic") for p in r.POLICIES},
            clock_implementation="synthetic",
        ),
    )
    return root


class SyntheticAuditTests(unittest.TestCase):
    def test_complete_known_truth_session_replays_every_bucket(self):
        import tempfile
        from research.marketdata import phase_reconnect_audit as audit

        with tempfile.TemporaryDirectory(prefix="synthetic-reconnect-") as tmp:
            root = synthetic_session(Path(tmp) / "session")
            result = audit.inspect_leg(root, 0)
            self.assertEqual(result["outcome"], "COMPLETED")
            self.assertEqual(result["matched_computed_frames"], result["exact_feature_matches"])
            self.assertEqual(result["metadata_used"], 3)
            self.assertEqual(result["clock_diagnostics"]["samples"], 4)
            self.assertEqual(len(result["cutovers"]), 3)
            for policy in r.POLICIES:
                self.assertEqual(sum(result["status_counts"][policy].values()), 1200)
                self.assertEqual(sum(result["half_counts"][policy]["post"].values()), 600)

    def test_missing_cutover_cannot_reuse_old_snapshot_state(self):
        import tempfile
        from research.marketdata import phase_reconnect_audit as audit

        with tempfile.TemporaryDirectory(prefix="synthetic-reconnect-") as tmp:
            root = synthetic_session(Path(tmp) / "session")
            path = root / "unshifted/worker.jsonl.gz"
            rows = [row for row in r.read_rows(path) if row["kind"] != "cutover"]
            path.unlink()
            writer = r.Journal(path)
            for row in rows:
                writer.write(row)
            writer.close()
            with self.assertRaises(ValueError):
                audit.inspect_leg(root, 0)


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from research.marketdata import phase_reconnect_report as report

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
        path.unlink()
        journal = r.Journal(path)
        for row in rows:
            journal.write(row)
        journal.close()

    def test_all_fresh_sessions_budgets_and_outage_halves_remain(self):
        result = self.result
        self.assertEqual((result["declared_buckets"], result["observer_decisions"]), (7200, 21600))
        self.assertEqual(result["completed_reconnects"], 6)
        self.assertEqual(result["planned_reconnects"], 6)
        self.assertTrue(all(leg["outcome"] == "COMPLETED" for leg in result["legs"]))
        for policy in r.POLICIES:
            self.assertEqual(sum(result["status_counts"][policy].values()), 7200)
            for half in ["pre", "post"]:
                self.assertEqual(sum(result["half_counts"][half][policy].values()), 3600)
            for leg in result["legs"]:
                self.assertEqual(sum(leg["half_counts"][policy]["post"].values()), 600)

    def test_every_cutover_invalidates_before_post_attempts(self):
        total = 0
        for leg in self.result["legs"]:
            root = self.report.PUBLICATION / "source" / f"leg-{leg['leg']:02d}"
            boundary = leg["schedule"]["window_start_ns"] + 30000 * MS
            for policy in r.POLICIES:
                cut = False
                packet = None
                local = 0
                for row in r.read_rows(root / policy / "worker.jsonl.gz"):
                    if row["kind"] == "cutover":
                        self.assertFalse(cut)
                        cut = True
                        e = row["event"]
                        self.assertEqual(e["scheduled_ns"], boundary)
                        self.assertGreaterEqual(e["started_ns"], boundary)
                        packet = None
                    elif row["kind"] == "processed" and row["event"]["feature_packet"] is not None:
                        packet = row["event"]["feature_packet"]
                    elif row["kind"] == "decision":
                        total += 1
                        local += 1
                        e = row["event"]
                        self.assertEqual(e["action"], "NO_ORDER")
                        if e["started_ns"] >= boundary:
                            self.assertTrue(cut)
                            if e["status"] == "READY":
                                self.assertEqual(
                                    packet["connection_id"], leg["connections"]["reconnected"]
                                )
                                self.assertEqual(e["selected_feature_event_id"], packet["event_id"])
                        if e["status"] == "READY":
                            self.assertLess(e["candidate_completed_ns"], e["started_ns"])
                            self.assertLessEqual(e["finished_ns"] - e["scheduled_ns"], 5 * MS)
                            self.assertLessEqual(
                                e["finished_ns"] - e["candidate_received_ns"], 20 * MS
                            )
                        if e["finished_ns"] - e["scheduled_ns"] > 5 * MS:
                            self.assertEqual(e["status"], "MISSED_SLOT")
                self.assertTrue(cut)
                self.assertEqual(local, 1200)
        self.assertEqual(total, 21600)

    def test_phase_and_calendars_never_reset_at_reconnect(self):
        for leg in self.result["legs"]:
            root = self.report.PUBLICATION / "source" / f"leg-{leg['leg']:02d}"
            for policy in r.POLICIES:
                rows = [
                    row
                    for row in r.read_rows(root / policy / "worker.jsonl.gz")
                    if row["kind"] == "decision"
                ]
                self.assertEqual([row["global_slot"] for row in rows], list(range(1200)))
                origins = {
                    row["event"]["scheduled_ns"] - (row["global_slot"] + 1) * 50 * MS
                    for row in rows
                }
                self.assertEqual(origins, {leg["schedule"]["anchors_ns"][policy]})
                self.assertEqual(
                    rows[-1]["event"]["scheduled_ns"] - rows[0]["event"]["scheduled_ns"], 59950 * MS
                )
        self.assertEqual(self.result["phase_recalibrations_during_evaluation"], 0)

    def test_lifecycle_records_one_attempt_and_actual_snapshot_recovery(self):
        for leg in self.result["legs"]:
            self.assertEqual(len(leg["lifecycle"]), 1)
            e = leg["lifecycle"][0]
            self.assertEqual(e["status"], "COMPLETED")
            self.assertLessEqual(e["scheduled_ns"], e["close_started_ns"])
            self.assertLessEqual(e["close_started_ns"], e["close_finished_ns"])
            self.assertLessEqual(e["close_finished_ns"], e["connect_started_ns"])
            self.assertLessEqual(e["connect_started_ns"], e["connected_ns"])
            self.assertLessEqual(e["connected_ns"], e["subscription_sent_ns"])
            self.assertLessEqual(e["subscription_sent_ns"], leg["first_new_snapshot_received_ns"])
            for entry in leg["recovery"].values():
                self.assertEqual(entry["received_ns"], leg["first_new_snapshot_received_ns"])
                self.assertGreater(entry["completed_ns"], entry["received_ns"])
                if entry["first_post_ready_started_ns"] is not None:
                    self.assertGreater(entry["first_post_ready_started_ns"], entry["completed_ns"])

    def test_conditional_parity_exposes_all_noncommon_admissions(self):
        common = noncommon = 0
        for leg in self.result["legs"]:
            for row in leg["admission"]:
                self.assertEqual(set(row["policies"]), set(r.POLICIES))
                count = sum(p["computed"] for p in row["policies"].values())
                common += count == 3
                noncommon += 0 < count < 3
                for p in row["policies"].values():
                    if p["status"] == "DISCONNECTED_SKIP":
                        self.assertFalse(p["computed"])
        self.assertEqual(common, self.result["matched_computed_frames"])
        self.assertEqual(common, self.result["exact_feature_matches"])
        self.assertEqual(noncommon, self.result["noncommon_computed_frames"])

    def test_old_connection_cannot_be_substituted_for_new_snapshot(self):
        from research.marketdata import phase_reconnect_audit as audit

        root = self.copy_source()
        path = root / "leg-00/calibrated/worker.jsonl.gz"
        rows = r.read_rows(path)
        after = self.result["legs"][0]["connections"]["reconnected"]
        row = next(
            row
            for row in rows
            if row["kind"] == "processed"
            and row["event"]["connection_id"] == after
            and row["event"]["feature_packet"] is not None
        )
        row["event"]["feature_packet"]["connection_id"] = self.result["legs"][0]["connections"][
            "initial"
        ]
        self.save(path, rows)
        with self.assertRaises(ValueError):
            audit.inspect(root)

    def test_missing_cutover_is_not_a_valid_recovery(self):
        from research.marketdata import phase_reconnect_audit as audit

        root = self.copy_source()
        path = root / "leg-00/unshifted/worker.jsonl.gz"
        rows = [row for row in r.read_rows(path) if row["kind"] != "cutover"]
        self.save(path, rows)
        with self.assertRaises(ValueError):
            audit.inspect(root)

    def test_reconnect_gaps_cannot_be_removed_from_the_denominator(self):
        from research.marketdata import phase_reconnect_audit as audit

        root = self.copy_source()
        path = root / "leg-00/unshifted/worker.jsonl.gz"
        rows = r.read_rows(path)
        rows.pop(
            next(
                i
                for i, row in enumerate(rows)
                if row["kind"] == "decision" and row["global_slot"] == 600
            )
        )
        self.save(path, rows)
        with self.assertRaises(ValueError):
            audit.inspect(root)

    def test_changed_cutover_time_and_plan_are_rejected(self):
        from research.marketdata import phase_reconnect_audit as audit

        root = self.copy_source()
        path = root / "plan.json"
        data = r.l2.decode(path.read_bytes())
        data["reconnect_offset_ns"] += 50 * MS
        path.write_bytes(r.native.encoded(data))
        with self.assertRaises(ValueError):
            audit.inspect(root)

    def test_reindexed_claim_cannot_turn_experiment_into_deployment(self):
        import shutil
        from hashlib import sha256

        root = self.root / "report"
        shutil.copytree(self.report.PUBLICATION, root)
        path = root / "result.json"
        data = json.loads(path.read_bytes())
        data["production_policy_selected"] = True
        path.write_bytes(r.native.encoded(data))
        checks = r.l2.decode((root / "checksums.json").read_bytes())
        checks["result.json"] = sha256(path.read_bytes()).hexdigest()
        (root / "checksums.json").write_bytes(r.native.encoded(checks))
        with self.assertRaises(ValueError):
            self.report.verify(root)

    def test_failed_preflight_preserves_all_planned_sessions_and_halves(self):
        from research.marketdata import phase_reconnect_audit as audit

        root = self.root / "source"
        root.mkdir()
        (root / "plan.json").write_bytes(r.native.encoded(r.PLAN))
        (root / "methods.json").write_bytes(r.native.encoded(r.methods()))
        for i in range(6):
            d = root / f"leg-{i:02d}"
            d.mkdir()
            (d / "preflight.json").write_bytes(
                r.native.encoded(dict(status="FAILED", error_class="HTTPError"))
            )
        result = audit.inspect(root)
        for p in r.POLICIES:
            self.assertEqual(result["status_counts"][p], dict(NOT_OBSERVED=7200))
            self.assertEqual(result["half_counts"]["post"][p], dict(NOT_OBSERVED=3600))
        self.assertFalse(result["descriptive_post_reconnect_screen"])

    def test_fixed_limits_nonpromotion_and_clock_records_remain(self):
        result = self.result
        self.assertEqual(
            result["timing_limits"],
            dict(interval_ns=50 * MS, maximum_lateness_ns=5 * MS, maximum_feature_age_ns=20 * MS),
        )
        self.assertEqual(result["metadata_age_limit_ns"], 30000 * MS)
        self.assertFalse(result["identical_scheduled_timestamps"])
        for key in [
            "clocks_qualified",
            "host_qualified",
            "statistical_inference_performed",
            "new_financial_holdout",
            "production_policy_selected",
            "deployment_authorized",
        ]:
            self.assertIs(result[key], False)
        self.assertEqual(result["account_actions"], 0)
        self.assertEqual(result["economic_outcomes_computed"], 0)
        self.assertEqual(result["clock_samples"], 24)
        self.assertEqual(result["periodic_clock_samples"], 12)

    def test_symlink_and_existing_output_are_rejected(self):
        from research.marketdata import phase_reconnect_audit as audit

        root = self.copy_source()
        (root / "unexpected").symlink_to(root / "plan.json")
        with self.assertRaises(ValueError):
            audit.inspect(root)
        with self.assertRaises(ValueError):
            self.report.write(self.report.PUBLICATION)

    def test_cli_error_keeps_private_paths_out_of_output(self):
        from contextlib import redirect_stdout
        from io import StringIO

        text = StringIO()
        with redirect_stdout(text):
            code = self.report.main(["verify", "--out", str(self.root / "private")])
        self.assertEqual(code, 2)
        self.assertNotIn(str(self.root), text.getvalue())
        self.assertIn("BLOCKED_PHASE_RECONNECT_REPORT", text.getvalue())


if __name__ == "__main__":
    unittest.main()

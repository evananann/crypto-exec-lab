"""Causal calibration and future-only calendar safety; synthetic clocks are not evidence."""

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from research.marketdata import phase_recalibration as r
from research.marketdata import phase_recalibration_audit as audit
import test_phase_reconnect as fixture

MS = 1000000


def synthetic_session(root):
    """Known-truth synthetic clocks over retained wire examples; never evidence."""
    import base64
    import json

    fixture.EngineTests.setUpClass()
    meta = deepcopy(fixture.EngineTests.meta)
    epoch = 1000000000
    original_available = fixture.EngineTests.env["available_ns"]
    env = dict(clock_id="synthetic-phase-clock", available_ns=epoch)
    connections = dict(initial=env["clock_id"], reconnected="synthetic-phase-new")
    first = fixture.EngineTests.frames[0]["received_ns"] - original_available + epoch
    cutoff = first + r.PLAN["warmup_ns"]
    frames = []
    for source in fixture.EngineTests.frames:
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
    c = r.prior.short.calibrate(frames, meta, env, cutoff)
    times = r.schedule(c, cutoff + MS, 0)
    cutover = times["window_start_ns"] + r.PLAN["reconnect_offset_ns"]
    originals = list(frames)
    for f in originals:
        frames.append(
            dict(
                frame_id=len(frames) + 1,
                received_ns=cutover + 7 * MS + f["received_ns"] - originals[0]["received_ns"],
                payload_base64=f["payload_base64"],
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
    earliest = cutover + 5 * MS
    history = {0: dict(metadata=meta, available_ns=epoch)}
    history.update(
        {i: dict(metadata=meta, available_ns=epoch + i * 20000 * MS + 2) for i in range(1, 4)}
    )
    began = earliest + r.PLAN["post_calibration_window_ns"] + MS
    proposal = r.freeze_proposal(
        r.calibration_result(frames, history, env, connections["reconnected"], earliest),
        times["window_start_ns"],
        began,
        began + MS,
    )
    save(root / "recalibration.json", proposal)
    stream.append(dict(kind="phase", sid=1, at=proposal["frozen_at_ns"]))
    stream.sort(key=lambda e: e["at"])
    dispatch = []
    for i, e in enumerate(stream, 1):
        order = list(r.POLICIES if i % 2 else reversed(r.POLICIES))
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
        calendar = r.Calendar(times["window_start_ns"], times["initial_offset_ns"], policy)
        prefix = []
        wh = {0: history[0]}
        rows = []
        index = slot = 0
        while index < len(stream) or slot < 1200:
            next_input = (
                dispatch[index]["dispatch_started_ns"][policy] + 20
                if index < len(stream)
                else 2**63 - 1
            )
            next_slot = calendar.at(slot) if slot < 1200 else 2**63 - 1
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
                    prefix.append(f)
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
                elif event["kind"] == "phase":
                    r.validate_proposal(proposal, prefix, wh, env, connections, calendar.window)
                    e = calendar.accept(proposal, slot, started, started + 1)
                    engine.last_finished = started + 1
                    rows.append(
                        dict(kind="recalibrated", dispatch_id=index + 1, proposal_id=1, event=e)
                    )
                else:
                    m = event["metadata"]
                    wh[m["metadata_id"]] = history[m["metadata_id"]]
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


class CausalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = synthetic_session(Path(self.tmp.name) / "session")
        self.proposal = r.l2.decode((self.root / "recalibration.json").read_bytes())
        self.times = r.l2.decode((self.root / "calibration.json").read_bytes())["schedule"]

    def calendar(self, policy="recalibrated"):
        return r.Calendar(self.times["window_start_ns"], self.times["initial_offset_ns"], policy)

    def test_entire_synthetic_session_replays(self):
        result = audit.inspect_leg(self.root, 0)
        self.assertEqual(result["outcome"], "COMPLETED")
        self.assertEqual(result["matched_computed_frames"], result["exact_feature_matches"])
        self.assertTrue(result["controls"]["recalibrated"]["applied"])
        self.assertFalse(result["controls"]["frozen"]["applied"])
        for p in r.POLICIES:
            self.assertEqual(sum(result["status_counts"][p].values()), 1200)
            self.assertEqual(sum(result["half_counts"][p]["post"].values()), 600)
        self.assertEqual(result["clock_diagnostics"]["samples"], 4)

    def test_only_future_buckets_change(self):
        c = self.calendar()
        before = [c.at(k) for k in range(1200)]
        p = self.proposal
        transcript = c.accept(p, 640, p["frozen_at_ns"] + 1, p["frozen_at_ns"] + 2)
        self.assertTrue(transcript["applied"])
        act = p["activation_bucket"]
        self.assertEqual(before[:act], [c.at(k) for k in range(act)])
        values = [c.at(k) for k in range(1200)]
        self.assertEqual(len(set(values)), 1200)
        for k, value in enumerate(values):
            self.assertLessEqual(c.window + k * r.INTERVAL, value)
            self.assertLess(value, c.window + (k + 1) * r.INTERVAL)
        spacings = [b - a for a, b in zip(values, values[1:])]
        self.assertEqual(spacings[act - 1], transcript["transition_spacing_ns"])
        self.assertTrue(0 < spacings[act - 1] < 2 * r.INTERVAL)
        self.assertTrue(
            all(value == r.INTERVAL for i, value in enumerate(spacings) if i != act - 1)
        )

    def test_frozen_validates_without_changing_any_bucket(self):
        c = self.calendar("frozen")
        before = [c.at(k) for k in range(1200)]
        e = c.accept(
            self.proposal, 640, self.proposal["frozen_at_ns"] + 1, self.proposal["frozen_at_ns"] + 2
        )
        self.assertTrue(e["timely"])
        self.assertFalse(e["applied"])
        self.assertEqual(before, [c.at(k) for k in range(1200)])

    def test_late_finish_and_past_bucket_keep_frozen_phase(self):
        p = self.proposal
        for slot, finished in [
            (640, p["activation_ns"]),
            (p["activation_bucket"] + 1, p["frozen_at_ns"] + 2),
        ]:
            with self.subTest(slot=slot):
                c = self.calendar()
                before = [c.at(k) for k in range(1200)]
                e = c.accept(p, slot, p["frozen_at_ns"] + 1, finished)
                self.assertFalse(e["applied"])
                self.assertEqual(e["reason"], "LATE_CONTROL")
                self.assertEqual(before, [c.at(k) for k in range(1200)])

    def test_failed_fit_keeps_frozen_and_cannot_retry(self):
        result = deepcopy(self.proposal["result"])
        result.update(status="FAILED", calibration=None, error_class="ValueError")
        p = r.freeze_proposal(
            result,
            self.times["window_start_ns"],
            self.proposal["calculation_started_ns"],
            self.proposal["frozen_at_ns"],
        )
        c = self.calendar()
        e = c.accept(p, 640, p["frozen_at_ns"] + 1, p["frozen_at_ns"] + 2)
        self.assertFalse(e["applied"])
        self.assertEqual(e["reason"], "NO_VALID_FUTURE_PROPOSAL")
        with self.assertRaises(ValueError):
            c.accept(p, 640, p["frozen_at_ns"] + 3, p["frozen_at_ns"] + 4)

    def inputs(self):
        frames = r.read_rows(self.root / "raw.jsonl.gz")
        meta = r.l2.decode((self.root / "metadata-response.json").read_bytes())
        env = r.l2.decode((self.root / "metadata-envelope.json").read_bytes())
        history = {0: dict(metadata=meta, available_ns=env["available_ns"])}
        for row in r.read_rows(self.root / "metadata.jsonl.gz"):
            m = row["event"]
            history[m["metadata_id"]] = dict(metadata=meta, available_ns=m["available_ns"])
        return frames, history, env

    def fit(self, frames, history, env):
        result = self.proposal["result"]
        return r.calibration_result(
            frames, history, env, result["connection_id"], result["earliest_ns"]
        )

    def test_future_other_connection_and_cutoff_frames_cannot_leak(self):
        frames, h, e = self.inputs()
        result = self.fit(frames, h, e)
        cutoff = result["cutoff_ns"]
        extra = deepcopy(frames[-1])
        extra.update(frame_id=100000, received_ns=cutoff, payload_base64="broken")
        old = deepcopy(extra)
        old.update(connection_id="old-unrelated", received_ns=cutoff - 1)
        self.assertEqual(self.fit(frames + [extra, old], h, e), result)
        h[99] = dict(metadata={"broken": True}, available_ns=cutoff + 1)
        self.assertEqual(self.fit(frames, h, e), result)
        selected = result["calibration"]["selected"]
        self.assertTrue(8 <= len(selected) <= 16)
        self.assertTrue(all(result["earliest_ns"] <= f["received_ns"] < cutoff for f in selected))
        self.assertEqual(result["metadata_id"], 1)

    def test_expired_or_future_only_metadata_cannot_fit(self):
        frames, h, e = self.inputs()
        self.assertEqual(self.fit(frames, {0: h[0]}, e)["status"], "FAILED")
        h = {
            99: dict(
                metadata=h[0]["metadata"], available_ns=self.proposal["result"]["cutoff_ns"] + 1
            )
        }
        self.assertEqual(self.fit(frames, h, e)["status"], "FAILED")

    def test_insufficient_or_no_new_updates_cannot_fit(self):
        frames, h, e = self.inputs()
        conn = self.proposal["result"]["connection_id"]
        old = [f for f in frames if f["connection_id"] != conn]
        new = [f for f in frames if f["connection_id"] == conn]
        self.assertEqual(self.fit(old, h, e)["status"], "FAILED")
        self.assertEqual(self.fit(old + new[:7], h, e)["status"], "FAILED")

    def test_no_early_freeze_or_control(self):
        p = self.proposal
        with self.assertRaises(ValueError):
            r.freeze_proposal(
                p["result"],
                self.times["window_start_ns"],
                p["result"]["cutoff_ns"] - 1,
                p["frozen_at_ns"],
            )
        with self.assertRaises(ValueError):
            self.calendar().accept(p, 640, p["frozen_at_ns"] - 1, p["frozen_at_ns"] + 1)

    def test_limits_and_no_quote_clock_refresh(self):
        self.assertIs(r.Engine, r.prior.Engine)
        self.assertIs(r.prepare, r.prior.prepare)
        self.assertEqual(r.LIMITS["interval_ns"], 50 * MS)
        self.assertEqual(r.LIMITS["maximum_lateness_ns"], 5 * MS)
        self.assertEqual(r.LIMITS["maximum_feature_age_ns"], 20 * MS)
        self.assertEqual(r.PLAN["metadata_age_limit_ns"], 30000 * MS)
        self.assertEqual(r.PLAN["post_calibration_window_ns"], 2000 * MS)
        self.assertEqual(r.PLAN["phase_activation_lead_ns"], 250 * MS)

    def rewrite(self, path, rows):
        path.unlink()
        j = r.Journal(path)
        for row in rows:
            j.write(row)
        j.close()

    def test_removed_gap_slot_is_rejected(self):
        path = self.root / "recalibrated/worker.jsonl.gz"
        rows = r.read_rows(path)
        rows = [
            row for row in rows if not (row["kind"] == "decision" and row["global_slot"] == 600)
        ]
        self.rewrite(path, rows)
        with self.assertRaises(ValueError):
            audit.inspect_leg(self.root, 0)

    def test_modified_phase_or_fake_control_is_rejected(self):
        path = self.root / "recalibrated/worker.jsonl.gz"
        rows = r.read_rows(path)
        control = next(row for row in rows if row["kind"] == "recalibrated")
        control["event"]["applied"] = False
        self.rewrite(path, rows)
        with self.assertRaises(ValueError):
            audit.inspect_leg(self.root, 0)

    def test_parent_cannot_use_a_different_subscription_cutoff(self):
        path = self.root / "recalibration.json"
        p = deepcopy(self.proposal)
        p["result"]["earliest_ns"] += 1
        path.write_bytes(r.native.encoded(p))
        with self.assertRaises(ValueError):
            audit.inspect_leg(self.root, 0)


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from research.marketdata import phase_recalibration_report as report

        cls.report = report
        cls.result = report.verify(report.PUBLICATION)

    def test_all_sessions_halves_and_gap_slots_are_counted(self):
        result = self.result
        self.assertEqual((result["declared_buckets"], result["observer_decisions"]), (7200, 14400))
        self.assertEqual(result["planned_reconnects"], 6)
        for policy in r.POLICIES:
            self.assertEqual(sum(result["status_counts"][policy].values()), 7200)
            for half in ("pre", "post"):
                self.assertEqual(sum(result["half_counts"][half][policy].values()), 3600)
            for leg in result["legs"]:
                self.assertEqual(sum(leg["half_counts"][policy]["post"].values()), 600)
                self.assertEqual(len(leg["bucket_statuses"][policy]), 1200)

    def test_feature_parity_is_conditional_with_admissions_exposed(self):
        result = self.result
        self.assertEqual(result["matched_computed_frames"], result["exact_feature_matches"])
        for leg in result["legs"]:
            self.assertEqual(len(leg["admission"]), leg["common_source_frames"])
            for row in leg["admission"]:
                self.assertEqual(set(row["policies"]), set(r.POLICIES))
            for policy in r.POLICIES:
                computed = sum(row["policies"][policy]["computed"] for row in leg["admission"])
                self.assertEqual(computed, leg["feature_output_counts"][policy])

    def test_every_proposal_uses_new_connection_and_strict_receipt_window(self):
        for leg in self.result["legs"]:
            p = leg["proposal"]
            source = p["result"]
            self.assertEqual(source["earliest_ns"], leg["lifecycle"][0]["subscription_sent_ns"])
            self.assertEqual(source["connection_id"], leg["connections"]["reconnected"])
            self.assertEqual(source["cutoff_ns"] - source["earliest_ns"], 2000 * MS)
            self.assertLessEqual(source["cutoff_ns"], p["calculation_started_ns"])
            self.assertLessEqual(p["calculation_started_ns"], p["frozen_at_ns"])
            if source["status"] == "OK":
                selected = source["calibration"]["selected"]
                self.assertTrue(8 <= len(selected) <= 16)
                self.assertTrue(
                    all(
                        source["earliest_ns"] <= f["received_ns"] < source["cutoff_ns"]
                        for f in selected
                    )
                )

    def test_activation_is_future_only_and_frozen_does_equal_validation(self):
        for leg in self.result["legs"]:
            p = leg["proposal"]
            controls = leg["controls"]
            self.assertEqual(set(controls), set(r.POLICIES))
            self.assertFalse(controls["frozen"]["applied"])
            self.assertEqual(len(set(leg["schedule"]["anchors_ns"].values())), 1)
            for policy, c in controls.items():
                self.assertLessEqual(p["frozen_at_ns"], c["started_ns"])
                self.assertLessEqual(c["started_ns"], c["finished_ns"])
                if c["applied"]:
                    self.assertEqual(policy, "recalibrated")
                    self.assertLess(c["finished_ns"], p["activation_ns"])
                    self.assertGreaterEqual(p["activation_ns"], p["frozen_at_ns"] + 250 * MS)
                    self.assertLessEqual(c["next_slot"], p["activation_bucket"])
                    self.assertTrue(0 < c["transition_spacing_ns"] < 100 * MS)

    def test_screens_are_recomputed_and_deadlines_remain_separate(self):
        result = self.result
        wins = sum(
            leg["half_counts"]["recalibrated"]["post"].get("READY", 0)
            > leg["half_counts"]["frozen"]["post"].get("READY", 0)
            for leg in result["legs"]
        )
        self.assertEqual(result["post_ready_winning_sessions"], wins)
        parity = all(
            leg["outcome"] == "COMPLETED"
            and leg["matched_computed_frames"] == leg["exact_feature_matches"]
            for leg in result["legs"]
        )
        ready = (
            parity
            and result["timely_candidate_activations"] == 6
            and wins >= 4
            and result["half_counts"]["post"]["recalibrated"].get("READY", 0)
            > result["half_counts"]["post"]["frozen"].get("READY", 0)
        )
        deadline = parity and result["half_counts"]["post"]["recalibrated"].get(
            "MISSED_SLOT", 0
        ) <= result["half_counts"]["post"]["frozen"].get("MISSED_SLOT", 0)
        self.assertEqual(result["descriptive_post_reconnect_screen"], ready)
        self.assertEqual(result["descriptive_deadline_non_worsening_screen"], deadline)

    def test_clock_and_economic_limits_remain_explicit(self):
        result = self.result
        self.assertEqual(
            result["timing_limits"],
            dict(interval_ns=50 * MS, maximum_lateness_ns=5 * MS, maximum_feature_age_ns=20 * MS),
        )
        self.assertEqual(result["metadata_age_limit_ns"], 30000 * MS)
        self.assertEqual(result["clock_samples"], 24)
        self.assertEqual(result["periodic_clock_samples"], 12)
        self.assertEqual(result["capture_cli"]["exit_code"], 0)
        for key in (
            "clocks_qualified",
            "host_qualified",
            "statistical_inference_performed",
            "new_financial_holdout",
            "production_policy_selected",
            "deployment_authorized",
        ):
            self.assertIs(result[key], False)
        self.assertEqual(result["account_actions"], 0)
        self.assertEqual(result["economic_outcomes_computed"], 0)

    def test_modified_publication_cannot_verify(self):
        import shutil

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "publication"
            shutil.copytree(self.report.PUBLICATION, out)
            p = out / "README.md"
            p.write_bytes(p.read_bytes() + b"altered")
            with self.assertRaises(ValueError):
                self.report.verify(out)

    def test_duplicate_control_or_early_schedule_is_rejected(self):
        import shutil

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "session"
            shutil.copytree(self.report.PUBLICATION / "source/leg-00", root)
            path = root / "recalibrated/worker.jsonl.gz"
            rows = r.read_rows(path)
            index = next(i for i, row in enumerate(rows) if row["kind"] == "recalibrated")
            rows.insert(index + 1, deepcopy(rows[index]))
            path.unlink()
            j = r.Journal(path)
            for row in rows:
                j.write(row)
            j.close()
            with self.assertRaises(ValueError):
                audit.inspect_leg(root, 0)

"""Four-arm engineering contracts; synthetic clocks are never market evidence."""

from copy import deepcopy
from itertools import permutations
from pathlib import Path
from queue import Empty, Queue
import base64
import tempfile
import unittest
from unittest.mock import patch

from research.marketdata import four_arm_capture as r, four_arm_audit as audit
from research.marketdata import execution_prefix as prefix, execution_calendar as calendar
from research.marketdata import execution_eligibility as model
from research.marketdata import phase_deadline_policy as old
from test_execution_eligibility_protocol import fixture
import test_phase_reconnect as native_fixture


def ledger_fixture():
    packet, proposal, schedule = fixture(lag=13000000)
    ledger = prefix.PrefixLedger(packet["worker_id"], packet["clock_id"])
    for f in packet["frames"]:
        ledger.wire(
            f["frame_id"],
            dict(
                **{
                    k: f[k]
                    for k in (
                        "received_ns",
                        "connection_id",
                        "processing_started_ns",
                        "completed_ns",
                        "decision_eligible",
                    )
                },
                feature_packet=dict(values=dict(imbalance={"1": 0.1, "5": 0.2})),
            ),
        )
    for p in packet["polls"]:
        ledger.decision(p["slot"], p)
    return ledger, packet, proposal, schedule


class PrefixTests(unittest.TestCase):
    def test_complete_packet_is_exact_and_scored(self):
        ledger, packet, p, s = ledger_fixture()
        actual = ledger.export(p, s, packet["assembled_ns"])
        self.assertEqual(actual, packet)
        self.assertTrue(model.assess(actual, p, s)["model_gate_positive"])

    def test_cutoff_censors_all_future_evidence_without_dropping_rows(self):
        ledger, packet, p, s = ledger_fixture()
        cutoff = p["result"]["cutoff_ns"]
        ledger.frames[16]["completed_ns"] = cutoff + 1
        ledger.polls[639]["finished_ns"] = cutoff + 1
        actual = ledger.export(p, s, cutoff + 100)
        self.assertEqual(len(actual["frames"]), 16)
        self.assertEqual(len(actual["polls"]), 40)
        for k in ("completed_ns", "processing_started_ns", "decision_eligible", "depth_sufficient"):
            self.assertIsNone(actual["frames"][-1][k])
        self.assertIsNone(actual["polls"][-1]["started_ns"])
        self.assertIsNone(actual["polls"][-1]["finished_ns"])
        self.assertEqual(model.assess(actual, p, s)["status"], "UNAVAILABLE")

    def test_exact_cutoff_is_known_and_later_export_cannot_uncensor(self):
        ledger, _, p, s = ledger_fixture()
        ledger.frames[16]["completed_ns"] = p["result"]["cutoff_ns"]
        a = ledger.export(p, s, p["result"]["cutoff_ns"])
        self.assertIsNotNone(a["frames"][-1]["completed_ns"])
        ledger.frames[16]["completed_ns"] += 1
        a = ledger.export(p, s, p["result"]["cutoff_ns"] + 999999999)
        self.assertIsNone(a["frames"][-1]["completed_ns"])

    def test_missing_frame_poll_and_depth_remain_explicit(self):
        ledger, _, p, s = ledger_fixture()
        del ledger.frames[16]
        del ledger.polls[639]
        ledger.frames[1]["depth_sufficient"] = False
        a = ledger.export(p, s, p["result"]["cutoff_ns"])
        self.assertEqual((len(a["frames"]), len(a["polls"])), (16, 40))
        self.assertFalse(a["frames"][0]["depth_sufficient"])
        self.assertIsNone(a["frames"][-1]["depth_sufficient"])
        self.assertIsNone(a["polls"][-1]["finished_ns"])

    def test_wrong_generation_or_receipt_rejected(self):
        for field, value in (("connection_id", "other"), ("received_ns", 0)):
            ledger, packet, p, s = ledger_fixture()
            ledger.frames[1][field] = value
            with self.assertRaises(ValueError):
                ledger.export(p, s, packet["assembled_ns"])

    def test_duplicate_polls_and_frames_rejected(self):
        ledger, packet, _, _ = ledger_fixture()
        with self.assertRaises(ValueError):
            ledger.decision(600, packet["polls"][0])
        with self.assertRaises(ValueError):
            ledger.wire(1, {})


class CalendarTests(unittest.TestCase):
    def test_three_original_arms_match_all_1200_slots(self):
        packet, p, s = fixture(lag=13000000)
        score = model.assess(packet, p, s)
        for arm in old.POLICIES:
            a = calendar.Calendar(s["window_start_ns"], s["initial_offset_ns"], arm)
            b = old.Calendar(s["window_start_ns"], s["initial_offset_ns"], arm)
            a.assess(p)
            b.assess(p)
            start = packet["assembled_ns"]
            a.prepare_control(p, 640, score, start + 1)
            self.assertEqual(
                a.accept_control(p, 640, start, start + 2, score, start + 1),
                b.accept(p, 640, start, start + 2),
            )
            self.assertEqual([a.at(i) for i in range(1200)], [b.at(i) for i in range(1200)])

    def test_execution_gate_and_future_only_rollback(self):
        packet, p, s = fixture(lag=13000000)
        score = model.assess(packet, p, s)
        c = calendar.Calendar(s["window_start_ns"], s["initial_offset_ns"], "execution_guarded")
        c.assess(p)
        start = packet["assembled_ns"]
        c.prepare_control(p, 640, score, start + 1)
        self.assertTrue(c.accept_control(p, 640, start, start + 2, score, start + 1)["applied"])
        slot = p["activation_bucket"]
        old_slots = [c.at(i) for i in range(1200)]
        e = dict(status="MISSED_SLOT", finished_ns=c.at(slot) + 6000000)
        self.assertTrue(c.feedback_due(e, slot))
        f = c.feedback(e, slot, slot + 1, e["finished_ns"] + 1, e["finished_ns"] + 2)
        self.assertGreaterEqual(f["rollback_ns"] - f["finished_ns"], 250000000)
        self.assertEqual(
            [c.at(i) for i in range(f["rollback_bucket"])], old_slots[: f["rollback_bucket"]]
        )
        self.assertFalse(c.feedback_due(e, slot + 1))
        self.assertEqual(len([c.at(i) for i in range(1200)]), 1200)

    def test_late_assessment_never_activates(self):
        packet, p, s = fixture(lag=13000000)
        c = calendar.Calendar(s["window_start_ns"], s["initial_offset_ns"], "execution_guarded")
        c.assess(p)
        score = model.assess(packet, p, s)
        start = packet["assembled_ns"]
        c.prepare_control(p, 640, score, start + 1)
        self.assertFalse(
            c.accept_control(p, 640, start, p["activation_ns"], score, start + 1)["applied"]
        )

    def test_all_launch_and_dispatch_permutations_and_fixed_limits(self):
        self.assertEqual(set(map(tuple, r.ORDERS)), set(permutations(r.POLICIES)))
        for session in range(24):
            self.assertEqual(
                set(tuple(r.dispatch_order(i, session)) for i in range(1, 25)),
                set(permutations(r.POLICIES)),
            )
        self.assertEqual(r.LIMITS, r.previous.LIMITS)
        self.assertEqual(r.TOTAL_SLOTS, 1200)

    def test_network_denied_before_files_or_requests(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(r, "fetch_metadata", side_effect=AssertionError("network")),
        ):
            path = Path(d) / "not-created"
            with self.assertRaises(ValueError):
                r.qualify(path)
            self.assertFalse(path.exists())


class SyntheticClock:
    def __init__(self, now, feature_lag=0, miss_at=None):
        self.value = now
        self.feature_lag, self.miss_at = feature_lag, miss_at
        self.costs = []

    def now(self):
        self.value += self.costs.pop(0) if self.costs else 1
        if self.miss_at is not None and self.value >= self.miss_at:
            self.value += 10000000
            self.miss_at = None
        return self.value


class SyntheticInbox:
    def __init__(self, clock, items):
        self.clock, self.items = clock, list(items)

    def get(self, timeout):
        available, item = self.items[0]
        if available <= self.clock.value + int(timeout * 1e9):
            self.items.pop(0)
            self.clock.value = max(self.clock.value, available)
            if item[0] == "wire" and self.clock.feature_lag:
                self.clock.costs = [1, 1, self.clock.feature_lag]
            return item
        self.clock.value += int(timeout * 1e9)
        raise Empty


def synthetic_attempt(
    root, *, offset=12000000, feature_lag=0, inject_miss=False, assessment_delay=0
):
    """Actual worker loop, recorded native bytes, synthetic timing; no network."""
    native_fixture.EngineTests.setUpClass()
    q = native_fixture.EngineTests
    meta, env, connections = q.meta, q.env, q.connections
    window = ((q.snapshot["received_ns"] // r.INTERVAL) + 4) * r.INTERVAL
    frozen = dict(
        window_start_ns=window,
        initial_offset_ns=offset,
        anchors_ns={arm: window - r.INTERVAL + offset for arm in r.POLICIES},
    )
    cutover = window + 30000000000
    # Reuse a real snapshot and its contiguous native update prefix. All
    # timestamps in this engineering fixture are synthetic, not observations.
    index = q.frames.index(q.snapshot)
    native_frames = q.frames[index : index + 16]
    assert len(native_frames) == 16
    frames, dispatch, items, renewals, controls = [], [], [], {}, []

    def append(kind, sid, available, payload, cid=None):
        did = len(dispatch) + 1
        dispatch.append(
            dict(
                event_type=kind,
                source_id=sid,
                accepted=list(r.POLICIES),
                dispatch_started_ns={p: available for p in r.POLICIES},
            )
        )
        items.append((available, (kind, did, sid, available, payload, cid)))

    for mid, available in enumerate(
        (window + 10000000000, window + 20000000000, window + 29000000000), 1
    ):
        renewals[mid] = dict(metadata=meta, available_ns=available)
        append("metadata", mid, available, r.native.encoded(meta))
    for sid, reason, cid, available in (
        (1, "DISCONNECT", None, cutover),
        (2, "CONNECTED", connections["reconnected"], cutover + 1),
    ):
        control = dict(reason=reason, connection_id=cid, available_ns=available, era="post")
        controls.append(
            dict(reason=reason, connection_id=cid, era="post", lower=available, upper=available)
        )
        append("transport", sid, available, r.native.encoded(control))
    earliest = cutover + 1000000
    for i, frame in enumerate(native_frames):
        received = cutover + 2000000 + i * 100000000
        fid = i + 1
        frames.append(
            dict(
                frame_id=fid,
                received_ns=received,
                connection_id=connections["reconnected"],
                payload_base64=frame["payload_base64"],
            )
        )
        append(
            "wire",
            fid,
            received,
            base64.b64decode(frame["payload_base64"]),
            connections["reconnected"],
        )
    history = {0: dict(metadata=meta, available_ns=env["available_ns"]), **renewals}
    result = r.calibration_result(frames, history, env, connections["reconnected"], earliest)
    assert result["status"] == "OK", result
    proposal = r.freeze_proposal(result, window, result["cutoff_ns"], result["cutoff_ns"] + 1)
    append("phase", 1, proposal["frozen_at_ns"], r.native.encoded(proposal))
    # Dispatch IDs and source records are deliberately identical in all arms.
    for arm in r.POLICIES:
        path = root / arm
        path.mkdir()
        clock = SyntheticClock(
            window - r.INTERVAL, feature_lag, window + 33000000000 + offset if inject_miss else None
        )
        inbox = SyntheticInbox(
            clock,
            [
                (clock.value, ("start", frozen["anchors_ns"][arm], cutover, offset)),
                *items,
                (window + 60000000000, ("end", True)),
            ],
        )
        original_prepare = calendar.Calendar.prepare_control

        def measured_prepare(instance, *args):
            original_prepare(instance, *args)
            clock.value += assessment_delay

        with (
            patch.object(r.time, "monotonic_ns", clock.now),
            patch.object(calendar.Calendar, "prepare_control", measured_prepare),
        ):
            r.worker(path, meta, env, connections, arm, inbox, Queue())
        status = audit.load(path / "status.json")
        assert status["outcome"] == "COMPLETED", status
    return dict(
        meta=meta,
        env=env,
        connections=connections,
        frozen=frozen,
        frames=frames,
        dispatch=dispatch,
        renewals=renewals,
        proposal=proposal,
        control_specs=controls,
    )


class WorkerReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.inputs = synthetic_attempt(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_actual_four_workers_exactly_replay_all_4800_slots(self):
        outputs = []
        for arm in r.POLICIES:
            events, values, controls, status, phases, feedback, _ = audit.worker(
                self.root, arm, **self.inputs
            )
            self.assertEqual(len(events), 1200)
            self.assertEqual(len(phases), 1)
            self.assertEqual(len(controls), 2)
            self.assertEqual(status["outcome"], "COMPLETED")
            self.assertGreater(sum(e["status"] != "READY" for e in events), 0)
            outputs.append(values)
        self.assertTrue(all(values == outputs[0] for values in outputs))
        self.assertEqual(len(outputs[0]), 16)

    def test_tampering_packet_score_clocks_and_native_bytes_fails(self):
        arm = "execution_guarded"
        original = r.read_rows(self.root / arm / "worker.jsonl.gz")
        cases = [
            lambda row: row["prefix_packet"]["frames"].pop(),
            lambda row: row["prefix_packet"]["polls"].pop(),
            lambda row: row["prefix_packet"].update(worker_id="other"),
            lambda row: row["prefix_packet"]["frames"][0].update(depth_sufficient=False),
            lambda row: row["prefix_packet"]["frames"][0].update(
                completed_ns=self.inputs["proposal"]["result"]["cutoff_ns"] + 1
            ),
            lambda row: row["execution_assessment"].update(model_gate_positive=True),
            lambda row: row.update(assessment_started_ns=row["event"]["finished_ns"] + 1),
            lambda row: row.update(proposal_id=2),
        ]
        for mutate in cases:
            rows = deepcopy(original)
            phase = next(x for x in rows if x["kind"] == "recalibrated")
            mutate(phase)
            with patch.object(r, "read_rows", return_value=rows):
                with self.assertRaises((ValueError, KeyError, TypeError)):
                    audit.worker(self.root, arm, **self.inputs)
        corrupt = deepcopy(self.inputs)
        corrupt["frames"][0]["payload_base64"] = base64.b64encode(b"{}").decode()
        with self.assertRaises(ValueError):
            audit.worker(self.root, arm, **corrupt)


class FailureAndPublicationTests(unittest.TestCase):
    def test_preflight_failure_retains_all_four_arm_slots(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            (path / "preflight.json").write_bytes(
                r.native.encoded(dict(status="FAILED", error_class="TimeoutError"))
            )
            value = audit.attempt(path, 23)
            self.assertEqual(value["batch"], 2)
            self.assertEqual(value["outcome"], "INCOMPLETE")
            self.assertEqual(len(value["rows"]), 1200)
            self.assertTrue(all(set(x["policies"]) == set(r.POLICIES) for x in value["rows"]))
            for counts in value["half_counts"].values():
                self.assertEqual(
                    counts, dict(pre=dict(NOT_OBSERVED=600), post=dict(NOT_OBSERVED=600))
                )

    def test_worker_failure_preserves_unobserved_suffix(self):
        native_fixture.EngineTests.setUpClass()
        q = native_fixture.EngineTests
        window = q.cutover_ns
        offset = 12000000
        anchor = window - r.INTERVAL + offset
        with tempfile.TemporaryDirectory() as d:
            for arm in r.POLICIES:
                path = Path(d) / arm
                path.mkdir()
                clock = SyntheticClock(anchor)
                inbox = SyntheticInbox(
                    clock,
                    [
                        (anchor, ("start", anchor, window + 30000000000, offset)),
                        (window + 1000000000, ("end", False)),
                    ],
                )
                with patch.object(r.time, "monotonic_ns", clock.now):
                    r.worker(path, q.meta, q.env, q.connections, arm, inbox, Queue())
                rows = r.read_rows(path / "worker.jsonl.gz")
                slots = [x for x in rows if x["kind"] in ("decision", "unobserved")]
                self.assertEqual([x["global_slot"] for x in slots], list(range(1200)))
                self.assertGreater(sum(x["kind"] == "unobserved" for x in slots), 1100)
                inputs = dict(
                    meta=q.meta,
                    env=q.env,
                    connections=q.connections,
                    frozen=dict(
                        window_start_ns=window,
                        initial_offset_ns=offset,
                        anchors_ns={p: anchor for p in r.POLICIES},
                    ),
                    frames=[],
                    dispatch=[],
                    renewals={},
                    proposal=None,
                    control_specs=[],
                )
                result = audit.worker(Path(d), arm, **inputs)
                self.assertEqual(result[3]["outcome"], "RETAINED_FAILURE")
                self.assertEqual(len(result[0]), 1200)

    def test_published_synthetic_fixture_replays_offline(self):
        from research.marketdata import four_arm_report as report

        value = report.verify()
        self.assertEqual(value["observer_decisions"], 4800)
        self.assertEqual(value["native_frames_per_arm"], 16)
        self.assertTrue(value["exact_feature_parity"])
        self.assertFalse(value["capture_ready"])
        self.assertFalse(value["study_started"])
        self.assertEqual(value["prospective_sessions"], 0)
        self.assertIsNone(value["empirical_results"])


class WatchdogTests(unittest.TestCase):
    def test_watchdog_kills_only_owned_group_and_records_no_replacement(self):
        import os
        from unittest.mock import Mock

        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "qualification"
            process = Mock(pid=77777, exitcode=-9)
            process.is_alive.side_effect = [True, False]
            process.start.side_effect = lambda: self.assertTrue((root / "manifest.json").exists())
            ctx = Mock()
            ctx.Process.return_value = process
            with (
                patch.object(r.mp, "get_context", return_value=ctx),
                patch.object(os, "getpgid", return_value=77777),
                patch.object(os, "killpg") as kill,
            ):
                result = r.qualify(root, 23, allow_public_network=True)
            kill.assert_called_once()
            process.join.assert_any_call(timeout=120)
            process.join.assert_any_call(timeout=1)
            self.assertEqual(process.start.call_count, 1)
            self.assertTrue(result["timed_out"])
            self.assertFalse(result["study_started"])
            self.assertFalse(result["capture_ready"])

    def test_watchdog_never_signals_callers_process_group(self):
        import os
        from unittest.mock import Mock

        with tempfile.TemporaryDirectory() as d:
            process = Mock(pid=77777, exitcode=-9)
            process.is_alive.side_effect = [True, False]
            ctx = Mock()
            ctx.Process.return_value = process
            with (
                patch.object(r.mp, "get_context", return_value=ctx),
                patch.object(os, "getpgid", return_value=88888),
                patch.object(os, "killpg") as kill,
            ):
                r.qualify(Path(d) / "qualification", allow_public_network=True)
            kill.assert_not_called()
            process.kill.assert_called_once()


class ActivatedWorkerReplayTests(unittest.TestCase):
    def test_actual_positive_activation_and_first_miss_replay(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            inputs = synthetic_attempt(root, offset=8000000, feature_lag=8000000, inject_miss=True)
            for arm in r.POLICIES:
                result = audit.worker(root, arm, **inputs)
                self.assertEqual(len(result[0]), 1200)
            events, _, _, _, phases, feedback, _ = audit.worker(root, "execution_guarded", **inputs)
            self.assertTrue(phases[0]["applied"])
            self.assertEqual(len(feedback), 1)
            self.assertEqual(feedback[0]["reason"], "FUTURE_ONLY_ROLLBACK")
            rows = r.read_rows(root / "execution_guarded" / "worker.jsonl.gz")
            missing = [x for x in rows if x["kind"] != "deadline_feedback"]
            with patch.object(r, "read_rows", return_value=missing):
                with self.assertRaises(ValueError):
                    audit.worker(root, "execution_guarded", **inputs)


class AssessmentCompletionTests(unittest.TestCase):
    def test_actual_gate_validation_crossing_deadline_cannot_activate(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            inputs = synthetic_attempt(
                root, offset=8000000, feature_lag=8000000, assessment_delay=300000000
            )
            for arm in r.POLICIES:
                result = audit.worker(root, arm, **inputs)
                phase = result[4][0]
                self.assertGreaterEqual(phase["finished_ns"], inputs["proposal"]["activation_ns"])
                self.assertFalse(phase["applied"])
                self.assertFalse(phase["timely"])
                self.assertEqual(len(result[0]), 1200)

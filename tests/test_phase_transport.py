"""Full original calendars survive operational-control replay, without new observations."""

import base64
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from research.marketdata import phase_transport as r, phase_transport_audit as a
import test_phase_reconnect as fixture


def synthetic(root, policy="frozen"):
    fixture.EngineTests.setUpClass()
    f = fixture.EngineTests
    window = f.snapshot["received_ns"] + 1000000
    frozen = dict(
        window_start_ns=window,
        initial_offset_ns=0,
        anchors_ns={p: window - r.INTERVAL for p in r.POLICIES},
    )
    engine = r.Engine(f.meta, f.env, f.connections, window + 30000000000)
    raw = base64.b64decode(f.snapshot["payload_base64"])
    frames = []
    dispatch = []
    rows = []
    specs = []

    def wire(body, received, cid, started):
        fid = len(frames) + 1
        did = len(dispatch) + 1
        frames.append(
            dict(
                frame_id=fid,
                received_ns=received,
                connection_id=cid,
                payload_base64=base64.b64encode(body).decode(),
            )
        )
        engine.now = iter([started, started + 1, started + 2]).__next__
        event = engine.wire(body, received_ns=received, connection_id=cid)
        dispatch.append(
            dict(
                dispatch_id=did,
                event_type="wire",
                source_id=fid,
                accepted=list(r.POLICIES),
                dispatch_started_ns={p: started for p in r.POLICIES},
            )
        )
        rows.append(dict(kind="processed", frame_id=fid, dispatch_id=did, event=event))

    wire(raw, f.snapshot["received_ns"], f.connections["initial"], window - 100)
    for slot in range(1200):
        scheduled = window + slot * r.INTERVAL
        start = scheduled + 1
        if slot == 10:
            wire(
                b'{"event":"notice","code":"64008","msg":"upgrade"}',
                scheduled,
                f.connections["initial"],
                scheduled + 1,
            )
            for reason, cid, offset in [("DISCONNECT", None, 4), ("CONNECTED", "upgrade-new", 7)]:
                control = dict(
                    available_ns=scheduled + offset, reason=reason, connection_id=cid, era="initial"
                )
                engine.now = iter([scheduled + offset + 1, scheduled + offset + 2]).__next__
                event = engine.recover(control)
                did = len(dispatch) + 1
                dispatch.append(
                    dict(
                        dispatch_id=did,
                        event_type="transport",
                        source_id=len(specs) + 1,
                        accepted=list(r.POLICIES),
                        dispatch_started_ns={p: scheduled + offset for p in r.POLICIES},
                    )
                )
                specs.append(
                    dict(
                        era="initial",
                        reason=reason,
                        connection_id=cid,
                        lower=scheduled + offset,
                        upper=scheduled + offset,
                    )
                )
                rows.append(dict(kind="transport", dispatch_id=did, event=event))
            wire(raw, scheduled + 10, "upgrade-new", scheduled + 11)
            start = scheduled + 14
        if slot == 600:
            engine.now = iter([scheduled, scheduled + 1]).__next__
            rows.append(dict(kind="cutover", event=engine.cutover()))
            start = scheduled + 2
        engine.now = iter([start, start + 1]).__next__
        rows.append(
            dict(
                kind="decision",
                global_slot=slot,
                segment=slot // 200,
                event=engine.decision(slot % 200, scheduled),
            )
        )
    (root / policy).mkdir()
    journal = r.Journal(root / policy / "worker.jsonl.gz")
    for row in rows:
        journal.write(row)
    journal.close()
    (root / policy / "status.json").write_bytes(
        r.native.encoded(
            dict(
                anchor_ns=frozen["anchors_ns"][policy],
                outcome="COMPLETED",
                processed_frames=len(frames),
                processed_dispatches=len(dispatch),
            )
        )
    )
    return f, frozen, frames, dispatch, specs, rows


class ReplayTests(unittest.TestCase):
    def test_complete_1200_slot_calendar_and_snapshot_recovery_replay_exactly(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            f, s, frames, dispatch, specs, _ = synthetic(root)
            events, features, controls, status = a.worker(
                root, "frozen", f.meta, f.env, f.connections, s, frames, dispatch, {}, None, specs
            )
            self.assertEqual(len(events), 1200)
            self.assertEqual(events[0]["status"], "READY")
            self.assertEqual(events[10]["status"], "READY")
            self.assertTrue(all(e["status"] == "NO_VALID_FEATURE" for e in events[600:]))
            self.assertEqual(set(features), {1, 3})
            self.assertEqual(len(controls), 2)

    def test_forged_ready_or_future_transport_control_blocks_replay(self):
        for corrupt in ("ready", "control"):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                f, s, frames, dispatch, specs, rows = synthetic(root)
                if corrupt == "ready":
                    row = next(x for x in rows if x.get("global_slot") == 700)
                    row["event"]["status"] = "READY"
                else:
                    row = next(x for x in rows if x["kind"] == "transport")
                    row["event"]["control"]["available_ns"] += 1
                (root / "frozen/worker.jsonl.gz").unlink()
                journal = r.Journal(root / "frozen/worker.jsonl.gz")
                for row in rows:
                    journal.write(row)
                journal.close()
                with self.assertRaises(ValueError):
                    a.worker(
                        root,
                        "frozen",
                        f.meta,
                        f.env,
                        f.connections,
                        s,
                        frames,
                        dispatch,
                        {},
                        None,
                        specs,
                    )

    def test_handshake_forgeries_cannot_retry_denials_or_exceed_three_attempts(self):
        row = dict(
            kind="handshake",
            phase="INITIAL",
            attempt=0,
            started_ns=100,
            finished_ns=101,
            status="FAILED",
            error_class="WebSocketBadStatusException",
            http_status=403,
            retry_after_seconds=None,
            delay_seconds=1.0,
            retry=True,
            subscription_sent_ns=None,
        )
        with self.assertRaises(ValueError):
            a.handshake_check([row])
        row["retry"] = False
        row["delay_seconds"] = 0
        self.assertEqual(len(a.handshake_check([row])), 1)
        forged = deepcopy(row)
        forged["attempt"] = 3
        with self.assertRaises(ValueError):
            a.handshake_check([forged])

    def test_original_predictor_and_timing_contract_are_unchanged(self):
        self.assertEqual(r.PLAN["predictor"], r.prediction.PLAN)
        self.assertEqual(r.LIMITS, r.old.LIMITS)
        self.assertEqual(r.PLAN["metadata_age_limit_ns"], 30000000000)
        self.assertEqual(r.PLAN["feature_headroom_ns"], 10000000)
        self.assertEqual(r.PLAN["phase_activation_lead_ns"], 250000000)
        self.assertEqual(r.TOTAL_SLOTS, 1200)
        self.assertIn("blind abort", r.PLAN["engineering_abort"])


if __name__ == "__main__":
    unittest.main()

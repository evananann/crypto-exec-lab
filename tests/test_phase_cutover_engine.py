"""The same queued prefix computes identically across a decision blackout."""

import base64
from copy import deepcopy
import unittest

from research.marketdata import phase_cutover_engine as r
import test_phase_reconnect as f


class BoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        f.EngineTests.setUpClass()
        cls.f = f.EngineTests

    def engine(self):
        q = self.f
        return r.Engine(q.meta, q.env, q.connections, q.cutover_ns)

    def wire(self, e, frame, start, cid=None):
        e.now = iter([start, start + 1, start + 2]).__next__
        return e.wire(
            base64.b64decode(frame["payload_base64"]),
            received_ns=frame["received_ns"],
            connection_id=cid or self.f.connections["initial"],
        )

    def cut(self, e, start=None):
        t = self.f.cutover_ns if start is None else start
        e.now = iter([t, t + 1]).__next__
        return e.cutover()

    def test_snapshot_processed_either_side_of_cutover_has_identical_values(self):
        a, b = self.engine(), self.engine()
        t = self.f.cutover_ns
        early = self.wire(a, self.f.snapshot, t - 10)
        self.cut(a)
        self.cut(b)
        late = self.wire(b, self.f.snapshot, t + 2)
        self.assertEqual(early["feature_packet"]["values"], late["feature_packet"]["values"])
        self.assertTrue(early["decision_eligible"])
        self.assertFalse(late["decision_eligible"])
        self.assertIsNone(a.packet)
        self.assertIsNone(b.packet)
        for e in (a, b):
            e.now = iter([t + 100, t + 101]).__next__
            self.assertNotEqual(e.decision(0, t)["status"], "READY")

    def test_computation_crossing_boundary_cannot_populate_cache(self):
        e = self.engine()
        t = self.f.cutover_ns
        e.now = iter([t - 1, t + 1, t + 2]).__next__
        event = e.wire(
            base64.b64decode(self.f.snapshot["payload_base64"]),
            received_ns=self.f.snapshot["received_ns"],
            connection_id=self.f.connections["initial"],
        )
        self.assertIsNotNone(event["feature_packet"])
        self.assertFalse(event["decision_eligible"])
        self.assertIsNone(e.packet)

    def control(self, e, reason, cid, available, start, era="post"):
        e.now = iter([start, start + 1]).__next__
        return e.recover(dict(reason=reason, connection_id=cid, available_ns=available, era=era))

    def test_fifo_retirement_new_snapshot_and_retired_skip_preserve_new_packet(self):
        e = self.engine()
        t = self.f.cutover_ns
        self.wire(e, self.f.snapshot, t - 10)
        self.cut(e)
        self.control(e, "DISCONNECT", None, t, t + 2)
        self.control(e, "CONNECTED", self.f.connections["reconnected"], t + 4, t + 5)
        frame = deepcopy(self.f.snapshot)
        frame["received_ns"] = t + 7
        self.wire(e, frame, t + 8, self.f.connections["reconnected"])
        packet = e.packet
        self.assertIsNotNone(packet)
        frame["received_ns"] = t + 11
        skip = self.wire(e, frame, t + 12)
        self.assertEqual(skip["receipt"]["status"], "DISCONNECTED_SKIP")
        self.assertIs(e.packet, packet)
        e.now = iter([t + 15, t + 16]).__next__
        self.assertEqual(e.decision(0, t)["status"], "READY")

    def test_preboundary_initial_control_uses_source_time_on_both_workers(self):
        a, b = self.engine(), self.engine()
        t = self.f.cutover_ns
        early = self.control(a, "CONNECTED", "replacement", t - 100, t - 90, "initial")
        self.cut(a)
        self.cut(b)
        late = self.control(b, "CONNECTED", "replacement", t - 100, t + 2, "initial")
        self.assertEqual(early["ignored"], late["ignored"])
        self.assertEqual(a.active_connection, b.active_connection)
        self.assertEqual(a.post_ids, set())
        self.assertEqual(b.post_ids, set())

    def test_late_initial_recovery_cannot_become_post_generation(self):
        e = self.engine()
        t = self.f.cutover_ns
        self.cut(e)
        self.assertTrue(
            self.control(e, "CONNECTED", "late-initial", t, t + 2, "initial")["ignored"]
        )
        self.assertNotIn("late-initial", e.post_ids)
        self.assertIn("late-initial", e.retired)


if __name__ == "__main__":
    unittest.main()

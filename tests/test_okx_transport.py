"""Finite public reconnects never bypass denials, leak headers, or refresh quotes."""

import base64
from copy import deepcopy
import unittest
from unittest.mock import Mock
from websocket import WebSocketBadStatusException

from research.marketdata import okx_transport as t, phase_transport as r
import test_phase_reconnect as fixture


class HandshakeTests(unittest.TestCase):
    def run_open(self, errors, deadline=None):
        journal = Mock()
        clock = iter(range(1000000000, 30000000000, 100000000)).__next__
        socket = Mock()
        factory = Mock(side_effect=[*errors, socket])
        wait = Mock()
        result = t.connect(
            factory, journal, phase="TEST", deadline_ns=deadline, now=clock, wait=wait
        )
        return result, factory, wait, [c.args[0] for c in journal.write.call_args_list]

    def error(self, status, headers=None):
        return WebSocketBadStatusException(
            "SENSITIVE DO NOT LOG",
            status_code=status,
            resp_headers=headers or {"set-cookie": "SECRET"},
        )

    def test_retryable_handshake_then_success_has_bounded_backoff(self):
        result, factory, wait, rows = self.run_open(
            [self.error(503), self.error(429, {"retry-after": "2"})]
        )
        self.assertIsNotNone(result)
        self.assertEqual(factory.call_count, 3)
        self.assertEqual([x.args[0] for x in wait.call_args_list], [1.0, 2.0])
        self.assertEqual([x["http_status"] for x in rows], [503, 429, None])
        self.assertNotIn("SECRET", str(rows))
        self.assertNotIn("SENSITIVE", str(rows))

    def test_authorization_denial_never_retries_or_switches_endpoint(self):
        for status in (401, 403, 404):
            result, factory, wait, rows = self.run_open([self.error(status)])
            self.assertIsNone(result)
            self.assertEqual(factory.call_count, 1)
            self.assertFalse(wait.called)
            self.assertFalse(rows[0]["retry"])
            self.assertEqual(factory.call_args.args[0], r.LIMITS["endpoint"])

    def test_maximum_attempts_and_long_retry_after_are_terminal(self):
        result, factory, wait, rows = self.run_open([self.error(503)] * 3)
        self.assertIsNone(result)
        self.assertEqual(len(rows), 3)
        for header in ("30", "Wed, 30 Dec 2026 00:00:00 GMT", "garbage"):
            result, factory, wait, rows = self.run_open([self.error(429, {"Retry-After": header})])
            self.assertIsNone(result)
            self.assertEqual(factory.call_count, 1)

    def test_no_handshake_or_retry_can_start_after_deadline(self):
        result, factory, wait, rows = self.run_open([], deadline=0)
        self.assertIsNone(result)
        self.assertFalse(factory.called)
        self.assertEqual(rows, [])
        result, factory, wait, rows = self.run_open([self.error(503)], deadline=1400000000)
        self.assertIsNone(result)
        self.assertEqual(factory.call_count, 1)
        self.assertFalse(wait.called)

    def test_upgrade_classifier_is_strict_and_never_accepts_a_quote(self):
        self.assertTrue(
            t.upgrade(
                r.native.encoded(dict(event="notice", code="64008", msg="upgrade", connId="public"))
            )
        )
        self.assertFalse(t.upgrade(b'{"event":"subscribe"}'))
        self.assertFalse(t.upgrade(b'{"action":"update"}'))
        for value in (
            dict(event="notice", code="999", msg="x"),
            dict(event="notice", code="64008", msg=None),
            dict(event="notice", code="64008", msg="x", data=[]),
        ):
            with self.assertRaises(ValueError):
                t.upgrade(r.native.encoded(value))


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.EngineTests.setUpClass()
        f = fixture.EngineTests
        cls.meta, cls.env, cls.connections, cls.snapshot, cls.cutover_ns = (
            f.meta,
            f.env,
            f.connections,
            f.snapshot,
            f.cutover_ns,
        )

    def seeded(self):
        e = r.Engine(deepcopy(self.meta), self.env, self.connections, self.cutover_ns)
        ts = self.snapshot["received_ns"]
        e.now = iter([ts + 1, ts + 2, ts + 3]).__next__
        e.wire(
            base64.b64decode(self.snapshot["payload_base64"]),
            received_ns=ts,
            connection_id=self.connections["initial"],
        )
        return e, ts

    def test_notice_clears_cache_and_book_without_becoming_feature(self):
        e, ts = self.seeded()
        ts += 1000000
        e.now = iter([ts + 1, ts + 2, ts + 3]).__next__
        event = e.wire(
            b'{"event":"notice","code":"64008","msg":"upgrade"}',
            received_ns=ts,
            connection_id=self.connections["initial"],
        )
        self.assertEqual(event["receipt"]["status"], "UPGRADE_NOTICE")
        self.assertIsNone(event["feature_packet"])
        self.assertIsNone(e.packet)
        self.assertIsNone(e.decoder.view(cutoff_ns=ts + 4, max_age_ns=2**63 - 1))
        e.now = iter([ts + 4, ts + 5]).__next__
        self.assertEqual(e.decision(0, ts + 4)["status"], "NO_VALID_FEATURE")

    def test_recovery_requires_new_generation_and_snapshot(self):
        e, ts = self.seeded()
        ts += 1000000
        for reason, cid in [("DISCONNECT", None), ("CONNECTED", "new-upgrade-generation")]:
            e.now = iter([ts + 1, ts + 2]).__next__
            e.recover(dict(available_ns=ts, connection_id=cid, era="initial", reason=reason))
            ts += 1000000
        self.assertIsNone(e.packet)
        e.now = iter([ts + 1, ts + 2, ts + 3]).__next__
        event = e.wire(
            base64.b64decode(self.snapshot["payload_base64"]),
            received_ns=ts,
            connection_id="new-upgrade-generation",
        )
        self.assertEqual(event["receipt"]["status"], "APPLIED")
        e.now = iter([ts + 4, ts + 5]).__next__
        self.assertEqual(e.decision(0, ts + 4)["status"], "READY")
        e.now = iter([ts + 6, ts + 7]).__next__
        with self.assertRaises(ValueError):
            e.recover(
                dict(
                    available_ns=ts,
                    connection_id="new-upgrade-generation",
                    era="initial",
                    reason="CONNECTED",
                )
            )

    def test_post_cutover_cannot_use_initial_generation(self):
        e, ts = self.seeded()
        e.now = iter([self.cutover_ns, self.cutover_ns + 1]).__next__
        e.cutover()
        e.now = iter([self.cutover_ns + 2, self.cutover_ns + 3, self.cutover_ns + 4]).__next__
        event = e.wire(
            base64.b64decode(self.snapshot["payload_base64"]),
            received_ns=ts + 1,
            connection_id=self.connections["initial"],
        )
        self.assertEqual(event["receipt"]["status"], "DISCONNECTED_SKIP")
        self.assertIsNone(e.packet)

    def test_late_initial_recovery_cannot_restore_a_retired_era(self):
        e, ts = self.seeded()
        e.now = iter([self.cutover_ns, self.cutover_ns + 1]).__next__
        e.cutover()
        e.now = iter([self.cutover_ns + 2, self.cutover_ns + 3]).__next__
        result = e.recover(
            dict(available_ns=ts, connection_id="late-initial", era="initial", reason="CONNECTED")
        )
        self.assertTrue(result["ignored"])
        self.assertEqual(e.active_connection, self.connections["reconnected"])
        self.assertIn("late-initial", e.retired)

    def test_post_generation_is_not_usable_before_connection_control(self):
        e, ts = self.seeded()
        e.now = iter([self.cutover_ns, self.cutover_ns + 1]).__next__
        e.cutover()
        e.now = iter([self.cutover_ns + 2, self.cutover_ns + 3, self.cutover_ns + 4]).__next__
        with self.assertRaises(ValueError):
            e.wire(
                base64.b64decode(self.snapshot["payload_base64"]),
                received_ns=ts + 1,
                connection_id=self.connections["reconnected"],
            )

    def test_planned_cutover_disconnect_does_not_retire_the_reserved_id(self):
        e, ts = self.seeded()
        e.now = iter([self.cutover_ns, self.cutover_ns + 1]).__next__
        e.cutover()
        for i, (reason, cid) in enumerate(
            [("DISCONNECT", None), ("CONNECTED", self.connections["reconnected"])]
        ):
            now = self.cutover_ns + 10 + i * 10
            e.now = iter([now, now + 1]).__next__
            e.recover(dict(available_ns=now, connection_id=cid, era="post", reason=reason))
        self.assertEqual(e.active_connection, self.connections["reconnected"])
        self.assertNotIn(e.active_connection, e.retired)
        received = self.cutover_ns + 100
        e.now = iter([received + 1, received + 2, received + 3]).__next__
        event = e.wire(
            base64.b64decode(self.snapshot["payload_base64"]),
            received_ns=received,
            connection_id=self.connections["reconnected"],
        )
        self.assertEqual(event["receipt"]["status"], "APPLIED")

    def test_ready_still_obeys_original_five_and_twenty_ms_gates(self):
        e, ts = self.seeded()
        e.now = iter([ts + 20000001, ts + 20000002]).__next__
        self.assertEqual(e.decision(0, ts + 20000000)["status"], "STALE_FEATURE")
        e, ts = self.seeded()
        e.now = iter([ts + 6000000, ts + 6000001]).__next__
        self.assertEqual(e.decision(0, ts)["status"], "MISSED_SLOT")


if __name__ == "__main__":
    unittest.main()

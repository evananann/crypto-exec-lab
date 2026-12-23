"""Known-truth features, measured delivery boundaries and full-calendar recovery."""

from contextlib import redirect_stdout
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal as D
from fractions import Fraction as F
import io
import json
from pathlib import Path
import random
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from research.marketdata import l2, l2_features as features, okx_books as native
from research.marketdata import okx_shadow as shadow, okx_shadow_report as report


def metadata():
    return l2.decode(native.DEMO.read_bytes())["metadata_response"]


def frame(seq=10, prev=-1, action="snapshot", depth=10):
    return dict(
        arg=dict(channel="books", instId="BTC-USDT-SWAP"),
        action=action,
        data=[
            dict(
                seqId=seq,
                prevSeqId=prev,
                ts="1700000000000",
                checksum=0,
                bids=[[str(D("100.0") - D(".1") * i), "2", "0", "1"] for i in range(depth)],
                asks=[[str(D("100.1") + D(".1") * i), "4", "0", "1"] for i in range(depth)],
            )
        ],
    )


def clock(engine, *values):
    engine.now = iter(values).__next__


def ready(depth=10):
    engine = shadow.Engine(metadata(), dict(clock_id="fixture-clock", available_ns=10))
    clock(engine, 100, 110, 120)
    row = engine.wire(native.encoded(frame(depth=depth)), received_ns=90, connection_id="c1")
    assert row["receipt"]["status"] == "APPLIED"
    return engine


class FeatureTests(unittest.TestCase):
    def test_known_truth_exact_btc_units_and_microprice(self):
        packet = ready().packet
        values = packet["values"]
        self.assertEqual(F(*map(int, values["midpoint_usdt_per_btc"])), F(2001, 20))
        self.assertEqual(F(*map(int, values["microprice_usdt_per_btc"])), F(3001, 30))
        for depth in ["1", "5", "10"]:
            self.assertEqual(values["imbalance"][depth], ["-1", "3"])
        self.assertLess(F(*map(int, values["microprice_offset_bps"])), 0)

    def test_independent_random_book_oracle(self):
        rng = random.Random(33)
        for _ in range(60):
            bids = tuple((D(100) - D(".1") * i, D(rng.randrange(1, 100)) / 100) for i in range(10))
            asks = tuple(
                (D("100.1") + D(".1") * i, D(rng.randrange(1, 100)) / 100) for i in range(10)
            )
            view = l2.View("fixture", "BTC-USDT-SWAP", "BTC", "clock", "c1", 0, 10, bids, asks)
            v = features.compute(view)
            for depth in [1, 5, 10]:
                b = sum(F(q) for p, q in bids[:depth])
                a = sum(F(q) for p, q in asks[:depth])
                self.assertEqual(F(*map(int, v["imbalance"][str(depth)])), (b - a) / (b + a))
            b, qb = map(F, bids[0])
            a, qa = map(F, asks[0])
            self.assertEqual(
                F(*map(int, v["microprice_usdt_per_btc"])), (a * qb + b * qa) / (qb + qa)
            )

    def test_missing_depth_not_padded(self):
        values = ready(1).packet["values"]
        self.assertIsNone(values["imbalance"]["5"])
        self.assertIsNone(values["imbalance"]["10"])
        self.assertEqual(values["imbalance"]["1"], ["-1", "3"])

    def test_malformed_view_units_order_and_crossed_book_rejected(self):
        view = l2.View(
            "fixture",
            "BTC-USDT-SWAP",
            "BTC",
            "clock",
            "c1",
            0,
            10,
            ((D(100), D(1)),),
            ((D(101), D(2)),),
        )
        for bad in [
            replace(view, quantity_unit="contracts"),
            replace(view, asks=((D(99), D(2)),)),
            replace(view, bids=((D(100), D(0)),)),
            replace(view, bids=((D(99), D(1)), (D(100), D(1)))),
        ]:
            with self.assertRaises(ValueError):
                features.compute(bad)

    def test_quantiles_are_nearest_rank_and_empty_is_unavailable(self):
        self.assertEqual(shadow.distribution(list(range(1, 101)))["p95"], 95)
        self.assertIsNone(shadow.distribution([])["p99"])


class TimingTests(unittest.TestCase):
    def decision(self, engine, start=200, end=210, scheduled=200):
        clock(engine, start, end)
        return engine.decision(0, scheduled)

    def test_ready_observed_before_selection_no_order(self):
        r = self.decision(ready())
        self.assertEqual(r["status"], "READY")
        self.assertEqual(r["action"], "NO_ORDER")
        self.assertLess(r["candidate_completed_ns"], r["started_ns"])
        self.assertIsNotNone(r["selected_feature_event_id"])

    def test_equal_completion_time_is_not_ready(self):
        r = self.decision(ready(), 120, 121, 120)
        self.assertEqual(r["status"], "FEATURE_NOT_READY")
        self.assertIsNone(r["values"])

    def test_late_start_cannot_select_fresh_feature(self):
        r = self.decision(ready(), 5000201, 5000202, 200)
        self.assertEqual(r["status"], "MISSED_SLOT")
        self.assertIsNone(r["values"])

    def test_late_finish_invalidates_early_start(self):
        r = self.decision(ready(), 200, 5000201, 200)
        self.assertEqual(r["status"], "MISSED_SLOT")
        self.assertIsNone(r["selected_feature_event_id"])

    def test_stale_at_start(self):
        start = 90 + shadow.PLAN["maximum_feature_age_ns"] + 1
        r = self.decision(ready(), start, start + 1, start)
        self.assertEqual(r["status"], "STALE_FEATURE")

    def test_stale_at_finish_invalidates_start_ready(self):
        start = 90 + shadow.PLAN["maximum_feature_age_ns"] - 1
        r = self.decision(ready(), start, start + 2, start)
        self.assertEqual(r["status"], "STALE_FEATURE")
        self.assertIsNone(r["values"])

    def test_exact_age_boundary_is_admitted(self):
        end = 90 + shadow.PLAN["maximum_feature_age_ns"]
        r = self.decision(ready(), end - 1, end, end - 1)
        self.assertEqual(r["status"], "READY")

    def test_missing_depth_is_explicit_fallback(self):
        self.assertEqual(self.decision(ready(1))["status"], "INSUFFICIENT_DEPTH")

    def test_cold_start_is_explicit(self):
        engine = shadow.Engine(metadata(), dict(clock_id="fixture", available_ns=10))
        self.assertEqual(self.decision(engine)["status"], "NO_VALID_FEATURE")

    def test_heartbeat_and_duplicate_never_refresh_packet_age(self):
        for value in [frame(), frame(10, 10, "update", 0)]:
            engine = ready()
            old = deepcopy(engine.packet)
            clock(engine, 200, 210, 220)
            row = engine.wire(native.encoded(value), received_ns=190, connection_id="c1")
            self.assertIn(row["receipt"]["status"], ["DUPLICATE", "HEARTBEAT"])
            self.assertEqual(engine.packet, old)

    def test_rejection_clears_old_feature_and_retains_payload(self):
        for raw in [b"{", native.encoded(frame(12, 999, "update"))]:
            engine = ready()
            clock(engine, 200, 210, 220)
            r = engine.wire(raw, received_ns=190, connection_id="c1")
            self.assertEqual(r["receipt"]["status"], "REJECTED")
            self.assertIsNotNone(r["payload_base64"])
            self.assertIsNone(engine.packet)

    def test_reconnect_requires_snapshot_then_can_recover(self):
        engine = ready()
        clock(engine, 200, 210, 220)
        row = engine.wire(
            native.encoded(frame(11, 10, "update")), received_ns=190, connection_id="c2"
        )
        self.assertEqual(row["receipt"]["status"], "REJECTED")
        clock(engine, 300, 310, 320)
        row = engine.wire(native.encoded(frame()), received_ns=290, connection_id="c2")
        self.assertEqual(row["receipt"]["status"], "APPLIED")

    def test_invalid_timing_and_slot_types_block(self):
        for slot, scheduled in [(False, 200), (200, 200), (0, 200.0)]:
            engine = ready()
            clock(engine, 200, 210)
            with self.assertRaises(ValueError):
                engine.decision(slot, scheduled)
        engine = ready()
        clock(engine, 130, 140, 150)
        with self.assertRaises(ValueError):
            engine.wire(b"{}", received_ns=100, connection_id="c1")


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def source(self):
        target = self.root / "probe"
        shutil.copytree(report.PUBLICATION / "source/probe", target)
        return target

    def rows(self, path):
        return [json.loads(x) for x in (path / "journal.jsonl").read_bytes().splitlines()]

    def save(self, path, rows):
        (path / "journal.jsonl").write_bytes(b"".join(native.encoded(r) + b"\n" for r in rows))

    def test_observed_calendar_and_qualification_limits(self):
        r = report.verify(report.PUBLICATION)
        self.assertEqual(r["scheduled_opportunities"], 200)
        self.assertEqual(
            r["decision_status_counts"],
            dict(MISSED_SLOT=27, NO_VALID_FEATURE=11, READY=6, STALE_FEATURE=156),
        )
        self.assertEqual(r["computed_feature_packets"], 90)
        self.assertEqual(r["wire_frames"], 91)
        self.assertEqual(r["clock_diagnostics"], dict(samples=2, ntp_available_samples=0))
        self.assertTrue(r["local_feature_delivery_observed"])
        for key in [
            "clocks_qualified",
            "cross_venue_delivery_observed",
            "independent_holdout",
            "statistical_inference_performed",
            "deployment_authorized",
        ]:
            self.assertIs(r[key], False)
        self.assertEqual(r["account_actions"], 0)

    def test_deleted_decision_cannot_disappear_from_denominator(self):
        path = self.source()
        rows = self.rows(path)
        rows.pop(next(i for i, r in enumerate(rows) if r["kind"] == "decision"))
        self.save(path, rows)
        with self.assertRaises(ValueError):
            shadow.inspect(path)

    def test_changed_values_or_false_ready_status_are_recomputed(self):
        for field, value in [("status", "READY"), ("action", "BUY"), ("slot", False)]:
            path = self.root / field
            shutil.copytree(report.PUBLICATION / "source/probe", path)
            rows = self.rows(path)
            r = next(r for r in rows if r["kind"] == "decision" and r["status"] != "READY")
            r[field] = value
            self.save(path, rows)
            with self.assertRaises(ValueError):
                shadow.inspect(path)

    def test_json_numeric_types_are_strict(self):
        path = self.source()
        rows = self.rows(path)
        r = next(r for r in rows if r["kind"] == "decision")
        r["scheduled_ns"] = float(r["scheduled_ns"])
        self.save(path, rows)
        with self.assertRaises(ValueError):
            shadow.inspect(path)

    def test_feature_arithmetic_is_recomputed_from_wire(self):
        path = self.source()
        rows = self.rows(path)
        r = next(r for r in rows if r["kind"] == "wire" and r["feature_packet"])
        r["feature_packet"]["values"]["imbalance"]["10"] = ["0", "1"]
        self.save(path, rows)
        with self.assertRaises(ValueError):
            shadow.inspect(path)

    def test_interruption_retains_unobserved_suffix(self):
        path = self.source()
        rows = self.rows(path)
        prefix = []
        for r in rows:
            if r["kind"] == "decision" and r["slot"] == 20:
                break
            prefix.append(r)
        state = json.loads((path / "status.json").read_bytes())
        state.update(outcome="RETAINED_FAILURE", failure_class="FixtureFailure")
        (path / "status.json").write_bytes(native.encoded(state))
        prefix += [
            shadow.unobserved(i, state["anchor_ns"] + (i + 1) * shadow.PLAN["interval_ns"])
            for i in range(20, 200)
        ]
        self.save(path, prefix)
        r = shadow.inspect(path)
        self.assertEqual(r["scheduled_opportunities"], 200)
        self.assertEqual(r["decision_status_counts"]["NOT_OBSERVED"], 180)
        self.assertEqual(r["finding"], "RETAINED_CAPTURE_FAILURE")

    def test_wrong_clock_unknown_file_symlink_block(self):
        path = self.source()
        state = json.loads((path / "status.json").read_bytes())
        state["clock_id"] = "wrong"
        (path / "status.json").write_bytes(native.encoded(state))
        with self.assertRaises(ValueError):
            shadow.inspect(path)
        (path / "surprise").write_text("")
        with self.assertRaises(ValueError):
            shadow.inspect(path)

    def test_original_pin_and_claim_tampering_block(self):
        for field, value in [("deployment_authorized", True), ("scheduled_opportunities", 6)]:
            path = self.root / field
            shutil.copytree(report.PUBLICATION, path)
            r = json.loads((path / "result.json").read_bytes())
            r[field] = value
            (path / "result.json").write_bytes(native.encoded(r))
            with self.assertRaises(ValueError):
                report.verify(path)

    def test_cli_does_not_expose_private_paths(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = report.main(["verify", "--out", str(self.root / "private-token")])
        self.assertEqual(code, 2)
        self.assertNotIn("private-token", out.getvalue())

    def test_metadata_failure_retained_without_credentials_or_retry(self):
        path = self.root / "failed"
        with patch.object(
            shadow,
            "urlopen",
            side_effect=HTTPError("private-token", 403, "private-token", None, None),
        ) as request:
            shadow.capture(path)
        self.assertEqual(request.call_count, 1)
        r = shadow.inspect(path)
        self.assertEqual(r["finding"], "METADATA_PREFLIGHT_FAILED")
        self.assertEqual(r["unstarted_slots"], 200)
        self.assertNotIn("private-token", (path / "preflight.json").read_text())
        with self.assertRaises(ValueError):
            shadow.capture(path)

    def test_driver_uses_public_subscription_and_stops(self):
        from websocket import WebSocketTimeoutException

        path = self.root / "driver"
        ticks = iter(range(1000000000, 30000000000, 1000000))
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = 200
        response.read.return_value = native.encoded(metadata())
        ws = MagicMock()
        events = iter(
            [
                native.encoded(
                    dict(event="subscribe", arg=dict(channel="books", instId="BTC-USDT-SWAP"))
                ),
                native.encoded(frame()),
            ]
        )

        def receive():
            try:
                return next(events)
            except StopIteration:
                raise WebSocketTimeoutException() from None

        ws.recv.side_effect = receive
        with (
            patch.object(shadow, "urlopen", return_value=response),
            patch.object(shadow.time, "monotonic_ns", side_effect=lambda: next(ticks)),
            patch.object(shadow, "ClockTelemetry"),
            patch("websocket.create_connection", return_value=ws),
        ):
            shadow.capture(path)
        rows = self.rows(path)
        decisions = [r for r in rows if r["kind"] in ("decision", "unobserved")]
        self.assertEqual(len(decisions), 200)
        self.assertTrue(all(r["action"] == "NO_ORDER" for r in decisions))
        ws.send.assert_called_once_with(
            json.dumps(shadow.source.PROFILE["feeds"][0]["subscribe"][0])
        )
        ws.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()

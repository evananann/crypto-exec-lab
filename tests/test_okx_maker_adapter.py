"""Native payload translation without fabricated clocks, identities or cancellations."""

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, maker_lifecycle, okx_maker_adapter as adapter

EXAMPLE = core.ROOT / "research/bot/examples/okx-maker-native-synthetic.json"


def source():
    return json.loads(EXAMPLE.read_text())


def first(value, kind):
    return next(r for r in value["events"] if r["kind"] == kind)


def reindex(out):
    (out / "checksums.json").write_bytes(
        core.encoded(
            {
                str(p.relative_to(out)): core.sha(p)
                for p in out.rglob("*")
                if p.is_file() and p != out / "checksums.json"
            }
        )
    )


class NativeMakerAdapterTests(unittest.TestCase):
    def test_published_native_conversion_stays_synthetic_and_reproducible(self):
        result = adapter.verify(
            core.ROOT / "reports/native_maker_adapter_20261205/synthetic-run", EXAMPLE
        )
        self.assertEqual(result["evidence_kind"], "synthetic")
        self.assertEqual(result["status"], "NATIVE_FIELDS_NORMALIZED")
        self.assertFalse(result["economic_value_established"])
        self.assertEqual(result["new_observations_acquired"], 0)

    def test_native_fields_original_receipt_times_and_source_links(self):
        raw = source()
        normalized, links, summary = adapter.convert(raw)
        result = maker_lifecycle.evaluate(normalized)
        self.assertEqual(summary["status"], "NATIVE_FIELDS_NORMALIZED")
        self.assertEqual(result["unique_fills"], 2)
        self.assertEqual(result["duplicate_fill_reports"], 1)
        self.assertEqual(result["fill_notifications_after_cancel_response"], 1)
        self.assertEqual(result["aggregates"]["filled_btc"], "0.02")
        self.assertEqual(len(links), len(normalized["events"]))
        for event, link in zip(normalized["events"], links):
            original = raw["events"][link["source_event_1based"] - 1]
            self.assertEqual(event["local_ns"], original["local_ns"])
            if event["kind"] == "fill":
                native = original["response"]["data"][link["response_item_1based"] - 1]
                self.assertEqual(event["venue_time_ms"], int(native["fillTime"]))
                self.assertNotEqual(event["venue_time_ms"], int(native["ts"]))
        output = json.dumps([normalized, links, summary])
        for secret_id in (
            "makerClientA",
            "makerClientB",
            "syntheticNativeOnly",
            "syntheticBillOnly",
        ):
            self.assertNotIn(secret_id, output)
        self.assertFalse(summary["native_source_authenticated"])
        self.assertFalse(summary["economic_value_established"])
        self.assertEqual(summary["orders_submitted"], 0)

    def test_global_success_does_not_override_failed_per_order_code(self):
        raw = source()
        first(raw, "order_receive")["response"]["data"][0]["sCode"] = "51008"
        # A cancel by client ID does not borrow an unconfirmed venue ID.
        del first(raw, "cancel_send")["data"]["ordId"]
        normalized, _, summary = adapter.convert(raw)
        self.assertEqual(summary["status"], "NORMALIZED_INCOMPLETE_LIFECYCLE")
        self.assertEqual(summary["counters"]["unresolved_order_responses"], 1)
        result = maker_lifecycle.evaluate(normalized)
        self.assertEqual(result["declared_orders"], 2)
        self.assertEqual(result["missing_evidence"]["missing_ack_orders"], 1)
        self.assertIsNone(result["aggregates"])

    def test_timeout_and_non_success_cancel_response_remain_unresolved(self):
        for status in (200, 400, 504):
            raw = source()
            response = first(raw, "cancel_receive")
            response.update(http_status=status, response=dict(code="50004", data=[], msg="timeout"))
            normalized, _, summary = adapter.convert(raw)
            self.assertEqual(summary["counters"]["unresolved_cancel_responses"], 1)
            result = maker_lifecycle.evaluate(normalized)
            self.assertEqual(result["missing_evidence"]["unresolved_cancel_requests"], 1)
            self.assertIsNone(result["aggregates"])

    def test_cancel_acceptance_never_creates_a_terminal_cancellation(self):
        raw = source()
        raw["events"] = [
            r
            for r in raw["events"]
            if not (
                r["kind"] == "order_snapshot"
                and r["response"]["data"][0]["clOrdId"] == "makerClientA"
            )
        ]
        normalized, _, summary = adapter.convert(raw)
        self.assertEqual(summary["status"], "NORMALIZED_INCOMPLETE_LIFECYCLE")
        self.assertEqual(
            maker_lifecycle.evaluate(normalized)["missing_evidence"]["missing_terminal_orders"], 1
        )

    def test_venue_client_identity_conflicts_are_not_silently_filtered(self):
        for kind, changes in (
            ("order_receive", dict(clOrdId="undeclaredClient")),
            ("fills_snapshot", dict(clOrdId="makerClientB")),
            ("fills_snapshot", dict(ordId="9999")),
        ):
            raw = source()
            first(raw, kind)["response"]["data"][0].update(changes)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                adapter.convert(raw)

    def test_fill_data_generation_time_cannot_replace_missing_trade_time(self):
        raw = source()
        del first(raw, "fills_snapshot")["response"]["data"][0]["fillTime"]
        with self.assertRaises(KeyError):
            adapter.convert(raw)

    def test_metadata_no_multiplier_default_and_no_future_availability(self):
        raw = source()
        raw["instrument_response"]["data"][0]["ctMult"] = ""
        with self.assertRaises(ValueError):
            adapter.convert(raw)
        raw = source()
        raw["instrument_received_ns"] = raw["events"][0]["local_ns"] + 1
        with self.assertRaises(ValueError):
            adapter.convert(raw)

    def test_order_history_without_local_capture_clocks_is_not_reconstructed(self):
        with self.assertRaises(ValueError):
            adapter.convert(dict(code="0", data=[dict(cTime="1000", uTime="2000", state="filled")]))
        raw = source()
        raw["events"][1]["local_ns"] = raw["events"][0]["local_ns"] - 1
        with self.assertRaises(ValueError):
            adapter.convert(raw)

    def test_normalized_session_tokens_do_not_merge_different_captures(self):
        raw = source()
        left, _, _ = adapter.convert(raw)
        raw["session_id"] = "anotherPrivateSession"
        right, _, _ = adapter.convert(raw)
        self.assertNotEqual(left["session_id"], right["session_id"])
        self.assertEqual(left["session_id"], adapter.convert(source())[0]["session_id"])

    def test_repeated_terminal_snapshot_is_checked_and_counted(self):
        raw = source()
        original = first(raw, "order_snapshot")
        index = raw["events"].index(original)
        raw["events"].insert(index + 1, deepcopy(original))
        _, _, summary = adapter.convert(raw)
        self.assertEqual(summary["counters"]["duplicate_terminal_snapshots"], 1)
        raw["events"][index + 1]["response"]["data"][0]["accFillSz"] = "0"
        with self.assertRaises(ValueError):
            adapter.convert(raw)

    def test_source_record_paths_bounds_and_trade_constraints(self):
        for change in (
            dict(path="/api/v5/account/balance"),
            dict(kind="unknown"),
            dict(local_ns=True),
        ):
            raw = source()
            raw["events"][0].update(change)
            with self.assertRaises(ValueError):
                adapter.convert(raw)
        raw = source()
        first(raw, "order_send")["data"]["ordType"] = "ioc"
        with self.assertRaises(ValueError):
            adapter.convert(raw)

    def test_observed_outputs_stay_outside_the_public_repository(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            raw = source()
            raw["evidence_kind"] = "user_supplied"
            path = root / "private.json"
            path.write_bytes(core.encoded(raw))
            repo = root / "repo"
            repo.mkdir()
            with patch.object(core, "ROOT", repo):
                with self.assertRaises(ValueError):
                    adapter.run(path, repo / "bad-output")
                self.assertFalse((repo / "bad-output").exists())
                with patch("socket.socket.connect", side_effect=AssertionError("network")):
                    result = adapter.run(path, root / "private-output")
                self.assertEqual(result["status"], "NATIVE_FIELDS_NORMALIZED")

    def test_saved_conversion_replays_raw_source_and_rejects_reindexed_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("bundle.json", "links.json", "report.html"):
                out = root / name.replace(".", "-")
                result = adapter.run(EXAMPLE, out)
                self.assertEqual(adapter.verify(out, EXAMPLE), result)
                if name == "bundle.json":
                    data = json.loads((out / name).read_text())
                    data["events"][0]["px"] = "1"
                    (out / name).write_bytes(core.encoded(data))
                elif name == "links.json":
                    data = json.loads((out / name).read_text())
                    data[0]["source_event_1based"] = 10
                    (out / name).write_bytes(core.encoded(data))
                else:
                    (out / name).write_text("Fabricated maker value")
                reindex(out)
                with self.assertRaises(ValueError):
                    adapter.verify(out, EXAMPLE)

    def test_logically_invalid_native_capture_keeps_a_failure_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            raw = source()
            first(raw, "fills_snapshot")["response"]["data"][0]["execType"] = "T"
            path = root / "bad.json"
            path.write_bytes(core.encoded(raw))
            result = adapter.run(path, root / "failed")
            self.assertEqual(result["status"], "BLOCKED_INTEGRITY")
            self.assertTrue((root / "failed/started.json").is_file())
            self.assertFalse((root / "failed/bundle.json").exists())
            with self.assertRaises(FileExistsError):
                adapter.run(path, root / "failed")


if __name__ == "__main__":
    unittest.main()

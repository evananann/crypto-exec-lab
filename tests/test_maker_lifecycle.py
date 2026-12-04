"""Normalized maker evidence: strict units, unique fills, races and missing states."""

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, maker_lifecycle as intake

EXAMPLE = core.ROOT / "research/bot/examples/maker-lifecycle-synthetic.json"


def bundle():
    return json.loads(EXAMPLE.read_text())


class MakerLifecycleTests(unittest.TestCase):
    def test_published_example_is_reproducible_but_stays_synthetic(self):
        result = intake.verify(
            core.ROOT / "reports/maker_lifecycle_20261205/synthetic-run", EXAMPLE
        )
        self.assertEqual(result["evidence_kind"], "synthetic")
        self.assertFalse(result["economic_value_established"])
        self.assertEqual(result["new_observations_acquired"], 0)

    def test_partial_full_rejected_and_late_notifications_reconcile(self):
        result = intake.evaluate(bundle())
        self.assertEqual(result["status"], "LIFECYCLE_RECONCILED")
        self.assertEqual(result["declared_orders"], 3)
        self.assertEqual(result["terminal_states"], {"canceled": 1, "filled": 1, "rejected": 1})
        self.assertEqual(result["unique_fills"], 2)
        self.assertEqual(result["duplicate_fill_reports"], 1)
        self.assertEqual(result["orders_with_partial_quantity"], 1)
        self.assertEqual(result["fill_notifications_after_cancel_request"], 1)
        self.assertEqual(result["fill_notifications_after_cancel_response"], 1)
        self.assertEqual(result["order_acknowledgments"], {"accepted": 2, "rejected": 1})
        self.assertEqual(result["aggregates"]["filled_btc"], "0.02")
        self.assertEqual(result["aggregates"]["gross_fill_notional_usdt"], "1200.011")
        self.assertEqual(result["aggregates"]["signed_fee_change_usdt"], "-0.005")
        for flag in (
            "actual_cancel_race_identified",
            "cash_balance_reconciled",
            "metadata_independently_verified",
            "raw_export_authentication_verified",
            "economic_value_established",
            "deployment_authorized",
        ):
            self.assertIs(result[flag], False)
        self.assertEqual(result["orders_submitted"], 0)

    def test_equivalent_numeric_duplicate_is_counted_once(self):
        b = bundle()
        b["events"][6].update(fillSz="1.0", fillPx="59999.900", fee="-0.010")
        self.assertEqual(intake.evaluate(b)["unique_fills"], 2)

    def test_conflicting_duplicate_fails_even_if_aggregate_quantities_look_valid(self):
        for field, value in (("fee", "0.01"), ("fillSz", "0.5"), ("venue_time_ms", 1)):
            b = bundle()
            b["events"][6][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                intake.evaluate(b)

    def test_contract_multiplier_is_explicit_and_never_treated_as_spot_cash(self):
        b = bundle()
        b["instrument_metadata"]["ctMult"] = "2"
        r = intake.evaluate(b)
        self.assertEqual(r["aggregates"]["filled_btc"], "0.04")
        self.assertFalse(r["cash_balance_reconciled"])
        for field, value in (
            ("ctMult", None),
            ("ctValCcy", "USDT"),
            ("instId", "BTC-USDT"),
            ("lotSz", "0"),
        ):
            b = bundle()
            if value is None:
                del b["instrument_metadata"][field]
            else:
                b["instrument_metadata"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                intake.evaluate(b)

    def test_price_quantity_liquidity_and_native_fee_checks(self):
        for field, value in (
            ("fillSz", "3"),
            ("fillPx", "60000.1"),
            ("fillPx", "59999.95"),
            ("fillSz", "0.15"),
            ("liquidity", "T"),
            ("feeCcy", "BTC"),
            ("side", "sell"),
        ):
            b = bundle()
            b["events"][5][field] = value
            b["events"][6][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                intake.evaluate(b)

    def test_no_fill_and_rejected_cancel_are_retained(self):
        b = bundle()
        b["events"] = [
            r for r in b["events"] if r["kind"] != "fill" or r["order_id"] != "maker-partial"
        ]
        b["events"][3]["accepted"] = False
        b["events"][4]["accFillSz"] = "0"
        r = intake.evaluate(b)
        self.assertEqual(r["status"], "LIFECYCLE_RECONCILED")
        self.assertEqual(r["declared_orders"], 3)
        self.assertEqual(r["unique_fills"], 1)
        self.assertEqual(r["rejected_cancel_responses"], 1)

    def test_missing_states_and_declared_attempts_never_become_successes(self):
        for kind in ("ack", "terminal", "cancel_response"):
            b = bundle()
            b["events"] = [r for r in b["events"] if r["kind"] != kind]
            r = intake.evaluate(b)
            self.assertEqual(r["status"], "INCOMPLETE_LIFECYCLE")
            self.assertEqual(r["declared_orders"], 3)
            self.assertIsNone(r["aggregates"])
        b = bundle()
        b["declared_order_ids"].append("missing-entire-order")
        r = intake.evaluate(b)
        self.assertEqual(r["missing_evidence"]["missing_intent_orders"], 1)
        self.assertIsNone(r["aggregates"])

    def test_terminal_cumulative_quantities_and_rejected_ack_must_agree(self):
        for index, changes in (
            (4, dict(accFillSz="0")),
            (10, dict(state="canceled")),
            (1, dict(accepted=False)),
        ):
            b = bundle()
            b["events"][index].update(changes)
            with self.assertRaises(ValueError):
                intake.evaluate(b)

    def test_original_receipt_order_and_single_clock_are_not_repaired(self):
        b = bundle()
        b["events"][2]["local_ns"] = b["events"][1]["local_ns"] - 1
        with self.assertRaises(ValueError):
            intake.evaluate(b)
        b = bundle()
        b["clock"] = "exchange_time_ms"
        with self.assertRaises(ValueError):
            intake.evaluate(b)
        b = bundle()
        # Exchange times have a different origin; receipt times cannot be subtracted.
        for r in b["events"]:
            if r["kind"] == "fill":
                r["venue_time_ms"] = 0
        self.assertEqual(intake.evaluate(b)["status"], "LIFECYCLE_RECONCILED")

    def test_strict_schema_and_finite_decimal_strings(self):
        for value in (None, 1, True, "NaN", "Infinity", "1e-2", "1000000000001"):
            b = bundle()
            b["events"][0]["sz"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                intake.evaluate(b)
        b = bundle()
        b["events"][0]["api_secret"] = "do-not-print"
        with self.assertRaises(ValueError):
            intake.evaluate(b)

    def test_order_mapping_bounds_and_event_budget(self):
        for mutate in (
            lambda b: b["declared_order_ids"].append(b["declared_order_ids"][0]),
            lambda b: b["events"][0].update(order_id="unknown"),
            lambda b: b["events"][0].update(kind="unknown"),
            lambda b: b["events"][0].update(local_ns=True),
        ):
            b = bundle()
            mutate(b)
            with self.assertRaises(ValueError):
                intake.evaluate(b)
        with patch.object(intake, "MAX_EVENTS", 1), self.assertRaises(ValueError):
            intake.evaluate(bundle())

    def test_cancel_response_cannot_precede_request_or_reuse_request_identity(self):
        for changes in (dict(request_id="unmatched"), dict(accepted="true")):
            b = bundle()
            b["events"][3].update(changes)
            with self.assertRaises(ValueError):
                intake.evaluate(b)
        b = bundle()
        b["events"].insert(3, deepcopy(b["events"][2]))
        with self.assertRaises(ValueError):
            intake.evaluate(b)

    def test_run_is_offline_private_and_preserves_bad_export_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "private-export.json"
            path.write_bytes(core.encoded(bundle()))
            before = core.sha(path)
            with patch("socket.socket.connect", side_effect=AssertionError("network")):
                r = intake.run(path, root / "good")
            self.assertEqual(core.sha(path), before)
            self.assertEqual(r["input_sha256"], before)
            exported = (root / "good/result.json").read_text()
            for private in ("synthetic-demo-only", "maker-partial", "fill-a", "cancel-a"):
                self.assertNotIn(private, exported)
            with self.assertRaises(FileExistsError):
                intake.run(path, root / "good")
            b = bundle()
            b["events"][4]["accFillSz"] = "0"
            path.write_bytes(core.encoded(b))
            r = intake.run(path, root / "bad")
            self.assertEqual(r["status"], "BLOCKED_INTEGRITY")
            self.assertIsNone(r["aggregates"])
            self.assertTrue((root / "bad/started.json").is_file())
            for name, digest in json.loads((root / "bad/checksums.json").read_text()).items():
                self.assertEqual(core.sha(root / "bad" / name), digest)

    def test_file_budget_symlink_and_duplicate_json_fields_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            alias = root / "alias.json"
            alias.symlink_to(EXAMPLE)
            with self.assertRaises(ValueError):
                intake.run(alias, root / "alias-out")
            with patch.object(intake, "MAX_BYTES", 1), self.assertRaises(ValueError):
                intake.run(EXAMPLE, root / "oversize")
            source = root / "duplicate.json"
            source.write_text('{"schema_version":1,"schema_version":1}')
            self.assertEqual(intake.run(source, root / "duplicate")["status"], "BLOCKED_INTEGRITY")

    def test_saved_report_replays_source_and_rejects_reindexed_fabrication(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.json"
            source.write_bytes(core.encoded(bundle()))
            for name in ("result.json", "report.html", "started.json"):
                out = root / name.replace(".", "-")
                result = intake.run(source, out)
                self.assertEqual(intake.verify(out, source), result)
                if name == "result.json":
                    result["aggregates"]["filled_btc"] = "100"
                    (out / name).write_bytes(core.encoded(result))
                elif name == "started.json":
                    receipt = json.loads((out / name).read_text())
                    receipt["implementation_sha256"] = "0" * 64
                    (out / name).write_bytes(core.encoded(receipt))
                else:
                    (out / name).write_text("<p>Fabricated economic conclusion</p>")
                (out / "checksums.json").write_bytes(
                    core.encoded(
                        {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                    )
                )
                with self.subTest(name=name), self.assertRaises(ValueError):
                    intake.verify(out, source)

    def test_changed_input_and_deeply_nested_json_never_verify_as_clean(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.json"
            source.write_bytes(core.encoded(bundle()))
            intake.run(source, root / "good")
            source.write_text("[" * 2000 + "0" + "]" * 2000)
            self.assertEqual(intake.run(source, root / "deep")["status"], "BLOCKED_INTEGRITY")
            with self.assertRaises(ValueError):
                intake.verify(root / "good", source)

    def test_same_timestamp_cancel_notification_is_not_called_after_request(self):
        b = bundle()
        for row in b["events"][2:7]:
            row["local_ns"] = b["events"][2]["local_ns"]
        result = intake.evaluate(b)
        self.assertEqual(result["fill_notifications_after_cancel_request"], 0)
        self.assertEqual(result["fill_notifications_tied_to_cancel_request"], 1)
        self.assertFalse(result["actual_cancel_race_identified"])


if __name__ == "__main__":
    unittest.main()

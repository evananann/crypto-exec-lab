"""Input faults should be actionable without evaluating policy, fills or PnL."""

import base64
import copy
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from research.bot import core, maker_diagnostics as diagnostics, maker_economics as bridge
from research.bot.server import handler


class MakerDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.bundle = core.strict_json(bridge.EXAMPLE.read_bytes())

    def inspect(self):
        return diagnostics.inspect_bytes(core.encoded(self.bundle))

    def codes(self, r):
        return {e["code"] for e in r["reported_issues"]}

    def test_valid_example_without_any_economic_or_policy_evaluation(self):
        original = copy.deepcopy(self.bundle)
        with (
            patch.object(bridge, "evaluate", side_effect=AssertionError("no economics")),
            patch.object(bridge, "decision_at", side_effect=AssertionError("no policy")),
        ):
            r = self.inspect()
        self.assertEqual(r["status"], "CHECKS_PASSED_NOT_QUALIFIED")
        self.assertEqual(r["error_count"], 0)
        self.assertEqual(r["warning_count"], 0)
        self.assertFalse(r["policy_evaluated"])
        self.assertFalse(r["economic_results_computed"])
        self.assertTrue(r["original_execution_validation_still_required"])
        self.assertEqual(self.bundle, original)

    def test_missing_endpoint_field_is_precise_not_zero(self):
        del self.bundle["economics"]["opportunities"][0]["endpoint_mid_usdt"]
        r = self.inspect()
        self.assertEqual(r["status"], "INPUT_ERRORS")
        self.assertTrue(
            any(
                i["path"] == "$.economics.opportunities[0].endpoint_mid_usdt"
                and i["code"] == "MISSING_FIELD"
                for i in r["reported_issues"]
            )
        )
        self.assertFalse(r["checks_completed"])

    def test_null_and_stale_marks_are_nonblocking_coverage_warnings(self):
        self.bundle["economics"]["opportunities"][0]["endpoint_mid_usdt"] = None
        self.bundle["economics"]["opportunities"][1]["endpoint_quote_age_ms"] = 501
        r = self.inspect()
        self.assertEqual(r["status"], "NEEDS_VALUATION_COVERAGE")
        self.assertEqual(r["error_count"], 0)
        self.assertEqual(r["warning_count"], 2)
        self.assertEqual(r["missing_or_stale_valuation_opportunities"], 2)
        self.assertTrue(all(i["severity"] == "WARNING" for i in r["reported_issues"]))

    def test_wrong_native_units_and_instrument_are_explained(self):
        self.bundle["economics"]["instrument"] = "BTC-USDT"
        self.bundle["economics"]["quantity_unit"] = "contracts"
        r = self.inspect()
        self.assertEqual(r["error_count"], 2)
        self.assertIn("UNSUPPORTED_IDENTITY", self.codes(r))
        self.assertFalse(r["checks_completed"])

    def test_quote_receipt_ties_and_sequence_resets(self):
        q = self.bundle["quote_streams"]["leader"]["quotes"]
        q[1]["receive_time_ms"] = q[0]["receive_time_ms"]
        q[1]["sequence"] = q[0]["sequence"]
        r = self.inspect()
        self.assertIn("QUOTE_RECEIPT_ORDER", self.codes(r))
        self.assertIn("QUOTE_SEQUENCE_ORDER", self.codes(r))

    def test_crossed_book_and_duplicate_quote_ids(self):
        q = self.bundle["quote_streams"]["leader"]["quotes"]
        q[0]["bid_usdt"] = q[0]["ask_usdt"]
        q[1]["quote_id"] = q[0]["quote_id"]
        r = self.inspect()
        self.assertIn("CROSSED_OR_NONPOSITIVE_QUOTE", self.codes(r))
        self.assertIn("DUPLICATE_QUOTE_ID", self.codes(r))

    def test_bad_quote_decimal_is_not_included_in_report(self):
        secret = "PRIVATE_DIAGNOSTIC_MARKER"
        self.bundle["quote_streams"]["local"]["quotes"][0]["bid_usdt"] = secret
        r = self.inspect()
        self.assertIn("INVALID_QUOTE_DECIMAL", self.codes(r))
        self.assertNotIn(secret, core.encoded(r).decode())

    def test_unknown_key_names_and_values_are_not_echoed(self):
        self.bundle["PRIVATE_SECRET_KEY"] = "PRIVATE_SECRET_VALUE"
        r = self.inspect()
        text = core.encoded(r).decode()
        self.assertIn("UNEXPECTED_FIELDS", self.codes(r))
        self.assertNotIn("PRIVATE_SECRET_KEY", text)
        self.assertNotIn("PRIVATE_SECRET_VALUE", text)

    def test_native_event_units_and_invalid_side(self):
        e = self.bundle["economics"]["opportunities"][0]["events"][0]
        e["quantity_unit"] = "contracts"
        e["aggressor"] = "bid"
        r = self.inspect()
        self.assertIn("WRONG_QUANTITY_UNIT", self.codes(r))
        self.assertIn("INVALID_EVENT_SIDE", self.codes(r))
        e["kind"] = "unsupported"
        result = self.inspect()
        self.assertIn("UNSUPPORTED_EVENT", self.codes(result))
        self.assertFalse(result["checks_completed"])

    def test_out_of_order_and_out_of_coverage_events(self):
        row = self.bundle["economics"]["opportunities"][0]
        row["events"].append(dict(row["events"][0], local_ts=10))
        row["events"][0]["local_ts"] = 1001
        r = self.inspect()
        self.assertIn("EVENT_AFTER_COVERAGE", self.codes(r))
        self.assertIn("EVENT_TIME_ORDER", self.codes(r))

    def test_economic_decimal_encoding_and_negative_sizes(self):
        row = self.bundle["economics"]["opportunities"][0]
        row["requested_qty_btc"] = "-1"
        row["events"][0]["quantity_btc"] = True
        r = self.inspect()
        self.assertIn("INVALID_DECIMAL", self.codes(r))
        self.assertIn("INVALID_EVENT_DECIMAL", self.codes(r))

    def test_malformed_header_fails_closed_without_unqualified_pass(self):
        self.bundle["economics"]["calendar"]["grid_ms"] = 0
        r = self.inspect()
        self.assertEqual(r["status"], "INPUT_ERRORS")
        self.assertIn("HEADER_NOT_ACCEPTED", self.codes(r))
        self.assertFalse(r["checks_completed"])

    def test_reported_issue_budget_does_not_hide_error_count(self):
        for q in self.bundle["quote_streams"]["local"]["quotes"]:
            q["bid_usdt"] = "bad"
        with patch.object(diagnostics, "MAX_ISSUES", 1):
            r = self.inspect()
        self.assertEqual(len(r["reported_issues"]), 1)
        self.assertGreater(r["error_count"], 1)
        self.assertGreater(r["issues_omitted"], 0)
        self.assertEqual(r["status"], "INPUT_ERRORS")

    def test_invalid_json_and_byte_budget(self):
        for data in (b"null", b"not json", b'{"x":NaN}', b'{"x":1,"x":2}', b" " * 4000001):
            with self.subTest(data=data[:20]):
                r = diagnostics.inspect_bytes(data)
                self.assertEqual(r["status"], "INPUT_ERRORS")
                self.assertFalse(r["checks_completed"])

    def test_non_object_economics_is_not_a_completed_check(self):
        self.bundle["economics"] = None
        result = self.inspect()
        self.assertEqual(result["status"], "INPUT_ERRORS")
        self.assertFalse(result["checks_completed"])

    def test_partial_shape_is_not_claimed_complete(self):
        del self.bundle["economics"]["opportunities"][0]["events"]
        r = self.inspect()
        self.assertFalse(r["checks_completed"])
        self.assertGreater(r["error_count"], 0)

    def test_unverified_counterfactual_remains_unverified_with_no_attempt_created(self):
        self.bundle["economics"]["evidence_kind"] = "user_supplied_counterfactual"
        r = self.inspect()
        self.assertEqual(r["evidence_kind"], "user_supplied_counterfactual")
        self.assertEqual(r["new_observations_acquired"], 0)
        self.assertFalse(r["inputs_modified"])
        self.assertEqual(r["orders_submitted"], 0)

    def test_http_checker_is_read_only_and_preserves_origin_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "store"
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(store))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            url = f"http://127.0.0.1:{server.server_port}/maker-intakes/diagnose"
            self.bundle["economics"]["opportunities"][0]["endpoint_mid_usdt"] = None
            data = core.encoded(
                dict(bundle_base64=base64.b64encode(core.encoded(self.bundle)).decode())
            )
            try:
                with opener.open(
                    Request(url, data=data, headers={"Content-Type": "application/json"}),
                    timeout=20,
                ) as response:
                    r = json.load(response)
                self.assertEqual(r["status"], "NEEDS_VALUATION_COVERAGE")
                self.assertEqual(list(store.iterdir()), [])
                for headers in (
                    {"Content-Type": "application/json", "Origin": "https://example.com"},
                    {"Content-Type": "text/plain"},
                ):
                    with self.assertRaises(HTTPError) as error:
                        opener.open(Request(url, data=data, headers=headers), timeout=20)
                    self.assertIn(error.exception.code, (400, 403))
                    error.exception.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

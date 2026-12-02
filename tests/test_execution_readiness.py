"""Redacted observed fills, native accounting and explicitly hypothetical delay diagnostics."""

from copy import deepcopy
from decimal import Decimal
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from research.bot import core, execution
from research.bot.server import handler


class ExecutionReadinessTests(unittest.TestCase):
    def setUp(self):
        self.bundle = execution.read(execution.PUBLICATION / "observations.json")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_canceled_attempts_are_not_counted_as_completed_round_trips(self):
        b = deepcopy(self.bundle)
        b["evidence_kind"] = "synthetic"
        for a in b["attempts"]:
            a["net_balance_changes"] = {"BTC": "0", "USDT": "0"}
            for o in a["orders"]:
                o.update(state="canceled", accumulated_qty_btc="0", fills=[])
        result = execution.evaluate(b)
        self.assertEqual(result["declared_attempt_count"], 3)
        self.assertEqual(result["completed_round_trips"], 0)
        for c in result["assumed_delay_sensitivity"]:
            self.assertEqual(c["fill_state_disagreement_orders"], 6)
            self.assertIsNone(c["maximum_absolute_error_bps"])
        self.assertFalse(result["production_calibrated"])

    def test_invalid_limit_and_unsupported_order_type_fail_before_replay(self):
        for kind in ("limit", "order_type"):
            b = deepcopy(self.bundle)
            o = b["attempts"][0]["orders"][0]
            if kind == "limit":
                o["intent"]["px"] = "NaN"
            else:
                o["intent"]["ordType"] = "market"
            path = self.root / (kind + ".json")
            core.save(path, b)
            result = execution.run(path, self.root / kind)
            self.assertEqual(result["conclusion"], "BLOCKED_INTEGRITY")
            self.assertFalse(result["accounting_reconciled"])
            self.assertEqual(result["assumed_delay_sensitivity"], [])

    def test_published_data_reproduces_and_never_authorizes_calibration(self):
        result = execution.published()
        self.assertEqual(result["conclusion"], "INSUFFICIENT_EXECUTION_VALIDATION")
        self.assertEqual(
            (result["completed_round_trips"], result["observed_orders"], result["quote_snapshots"]),
            (3, 6, 55),
        )
        self.assertTrue(result["accounting_reconciled"])
        self.assertFalse(result["production_calibrated"])
        self.assertFalse(result["latency_calibrated"])
        self.assertFalse(result["deployment_authorized"])
        ref = next(c for c in result["assumed_delay_sensitivity"] if c["assumed_delay_ms"] == 50)
        old = execution.read(execution.SOURCE / "validation.json")
        errors = [
            Decimal(leg["adverse_price_error_bps"]) for a in old["attempts"] for leg in a["legs"]
        ]
        self.assertEqual(Decimal(ref["maximum_absolute_error_bps"]), max(abs(v) for v in errors))
        self.assertEqual(Decimal(ref["maximum_signed_adverse_error_bps"]), max(errors))
        self.assertEqual(
            result["observed_conditions"],
            dict(full_fill_orders=6, terminal_partial_orders=0, terminal_unfilled_orders=0),
        )

    def test_missing_or_future_quotes_remain_unavailable_not_zero_error(self):
        for quotes in ([], [dict(monotonic_ns=10**30, data=self.bundle["quotes"][0]["data"])]):
            bundle = deepcopy(self.bundle)
            bundle["quotes"] = quotes
            result = execution.evaluate(bundle)
            for cell in result["assumed_delay_sensitivity"]:
                self.assertEqual(cell["evaluable_price_errors"], 0)
                self.assertEqual(cell["prediction_status_counts"], {"UNAVAILABLE_QUOTE": 6})
                self.assertIsNone(cell["maximum_absolute_error_bps"])
                self.assertEqual(len(cell["orders"]), 6)

    def test_unknown_quote_timing_is_not_inferred_as_wire_latency(self):
        result = execution.evaluate(self.bundle)
        cells = {c["assumed_delay_ms"]: c for c in result["assumed_delay_sensitivity"]}
        self.assertEqual(cells[50]["cutoffs_after_observed_http_response"], 0)
        self.assertEqual(cells[500]["cutoffs_after_observed_http_response"], 6)
        self.assertFalse(result["latency_calibrated"])
        self.assertEqual(result["indistinguishable_price_comparison_delays_ms"], [0, 25, 50, 100])
        self.assertIn("not pre-fill forecasts", result["scope"])

    def test_bad_accounting_quantity_and_duplicate_orders_block_all_diagnostics(self):
        for kind in (
            "balance",
            "fee",
            "quantity",
            "duplicate",
            "missing_attempt",
            "clock",
            "units",
        ):
            b = deepcopy(self.bundle)
            o = b["attempts"][0]["orders"][0]
            if kind == "balance":
                b["attempts"][0]["net_balance_changes"]["USDT"] = "100"
            elif kind == "fee":
                o["fills"][0]["feeCcy"] = "USD"
            elif kind == "quantity":
                o["accumulated_qty_btc"] = "999"
            elif kind == "duplicate":
                b["attempts"][1]["orders"][0]["key"] = o["key"]
            elif kind == "missing_attempt":
                b["attempts"].pop()
            elif kind == "clock":
                b["quotes"][1]["monotonic_ns"] = b["quotes"][0]["monotonic_ns"] - 1
            else:
                b["attempts"][0]["orders"][1]["intent"]["tgtCcy"] = "quote_ccy"
            with self.subTest(kind=kind), self.assertRaises((ValueError, core.StudyError)):
                execution.evaluate(b)
        path = self.root / "bad.json"
        core.save(path, b)
        result = execution.run(path, self.root / "blocked")
        self.assertEqual(result["conclusion"], "BLOCKED_INTEGRITY")
        self.assertEqual(result["assumed_delay_sensitivity"], [])
        self.assertFalse(result["accounting_reconciled"])

    def test_partial_fok_and_unresolved_orders_are_not_validated(self):
        for kind in ("partial", "unresolved"):
            b = deepcopy(self.bundle)
            o = b["attempts"][0]["orders"][0]
            if kind == "partial":
                o["fills"][0]["fillSz"] = "0.00002"
                o["accumulated_qty_btc"] = "0.00002"
                o["state"] = "canceled"
            else:
                o["state"] = "live"
            with self.assertRaises(ValueError):
                execution.evaluate(b)

    def test_source_change_during_analysis_blocks_result(self):
        path = self.root / "input.json"
        core.save(path, self.bundle)
        original = execution.read

        def changed(p):
            value = original(p)
            path.write_text("{}")
            return value

        with patch.object(execution, "read", side_effect=changed):
            result = execution.run(path, self.root / "changed")
        self.assertEqual(result["conclusion"], "BLOCKED_INTEGRITY")
        self.assertEqual(result["assumed_delay_sensitivity"], [])

    def test_redaction_is_allowlisted_and_does_not_publish_private_id_fields(self):
        allowed = {
            "key",
            "intent",
            "send_ns",
            "receive_ns",
            "state",
            "accumulated_qty_btc",
            "fills",
        }
        for a in self.bundle["attempts"]:
            for o in a["orders"]:
                self.assertEqual(set(o), allowed)
                self.assertLessEqual(
                    set(o["intent"]), {"side", "sz", "ordType", "instId", "tdMode", "px", "tgtCcy"}
                )
                for f in o["fills"]:
                    self.assertEqual(set(f), {"fillSz", "fillPx", "fee", "feeCcy"})
        text = json.dumps(self.bundle)
        for forbidden in (
            "clOrdId",
            "ordId",
            "tradeId",
            "billId",
            "apiKey",
            "secretKey",
            "initial_available_balances",
            "terminal_available_balances",
        ):
            self.assertNotIn('"' + forbidden + '"', text)

    def test_reproduction_does_not_need_private_journals_or_broker_io(self):
        with (
            patch.object(execution, "audit", side_effect=AssertionError("private input read")),
            patch.object(execution, "journal", side_effect=AssertionError("private input read")),
        ):
            result = execution.run(
                execution.PUBLICATION / "observations.json", self.root / "replay"
            )
        self.assertEqual(result, execution.published())
        self.assertTrue((self.root / "replay/protocol.json").is_file())
        self.assertTrue((self.root / "replay/started.json").is_file())
        with self.assertRaises(FileExistsError):
            execution.run(execution.PUBLICATION / "observations.json", self.root / "replay")

    def test_endpoint_recomputes_checked_public_evidence_and_enforces_origin(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.root / "jobs"))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = "http://127.0.0.1:" + str(server.server_port) + "/execution"
            with urlopen(url, timeout=10) as response:
                result = json.loads(response.read())
            self.assertEqual(result, execution.published())
            with self.assertRaises(HTTPError) as error:
                urlopen(Request(url, headers={"Origin": "https://example.com"}), timeout=10)
            self.assertEqual(error.exception.code, 403)
            with patch.object(execution, "evaluate", side_effect=ValueError("bad inputs")):
                with self.assertRaises(HTTPError) as error:
                    urlopen(url, timeout=10)
                self.assertEqual(error.exception.code, 400)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()

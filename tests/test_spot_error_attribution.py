"""Independent cash-flow checks for exact native execution-error attribution."""

from contextlib import redirect_stdout
from copy import deepcopy
import csv
from decimal import Decimal, localcontext, getcontext
from fractions import Fraction as F
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, execution, spot_error_attribution as a


def synthetic(side="sell", qty="1", price="101", fee=None, fee_currency=None):
    currency = fee_currency or ("BTC" if side == "buy" else "USDT")
    with localcontext() as context:
        context.prec = 80
        quantity = Decimal(qty)
        p = Decimal(price)
        fee = (
            (-(quantity if currency == "BTC" else quantity * p) * Decimal(".002"))
            if fee is None
            else Decimal(fee)
        )
    order = dict(
        key="synthetic",
        intent=dict(
            side=side,
            sz="1",
            instId="BTC-USDT",
            tdMode="cash",
            ordType="fok" if side == "buy" else "market",
        ),
        state="filled" if qty == "1" else "canceled",
        accumulated_qty_btc=qty,
        fills=[]
        if quantity == 0
        else [dict(fillSz=qty, fillPx=price, fee=str(fee), feeCcy=currency)],
    )
    prediction = dict(
        status="PREDICTED_FULL",
        predicted_qty_btc="1",
        predicted_price_usdt="100",
        predicted_fee="-.002" if side == "buy" else "-.2",
        fee_currency="BTC" if side == "buy" else "USDT",
    )
    return order, prediction


class ExactAccountingTests(unittest.TestCase):
    def test_independent_decimal_cash_flow_and_all_identities_across_signed_cases(self):
        for side in ("buy", "sell"):
            for qty in ("0", "1") if side == "buy" else ("0", ".4", "1"):
                for price in ("99", "100", "101"):
                    for adjustment in ("0", ".01"):
                        order, pred = synthetic(side, qty, price)
                        if order["fills"]:
                            order["fills"][0]["fee"] = str(
                                Decimal(order["fills"][0]["fee"]) + Decimal(adjustment)
                            )
                        result = a.attribute_order(order, pred, ".002")
                        with localcontext() as context:
                            context.prec = 80
                            observed = {"BTC": Decimal(0), "USDT": Decimal(0)}
                            sign = Decimal(1 if side == "buy" else -1)
                            for fill in order["fills"]:
                                quantity = Decimal(fill["fillSz"])
                                p = Decimal(fill["fillPx"])
                                observed["BTC"] += sign * quantity
                                observed["USDT"] -= sign * quantity * p
                                observed[fill["feeCcy"]] += Decimal(fill["fee"])
                            expected = {"BTC": sign, "USDT": -sign * Decimal(100)}
                            expected[pred["fee_currency"]] += Decimal(pred["predicted_fee"])
                            for c in a.CURRENCIES:
                                self.assertEqual(
                                    Decimal(result["cash_error"][c]), observed[c] - expected[c]
                                )
                                self.assertEqual(
                                    sum(F(result["cash_components"][k][c]) for k in a.CASH_PARTS),
                                    F(result["cash_error"][c]),
                                )
                                self.assertEqual(
                                    sum(F(result["fee_components"][k][c]) for k in a.FEE_PARTS),
                                    F(result["raw_fee_error"][c]),
                                )
                        self.assertTrue(result["identities_exact"])

    def test_price_basis_fee_error_is_distinct_from_observed_basis_residual(self):
        order, pred = synthetic(price="101")
        r = a.attribute_order(order, pred, ".002")
        self.assertEqual(F(r["raw_fee_error"]["USDT"]), F("-0.002"))
        self.assertEqual(r["fee_components"]["price_basis"]["USDT"], "-0.002")
        self.assertEqual(r["fee_components"]["observed_basis_residual"]["USDT"], "0")
        self.assertEqual(F(r["cash_error"]["USDT"]), F(".998"))
        order["fills"][0]["fee"] = "-.3"
        r = a.attribute_order(order, pred, ".002")
        self.assertEqual(F(r["fee_components"]["observed_basis_residual"]["USDT"]), F("-.098"))
        self.assertEqual(F(r["fee_components"]["price_basis"]["USDT"]), F("-.002"))

    def test_per_fill_notionals_do_not_use_unweighted_or_rounded_vwap(self):
        order, pred = synthetic()
        order["fills"] = [
            dict(fillSz=".4", fillPx="99", fee="-.0792", feeCcy="USDT"),
            dict(fillSz=".6", fillPx="102", fee="-.1224", feeCcy="USDT"),
        ]
        r = a.attribute_order(order, pred, ".002")
        self.assertEqual(F(r["cash_error"]["USDT"]), F(".7984"))
        self.assertEqual(F(r["fee_components"]["price_basis"]["USDT"]), F("-.0016"))
        self.assertEqual(r["fee_components"]["observed_basis_residual"]["USDT"], "0")

    def test_prediction_arithmetic_and_quantity_effects_are_separate(self):
        order, pred = synthetic(qty=".4", price="100")
        pred["predicted_fee"] = "-.199"
        r = a.attribute_order(order, pred, ".002")
        self.assertEqual(F(r["fee_components"]["prediction_arithmetic"]["USDT"]), F("-.001"))
        self.assertEqual(F(r["fee_components"]["quantity_basis"]["USDT"]), F(".12"))
        self.assertEqual(r["fee_components"]["price_basis"]["USDT"], "0")
        self.assertEqual(r["fee_components"]["observed_basis_residual"]["USDT"], "0")
        self.assertEqual(F(r["cash_components"]["quantity"]["BTC"]), F(".6"))
        self.assertEqual(F(r["cash_components"]["quantity"]["USDT"]), F("-60"))

    def test_native_currency_mismatch_remains_a_vector(self):
        order, pred = synthetic("buy", price="100", fee="-.2", fee_currency="USDT")
        r = a.attribute_order(order, pred, ".002")
        self.assertFalse(r["fee_currency_matches"])
        self.assertEqual(
            {k: F(v) for k, v in r["cash_error"].items()}, {"BTC": F(".002"), "USDT": F("-.2")}
        )
        self.assertEqual(r["fee_components"]["observed_basis_residual"], r["raw_fee_error"])

    def test_unknown_prediction_withholds_whole_cell_not_only_missing_order(self):
        order, pred = synthetic()
        known = a.attribute_order(order, pred, ".002")
        for status in (
            "UNAVAILABLE_QUOTE",
            "UNAVAILABLE_STALE_QUOTE",
            "UNAVAILABLE_DEPTH",
            "UNAVAILABLE_SEND",
            "PREDICTED_UNFILLED",
        ):
            unknown = a.attribute_order(order, dict(status=status), ".002")
            result = a.aggregate([known, unknown])
            self.assertEqual((result["total_orders"], result["attributed_orders"]), (2, 1))
            self.assertEqual(result["status"], "WITHHELD_INCOMPLETE_FAMILY")
            for field in (
                "cash_error",
                "cash_components",
                "fee_components",
                "raw_fee_error_orders",
                "observed_basis_fee_residual_orders",
            ):
                self.assertIsNone(result[field])

    def test_tiny_derived_amounts_are_not_subject_to_raw_input_bounds(self):
        order, pred = synthetic()
        order["intent"]["sz"] = "1e-20"
        order["accumulated_qty_btc"] = "1e-20"
        order["fills"] = [dict(fillSz="1e-20", fillPx="2e-20", fee="0", feeCcy="USDT")]
        pred.update(predicted_qty_btc="1e-20", predicted_price_usdt="1e-20", predicted_fee="0")
        row = a.attribute_order(order, pred, "1e-10")
        cell = a.aggregate([row])
        self.assertEqual(F(cell["cash_error"]["USDT"]), F(1, 10**40))
        self.assertEqual(F(cell["fee_components"]["price_basis"]["USDT"]), -F(1, 10**50))
        self.assertEqual(cell["observed_basis_fee_residual_orders"], 1)

    def test_nonfinite_inputs_wrong_units_and_impossible_fills_block(self):
        for value in ("NaN", "Infinity", "1e1000000", "1e-1000000", True, 1, None):
            with self.assertRaises((ValueError, TypeError)):
                a.q(value)
        order, pred = synthetic()
        cases = []
        for mutate in (
            lambda o: o["intent"].update(instId="BTC-USDT-SWAP"),
            lambda o: o.update(accumulated_qty_btc="2"),
            lambda o: o["fills"][0].update(fillPx="0"),
            lambda o: o["fills"][0].update(fillSz="-1"),
            lambda o: o["fills"][0].update(feeCcy="ETH"),
        ):
            item = deepcopy(order)
            mutate(item)
            cases.append(item)
        partial, _ = synthetic("buy", qty=".4")
        cases.append(partial)
        for item in cases:
            with self.assertRaises(ValueError):
                a.attribute_order(item, pred, ".002")

    def test_derived_precision_is_exact_and_global_context_is_untouched(self):
        order, pred = synthetic()
        before = getcontext().prec
        with localcontext() as context:
            context.prec = 6
            actual = a.attribute_order(order, pred, ".002")
            self.assertEqual(context.prec, 6)
            self.assertEqual(F(actual["cash_error"]["USDT"]), F(".998"))
        self.assertEqual(getcontext().prec, before)
        self.assertEqual(a.amount(a.text(F(1, 10**90))), F(1, 10**90))
        with self.assertRaises(ValueError):
            a.text(F(1, 3))


class PublicationTests(unittest.TestCase):
    def test_fixed_two_batch_finding_preserves_original_raw_mismatch(self):
        r = a.verify(a.PUBLICATION)
        self.assertEqual((r["source_order_count"], r["trace_rows"], len(r["cells"])), (12, 72, 12))
        old = next(c for c in r["cells"] if c["batch"] == "earlier" and c["assumed_delay_ms"] == 50)
        new = next(c for c in r["cells"] if c["batch"] == "later" and c["assumed_delay_ms"] == 50)
        self.assertEqual(old["parent_raw_fee_mismatch_orders"], 1)
        self.assertEqual(old["observed_basis_fee_residual_orders"], 0)
        self.assertEqual(old["fee_components"]["price_basis"]["USDT"], "0.000000055888")
        self.assertEqual(F(old["cash_error"]["USDT"]), F(".001268111888"))
        self.assertEqual(F(new["cash_error"]["USDT"]), F("-.00008"))
        self.assertEqual(old["cash_error"]["BTC"], "0")
        self.assertEqual(new["cash_error"]["BTC"], "0")
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        for field in (
            "new_observations",
            "orders_submitted",
            "fee_tier_verified",
            "latency_calibrated",
            "target_perpetual_execution_validated",
            "formal_conclusion_authorized",
            "research_advancement_authorized",
            "deployment_authorized",
        ):
            self.assertFalse(r[field])

    def test_complete_trace_reconciles_counts_native_identities_and_late_cutoffs(self):
        r = a.verify(a.PUBLICATION)
        rows = list(csv.DictReader(io.StringIO((a.PUBLICATION / "orders.csv").read_text())))
        self.assertEqual(len(rows), 72)
        self.assertEqual(len({(x["batch"], x["order_key"]) for x in rows}), 12)
        self.assertEqual(sum(x["cutoff_after_http_response"] == "True" for x in rows), 12)
        for batch in ("earlier", "later"):
            self.assertEqual(
                {x["assumed_delay_ms"] for x in r["cells"] if x["batch"] == batch},
                set(execution.DELAYS),
            )
        self.assertTrue(all(x["status"] == "ATTRIBUTED" for x in r["orders"]))
        self.assertEqual(r["methods"], a.methods())

    def test_missing_first_prediction_retains_csv_rows_and_withholds_totals(self):
        original = a.attribute_order
        count = 0

        def missing_first(order, prediction, rate):
            nonlocal count
            count += 1
            return original(
                order, {"status": "UNAVAILABLE_QUOTE"} if count == 1 else prediction, rate
            )

        with patch.object(a, "attribute_order", side_effect=missing_first):
            r, trace = a.calculate()
        self.assertEqual(len(list(csv.DictReader(io.StringIO(trace)))), 72)
        self.assertEqual(r["cells"][0]["attributed_orders"], 5)
        self.assertIsNone(r["cells"][0]["cash_components"])
        self.assertEqual(r["orders"][0]["status"], "WITHHELD_PREDICTION_NOT_FULL")

    def test_reindexed_result_and_trace_tampering_are_not_reproduction(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "copy"
            a.write(out)
            r = execution.read(out / "result.json")
            r["fee_tier_verified"] = True
            (out / "result.json").write_bytes(core.encoded(r))
            (out / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                )
            )
            with self.assertRaises(ValueError):
                a.verify(out)
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "copy"
            a.write(out)
            with (out / "orders.csv").open("a") as stream:
                stream.write("invented,row\n")
            (out / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                )
            )
            with self.assertRaises(ValueError):
                a.verify(out)

    def test_parent_failure_prevents_export_and_cli_suppresses_private_details(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "missing"
            with patch.object(a.spot_repeat, "verify", side_effect=ValueError("private detail")):
                with self.assertRaises(ValueError):
                    a.write(out)
            self.assertFalse(out.exists())
        output = io.StringIO()
        with (
            redirect_stdout(output),
            patch.object(a, "verify", side_effect=OSError("private detail")),
        ):
            self.assertEqual(a.main(["verify", "--out", "private-path"]), 2)
        self.assertNotIn("private detail", output.getvalue())
        self.assertNotIn("private-path", output.getvalue())


class AttributionHTTPTests(unittest.TestCase):
    from tests.test_model_case import ModelCaseHTTPTests as Helpers

    setUp = Helpers.setUp
    get = Helpers.get
    post = Helpers.post

    def test_readonly_routes_verify_before_rendering_and_reject_foreign_origin(self):
        from urllib.error import HTTPError
        from urllib.request import Request

        result = execution.read(a.PUBLICATION / "result.json")
        with patch.object(a, "verify", return_value=result) as verify:
            self.assertEqual(self.get("/spot-error-attribution.json")["source_order_count"], 12)
            with self.opener.open(
                self.base + "/spot-error-attribution.html", timeout=20
            ) as response:
                self.assertIn(b"price", response.read())
                self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(verify.call_count, 2)
            with self.assertRaises(HTTPError) as cm:
                self.opener.open(
                    Request(
                        self.base + "/spot-error-attribution.json",
                        headers={"Origin": "https://example.com"},
                    ),
                    timeout=20,
                )
            self.assertEqual(cm.exception.code, 403)
            cm.exception.close()
        with self.assertRaises(HTTPError) as cm:
            self.post("/spot-error-attribution.json", {})
        self.assertEqual(cm.exception.code, 404)
        cm.exception.close()

    def test_failed_source_returns_sanitized_block(self):
        from urllib.error import HTTPError

        with patch.object(a, "verify", side_effect=OSError("private identity")):
            with self.assertRaises(HTTPError) as cm:
                self.get("/spot-error-attribution.html")
            self.assertEqual(cm.exception.code, 409)
            self.assertNotIn(b"private identity", cm.exception.read())
            cm.exception.close()


if __name__ == "__main__":
    unittest.main()

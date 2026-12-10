"""Predecision cost feasibility, exact boundaries and proposal-only evidence scope."""

from contextlib import redirect_stdout
from copy import deepcopy
import csv
from decimal import localcontext
from fractions import Fraction
from http.server import ThreadingHTTPServer
import io
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, ProxyHandler, build_opener

from research.bot import core, cost_gate_proposal as study, released_execution as parent, server


def inputs(prediction="11", bid="99.95", ask="100.05"):
    return dict(
        decision_time_ms=10000,
        quote_available_ns=9999999999,
        feature_cutoff_ms=9999,
        bid=bid,
        ask=ask,
        prediction_bps=prediction,
    )


def reindex(out):
    (out / "checksums.json").write_bytes(
        core.encoded({p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"})
    )


class DecisionTests(unittest.TestCase):
    def test_nominal_fee_threshold_can_still_imply_a_loss(self):
        r = study.decide(inputs("10.004003195531974", "52332.9", "52333"))
        self.assertEqual(r["action"], 0)
        self.assertEqual(r["status"], "ABSTAIN_COST_HURDLE")
        self.assertAlmostEqual(r["buy_hurdle_bps"], 10.024120480461143)
        self.assertAlmostEqual(r["implied_net_bps"], -0.020107226286704433)
        self.assertLess(Fraction(int(r["net_numerator"]), int(r["net_denominator"])), 0)

    def test_long_and_short_match_independent_cash_calculation(self):
        bid, ask = Fraction("99.95"), Fraction("100.05")
        mid, half, quantity, rate = (
            Fraction(100),
            Fraction(".05"),
            Fraction(".001"),
            Fraction(".0005"),
        )
        for prediction in ("11", "-11", "9", "-9"):
            with self.subTest(prediction=prediction):
                p = Fraction(prediction)
                side = 1 if p > 0 else -1
                entry = ask if side == 1 else bid
                exit_price = mid * (1 + p / 10000) - side * half
                cash = quantity * (side * (exit_price - entry) - rate * (entry + exit_price))
                r = study.decide(inputs(prediction))
                exact = Fraction(int(r["net_numerator"]), int(r["net_denominator"]))
                self.assertEqual(exact, cash / (quantity * mid) * 10000)
                self.assertEqual(r["action"], side if cash > 0 else 0)

    def test_own_notional_fees_create_different_buy_and_sell_hurdles(self):
        r = study.decide(inputs("11", "100", "100"))
        self.assertGreater(r["buy_hurdle_bps"], 10)
        self.assertLess(r["sell_hurdle_bps"], 10)
        self.assertEqual(study.decide(inputs("-9.999", "100", "100"))["action"], -1)
        self.assertEqual(study.decide(inputs("9.999", "100", "100"))["action"], 0)

    def test_exact_break_even_abstains_and_display_rounding_cannot_change_sign(self):
        for prediction in ("200", "-200"):
            r = study.decide(inputs(prediction, "99", "101"), fee_bps="0")
            self.assertEqual(r["net_numerator"], "0")
            self.assertEqual(r["action"], 0)
        r = study.decide(inputs("200.0000000000000000000001", "99", "101"), fee_bps="0")
        self.assertEqual(r["action"], 1)
        self.assertGreater(int(r["net_numerator"]), 0)

    def test_zero_forecast_and_unavailable_information_are_distinct(self):
        r = study.decide(inputs("0"))
        self.assertEqual((r["action"], r["status"]), (0, "ABSTAIN_ZERO_FORECAST"))
        self.assertIsNone(r["implied_net_bps"])
        v = inputs()
        v["quote_available_ns"] = 7999999999
        r = study.decide(v)
        self.assertEqual(r["status"], "UNAVAILABLE_STALE_DECISION_QUOTE")
        self.assertIsNone(r["action"])
        v["quote_available_ns"] = 8000000000
        self.assertIsNotNone(study.decide(v)["action"])

    def test_future_quotes_and_features_do_not_become_usable_signals(self):
        for changes in (
            dict(quote_available_ns=10000000000),
            dict(quote_available_ns=10000000001),
            dict(feature_cutoff_ms=10001),
            dict(decision_time_ms=True),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                study.decide(dict(inputs(), **changes))

    def test_no_target_arrival_exit_fee_or_pnl_field_is_accepted(self):
        for key in ("target_bps", "entry_ask", "exit_ask", "realized_fees", "net_pnl", "eligible"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                study.decide(dict(inputs(), **{key: "0"}))

    def test_invalid_prices_fees_and_unphysical_model_exit_book_fail_closed(self):
        for changes in (
            dict(bid="101", ask="100"),
            dict(bid="0"),
            dict(ask="NaN"),
            dict(prediction_bps="Infinity"),
            dict(prediction_bps=True),
        ):
            with self.subTest(changes=changes), self.assertRaises((ValueError, ArithmeticError)):
                study.decide(dict(inputs(), **changes))
        for fee in ("-1", "10000"):
            with self.assertRaises(ValueError):
                study.decide(inputs(), fee_bps=fee)
        r = study.decide(inputs("-10000"))
        self.assertIsNone(r["action"])
        self.assertEqual(r["status"], "UNAVAILABLE_NONPOSITIVE_MODEL_EXIT_BOOK")

    def test_exact_decision_does_not_depend_on_decimal_context(self):
        expected = study.decide(inputs())
        with localcontext() as context:
            context.prec = 2
            self.assertEqual(study.decide(inputs()), expected)

    def test_future_witness_and_label_changes_cannot_change_the_projection(self):
        f = dict(
            eligible="1",
            decision_time_ms="10000",
            feature_cutoff_ms="9999",
            baseline_prediction_bps="11",
            target_bps="-100",
        )
        w = dict(
            source_quotes=dict(
                decision=dict(available_ns=9999999999, bid="99.95", ask="100.05"),
                entry=dict(bid="1"),
                exit=dict(ask="2"),
            )
        )
        before = study.decision_input(f, w, "baseline_prediction_bps")
        changed = deepcopy(w)
        changed["source_quotes"]["entry"] = None
        changed["source_quotes"]["exit"] = dict(ask="999999")
        f["target_bps"] = "999999"
        self.assertEqual(study.decision_input(f, changed, "baseline_prediction_bps"), before)
        self.assertEqual(
            study.decide(before),
            study.decide(study.decision_input(f, changed, "baseline_prediction_bps")),
        )
        f["eligible"] = "0"  # Original retained eligibility cannot be reconstructed online.
        self.assertIsNone(study.decision_input(f, changed, "baseline_prediction_bps"))


class PublicationTests(unittest.TestCase):
    def test_full_calendar_shared_controls_and_action_only_scope(self):
        r, trace = study.audit()
        rows = list(csv.DictReader(io.StringIO(trace)))
        self.assertEqual(len(rows), 1170)
        self.assertEqual(len({(x["day"], x["opportunity_id"]) for x in rows}), 390)
        self.assertEqual(set(x["policy"] for x in rows), {"baseline", "candidate", "do_nothing"})
        self.assertFalse(
            any(
                "pnl" in key.lower() or "target" in key.lower() or "exit" in key.lower()
                for key in rows[0]
            )
        )
        self.assertFalse(r["new_policy_outcomes_scored"])
        self.assertFalse(r["new_campaign_enrolled"])
        self.assertFalse(r["deployment_authorized"])
        self.assertTrue(r["original_eligibility_future_dependent"])
        self.assertEqual(r["status"], "UNREGISTERED_PROPOSAL_ACTIONS_ONLY")
        self.assertEqual(r["sessions"][-1]["policies"]["candidate"]["proposed_active"], 0)
        self.assertEqual(r["sessions"][-1]["policies"]["baseline"]["proposed_active"], 1)

    def test_relocated_sources_and_published_outputs_recompute(self):
        expected = study.verify(study.PUBLICATION)
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            shutil.copytree(parent.PUBLICATION, source)
            self.assertEqual(study.audit(source)[0], expected)
            out = Path(directory) / "result"
            study.write(source, out)
            self.assertEqual(study.verify(out, source), expected)

    def test_reindexed_recipe_actions_and_outcome_claims_are_rejected(self):
        for kind in ("recipe", "actions", "claim"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                out = Path(directory) / "result"
                shutil.copytree(study.PUBLICATION, out)
                if kind == "recipe":
                    p = out / "proposal.json"
                    p.write_text(p.read_text().replace('"5"', '"0"'))
                elif kind == "actions":
                    p = out / "actions.csv"
                    p.write_text(p.read_text() + "forged")
                else:
                    p = out / "result.json"
                    value = core.strict_json(p.read_bytes())
                    value["new_policy_outcomes_scored"] = True
                    p.write_bytes(core.encoded(value))
                reindex(out)
                with self.assertRaises(ValueError):
                    study.verify(out)

    def test_cli_and_local_report_do_not_submit_or_create_studies(self):
        with tempfile.TemporaryDirectory() as directory:
            sink = io.StringIO()
            with redirect_stdout(sink):
                self.assertEqual(study.main(["--verify", "--out", str(study.PUBLICATION)]), 0)
                self.assertEqual(
                    study.main(["--verify", "--out", str(Path(directory) / "missing")]), 2
                )
            self.assertNotIn(directory, sink.getvalue())
            store = Path(directory) / "store"
            host = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
            thread = Thread(target=host.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            url = f"http://127.0.0.1:{host.server_port}/cost-gate-proposal"
            try:
                with opener.open(url + ".html") as response:
                    self.assertIn("UNREGISTERED", response.read().decode())
                with opener.open(url + ".json") as response:
                    raw = response.read()
                    self.assertEqual(raw, study.SPEC.read_bytes())
                    self.assertEqual(core.strict_json(raw), study.specification())
                with self.assertRaises(HTTPError) as error:
                    opener.open(Request(url + ".json", headers={"Origin": "https://example.com"}))
                self.assertEqual(error.exception.code, 403)
                self.assertEqual(list(store.iterdir()), [])
            finally:
                host.shutdown()
                host.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()

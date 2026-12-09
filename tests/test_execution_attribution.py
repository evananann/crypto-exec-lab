"""Accounting identities, equal-opportunity fee weights and retained replay checks."""

from contextlib import redirect_stdout
import csv
from decimal import Decimal
from http.server import ThreadingHTTPServer
import io
from pathlib import Path
import random
import shutil
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, ProxyHandler, build_opener

from research.bot import core, execution_attribution as study, released_execution as parent, server


def quotes(decision="100", arrival="101", exit_mid="102", half="0.01"):
    q = {}
    for role, mid in (("decision", decision), ("entry", arrival), ("exit", exit_mid)):
        mid, spread = Decimal(mid), Decimal(half)
        q[role + "_bid"], q[role + "_ask"] = str(mid - spread), str(mid + spread)
    return q


def part(side=1, prediction="2", q=None, quantity=".001", fee="5"):
    return dict(action=side, **study.components(side, prediction, q or quotes(), quantity, fee))


def reindex(root):
    (root / "checksums.json").write_bytes(
        core.encoded({p.name: core.sha(p) for p in root.iterdir() if p.name != "checksums.json"})
    )


class AccountingTests(unittest.TestCase):
    def test_long_and_short_reconcile_independent_fill_cashflows(self):
        q = quotes()
        for side in (-1, 1):
            with self.subTest(side=side):
                r = part(side, q=q)
                entry = Decimal(q["entry_ask" if side == 1 else "entry_bid"])
                end = Decimal(q["exit_bid" if side == 1 else "exit_ask"])
                cash = Decimal(".001") * (side * (end - entry) - (entry + end) * Decimal(".0005"))
                self.assertAlmostEqual(
                    float(r["quoted_net_bps"]), float(cash / Decimal(".1") * 10000)
                )
                self.assertAlmostEqual(
                    float(
                        r["decision_mid_markout_bps"]
                        - r["entry_mid_change_cost_bps"]
                        - r["spread_cross_cost_bps"]
                        - r["commission_cost_bps"]
                    ),
                    float(r["quoted_net_bps"]),
                )

    def test_entry_mid_change_can_help_and_is_not_forced_to_be_a_cost(self):
        long = part(q=quotes(arrival="99"))
        short = part(-1, q=quotes(arrival="101"))
        self.assertLess(long["entry_mid_change_cost_bps"], 0)
        self.assertLess(short["entry_mid_change_cost_bps"], 0)
        self.assertGreaterEqual(long["spread_cross_cost_bps"], 0)

    def test_forecast_error_is_separate_from_realized_cash_accounting(self):
        small, huge = part(prediction="2"), part(prediction="200")
        self.assertEqual(small["quoted_net_bps"], huge["quoted_net_bps"])
        self.assertEqual(huge["forecast_gap_bps"] - small["forecast_gap_bps"], 198)
        self.assertEqual(
            small["signed_forecast_bps"] - small["forecast_gap_bps"],
            small["decision_mid_markout_bps"],
        )

    def test_own_notional_fee_exposure_is_not_assumed_to_be_two(self):
        r = part(q=quotes(arrival="101", exit_mid="150", half="0"))
        self.assertEqual(r["fee_exposure_factor"], Decimal("2.51"))
        self.assertEqual(r["commission_cost_bps"], Decimal("12.55"))
        self.assertEqual(part(quantity="2"), part(quantity=".001"))

    def test_seeded_price_paths_preserve_both_side_identities(self):
        rng = random.Random(29)
        for _ in range(100):
            d, a, e = (Decimal(rng.randrange(10000, 1000000)) / 100 for _ in range(3))
            q = quotes(str(d), str(a), str(e))
            for side in (-1, 1):
                r = part(side, q=q)
                self.assertAlmostEqual(
                    float(
                        r["decision_mid_markout_bps"]
                        - r["entry_mid_change_cost_bps"]
                        - r["spread_cross_cost_bps"]
                    ),
                    float(r["quoted_gross_bps"]),
                    places=8,
                )

    def test_frontier_uses_equal_opportunity_bps_weights_not_dollar_pooling(self):
        first = part(q=quotes("100", "100", "102", "0"))
        second = part(q=quotes("10000", "10000", "9998", "0"))
        r = study.aggregate([first, second])
        boundary = r["fee_frontier"]["signed_break_even_fee_bps_per_fill"]
        self.assertAlmostEqual(boundary, 198 / 4.0198)
        # The two dollar gains cancel at equal quantity; pooling dollars gives a different estimand.
        self.assertGreater(boundary, 0)
        means = r["mean_bps_per_opportunity"]
        self.assertAlmostEqual(
            means["quoted_gross_bps"] - means["fee_exposure_factor"] * boundary, 0
        )

    def test_no_actions_and_unknown_utilities_do_not_invent_zero_fee_boundaries(self):
        zero = dict(
            action=0,
            **dict.fromkeys(study.COMPONENTS, Decimal(0)),
            signed_forecast_bps=None,
            forecast_gap_bps=None,
        )
        unknown = dict(
            action=1,
            **dict.fromkeys((*study.COMPONENTS, "signed_forecast_bps", "forecast_gap_bps")),
        )
        r = study.aggregate([zero])
        self.assertEqual(r["fee_frontier"]["status"], "NO_ACTIONS_NO_FEE_FRONTIER")
        self.assertEqual(r["observed_accounting_diagnosis"], "NO_ACTIONS_NO_ECONOMIC_DIAGNOSIS")
        self.assertIsNone(r["fee_frontier"]["signed_break_even_fee_bps_per_fill"])
        r = study.aggregate([zero, unknown])
        self.assertEqual(r["fee_frontier"]["status"], "UNKNOWN_UTILITY")
        self.assertEqual(r["observed_accounting_diagnosis"], "UNKNOWN_UTILITY")
        self.assertTrue(all(v is None for v in r["mean_bps_per_opportunity"].values()))
        self.assertIsNone(r["active_mean_forecast_gap_bps"])

    def test_negative_gross_has_no_nonnegative_fee_rescue_and_abstentions_keep_denominator(self):
        loss = part(q=quotes(exit_mid="99"))
        r = study.aggregate([loss])
        self.assertLess(r["fee_frontier"]["signed_break_even_fee_bps_per_fill"], 0)
        self.assertEqual(
            r["fee_frontier"]["status"], "NO_NONNEGATIVE_FEE_PRODUCES_POSITIVE_UTILITY"
        )
        zero = dict(
            action=0,
            **dict.fromkeys(study.COMPONENTS, Decimal(0)),
            signed_forecast_bps=None,
            forecast_gap_bps=None,
        )
        diluted = study.aggregate([loss, zero])
        self.assertEqual(diluted["active_opportunities"], 1)
        self.assertAlmostEqual(
            diluted["mean_bps_per_opportunity"]["quoted_net_bps"],
            r["mean_bps_per_opportunity"]["quoted_net_bps"] / 2,
        )
        self.assertEqual(diluted["fee_frontier"], r["fee_frontier"])

    def test_invalid_numbers_sides_and_crossed_books_fail_closed(self):
        for changes in (
            dict(side=True),
            dict(side=0),
            dict(prediction="NaN"),
            dict(fee="-1"),
            dict(quantity="0"),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                part(**changes)
        q = quotes()
        q["entry_bid"] = "999"
        with self.assertRaises(ValueError):
            part(q=q)


class RetainedTests(unittest.TestCase):
    def test_parent_verdicts_all_opportunities_and_known_cost_identity_remain(self):
        r, trace = study.calculate()
        rows = list(csv.DictReader(io.StringIO(trace)))
        self.assertEqual(len(rows), 1170)
        self.assertEqual(len({(x["day"], x["opportunity_id"]) for x in rows}), 390)
        self.assertEqual(set(x["policy"] for x in rows), {"baseline", "candidate", "do_nothing"})
        candidate = r["sessions"][-1]["policies"]["candidate"]
        self.assertEqual(candidate["active_opportunities"], 1)
        self.assertEqual(
            candidate["observed_accounting_diagnosis"], "POSITIVE_GROSS_ERASED_BY_FEES"
        )
        self.assertEqual(
            r["sessions"][-1]["policies"]["baseline"]["observed_accounting_diagnosis"],
            "NONPOSITIVE_GROSS_BEFORE_FEES",
        )
        self.assertAlmostEqual(candidate["active_mean_forecast_gap_bps"], 9.50718426978825)
        self.assertEqual(candidate["mean_bps_per_opportunity"]["entry_mid_change_cost_bps"], 0)
        self.assertAlmostEqual(
            candidate["mean_bps_per_opportunity"]["quoted_net_bps"] * 130, -9.52253790394006
        )
        self.assertGreater(candidate["fee_frontier"]["signed_break_even_fee_bps_per_fill"], 0)
        self.assertLess(candidate["fee_frontier"]["signed_break_even_fee_bps_per_fill"], 0.24)
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        self.assertFalse(r["deployment_authorized"])
        self.assertFalse(r["statistical_inference_performed"])

    def test_published_figure_and_metrics_recompute_and_source_is_relocatable(self):
        expected = study.verify(study.PUBLICATION)
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            shutil.copytree(parent.PUBLICATION, source)
            self.assertEqual(study.calculate(source)[0], expected)
            out = Path(directory) / "result"
            study.write(source, out)
            self.assertEqual(study.verify(out, source), expected)

    def test_reindexed_metric_chart_and_ledger_forgery_is_detected(self):
        for filename in ("result.json", "waterfall.svg", "opportunities.csv"):
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as directory:
                out = Path(directory) / "result"
                shutil.copytree(study.PUBLICATION, out)
                p = out / filename
                if filename.endswith("json"):
                    r = core.strict_json(p.read_bytes())
                    r["sessions"][-1]["policies"]["candidate"]["active_mean_forecast_gap_bps"] = 0
                    p.write_bytes(core.encoded(r))
                else:
                    p.write_text(p.read_text() + "forged")
                reindex(out)
                with self.assertRaises(ValueError):
                    study.verify(out)

    def test_chart_is_deterministic_under_unrelated_plot_styles(self):
        import matplotlib as mpl

        r, _ = study.calculate()
        original = study.chart(r)
        with mpl.rc_context(
            {"font.size": 30, "axes.facecolor": "pink", "svg.hashsalt": "unrelated"}
        ):
            self.assertEqual(study.chart(r), original)

    def test_cli_verification_and_failures_keep_paths_private(self):
        sink = io.StringIO()
        with redirect_stdout(sink), tempfile.TemporaryDirectory() as directory:
            self.assertEqual(study.main(["--verify", "--out", str(study.PUBLICATION)]), 0)
            self.assertEqual(study.main(["--verify", "--out", str(Path(directory) / "missing")]), 2)
            self.assertNotIn(directory, sink.getvalue())

    def test_local_report_route_checks_outputs_and_releases_its_gate_after_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            host = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(Path(directory)))
            thread = Thread(target=host.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            url = f"http://127.0.0.1:{host.server_port}/execution-attribution.html"
            try:
                with patch.object(study, "verify", side_effect=ValueError("private-source-path")):
                    with self.assertRaises(HTTPError) as error:
                        opener.open(url)
                    self.assertEqual(error.exception.code, 409)
                    self.assertNotIn(b"private-source-path", error.exception.read())
                with opener.open(url) as response:
                    page = response.read().decode()
                    self.assertIn("Active-only forecast diagnosis", page)
                    self.assertIn("DO NOT DEPLOY", page)
                    self.assertIn("<svg", page)
                with self.assertRaises(HTTPError) as error:
                    opener.open(Request(url, headers={"Origin": "https://example.com"}))
                self.assertEqual(error.exception.code, 403)
                self.assertEqual(list(Path(directory).iterdir()), [])
            finally:
                host.shutdown()
                host.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()

"""Outcome-free feature extraction and raw-witness replay boundaries."""

from contextlib import redirect_stdout
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
from http.server import ThreadingHTTPServer
import io
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from urllib.request import ProxyHandler, build_opener

from research.bot import core, source_model_features as features, server
from research.roadmap.empirical_pipeline import Book

T = 1000000
NS = features.source.NS
CALENDAR = dict(start_ms=T, end_ms=T + 1, grid_ms=1)


def book(stamp, mid="100", venue="okx", receive=None):
    mid = Decimal(mid)
    return Book(
        stamp,
        stamp - 1 if receive is None else receive,
        venue,
        mid - Decimal(".01"),
        mid + Decimal(".01"),
        Decimal(3),
        Decimal(1),
        "0" * 64,
        1,
        0,
    )


def books():
    cutoff = (T - 1) * NS
    return {
        venue: [book(cutoff - 1000 * NS - 1, "100", venue), book(cutoff - 1, mid, venue)]
        for venue, mid in (("okx", "100.01"), ("binance", "100.02"))
    }


def reindex(out):
    (out / "checksums.json").write_bytes(
        core.encoded({p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"})
    )


class FeatureTests(unittest.TestCase):
    def test_exact_local_leader_and_normalized_depth_formula(self):
        r = features.extract(books(), CALENDAR)[0]
        self.assertEqual(r["row"]["local_momentum_bps"], "1.000000")
        self.assertEqual(r["row"]["leader_momentum_bps"], "2.000000")
        self.assertEqual(r["row"]["local_imbalance"], "0.500000")
        self.assertEqual(r["row"]["decision_status"], "AVAILABLE")
        self.assertIsNone(r["feature_available_ns"])
        self.assertIsNone(r["forecast_available_ns"])

    def test_valid_future_suffixes_do_not_change_prefix_features_or_eligibility(self):
        prefix = books()
        expected = features.extract(prefix, CALENDAR)
        for mid in ("200", "10"):
            extended = {v: rows + [book((T + 5000) * NS, mid, v)] for v, rows in prefix.items()}
            self.assertEqual(features.extract(extended, CALENDAR), expected)

    def test_no_last_extent_gate_requires_a_future_quote(self):
        source = books()
        self.assertTrue(all(rows[-1].available_ns < (T - 1) * NS for rows in source.values()))
        self.assertEqual(
            features.extract(source, CALENDAR)[0]["row"]["decision_status"], "AVAILABLE"
        )

    def test_exact_information_boundary_is_excluded_at_current_and_lookback(self):
        source = books()
        cutoff = (T - 1) * NS
        source["okx"].append(book(cutoff, "999", "okx"))
        source["binance"].insert(1, book(cutoff - 1000 * NS, "777", "binance"))
        row = features.extract(source, CALENDAR)[0]
        self.assertEqual(row["row"]["local_momentum_bps"], "1.000000")
        self.assertEqual(row["row"]["leader_momentum_bps"], "2.000000")
        self.assertEqual(row["source_quotes"]["local_current"]["available_ns"], cutoff - 1)

    def test_quote_age_keeps_nanosecond_precision(self):
        source = books()
        cutoff = (T - 1) * NS
        source["okx"][-1].receive_ns = cutoff - 2000 * NS - 1
        row = features.extract(source, CALENDAR)[0]["row"]
        self.assertEqual(row["decision_status"], "MISSING")
        self.assertIn("local_current:STALE_QUOTE", row["missing_reason"])
        self.assertEqual(row["local_momentum_bps"], "")

    def test_queue_admission_cannot_refresh_an_old_received_quote(self):
        source = books()
        cutoff = (T - 1) * NS
        source["binance"][-1].receive_ns = cutoff - 3000 * NS
        row = features.extract(source, CALENDAR)[0]
        self.assertEqual(cutoff - row["source_quotes"]["leader_current"]["available_ns"], 1)
        self.assertIn("leader_current:STALE_QUOTE", row["row"]["missing_reason"])

    def test_missing_or_cross_connection_history_never_becomes_zero_momentum(self):
        missing = books()
        missing["okx"] = missing["okx"][1:]
        changed = books()
        changed["okx"][0].session = "older-connection"
        for source, reason in (
            (missing, "local_lookback:NO_PRIOR_QUOTE"),
            (changed, "local:CONNECTION_BOUNDARY"),
        ):
            row = features.extract(source, CALENDAR)[0]["row"]
            self.assertEqual(row["decision_status"], "MISSING")
            self.assertIn(reason, row["missing_reason"])
            self.assertEqual(row["local_momentum_bps"], "")

    def test_zero_depth_and_out_of_model_range_are_explicitly_unavailable(self):
        zero = books()
        zero["okx"][-1].bid_qty = zero["okx"][-1].ask_qty = Decimal(0)
        extreme = books()
        extreme["okx"][-1] = book((T - 1) * NS - 1, "200")
        for source, reason in ((zero, "ZERO_TOP_DEPTH"), (extreme, "MODEL_INPUT_OUT_OF_RANGE")):
            row = features.extract(source, CALENDAR)[0]["row"]
            self.assertEqual(row["decision_status"], "MISSING")
            self.assertIn(reason, row["missing_reason"])

    def test_every_opportunity_remains_after_quotes_stop(self):
        rows = features.extract(books(), dict(start_ms=T, end_ms=T + 4000, grid_ms=1000))
        summary = features.summarize(rows)
        self.assertEqual(summary["opportunities"], 4)
        self.assertEqual(summary["available"], 2)
        self.assertEqual(summary["missing"], 2)
        self.assertEqual(
            [r["row"]["decision_time_ms"] for r in rows], [str(T + i * 1000) for i in range(4)]
        )

    def test_invalid_book_availability_or_numeric_values_fail_closed(self):
        for field, value in (("receive_ns", T * NS), ("bid", "NaN")):
            row = features.extract(books(), CALENDAR)[0]
            row["source_quotes"]["local_current"][field] = value
            with self.assertRaises((ValueError, ArithmeticError)):
                features.feature_row(T, row["source_quotes"])

    def test_unsorted_book_history_is_not_repaired(self):
        source = books()
        source["okx"].reverse()
        with self.assertRaises(ValueError):
            features.extract(source, CALENDAR)

    def test_exact_rounding_near_six_decimal_ties(self):
        half = Fraction(1, 2 * 10**6)
        tiny = Fraction(1, 10**60)
        self.assertEqual(features.rounded(half), "0.000000")
        self.assertEqual(features.rounded(half + tiny), "0.000001")
        self.assertEqual(features.rounded(-half + tiny), "0.000000")
        self.assertEqual(features.rounded(-half - tiny), "-0.000001")

    def test_reused_normalized_position_must_have_one_consistent_witness(self):
        rows = features.extract(books(), dict(start_ms=T, end_ms=T + 2000, grid_ms=1000))
        features.consistent_witnesses(rows)
        rows[1]["source_quotes"]["local_current"]["bid"] = "99"
        with self.assertRaises(ValueError):
            features.consistent_witnesses(rows)

    def test_observed_more_recent_predeadline_witness_prevents_older_selection(self):
        rows = features.extract(books(), dict(start_ms=T, end_ms=T + 2000, grid_ms=1000))
        rows[0]["source_quotes"]["local_current"] = deepcopy(
            rows[0]["source_quotes"]["local_lookback"]
        )
        with self.assertRaises(ValueError):
            features.consistent_witnesses(rows)


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_all_three_original_calendars_and_delivery_block_remain(self):
        r = features.verify(features.PUBLICATION)
        self.assertEqual(r["total_opportunities"], 390)
        self.assertEqual(r["available_opportunities"], 390)
        self.assertEqual(set(r["sessions"]), set(features.source.DAYS))
        for day, s in r["sessions"].items():
            self.assertEqual(s["opportunities"], 130)
            self.assertFalse(s["model_runner_input_ready"])
            lines = (features.PUBLICATION / (day + "-witness.jsonl")).read_bytes().splitlines()
            self.assertTrue(
                all(
                    core.strict_json(line)["feature_available_ns"] is None
                    and core.strict_json(line)["forecast_available_ns"] is None
                    for line in lines
                )
            )
        for flag in (
            "models_fitted",
            "forecasts_generated",
            "statistical_inference_performed",
            "research_advancement_authorized",
            "deployment_authorized",
            "source_clock_authenticated",
        ):
            self.assertIs(r[flag], False)
        self.assertEqual(r["new_market_observations"], 0)
        self.assertEqual(r["account_actions_performed"], 0)

    def test_packet_deliberately_does_not_invent_a_ready_model_feature_csv(self):
        from research.bot import cost_gate_trial as trial, prelabel_models as models

        c = trial.contract(core.strict_json((trial.EXAMPLE / "request.json").read_bytes()))
        raw = (features.PUBLICATION / "2026-12-02-features.csv").read_bytes()
        with self.assertRaises(ValueError):
            trial.parsed(raw, models.FEATURES, c)

    def test_reindexed_derived_csv_or_summary_tampering_is_recomputed(self):
        out = self.root / "copy"
        shutil.copytree(features.PUBLICATION, out)
        p = out / "2026-12-02-features.csv"
        p.write_bytes(p.read_bytes().replace(b"AVAILABLE", b"MISSING", 1))
        reindex(out)
        with self.assertRaises(ValueError):
            features.verify(out)

    def test_reindexed_fabricated_delivery_time_is_rejected(self):
        out = self.root / "copy"
        shutil.copytree(features.PUBLICATION, out)
        p = out / "2026-12-02-witness.jsonl"
        rows = [core.strict_json(line) for line in p.read_bytes().splitlines()]
        rows[0]["forecast_available_ns"] = rows[0]["information_deadline_ns"] + 1
        p.write_bytes(b"".join(core.encoded(row).replace(b"\n", b"") + b"\n" for row in rows))
        reindex(out)
        with self.assertRaises(ValueError):
            features.verify(out)

    def test_cli_rejects_partial_or_wrong_original_archives_without_private_errors(self):
        log = io.StringIO()
        with redirect_stdout(log):
            code = features.main(
                [
                    "--archives",
                    str(self.root / "missing-private-archives"),
                    "--out",
                    str(self.root / "incomplete"),
                ]
            )
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED_SOURCE_MODEL_FEATURES", log.getvalue())
        self.assertNotIn(str(self.root), log.getvalue())
        self.assertFalse((self.root / "incomplete/result.json").exists())

    def test_relocated_derived_packet_is_verifiable_but_not_raw_selection_proof(self):
        out = self.root / "relocated"
        shutil.copytree(features.PUBLICATION, out)
        r = features.verify(out)
        self.assertIn("original archive replay", " ".join(r["limitations"]).lower())
        self.assertEqual(r["total_opportunities"], 390)

    def test_read_only_workbench_report(self):
        store = self.root / "store"
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
        Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        response = build_opener(ProxyHandler({})).open(
            f"http://127.0.0.1:{http.server_port}/source-model-features.html"
        )
        self.assertEqual(response.status, 200)
        self.assertIn(b"delivery times remain unknown", response.read())
        self.assertEqual(list(store.iterdir()), [])


if __name__ == "__main__":
    unittest.main()

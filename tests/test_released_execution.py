"""Original-clock sampling and retained-source economic replay integrity."""

from contextlib import redirect_stdout
from copy import deepcopy
import csv
from decimal import Decimal
from http.server import ThreadingHTTPServer
import io
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener, Request

from research.bot import core, released_execution as study, server
from research.roadmap.empirical_pipeline import Book

NS = study.NS
T = 10000


def book(when, bid="100", ask="100.1", qty=".002"):
    return Book(
        when,
        when - 1,
        "original-session",
        Decimal(bid),
        Decimal(ask),
        Decimal(qty),
        Decimal(qty),
        "0" * 64,
        4,
        123,
    )


def source():
    return {
        "okx": [
            book((T - 1) * NS),
            book((T + 49) * NS, "101", "101.1"),
            book((T + 4999) * NS, "102", "102.1"),
            book((T + 6000) * NS),
        ],
        "binance": [],
    }


def forecast(eligible="1"):
    return dict(
        opportunity_id="writer-10000",
        decision_time_ms=str(T),
        eligible=eligible,
        exclusion_reason="" if eligible == "1" else "unavailable",
    )


def parsed(raw):
    return list(csv.DictReader(io.StringIO(raw.decode())))


def reindex(out):
    (out / "checksums.json").write_bytes(
        core.encoded({p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"})
    )


class QuoteAdapterTests(unittest.TestCase):
    def test_selects_causal_writer_book_and_keeps_normalized_btc_size_and_raw_witness(self):
        raw, witnesses = study.quote_ledger(source(), [forecast()], study.plan())
        row = parsed(raw)[0]
        self.assertEqual(row["quote_status"], "AVAILABLE")
        self.assertEqual(
            (row["decision_bid"], row["entry_bid"], row["exit_bid"]), ("100", "101", "102")
        )
        self.assertEqual(row["entry_ask_size"], "0.002")
        q = witnesses[0]["source_quotes"]["entry"]
        self.assertEqual(q["available_ns"], (T + 49) * NS)
        self.assertEqual(q["age_ns"], NS)
        self.assertEqual((q["raw_line_1based"], q["uncompressed_byte_offset"]), (4, 123))

    def test_exact_boundary_and_future_quotes_do_not_enter_the_earlier_action(self):
        books = source()
        books["okx"].insert(1, book(T * NS, "1", "2"))
        row = parsed(study.quote_ledger(books, [forecast()], study.plan())[0])[0]
        self.assertEqual(row["decision_bid"], "100")
        self.assertEqual(row["entry_bid"], "101")

    def test_nanosecond_staleness_is_not_hidden_by_millisecond_rounding(self):
        books = source()
        books["okx"][0] = book((T - 2000) * NS - 1)
        raw, witnesses = study.quote_ledger(books, [forecast()], study.plan())
        row = parsed(raw)[0]
        self.assertEqual(row["quote_status"], "MISSING")
        self.assertEqual(row["missing_reason"], "decision_unavailable")
        self.assertIsNone(witnesses[0]["source_quotes"]["decision"])
        self.assertTrue(all(row[k] == "" for k in study.forecast_execution.FIELDS[4:]))
        books["okx"][0] = book((T - 2000) * NS)
        self.assertEqual(
            parsed(study.quote_ledger(books, [forecast()], study.plan())[0])[0]["quote_status"],
            "AVAILABLE",
        )

    def test_ceiling_conversion_preserves_exact_availability_in_lineage(self):
        books = source()
        books["okx"][0] = book(T * NS - 1)
        raw, witnesses = study.quote_ledger(books, [forecast()], study.plan())
        self.assertEqual(parsed(raw)[0]["decision_quote_time_ms"], str(T))
        self.assertEqual(witnesses[0]["source_quotes"]["decision"]["available_ns"], T * NS - 1)
        self.assertEqual(witnesses[0]["source_quotes"]["decision"]["age_ns"], 1)

    def test_exit_is_decision_relative_and_does_not_use_a_later_quote(self):
        books = source()
        books["okx"].insert(-1, book((T + 5001) * NS, "1000", "1001"))
        raw, _ = study.quote_ledger(books, [forecast()], study.plan())
        self.assertEqual(parsed(raw)[0]["exit_bid"], "102")

    def test_no_forward_fill_after_source_extent_and_all_calendar_rows_remain(self):
        books = source()
        books["okx"] = books["okx"][:2]
        raw, witnesses = study.quote_ledger(books, [forecast(), forecast("0")], study.plan())
        rows = parsed(raw)
        self.assertEqual(rows[0]["quote_status"], "MISSING")
        self.assertIn("exit_unavailable", rows[0]["missing_reason"])
        self.assertEqual(rows[1]["quote_status"], "EXCLUDED")
        self.assertEqual(rows[1]["missing_reason"], "unavailable")
        self.assertEqual(witnesses[1]["source_quotes"], {})

    def test_changed_fixed_recipe_and_missing_archive_set_fail_before_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            changed = root / "plan.json"
            value = study.plan()
            value["threshold_bps"] = "1"
            changed.write_bytes(core.encoded(value))
            with patch.object(study, "PLAN", changed), self.assertRaises(ValueError):
                study.plan()
            with self.assertRaises(ValueError):
                study.write(root / "absent", root / "result")
            self.assertFalse((root / "result").exists())


class PublicationTests(unittest.TestCase):
    def test_all_three_dates_original_calendars_and_controls_recompute(self):
        r = study.verify(study.PUBLICATION)
        self.assertEqual([s["day"] for s in r["sessions"]], list(study.DAYS))
        self.assertEqual(sum(s["execution"]["total_opportunities"] for s in r["sessions"]), 390)
        for s in r["sessions"]:
            self.assertEqual(s["execution"]["paired_known_utilities"], 130)
            self.assertEqual(
                set(s["execution"]["policies"]), {"baseline", "candidate", "do_nothing"}
            )
            self.assertFalse(s["execution"]["deployment_authorized"])
        self.assertEqual(
            [
                s["execution"]["policies"]["candidate"]["active_opportunities"]
                for s in r["sessions"]
            ],
            [0, 0, 1],
        )
        e = r["sessions"][-1]["execution"]
        self.assertEqual(e["disposition"], "INCREMENTAL_BUT_NONPOSITIVE_VS_ABSTAIN")
        self.assertLess(e["policies"]["candidate"]["mean_net_bps"], 0)
        self.assertGreater(e["mean_paired_incremental_bps"], 0)
        self.assertFalse(r["statistical_inference_performed"])
        self.assertFalse(r["formal_conclusion_authorized"])

    def test_altered_parent_summaries_and_reindexed_lineage_fail(self):
        for kind in ("parent", "lineage", "authorization"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                out = Path(directory) / "copy"
                shutil.copytree(study.PUBLICATION, out)
                if kind == "lineage":
                    p = out / (study.DAYS[0] + "-lineage.jsonl")
                    rows = [core.strict_json(line) for line in p.read_bytes().splitlines()]
                    rows[0]["source_quotes"]["entry"]["segment_sha256"] = "0" * 64
                    p.write_bytes(
                        b"".join(core.encoded(row).replace(b"\n", b"") + b"\n" for row in rows)
                    )
                else:
                    p = out / "result.json"
                    r = core.strict_json(p.read_bytes())
                    if kind == "parent":
                        r["sessions"][0]["forecast_metrics"]["candidate"]["mae_bps"] = 0
                    else:
                        r["deployment_authorized"] = True
                    p.write_bytes(core.encoded(r))
                reindex(out)
                with self.assertRaises(core.StudyError):
                    study.verify(out)

    def test_lineage_wrong_times_prices_and_depth_are_not_accepted_by_checksums_alone(self):
        day = study.DAYS[0]
        raw = (study.PUBLICATION / (day + "-lineage.jsonl")).read_bytes()
        quotes = (study.PUBLICATION / (day + "-quotes.csv")).read_bytes()
        original = [core.strict_json(line) for line in raw.splitlines()]
        for key, value in (
            ("available_ns", 0),
            ("bid", "1"),
            ("bid_qty", "1"),
            ("evaluation_time_ns", 0),
            ("raw_line_1based", 0),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                rows = deepcopy(original)
                rows[0]["source_quotes"]["entry"][key] = value
                study.check_lineage(
                    b"".join(core.encoded(row).replace(b"\n", b"") + b"\n" for row in rows),
                    quotes,
                    day,
                )

    def test_relocated_artifact_verifies_and_cli_errors_do_not_echo_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "portable"
            shutil.copytree(study.PUBLICATION, out)
            sink = io.StringIO()
            with redirect_stdout(sink):
                self.assertEqual(
                    study.main(["--verify", "--out", str(out), "--compare-published"]), 0
                )
                self.assertEqual(
                    study.main(
                        ["--archives", str(out / "private-missing"), "--out", str(out / "missing")]
                    ),
                    2,
                )
            self.assertNotIn(directory, sink.getvalue())

    def test_verified_html_route_is_read_only_and_enforces_local_origin(self):
        with tempfile.TemporaryDirectory() as directory:
            host = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(Path(directory)))
            thread = Thread(target=host.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            base = f"http://127.0.0.1:{host.server_port}/released-forecast-execution.html"
            try:
                with opener.open(base) as response:
                    text = response.read().decode()
                    self.assertIn("DO NOT DEPLOY", text)
                    self.assertIn("INCREMENTAL_BUT_NONPOSITIVE_VS_ABSTAIN", text)
                with self.assertRaises(HTTPError) as error:
                    opener.open(Request(base, headers={"Origin": "https://example.com"}))
                self.assertEqual(error.exception.code, 403)
                self.assertEqual(list(Path(directory).iterdir()), [])
            finally:
                host.shutdown()
                host.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()

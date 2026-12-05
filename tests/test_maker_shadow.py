"""Native-clock selection, archived source checks and honest retained diagnostics."""

import copy
from decimal import Decimal
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import shutil
import tarfile
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from research.bot import core, maker_decisions, maker_shadow as shadow
from research.bot.server import handler
from research.roadmap.empirical_pipeline import Book
from tests.test_capture_qualification import fixture

T = 1_000_000
RULE = core.strict_json(maker_decisions.EXAMPLE.read_bytes())["policy_recipe"]
CALENDAR = dict(start_ms=T, end_ms=T + 1, grid_ms=1)


def book(t, mid="100", venue="okx"):
    mid = Decimal(mid)
    return Book(
        t,
        t - 1,
        venue,
        mid - Decimal(".001"),
        mid + Decimal(".001"),
        Decimal(1),
        Decimal(1),
        "0" * 64,
        1,
        0,
    )


def books():
    return {
        venue: [
            book((T - 150) * shadow.NS, "100", venue),
            book((T - 50) * shadow.NS, mid, venue),
            book((T + 1) * shadow.NS, "100", venue),
        ]
        for venue, mid in [("okx", "99.995"), ("binance", "99.975")]
    }


def reindex(folder):
    (folder / "checksums.json").write_bytes(
        core.encoded({p.name: core.sha(p) for p in folder.iterdir() if p.name != "checksums.json"})
    )


class NativePolicyTraceTests(unittest.TestCase):
    def test_formula_matches_existing_reference_on_aligned_quotes(self):
        native = shadow.traces(books(), CALENDAR, RULE)[0]
        reference = maker_decisions.evaluate(
            core.strict_json(maker_decisions.EXAMPLE.read_bytes())
        )["decisions"][0]
        for key in (
            "local_return_bps",
            "leader_return_bps",
            "leader_minus_local_return_bps",
            "local_adverse_score_bps",
            "candidate_adverse_score_bps",
            "local_action",
            "candidate_action",
        ):
            self.assertEqual(native[key], reference[key])

    def test_retains_both_sides_and_exact_calendar(self):
        rows = shadow.traces(books(), dict(start_ms=T, end_ms=T + 2, grid_ms=1), RULE)
        self.assertEqual(
            [(r["decision_time_ns"], r["side"]) for r in rows],
            [(t * shadow.NS, s) for t in (T, T + 1) for s in ("bid", "ask")],
        )
        self.assertEqual(rows[0]["source_quotes"], rows[1]["source_quotes"])
        self.assertEqual(rows[0]["candidate_action"], "CANCEL")
        self.assertEqual(rows[1]["candidate_action"], "KEEP")

    def test_nanosecond_boundary_does_not_round_future_quote_into_window(self):
        source = books()
        boundary = (T - 150) * shadow.NS
        source["okx"].insert(1, book(boundary + 1, "1"))
        rows = shadow.traces(source, CALENDAR, RULE)
        self.assertEqual(rows[0]["source_quotes"]["local"]["start"]["available_ns"], boundary)
        self.assertEqual(rows[0]["local_action"], "KEEP")

    def test_future_quote_and_price_does_not_change_decisions(self):
        source = books()
        before = shadow.traces(source, CALENDAR, RULE)
        for venue in source:
            source[venue].append(book((T + 2) * shadow.NS, "100000", venue))
        self.assertEqual(shadow.traces(source, CALENDAR, RULE), before)

    def test_guard_excludes_quote_received_before_decision_but_after_cutoff(self):
        source = books()
        before = shadow.traces(source, CALENDAR, RULE)
        source["okx"].insert(2, book(T * shadow.NS - 1, "1"))
        self.assertEqual(shadow.traces(source, CALENDAR, RULE), before)

    def test_stale_boundary_blocks_actions_instead_of_keep(self):
        source = books()
        source["okx"][0] = book((T - 171) * shadow.NS)
        with patch.object(
            shadow, "score", side_effect=AssertionError("scored unavailable history")
        ):
            rows = shadow.traces(source, CALENDAR, RULE)
        self.assertTrue(all(r["status"] == "UNAVAILABLE" for r in rows))
        self.assertIsNone(rows[0]["candidate_action"])
        self.assertIn("local:start:STALE_QUOTE", rows[0]["reasons"])
        summary = shadow.summarize(rows)
        self.assertEqual(summary["total_opportunities"], 2)
        self.assertEqual(summary["unavailable_decisions"], 2)
        self.assertEqual(
            summary["boundary_age_nearest_rank"]["local:start"]["p50_ns"], 21 * shadow.NS + 1
        )
        self.assertEqual(
            summary["boundary_age_nearest_rank"]["local:start"]["observed_timestamps"], 1
        )

    def test_writer_backlog_does_not_refresh_an_old_receipt(self):
        source = books()
        source["okx"][0].receive_ns -= 30 * shadow.NS
        rows = shadow.traces(source, CALENDAR, RULE)
        point = rows[0]["source_quotes"]["local"]["start"]
        self.assertEqual(point["admission_age_ns"], 0)
        self.assertGreater(point["age_ns"], 20 * shadow.NS)
        self.assertIsNone(rows[0]["candidate_action"])
        self.assertIn("local:start:STALE_QUOTE", rows[0]["reasons"])

    def test_connection_boundary_is_not_stitched(self):
        source = books()
        source["okx"][0].session = "old"
        rows = shadow.traces(source, CALENDAR, RULE)
        self.assertIn("local:CONNECTION_BOUNDARY", rows[0]["reasons"])
        self.assertIsNone(rows[0]["local_action"])

    def test_no_backward_sort_or_extrapolation(self):
        source = books()
        source["okx"].reverse()
        with self.assertRaises(ValueError):
            shadow.traces(source, CALENDAR, RULE)
        source = books()
        source["okx"].pop()
        rows = shadow.traces(source, dict(start_ms=T + 1, end_ms=T + 2, grid_ms=1), RULE)
        self.assertIn("local:end:AFTER_QUOTE_EXTENT", rows[0]["reasons"])

    def test_future_only_stream_remains_unavailable(self):
        source = books()
        source["binance"] = source["binance"][-1:]
        row = shadow.traces(source, CALENDAR, RULE)[0]
        self.assertIsNone(row["source_quotes"]["leader"]["start"])
        self.assertIn("leader:start:BEFORE_FIRST_QUOTE", row["reasons"])

    def test_trace_verifier_rederives_gate_and_actions(self):
        source = books()
        row = shadow.traces(source, CALENDAR, RULE)[0]
        extents = {
            role: dict(first=source[v][0].available_ns, last=source[v][-1].available_ns, session=v)
            for role, v in [("local", "okx"), ("leader", "binance")]
        }
        shadow.check_trace(row, RULE, extents, {"0" * 64})
        for mutation in ("cutoff", "action", "gate", "negative_age", "price", "witness"):
            changed = copy.deepcopy(row)
            if mutation == "cutoff":
                changed["feature_cutoff_ns"] += 1
            elif mutation == "action":
                changed["candidate_action"] = "KEEP"
            elif mutation == "gate":
                changed["reasons"] = ["invented"]
            elif mutation == "negative_age":
                changed["source_quotes"]["local"]["start"]["age_ns"] = -1
            elif mutation == "price":
                changed["source_quotes"]["local"]["end"]["bid"] = "-1"
            else:
                changed["source_quotes"]["local"]["end"]["segment_sha256"] = "1" * 64
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                shadow.check_trace(changed, RULE, extents, {"0" * 64})

    def test_descriptive_counts_never_produce_economic_value(self):
        summary = shadow.summarize(shadow.traces(books(), CALENDAR, RULE))
        result = shadow.assemble({"fixture": dict(diagnostics=summary)}, RULE)
        self.assertIsNone(result["economic_result"])
        for key in (
            "economic_value_established",
            "formal_conclusion_authorized",
            "statistical_inference_performed",
            "models_fitted",
            "clock_alignment_verified",
            "venue_authenticity_established",
            "deployment_authorized",
        ):
            self.assertIs(result[key], False)
        self.assertEqual(result["independent_replication_increment"], 0)


class ReleasedPolicyArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        fixture(self.root, seconds=8)
        self.archives = self.root / "archives"
        self.publications = self.root / "publications"
        protocol = core.encoded(
            dict(
                evaluation=dict(
                    config=dict(
                        mode="sealed_spool", test=dict(start_ms=3000, end_ms=6000, grid_ms=1000)
                    )
                )
            )
        )
        bodies = {"source/protocol.json": protocol}
        for directory, prefix in [("spool", "spool/"), ("metadata", "source/metadata--")]:
            bodies.update(
                {prefix + p.name: p.read_bytes() for p in (self.root / directory).iterdir()}
            )
        index = {name: shadow.hashlib.sha256(body).hexdigest() for name, body in bodies.items()}
        for day in shadow.DAYS:
            dest = self.archives / day
            dest.mkdir(parents=True)
            archive = dest / "qualification.tar.gz"
            with tarfile.open(archive, "w:gz") as saved:
                for name, body in bodies.items():
                    info = tarfile.TarInfo(name)
                    info.size = len(body)
                    saved.addfile(info, io.BytesIO(body))
            pub = self.publications / day
            pub.mkdir(parents=True)
            (pub / "archive.json").write_bytes(
                core.encoded(
                    dict(
                        bytes=archive.stat().st_size,
                        sha256=core.sha(archive),
                        release_tag="synthetic-" + day,
                    )
                )
            )
            (pub / "archive-members.json").write_bytes(core.encoded(index))
        self.addCleanup(patch.stopall)
        patch.object(shadow, "publication", side_effect=lambda day: self.publications / day).start()
        patch.object(shadow, "bindings", return_value={"fixture": "synthetic-test-only"}).start()

    def test_full_source_restore_and_all_date_replay(self):
        out = self.root / "run"
        result = shadow.run(self.archives, out)
        self.assertEqual(result["total_opportunities"], 18)
        self.assertEqual(set(result["sessions"]), set(shadow.DAYS))
        self.assertEqual(result["decision"], "BLOCKED_FEATURE_COVERAGE")
        self.assertEqual(shadow.published(out), result)
        again = self.root / "again"
        shadow.run(self.archives, again)
        self.assertEqual(
            (out / "checksums.json").read_bytes(), (again / "checksums.json").read_bytes()
        )

    def test_tampered_archive_fails_before_extraction(self):
        path = self.archives / shadow.DAYS[0] / "qualification.tar.gz"
        with path.open("ab") as dest:
            dest.write(b"altered")
        with patch.object(
            shadow.archive_transfer,
            "checked_archive",
            side_effect=AssertionError("parsed corrupt archive"),
        ):
            with self.assertRaises(ValueError):
                shadow.restore(path, shadow.DAYS[0], self.root / "restore")

    def test_missing_date_never_becomes_a_selected_subset(self):
        shutil.rmtree(self.archives / shadow.DAYS[-1])
        out = self.root / "partial"
        with self.assertRaises((OSError, ValueError)):
            shadow.run(self.archives, out)
        self.assertTrue((out / "started.json").exists())
        self.assertFalse((out / "result.json").exists())

    def test_reindexed_action_and_calendar_changes_are_rejected(self):
        out = self.root / "run"
        shadow.run(self.archives, out)
        path = out / (shadow.DAYS[0] + ".jsonl")
        original = path.read_bytes()
        rows = [json.loads(line) for line in original.splitlines()]
        rows[0]["candidate_action"] = "KEEP"
        path.write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in rows))
        reindex(out)
        with self.assertRaises(ValueError):
            shadow.published(out)
        path.write_bytes(original)
        r = core.strict_json((out / "result.json").read_bytes())
        r["sessions"][shadow.DAYS[0]]["calendar"]["start_ms"] += 1000
        (out / "result.json").write_bytes(core.encoded(r))
        reindex(out)
        with self.assertRaises(ValueError):
            shadow.published(out)


class PublishedPolicyTests(unittest.TestCase):
    def test_publication_retains_all_missing_points(self):
        r = shadow.published()
        self.assertEqual(r["total_opportunities"], 780)
        self.assertEqual(r["unavailable_decisions"], 630)
        self.assertEqual(r["decision"], "BLOCKED_FEATURE_COVERAGE")
        self.assertIsNone(r["economic_result"])

    def test_local_view_is_read_only_and_blocks_foreign_origin(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(Path(tmp) / "store"))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/maker-shadow"
                with urlopen(url, timeout=10) as response:
                    self.assertEqual(json.load(response)["decision"], "BLOCKED_FEATURE_COVERAGE")
                with patch.object(shadow, "published", side_effect=ValueError("changed")):
                    with self.assertRaises(HTTPError) as error:
                        urlopen(url, timeout=10)
                    self.assertEqual(error.exception.code, 400)
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(url, headers={"Origin": "https://example.com"}), timeout=10)
                self.assertEqual(error.exception.code, 403)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()


if __name__ == "__main__":
    unittest.main()

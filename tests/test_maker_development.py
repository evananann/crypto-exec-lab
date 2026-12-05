"""Training-only timing boundaries, full-denominator frontiers and preserved failures."""

import copy
import io
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tarfile
import tempfile
from types import SimpleNamespace
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from research.bot.server import handler
import unittest
from unittest.mock import patch

from research.bot import core, maker_development as dev, maker_shadow as shadow
from tests import test_maker_shadow as shadow_tests
from tests.test_maker_shadow import T, RULE, CALENDAR, books, reindex


def timings():
    return dev.project(books())


def rows_for(ages):
    base = dev.analyze(timings(), CALENDAR, RULE)[0][0]
    return [dict(copy.deepcopy(base), minimum_receipt_age_ns=age) for age in ages]


class TrainingTimingTests(unittest.TestCase):
    def test_changed_reference_cannot_be_claimed_as_unchanged_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "recipe.json"
            bundle = core.strict_json(dev.maker_decisions.EXAMPLE.read_bytes())
            bundle["policy_recipe"]["max_quote_age_ms"] += 1
            source.write_bytes(core.encoded(bundle))
            with patch.object(dev.maker_decisions, "EXAMPLE", source):
                with self.assertRaises(ValueError):
                    dev.reference_rule()

    def test_projection_does_not_need_prices(self):
        source = {
            v: [SimpleNamespace(**{k: getattr(q, k) for k in dev.TIMING_FIELDS}) for q in qs]
            for v, qs in books().items()
        }
        projected = dev.project(source)
        self.assertEqual(set(projected["local"][0]), dev.TIMING_FIELDS)
        self.assertEqual(
            dev.analyze(projected, CALENDAR, RULE), dev.analyze(timings(), CALENDAR, RULE)
        )

    def test_end_boundary_admissions_and_test_payloads_are_excluded(self):
        original = timings()
        before = dev.analyze(original, CALENDAR, RULE)

        class Future(dict):
            def __getitem__(self, key):
                if key != "available_ns":
                    raise AssertionError("read a future payload")
                return super().__getitem__(key)

        for qs in original.values():
            qs.append(Future(available_ns=CALENDAR["end_ms"] * dev.NS))
            qs.append(Future(available_ns=CALENDAR["end_ms"] * dev.NS + 1))
        self.assertEqual(dev.analyze(original, CALENDAR, RULE), before)
        for extent in before[1].values():
            self.assertLess(extent["last"], CALENDAR["end_ms"] * dev.NS)

    def test_pre_roll_is_retained_for_first_training_feature(self):
        rows, extents = dev.analyze(timings(), CALENDAR, RULE)
        self.assertEqual(len(rows), 1)
        self.assertLess(rows[0]["boundaries"]["local:start"]["available_ns"], T * dev.NS)
        self.assertEqual(rows[0]["minimum_receipt_age_ns"], 1)
        self.assertEqual(extents["local"]["retained_quotes"], 2)

    def test_selected_quotes_after_feature_cutoff_stay_excluded(self):
        ts = timings()
        before = dev.analyze(ts, CALENDAR, RULE)[0]
        for qs in ts.values():
            q = dict(qs[1], available_ns=(T - 49) * dev.NS, receive_ns=(T - 49) * dev.NS - 1)
            qs.insert(2, q)
        self.assertEqual(dev.analyze(ts, CALENDAR, RULE)[0], before)

    def test_receipt_age_not_admission_age_defines_budget(self):
        ts = timings()
        ts["local"][0]["receive_ns"] -= 30 * dev.NS
        row = dev.analyze(ts, CALENDAR, RULE)[0][0]
        self.assertEqual(row["boundaries"]["local:start"]["admission_age_ns"], 0)
        self.assertEqual(row["minimum_receipt_age_ns"], 30 * dev.NS + 1)
        self.assertEqual(
            dev.summarize([row], [100], 20 * dev.NS)["reference_covered_timestamps"], 0
        )

    def test_full_denominator_does_not_make_missing_cases_reachable(self):
        summary = dev.summarize(rows_for([10, 20, None, None]), [25, 50, 75, 100], 10)
        self.assertEqual(summary["planned_timestamps"], 4)
        self.assertEqual(summary["reference_covered_timestamps"], 1)
        self.assertEqual(summary["irreducible_missing_timestamps"], 2)
        self.assertEqual(
            [r["minimum_receipt_age_ns"] for r in summary["frontier"]], [10, 20, None, None]
        )
        self.assertIsNone(summary["frontier"][-1]["covered_at_budget"])

    def test_nearest_rank_uses_ceiling_and_retains_ties(self):
        summary = dev.summarize(rows_for([10, 10, 20]), [50, 100], 10)
        self.assertEqual(summary["frontier"][0]["required_timestamps"], 2)
        self.assertEqual(summary["frontier"][0]["minimum_receipt_age_ns"], 10)
        self.assertEqual(summary["frontier"][0]["covered_at_budget"], 2)
        self.assertEqual(summary["frontier"][1]["minimum_receipt_age_ns"], 20)

    def test_same_source_quote_can_inflate_coverage_without_a_new_return(self):
        ts = timings()
        for qs in ts.values():
            qs[1] = dict(qs[1], available_ns=(T - 49) * dev.NS, receive_ns=(T - 49) * dev.NS - 1)
        row = dev.analyze(ts, CALENDAR, RULE)[0][0]
        self.assertEqual(row["minimum_receipt_age_ns"], 100 * dev.NS + 1)
        summary = dev.summarize([row], [100], 20 * dev.NS)
        self.assertEqual(summary["reference_covered_timestamps"], 0)
        self.assertEqual(summary["frontier"][0]["same_quote_timestamps"], dict(local=1, leader=1))

    def test_connection_boundary_cannot_be_fixed_with_a_bigger_age_limit(self):
        ts = timings()
        ts["local"][0]["session"] = "old"
        row = dev.analyze(ts, CALENDAR, RULE)[0][0]
        self.assertIsNone(row["minimum_receipt_age_ns"])
        self.assertIn("local:CONNECTION_BOUNDARY", row["reasons"])
        self.assertIsNone(
            dev.summarize([row], [100], 20 * dev.NS)["frontier"][0]["minimum_receipt_age_ns"]
        )

    def test_empty_stream_keeps_the_calendar(self):
        ts = timings()
        ts["leader"] = []
        rows, _ = dev.analyze(ts, CALENDAR, RULE)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["minimum_receipt_age_ns"])
        self.assertIn("leader:start:BEFORE_FIRST_QUOTE", rows[0]["reasons"])

    def test_no_sorting_or_silent_invalid_timestamp_removal(self):
        for change in ("reverse", "bool", "missing", "extra_price"):
            ts = timings()
            if change == "reverse":
                ts["local"].reverse()
            elif change == "bool":
                ts["local"][0]["available_ns"] = True
            elif change == "missing":
                ts["local"][0].pop("available_ns")
            else:
                ts["local"][0]["mid"] = "100"
            with self.subTest(change=change), self.assertRaises(ValueError):
                dev.analyze(ts, CALENDAR, RULE)

    def test_invalid_frontier_numbers_and_targets_are_rejected(self):
        for ages, targets in [
            ([False], [50]),
            ([-1], [50]),
            ([float("nan")], [50]),
            ([10], [0]),
            ([10], [50, 50]),
            ([10], [100, 50]),
        ]:
            with self.subTest(ages=ages, targets=targets), self.assertRaises(ValueError):
                dev.summarize(rows_for(ages), targets, 20)

    def test_no_selection_or_new_evidence_even_when_coverage_is_complete(self):
        r = dev.assemble({}, RULE)
        self.assertEqual(r["selection_status"], "NO_RECIPE_SELECTED")
        self.assertIsNone(r["selected_recipe"])
        self.assertIsNone(r["economic_result"])
        for key in (
            "heldout_evaluation_performed",
            "economic_value_established",
            "models_fitted",
            "statistical_inference_performed",
            "formal_conclusion_authorized",
            "deployment_authorized",
        ):
            self.assertIs(r[key], False)
        self.assertEqual(r["independent_replication_increment"], 0)


class DevelopmentArchiveTests(unittest.TestCase):
    def setUp(self):
        harness = shadow_tests.ReleasedPolicyArchiveTests(
            "test_full_source_restore_and_all_date_replay"
        )
        harness.setUp()
        self.addCleanup(harness.doCleanups)
        self.root, self.archives, self.publications = (
            harness.root,
            harness.archives,
            harness.publications,
        )
        for day in dev.DAYS:
            archive = self.archives / day / "qualification.tar.gz"
            with tarfile.open(archive, "r:gz") as saved:
                bodies = {m.name: saved.extractfile(m).read() for m in saved.getmembers()}
            protocol = core.strict_json(bodies["source/protocol.json"])
            protocol["evaluation"]["config"].update(
                train=dict(start_ms=1000, end_ms=3000, grid_ms=1000), embargo_ms=0
            )
            bodies["source/protocol.json"] = core.encoded(protocol)
            with tarfile.open(archive, "w:gz") as saved:
                for name, body in bodies.items():
                    info = tarfile.TarInfo(name)
                    info.size = len(body)
                    saved.addfile(info, io.BytesIO(body))
            pub = self.publications / day
            (pub / "archive-members.json").write_bytes(
                core.encoded({k: shadow.hashlib.sha256(v).hexdigest() for k, v in bodies.items()})
            )
            (pub / "archive.json").write_bytes(
                core.encoded(
                    dict(
                        bytes=archive.stat().st_size,
                        sha256=core.sha(archive),
                        release_tag="synthetic-" + day,
                    )
                )
            )

    def test_complete_archive_run_never_calls_parent_evaluation(self):
        with patch.object(
            shadow, "published", side_effect=AssertionError("evaluated the old test calendar")
        ):
            out = self.root / "development"
            result = dev.run(self.archives, out)
            self.assertEqual(dev.published(out), result)
        self.assertEqual(len(result["sessions"]), 3)
        self.assertEqual(result["sessions"][dev.DAYS[0]]["summary"]["planned_timestamps"], 2)

    def test_source_replay_is_deterministic(self):
        a, b = self.root / "one", self.root / "two"
        dev.run(self.archives, a)
        dev.run(self.archives, b)
        self.assertEqual((a / "checksums.json").read_bytes(), (b / "checksums.json").read_bytes())

    def test_reindexed_calendar_and_budget_tampering_is_blocked(self):
        out = self.root / "run"
        dev.run(self.archives, out)
        path = out / "result.json"
        original = path.read_bytes()
        result = core.strict_json(original)
        result["sessions"][dev.DAYS[0]]["training_calendar"]["end_ms"] += 1000
        path.write_bytes(core.encoded(result))
        reindex(out)
        with self.assertRaises(ValueError):
            dev.published(out)
        path.write_bytes(original)
        result = core.strict_json(original)
        result["sessions"][dev.DAYS[0]]["summary"]["frontier"][0]["minimum_receipt_age_ns"] = 0
        path.write_bytes(core.encoded(result))
        reindex(out)
        with self.assertRaises(ValueError):
            dev.published(out)

    def test_trace_reindexing_cannot_hide_a_future_admission(self):
        out = self.root / "run"
        dev.run(self.archives, out)
        path = out / (dev.DAYS[0] + ".jsonl")
        rows = [json.loads(line) for line in path.read_bytes().splitlines()]
        rows[-1]["boundaries"]["local:end"]["available_ns"] = 4000 * dev.NS
        path.write_bytes(b"".join(json.dumps(row).encode() + b"\n" for row in rows))
        reindex(out)
        with self.assertRaises(ValueError):
            dev.published(out)


class PublishedDevelopmentTests(unittest.TestCase):
    def test_retained_training_report_reproduces(self):
        r = dev.published()
        self.assertEqual(
            sum(s["summary"]["planned_timestamps"] for s in r["sessions"].values()), 540
        )
        self.assertEqual(r["selection_status"], "NO_RECIPE_SELECTED")
        self.assertTrue(r["policy_recipe_unchanged"])

    def test_local_endpoint_reports_no_selection_and_blocks_bad_origin(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(Path(tmp) / "store"))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/maker-development"
                with urlopen(url, timeout=10) as response:
                    self.assertEqual(json.load(response)["selection_status"], "NO_RECIPE_SELECTED")
                with patch.object(dev, "published", side_effect=ValueError("altered")):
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

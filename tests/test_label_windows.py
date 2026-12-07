"""Declared interval dependence is counted without inventing leakage or independent evidence."""

from contextlib import redirect_stdout
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import random
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from research.bot import core, history, label_windows as windows


def cohort(name="a", times=(0, 2, 4), horizon=3, eligible=None):
    return dict(
        study_id=name * 32,
        candidate_ids=["single"],
        horizon_ms=horizon,
        context=dict(instrument="SYNTHETIC", clock="synthetic_time_ms", evidence_kind="synthetic"),
        points={t: True if eligible is None else eligible[i] for i, t in enumerate(times)},
    )


def brute(a, ha, b, hb):
    positive = [(x, y) for x in a for y in b if max(x, y) < min(x + ha, y + hb)]
    return dict(
        positive_duration_pairs=len(positive),
        aligned_start_pairs=sum(x == y for x, y in positive),
        identical_window_pairs=sum(x == y and ha == hb for x, y in positive),
        shifted_start_overlap_pairs=sum(x != y for x, y in positive),
        boundary_only_pairs=sum(x + ha == y or y + hb == x for x in a for y in b),
    )


class IntervalMathTests(unittest.TestCase):
    def test_count_matches_pairwise_oracle_for_unequal_horizons_and_sparse_grids(self):
        rng = random.Random(42)
        for _ in range(200):
            a, b = (
                sorted(rng.sample(range(50), rng.randrange(15))),
                sorted(rng.sample(range(50), rng.randrange(15))),
            )
            ha, hb = rng.randint(1, 20), rng.randint(1, 20)
            self.assertEqual(windows.count(a, ha, b, hb), brute(a, ha, b, hb))
            self.assertEqual(windows.count(a, ha, b, hb), windows.count(b, hb, a, ha))

    def test_shifted_starts_can_overlap_without_exact_coordinate_match(self):
        result = windows.summarize([cohort(times=(0, 10), horizon=10), cohort("b", (5, 15), 5)])
        pair = result["cross_study_pairs"][0]["jointly_eligible_targets"]
        self.assertEqual(pair["positive_duration_pairs"], 2)
        self.assertEqual(pair["aligned_start_pairs"], 0)
        self.assertEqual(pair["boundary_only_pairs"], 1)

    def test_boundary_contact_is_separate_from_positive_duration(self):
        r = windows.summarize([cohort(times=(0,), horizon=5), cohort("b", (5,), 8)])
        pair = r["cross_study_pairs"][0]["jointly_eligible_targets"]
        self.assertEqual(pair["positive_duration_pairs"], 0)
        self.assertEqual(pair["boundary_only_pairs"], 1)

    def test_masks_keep_calendar_contact_without_inventing_observed_targets(self):
        r = windows.summarize([cohort(times=(0,), eligible=[False]), cohort("b", (1,), 3)])
        pair = r["cross_study_pairs"][0]
        self.assertEqual(pair["declared_calendar"]["positive_duration_pairs"], 1)
        self.assertEqual(pair["jointly_eligible_targets"]["positive_duration_pairs"], 0)

    def test_different_declared_instruments_clocks_and_kinds_are_not_equated(self):
        for field in ["instrument", "clock", "evidence_kind"]:
            b = cohort("b")
            b["context"][field] = "other"
            self.assertEqual(windows.summarize([cohort(), b])["cross_study_pairs"], [])

    def test_same_family_is_not_reported_as_a_cross_study_pair(self):
        b = cohort()
        b["candidate_ids"] = ["other"]
        r = windows.summarize([cohort(), b])
        self.assertEqual(r["cross_study_pairs"], [])
        self.assertEqual(
            r["cohorts"][0]["within_cohort"]["eligible_targets"]["positive_duration_pairs"], 2
        )

    def test_duplicate_candidates_unsorted_times_booleans_and_invalid_horizons_fail(self):
        for key, value in [
            ("points", {2: True, 0: True}),
            ("points", {True: True}),
            ("points", {0: 1}),
            ("horizon_ms", True),
            ("horizon_ms", 0),
            ("candidate_ids", ["single", "single"]),
        ]:
            item = cohort()
            item[key] = value
            with self.assertRaises(ValueError):
                windows.summarize([item])
        with self.assertRaises(ValueError):
            windows.summarize([cohort(), cohort()])

    def test_resource_limits_fail_instead_of_returning_a_truncated_clean_result(self):
        with patch.object(windows.history_overlap, "MAX_POINTS", 2), self.assertRaises(ValueError):
            windows.summarize([cohort()])
        with patch.object(windows, "MAX_QUERIES", 2), self.assertRaises(ValueError):
            windows.summarize([cohort()])


class RetainedWindowAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = windows.demo_store(self.root / "store")

    def test_complete_source_chain_flags_shifted_windows_and_retains_prepared_request(self):
        before = {str(p): core.sha(p) for p in self.store.rglob("*") if p.is_file()}
        with patch(
            "research.bot.uncertainty.evaluate", side_effect=AssertionError("no resampling")
        ):
            r = windows.inspect(self.store)
        self.assertEqual(r["finding"], "DECLARED_CROSS_STUDY_WINDOW_OVERLAP")
        self.assertEqual(r["retained_requests"], 3)
        self.assertEqual(r["unresolved_requests"], 1)
        self.assertEqual(len(r["cohorts"]), 2)
        pair = r["cross_study_pairs"][0]["jointly_eligible_targets"]
        self.assertGreater(pair["shifted_start_overlap_pairs"], 0)
        self.assertEqual(pair["aligned_start_pairs"], 0)
        self.assertIsNone(r["independent_replications"])
        for key in [
            "statistical_inference_performed",
            "cross_study_multiplicity_corrected",
            "formal_conclusion_authorized",
            "deployment_authorized",
        ]:
            self.assertIs(r[key], False)
        self.assertEqual(
            before, {str(p): core.sha(p) for p in self.store.rglob("*") if p.is_file()}
        )
        encoded = core.encoded(r).decode()
        for private in [
            "target_bps",
            "baseline_prediction_bps",
            "candidate_prediction_bps",
            "decision_time_ms",
            "feature_cutoff_ms",
            "_overlap",
        ]:
            self.assertNotIn('"' + private + '"', encoded)

    def test_prepared_only_history_does_not_read_outcomes(self):
        import shutil

        for n in (1, 2):
            shutil.rmtree(self.store / f"{n:032x}")
        with patch.object(core, "ledger", side_effect=AssertionError("outcomes read")):
            r = windows.inspect(self.store)
        self.assertEqual(r["finding"], "INCOMPLETE_LOCAL_HISTORY")
        self.assertEqual(r["cohorts"], [])

    def test_corruption_is_retained_and_does_not_become_a_clean_absence_of_overlap(self):
        p = self.store / f"{1:032x}" / "predictions.csv"
        p.write_text("corrupt")
        r = windows.inspect(self.store)
        self.assertEqual(r["unresolved_requests"], 2)
        self.assertEqual(r["studies"][0]["state"], "UNVERIFIABLE")
        self.assertEqual(len(r["cohorts"]), 1)
        self.assertEqual(r["finding"], "INCOMPLETE_LOCAL_HISTORY")

    def test_verified_cohort_is_not_admitted_if_final_anchor_cannot_be_read(self):
        original = core.sha

        def sha(path):
            if Path(path) == self.store / f"{1:032x}" / "run/checksums.json":
                raise OSError("private-path")
            return original(path)

        with patch.object(core, "sha", side_effect=sha):
            r = windows.inspect(self.store)
        self.assertEqual(len(r["studies"]), 3)
        self.assertEqual(len(r["cohorts"]), 1)
        self.assertEqual(r["studies"][0]["state"], "UNVERIFIABLE")

    def test_empty_history_and_audit_budget_do_not_establish_independence(self):
        empty = self.root / "empty"
        empty.mkdir()
        self.assertEqual(windows.inspect(empty)["finding"], "NO_COMPLETED_FORECASTS")
        with patch.object(windows.history_overlap, "MAX_POINTS", 1), self.assertRaises(ValueError):
            windows.inspect(self.store)

    def test_paired_family_outcome_duplicates_are_collapsed(self):
        from research.bot import challengers
        from tests.test_challenger_studies import bundle

        paired = self.root / "paired"
        paired.mkdir()
        folder = paired / ("a" * 32)
        challengers.prepare(bundle(), folder)
        challengers.run(folder / "protocol.json", folder / "run")
        r = windows.inspect(paired)
        self.assertEqual(len(r["cohorts"]), 1)
        self.assertEqual(len(r["cohorts"][0]["candidate_ids"]), 2)
        self.assertEqual(r["cross_study_pairs"], [])

    def test_source_changed_during_scan_blocks_a_snapshot(self):
        original = history.study

        def changed(folder):
            result = original(folder)
            if folder.name == f"{3:032x}":
                (self.store / f"{1:032x}" / ".lock").write_text("writer")
            return result

        with patch.object(history, "study", side_effect=changed), self.assertRaises(ValueError):
            windows.inspect(self.store)

    def test_cli_demo_retains_reopenable_source_store_and_same_snapshot(self):
        out = self.root / "cli-example"
        with (
            patch("sys.argv", ["label_windows", "--demo", "--out", str(out)]),
            redirect_stdout(io.StringIO()),
        ):
            windows.main()
        saved = json.loads((out / "audit/result.json").read_bytes())
        self.assertEqual(windows.inspect(out / "studies"), saved)
        self.assertTrue(all(c["context"]["evidence_kind"] == "synthetic" for c in saved["cohorts"]))

    def test_portable_render_escapes_metadata_and_report_does_not_replace_prior_output(self):
        r = windows.inspect(self.store)
        r["cohorts"][0]["context"]["instrument"] = "<script>alert(1)</script>"
        md, html = windows.render(r)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)
        out = self.root / "report"
        windows.write(r, out)
        self.assertEqual(json.loads((out / "result.json").read_bytes()), r)
        with self.assertRaises(FileExistsError):
            windows.write(r, out)


class WindowHTTPTests(unittest.TestCase):
    def setUp(self):
        from research.bot.server import handler

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = windows.demo_store(Path(self.tmp.name) / "store")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store))
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.opener = build_opener(ProxyHandler({}))

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_get_audits_only_fixed_store_and_exports_no_targets(self):
        before = {str(p): core.sha(p) for p in self.store.rglob("*") if p.is_file()}
        with self.opener.open(self.base + "/label-windows", timeout=10) as response:
            r = json.load(response)
        self.assertEqual(r["finding"], "DECLARED_CROSS_STUDY_WINDOW_OVERLAP")
        with self.opener.open(self.base + "/label-windows.html", timeout=10) as response:
            self.assertIn(b"Forecast label windows", response.read())
        self.assertEqual(
            before, {str(p): core.sha(p) for p in self.store.rglob("*") if p.is_file()}
        )

    def test_cross_origin_arbitrary_paths_and_sanitized_failures(self):
        for path, headers, status in [
            ("/label-windows", {"Origin": "https://example.com"}, 403),
            ("/label-windows?store=/tmp", {}, 404),
        ]:
            with self.assertRaises(HTTPError) as error:
                self.opener.open(Request(self.base + path, headers=headers), timeout=10)
            self.assertEqual(error.exception.code, status)
            error.exception.close()
        with (
            patch.object(windows, "inspect", side_effect=ValueError("private-target secret")),
            self.assertRaises(HTTPError) as error,
        ):
            self.opener.open(self.base + "/label-windows", timeout=10)
        self.assertEqual(error.exception.code, 400)
        self.assertNotIn(b"private-target", error.exception.read())
        error.exception.close()

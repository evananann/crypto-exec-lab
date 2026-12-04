"""Local reuse warnings, unscored-data isolation and retained failure visibility."""

import csv
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from research.bot import challengers, core, decisions, history, history_overlap, workbench
from research.bot.server import handler
from tests.test_capture_qualification import fixture
from tests.test_challenger_studies import bundle, edit_csv


class ResearchHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = self.root / "store"
        self.store.mkdir()

    def make(self, identifier="a", b=None, run=True):
        folder = self.store / (identifier * 32)
        challengers.prepare(bundle() if b is None else b, folder)
        if run:
            challengers.run(folder / "protocol.json", folder / "run")
        return folder

    def test_within_family_pairing_is_not_cross_study_reuse(self):
        self.make()
        before = {str(p): core.sha(p) for p in self.store.rglob("*") if p.is_file()}
        with patch("research.bot.uncertainty.evaluate", side_effect=AssertionError("resampling")):
            r = history.inspect(self.store)
        self.assertEqual(r["across_study_reuse_groups"], 0)
        self.assertEqual(r["matching_outcome_groups"][0]["scope"], "WITHIN_PAIRED_FAMILY")
        self.assertIsNone(r["independent_replications"])
        self.assertFalse(r["selection_history_complete"])
        self.assertEqual(
            before, {str(p): core.sha(p) for p in self.store.rglob("*") if p.is_file()}
        )

    def test_repeated_studies_with_new_metric_or_forecasts_share_outcomes(self):
        self.make()
        b = bundle()
        b["parameters"]["metric"] = "mse"
        edit_csv(b, "candidate_prediction_bps", "-10")
        self.make("b", b)
        r = history.inspect(self.store)
        self.assertEqual(r["finding"], "REPEATED_DECLARED_OUTCOMES")
        self.assertEqual(r["across_study_reuse_groups"], 1)
        g = r["matching_outcome_groups"][0]
        self.assertEqual(len(g["members"]), 4)
        self.assertEqual({m["metric"] for m in g["members"]}, {"mae", "mse"})
        self.assertEqual(g["distinct_prediction_vectors"], 3)
        self.assertFalse(r["cross_study_multiplicity_corrected"])
        self.assertFalse(r["deployment_authorized"])

    def test_numeric_format_and_renamed_ids_do_not_create_new_outcomes(self):
        self.make()
        b = bundle()
        for c in b["candidates"]:
            rows = list(csv.DictReader(io.StringIO(c["csv"])))
            for i, row in enumerate(rows):
                row["opportunity_id"] = f"renamed-{i}"
                for name in ("target_bps", "baseline_prediction_bps", "candidate_prediction_bps"):
                    row[name] = (
                        str(core.decimal(row[name])) + "0" if "." in row[name] else row[name] + ".0"
                    )
            stream = io.StringIO()
            w = csv.DictWriter(stream, fieldnames=core.FORECAST_FIELDS, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
            c["csv"] = stream.getvalue()
        self.make("b", b)
        g = history.inspect(self.store)["matching_outcome_groups"][0]
        self.assertEqual(g["scope"], "ACROSS_STUDIES")
        self.assertEqual(g["distinct_prediction_vectors"], 2)

    def cropped(self, start=50, end=150, mask=False):
        b = bundle()
        for c in b["candidates"]:
            rows = list(csv.DictReader(io.StringIO(c["csv"])))[start:end]
            if mask:
                rows[0].update(eligible="0", exclusion_reason="missing quote")
                for field in core.FORECAST_FIELDS[4:]:
                    rows[0][field] = ""
            stream = io.StringIO()
            w = csv.DictWriter(stream, fieldnames=core.FORECAST_FIELDS, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
            c["csv"] = stream.getvalue()
            c["metadata"]["calendar"].update(
                start_ms=1000000 + start * 1000, end_ms=1000000 + end * 1000
            )
        return b

    def test_cropped_study_and_changed_mask_expose_overlap_without_row_exports(self):
        self.make()
        self.make("b", self.cropped(mask=True))
        r = history.inspect(self.store)
        self.assertEqual(r["finding"], "OVERLAPPING_DECLARED_CALENDARS")
        self.assertEqual(r["across_study_reuse_groups"], 0)
        self.assertEqual(r["cross_study_overlap_pairs"], 1)
        pair = r["overlapping_calendar_pairs"][0]
        self.assertEqual(pair["shared_calendar_points"], 100)
        self.assertEqual(pair["jointly_eligible_points"], 99)
        self.assertEqual(pair["matching_eligible_targets"], 99)
        self.assertEqual(pair["eligibility_disagreements"], 1)
        text = json.dumps(r)
        for forbidden in ('"_overlap"', '"points"', '"target_bps"', '"context"'):
            self.assertNotIn(forbidden, text)
        self.assertIsNone(r["independent_replications"])
        self.assertFalse(r["deployment_authorized"])

    def test_disjoint_calendars_and_different_instruments_do_not_overlap(self):
        self.make(b=self.cropped(0, 100))
        self.make("b", self.cropped(100, 200))
        b = bundle()
        for c in b["candidates"]:
            c["metadata"]["instrument"] = "OTHER-INSTRUMENT"
        self.make("c", b)
        r = history.inspect(self.store)
        self.assertEqual(r["cross_study_overlap_pairs"], 0)

    def test_changed_targets_warn_of_declared_coordinate_conflict(self):
        self.make()
        b = self.cropped()
        for c in b["candidates"]:
            rows = list(csv.DictReader(io.StringIO(c["csv"])))
            rows[0]["target_bps"] = "99"
            stream = io.StringIO()
            w = csv.DictWriter(stream, fieldnames=core.FORECAST_FIELDS, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
            c["csv"] = stream.getvalue()
        self.make("b", b)
        pair = history.inspect(self.store)["overlapping_calendar_pairs"][0]
        self.assertEqual(pair["matching_eligible_targets"], 99)
        self.assertEqual(pair["differing_eligible_targets"], 1)
        self.assertEqual(pair["scope"], "DECLARED_COORDINATE_OVERLAP")

    def test_overlap_budgets_block_whole_audit_instead_of_skipping_a_request(self):
        self.make()
        self.make("b", self.cropped())
        for name in ("MAX_POINTS", "MAX_COMPARISONS"):
            with patch.object(history_overlap, name, 1), self.assertRaises(ValueError):
                history.inspect(self.store)

    def test_prepared_locked_and_incomplete_runs_never_read_targets(self):
        a = self.make("a", run=False)
        b = self.make("b", run=False)
        c = self.make("c", run=False)
        (b / ".lock").touch()
        (c / "run").mkdir()
        with patch.object(core, "ledger", side_effect=AssertionError("unscored outcomes read")):
            r = history.inspect(self.store)
        self.assertEqual(
            [s["state"] for s in r["studies"]],
            ["PREPARED_UNSCORED", "IN_PROGRESS_OR_INTERRUPTED", "INCOMPLETE_RUN"],
        )
        self.assertEqual(r["finding"], "INCOMPLETE_LOCAL_HISTORY")
        self.assertEqual(r["unresolved_requests"], 3)
        self.assertTrue((a / "protocol.json").exists())

    def test_reindexed_fabricated_losses_remain_unverifiable(self):
        folder = self.make()
        child = folder / "run/candidate-a"
        r = history.read(child / "result.json")
        r["metrics"]["candidate"]["mae_bps"] += 10
        (child / "result.json").write_bytes(core.encoded(r))
        for root in (child, folder / "run"):
            inventory = root / "checksums.json"
            inventory.write_bytes(
                core.encoded(
                    {
                        str(p.relative_to(root)): core.sha(p)
                        for p in root.rglob("*")
                        if p.is_file() and p != inventory
                    }
                )
            )
        r = history.inspect(self.store)
        self.assertEqual(r["studies"][0]["state"], "UNVERIFIABLE")
        self.assertEqual(r["matching_outcome_groups"], [])
        self.assertEqual(r["finding"], "INCOMPLETE_LOCAL_HISTORY")

    def test_legitimate_blocked_family_is_retained_without_partial_advancement(self):
        b = bundle()
        edit_csv(b, "eligible", "0")
        self.make(b=b)
        r = history.inspect(self.store)
        self.assertEqual(r["studies"][0]["state"], "VERIFIED_COMPLETED")
        self.assertTrue(r["studies"][0]["conclusion"].startswith("BLOCKED"))
        self.assertEqual(r["unfingerprinted_candidates"], 2)
        self.assertEqual(r["matching_outcome_groups"], [])

    def test_empty_symlink_and_oversized_stores_never_claim_complete_history(self):
        r = history.inspect(self.store)
        self.assertEqual(r["finding"], "NO_COMPLETED_FORECASTS")
        self.assertIsNone(r["independent_replications"])
        (self.store / ("a" * 32)).symlink_to(self.root, target_is_directory=True)
        self.assertEqual(history.inspect(self.store)["studies"][0]["state"], "UNVERIFIABLE")
        (self.store / ("b" * 32)).mkdir()
        with patch.object(history, "MAX_STUDIES", 1), self.assertRaises(ValueError):
            history.inspect(self.store)

    def test_recording_result_is_fingerprinted_without_refitting(self):
        inbox = self.root / "recordings"
        (inbox / "sample").mkdir(parents=True)
        fixture(inbox / "sample", seconds=400)
        recipe = core.strict_json(
            (Path(workbench.__file__).parent / "examples/recording-recipe.json").read_bytes()
        )
        recipe["evidence_kind"] = "synthetic"
        core.save(inbox / "sample/recipe.json", recipe)
        folder = self.store / ("d" * 32)
        folder.mkdir()
        workbench.prepare(inbox, "sample", folder)
        decisions.run(folder / "protocol.json", folder / "run")
        with patch("research.autolab.native_forecast.fit", side_effect=AssertionError("refit")):
            r = history.inspect(self.store)
        self.assertEqual(r["studies"][0]["candidates"][0]["outcome_state"], "CHECKED")

    def test_local_endpoint_keeps_unknown_independence_and_blocks_foreign_origin(self):
        self.make()
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/history-audit"
            with urlopen(url, timeout=10) as response:
                self.assertIsNone(json.load(response)["independent_replications"])
            with self.assertRaises(HTTPError) as error:
                urlopen(Request(url, headers={"Origin": "https://example.com"}), timeout=10)
            self.assertEqual(error.exception.code, 403)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

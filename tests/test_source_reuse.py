"""Source identities and role reuse are provenance counts, never independent N."""

from contextlib import redirect_stdout
from copy import deepcopy
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener

from research.bot import core, source_reuse as index, server


class ReuseGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.datasets, cls.uses, cls.receipts = index.source_records()

    def rows(self):
        return [
            dict(opportunity_id=f"r{i}", decision_time_ms=str(i), target_bps="1.000")
            for i in range(130)
        ]

    def test_row_ids_and_forecasts_cannot_create_a_new_target_fingerprint(self):
        rows = self.rows()
        before = index.target_fingerprint(rows)
        for row in rows:
            row.update(opportunity_id="renamed", candidate_prediction_bps="999")
        self.assertEqual(index.target_fingerprint(rows), before)

    def test_numeric_formatting_is_normalized_without_rounding(self):
        rows = self.rows()
        before = index.target_fingerprint(rows)
        for row in rows:
            row["target_bps"] = "1.000000000000"
        self.assertEqual(index.target_fingerprint(rows), before)
        rows[0]["target_bps"] = "1.000000000000000001"
        self.assertNotEqual(index.target_fingerprint(rows), before)

    def test_target_or_declared_coordinate_changes_change_fingerprint(self):
        rows = self.rows()
        before = index.target_fingerprint(rows)
        rows[0]["target_bps"] = "2"
        self.assertNotEqual(index.target_fingerprint(rows), before)
        rows = self.rows()
        for row in rows:
            row["decision_time_ms"] = str(int(row["decision_time_ms"]) + 1000)
        self.assertNotEqual(index.target_fingerprint(rows), before)

    def test_incomplete_duplicate_nonfinite_or_noncanonical_coordinates_block(self):
        for mode in ("missing", "duplicate", "nonfinite", "timestamp"):
            rows = self.rows()
            if mode == "missing":
                rows.pop()
            elif mode == "duplicate":
                rows[1]["decision_time_ms"] = "0"
            elif mode == "nonfinite":
                rows[0]["target_bps"] = "NaN"
            else:
                rows[0]["decision_time_ms"] = "00"
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                index.target_fingerprint(rows)

    def test_dataset_identity_uses_archive_namespace_and_targets_not_report_names(self):
        d = deepcopy(self.datasets[0])
        before = index.identity(d)
        d["derived_report_name"] = "new-favorable-model"
        d["original_predictions_member_sha256"] = "0" * 64
        self.assertEqual(index.identity(d), before)
        d["archive_sha256"] = "0" * 64
        self.assertNotEqual(index.identity(d), before)

    def test_all_answer_links_collapse_to_three_source_target_datasets(self):
        r = index.analyze(self.datasets, self.uses)
        self.assertEqual(r["catalog_answer_scopes"], 8)
        self.assertEqual(len(r["mapped_answer_scopes"]), 6)
        self.assertEqual(r["unique_indexed_archives"], 3)
        self.assertEqual(r["unique_indexed_target_rows"], 390)
        self.assertEqual(r["answer_dataset_links"], 18)
        self.assertEqual(r["referenced_target_rows_with_repetition"], 2340)
        self.assertEqual(len(r["shared_target_input_pairs"]), 15)
        self.assertTrue(
            all(p["shared_target_input_rows"] == 390 for p in r["shared_target_input_pairs"])
        )
        self.assertIsNone(r["independent_replications"])
        self.assertIsNone(r["effective_sample_size"])

    def test_training_reuse_is_counted_once_not_per_derived_answer(self):
        r = index.analyze(self.datasets, self.uses)
        self.assertEqual(r["unique_original_evaluation_rows_reused_as_training"], 130)
        self.assertEqual(len(r["original_evaluation_to_training_dependencies"]), 1)
        t = r["original_evaluation_to_training_dependencies"][0]
        self.assertEqual(t["dataset_id"], self.datasets[0]["dataset_id"])
        self.assertEqual(
            set(t["training_dependency_questions"]),
            {"development_models", "training_constants", "development_loss_metrics"},
        )
        self.assertFalse(r["fresh_holdout_established"])

    def test_missing_unknown_duplicate_or_wrong_role_links_block(self):
        for mode in ("missing", "duplicate", "question", "role"):
            uses = deepcopy(self.uses)
            if mode == "missing":
                uses.pop()
            elif mode == "duplicate":
                uses[1] = dict(uses[0])
            elif mode == "question":
                uses[0]["question_id"] = "unknown"
            else:
                uses[0]["role"] = "TRAINING"
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                index.analyze(self.datasets, uses)

    def test_matching_targets_in_different_archives_stay_unresolved_not_merged(self):
        datasets = deepcopy(self.datasets)
        uses = deepcopy(self.uses)
        old = datasets[1]["dataset_id"]
        datasets[1]["target_fingerprint"] = datasets[0]["target_fingerprint"]
        datasets[1]["dataset_id"] = index.identity(datasets[1])
        for u in uses:
            if u["dataset_id"] == old:
                u["dataset_id"] = datasets[1]["dataset_id"]
        r = index.analyze(datasets, uses)
        self.assertEqual(r["unique_indexed_archives"], 3)
        self.assertEqual(len(r["unresolved_source_aliases"]), 1)
        self.assertIsNone(r["independent_replications"])
        self.assertFalse(r["global_selection_history_complete"])

    def test_unmapped_domains_do_not_become_a_clean_history_claim(self):
        r = index.analyze(self.datasets, self.uses)
        self.assertEqual(set(r["unmapped_answer_scopes"]), {"latency_economics", "readiness_gates"})
        self.assertEqual(r["source_index_coverage"], "PARTIAL_CATALOG_SOURCE_INDEX")
        self.assertFalse(r["global_selection_history_complete"])
        self.assertFalse(r["research_advancement_authorized"])

    def test_new_catalog_scope_cannot_disappear_without_explicit_unmapped_status(self):
        with patch.object(index.library, "IDS", (*index.library.IDS, "new_scope")):
            with self.assertRaises(ValueError):
                index.source_records()

    def test_adapter_rejects_source_failure_instead_of_returning_partial_graph(self):
        with patch.object(index.library, "verify", side_effect=OSError("private source path")):
            with self.assertRaises(OSError):
                index.source_records()


class ReuseArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def reindex(self, out):
        (out / "checksums.json").write_bytes(
            core.encoded({p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"})
        )

    def test_actual_export_is_portable_and_does_not_modify_parent_sources(self):
        before = core.sha(index.library.PUBLICATION / "checksums.json")
        out = self.root / "new"
        r = index.write(out)
        moved = self.root / "moved"
        shutil.move(out, moved)
        self.assertEqual(index.verify(moved), r)
        self.assertEqual(core.sha(index.library.PUBLICATION / "checksums.json"), before)
        with self.assertRaises(ValueError):
            index.write(moved)

    def test_reindexed_counts_roles_independence_or_scope_tampering_block(self):
        out = self.root / "tamper"
        index.write(out)
        p = out / "result.json"
        original = p.read_bytes()
        changes = (
            lambda r: r.update(unique_indexed_target_rows=2340),
            lambda r: r["uses"][0].update(role="TRAINING"),
            lambda r: r.update(independent_replications=8),
            lambda r: r.update(global_selection_history_complete=True),
            lambda r: r.update(unmapped_answer_scopes={}),
        )
        for change in changes:
            r = core.strict_json(original)
            change(r)
            p.write_bytes(core.encoded(r))
            self.reindex(out)
            with self.assertRaises(ValueError):
                index.verify(out)

    def test_reindexed_receipts_rendered_headline_and_symlinks_block(self):
        out = self.root / "tamper"
        index.write(out)
        p = out / "result.json"
        original = p.read_bytes()
        r = core.strict_json(original)
        r["input_receipts"] = {}
        p.write_bytes(core.encoded(r))
        self.reindex(out)
        with self.assertRaises(ValueError):
            index.verify(out)
        p.write_bytes(original)
        p = out / "README.md"
        p.write_text("Eight independent replications")
        self.reindex(out)
        with self.assertRaises(ValueError):
            index.verify(out)
        p.unlink()
        p.symlink_to(index.PUBLICATION / "README.md")
        with self.assertRaises(ValueError):
            index.verify(out)

    def test_sanitized_cli_failure_does_not_disclose_private_source_path(self):
        log = io.StringIO()
        with (
            patch.object(index, "build", side_effect=ValueError("private source path")),
            redirect_stdout(log),
        ):
            self.assertEqual(index.main(["write", "--out", str(self.root / "out")]), 2)
        self.assertNotIn("private source path", log.getvalue())
        self.assertFalse((self.root / "out").exists())

    def test_published_index_verifies_without_new_data_or_deployment(self):
        r = index.verify(index.PUBLICATION)
        self.assertEqual(r["new_observations"], 0)
        self.assertEqual(r["account_actions_performed"], 0)
        self.assertFalse(r["deployment_authorized"])
        self.assertIsNone(r["independent_replications"])

    def test_read_only_html_json_and_source_failure_are_sanitized(self):
        store = self.root / "store"
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
        Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        opener = build_opener(ProxyHandler({}))
        base = f"http://127.0.0.1:{http.server_port}"
        with patch.object(index, "write", side_effect=AssertionError("read only")):
            with opener.open(base + "/source-reuse.html", timeout=30) as response:
                self.assertIn(b"independent replications unknown", response.read())
            with opener.open(base + "/source-reuse.json", timeout=30) as response:
                self.assertEqual(json.load(response)["unique_indexed_target_rows"], 390)
        with patch.object(index, "verify", side_effect=ValueError("private source path")):
            with self.assertRaises(HTTPError) as cm:
                opener.open(base + "/source-reuse.json", timeout=30)
            self.assertEqual(cm.exception.code, 409)
            self.assertNotIn(b"private source path", cm.exception.read())
            cm.exception.close()
        self.assertEqual(list(store.iterdir()), [])


if __name__ == "__main__":
    unittest.main()

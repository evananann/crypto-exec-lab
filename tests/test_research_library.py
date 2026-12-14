"""Separate experiment scopes, verified answers and legacy lookup compatibility."""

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
from urllib.request import ProxyHandler, Request, build_opener

from research.bot import core, research_library as library, research_answers as legacy, server


class ScopedRoutingTests(unittest.TestCase):
    def test_all_canonical_questions_have_exact_scope(self):
        self.assertEqual(len(library.IDS), 8)
        for q in library.QUESTIONS:
            r = library.resolve(dict(question=q["question"].upper() + "?!"))
            self.assertEqual(r, dict(status="RESOLVED_RETAINED_QUESTION", question_id=q["id"]))

    def test_generic_forecast_questions_require_explicit_experiment_without_reading_sources(self):
        with (
            patch.object(
                library, "new_evidence", side_effect=AssertionError("no source admission")
            ),
            patch.object(legacy, "answer", side_effect=AssertionError("no source admission")),
        ):
            for text in legacy.QUESTIONS[0]["examples"]:
                r = library.answer(dict(question=text))
                self.assertEqual(r["status"], "NEEDS_SCOPE")
                self.assertEqual(r["choices"], ["forecast_value", "development_models"])
            for text in ("Did the models improve?", "Is it profitable?"):
                self.assertEqual(library.answer(dict(question=text))["status"], "NEEDS_SCOPE")

    def test_new_declared_examples_resolve_and_extra_parameters_are_unsupported(self):
        for q in library.EXTRA:
            for text in q["examples"]:
                self.assertEqual(library.resolve(dict(question=text))["question_id"], q["id"])
                for modifier in (" for ETH", " in 2027", " with 10x leverage"):
                    r = library.resolve(dict(question=text + modifier))
                    self.assertEqual(r["status"], "UNSUPPORTED_RETAINED_QUESTION")
                    self.assertFalse(r["new_study_created"])

    def test_bad_shapes_unknown_ids_and_oversized_requests_block(self):
        for value in (
            None,
            [],
            {},
            dict(question="x", question_id="forecast_value"),
            dict(question=None),
            dict(question=" "),
            dict(question="x" * 1001),
            dict(question_id="unknown"),
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                library.resolve(value)

    def test_private_input_is_never_echoed_and_catalog_mutation_cannot_change_routing(self):
        private = "private-sentinel-never-export-this"
        c = library.catalog()
        c["questions"][-1]["examples"].append(private)
        r = library.answer(dict(question=private))
        self.assertNotIn(private, core.encoded(r).decode())
        self.assertEqual(r["status"], "UNSUPPORTED_RETAINED_QUESTION")
        r = library.resolve(dict(question="Did the models improve?"))
        r["choices"].clear()
        self.assertTrue(library.resolve(dict(question="Did the models improve?"))["choices"])


class ScopedAnswersTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def reindex(self, out):
        (out / "checksums.json").write_bytes(
            core.encoded({n: core.sha(out / n) for n in legacy.CONTENT})
        )

    def test_original_and_development_results_are_distinct_not_replacements(self):
        a = library.answer(dict(question_id="forecast_value"))
        b = library.answer(dict(question_id="development_models"))
        self.assertEqual(a["evidence_family"], "ORIGINAL_RETAINED_FINDING")
        self.assertEqual(b["evidence_family"], "INSPECTED_DATA_DEVELOPMENT")
        self.assertEqual(len(a["rows"]), 3)
        self.assertEqual(len(b["rows"]), 2)
        self.assertTrue(all(r["candidate"] > r["zero"] for r in a["rows"]))
        self.assertTrue(all(r["cross"] < r["zero"] for r in b["rows"]))
        self.assertLess(b["rows"][0]["increment"], 0)
        self.assertEqual(a["decision"], b["decision"])
        expected = legacy.answer(dict(question_id="forecast_value"))
        self.assertEqual({k: a[k] for k in expected}, expected)

    def test_new_answers_preserve_controls_primary_metric_and_nonexecution(self):
        for q in library.EXTRA:
            a = library.answer(dict(question_id=q["id"]))
            self.assertTrue(a["controls"])
            self.assertEqual(len(a["rows"]), 2)
            self.assertEqual(a["decision"], "DO_NOT_DEPLOY")
            for field in (
                "research_advancement_authorized",
                "formal_conclusion_authorized",
                "deployment_authorized",
                "new_study_created",
                "live_status_checked",
            ):
                self.assertIs(a[field], False)
            self.assertEqual(a["new_observations"], 0)
            self.assertEqual(a["account_actions_performed"], 0)
            self.assertIn("inspected", a["interpreted_scope"].lower())
            self.assertTrue(a["source_receipts"])
        a = library.answer(dict(question_id="development_loss_metrics"))
        self.assertIs(a["rows"][0]["mae_lower"], False)
        self.assertIs(a["rows"][0]["mse_lower"], True)
        self.assertIn("primary metric is MAE", a["conclusion"])

    def test_each_answer_metric_is_recomputed_from_its_verified_source(self):
        a = library.answer(dict(question_id="training_constants"))
        source = library.constants.verify(library.constants.PUBLICATION)
        for row, (day, s) in zip(a["rows"], source["sessions"].items(), strict=True):
            self.assertEqual(row["day"], day)
            self.assertEqual(row["mean"], float(s["metrics"]["training_mean"]["mae_bps"]))
            self.assertEqual(row["median"], float(s["metrics"]["training_median"]["mae_bps"]))

    def test_source_failure_is_sanitized_and_never_falls_back_to_old_experiment(self):
        with (
            patch.object(library.models, "verify", side_effect=OSError("secret-private-path")),
            patch.object(legacy, "answer", side_effect=AssertionError("no fallback")),
        ):
            with self.assertRaises(core.StudyError) as cm:
                library.answer(dict(question_id="development_models"))
        self.assertEqual(cm.exception.code, "BLOCKED_RETAINED_EVIDENCE")
        self.assertNotIn("secret-private-path", str(cm.exception))

    def test_inconsistent_verified_claim_cannot_get_a_stale_headline(self):
        r = library.constants.verify(library.constants.PUBLICATION)
        r = deepcopy(r)
        r["sessions"][library.models.DAYS[1]]["cross_venue_vs_controls"]["local"][
            "descriptive_cross_venue_mae_lower"
        ] = True
        with patch.object(library.constants, "verify", return_value=r):
            with self.assertRaises(core.StudyError):
                library.answer(dict(question_id="development_loss_metrics"))

    def test_complete_book_and_single_answer_are_portable_and_cannot_overwrite(self):
        for identifier in (None, "development_models"):
            out = self.root / (identifier or "all")
            bundle = library.package(identifier)
            library.write(bundle, out)
            moved = out.with_name(out.name + "-moved")
            shutil.move(out, moved)
            self.assertEqual(library.verify(moved), bundle)
            self.assertEqual(len(bundle["answers"]), 8 if identifier is None else 1)
            with self.assertRaises(FileExistsError):
                library.write(bundle, moved)

    def test_reindexed_headline_scope_and_verdict_tampering_block(self):
        out = self.root / "tamper"
        library.write(library.package("development_models"), out)
        path = out / "answers.json"
        raw = path.read_bytes()
        for key, value in (
            ("conclusion", "Profitable"),
            ("interpreted_scope", "Untouched holdout"),
            ("decision", "DEPLOY"),
        ):
            r = core.strict_json(raw)
            r["answers"][0][key] = value
            path.write_bytes(core.encoded(r))
            self.reindex(out)
            with self.assertRaises(ValueError):
                library.verify(out)

    def test_reindexed_receipt_selection_and_extra_file_tampering_block(self):
        out = self.root / "tamper"
        library.write(library.package("development_models"), out)
        path = out / "answers.json"
        raw = path.read_bytes()
        r = core.strict_json(raw)
        r["answers"][0]["source_receipts"] = {}
        path.write_bytes(core.encoded(r))
        self.reindex(out)
        with self.assertRaises(ValueError):
            library.verify(out)
        r = core.strict_json(raw)
        r["selection"] = "forecast_value"
        path.write_bytes(core.encoded(r))
        self.reindex(out)
        with self.assertRaises(ValueError):
            library.verify(out)
        path.write_bytes(raw)
        self.reindex(out)
        (out / "extra").write_text("unexpected")
        with self.assertRaises(ValueError):
            library.verify(out)

    def test_symlink_and_ambiguous_cli_export_block_without_question_echo(self):
        out = self.root / "new"
        library.write(library.package("training_constants"), out)
        p = out / "README.md"
        p.unlink()
        p.symlink_to(library.PUBLICATION / "README.md")
        with self.assertRaises(ValueError):
            library.verify(out)
        out = self.root / "unresolved"
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(
                library.main(
                    ["ask", "--question", "Does Binance add forecast value?", "--out", str(out)]
                ),
                2,
            )
        self.assertFalse(out.exists())
        self.assertNotIn("Does Binance", log.getvalue())

    def test_observed_published_book_recomputes_all_eight_answers(self):
        b = library.verify(library.PUBLICATION)
        self.assertEqual(tuple(a["question_id"] for a in b["answers"]), library.IDS)


class ScopedLibraryHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Path(self.tmp.name) / "store"
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(self.store))
        Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.base = f"http://127.0.0.1:{self.http.server_port}"
        self.opener = build_opener(ProxyHandler({}))

    def post(self, value, origin=None):
        headers = {"Content-Type": "application/json"}
        if origin:
            headers["Origin"] = origin
        return self.opener.open(
            Request(
                self.base + "/research-library/answer", data=core.encoded(value), headers=headers
            ),
            timeout=20,
        )

    def test_eight_question_gateway_and_unchanged_five_question_api(self):
        for path, count in (("/research-library", 8), ("/research-answers", 5)):
            with self.opener.open(self.base + path, timeout=20) as response:
                self.assertEqual(len(json.load(response)["questions"]), count)
        with self.post(dict(question="Does Binance add forecast value?")) as response:
            self.assertEqual(json.load(response)["status"], "NEEDS_SCOPE")
        with self.post(dict(question_id="development_models")) as response:
            self.assertEqual(json.load(response)["evidence_family"], "INSPECTED_DATA_DEVELOPMENT")
        self.assertEqual(list(self.store.iterdir()), [])

    def test_html_and_json_exports_are_readonly_and_bound_to_one_scope(self):
        with patch.object(library, "write", side_effect=AssertionError("read only")):
            with self.opener.open(
                self.base + "/research-library/development_models.html", timeout=20
            ) as response:
                self.assertIn(b"DO_NOT_DEPLOY", response.read())
            with self.opener.open(
                self.base + "/research-library/development_models.json", timeout=20
            ) as response:
                bundle = json.load(response)
                self.assertEqual(bundle["selection"], "development_models")
                self.assertEqual(len(bundle["answers"]), 1)
        self.assertEqual(list(self.store.iterdir()), [])

    def test_origin_path_and_request_limits_hold_for_new_endpoints(self):
        with self.assertRaises(HTTPError) as cm:
            self.post(dict(question_id="development_models"), "https://example.com")
        self.assertEqual(cm.exception.code, 403)
        cm.exception.close()
        for path in (
            "/research-library/../../etc",
            "/research-library/nope.json",
            "/research-library?data=/tmp",
        ):
            with self.assertRaises(HTTPError) as cm:
                self.opener.open(self.base + path, timeout=20)
            self.assertEqual(cm.exception.code, 404)
            cm.exception.close()
        with self.assertRaises(HTTPError) as cm:
            self.post(dict(question="x" * 5000))
        self.assertEqual(cm.exception.code, 400)
        cm.exception.close()

    def test_source_failure_hides_answer_and_releases_post_gate(self):
        with patch.object(library.models, "verify", side_effect=ValueError("private source path")):
            with self.assertRaises(HTTPError) as cm:
                self.post(dict(question_id="development_models"))
            self.assertEqual(cm.exception.code, 400)
            self.assertNotIn(b"private source path", cm.exception.read())
            cm.exception.close()
            with self.assertRaises(HTTPError) as cm:
                self.opener.open(
                    self.base + "/research-library/development_models.json", timeout=20
                )
            self.assertEqual(cm.exception.code, 409)
            cm.exception.close()
        with self.post(dict(question_id="development_models")) as response:
            self.assertEqual(json.load(response)["status"], "VERIFIED_RETAINED_ANSWER")


if __name__ == "__main__":
    unittest.main()

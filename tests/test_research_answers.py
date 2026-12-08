"""Bounded question lookup preserves scope, source integrity and the new-study boundary."""

from contextlib import redirect_stdout
from copy import deepcopy
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from research.bot import core, research_answers as answers


class RoutingTests(unittest.TestCase):
    def test_each_canonical_question_and_declared_example_has_one_exact_scope(self):
        for q in answers.QUESTIONS:
            for text in [q["question"], *q["examples"]]:
                with self.subTest(text=text):
                    r = answers.resolve({"question": text.upper() + "?!"})
                    self.assertEqual(r["question_id"], q["id"])
                    self.assertEqual(r["status"], "RESOLVED_RETAINED_QUESTION")

    def test_ambiguous_and_modified_questions_do_not_read_outcomes_or_substitute_parameters(self):
        with patch.dict(
            answers.PROVIDERS,
            {
                key: lambda: (_ for _ in ()).throw(AssertionError("outcomes read"))
                for key in answers.PROVIDERS
            },
        ):
            answers.catalog()
            ambiguous = answers.answer({"question": "Is it profitable?"})
            self.assertEqual(ambiguous["status"], "NEEDS_SCOPE")
            self.assertGreater(len(ambiguous["choices"]), 1)
            for text in [
                "Would faster entry help for ETH?",
                "Does Binance add forecast value in 2027?",
                "Will Bitcoin rise tomorrow?",
                "Can shrinking fix forecasts with leverage 10?",
            ]:
                r = answers.answer({"question": text})
                self.assertEqual(r["status"], "UNSUPPORTED_RETAINED_QUESTION")
                self.assertIsNone(r["question_id"])
                self.assertFalse(r["new_study_created"])

    def test_unknown_text_is_not_echoed_and_choice_objects_cannot_poison_routing(self):
        private = "a-private-token-which-must-not-be-saved"
        r = answers.answer({"question": private})
        self.assertNotIn(private, core.encoded(r).decode())
        c = answers.catalog()
        self.assertIn("exact declared examples", c["routing_policy"])
        c["questions"][0]["examples"].append(private)
        self.assertEqual(
            answers.resolve({"question": private})["status"], "UNSUPPORTED_RETAINED_QUESTION"
        )
        r = answers.resolve({"question": "Is it profitable?"})
        r["choices"].clear()
        self.assertGreater(len(answers.resolve({"question": "Is it profitable?"})["choices"]), 1)

    def test_both_fields_unknown_ids_and_oversized_payloads_fail(self):
        for value in [
            None,
            {},
            [],
            {"question": "x", "question_id": "forecast_value"},
            {"question": "x", "data": "/tmp"},
            {"question_id": "../../etc"},
            {"question": True},
            {"question": ""},
            {"question": "x" * 1001},
        ]:
            with self.assertRaises(core.StudyError):
                answers.resolve(value)


class AnswerEvidenceTests(unittest.TestCase):
    def test_all_five_answers_preserve_controls_units_scopes_and_nonexecution(self):
        bundle = answers.package()
        self.assertEqual(len(bundle["answers"]), 5)
        self.assertEqual(
            {a["question_id"] for a in bundle["answers"]}, {q["id"] for q in answers.QUESTIONS}
        )
        for a in bundle["answers"]:
            self.assertEqual(a["status"], "VERIFIED_RETAINED_ANSWER")
            self.assertTrue(
                a["interpreted_scope"]
                and a["evidence_window"]
                and a["controls"]
                and a["next_action"]
            )
            self.assertTrue(a["source_receipts"] and a["sources"])
            self.assertEqual(a["decision"], "DO_NOT_DEPLOY")
            for key in [
                "research_advancement_authorized",
                "formal_conclusion_authorized",
                "deployment_authorized",
                "new_study_created",
                "live_status_checked",
            ]:
                self.assertIs(a[key], False)
            self.assertEqual(a["new_observations"], 0)
            self.assertEqual(a["account_actions_performed"], 0)
            for row in a["rows"]:
                self.assertTrue(all(c["key"] in row for c in a["columns"]))

    def test_source_results_are_not_combined_into_profit_or_independent_observations(self):
        forecast = answers.answer({"question_id": "forecast_value"})
        self.assertEqual(len(forecast["rows"]), 3)
        self.assertTrue(
            all(r["candidate"] > r["zero"] and r["points"] == 130 for r in forecast["rows"])
        )
        latency = answers.answer({"question_id": "latency_economics"})
        full = next(r for r in latency["rows"] if r["phase"] == "full")
        self.assertAlmostEqual(full["zero"], -9.412083673369072)
        self.assertIn("signal-mid", latency["interpreted_scope"])
        scaling = answers.answer({"question_id": "magnitude_scaling"})
        self.assertEqual(len(scaling["rows"]), 9)
        c = [r for r in scaling["rows"] if r["comparison"] == "zero_to_candidate"]
        self.assertEqual(len(c), 3)
        self.assertTrue(all(r["slope"] > 0 for r in c))

    def test_learning_answer_keeps_adaptive_controls_and_readiness_is_dated_not_live(self):
        r = answers.answer({"question_id": "matured_calibration"})
        self.assertEqual(len(r["rows"]), 3)
        for row in r["rows"]:
            self.assertGreater(row["candidate_residual_median"], row["zero"])
            self.assertGreater(row["candidate_residual_median"], row["matured_target_median"])
            self.assertEqual(row["startup"], 6)
        r = answers.answer({"question_id": "readiness_gates"})
        self.assertFalse(r["live_status_checked"])
        self.assertEqual(r["rows"][0]["target"], "BLOCKED_SPOT_ONLY_MODE")
        self.assertEqual(r["rows"][0]["readback"], "REMOTE_READBACK_VERIFIED")
        self.assertIn(
            "not current", r["evidence_window"].lower().replace("no current", "not current")
        )

    def test_source_failure_issues_no_answer_and_no_partial_book(self):
        with patch.object(
            answers.latency_value, "verify", side_effect=ValueError("private-source secret")
        ):
            with self.assertRaises(core.StudyError) as error:
                answers.answer({"question_id": "latency_economics"})
            self.assertEqual(error.exception.code, "BLOCKED_RETAINED_EVIDENCE")
            self.assertNotIn("private-source", str(error.exception))
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "book"
                with self.assertRaises(core.StudyError):
                    answers.main(["book", "--out", str(out)])
                self.assertFalse(out.exists())

    def test_book_and_single_reports_verify_and_reindexed_headlines_do_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            for q in [None, "magnitude_scaling"]:
                out = Path(tmp) / ("book" if q is None else "answer")
                bundle = answers.package(q)
                answers.write(bundle, out)
                self.assertEqual(answers.verify(out), bundle)
                bad = deepcopy(bundle)
                bad["answers"][0]["conclusion"] = "Deploy now and assume profit."
                (out / "answers.json").write_bytes(core.encoded(bad))
                index = core.strict_json((out / "checksums.json").read_bytes())
                index["answers.json"] = core.sha(out / "answers.json")
                (out / "checksums.json").write_bytes(core.encoded(index))
                with self.assertRaises(ValueError):
                    answers.verify(out)
                with self.assertRaises(FileExistsError):
                    answers.write(bundle, out)

    def test_cli_keeps_canonical_id_without_storing_raw_text_or_unknown_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "answer"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    answers.main(
                        ["ask", "--question", "CAN SHRINKING FIX FORECASTS!!!", "--out", str(out)]
                    ),
                    0,
                )
            self.assertEqual(answers.verify(out)["answers"][0]["question_id"], "magnitude_scaling")
            self.assertNotIn("CAN SHRINKING", (out / "answers.json").read_text())
            unknown = Path(tmp) / "unknown"
            output = io.StringIO()
            with redirect_stdout(output):
                status = answers.main(
                    ["ask", "--question", "private-invalid-query", "--out", str(unknown)]
                )
            self.assertEqual(status, 2)
            self.assertFalse(unknown.exists())
            self.assertNotIn("private-invalid-query", output.getvalue())


class AnswerHTTPTests(unittest.TestCase):
    def setUp(self):
        from research.bot.server import handler

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Path(self.tmp.name) / "store"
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

    def post(self, value, origin=None):
        headers = {"Content-Type": "application/json"}
        if origin:
            headers["Origin"] = origin
        return self.opener.open(
            Request(self.base + "/research-answer", data=core.encoded(value), headers=headers),
            timeout=10,
        )

    def test_catalog_answer_ambiguity_and_html_are_readonly(self):
        with self.opener.open(self.base + "/research-answers", timeout=10) as response:
            c = json.load(response)
        self.assertEqual(len(c["questions"]), 5)
        with self.post({"question": "Is it profitable?"}) as response:
            self.assertEqual(json.load(response)["status"], "NEEDS_SCOPE")
        with self.post({"question_id": "forecast_value"}) as response:
            self.assertEqual(json.load(response)["status"], "VERIFIED_RETAINED_ANSWER")
        with self.opener.open(
            self.base + "/research-answers/forecast_value.html", timeout=10
        ) as response:
            self.assertIn(b"Retained research answers", response.read())
        self.assertEqual(list(self.store.iterdir()), [])

    def test_origin_unknown_paths_and_request_budget_are_enforced(self):
        with self.assertRaises(HTTPError) as error:
            self.post({"question_id": "forecast_value"}, "https://example.com")
        self.assertEqual(error.exception.code, 403)
        error.exception.close()
        for path in [
            "/research-answers/../../etc",
            "/research-answers/nope.html",
            "/research-answers?data=/tmp",
        ]:
            with self.assertRaises(HTTPError) as error:
                self.opener.open(self.base + path, timeout=10)
            self.assertEqual(error.exception.code, 404)
            error.exception.close()
        with self.assertRaises(HTTPError) as error:
            self.post({"question": "x" * 5000})
        self.assertEqual(error.exception.code, 400)
        error.exception.close()

    def test_blocked_sources_are_sanitized_and_do_not_lock_later_requests(self):
        with patch.object(
            answers.mae_scaling, "verify", side_effect=OSError("secret-private-path")
        ):
            with self.assertRaises(HTTPError) as error:
                self.post({"question_id": "magnitude_scaling"})
        self.assertEqual(error.exception.code, 400)
        self.assertNotIn(b"secret-private-path", error.exception.read())
        error.exception.close()
        with self.post({"question_id": "magnitude_scaling"}) as response:
            self.assertEqual(json.load(response)["status"], "VERIFIED_RETAINED_ANSWER")


if __name__ == "__main__":
    unittest.main()

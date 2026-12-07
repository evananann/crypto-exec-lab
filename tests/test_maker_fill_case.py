"""Private fill validation must freeze bytes, gate claims and recover without rerunning."""

from base64 import b64encode
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, maker_fill_case as case


class FillCaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.intake = self.root / "intake"
        self.out = self.root / "out"
        self.bodies = case.example_inputs()

    def prepare(self, context="Declared forecasts may improve fill prediction."):
        return case.prepare(context, self.bodies, self.intake)

    def changed(self, key, change):
        value = core.strict_json(self.bodies[key])
        change(value)
        self.bodies[key] = core.encoded(value)

    def reindex(self, folder):
        (folder / "checksums.json").write_bytes(
            core.encoded(
                {p.name: core.sha(p) for p in folder.iterdir() if p.name != "checksums.json"}
            )
        )

    def test_review_never_evaluates_outcomes_and_preserves_exact_bytes(self):
        self.bodies["predictions"] += b"  \n"
        with (
            patch.object(
                case.baseline, "calculate", side_effect=AssertionError("no scores in preparation")
            ),
            patch.object(
                case.uncertainty,
                "calculate",
                side_effect=AssertionError("no intervals in preparation"),
            ),
        ):
            review = self.prepare()
        self.assertFalse(review["outcomes_evaluated"])
        self.assertEqual(
            (review["replications"], review["seed"], review["minimum_occupied_blocks"]),
            (2000, 42, 20),
        )
        self.assertEqual(review, case.verify_review(self.intake))
        for k, body in self.bodies.items():
            self.assertEqual(body, (self.intake / case.FILES[k]).read_bytes())
        for private in core.strict_json(self.bodies["lifecycle"])["declared_order_ids"]:
            self.assertNotIn(private, core.encoded(review).decode())

    def test_complete_result_combines_prior_uncertainty_and_controls(self):
        self.prepare()
        r = case.execute(self.intake, self.out)
        self.assertFalse(r["reused"])
        result = r["result"]
        self.assertEqual(result["status"], "DESCRIPTIVE_ONLY")
        self.assertEqual(result["benchmark"]["scored_evaluation_orders"], 3)
        self.assertEqual(
            set(result["benchmark"]["scores"]),
            {"candidate", "development_prior", "zero_fill", "full_fill"},
        )
        self.assertIsNone(result["uncertainty"]["uncertainty"])
        self.assertIn("No interval or standard error is estimated", case.render(result)[0])
        self.assertEqual(result, case.verify(self.intake, self.out))
        for key in (
            "formal_conclusion_authorized",
            "out_of_time_validation_established",
            "execution_model_validated",
            "economic_value_established",
            "candidate_selected",
            "deployment_authorized",
        ):
            self.assertFalse(result[key])
        self.assertEqual(result["new_observations_acquired"], 0)
        self.assertEqual(result["orders_submitted"], 0)

    def test_reopen_verifies_without_overwriting_retained_bytes(self):
        self.prepare()
        case.execute(self.intake, self.out)
        before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.out.iterdir()}
        reused = case.execute(self.intake, self.out)
        self.assertTrue(reused["reused"])
        self.assertEqual(
            before, {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.out.iterdir()}
        )

    def test_missing_lifecycle_returns_not_scorable_and_no_scores(self):
        self.changed(
            "lifecycle",
            lambda s: s.update(
                events=[
                    e
                    for e in s["events"]
                    if not (e["kind"] == "ack" and e["order_id"] == "evaluation-maker-filled")
                ]
            ),
        )
        self.prepare()
        r = case.execute(self.intake, self.out)["result"]
        self.assertEqual(r["status"], "NOT_SCORABLE")
        self.assertIsNone(r["benchmark"]["scores"])
        self.assertIsNone(r["uncertainty"]["point_error_reduction"])

    def test_bad_content_fails_after_header_review_and_retains_incomplete_attempt(self):
        self.changed("predictions", lambda s: s["predictions"][0].update(probability_any_fill="2"))
        self.prepare()
        with self.assertRaises(ValueError):
            case.execute(self.intake, self.out)
        self.assertEqual({p.name for p in self.out.iterdir()}, {"request.json"})
        before = (self.out / "request.json").read_bytes()
        with self.assertRaises(ValueError):
            case.execute(self.intake, self.out)
        self.assertEqual((self.out / "request.json").read_bytes(), before)

    def test_changed_review_and_source_fail_even_with_reindexed_checksums(self):
        self.prepare()
        review = core.strict_json((self.intake / "review.json").read_bytes())
        review["outcomes_evaluated"] = True
        (self.intake / "review.json").write_bytes(core.encoded(review))
        self.reindex(self.intake)
        with self.assertRaises(ValueError):
            case.verify_review(self.intake)
        self.assertFalse(self.out.exists())

    def test_result_promotion_or_report_tampering_fails_replay(self):
        self.prepare()
        r = case.execute(self.intake, self.out)["result"]
        original = copy.deepcopy(r)
        r["deployment_authorized"] = True
        (self.out / "result.json").write_bytes(core.encoded(r))
        self.reindex(self.out)
        with self.assertRaises(ValueError):
            case.execute(self.intake, self.out)
        (self.out / "result.json").write_bytes(core.encoded(original))
        (self.out / "report.html").write_text("edited")
        self.reindex(self.out)
        with self.assertRaises(ValueError):
            case.verify(self.intake, self.out)

    def test_another_context_or_changed_inputs_cannot_reuse_result(self):
        self.prepare()
        case.execute(self.intake, self.out)
        other = self.root / "other"
        case.prepare("Different hypothesis context.", self.bodies, other)
        with self.assertRaises(ValueError):
            case.execute(other, self.out)
        self.changed("plan", lambda p: p.update(seed=43))
        changed = self.root / "changed"
        case.prepare("Declared forecasts may improve fill prediction.", self.bodies, changed)
        with self.assertRaises(ValueError):
            case.execute(changed, self.out)

    def test_user_records_rejected_before_writing_in_checkout(self):
        for key in ("predictions", "lifecycle"):
            self.changed(key, lambda v: v.update(evidence_kind="user_supplied"))
        with self.assertRaises(core.StudyError):
            case.prepare(
                "Private evidence.", self.bodies, core.ROOT / "reports/not-created-private-fill"
            )
        self.prepare()
        with self.assertRaises(core.StudyError):
            case.execute(self.intake, core.ROOT / "reports/not-created-private-fill-run")
        r = case.execute(self.intake, self.out)["result"]
        self.assertEqual(r["evidence_kind"], "user_supplied")
        self.assertFalse(r["out_of_time_validation_established"])

    def test_extra_files_symlinks_and_nested_outputs_rejected(self):
        self.prepare()
        with self.assertRaises(ValueError):
            case.execute(self.intake, self.intake / "nested")
        link = self.root / "link"
        link.symlink_to(self.intake, target_is_directory=True)
        with self.assertRaises(ValueError):
            case.verify_review(link)
        (self.intake / "extra").write_text("unknown")
        with self.assertRaises(ValueError):
            case.verify_review(self.intake)

    def test_plan_limits_and_context_checked_before_persistence(self):
        for text in ("", "  ", " " * 5000 + "x"):
            with self.assertRaises(ValueError):
                self.prepare(text)
        bad = copy.deepcopy(self.bodies)
        bad["split"] = b" " * 16385
        with self.assertRaises(ValueError):
            case.prepare("Test.", bad, self.intake)
        self.assertFalse(self.intake.exists())

    def test_source_edit_after_completion_is_not_reused(self):
        self.prepare()
        case.execute(self.intake, self.out)
        source = core.strict_json((self.intake / "lifecycle.json").read_bytes())
        source["events"][0]["px"] = "60000.1"
        (self.intake / "lifecycle.json").write_bytes(core.encoded(source))
        self.reindex(self.intake)
        with self.assertRaises(ValueError):
            case.execute(self.intake, self.out)

    def test_file_preparation_protects_sealed_sources_and_symlinks(self):
        paths = {}
        sealed = self.root / "sealed"
        sealed.mkdir()
        for key, body in self.bodies.items():
            paths[key] = sealed / (key + ".json")
            paths[key].write_bytes(body)
        (sealed / "checksums.json").write_text("{}")
        with self.assertRaises(ValueError):
            case.prepare_files("Test.", paths, sealed / "nested")
        self.assertFalse((sealed / "nested").exists())
        link = self.root / "linked-plan.json"
        link.symlink_to(paths["plan"])
        with self.assertRaises(ValueError):
            case.prepare_files("Test.", dict(paths, plan=link), self.intake)
        self.assertEqual(
            case.prepare_files("Test.", paths, self.intake)["status"], "READY_FOR_HEADER_REVIEW"
        )

    def test_large_case_keeps_exploratory_interval_without_model_advancement(self):
        source = core.strict_json(self.bodies["lifecycle"])
        pred = core.strict_json(self.bodies["predictions"])
        original = copy.deepcopy(source)
        source["declared_order_ids"] = original["declared_order_ids"][:3]
        source["events"] = [
            e for e in original["events"] if not e["order_id"].startswith("evaluation-")
        ]
        pred["predictions"] = []
        for i in range(24):
            template = original["declared_order_ids"][3 + i % 3]
            identifier = f"synthetic-unit-{i}"
            rows = [e for e in original["events"] if e["order_id"] == template]
            origin = min(e["local_ns"] for e in rows)
            source["declared_order_ids"].append(identifier)
            source["events"].extend(
                dict(
                    e,
                    order_id=identifier,
                    local_ns=e["local_ns"] + 2000000000 + i * 100000000 - origin,
                )
                for e in rows
            )
            pred["predictions"].append(
                dict(
                    order_id=identifier,
                    local_prediction_ns=1990000000 + i * 100000000,
                    probability_any_fill=("0.7", "0.6", "0.4")[i % 3],
                    expected_fill_fraction="0.5",
                )
            )
        source["events"].sort(key=lambda e: e["local_ns"])
        self.bodies["lifecycle"], self.bodies["predictions"] = (
            core.encoded(source),
            core.encoded(pred),
        )
        self.changed("plan", lambda p: p.update(calendar_end_ns=4350000000, replications=100))
        self.prepare()
        r = case.execute(self.intake, self.out)["result"]
        self.assertEqual(r["status"], "CONDITIONAL_EXPLORATORY")
        self.assertIsNotNone(r["uncertainty"]["uncertainty"])
        self.assertFalse(r["candidate_selected"])
        self.assertFalse(r["formal_conclusion_authorized"])
        self.assertFalse(r["execution_model_validated"])

    def test_html_escapes_context_and_no_raw_order_ids_in_report(self):
        self.prepare("<script>alert(1)</script>")
        r = case.execute(self.intake, self.out)["result"]
        html = case.render(r)[1]
        self.assertNotIn("<script>", html)
        for private in core.strict_json(self.bodies["lifecycle"])["declared_order_ids"]:
            self.assertNotIn(private, html)


class FillCaseHTTPTests(unittest.TestCase):
    def setUp(self):
        from http.server import ThreadingHTTPServer
        from threading import Thread
        from urllib.request import build_opener, ProxyHandler
        from research.bot.server import handler

        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = self.root / "store"
        self.handler = handler
        self.server_class = ThreadingHTTPServer
        self.thread_class = Thread
        self.opener = build_opener(ProxyHandler({}))
        self.start()
        self.addCleanup(self.cleanup)

    def start(self):
        self.server = self.server_class(("127.0.0.1", 0), self.handler(self.store))
        self.thread = self.thread_class(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def cleanup(self):
        self.stop()
        self.tmp.cleanup()

    def request(self, path, body=None, headers=None, raw=False):
        import json
        from urllib.request import Request

        payload = None if body is None else core.encoded(body)
        hdrs = {"Content-Type": "application/json"} if body is not None else {}
        hdrs.update(headers or {})
        with self.opener.open(
            Request(self.url + path, data=payload, headers=hdrs), timeout=20
        ) as response:
            data = response.read()
        return data if raw else json.loads(data)

    def prepare(self):
        return self.request(
            "/fill-validations/prepare",
            dict(hypothesis="Supplied forecast comparison.", inputs=case.encoded_example()),
        )

    def test_upload_review_run_restart_reopen_and_private_report(self):
        v = self.prepare()
        id = v["intake_id"]
        self.assertFalse(v["review"]["outcomes_evaluated"])
        self.assertEqual(
            self.request("/fill-validations")["cases"][0]["status"], "REVIEW_REQUIRES_VERIFICATION"
        )
        r = self.request("/fill-validations/run", dict(intake_id=id))
        self.assertEqual(r["result"]["status"], "DESCRIPTIVE_ONLY")
        self.assertFalse(r["reused"])
        html = self.request(r["report_url"], raw=True)
        self.assertIn(b"Private fill-forecast validation", html)
        self.stop()
        self.start()
        review = self.request("/fill-validations/" + id)
        self.assertEqual(review, v)
        self.assertTrue(self.request("/fill-validations/run", dict(intake_id=id))["reused"])
        from urllib.error import HTTPError

        with self.assertRaises(HTTPError) as error:
            self.request("/fill-validations/" + id + "/lifecycle.json", raw=True)
        self.assertEqual(error.exception.code, 404)
        error.exception.close()

    def test_local_origin_bad_upload_path_and_sanitized_evaluation_error(self):
        from urllib.error import HTTPError

        for path, body, headers, code in [
            ("/fill-validations", None, {"Origin": "https://example.com"}, 403),
            ("/fill-validations/prepare", dict(hypothesis="x", inputs={"plan": "!!!"}), {}, 400),
            ("/fill-validations/run", dict(intake_id="../secret"), {}, 400),
        ]:
            with self.assertRaises(HTTPError) as error:
                self.request(path, body, headers)
            self.assertEqual(error.exception.code, code)
            error.exception.close()
        v = self.prepare()
        with (
            patch.object(case, "execute", side_effect=ValueError("private detail")),
            self.assertRaises(HTTPError) as error,
        ):
            self.request("/fill-validations/run", dict(intake_id=v["intake_id"]))
        self.assertNotIn(b"private detail", error.exception.read())
        error.exception.close()

    def test_incomplete_attempt_visible_and_report_cannot_bypass_verification(self):
        from urllib.error import HTTPError

        v = self.prepare()
        with (
            patch.object(case, "calculate", side_effect=ValueError("incomplete")),
            self.assertRaises(HTTPError) as error,
        ):
            self.request("/fill-validations/run", dict(intake_id=v["intake_id"]))
        error.exception.close()
        listing = self.request("/fill-validations")
        self.assertEqual(listing["cases"][0]["status"], "INCOMPLETE_RETAINED")
        self.assertIsNone(listing["independent_replication_count"])
        with self.assertRaises(HTTPError) as error:
            self.request("/fill-validations/" + v["intake_id"] + "/report.html")
        self.assertEqual(error.exception.code, 400)
        error.exception.close()

    def test_request_limit_and_symlink_store(self):
        from urllib.error import HTTPError

        with self.assertRaises(HTTPError) as error:
            self.request(
                "/fill-validations/prepare",
                dict(
                    hypothesis="x",
                    inputs=dict(case.encoded_example(), plan=b64encode(b" " * 16385).decode()),
                ),
            )
        self.assertEqual(error.exception.code, 400)
        error.exception.close()
        (self.store / "fill-validation-inputs").rmdir()
        (self.store / "fill-validation-inputs").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(HTTPError) as error:
            self.request("/fill-validations")
        self.assertEqual(error.exception.code, 400)
        error.exception.close()

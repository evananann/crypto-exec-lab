"""Frozen specifications must match their design; metadata review never scores outcomes."""

from contextlib import redirect_stdout
from copy import deepcopy
import io
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from research.bot import (
    core,
    challengers,
    decisions,
    design_budget,
    design_review as review,
    server,
)


def bundle():
    return core.strict_json(
        (Path(challengers.__file__).parent / "examples/challengers_synthetic.json").read_bytes()
    )


def design():
    r = core.strict_json(design_budget.EXAMPLE.read_bytes())
    r.update(
        block_ms=5000,
        evaluation_budget_ms=200000,
        minimum_reduction=0,
        anticipated_reduction=3,
        development_block_sd=0.01,
    )
    return r


def prepared(root, b=None):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    return challengers.prepare(bundle() if b is None else b, root)


class ReviewTests(unittest.TestCase):
    def test_matching_family_and_no_outcome_parsing_or_execution(self):
        with tempfile.TemporaryDirectory() as d:
            p = prepared(Path(d) / "study")
            with (
                patch.object(core, "ledger", side_effect=AssertionError("outcomes parsed")),
                patch.object(challengers, "run", side_effect=AssertionError("study run")),
            ):
                r = review.review(design(), p)
            self.assertEqual(r["status"], "SPECIFICATION_MATCH_ONLY")
            self.assertTrue(all(c["matched"] for c in r["checks"]))
            self.assertEqual(r["protocol_content_sha256"], review.digest(p))
            for k in [
                "outcome_values_parsed",
                "outcome_alignment_checked",
                "eligible_coverage_verified",
                "study_executed",
                "protocol_modified",
                "holdout_enrolled",
                "formal_power_established",
                "research_advancement_authorized",
                "deployment_authorized",
            ]:
                self.assertFalse(r[k])
            self.assertFalse((Path(d) / "study/run").exists())

    def test_single_csv_benchmark_protocol_is_supported(self):
        with tempfile.TemporaryDirectory() as d:
            family = prepared(Path(d) / "study")
            c = deepcopy(family["candidates"][0]["protocol"])
            c["policy"] = decisions.policy(c["inference"], 2)
            r = design()
            r["candidate_count"] = 1
            self.assertEqual(review.review(r, c)["status"], "SPECIFICATION_MATCH_ONLY")

    def test_each_design_drift_is_retained_without_silent_repair(self):
        with tempfile.TemporaryDirectory() as d:
            p = prepared(Path(d) / "study")
            for key, value, check in [
                ("candidate_count", 3, "candidate_count"),
                ("metric", "mse", "metric"),
                ("label_horizon_ms", 4000, "target_horizon_ms"),
                ("block_ms", 10000, "block_ms"),
                ("minimum_reduction", 0.1, "minimum_reduction"),
                ("family_alpha", 0.1, "family_alpha"),
                ("evaluation_budget_ms", 400000, "evaluation_span_ms"),
            ]:
                req = design()
                req[key] = value
                original = deepcopy(req)
                result = review.review(req, p)
                self.assertEqual(result["status"], "DESIGN_PROTOCOL_MISMATCH")
                self.assertTrue(
                    any(not c["matched"] and c["name"].endswith(check) for c in result["checks"])
                )
                self.assertEqual(req, original)
            self.assertEqual(p, core.strict_json((Path(d) / "study/protocol.json").read_bytes()))

    def test_absent_inference_and_partial_block_calendar_do_not_pass(self):
        with tempfile.TemporaryDirectory() as d:
            b = bundle()
            b["inference"] = None
            p = prepared(Path(d) / "study", b)
            r = review.review(design(), p)
            self.assertEqual(r["status"], "DESIGN_PROTOCOL_MISMATCH")
            self.assertTrue(
                any(
                    c["name"].endswith("interval_requested") and not c["matched"]
                    for c in r["checks"]
                )
            )
            req = design()
            req["block_ms"] = 6000
            r = review.review(req, p)
            self.assertTrue(
                any(
                    c["name"].endswith("complete_planned_blocks") and not c["matched"]
                    for c in r["checks"]
                )
            )

    def test_setting_match_is_distinct_from_conditional_budget_shortfall(self):
        with tempfile.TemporaryDirectory() as d:
            p = prepared(Path(d) / "study")
            r = design()
            r["development_block_sd"] = 100
            value = review.review(r, p)
            self.assertTrue(value["specification_matched"])
            self.assertFalse(value["all_noise_scenarios_fit_budget"])
            self.assertEqual(value["status"], "MATCHED_BUT_CONDITIONAL_BUDGET_SHORTFALL")

    def test_assumption_origin_and_evidence_class_are_reported_separately(self):
        with tempfile.TemporaryDirectory() as d:
            p = prepared(Path(d) / "study")
            req = design()
            req["evidence_kind"] = "user_supplied_assumptions"
            r = review.review(req, p)
            self.assertTrue(r["specification_matched"])
            self.assertEqual(r["planning_assumptions_kind"], "user_supplied_assumptions")
            self.assertEqual(r["frozen_evidence_kinds"], ["synthetic"])

    def test_changed_bytes_or_invalid_protocol_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            p = prepared(Path(d) / "study")
            path = Path(
                p["candidates"][0]["protocol"]["evaluation"]["source_bindings"]["data"]["path"]
            )
            path.write_text(path.read_text() + "\n")
            with self.assertRaises(core.StudyError):
                review.review(design(), p)
        for p in [None, {}, dict(product=decisions.MARKET_PRODUCT)]:
            with self.assertRaises(core.StudyError):
                review.review(design(), p)

    def test_matching_headers_do_not_claim_row_quality(self):
        with tempfile.TemporaryDirectory() as d:
            b = bundle()
            for c in b["candidates"]:
                c["csv"] = "not,a,valid,forecast\n"
            p = prepared(Path(d) / "study", b)
            r = review.review(design(), p)
            self.assertTrue(r["specification_matched"])
            self.assertFalse(r["eligible_coverage_verified"])
            self.assertFalse(r["outcome_alignment_checked"])
            self.assertTrue(any("not parsed or scored" in t for t in r["limitations"]))


class ExportAndHttpTests(unittest.TestCase):
    def test_export_verify_and_reindexed_tampering_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = prepared(Path(d) / "study")
            out = Path(d) / "review"
            r = review.write(design(), p, out)
            self.assertEqual(review.verify(out, p), r)
            with self.assertRaises(FileExistsError):
                review.write(design(), p, out)
            forged = deepcopy(r)
            forged["study_executed"] = True
            (out / "result.json").write_bytes(core.encoded(forged))
            hashes = core.strict_json((out / "checksums.json").read_bytes())
            hashes["result.json"] = core.sha(out / "result.json")
            (out / "checksums.json").write_bytes(core.encoded(hashes))
            with self.assertRaises(core.StudyError):
                review.verify(out, p)

    def test_bad_protocol_cannot_create_output_and_private_review_stays_outside_repo(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "blocked"
            with self.assertRaises(core.StudyError):
                review.write(design(), {}, out)
            self.assertFalse(out.exists())
            p = prepared(Path(d) / "study")
            req = design()
            req["evidence_kind"] = "user_supplied_assumptions"
            target = core.ROOT / "data/raw/private-review-must-not-exist"
            with self.assertRaises(core.StudyError):
                review.write(req, p, target)
            self.assertFalse(target.exists())

    def test_cli_distinguishes_valid_mismatch_from_blocked_source_without_path_leak(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            prepared(root / "study")
            req = root / "request.json"
            core.save(req, design())
            output = io.StringIO()
            args = [
                "review",
                "--protocol",
                str(root / "study/protocol.json"),
                "--request",
                str(req),
                "--out",
                str(root / "review"),
            ]
            with redirect_stdout(output):
                self.assertEqual(review.main(args), 0)
            self.assertIn("SPECIFICATION_MATCH_ONLY", output.getvalue())
            mismatch = design()
            mismatch["candidate_count"] = 3
            req.write_bytes(core.encoded(mismatch))
            args[-1] = str(root / "mismatch")
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(review.main(args), 0)
            self.assertIn("DESIGN_PROTOCOL_MISMATCH", output.getvalue())
            args[2] = str(root / "private-missing-source.json")
            args[-1] = str(root / "blocked")
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(review.main(args), 2)
            self.assertNotIn(str(root), output.getvalue())
            self.assertFalse((root / "blocked").exists())

    def test_http_generated_ids_origin_budget_no_persistence_and_source_failure(self):
        with tempfile.TemporaryDirectory() as d:
            store = Path(d)
            id = "a" * 32
            prepared(store / id)
            before = {
                str(f.relative_to(store)): f.read_bytes() for f in store.rglob("*") if f.is_file()
            }
            host = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
            thread = Thread(target=host.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            base = f"http://127.0.0.1:{host.server_port}"

            def send(value, origin=None):
                headers = {"Content-Type": "application/json"}
                if origin:
                    headers["Origin"] = origin
                return opener.open(Request(base + "/design-review", core.encoded(value), headers))

            value = dict(job_id=id, request=design())
            try:
                with send(value) as response:
                    r = json.load(response)
                    self.assertTrue(r["result"]["specification_matched"])
                for bad, origin, code in [
                    (dict(value, job_id="../../x"), None, 400),
                    (value, "https://example.com", 403),
                    (dict(value, padding="x" * 5000), None, 400),
                ]:
                    with self.assertRaises(HTTPError) as error:
                        send(bad, origin)
                    self.assertEqual(error.exception.code, code)
                with patch.object(review, "review", side_effect=ValueError("secret-path")):
                    with self.assertRaises(HTTPError) as error:
                        send(value)
                    self.assertNotIn("secret-path", error.exception.read().decode())
                with send(value) as response:
                    self.assertEqual(response.status, 200)
                after = {
                    str(f.relative_to(store)): f.read_bytes()
                    for f in store.rglob("*")
                    if f.is_file()
                }
                self.assertEqual(before, after)
            finally:
                host.shutdown()
                host.server_close()
                thread.join()

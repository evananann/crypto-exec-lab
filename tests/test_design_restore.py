"""Uploaded planning artifacts must recompute, retain scope and never submit studies."""

from base64 import b64encode
from contextlib import redirect_stdout
from copy import deepcopy
from http.server import ThreadingHTTPServer
import hashlib
import io
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from research.bot import core, design_budget, design_review, design_restore as restore, server
from tests.test_design_review import design, prepared


def artifact():
    return design_budget.evaluate(design())


class RestoreTests(unittest.TestCase):
    def test_design_recomputes_with_distinct_byte_receipts(self):
        r = artifact()
        a = core.encoded(r)
        b = json.dumps(r, separators=(",", ":")).encode()
        x = restore.restore("design", a)
        y = restore.restore("design", b)
        self.assertEqual(x["restored"], r)
        self.assertEqual(x["restored"], y["restored"])
        self.assertNotEqual(x["upload_sha256"], y["upload_sha256"])
        self.assertEqual(x["upload_sha256"], hashlib.sha256(a).hexdigest())
        for key in [
            "uploaded_origin_authenticated",
            "uploaded_creation_time_authenticated",
            "bytes_persisted",
            "outcome_values_parsed",
            "study_executed",
            "protocol_modified",
            "holdout_enrolled",
            "formal_power_established",
            "research_advancement_authorized",
            "deployment_authorized",
        ]:
            self.assertFalse(x[key])

    def test_browser_json_number_normalization_is_allowed_but_boolean_aliases_are_not(self):
        r = artifact()
        r["scenarios"][0]["sd_multiplier"] = 1
        self.assertEqual(
            restore.restore("design", core.encoded(r))["status"], "VERIFIED_DOWNLOADED_DESIGN"
        )
        for flag in ["formal_power_established", "holdout_enrolled", "deployment_authorized"]:
            r = artifact()
            r[flag] = 0
            with self.assertRaises(core.StudyError):
                restore.restore("design", core.encoded(r))
        r = artifact()
        r["scenarios"][0]["blocks_required_with_reporting_floor"] = True
        with self.assertRaises(core.StudyError):
            restore.restore("design", core.encoded(r))

    def test_edited_headline_methods_request_or_extra_fields_are_blocked(self):
        original = artifact()
        values = []
        for k, v in [
            ("status", "ACCEPT"),
            ("methods", {}),
            ("deployment_authorized", True),
            ("extra", "private"),
        ]:
            r = deepcopy(original)
            r[k] = v
            values.append(r)
        r = deepcopy(original)
        r["request"]["anticipated_reduction"] = 5
        values.append(r)
        for r in values:
            with self.assertRaises(core.StudyError):
                restore.restore("design", core.encoded(r))

    def test_duplicates_nonfinite_invalid_encoding_and_limits_are_blocked(self):
        for raw in [
            b'{"request":{},"request":{}}',
            b'{"x":NaN}',
            b"\xff",
            b"",
            b"x" * (restore.MAX_UPLOAD_BYTES + 1),
            b"[]",
        ]:
            with self.assertRaises(core.StudyError):
                restore.restore("design", raw)
        for kind in ["other", None, {}]:
            with self.assertRaises(core.StudyError):
                restore.restore(kind, core.encoded(artifact()))
        with self.assertRaises(core.StudyError):
            restore.restore("design", core.encoded(artifact()), {})

    def test_review_requires_original_source_and_preserves_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            p = prepared(Path(d) / "study")
            req = design()
            req["candidate_count"] = 3
            r = design_review.review(req, p)
            with patch.object(core, "ledger", side_effect=AssertionError("outcomes parsed")):
                got = restore.restore("review", core.encoded(r), p)
            self.assertEqual(got["restored"]["status"], "DESIGN_PROTOCOL_MISMATCH")
            self.assertTrue(got["original_sources_required"])
            with self.assertRaises(core.StudyError):
                restore.restore("review", core.encoded(r))
            copy = prepared(Path(d) / "different-study")
            with self.assertRaises(core.StudyError):
                restore.restore("review", core.encoded(r), copy)
            source = Path(
                p["candidates"][0]["protocol"]["evaluation"]["source_bindings"]["data"]["path"]
            )
            source.write_text(source.read_text() + "\n")
            with self.assertRaises(core.StudyError):
                restore.restore("review", core.encoded(r), p)

    def test_restore_does_not_echo_private_input_or_source_errors(self):
        marker = "private-token-path-should-stay-private"
        for raw in [marker.encode(), core.encoded(dict(artifact(), extra=marker))]:
            with self.assertRaises(core.StudyError) as error:
                restore.restore("design", raw)
            self.assertNotIn(marker, str(error.exception))
        with patch.object(design_budget, "evaluate", side_effect=ValueError(marker)):
            with self.assertRaises(core.StudyError) as error:
                restore.restore("design", b'{"request":{}}')
            self.assertNotIn(marker, str(error.exception))

    def test_base64_payload_shape_job_identity_and_no_files_written(self):
        with tempfile.TemporaryDirectory() as d:
            store = Path(d)
            raw = core.encoded(artifact())
            value = dict(kind="design", upload_base64=b64encode(raw).decode())
            self.assertEqual(restore.from_request(value, store)["kind"], "design")
            self.assertFalse(list(store.iterdir()))
            for v in [
                dict(value, job_id="a" * 32),
                dict(value, upload_base64="!!!!"),
                dict(kind="review", upload_base64=value["upload_base64"], job_id="../x"),
                dict(value, upload_base64="A" * 100000),
            ]:
                with self.assertRaises(core.StudyError):
                    restore.from_request(v, store)

    def test_saved_job_symlinks_and_unknown_jobs_are_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            store = Path(d)
            p = prepared(store / ("a" * 32))
            r = design_review.review(design(), p)
            value = dict(
                kind="review", job_id="a" * 32, upload_base64=b64encode(core.encoded(r)).decode()
            )
            self.assertEqual(restore.from_request(value, store)["kind"], "review")
            (store / ("b" * 32)).symlink_to(store / ("a" * 32), target_is_directory=True)
            for id in ["b" * 32, "c" * 32]:
                with self.assertRaises(core.StudyError):
                    restore.from_request(dict(value, job_id=id), store)

    def test_cli_valid_and_invalid_uploads_have_bounded_output(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "design.json"
            path.write_bytes(core.encoded(artifact()))
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(restore.main(["--kind", "design", "--file", str(path)]), 0)
            self.assertIn("VERIFIED_DOWNLOADED_DESIGN", output.getvalue())
            path.write_text("private-content")
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(restore.main(["--kind", "design", "--file", str(path)]), 2)
            self.assertNotIn("private-content", output.getvalue())
            self.assertNotIn(str(path), output.getvalue())

    def test_http_origin_body_budget_and_no_store_mutation(self):
        with tempfile.TemporaryDirectory() as d:
            store = Path(d)
            host = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
            thread = Thread(target=host.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            base = f"http://127.0.0.1:{host.server_port}"
            value = dict(kind="design", upload_base64=b64encode(core.encoded(artifact())).decode())

            def send(v, origin=None):
                headers = {"Content-Type": "application/json"}
                if origin:
                    headers["Origin"] = origin
                return opener.open(Request(base + "/design-restore", core.encoded(v), headers))

            try:
                with send(value) as response:
                    self.assertEqual(json.load(response)["status"], "VERIFIED_DOWNLOADED_DESIGN")
                for v, origin, code in [
                    (value, "https://example.com", 403),
                    ({}, None, 400),
                    (dict(value, padding="x" * 100000), None, 400),
                ]:
                    with self.assertRaises(HTTPError) as error:
                        send(v, origin)
                    self.assertEqual(error.exception.code, code)
                with send(value) as response:
                    self.assertEqual(response.status, 200)
                self.assertFalse(list(store.rglob("*")))
            finally:
                host.shutdown()
                host.server_close()
                thread.join()

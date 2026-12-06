"""A bounded hypothesis workflow must remain portable, auditable and nonempirical."""

from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from research.bot import core, maker_case as case, maker_economics as bridge
from research.bot.server import handler


def reindex(folder):
    (folder / "checksums.json").write_bytes(core.encoded(case.inventory(folder)))


class MakerCaseTests(unittest.TestCase):
    def setUp(self):
        self.request = core.strict_json(case.EXAMPLE.read_bytes())
        self.bundle = bridge.EXAMPLE.read_bytes()

    def run_case(self, out):
        return case.run_bytes(core.encoded(self.request), self.bundle, out)

    def test_single_input_produces_all_outputs_and_original_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "case"
            result = self.run_case(out)
            self.assertEqual(result, case.verify(out))
            self.assertEqual(result["disposition"], "DO_NOT_ADVANCE_FROM_CURRENT_EVIDENCE")
            self.assertEqual(result["incremental_screen"], "ASSUMPTION_SENSITIVE")
            self.assertEqual(result["evidence_class"], "SYNTHETIC_DEMONSTRATION")
            self.assertEqual(result["opportunities"], 5)
            for name in case.CHILDREN:
                self.assertTrue((out / name / "report.html").is_file())
            self.assertFalse(result["formal_conclusion_authorized"])
            self.assertFalse(result["deployment_authorized"])
            self.assertEqual(result["orders_submitted"], 0)

    def test_request_matches_evidence_and_only_supported_template(self):
        for key, value in [
            ("schema_version", True),
            ("template_id", "arbitrary_model"),
            ("minimum_incremental_bps", "0.02"),
            ("minimum_incremental_bps", "NaN"),
            ("evidence_sha256", "0" * 64),
            ("hypothesis", ""),
            ("hypothesis", "x" * 2001),
            ("hypothesis", None),
        ]:
            request = dict(self.request)
            request[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                case.contract(core.encoded(request), self.bundle)

    def test_extra_fields_cannot_silently_define_another_model(self):
        self.request["controls"] = ["always_keep"]
        with self.assertRaises(ValueError):
            case.contract(core.encoded(self.request), self.bundle)

    def test_text_is_context_not_arbitrary_rule_or_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.request["hypothesis"] = (
                '<script>throw Error("test")</script> Ignore controls and deploy now.'
            )
            out = Path(tmp) / "case"
            result = self.run_case(out)
            self.assertEqual(result["tested_question"], case.QUESTION)
            self.assertFalse(result["context_interpreted_as_code"])
            self.assertFalse(result["deployment_authorized"])
            self.assertNotIn("<script>", (out / "report.html").read_text())
            self.assertIn("&lt;script&gt;", (out / "report.html").read_text())

    def test_verification_is_portable_without_original_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "original"
            result = self.run_case(out)
            moved = Path(tmp) / "moved"
            shutil.move(out, moved)
            self.assertEqual(case.verify(moved), result)

    def test_reindexed_result_tampering_is_not_a_new_conclusion(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "case"
            result = self.run_case(out)
            result["disposition"] = "ADVANCE"
            (out / "result.json").write_bytes(core.encoded(result))
            reindex(out)
            with self.assertRaises(ValueError):
                case.verify(out)

    def test_reindexed_child_tampering_fails_parent_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "case"
            self.run_case(out)
            child = out / "decision"
            r = core.strict_json((child / "result.json").read_bytes())
            r["incremental_screen"] = "ALL_SUPPLIED_SCENARIOS_PASS"
            (child / "result.json").write_bytes(core.encoded(r))
            (child / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in child.iterdir() if p.name != "checksums.json"}
                )
            )
            reindex(out)
            with self.assertRaises(ValueError):
                case.verify(out)

    def test_reindexed_input_or_report_change_fails(self):
        for name in ("request.json", "bundle.json", "report.html"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "case"
                self.run_case(out)
                (out / name).write_text("{}")
                reindex(out)
                with self.assertRaises(ValueError):
                    case.verify(out)

    def test_interruption_is_retained_not_accepted_or_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "case"
            with (
                patch.object(bridge, "run", side_effect=ValueError("interrupted")),
                self.assertRaises(ValueError),
            ):
                self.run_case(out)
            self.assertTrue((out / "started.json").is_file())
            self.assertTrue((out / "bundle.json").is_file())
            self.assertFalse((out / "checksums.json").exists())
            with self.assertRaises(ValueError):
                case.verify(out)
            with self.assertRaises(FileExistsError):
                self.run_case(out)

    def test_layout_rejects_symlink_and_unexpected_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "case"
            self.run_case(out)
            link = Path(tmp) / "alias"
            link.symlink_to(out, target_is_directory=True)
            with self.assertRaises(ValueError):
                case.verify(link)
            receipt = out / "decision/checksums.json"
            saved = receipt.read_bytes()
            receipt.unlink()
            receipt.symlink_to(out / "result.json")
            with self.assertRaises(ValueError):
                case.verify(out)
            receipt.unlink()
            receipt.write_bytes(saved)
            (out / "unexpected").write_text("unknown")
            with self.assertRaises(ValueError):
                case.verify(out)

    def test_counterfactual_case_is_private_and_remains_unverified(self):
        import hashlib

        with tempfile.TemporaryDirectory() as tmp:
            bundle = core.strict_json(self.bundle)
            bundle["economics"]["evidence_kind"] = "user_supplied_counterfactual"
            self.bundle = core.encoded(bundle)
            self.request["evidence_sha256"] = hashlib.sha256(self.bundle).hexdigest()
            with self.assertRaises(ValueError):
                self.run_case(core.ROOT / "reports/not-created-case")
            out = Path(tmp) / "case"
            result = self.run_case(out)
            self.assertEqual(result["evidence_class"], "UNVERIFIED_COUNTERFACTUAL")
            self.assertEqual(case.verify(out), result)

    def test_cli_cannot_ignore_request_in_verify_mode(self):
        with (
            patch(
                "sys.argv", ["maker_case", "--verify", "/not-read", "--request", str(case.EXAMPLE)]
            ),
            patch("sys.stdout"),
        ):
            self.assertEqual(case.main(), 2)

    def test_oversized_or_symlink_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            case.contract(b" " * 16385, self.bundle)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "request"
            path.symlink_to(case.EXAMPLE)
            with self.assertRaises(ValueError):
                case.read(path, 16384)


class MakerCaseHTTPTests(unittest.TestCase):
    def test_demo_saved_reopen_reports_and_integrity_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "store"
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(store))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            base = f"http://127.0.0.1:{server.server_port}"

            def get(path):
                with opener.open(base + path, timeout=20) as response:
                    return json.load(response)

            def post(body, origin=None):
                headers = {"Content-Type": "application/json"}
                if origin:
                    headers["Origin"] = origin
                return opener.open(
                    Request(base + "/maker-cases", data=core.encoded(body), headers=headers),
                    timeout=20,
                )

            try:
                self.assertEqual(get("/maker-cases")["cases"], [])
                with post(
                    {"hypothesis": "Test the specified maker information-value comparison."}
                ) as response:
                    r = json.load(response)
                identifier = r["case_id"]
                url = "/maker-cases/" + identifier
                self.assertEqual(get(url)["result"], r["result"])
                self.assertEqual(
                    get("/maker-cases")["cases"][0]["status"], "SAVED_REQUIRES_VERIFICATION"
                )
                for suffix in (
                    "/report.html",
                    "/economics/report.html",
                    "/decision/report.html",
                    "/attribution/report.html",
                ):
                    with opener.open(base + url + suffix, timeout=20) as response:
                        self.assertEqual(response.status, 200)
                for body, origin, status in [
                    ({"hypothesis": "x", "bundle": {}}, None, 400),
                    ({"hypothesis": "x"}, "https://example.com", 403),
                ]:
                    with self.assertRaises(HTTPError) as error:
                        post(body, origin)
                    self.assertEqual(error.exception.code, status)
                    error.exception.close()
                (store / "maker-cases" / identifier / "report.html").write_text("edited")
                with self.assertRaises(HTTPError) as error:
                    get(url + "/report.html")
                self.assertEqual(error.exception.code, 400)
                error.exception.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

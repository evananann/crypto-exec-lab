"""Current conclusions preserve scope and fail closed on broken source evidence."""

from contextlib import redirect_stdout
from copy import deepcopy
import io
import hashlib
from pathlib import Path
import re
import shutil
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, current_decision as d


def published():
    return core.strict_json((d.PUBLICATION / "result.json").read_bytes())


class CurrentDecisionTests(unittest.TestCase):
    def test_full_source_replay_retains_failure_and_does_not_promote(self):
        recorded = core.strict_json((d.bootstrap.PUBLICATION / "result.json").read_bytes())
        if recorded["numpy_version"] != d.bootstrap.np.__version__:
            with self.assertRaises(ValueError):
                d.verify(d.PUBLICATION)
            return
        r = d.verify(d.PUBLICATION)
        self.assertEqual(r, published())
        self.assertEqual(r["original_campaign"]["conclusion"], "OBSERVED_BENCHMARK_FAILURE")
        self.assertEqual(r["development"]["finding"], "DESCRIPTIVE_BENCHMARK_FAILURE")
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        self.assertEqual(r["source_reuse"]["unique_indexed_target_rows"], 390)
        self.assertIsNone(r["source_reuse"]["effective_sample_size"])
        for key in (
            "orders_submitted",
            "new_market_observations",
            "deployment_authorized",
            "formal_conclusion_authorized",
            "research_advancement_authorized",
        ):
            self.assertFalse(r[key])

    def test_memo_keeps_denominators_and_disagreeing_sessions_visible(self):
        text = d.memo(published())
        for value in (
            "0.004538498800",
            "2026-12-03",
            "2026-12-04",
            "260",
            "390",
            "60/100",
            "24/100",
            "12 actual orders",
            "72 delay-sensitivity",
            "not trading P&L",
            "spot-only",
            "Maker quote defense remains a separate unvalidated hypothesis",
        ):
            self.assertIn(value, text)
        self.assertEqual(text.count("[OPEN]"), 4)

    def test_pdf_is_exactly_two_pages_and_bound_to_memo_text(self):
        text = d.memo(published())
        raw = d.pdf(text)
        self.assertEqual(len(re.findall(rb"/Type /Page\b", raw)), 2)
        self.assertIn(hashlib.sha256(text.encode()).hexdigest().encode(), raw)
        self.assertIn(b"/FontFile2", raw)
        self.assertNotIn(b"/FlateDecode", raw)
        self.assertEqual(raw, d.pdf(text))
        self.assertNotEqual(raw, d.pdf(text.replace("DO NOT DEPLOY", "WITHHOLD")))
        for invalid in (
            text * 2,
            text.replace("<!-- pagebreak -->", ""),
            text + "\n" + "overflow " * 10000,
        ):
            with self.assertRaises(ValueError):
                d.pdf(invalid)

    def test_reindexed_result_or_pdf_tampering_still_blocks(self):
        r = published()
        for name, raw in (
            ("result.json", core.encoded({**r, "deployment_authorized": True})),
            ("research-memo.pdf", b"%PDF-1.4 FAKE"),
        ):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                out = Path(temp) / "copy"
                shutil.copytree(d.PUBLICATION, out)
                (out / name).write_bytes(raw)
                (out / "checksums.json").write_bytes(
                    core.encoded({n: core.sha(out / n) for n in d.FILES})
                )
                with patch.object(d, "build", return_value=r), self.assertRaises(ValueError):
                    d.verify(out)

    def test_missing_source_blocks_before_any_parent_is_replayed(self):
        with (
            patch.object(d, "receipts", side_effect=FileNotFoundError("missing")),
            patch.object(d.ablation, "verify") as replay,
        ):
            with self.assertRaises(FileNotFoundError):
                d.build()
            replay.assert_not_called()

    def test_changed_parent_blocks_export_and_cli_sanitizes(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "report"
            captured = io.StringIO()
            with (
                patch.object(
                    d.v1_closeout, "verify_package", side_effect=ValueError("PRIVATE_SOURCE_DETAIL")
                ),
                redirect_stdout(captured),
            ):
                self.assertEqual(d.main(["export", "--out", str(out)]), 2)
            self.assertFalse(out.exists())
            self.assertNotIn("PRIVATE_SOURCE_DETAIL", captured.getvalue())

    def test_missing_member_or_symlink_cannot_be_verified(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "copy"
            shutil.copytree(d.PUBLICATION, out)
            (out / "research-memo.pdf").unlink()
            with self.assertRaises(ValueError):
                d.verify(out)
            (out / "research-memo.pdf").symlink_to(d.PUBLICATION / "research-memo.pdf")
            with self.assertRaises(ValueError):
                d.verify(out)


class CurrentDecisionHTTPTests(unittest.TestCase):
    from tests.test_model_case import ModelCaseHTTPTests as Helpers

    setUp = Helpers.setUp
    get = Helpers.get
    post = Helpers.post

    def test_three_formats_reverify_and_never_contact_account(self):
        with (
            patch.object(d, "verify", return_value=deepcopy(published())) as verify,
            patch.object(
                d.account_fees.capture.FeeClient, "get", side_effect=AssertionError("No network")
            ),
        ):
            self.assertEqual(self.get("/current-decision.json")["decision"], "DO_NOT_DEPLOY")
            for suffix, mime, content in (
                ("html", "text/html", b"/current-decision.pdf"),
                ("pdf", "application/pdf", b"%PDF-1.4"),
            ):
                with self.opener.open(
                    self.base + "/current-decision." + suffix, timeout=20
                ) as response:
                    self.assertIn(mime, response.headers["Content-Type"])
                    self.assertEqual(response.headers["Cache-Control"], "no-store")
                    self.assertIn(content, response.read())
            self.assertEqual(verify.call_count, 3)

    def test_failed_verification_withholds_all_formats_and_blocks_external_origin(self):
        from urllib.error import HTTPError
        from urllib.request import Request

        with patch.object(d, "verify", side_effect=ValueError("PRIVATE_SOURCE")):
            for suffix in ("html", "json", "pdf"):
                with self.assertRaises(HTTPError) as cm:
                    self.get("/current-decision." + suffix)
                self.assertEqual(cm.exception.code, 409)
                self.assertNotIn(b"PRIVATE_SOURCE", cm.exception.read())
                cm.exception.close()
        with self.assertRaises(HTTPError) as cm:
            self.opener.open(
                Request(
                    self.base + "/current-decision.json", headers={"Origin": "https://example.com"}
                ),
                timeout=20,
            )
        self.assertEqual(cm.exception.code, 403)
        cm.exception.close()
        with self.assertRaises(HTTPError) as cm:
            self.post("/current-decision.json", {})
        self.assertEqual(cm.exception.code, 404)
        cm.exception.close()


if __name__ == "__main__":
    unittest.main()

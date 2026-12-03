"""Reviewer handoff: scoped decisions, source verification and public-only export."""

from copy import deepcopy
import hashlib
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
import zipfile

from research.bot import brief, core
from research.bot.server import handler


class ReviewerBriefTests(unittest.TestCase):
    def test_changing_publication_index_during_assembly_blocks_a_mixed_snapshot(self):
        original = core.sha
        anchor = brief.workbench.CAMPAIGN / "checksums.json"
        reads = 0

        def changing(path):
            nonlocal reads
            if Path(path) == anchor:
                reads += 1
                if reads > 1:
                    return "changed-during-assembly"
            return original(path)

        with patch.object(core, "sha", side_effect=changing), self.assertRaises(ValueError):
            brief.build()

    def test_current_brief_keeps_experiments_and_missing_evidence_separate(self):
        r = brief.build()
        current = brief.workbench.campaign()
        self.assertEqual(r["campaign"]["completed_sessions"], current["completed_sessions"])
        self.assertEqual(r["campaign"]["expected_sessions"], current["expected_sessions"])
        self.assertEqual(r["research_action"], brief.research_action(current))
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        self.assertFalse(r["deployment_authorized"])
        self.assertFalse(r["formal_conclusion_authorized"])
        self.assertEqual(r["new_observations"], 0)
        self.assertEqual(r["execution"]["observed_orders"], 6)
        self.assertEqual(r["execution"]["quote_snapshots"], 55)
        self.assertNotIn("native_balance_changes", r["execution"])
        self.assertFalse(r["execution"]["production_calibrated"])
        md, html = brief.render(r)
        for value in (
            "0.130182",
            "-9.739667",
            f"{current['completed_sessions']}/{current['expected_sessions']}",
        ):
            self.assertIn(value, md)
        for slot in current["slots"]:
            self.assertIn(slot["day"] + " " + slot["status"], md)
        self.assertIn("<table>", html)
        self.assertIn("https://github.com/", html)
        self.assertTrue(all(name.startswith("reports/") for name in r["source_sha256"]))

    def test_dated_example_preserves_its_own_bytes_and_original_source_bindings(self):
        # Historical examples need not match tomorrow's current campaign or renderer.
        root = core.ROOT / "reports/reviewer_brief_20261203"
        self.assertEqual({p.name for p in root.iterdir()}, brief.FILES)
        for name, digest in core.strict_json((root / "checksums.json").read_bytes()).items():
            self.assertEqual(core.sha(root / name), digest)
        saved = core.strict_json((root / "evidence.json").read_bytes())
        for name, digest in saved["source_sha256"].items():
            self.assertTrue(name.startswith("reports/") and ".." not in Path(name).parts)
            self.assertEqual(core.sha(core.ROOT / name), digest)

    def test_archive_allowlist_and_verified_export_are_reproducible(self):
        with zipfile.ZipFile(io.BytesIO(brief.archive())) as z:
            self.assertEqual(set(z.namelist()), brief.FILES)
            hashes = core.strict_json(z.read("checksums.json"))
            for name, digest in hashes.items():
                self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(), digest)
            self.assertIn("source_sha256", core.strict_json(z.read("evidence.json")))
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "brief"
            brief.write(out)
            self.assertTrue(brief.verify(out))
            before = (out / "evidence.json").read_bytes()
            with self.assertRaises(FileExistsError):
                brief.write(out)
            self.assertEqual(before, (out / "evidence.json").read_bytes())

    def test_reindexed_alteration_or_extra_member_cannot_pass_live_source_verification(self):
        for name in ("brief.md", "evidence.json", "unexpected.txt"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                out = Path(temp) / "brief"
                brief.write(out)
                if name == "evidence.json":
                    r = core.strict_json((out / name).read_bytes())
                    r["deployment_authorized"] = True
                    (out / name).write_bytes(core.encoded(r))
                else:
                    (out / name).write_text("Unsupported deployment claim")
                (out / "checksums.json").write_bytes(
                    core.encoded(
                        {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                    )
                )
                with self.assertRaises(ValueError):
                    brief.verify(out)

    def test_source_failure_prevents_any_export_and_no_private_or_scoring_api_is_used(self):
        with (
            patch(
                "research.decision_study.okx_demo.Client",
                side_effect=AssertionError("account access"),
            ),
            patch("research.autolab.native_forecast.fit", side_effect=AssertionError("refit")),
            patch.object(core, "ledger", side_effect=AssertionError("uploaded ledger")),
            patch("research.bot.uncertainty.evaluate", side_effect=AssertionError("resampling")),
        ):
            self.assertEqual(brief.build()["new_observations"], 0)
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(brief.execution, "published", side_effect=ValueError("changed")),
        ):
            out = Path(temp) / "brief"
            with self.assertRaises(ValueError):
                brief.write(out)
            self.assertFalse(out.exists())

    def test_positive_research_screen_never_implies_deployment_or_ignores_missing_days(self):
        c = dict(
            conclusion="CONSISTENT_FURTHER_RESEARCH_ONLY",
            completed_sessions=3,
            expected_sessions=3,
            completed_session_results=[dict(conclusion="FURTHER_RESEARCH_ONLY")] * 3,
        )
        self.assertEqual(brief.research_action(c), "FURTHER_INDEPENDENT_RESEARCH_ONLY")
        for changed in (
            dict(completed_sessions=2),
            dict(completed_session_results=c["completed_session_results"][:2]),
            dict(conclusion="INCONCLUSIVE_INCOMPLETE_REPLICATION"),
        ):
            self.assertEqual(brief.research_action(dict(c, **changed)), "WITHHOLD_ADVANCEMENT")
        r = brief.build()
        r["research_action"] = "FURTHER_INDEPENDENT_RESEARCH_ONLY"
        md, _ = brief.render(r)
        self.assertIn("DO NOT DEPLOY", md)
        self.assertIn("further independent research only", md)

    def test_unavailable_metrics_and_html_text_are_not_fabricated(self):
        r = deepcopy(brief.build())
        s = r["campaign"]["sessions"][0]
        s["metrics"] = None
        s["benchmark_decision"] = {}
        s["eligible_opportunities"] = s["total_opportunities"] = None
        md, html = brief.render(r)
        self.assertIn("Unavailable", md)
        self.assertIn("no interval is imputed", md)
        self.assertNotIn("None/None", md)
        self.assertNotIn("<script>", brief.html_document("# Title\n\n<script>alert(1)</script>"))
        self.assertIn("&lt;script&gt;", brief.html_document("<script>"))

    def test_local_download_rechecks_sources_and_never_sends_a_failed_zip(self):
        with tempfile.TemporaryDirectory() as temp:
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(Path(temp) / "store"))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with urlopen(base + "/decision-brief.zip", timeout=10) as response:
                    self.assertEqual(response.headers["Content-Type"], "application/zip")
                    with zipfile.ZipFile(io.BytesIO(response.read())) as z:
                        self.assertEqual(set(z.namelist()), brief.FILES)
                with urlopen(base + "/decision-brief.html", timeout=10) as response:
                    self.assertIn(b"<table>", response.read())
                with patch.object(brief, "build", side_effect=ValueError("changed")):
                    for suffix in ("", ".zip", ".html"):
                        with self.assertRaises(HTTPError) as error:
                            urlopen(base + "/decision-brief" + suffix, timeout=10)
                        self.assertEqual(error.exception.code, 400)
                        self.assertIn("no brief", json.load(error.exception)["message"])
                with self.assertRaises(HTTPError) as error:
                    urlopen(
                        Request(
                            base + "/decision-brief.zip", headers={"Origin": "https://example.com"}
                        ),
                        timeout=10,
                    )
                self.assertEqual(error.exception.code, 403)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

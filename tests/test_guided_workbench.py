"""Guided original-recording workflow, source gates and disk-backed recovery."""

from http.server import ThreadingHTTPServer
import json
import shutil
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from research.bot import core, workbench
from research.bot.server import handler
from tests.test_capture_qualification import fixture


class GuidedWorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.inbox = self.root / "inbox"
        self.recording = self.inbox / "session-01"
        self.recording.mkdir(parents=True)
        fixture(self.recording, seconds=400)
        recipe = core.strict_json(
            (Path(workbench.__file__).parent / "examples/recording-recipe.json").read_bytes()
        )
        recipe["evidence_kind"] = "synthetic"
        core.save(self.recording / "recipe.json", recipe)
        self.store = self.root / "jobs"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store, self.inbox))
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        self.base = "http://127.0.0.1:" + str(self.server.server_port)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, path, body=None, origin=None):
        headers = {"Content-Type": "application/json"}
        if origin:
            headers["Origin"] = origin
        request = Request(
            self.base + path, data=None if body is None else core.encoded(body), headers=headers
        )
        try:
            with urlopen(request, timeout=30) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, json.loads(error.read())

    def prepare(self):
        status, result = self.request("/market/prepare", dict(recording_id="session-01"))
        self.assertEqual(status, 200, result)
        self.assertEqual(result["status"], "PREPARED", result)
        return result

    def test_malformed_recipe_or_saved_contract_does_not_break_lists(self):
        (self.recording / "recipe.json").write_text("[]")
        status, body = self.request("/recordings")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["recordings"][0]["status"], "NEEDS_INPUTS")
        folder = self.store / ("a" * 32)
        folder.mkdir()
        (folder / "protocol.json").write_text("[]")
        status, body = self.request("/jobs")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["jobs"][0]["state"], "NEEDS_INSPECTION")
        self.assertEqual(self.request("/jobs/" + folder.name)[0], 400)

    def test_recording_audit_freeze_run_and_verified_restart_in_one_interface(self):
        with patch(
            "research.autolab.native_forecast.fit",
            side_effect=AssertionError("fit during preparation"),
        ):
            listed = self.request("/recordings")[1]["recordings"]
            self.assertEqual(listed[0]["status"], "NOT_AUDITED")
            prepared = self.prepare()
        job = prepared["job_id"]
        self.assertFalse((self.store / job / "run").exists())
        self.assertEqual(self.request("/jobs")[1]["jobs"][0]["state"], "PREPARED")
        self.assertEqual(self.request("/jobs/" + job)[1]["protocol"], prepared["protocol"])
        status, first = self.request("/run", dict(job_id=job))
        self.assertEqual(status, 200, first)
        self.assertTrue(first["result"]["models_fitted"], first)
        self.assertFalse(first["result"]["deployment_authorized"])
        self.assertEqual(first["result"]["total_opportunities"], 130)
        self.server.RequestHandlerClass = handler(self.store, self.inbox)
        with patch(
            "research.autolab.native_forecast.fit",
            side_effect=AssertionError("refit cached result"),
        ):
            status, second = self.request("/run", dict(job_id=job))
        self.assertEqual(status, 200, second)
        self.assertTrue(second["reused"])
        self.assertEqual(first["result"], second["result"])
        self.assertEqual(
            self.request("/jobs")[1]["jobs"][0]["state"], "SAVED_REPORT_REQUIRES_VERIFICATION"
        )

    def test_changed_source_after_freeze_blocks_run(self):
        p = self.prepare()
        meta = self.recording / "metadata/okx-before.json"
        meta.write_text("{}")
        self.assertEqual(self.request("/jobs/" + p["job_id"])[0], 400)
        status, body = self.request("/run", dict(job_id=p["job_id"]))
        self.assertEqual(status, 200, body)
        self.assertTrue(body["result"]["conclusion"].startswith("BLOCKED"), body)
        self.assertFalse(body["result"]["models_fitted"])

    def test_failed_recording_preserves_diagnostics_and_never_fits(self):
        (self.recording / "metadata/okx-before.json").unlink()
        with patch(
            "research.autolab.native_forecast.fit", side_effect=AssertionError("fit failed source")
        ):
            status, body = self.request("/market/prepare", dict(recording_id="session-01"))
        self.assertEqual(status, 200, body)
        self.assertEqual(body["status"], "BLOCKED_RECORDING")
        self.assertIsNone(body["protocol"])
        self.assertTrue((self.store / body["job_id"] / "recording-audit/audit.json").is_file())
        self.assertFalse((self.store / body["job_id"] / "run").exists())

    def test_inbox_paths_symlinks_extra_fields_and_foreign_origins_are_rejected(self):
        for name in ("../session-01", "/tmp", "session-01/metadata"):
            self.assertEqual(self.request("/market/prepare", dict(recording_id=name))[0], 400)
        (self.inbox / "alias").symlink_to(self.recording, target_is_directory=True)
        self.assertEqual(self.request("/market/prepare", dict(recording_id="alias"))[0], 400)
        self.assertEqual(
            self.request("/market/prepare", dict(recording_id="session-01", path="/tmp"))[0], 400
        )
        self.assertEqual(self.request("/recordings", origin="https://example.com")[0], 403)
        self.assertEqual(self.request("/campaign", origin="https://example.com")[0], 403)
        self.assertEqual(self.request("/jobs", origin="https://example.com")[0], 403)
        self.assertEqual(self.request("/recordings?path=/tmp")[0], 404)

    def test_snapshot_is_verified_dated_and_not_a_live_collection_claim(self):
        status, body = self.request("/campaign")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["status"], "VERIFIED_PUBLISHED_SNAPSHOT")
        self.assertEqual(body["expected_sessions"], len(body["slots"]))
        self.assertEqual(
            body["completed_sessions"], sum(s["status"] == "COMPLETED" for s in body["slots"])
        )
        self.assertEqual(len(body["completed_session_results"]), body["completed_sessions"])
        self.assertEqual(
            [s["day"] for s in body["completed_session_results"]],
            [s["day"] for s in body["slots"] if s["status"] == "COMPLETED"],
        )
        self.assertFalse(body["live_status"])
        self.assertFalse(body["collection_installed"])
        self.assertEqual(body["first_session"]["conclusion"], "OBSERVED_BENCHMARK_FAILURE")
        with patch.object(workbench, "CAMPAIGN", self.root):
            self.assertEqual(self.request("/campaign")[0], 400)

    def test_snapshot_rejects_missing_session_and_mismatched_receipt_even_with_new_index(self):
        latest = core.strict_json((workbench.CAMPAIGN / "latest-attempt.json").read_bytes())["day"]
        filename = "session-" + latest + ".json"
        for kind in ("missing", "receipt", "metric"):
            folder = self.root / ("publication-" + kind)
            shutil.copytree(workbench.CAMPAIGN, folder)
            if kind == "missing":
                (folder / filename).unlink()
            elif kind == "receipt":
                receipt = core.strict_json((folder / "latest-attempt.json").read_bytes())
                receipt["ended_at"] = "2000-01-01T00:00:00+00:00"
                (folder / "latest-attempt.json").write_bytes(core.encoded(receipt))
            else:
                session = core.strict_json((folder / filename).read_bytes())
                session["metrics"]["candidate"]["mae_bps"] = 0
                (folder / filename).write_bytes(core.encoded(session))
            (folder / "checksums.json").write_bytes(
                core.encoded(
                    {
                        p.name: core.sha(p)
                        for p in folder.iterdir()
                        if p.is_file() and p.name != "checksums.json"
                    }
                )
            )
            with self.subTest(kind=kind), patch.object(workbench, "CAMPAIGN", folder):
                self.assertEqual(self.request("/campaign")[0], 400)

    def test_completed_analysis_with_unavailable_metrics_is_not_reported_as_zero(self):
        folder = self.root / "blocked-analysis"
        shutil.copytree(workbench.CAMPAIGN, folder)
        receipt = core.strict_json((folder / "latest-attempt.json").read_bytes())
        filename = "session-" + receipt["day"] + ".json"
        session = core.strict_json((folder / filename).read_bytes())
        session.pop("metrics")
        session["conclusion"] = "BLOCKED_INSUFFICIENT_TRAINING"
        (folder / filename).write_bytes(core.encoded(session))
        digest = core.sha(folder / filename)
        summary = core.strict_json((folder / "result.json").read_bytes())
        slot = next(s for s in summary["slots"] if s["day"] == receipt["day"])
        slot.update(conclusion=session["conclusion"], result_sha256=digest)
        receipt = core.strict_json((folder / "latest-attempt.json").read_bytes())
        receipt.update(conclusion=session["conclusion"], result_sha256=digest)
        (folder / "latest-attempt.json").write_bytes(core.encoded(receipt))
        (folder / "result.json").write_bytes(core.encoded(summary))
        (folder / "checksums.json").write_bytes(
            core.encoded(
                {
                    p.name: core.sha(p)
                    for p in folder.iterdir()
                    if p.is_file() and p.name != "checksums.json"
                }
            )
        )
        with patch.object(workbench, "CAMPAIGN", folder):
            status, body = self.request("/campaign")
        self.assertEqual(status, 200, body)
        self.assertIsNone(body["completed_session_results"][-1]["metrics"])
        self.assertEqual(body["conclusion"], summary["conclusion"])

    def test_saved_result_tamper_fails_checked_reopen_and_partial_run_is_retained(self):
        p = self.prepare()
        job = p["job_id"]
        self.request("/run", dict(job_id=job))
        (self.store / job / "run/result.json").write_text("{}")
        self.assertEqual(self.request("/run", dict(job_id=job))[0], 400)
        second = self.prepare()["job_id"]
        (self.store / second / "run").mkdir()
        self.assertEqual(self.request("/jobs")[1]["jobs"][0]["state"], "INCOMPLETE_OR_RUNNING")
        self.assertEqual(self.request("/run", dict(job_id=second))[0], 400)
        self.assertTrue((self.store / second / "run").is_dir())


if __name__ == "__main__":
    unittest.main()

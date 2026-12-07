"""Operations metadata retries never hide failed or untrusted source evidence."""

from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from research.roadmap import operations_timeline as timeline
from scripts import collection_timeline as original


def response(body=None, error="", code=0):
    return subprocess.CompletedProcess([], code, json.dumps(body), error)


def run():
    return dict(
        id=7,
        head_branch="main",
        head_repository={"full_name": "owner/repo"},
        path=".github/workflows/live-study.yml",
        event="schedule",
        head_sha="a" * 40,
        created_at="2026-12-07T12:00:00Z",
        run_started_at="2026-12-07T12:00:05Z",
        conclusion="failure",
        run_attempt=1,
    )


def source(change=None, fail_jobs=False):
    r = run()
    if change:
        r.update(change)

    def fetch(endpoint):
        if endpoint == "repos/owner/repo":
            return {"default_branch": "main"}
        if endpoint.endswith(".yml"):
            return {"state": "disabled_manually"}
        if "/jobs?" in endpoint:
            if fail_jobs:
                raise timeline.InspectionError("HTTP_FAILURE", 3, 503)
            return {
                "total_count": 1,
                "jobs": [
                    {
                        "id": 8,
                        "run_id": 7,
                        "name": "collect",
                        "steps": [{"name": sorted(original.COLLECT)[0], "conclusion": "skipped"}],
                    }
                ],
            }
        return {
            "total_count": 1 if "live-study.yml" in endpoint else 0,
            "workflow_runs": [r] if "live-study.yml" in endpoint else [],
        }

    return fetch


class RetryTests(unittest.TestCase):
    def test_transient_failure_then_success_is_get_only_and_counted(self):
        runner = Mock(
            side_effect=[
                response(error="HTTP 503 private-key\n::error::injected", code=1),
                response({"ok": True}),
            ]
        )
        pause = Mock()
        read = timeline.Reader(runner=runner, pause=pause)
        self.assertEqual(read("repos/owner/repo"), {"ok": True})
        self.assertEqual((read.requests, read.retries), (2, 1))
        pause.assert_called_once_with(1)
        self.assertEqual(runner.call_args.args[0][:4], ["gh", "api", "--method", "GET"])
        self.assertEqual(runner.call_args.kwargs["timeout"], 30)

    def test_timeout_retries_are_bounded_and_sanitized(self):
        runner = Mock(side_effect=subprocess.TimeoutExpired("secret command", 30))
        pause = Mock()
        read = timeline.Reader(runner=runner, pause=pause)
        with self.assertRaises(timeline.InspectionError) as error:
            read("repos/owner/repo")
        self.assertEqual(
            error.exception.public(),
            {"code": "REQUEST_TIMEOUT", "attempts": 3, "http_status": None},
        )
        self.assertNotIn("secret", str(error.exception))
        self.assertEqual((runner.call_count, pause.call_count), (3, 2))

    def test_permanent_permissions_and_unknown_errors_are_not_retried(self):
        for text in [
            "HTTP 403 permission denied secret",
            "HTTP 404 not found",
            "credential failure",
        ]:
            runner = Mock(return_value=response(error=text, code=1))
            pause = Mock()
            with self.assertRaises(timeline.InspectionError):
                timeline.Reader(runner=runner, pause=pause)("repos/owner/repo")
            self.assertEqual(runner.call_count, 1)
            pause.assert_not_called()

    def test_connection_failure_retries_but_rate_limits_require_later_review(self):
        read = timeline.Reader(
            runner=Mock(
                side_effect=[response(error="error connecting to host", code=1), response({})]
            ),
            pause=Mock(),
        )
        self.assertEqual(read("repos/owner/repo"), {})
        self.assertEqual(read.retries, 1)
        for text in ["HTTP 429", "HTTP 403 API rate limit exceeded"]:
            runner, pause = Mock(return_value=response(error=text, code=1)), Mock()
            with self.assertRaises(timeline.InspectionError) as error:
                timeline.Reader(runner=runner, pause=pause)("repos/owner/repo")
            self.assertEqual(error.exception.code, "RATE_LIMITED")
            self.assertEqual(runner.call_count, 1)
            pause.assert_not_called()

    def test_malformed_json_does_not_become_success_or_retry(self):
        runner = Mock(return_value=subprocess.CompletedProcess([], 0, "NaN", ""))
        with self.assertRaises(timeline.InspectionError):
            timeline.Reader(runner=runner, pause=Mock())("repos/owner/repo")
        self.assertEqual(runner.call_count, 1)

    def test_global_deadline_and_request_budget_stop_before_network(self):
        for mode in ["time", "requests"]:
            runner = Mock()
            clock = Mock(return_value=0)
            read = timeline.Reader(runner=runner, clock=clock)
            if mode == "time":
                clock.return_value = 601
            else:
                read.requests = 512
            with self.assertRaises(timeline.InspectionError):
                read("repos/owner/repo")
            runner.assert_not_called()


class EvidenceTests(unittest.TestCase):
    def test_complete_inspection_preserves_failure_skips_and_history_limit(self):
        result = timeline.inspect("owner/repo", source())
        self.assertEqual(result["status"], "TIMELINE_INSPECTED")
        self.assertEqual(result["runs"][0]["conclusion"], "failure")
        self.assertEqual(
            result["runs"][0]["jobs"][0]["collection_observation"],
            "not executed: collection step skipped",
        )
        self.assertEqual(result["runs"][0]["root_cause"], "unknown")
        self.assertFalse(result["workflows"][0]["history_truncated"])
        self.assertEqual(result["workflows"][0]["returned_runs"], 1)

    def test_missing_run_page_is_not_labeled_complete_history(self):
        delegate = source()

        def fetch(endpoint):
            value = delegate(endpoint)
            if "workflow_runs" in value and value["workflow_runs"]:
                value["total_count"] = 101
            return value

        result = timeline.inspect("owner/repo", fetch)
        self.assertEqual(result["status"], "INCOMPLETE_EVIDENCE")
        self.assertEqual(result["runs"], [])

    def test_exhausted_job_read_keeps_inventory_and_partial_error(self):
        result = timeline.inspect("owner/repo", source(fail_jobs=True))
        self.assertEqual(result["status"], "INCOMPLETE_EVIDENCE")
        self.assertEqual(result["runs"], [])
        self.assertEqual(len(result["workflows"]), 2)
        self.assertEqual(
            result["errors"][0],
            dict(context="live-study.yml:7", code="HTTP_FAILURE", attempts=3, http_status=503),
        )

    def test_untrusted_or_naive_run_is_rejected_before_job_read(self):
        for change in [
            {"path": ".github/workflows/replication-study.yml"},
            {"head_branch": "other"},
            {"created_at": "2026-12-07T12:00:00"},
        ]:
            fetch = Mock(side_effect=source(change))
            result = timeline.inspect("owner/repo", fetch)
            self.assertEqual(result["status"], "INCOMPLETE_EVIDENCE")
            self.assertFalse(any("/jobs?" in call.args[0] for call in fetch.call_args_list))

    def test_job_pagination_keeps_all_rows_and_rejects_wrong_run_or_duplicates(self):
        first = [{"id": i + 1, "run_id": 7} for i in range(100)]
        fetch = Mock(
            side_effect=[
                {"total_count": 101, "jobs": first},
                {"total_count": 101, "jobs": [{"id": 101, "run_id": 7}]},
            ]
        )
        self.assertEqual(len(timeline.jobs(fetch, "owner/repo", 7)), 101)
        self.assertIn("page=2", fetch.call_args.args[0])
        for rows in [[{"id": 1, "run_id": 8}], [{"id": 1, "run_id": 7}] * 2]:
            with self.assertRaises(timeline.InspectionError):
                timeline.jobs(lambda _: dict(total_count=len(rows), jobs=rows), "owner/repo", 7)

    def test_partial_cli_writes_diagnostics_and_fails_without_raw_exception(self):
        result = timeline.inspect("owner/repo", source(fail_jobs=True))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "timeline.json"
            output = io.StringIO()
            with patch.object(timeline, "inspect", return_value=result), redirect_stdout(output):
                self.assertEqual(
                    timeline.main(
                        [
                            "--repository",
                            "owner/repo",
                            "--out",
                            str(out),
                            "--summary",
                            str(Path(tmp) / "summary.md"),
                        ]
                    ),
                    1,
                )
            self.assertIn("INCOMPLETE_EVIDENCE", (Path(tmp) / "summary.md").read_text())
            self.assertEqual(json.loads(out.read_bytes()), result)
            self.assertIn("::error title=Collection timeline inspection::", output.getvalue())
            before = out.read_bytes()
            with (
                patch.object(timeline, "inspect") as inspect,
                redirect_stdout(io.StringIO()),
                redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                timeline.main(["--repository", "owner/repo", "--out", str(out)])
            inspect.assert_not_called()
            self.assertEqual(out.read_bytes(), before)

    def test_validated_interpreter_is_not_changed_by_delivery_layer(self):
        source_run = run()
        before = deepcopy(source_run)
        self.assertEqual(
            original.run_evidence(source_run, [], "owner/repo")["creation_to_run_start_seconds"], 5
        )
        self.assertEqual(source_run, before)
        with self.assertRaises(ValueError):
            timeline.inspect("https://untrusted/path", Mock())

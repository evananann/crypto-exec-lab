"""Public health requires the complete pinned snapshot, never an older fallback."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import URLError

from research import site_readback as r


def encoded(value):
    return (json.dumps(value, sort_keys=True) + "\n").encode()


def fixture():
    files = {name: b"public: " + name.encode() for name in r.REQUIRED}
    questions = []
    for n in range(8):
        identifier = "scope_" + chr(ord("a") + n)
        name = "questions/" + identifier + ".json"
        files[name] = encoded({"scope": identifier})
        questions.append(dict(id=identifier, path=name, sha256=r.sha(files[name])))
    files["site.json"] = encoded(
        dict(
            kind="STATIC_RETAINED_RESEARCH_WORKFLOW_V1",
            decision="DO_NOT_DEPLOY",
            new_study_created=False,
            new_observations=0,
            questions=questions,
            as_of="2026-12-16",
        )
    )
    files["site-checksums.json"] = encoded({n: r.sha(raw) for n, raw in files.items()})
    return files, r.sha(files["site-checksums.json"])


class SiteReadbackTests(unittest.TestCase):
    def test_deployment_checkout_and_build_pin_have_explicit_permissions(self):
        workflow = (
            Path(__file__).resolve().parents[1] / ".github/workflows/portfolio-pages.yml"
        ).read_text()
        deploy = workflow.split("  deploy:\n", 1)[1]
        self.assertIn("contents: read", deploy.split("    steps:\n", 1)[0])
        self.assertIn("needs.build.outputs.manifest_sha", deploy)
        self.assertIn("ref: ${{ github.sha }}", deploy)
        self.assertIn("persist-credentials: false", deploy)
        self.assertIn("public-site-readback-${{ github.run_attempt }}", deploy)

    def test_entire_snapshot_is_checked_without_market_or_account_claims(self):
        files, sha = fixture()
        result = r.readback(sha, get=files.__getitem__)
        self.assertEqual(result["verified_file_count"], len(files) - 1)
        self.assertEqual(
            {f["path"] for f in result["verified_files"]}, set(files) - {"site-checksums.json"}
        )
        self.assertEqual(result["expected_manifest_sha256"], sha)
        self.assertEqual(result["attempts"], 1)
        for key in (
            "source_data_refreshed",
            "live_account_checked",
            "trading_deployment_authorized",
        ):
            self.assertFalse(result[key])

    def test_old_manifest_changed_member_and_missing_file_block(self):
        files, sha = fixture()
        for name in ("site-checksums.json", "questions/scope_a.json", "current/research-memo.pdf"):
            with self.subTest(name=name), self.assertRaises(r.ReadbackError):
                r.readback(sha, get={**files, name: b"changed bytes"}.__getitem__, attempts=1)
        del files["current/result.json"]
        with self.assertRaises(r.ReadbackError):
            r.readback(sha, get=files.__getitem__, attempts=1)

    def test_propagation_retry_rechecks_all_files(self):
        files, sha = fixture()
        requests, pauses = [], []

        def get(name):
            requests.append(name)
            return b"old manifest" if len(requests) == 1 else files[name]

        result = r.readback(sha, get=get, pause=pauses.append)
        self.assertEqual(result["attempts"], 2)
        self.assertEqual(result["failed_snapshot_attempts"], 1)
        self.assertEqual(requests.count("site-checksums.json"), 2)
        self.assertEqual(set(requests), set(files))
        self.assertEqual(pauses, [5])

    def test_invalid_paths_and_redirect_fallback_are_rejected(self):
        original, _ = fixture()
        for bad in (
            "../secret",
            "/absolute",
            "https://example.com/a",
            "a//b",
            "a/./b",
            "a/../b",
            "a?x=1",
            "a\\b",
        ):
            self.assertFalse(r.valid_path(bad), bad)
            files = dict(original)
            manifest = json.loads(files["site-checksums.json"])
            manifest[bad] = "0" * 64
            files["site-checksums.json"] = encoded(manifest)
            with self.assertRaises(r.ReadbackError):
                r.snapshot(r.sha(files["site-checksums.json"]), get=files.__getitem__)
        self.assertIsNone(r.NoRedirect().redirect_request(None, None, None, None, None, None))

    def test_duplicate_json_nonfinite_values_and_invalid_pins_block(self):
        for raw in (b'{"a":1,"a":2}', b'{"a":NaN}'):
            with self.assertRaises(ValueError):
                r.strict_json(raw)
        for invalid in ("", "0" * 63, "G" * 64, None):
            with self.assertRaises(r.ReadbackError):
                r.readback(invalid, get=lambda _: self.fail("Invalid pin must not fetch"))

    def test_wrong_question_identity_blocks_even_with_matching_file_hashes(self):
        files, _ = fixture()
        meta = json.loads(files["site.json"])
        meta["questions"][0]["sha256"] = "0" * 64
        files["site.json"] = encoded(meta)
        files["site-checksums.json"] = encoded(
            {n: r.sha(raw) for n, raw in files.items() if n != "site-checksums.json"}
        )
        with self.assertRaises(r.ReadbackError):
            r.snapshot(r.sha(files["site-checksums.json"]), get=files.__getitem__)

    def test_deadline_stops_before_network_or_additional_sleep(self):
        values = iter((0, 181, 181))
        with self.assertRaises(r.ReadbackError):
            r.readback(
                "0" * 64,
                get=lambda _: self.fail("Expired run must not fetch"),
                clock=lambda: next(values),
                pause=lambda _: self.fail("Expired run must not sleep"),
            )

    def test_fetch_uses_only_the_fixed_origin_and_bounded_responses(self):
        class Response:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def geturl(self):
                return r.BASE + "site.json"

            def read(self, bound):
                self.bound = bound
                return b"{}"

        response = Response()
        with patch.object(r, "build_opener") as opener:
            opener.return_value.open.return_value = response
            self.assertEqual(r.fetch("site.json"), b"{}")
            self.assertEqual(
                opener.return_value.open.call_args.args[0].full_url, r.BASE + "site.json"
            )
            self.assertEqual(opener.return_value.open.call_args.kwargs, {"timeout": 10})
            self.assertEqual(response.bound, r.MAX_FILE_BYTES + 1)
        with self.assertRaises(r.ReadbackError):
            r.fetch("https://unapproved.example/")

    def test_cli_writes_success_once_and_sanitizes_failure(self):
        files, sha = fixture()
        result = r.readback(sha, get=files.__getitem__)
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "readback.json"
            with patch.object(r, "readback", return_value=result), redirect_stdout(io.StringIO()):
                self.assertEqual(r.main(["--manifest-sha", sha, "--output", str(out)]), 0)
                self.assertEqual(json.loads(out.read_text()), result)
                self.assertEqual(r.main(["--manifest-sha", sha, "--output", str(out)]), 2)
            out.unlink()
            captured = io.StringIO()
            with (
                patch.object(r, "readback", side_effect=URLError("PRIVATE_PROXY_DETAIL")),
                redirect_stdout(captured),
            ):
                self.assertEqual(r.main(["--manifest-sha", sha, "--output", str(out)]), 2)
            self.assertFalse(out.exists())
            self.assertNotIn("PRIVATE_PROXY_DETAIL", captured.getvalue())


if __name__ == "__main__":
    unittest.main()

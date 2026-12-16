"""GET-only capture recovery, privacy and transcript invariants, without credentials."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, fee_profile_capture as f


class CaptureTests(unittest.TestCase):
    def run_capture(self, root, failure=None):
        out = root / "capture"
        calls = []

        class FakeClient:
            origin = "https://eea.okx.com"

            def __init__(self, region):
                pass

            def get(self, path, params, private):
                lines = (out / "events.jsonl").read_bytes().splitlines()
                intent = core.strict_json(lines[-1])
                assert intent["record_kind"] == "request" and intent["path"] == path
                assert intent["params"] == params and intent["authenticated"] == private
                calls.append((path, params, private))
                if failure and len(calls) == 3:
                    raise failure
                return [dict(account_private_field="PRIVATE_ACCOUNT_VALUE")]

        result = f.capture(out, client_factory=FakeClient)
        return out, result, calls

    def test_fixed_requests_are_logged_before_dispatch_and_source_is_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            out, result, calls = self.run_capture(Path(temporary))
            self.assertEqual(len(calls), 5)
            self.assertEqual(calls, [(p, q, a) for _, p, q, a in f.LOOKUPS])
            self.assertTrue(result["manifest"]["complete"])
            self.assertIsNone(result["header"]["transport_request_count"])
            self.assertEqual(result["manifest"]["orders_submitted"], 0)
            self.assertEqual(out.stat().st_mode & 0o777, 0o700)
            self.assertTrue(
                all(p.stat().st_mode & 0o777 == 0o600 for p in out.rglob("*") if p.is_file())
            )
            self.assertEqual(result, f.verify(out))
            self.assertFalse(hasattr(f.FeeClient, "post_order"))

    def test_api_error_is_retained_without_retry_or_private_exception_text(self):
        with tempfile.TemporaryDirectory() as temporary:
            out, result, calls = self.run_capture(
                Path(temporary), f.okx_demo.DemoError("OKX API code 51000; PRIVATE_MESSAGE")
            )
            self.assertEqual(len(calls), 5)
            errors = [r for r in result["records"] if r.get("status") == "CLIENT_ERROR"]
            self.assertEqual(len(errors), 1)
            self.assertEqual(errors[0]["api_error_codes"], ["51000"])
            self.assertIsNone(errors[0]["rows"])
            self.assertNotIn("PRIVATE_MESSAGE", (out / "events.jsonl").read_text())
            self.assertTrue(result["manifest"]["complete"])

    def test_crash_keeps_failed_prefix_and_path_cannot_be_reused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            out = root / "capture"
            with self.assertRaises(RuntimeError):
                self.run_capture(root, RuntimeError("private transport detail"))
            manifest = core.strict_json((out / "manifest.json").read_bytes())
            self.assertFalse(manifest["complete"])
            self.assertTrue(manifest["capture_fault"])
            with self.assertRaises(ValueError):
                f.verify(out)
            with self.assertRaises(ValueError):
                f.capture(out, client_factory=lambda _: None)

    def test_reindexed_query_or_source_tampering_blocks(self):
        for mode in ("query", "source", "schema"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temporary:
                out, _, _ = self.run_capture(Path(temporary))
                if mode == "query":
                    path = out / "events.jsonl"
                    rows = [core.strict_json(x) for x in path.read_bytes().splitlines()]
                    rows[0]["path"] = "/api/v5/trade/order"
                    path.write_bytes(
                        b"".join(
                            (json.dumps(r, separators=(",", ":")) + "\n").encode() for r in rows
                        )
                    )
                elif mode == "source":
                    (out / "sources/research/bot/fee_profile_capture.py").write_text(
                        "modified source"
                    )
                else:
                    path = out / "header.json"
                    h = core.strict_json(path.read_bytes())
                    h["schema_version"] = True
                    path.write_bytes(core.encoded(h))
                path = out / "manifest.json"
                m = core.strict_json(path.read_bytes())
                m["files"] = {
                    str(p.relative_to(out)): core.sha(p)
                    for p in out.rglob("*")
                    if p.is_file() and p.name != "manifest.json"
                }
                path.write_bytes(core.encoded(m))
                with self.assertRaises(ValueError):
                    f.verify(out)

    def test_repository_path_and_unexpected_origin_are_rejected_before_persistence(self):
        out = core.ROOT / "data/raw/forbidden-fee-capture-test"
        self.assertFalse(out.exists())
        with self.assertRaises(ValueError):
            f.capture(out, client_factory=lambda _: None)
        self.assertFalse(out.exists())
        with tempfile.TemporaryDirectory() as temporary:

            class BadClient:
                origin = "https://example.com"

            out = Path(temporary) / "capture"
            with self.assertRaises(ValueError):
                f.capture(out, client_factory=lambda _: BadClient())
            self.assertFalse(out.exists())

    def test_cli_sanitizes_unexpected_capture_errors(self):
        output = io.StringIO()
        with (
            redirect_stdout(output),
            patch.object(f, "capture", side_effect=RuntimeError("PRIVATE_CREDENTIAL")),
        ):
            self.assertEqual(f.main(["capture", "--private-out", "private-path"]), 2)
        self.assertNotIn("PRIVATE_CREDENTIAL", output.getvalue())
        self.assertNotIn("private-path", output.getvalue())


if __name__ == "__main__":
    unittest.main()

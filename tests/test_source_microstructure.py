"""Source-derived arithmetic is replayable without claiming live delivery or edge."""

from contextlib import redirect_stdout
from copy import deepcopy
from http.server import ThreadingHTTPServer
import io
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener

from research.bot import core, source_microstructure as source, server
from tests.test_causal_microstructure import streams, CALENDAR


def reindex(out):
    (out / "checksums.json").write_bytes(
        core.encoded({p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"})
    )


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.contexts = {
            day: dict(calendar=CALENDAR, archive_sha256="0" * 64, segment_hashes=["0" * 64])
            for day in source.base.source.DAYS
        }
        self.addCleanup(patch.stopall)
        patch.object(source.base, "contexts", return_value=self.contexts).start()

    def package(self):
        out = self.root / "report"
        out.mkdir()
        summaries = {}
        for day, c in self.contexts.items():
            data = streams()
            for s in data.values():
                s["clock_id"] = "archive:" + c["archive_sha256"]
            summaries[day], outputs = source.derived(data, CALENDAR, c)
            (out / (day + "-quotes.json.gz")).write_bytes(source.packed(source.canonical(data)))
            for name, raw in outputs.items():
                (out / (day + "-" + name)).write_bytes(raw)
        source.finish(out, summaries)
        return out

    def test_synthetic_package_verifies_after_relocation(self):
        out = self.package().rename(self.root / "relocated")
        r = source.verify(out)
        self.assertEqual(r["total_opportunities"], 3)
        self.assertEqual(r["retained_quote_rows"], 18)
        self.assertTrue(r["raw_archive_replay_required"])
        self.assertFalse(r["model_runner_input_ready"])

    def test_reindexed_csv_tamper_is_recomputed(self):
        out = self.package()
        p = out / (source.base.source.DAYS[0] + "-features.csv")
        p.write_bytes(p.read_bytes().replace(b"10.000000", b"99.000000", 1))
        reindex(out)
        with self.assertRaises(ValueError):
            source.verify(out)

    def test_reindexed_audit_cannot_invent_feature_delivery(self):
        out = self.package()
        p = out / (source.base.source.DAYS[0] + "-audit.jsonl")
        r = core.strict_json(p.read_bytes())
        r["feature_available_ns"] = 1
        p.write_bytes(source.canonical(r))
        reindex(out)
        with self.assertRaises(ValueError):
            source.verify(out)

    def test_reindexed_quote_tamper_cannot_retain_original_arithmetic(self):
        out = self.package()
        p = out / (source.base.source.DAYS[0] + "-quotes.json.gz")
        data = core.strict_json(source.unpacked(p))
        data["okx"]["quotes"][-1]["bid_qty"] = "50"
        p.write_bytes(source.packed(source.canonical(data)))
        reindex(out)
        with self.assertRaises(ValueError):
            source.verify(out)

    def test_quote_tape_must_be_canonical_and_bind_original_segments(self):
        out = self.package()
        p = out / (source.base.source.DAYS[0] + "-quotes.json.gz")
        data = core.strict_json(source.unpacked(p))
        p.write_bytes(source.packed(core.encoded(data)))
        reindex(out)
        with self.assertRaises(ValueError):
            source.verify(out)
        data["okx"]["quotes"][0]["segment_sha256"] = "1" * 64
        p.write_bytes(source.packed(source.canonical(data)))
        reindex(out)
        with self.assertRaises(ValueError):
            source.verify(out)

    def test_unknown_files_and_symlinks_fail_closed(self):
        out = self.package()
        p = out / "extra.txt"
        p.write_text("extra")
        with self.assertRaises(ValueError):
            source.verify(out)
        p.unlink()
        p = out / "README.md"
        p.unlink()
        p.symlink_to(self.root / "unread-private-file")
        with self.assertRaises(ValueError):
            source.verify(out)

    def test_bounded_decompression_and_invalid_gzip(self):
        out = self.package()
        p = out / (source.base.source.DAYS[0] + "-quotes.json.gz")
        with patch.object(source, "MAX_UNPACKED", 10), self.assertRaises(ValueError):
            source.verify(out)
        p.write_bytes(b"not-gzip")
        reindex(out)
        with self.assertRaises(ValueError):
            source.verify(out)

    def test_derived_source_clock_and_unit_cannot_be_relabelled(self):
        c = self.contexts[source.base.source.DAYS[0]]
        for field, value in [("clock_id", "another"), ("quantity_unit", "UNKNOWN")]:
            data = streams()
            for s in data.values():
                s["clock_id"] = "archive:" + c["archive_sha256"]
            data["okx"][field] = value
            with self.assertRaises(ValueError):
                source.derived(data, CALENDAR, c)

    def test_cli_errors_do_not_disclose_private_paths(self):
        for mode in ("write", "verify", "replay"):
            log = io.StringIO()
            with redirect_stdout(log):
                code = source.main([mode, "--out", str(self.root / "private-output")])
            self.assertEqual(code, 2)
            self.assertIn("BLOCKED_CAUSAL_MICROSTRUCTURE", log.getvalue())
            self.assertNotIn(str(self.root), log.getvalue())

    def test_original_replay_command_requires_archives_and_never_overwrites(self):
        out = self.package()
        with self.assertRaises(ValueError):
            source.write(self.root / "missing", out)
        private = self.root / "partial"
        with self.assertRaises((ValueError, OSError)):
            source.write(self.root / "missing", private)
        self.assertFalse((private / "result.json").exists())


class PublishedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = source.verify(source.PUBLICATION)

    def test_full_calendars_independent_availability_and_no_promoted_claims(self):
        r = self.result
        self.assertEqual(r["total_opportunities"], 390)
        self.assertEqual(set(r["sessions"]), set(source.base.source.DAYS))
        for s in r["sessions"].values():
            self.assertEqual(s["opportunities"], 130)
            for role in ("local", "leader"):
                for group in ("snapshot", "window"):
                    self.assertEqual(
                        s["roles"][role][group]["available"] + s["roles"][role][group]["missing"],
                        130,
                    )
        self.assertEqual(r["new_market_observations"], 0)
        self.assertEqual(r["account_actions_performed"], 0)
        for flag in (
            "models_fitted",
            "forecasts_generated",
            "statistical_inference_performed",
            "feature_delivery_observed",
            "forecast_delivery_observed",
            "model_runner_input_ready",
            "source_clock_authenticated",
            "research_advancement_authorized",
            "deployment_authorized",
        ):
            self.assertIs(r[flag], False)
        self.assertTrue(r["raw_archive_replay_required"])

    def test_read_only_workbench_report_and_fail_closed_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "store"
            http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
            Thread(target=http.serve_forever, daemon=True).start()
            self.addCleanup(http.server_close)
            self.addCleanup(http.shutdown)
            opener = build_opener(ProxyHandler({}))
            url = f"http://127.0.0.1:{http.server_port}/causal-microstructure.html"
            with patch.object(source, "verify", return_value=deepcopy(self.result)) as verify:
                response = opener.open(url)
                self.assertEqual(response.status, 200)
                self.assertIn(b"OFI", response.read())
                verify.assert_called_once_with(source.PUBLICATION)
            with patch.object(
                source, "verify", side_effect=ValueError("private-path-must-not-leak")
            ):
                with self.assertRaises(HTTPError) as caught:
                    opener.open(url)
                self.assertEqual(caught.exception.code, 409)
                self.assertNotIn(b"private-path", caught.exception.read())
            self.assertEqual(list(store.iterdir()), [])


if __name__ == "__main__":
    unittest.main()

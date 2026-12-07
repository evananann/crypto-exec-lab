"""Published economic/operational views reverify receipts without live account access."""

from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from research.bot import latency_value, operational_readiness, source_probe, target_preflight
from research.roadmap import qualification_soak


class PublishedProgressTests(unittest.TestCase):
    def test_published_economic_finding_is_recomputed_from_original_source(self):
        r = latency_value.verify(latency_value.PUBLICATION)
        self.assertEqual(r, latency_value.build())
        self.assertEqual(r["conditional_finding"], "ZERO_DELAY_STILL_BELOW_QUOTED_HURDLE")
        self.assertEqual(
            r["original_scientific_conclusion"], "inconclusive_missing_coverage_or_precision"
        )
        self.assertEqual(sum(len(p["all_original_cells"]) for p in r["phases"].values()), 72)

    def test_actual_readiness_receipt_keeps_failed_clock_gate_and_raw_data_private(self):
        r = operational_readiness.verify(operational_readiness.PUBLICATION)
        self.assertEqual(r["target_status"], "BLOCKED_SPOT_ONLY_MODE")
        self.assertEqual(sum(r["rehearsal_checks"].values()), 10)
        self.assertFalse(r["rehearsal_checks"]["daemon_clock_diagnostics"])
        self.assertEqual(
            r["final_metrics"]["recognized_bbo_counts"], {"binance-bbo": 539297, "okx-bbo": 32091}
        )
        self.assertTrue(r["private_rehearsal_measurements_reproduced"])
        self.assertFalse(r["production_host_qualified"])
        self.assertFalse(r["study_enrolled"])
        packet = operational_readiness.read(operational_readiness.PUBLICATION / "observations.json")
        forbidden = {
            "uid",
            "mainUid",
            "apiKey",
            "secret",
            "passphrase",
            "Authorization",
            "headers",
            "body_base64",
            "raw_body_base64",
            "clock_samples_data",
        }

        def inspect(v):
            if isinstance(v, dict):
                self.assertTrue(set(v).isdisjoint(forbidden))
                for child in v.values():
                    inspect(child)
            elif isinstance(v, list):
                for child in v:
                    inspect(child)

        inspect(packet)


class ProgressHTTPTests(unittest.TestCase):
    def setUp(self):
        from research.bot.server import handler

        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name) / "store"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store))
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.cleanup)
        self.opener = build_opener(ProxyHandler({}))
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def cleanup(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.tmp.cleanup()

    def get(self, path, headers=None):
        return self.opener.open(Request(self.base + path, headers=headers or {}), timeout=20)

    def test_both_public_views_are_readonly_and_do_not_repeat_runtime_checks(self):
        with (
            patch.object(
                target_preflight, "collect", side_effect=AssertionError("no account checks")
            ),
            patch.object(source_probe, "probe", side_effect=AssertionError("no network checks")),
            patch.object(qualification_soak, "run", side_effect=AssertionError("no capture")),
        ):
            with self.get("/latency-value") as response:
                r = json.load(response)
            self.assertAlmostEqual(r["primary"]["difference_signal_mid_bps"], 0.3275546331217143)
            with self.get("/operational-readiness") as response:
                r = json.load(response)
            self.assertEqual(r["rehearsal_status"], "QUALIFICATION_INCOMPLETE")
            for path, title in [
                ("/latency-value.html", b"Economic value of lower latency"),
                ("/operational-readiness.html", b"Operational readiness observations"),
            ]:
                with self.get(path) as response:
                    self.assertIn(title, response.read())
        self.assertEqual(list(self.store.iterdir()), [])

    def test_origin_guard_no_arbitrary_paths_and_sanitized_errors(self):
        for path in ("/latency-value", "/operational-readiness"):
            with self.assertRaises(HTTPError) as error:
                self.get(path, {"Origin": "https://example.com"})
            self.assertEqual(error.exception.code, 403)
            error.exception.close()
            with self.assertRaises(HTTPError) as error:
                self.get(path + "?path=/tmp")
            self.assertEqual(error.exception.code, 404)
            error.exception.close()
        with (
            patch.object(latency_value, "build", side_effect=ValueError("private value")),
            self.assertRaises(HTTPError) as error,
        ):
            self.get("/latency-value")
        self.assertEqual(error.exception.code, 400)
        self.assertNotIn(b"private value", error.exception.read())
        error.exception.close()
        with (
            patch.object(operational_readiness, "verify", side_effect=ValueError("account detail")),
            self.assertRaises(HTTPError) as error,
        ):
            self.get("/operational-readiness")
        self.assertEqual(error.exception.code, 400)
        self.assertNotIn(b"account detail", error.exception.read())
        error.exception.close()

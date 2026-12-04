"""Exact attribution, unchanged calendars, source binding and local API behavior."""

import csv
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from research.bot import core, forecast_diagnostics as diagnostics
from research.bot.server import handler
from tests.test_challenger_studies import bundle


class ForecastDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        c = bundle()["candidates"][0]
        self.meta = self.root / "metadata.json"
        self.data = self.root / "predictions.csv"
        core.save(self.meta, c["metadata"])
        self.rows = list(csv.DictReader(io.StringIO(c["csv"])))
        # A nonzero mean target makes raw second moments differ from covariance.
        for r in self.rows:
            r.update(target_bps="1", baseline_prediction_bps="2", candidate_prediction_bps="-1")

    def analyze(self):
        with self.data.open("w") as stream:
            w = csv.DictWriter(stream, fieldnames=core.FORECAST_FIELDS, lineterminator="\n")
            w.writeheader()
            w.writerows(self.rows)
        return diagnostics.analyze(self.data, self.meta)

    def test_raw_moment_identity_and_mae_are_distinct(self):
        r = self.analyze()
        b, c, z = (r["models"][name] for name in ("baseline", "candidate", "zero"))
        self.assertEqual(b["forecast_squared_size_bps_squared"], 4)
        self.assertEqual(b["twice_forecast_target_cross_moment_bps_squared"], 4)
        self.assertEqual(b["mse_bps_squared"], 1)
        self.assertEqual(b["mae_equal_to_zero_points"], 200)
        self.assertEqual(c["mse_bps_squared"], 4)
        self.assertEqual(c["mse_excess_vs_zero_bps_squared"], 3)
        self.assertEqual(c["directional_hit_rate"], 0)
        self.assertEqual(c["mae_bps"], 2)
        self.assertIsNone(z["directional_hit_rate"])
        for m in r["models"].values():
            self.assertEqual(m["identity_residual_bps_squared"], 0)
        for key in (
            "statistical_inference_performed",
            "models_fitted",
            "deployment_authorized",
            "formal_conclusion_authorized",
        ):
            self.assertFalse(r[key])
        self.assertEqual(r["new_observations"], 0)

    def test_ties_are_not_directional_successes_and_exclusions_are_not_zero(self):
        self.rows[0].update(target_bps="0", candidate_prediction_bps="0")
        self.rows[1].update(eligible="0", exclusion_reason="missing_quote")
        self.rows[1].update({k: "" for k in core.FORECAST_FIELDS[4:]})
        r = self.analyze()
        c = r["models"]["candidate"]
        self.assertEqual(r["eligible_opportunities"], 199)
        self.assertEqual(r["exclusions"], {"missing_quote": 1})
        self.assertEqual(c["directional_comparable_points"], 198)
        self.assertEqual(c["zero_prediction_points"], 1)
        self.assertEqual(c["zero_target_points"], 1)
        self.assertEqual(c["mae_equal_to_zero_points"], 1)

    def test_all_excluded_is_unavailable_and_never_zero_error(self):
        for r in self.rows:
            r.update(eligible="0", exclusion_reason="unavailable")
            r.update({k: "" for k in core.FORECAST_FIELDS[4:]})
        r = self.analyze()
        self.assertEqual(r["status"], "NO_ELIGIBLE_DATA")
        self.assertEqual(r["models"], {})
        diagnostics.write(r, self.root / "out")
        self.assertIn("metrics remain unavailable", (self.root / "out/report.md").read_text())

    def test_original_data_quality_and_causality_gates_still_apply(self):
        original = dict(self.rows[0])
        for key, value in (
            ("feature_cutoff_ms", "1000001"),
            ("target_bps", "NaN"),
            ("decision_time_ms", "1000001"),
            ("eligible", "yes"),
        ):
            with self.subTest(key=key):
                self.rows[0] = dict(original, **{key: value})
                with self.assertRaises((core.StudyError, ValueError)):
                    self.analyze()
        self.rows[0] = original
        self.rows[1]["opportunity_id"] = original["opportunity_id"]
        with self.assertRaises(core.StudyError):
            self.analyze()

    def test_publication_recomputes_original_losses_and_retains_both_dates(self):
        r = diagnostics.published()
        self.assertEqual([s["day"] for s in r["sessions"]], ["2026-12-02", "2026-12-03"])
        for s in r["sessions"]:
            self.assertEqual(s["eligible_opportunities"], 130)
            self.assertEqual(s["original_conclusion"], "OBSERVED_BENCHMARK_FAILURE")
            self.assertGreater(s["models"]["candidate"]["mse_excess_vs_zero_bps_squared"], 0)
        self.assertFalse(r["deployment_authorized"])

    def test_reindexed_tampering_cannot_replace_archived_inputs_or_computed_result(self):
        for name in ("2026-12-03.csv", "result.json"):
            with self.subTest(name=name):
                folder = self.root / name.replace(".", "-")
                shutil.copytree(diagnostics.PUBLICATION, folder)
                target = folder / name
                if name.endswith("csv"):
                    target.write_text(
                        target.read_text().replace("0.7415303332251935", "0.7415303332251936", 1)
                    )
                else:
                    r = core.strict_json(target.read_bytes())
                    r["sessions"][1]["models"]["candidate"]["mse_excess_vs_zero_bps_squared"] = -10
                    target.write_bytes(core.encoded(r))
                (folder / "checksums.json").write_bytes(
                    core.encoded(
                        {
                            p.name: core.sha(p)
                            for p in folder.iterdir()
                            if p.name != "checksums.json"
                        }
                    )
                )
                with (
                    patch.object(diagnostics, "PUBLICATION", folder),
                    self.assertRaises(ValueError),
                ):
                    diagnostics.published()

    def test_local_endpoint_verifies_sources_and_refuses_foreign_origins(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.root / "store"))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/forecast-diagnostics"
            with urlopen(url, timeout=10) as response:
                self.assertEqual(json.load(response)["status"], "VERIFIED_DESCRIPTIVE_ATTRIBUTION")
            with patch(
                "research.bot.campaign_diagnostics.published", side_effect=ValueError("changed")
            ):
                with self.assertRaises(HTTPError) as error:
                    urlopen(url, timeout=10)
                self.assertEqual(error.exception.code, 400)
            with self.assertRaises(HTTPError) as error:
                urlopen(Request(url, headers={"Origin": "https://example.com"}), timeout=10)
            self.assertEqual(error.exception.code, 403)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

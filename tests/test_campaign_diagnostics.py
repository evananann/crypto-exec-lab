"""Primary-loss identities, original source binding and honest next-study gates."""

import csv
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from research.bot import campaign_diagnostics as diagnosis, core, forecast_diagnostics, next_study


class CampaignDiagnosisTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_primary_partition_retains_zero_ties_wrong_sign_and_overshoot(self):
        pairs = [(0, 2), (1, 0), (-1, 1), (3, 1), (1, 2), (2, 1), (0, 0)]
        result = diagnosis.primary_attribution(pairs)
        self.assertEqual(result["points"], 7)
        parts = result["categories"]
        self.assertEqual([v["points"] for v in parts.values()], [2, 1, 1, 1, 2])
        self.assertAlmostEqual(
            parts["same_direction_other"]["contribution_bps_per_opportunity"], -1 / 7
        )
        self.assertAlmostEqual(result["mae_excess_vs_zero_bps"], 2 / 7)
        self.assertEqual(sum(v["points"] for v in parts.values()), len(pairs))

    def test_empty_and_nonfinite_values_cannot_invent_zero_error(self):
        self.assertIsNone(diagnosis.primary_attribution([])["mae_excess_vs_zero_bps"])
        for pair in [(float("nan"), 1), (1, float("inf"))]:
            with self.assertRaises(ValueError):
                diagnosis.primary_attribution([pair])

    def test_three_dates_reproduce_without_refitting_or_new_inference(self):
        with (
            patch("research.autolab.native_forecast.fit", side_effect=AssertionError("refit")),
            patch("research.bot.uncertainty.evaluate", side_effect=AssertionError("resample")),
        ):
            result = diagnosis.published()
        self.assertEqual([s["day"] for s in result["sessions"]], list(diagnosis.SOURCES))
        for s in result["sessions"]:
            self.assertEqual(s["original_conclusion"], "OBSERVED_BENCHMARK_FAILURE")
            self.assertEqual(s["eligible_opportunities"], 130)
            for model, values in s["models"].items():
                excess = values["primary_mae_attribution"]["mae_excess_vs_zero_bps"]
                self.assertAlmostEqual(excess, values["mae_bps"] - s["models"]["zero"]["mae_bps"])
        last = result["sessions"][-1]["models"]["candidate"]
        self.assertEqual(
            last["primary_mae_attribution"]["categories"]["opposite_direction"]["points"], 68
        )
        self.assertEqual(
            last["primary_mae_attribution"]["categories"]["same_direction_overshoot"]["points"], 38
        )
        self.assertEqual(last["mae_worse_than_zero_points"], 107)
        self.assertFalse(result["models_fitted"])
        self.assertEqual(result["new_observations"], 0)
        self.assertFalse(result["deployment_authorized"])
        self.assertEqual(len(forecast_diagnostics.published()["sessions"]), 2)

    def test_reindexed_ledger_or_fabricated_attribution_is_still_rejected(self):
        for name in ("2026-12-04.csv", "result.json"):
            folder = self.root / name.replace(".", "-")
            shutil.copytree(diagnosis.PUBLICATION, folder)
            target = folder / name
            if name.endswith("csv"):
                rows = list(csv.DictReader(io.StringIO(target.read_text())))
                rows[0]["candidate_prediction_bps"] = "99"
                with target.open("w") as stream:
                    writer = csv.DictWriter(
                        stream, fieldnames=core.FORECAST_FIELDS, lineterminator="\n"
                    )
                    writer.writeheader()
                    writer.writerows(rows)
            else:
                value = json.loads(target.read_text())
                value["sessions"][-1]["models"]["candidate"]["primary_mae_attribution"][
                    "mae_excess_vs_zero_bps"
                ] = -10
                target.write_bytes(core.encoded(value))
            (folder / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in folder.iterdir() if p.name != "checksums.json"}
                )
            )
            with patch.object(diagnosis, "PUBLICATION", folder), self.assertRaises(ValueError):
                diagnosis.published()

    def test_next_study_is_an_evidence_gap_assessment_without_execution(self):
        result = next_study.assess()
        self.assertEqual(
            result,
            json.loads(
                (core.ROOT / "reports/quote_defense_readiness_20261204/result.json").read_text()
            ),
        )
        self.assertEqual(result["protocol_status"], "DRAFT_NOT_REGISTERED")
        self.assertEqual(result["status"], "EVIDENCE_GAPS_REMAIN")
        self.assertEqual(result["reviewed_spot_orders"], 6)
        self.assertEqual(result["reviewed_forecast_sessions"], 3)
        self.assertEqual(result["target_post_only_orders_in_reviewed_bundle"], 0)
        self.assertEqual(len(result["requirements"]), 8)
        self.assertTrue(
            all(
                r["status"] == "NOT_ESTABLISHED_BY_REVIEWED_SOURCES" for r in result["requirements"]
            )
        )
        self.assertEqual(result["orders_submitted"], 0)
        self.assertFalse(result["fresh_account_authentication_checked"])
        self.assertFalse(result["collection_authorized"])
        self.assertFalse(result["deployment_authorized"])
        out = self.root / "gate"
        next_study.write(result, out)
        for name, digest in json.loads((out / "checksums.json").read_text()).items():
            self.assertEqual(core.sha(out / name), digest)
        with self.assertRaises(FileExistsError):
            next_study.write(result, out)

    def test_next_study_stops_on_changed_sources_or_an_armed_design(self):
        with patch.object(next_study.execution, "published", side_effect=ValueError("tamper")):
            with self.assertRaises(ValueError):
                next_study.assess()
        design = json.loads(next_study.DESIGN.read_text())
        design["orders_authorized"] = True
        path = self.root / "armed.json"
        path.write_bytes(core.encoded(design))
        with patch.object(next_study, "DESIGN", path), self.assertRaises(ValueError):
            next_study.assess()


if __name__ == "__main__":
    unittest.main()

"""V1 closure must preserve the scientific result and fail before unaudited output."""

import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research import v1_closeout as closeout


class CloseoutTests(unittest.TestCase):
    def test_demo_reproduces_verified_case_without_model_fitting(self):
        from research.autolab import native_forecast

        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "demo"
            with patch.object(native_forecast, "fit", side_effect=AssertionError("no new fitting")):
                value = closeout.reproduce(output)
            self.assertEqual(value["project_lifecycle"], "V1_CLOSED_WITH_LIMITATIONS")
            self.assertEqual(
                value["scientific_conclusion"], "inconclusive_missing_coverage_or_precision"
            )
            self.assertEqual(value["frozen_source_bindings"], 184)
            self.assertFalse(value["deployment_authorized"])
            self.assertEqual(value["forecasts"]["blocked_date"]["eligible_points"], None)
            self.assertLess(value["round_trip"]["after_fee_bps"], 0)
            self.assertGreater(value["round_trip"]["before_fee_bps"], 0)
            self.assertEqual(value["round_trip"]["denominator"], "entry-price notional")
            self.assertTrue(closeout.verify_package(output)["presentation_verified"])
            self.assertIn("DO NOT DEPLOY", (output / "README.md").read_text())
            from html.parser import HTMLParser

            class LocalLinks(HTMLParser):
                def handle_starttag(self, tag, attrs):
                    for key, target in attrs:
                        if key in ("href", "src") and not target.startswith(("https://", "#")):
                            if not (output / target).is_file():
                                raise AssertionError("unresolved standalone link: " + target)

            LocalLinks().feed((output / "index.html").read_text())
            with self.assertRaises(FileExistsError):
                closeout.reproduce(output)

    def test_rehashed_false_scientific_promotion_is_rejected(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "packet"
            shutil.copytree(closeout.PACKAGE, output)
            path = output / "v1-decision.json"
            value = json.loads(path.read_text())
            value["scientific_conclusion"] = "SUPPORTED_POSITIVE_EXECUTION_VALUE"
            path.write_text(json.dumps(value))
            inventory = json.loads((output / "checksums.json").read_text())
            inventory[path.name] = closeout.sha(path)
            (output / "checksums.json").write_text(json.dumps(inventory))
            with self.assertRaisesRegex(ValueError, "disposition or source"):
                closeout.verify_package(output)

    def test_extra_files_cannot_be_published_as_closeout_evidence(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "packet"
            shutil.copytree(closeout.PACKAGE, output)
            (output / "unreviewed.txt").write_text("extra artifact")
            with self.assertRaisesRegex(ValueError, "membership"):
                closeout.verify_package(output)

    def test_failed_audit_does_not_emit_a_plausible_final_report(self):
        from research.autolab import controller

        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "demo"
            with patch.object(
                controller, "frozen_integrity", side_effect=ValueError("invalid scientific source")
            ):
                with self.assertRaisesRegex(ValueError, "invalid scientific source"):
                    closeout.reproduce(output)
            self.assertFalse(output.exists())

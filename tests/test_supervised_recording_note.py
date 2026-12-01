"""Absolute-control interpretation and safe archive replay mechanics."""

from pathlib import Path
import tempfile
import unittest
import zipfile

from research.bot import core, market, recording_note
from tests.test_capture_qualification import fixture


class SupervisedNoteTests(unittest.TestCase):
    def test_published_relative_gain_does_not_override_absolute_control(self):
        report = recording_note.verify_note()
        self.assertEqual(report["decision"], "DO_NOT_DEPLOY")
        self.assertEqual(
            report["decision_reason"], "CANDIDATE_FAILS_OBSERVED_ZERO_FORECAST_CONTROL"
        )
        metrics = report["metrics"]
        self.assertLess(metrics["candidate"]["mae_bps"], metrics["baseline"]["mae_bps"])
        self.assertLess(metrics["zero"]["mae_bps"], metrics["candidate"]["mae_bps"])
        self.assertLess(metrics["zero"]["mse_bps_squared"], metrics["candidate"]["mse_bps_squared"])
        self.assertEqual(report["eligible_opportunities"], 130)
        self.assertEqual(report["capture_attempts"], 1)
        self.assertFalse(report["formal_conclusion_authorized"])
        self.assertFalse(report["execution_value_computed"])

    def test_wrong_source_archive_fails_before_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "bad.zip"
            archive.write_bytes(b"wrong bytes")
            with self.assertRaises(core.StudyError):
                recording_note.reproduce(archive, root / "out")
            self.assertFalse((root / "out").exists())

    def test_archive_traversal_fails_even_with_matching_container_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "bad.zip"
            report = root / "report"
            report.mkdir()
            inventory = {"../escape": "unused"}
            with zipfile.ZipFile(archive, "w") as saved:
                saved.writestr("../escape", "bad")
                saved.writestr("INVENTORY.json", core.encoded(inventory))
            core.save(report / "decision.json", dict(archive=dict(sha256=core.sha(archive))))
            core.save(report / "source-inventory.json", dict(files=inventory))
            with self.assertRaises(core.StudyError):
                recording_note.reproduce(archive, root / "out", report)
            self.assertFalse((root / "out").exists())
            self.assertFalse((root / "escape").exists())

    def test_original_format_synthetic_archive_replays_from_new_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            source.mkdir()
            fixture(source, seconds=800)
            recipe = core.strict_json(
                (
                    Path(recording_note.__file__).with_name("examples") / "recording-recipe.json"
                ).read_bytes()
            )
            recipe["evidence_kind"] = "synthetic"
            core.save(source / "recipe.json", recipe)
            core.save(
                source / "capture-plan.json",
                dict(source_sha256={p: core.sha(core.ROOT / p) for p in market.METHODS}),
            )
            archive = root / "synthetic.zip"
            inventory = {}
            with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as saved:
                for path in sorted(source.rglob("*")):
                    if path.is_file():
                        name = "source/" + path.relative_to(source).as_posix()
                        saved.write(path, name)
                        inventory[name] = core.sha(path)
                saved.writestr("INVENTORY.json", core.encoded(inventory))
            report = root / "report"
            report.mkdir()
            zero = dict(mae_bps=0.0, mse_bps_squared=0.0)
            core.save(
                report / "decision.json",
                dict(
                    archive=dict(sha256=core.sha(archive)),
                    metrics={n: zero for n in ("baseline", "candidate", "zero")},
                    uncertainty=dict(ci_95=None),
                    decision="DO_NOT_DEPLOY",
                ),
            )
            core.save(report / "source-inventory.json", dict(files=inventory))
            result = recording_note.reproduce(archive, root / "restored", report)
            self.assertEqual(result["status"], "REPRODUCED_EXPLORATORY_PILOT")
            self.assertEqual(result["new_observations"], 0)
            self.assertFalse(result["deployment_authorized"])
            self.assertEqual(
                core.strict_json((root / "restored/study/result.json").read_bytes())[
                    "eligible_opportunities"
                ],
                130,
            )

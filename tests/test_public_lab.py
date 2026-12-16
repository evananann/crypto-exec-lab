"""Public deployment stays bounded to verified, allowlisted retained evidence."""

from contextlib import redirect_stdout
from copy import deepcopy
from html.parser import HTMLParser
import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, case_bootstrap_diagnostic
from research import public_lab as lab


def fixture():
    return (
        core.strict_json((lab.current_decision.PUBLICATION / "result.json").read_bytes()),
        core.strict_json((lab.library.PUBLICATION / "answers.json").read_bytes()),
        {
            str((folder / "checksums.json").relative_to(core.ROOT)): core.sha(
                folder / "checksums.json"
            )
            for folder in (lab.current_decision.PUBLICATION, lab.library.PUBLICATION)
        },
    )


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        self.links.extend(value for name, value in attrs if name in ("src", "href"))


class PublicLabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.site = Path(cls.directory.name) / "site"
        cls.inputs = fixture()
        with patch.object(lab, "verified_inputs", return_value=deepcopy(cls.inputs)):
            lab.build(cls.site)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def test_actual_parent_verification_or_explicit_dependency_block(self):
        recorded = core.strict_json(
            (case_bootstrap_diagnostic.PUBLICATION / "result.json").read_bytes()
        )
        if recorded["numpy_version"] != case_bootstrap_diagnostic.np.__version__:
            with self.assertRaises(ValueError):
                lab.verified_inputs()
        else:
            self.assertEqual(lab.verified_inputs(), self.inputs)

    def test_all_eight_answers_and_current_memo_are_exact_source_derivatives(self):
        r = core.strict_json((self.site / "site.json").read_bytes())
        self.assertEqual([q["id"] for q in r["questions"]], list(lab.library.IDS))
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        self.assertFalse(r["new_study_created"])
        self.assertFalse(r["new_observations"])
        book = self.inputs[1]
        for q, answer in zip(r["questions"], book["answers"], strict=True):
            raw = (self.site / q["path"]).read_bytes()
            self.assertEqual(lab.digest(raw), q["sha256"])
            bundle = core.strict_json(raw)
            self.assertEqual(bundle["answers"], [answer])
            self.assertEqual(bundle["selection"], answer["question_id"])
            self.assertFalse(answer["formal_conclusion_authorized"])
        for name in lab.current_decision.FILES | {"checksums.json"}:
            self.assertEqual(
                (self.site / "current" / name).read_bytes(),
                (lab.current_decision.PUBLICATION / name).read_bytes(),
            )

    def test_legacy_snapshot_and_existing_nonhome_urls_remain_available(self):
        inventory = core.strict_json((self.site / "v1/site-checksums.json").read_bytes())
        for name, sha in inventory.items():
            self.assertEqual(lab.digest((self.site / "v1" / name).read_bytes()), sha)
            if name != "index.html":
                self.assertEqual(
                    (self.site / name).read_bytes(), (self.site / "v1" / name).read_bytes()
                )
        self.assertIn("V1 is closed with limitations.", (self.site / "v1/index.html").read_text())
        self.assertIn("Economic questions.", (self.site / "index.html").read_text())

    def test_links_and_complete_recursive_inventory_do_not_ship_private_files(self):
        actual = lab.files(self.site)
        manifest = core.strict_json(actual["site-checksums.json"])
        self.assertEqual(
            manifest,
            {
                name: lab.digest(raw)
                for name, raw in actual.items()
                if name != "site-checksums.json"
            },
        )
        self.assertFalse(any("private" in name or "credentials" in name for name in actual))
        for name in [
            "index.html",
            "current/report.html",
            *["questions/" + q + ".html" for q in lab.library.IDS],
        ]:
            parser = Links()
            parser.feed((self.site / name).read_text())
            for link in parser.links:
                if not link.startswith(("https://", "#")):
                    self.assertTrue(
                        (self.site / name).parent.joinpath(link).is_file(), (name, link)
                    )

    def test_reproduction_and_reindexed_tampering_fail_closed(self):
        with patch.object(lab, "verified_inputs", return_value=deepcopy(self.inputs)):
            self.assertEqual(lab.verify(self.site)["kind"], "STATIC_RETAINED_RESEARCH_WORKFLOW_V1")
            with tempfile.TemporaryDirectory() as temp:
                out = Path(temp) / "modified"
                shutil.copytree(self.site, out)
                (out / "questions/forecast_value.json").write_text('{"decision":"DEPLOY"}')
                (out / "site-checksums.json").write_bytes(
                    core.encoded(
                        {
                            name: lab.digest(raw)
                            for name, raw in lab.files(out).items()
                            if name != "site-checksums.json"
                        }
                    )
                )
                with self.assertRaises(ValueError):
                    lab.verify(out)

    def test_unknown_members_and_symlinks_are_not_accepted(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "modified"
            shutil.copytree(self.site, out)
            (out / "not-declared.txt").write_text("Unexpected")
            with self.assertRaises(ValueError):
                lab.verify(out)
            (out / "not-declared.txt").unlink()
            (out / "external").symlink_to(self.site, target_is_directory=True)
            with self.assertRaises(ValueError):
                lab.verify(out)

    def test_existing_destination_is_not_overwritten(self):
        before = lab.files(self.site)
        with self.assertRaises(ValueError):
            lab.build(self.site)
        self.assertEqual(lab.files(self.site), before)

    def test_source_failure_leaves_no_published_output_and_sanitizes_error(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "blocked"
            captured = io.StringIO()
            with (
                patch.object(lab, "verified_inputs", side_effect=ValueError("PRIVATE_SOURCE_PATH")),
                redirect_stdout(captured),
            ):
                self.assertEqual(lab.main(["build", "--output", str(out)]), 2)
            self.assertFalse(out.exists())
            self.assertEqual(list(Path(temp).iterdir()), [])
            self.assertNotIn("PRIVATE_SOURCE_PATH", captured.getvalue())

    def test_actual_browser_script_handles_all_questions_corruption_and_races(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("Node is needed only for the browser-script fixture")
        result = subprocess.run(
            [node, str(Path(__file__).with_name("public_lab_browser.cjs")), str(self.site)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("All eight scoped answers", result.stdout)


if __name__ == "__main__":
    unittest.main()

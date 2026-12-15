"""Reuse checks retain failed attempts and never turn aliases into replications."""

from contextlib import redirect_stdout
import csv
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, model_case as case, model_case_history as history
from tests import test_model_case as case_tests


def rewrite(raw, transform):
    rows = history.parse(raw)
    fields = list(rows[0])
    rows = transform(rows)
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


class ModelHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "cases"

    def complete(
        self,
        n=1,
        rename=False,
        missing=False,
        reformat=False,
        shift_target=False,
        crop=False,
        supplied=False,
        all_missing=False,
    ):
        e = case.example("training")
        if supplied:
            for name in ("training_request", "trial_request"):
                e[name].update(evidence_kind="user_supplied", clock="declared_writer_time_ms")
        folder = self.root / f"{n:032x}"
        training = e["training_csv"].encode()
        if shift_target:
            training = rewrite(
                training,
                lambda rows: [
                    {**r, "target_bps": str(core.decimal(r["target_bps"]) + 1)} for r in rows
                ],
            )
        features = case.example("features")["csv"].encode()
        labels = (
            (case.models.trial.EXAMPLE / "labels-missing.csv").read_bytes()
            if missing
            else case.example("measurements")["csv"].encode()
        )
        if all_missing:
            labels = rewrite(
                labels,
                lambda rows: [
                    {
                        **r,
                        "label_status": "MISSING",
                        "missing_reason": "synthetic_gap",
                        **{k: "" for k in case.models.trial.LABELS[4:]},
                    }
                    for r in rows
                ],
            )
        if rename:

            def names(rows):
                return [{**r, "opportunity_id": "renamed-" + r["opportunity_id"]} for r in rows]

            features, labels = rewrite(features, names), rewrite(labels, names)
        if reformat:

            def numbers(rows):
                return [
                    {
                        k: str(core.decimal(v)) + "0"
                        if k in case.models.trial.LABELS[5:] and v and "." in v
                        else v
                        for k, v in r.items()
                    }
                    for r in rows
                ]

            labels = rewrite(labels, numbers)
        if crop:
            labels = rewrite(labels, lambda rows: rows[:-1])
            features = rewrite(features, lambda rows: rows[:-1])
            e["trial_request"]["calendar"]["end_ms"] -= e["trial_request"]["calendar"]["grid_ms"]
        a = case.prepare(
            folder,
            "Private context must not enter exports",
            core.encoded(e["training_request"]),
            core.encoded(e["trial_request"]),
            training,
        )
        b = case.decide(folder, a["trained_stage_id"], features)
        case.score(folder, b["decision_stage_id"], labels)
        return folder

    def test_absent_store_is_not_created(self):
        r = history.inspect(self.root)
        self.assertEqual(r["status"], "NO_CASES")
        self.assertIsNone(r["independent_replications"])
        self.assertFalse(r["all_selected_cases_verified"])
        self.assertFalse(self.root.exists())

    def test_unfinished_bodies_are_not_opened(self):
        folder = self.root / ("a" * 32)
        folder.mkdir(parents=True)
        (folder / "training.csv").write_text("malformed private input")
        with (
            patch.object(case, "body", side_effect=AssertionError("do not open")),
            patch.object(case, "verify", side_effect=AssertionError("do not verify")),
        ):
            r = history.inspect(self.root)
        self.assertEqual(r["status"], "PARTIAL_HISTORY")
        self.assertEqual(r["cases"][0]["state"], "UNFINISHED_OR_INCOMPLETE")
        self.assertFalse(r["cases"][0]["fingerprinted"])

    def test_corrupt_completed_case_retains_attempt_without_fingerprints(self):
        folder = self.complete()
        (folder / "completed.json").write_text("private corrupt content")
        r = history.inspect(self.root)
        self.assertEqual(r["cases"][0]["state"], "UNVERIFIABLE_COMPLETED_ATTEMPT")
        self.assertEqual(r["verified_completed_cases"], 0)
        self.assertNotIn("private corrupt content", json.dumps(r))

    def test_incomplete_summary_cannot_admit_partial_material(self):
        folder = self.complete()
        summary = case.verify(folder)
        del summary["analysis"]
        with patch.object(case, "verify", return_value=summary):
            r = history.inspect(self.root)
        self.assertEqual(r["verified_completed_cases"], 0)
        self.assertEqual(r["exact_reuse_groups"], [])

    def test_renamed_and_reformatted_cases_reuse_measurements(self):
        self.complete()
        self.complete(2, rename=True, reformat=True)
        r = history.inspect(self.root)
        groups = r["exact_reuse_groups"]
        self.assertEqual(
            {g["kind"] for g in groups}, {"measurement_fingerprint", "training_label_fingerprint"}
        )
        self.assertEqual(r["status"], "REUSE_WARNINGS")
        self.assertTrue(all(g["distinct_prediction_fingerprints"] == 1 for g in groups))
        self.assertIsNone(r["effective_sample_size"])
        self.assertFalse(r["untouched_evaluation_established"])

    def test_new_fit_does_not_create_new_evaluation_measurements(self):
        self.complete()
        self.complete(2, shift_target=True)
        r = history.inspect(self.root)
        self.assertEqual(len(r["exact_reuse_groups"]), 1)
        g = r["exact_reuse_groups"][0]
        self.assertEqual(g["kind"], "measurement_fingerprint")
        self.assertEqual(g["distinct_model_ids"], 2)
        self.assertEqual(g["distinct_prediction_fingerprints"], 2)

    def test_crop_retains_declared_coordinate_overlap(self):
        self.complete()
        self.complete(2, crop=True)
        p = history.inspect(self.root)["declared_coordinate_overlaps"][0]
        self.assertEqual(p["shared_calendar_points"], 7)
        self.assertEqual(p["matching_available_measurements"], 7)
        self.assertEqual(p["differing_available_measurements"], 0)

    def test_missing_measurements_remain_unavailable(self):
        self.complete()
        self.complete(2, missing=True)
        r = history.inspect(self.root)
        p = r["declared_coordinate_overlaps"][0]
        self.assertGreater(p["availability_disagreements"], 0)
        self.assertLess(p["jointly_available_points"], p["shared_calendar_points"])
        self.assertFalse(r["cases"][1]["complete_measurement_coverage"])

    def test_different_declared_clocks_do_not_get_merged(self):
        self.complete()
        self.complete(2, supplied=True)
        r = history.inspect(self.root)
        self.assertEqual(r["exact_reuse_groups"], [])
        self.assertEqual(r["declared_coordinate_overlaps"], [])
        self.assertIsNone(r["independent_replications"])
        self.assertFalse(r["global_selection_history_complete"])

    def test_numeric_normalization_is_exact(self):
        self.assertEqual(history.numeric("1.00"), history.numeric("1e0"))
        self.assertNotEqual(history.numeric("1"), history.numeric("1.0000000000000000000001"))
        self.assertIsNone(history.numeric(""))

    def test_all_missing_matches_report_zero_observed_points(self):
        self.complete(all_missing=True)
        self.complete(2, all_missing=True)
        r = history.inspect(self.root)
        self.assertEqual(r["exact_reuse_groups"][0]["available_measurement_points"], [0, 0])
        self.assertIn("available measurement points by case: [0, 0]", history.render(r)[0])
        self.assertIsNone(r["independent_replications"])

    def test_limit_blocks_without_truncation_or_deletion(self):
        for n in range(21):
            (self.root / f"{n:032x}").mkdir(parents=True)
        with self.assertRaises(core.StudyError) as cm:
            history.inspect(self.root)
        self.assertEqual(cm.exception.code, "MODEL_HISTORY_LIMIT")
        self.assertEqual(len(list(self.root.iterdir())), 21)

    def test_completed_source_mutation_during_snapshot_blocks(self):
        folder = self.complete()
        original = history.material

        def mutate(*args):
            r = original(*args)
            (folder / "training.csv").write_text("changed after verification")
            return r

        with patch.object(history, "material", side_effect=mutate):
            r = history.inspect(self.root)
        self.assertEqual(r["verified_completed_cases"], 0)
        self.assertEqual(r["status"], "PARTIAL_HISTORY")

    def test_export_relocates_and_requires_unchanged_original_store(self):
        self.complete()
        self.complete(2, rename=True)
        before = {
            p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()
        }
        out = self.base / "audit"
        r = history.write(self.root, out)
        self.assertEqual(history.verify(self.root, out), r)
        self.assertEqual(
            before,
            {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()},
        )
        contents = "\n".join(p.read_text() for p in out.iterdir())
        for private in (
            "Private context must not enter exports",
            str(self.root),
            "entry_bid",
            "target_bps",
        ):
            self.assertNotIn(private, contents)
        moved = self.base / "moved"
        shutil.move(self.root, moved)
        self.assertEqual(history.verify(moved, out), r)
        with self.assertRaises(core.StudyError):
            history.verify(self.root, out)

    def test_reindexed_export_tamper_and_changed_store_fail(self):
        self.complete()
        out = self.base / "audit"
        history.write(self.root, out)
        r = core.strict_json((out / "audit.json").read_bytes())
        r["independent_replications"] = 1
        (out / "audit.json").write_bytes(core.encoded(r))
        (out / "checksums.json").write_bytes(
            core.encoded({p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"})
        )
        with self.assertRaises(core.StudyError):
            history.verify(self.root, out)

    def test_export_must_be_fresh_private_and_outside_source_store(self):
        for out in (self.root / "audit", core.ROOT / "forbidden-history"):
            with self.assertRaises(core.StudyError):
                history.write(self.root, out)
        out = self.base / "audit"
        history.write(self.root, out)
        with self.assertRaises(core.StudyError):
            history.write(self.root, out)

    def test_cli_roundtrip_and_sanitized_failure(self):
        out = self.base / "audit"
        args = ["--cases", str(self.root), "--out", str(out)]
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(history.main(["audit", *args]), 0)
            self.assertEqual(history.main(["verify", *args]), 0)
            with patch.object(history, "inspect", side_effect=OSError("private secret")):
                self.assertEqual(history.main(["verify", *args]), 2)
        self.assertNotIn("private secret", log.getvalue())


class ModelHistoryHTTPTests(unittest.TestCase):
    setUp = case_tests.ModelCaseHTTPTests.setUp
    get = case_tests.ModelCaseHTTPTests.get
    post = case_tests.ModelCaseHTTPTests.post

    def test_history_get_is_read_only_and_has_no_post_action(self):
        r = self.get("/model-case-history.json")
        self.assertEqual(r["status"], "NO_CASES")
        self.assertEqual(list(self.store.iterdir()), [])
        self.post("/model-cases/prepare", case.example("training"))
        r = self.get("/model-case-history")
        self.assertEqual(r["cases"][0]["state"], "UNFINISHED_OR_INCOMPLETE")
        with self.opener.open(self.base + "/model-case-history.html", timeout=20) as response:
            self.assertIn(b"independent replications unknown", response.read())
        from urllib.error import HTTPError

        with self.assertRaises(HTTPError) as cm:
            self.post("/model-case-history", {})
        self.assertEqual(cm.exception.code, 404)
        cm.exception.close()

    def test_history_failure_does_not_expose_private_exception(self):
        from urllib.error import HTTPError

        with patch.object(history, "inspect", side_effect=OSError("sensitive path")):
            with self.assertRaises(HTTPError) as cm:
                self.get("/model-case-history")
            self.assertEqual(cm.exception.code, 409)
            self.assertNotIn(b"sensitive path", cm.exception.read())
            cm.exception.close()


if __name__ == "__main__":
    unittest.main()

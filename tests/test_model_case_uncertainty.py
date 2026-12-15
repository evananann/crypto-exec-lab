"""Premeasurement planning and bounded exploratory family intervals preserve original cases."""

from contextlib import redirect_stdout
import io
import csv
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from research.bot import core, model_case as case, model_case_uncertainty as u
from tests import test_model_case as case_tests


class PlannedCaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "case"
        self.plan = self.base / "plan"

    def decided(self, count=8):
        e = case.example("training")
        e["trial_request"]["calendar"]["end_ms"] = 1000000 + count * 10000

        def expand(kind):
            rows = list(csv.DictReader(io.StringIO(case.example(kind)["csv"])))
            out = io.StringIO()
            writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            for i in range(count):
                row = dict(rows[i % len(rows)])
                stamp = 1000000 + i * 10000
                shift = stamp - int(row["decision_time_ms"])
                row.update(opportunity_id=f"synthetic-{i}", decision_time_ms=str(stamp))
                for key in row:
                    if key.endswith("_ns") and row[key]:
                        row[key] = str(int(row[key]) + shift * 1000000)
                writer.writerow(row)
            return out.getvalue().encode()

        features = expand("features") if count != 8 else case.example("features")["csv"].encode()
        self.labels = (
            expand("measurements") if count != 8 else case.example("measurements")["csv"].encode()
        )
        a = case.prepare(
            self.root,
            "Private context must not escape",
            core.encoded(e["training_request"]),
            core.encoded(e["trial_request"]),
            e["training_csv"].encode(),
        )
        return case.decide(self.root, a["trained_stage_id"], features)

    def frozen(self, count=8):
        a = self.decided(count)
        return u.prepare(self.root, a["decision_stage_id"], u.DEFAULT, self.plan)

    def completed(self, missing=False, count=8):
        p = self.frozen(count)
        labels = (
            (case.models.trial.EXAMPLE / "labels-missing.csv").read_bytes()
            if missing
            else self.labels
        )
        case.score(self.root, p["payload"]["decision_stage_id"], labels)
        return p

    def test_plan_is_separate_and_reopens_before_and_after_completion(self):
        a = self.decided()
        before = case.snapshot(self.root)
        p = u.prepare(self.root, a["decision_stage_id"], u.DEFAULT, self.plan)
        self.assertEqual(case.snapshot(self.root), before)
        self.assertEqual(set(x.name for x in self.plan.iterdir()), {"draft.json", "plan.json"})
        self.assertEqual(u.load_plan(self.root, self.plan), p)
        case.score(self.root, a["decision_stage_id"], case.example("measurements")["csv"].encode())
        self.assertEqual(u.load_plan(self.root, self.plan), p)
        self.assertFalse(p["payload"]["independent_registration"])

    def test_completed_case_cannot_receive_a_retrospective_plan(self):
        a = self.decided()
        case.score(self.root, a["decision_stage_id"], case.example("measurements")["csv"].encode())
        with self.assertRaises(core.StudyError):
            u.prepare(self.root, a["decision_stage_id"], u.DEFAULT, self.plan)
        self.assertFalse(self.plan.exists())

    def test_started_measurement_intake_blocks_plan_without_reading_it(self):
        a = self.decided()
        (self.root / "measurement-intake.csv").write_text("private partial input")
        with patch.object(case, "verify", side_effect=AssertionError("must block first")):
            with self.assertRaises(core.StudyError):
                u.prepare(self.root, a["decision_stage_id"], u.DEFAULT, self.plan)
        self.assertFalse(self.plan.exists())

    def test_wrong_decision_pin_precedes_numerical_case_verification(self):
        self.decided()
        with patch.object(case, "verify", side_effect=AssertionError("must not open case")):
            with self.assertRaises(core.StudyError):
                u.prepare(self.root, "0" * 64, u.DEFAULT, self.plan)

    def test_wrong_analysis_pin_precedes_numerical_case_verification(self):
        self.completed()
        with patch.object(case, "verify", side_effect=AssertionError("must not open case")):
            with self.assertRaises(core.StudyError):
                u.inspect(self.root, self.plan, "0" * 64)

    def test_plans_are_fresh_private_and_cannot_be_embedded_in_case(self):
        a = self.decided()
        for dest in (self.root / "plan", core.ROOT / "forbidden-plan"):
            with self.assertRaises(core.StudyError):
                u.prepare(self.root, a["decision_stage_id"], u.DEFAULT, dest)
        u.prepare(self.root, a["decision_stage_id"], u.DEFAULT, self.plan)
        with self.assertRaises(core.StudyError):
            u.prepare(self.root, a["decision_stage_id"], {**u.DEFAULT, "seed": 9}, self.plan)

    def test_interruption_preserves_draft_but_never_commits_plan(self):
        a = self.decided()
        save = core.save

        def interrupt(path, value):
            if Path(path) == self.plan / "plan.json":
                raise OSError("interrupted commit")
            return save(path, value)

        with patch.object(core, "save", side_effect=interrupt):
            with self.assertRaises(OSError):
                u.prepare(self.root, a["decision_stage_id"], u.DEFAULT, self.plan)
        self.assertTrue((self.plan / "draft.json").exists())
        with self.assertRaises(core.StudyError):
            u.load_plan(self.root, self.plan)

    def test_concurrent_source_change_before_commit_leaves_only_draft(self):
        a = self.decided()
        save = core.save

        def change(path, value):
            save(path, value)
            if Path(path) == self.plan / "draft.json":
                (self.root / "training.csv").write_text("changed")

        with patch.object(core, "save", side_effect=change):
            with self.assertRaises(core.StudyError):
                u.prepare(self.root, a["decision_stage_id"], u.DEFAULT, self.plan)
        self.assertFalse((self.plan / "plan.json").exists())

    def test_small_original_example_withholds_intervals(self):
        p = self.completed()
        before = case.snapshot(self.root)
        r = u.inspect(self.root, self.plan, p["plan_id"])
        self.assertEqual(r["analysis"]["status"], "NOT_RUN_TOO_FEW_BLOCKS")
        self.assertEqual(len(r["analysis"]["contrasts"]), 5)
        self.assertEqual(r["analysis"]["complete_clock_blocks"], 8)
        self.assertFalse(r["analysis"]["resampling_performed"])
        self.assertEqual(r["finding"], "SYNTHETIC_METHOD_CHECK_ONLY")
        self.assertEqual(case.snapshot(self.root), before)
        for key in (
            "formal_conclusion_authorized",
            "research_advancement_authorized",
            "deployment_authorized",
            "creation_time_authenticated",
        ):
            self.assertIs(r[key], False)

    def test_missing_family_blocks_resampling_and_preserves_unknown_pairs(self):
        p = self.completed(missing=True)
        r = u.inspect(self.root, self.plan, p["plan_id"])
        self.assertEqual(r["analysis"]["status"], "NOT_RUN_UNKNOWN_FAMILY")
        self.assertGreater(r["analysis"]["opportunities_with_any_unknown_contrast"], 0)
        self.assertTrue(any(c["mean_difference_bps"] is None for c in r["analysis"]["contrasts"]))
        self.assertTrue(all(c["interval"] is None for c in r["analysis"]["contrasts"]))

    def test_larger_synthetic_case_runs_without_promoting_degenerate_family(self):
        p = self.completed(count=24)
        r = u.inspect(self.root, self.plan, p["plan_id"])
        self.assertEqual(r["analysis"]["complete_clock_blocks"], 24)
        self.assertTrue(r["analysis"]["resampling_performed"])
        self.assertEqual(r["analysis"]["status"], "PARTIAL_DEGENERATE_FAMILY")
        self.assertIsNone(r["analysis"]["full_family_lower_bounds_clear_hurdle"])
        self.assertEqual(
            r["analysis"]["contrasts"][2]["interval"], r["analysis"]["contrasts"][4]["interval"]
        )
        self.assertFalse(r["formal_conclusion_authorized"])

    def test_settings_and_method_changes_do_not_rebind_original_plan(self):
        p = self.completed()
        raw = core.strict_json((self.plan / "draft.json").read_bytes())
        raw["settings"]["seed"] += 1
        (self.plan / "draft.json").write_bytes(core.encoded(raw))
        (self.plan / "plan.json").write_bytes(
            core.encoded(
                dict(plan_id=case.digest(raw), payload_sha256=core.sha(self.plan / "draft.json"))
            )
        )
        with self.assertRaises(core.StudyError):
            u.inspect(self.root, self.plan, p["plan_id"])

    def test_report_export_relocates_and_reindexed_tampering_fails(self):
        p = self.completed()
        out = self.base / "report"
        r = u.write(self.root, self.plan, p["plan_id"], out)
        self.assertEqual(u.verify(self.root, self.plan, p["plan_id"], out), r)
        for path in out.iterdir():
            self.assertNotIn("Private context must not escape", path.read_text())
            self.assertNotIn(str(self.root), path.read_text())
        moved = self.base / "moved"
        shutil.move(self.root, moved)
        self.assertEqual(u.verify(moved, self.plan, p["plan_id"], out), r)
        r["formal_conclusion_authorized"] = True
        (out / "uncertainty.json").write_bytes(core.encoded(r))
        (out / "checksums.json").write_bytes(
            core.encoded({f.name: core.sha(f) for f in out.iterdir() if f.name != "checksums.json"})
        )
        with self.assertRaises(core.StudyError):
            u.verify(moved, self.plan, p["plan_id"], out)

    def test_cli_and_sanitized_failure(self):
        a = self.decided()
        config = self.base / "settings.json"
        config.write_bytes(core.encoded(u.DEFAULT))
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(
                u.main(
                    [
                        "prepare",
                        "--case",
                        str(self.root),
                        "--plan",
                        str(self.plan),
                        "--expected-stage",
                        a["decision_stage_id"],
                        "--settings",
                        str(config),
                    ]
                ),
                0,
            )
        p = u.load_plan(self.root, self.plan)
        case.score(self.root, a["decision_stage_id"], case.example("measurements")["csv"].encode())
        args = [
            "--case",
            str(self.root),
            "--plan",
            str(self.plan),
            "--expected-plan",
            p["plan_id"],
            "--out",
            str(self.base / "report"),
        ]
        with redirect_stdout(log):
            self.assertEqual(u.main(["audit", *args]), 0)
            self.assertEqual(u.main(["verify", *args]), 0)
            with patch.object(u, "inspect", side_effect=OSError("private details")):
                self.assertEqual(u.main(["verify", *args]), 2)
        self.assertNotIn("private details", log.getvalue())


class ResamplingTests(unittest.TestCase):
    def run_matrix(self, matrix, config=None):
        return u.resample(
            matrix,
            config or {**u.DEFAULT, "replications": 1000},
            dict(start_ms=0, end_ms=len(matrix) * 10000, grid_ms=10000),
        )

    def test_shared_draws_preserve_pair_scaling_and_seed(self):
        matrix = [
            [i + 1.0, 2 * (i + 1.0), -(i + 1.0), (i + 1.0) ** 2, 0.3 * (i + 1.0)] for i in range(20)
        ]
        r = self.run_matrix(matrix)
        self.assertEqual(r, self.run_matrix(matrix))
        self.assertEqual(r["status"], "EXPLORATORY_FAMILY_INTERVALS")
        self.assertTrue(r["resampling_performed"])
        self.assertEqual(r["marginal_interval_level"], 0.99)
        a, b = r["contrasts"][:2]
        for x, y in zip(a["interval"], b["interval"], strict=True):
            self.assertAlmostEqual(y, 2 * x)
        self.assertAlmostEqual(b["bootstrap_se"], 2 * a["bootstrap_se"])
        self.assertFalse(r["full_family_lower_bounds_clear_hurdle"])

    def test_constant_blocks_do_not_receive_zero_width_intervals(self):
        r = self.run_matrix([[1.0, 1.0, 1.0, 1.0, 1.0] for _ in range(20)])
        self.assertEqual(r["status"], "NOT_RUN_DEGENERATE_FAMILY")
        self.assertFalse(r["resampling_performed"])
        self.assertTrue(all(c["interval"] is None for c in r["contrasts"]))
        r = self.run_matrix([[float(i), 0.0, float(i), float(i), float(i)] for i in range(20)])
        self.assertEqual(r["status"], "PARTIAL_DEGENERATE_FAMILY")
        self.assertIsNone(r["contrasts"][1]["interval"])
        self.assertIsNone(r["full_family_lower_bounds_clear_hurdle"])

    def test_rounded_or_degenerate_resampled_quantiles_are_withheld(self):
        import numpy as np

        with patch.object(u.np, "quantile", return_value=np.array([1.0, 1.0])):
            r = self.run_matrix([[float(i)] * 5 for i in range(20)])
        self.assertTrue(all(c["interval"] is None for c in r["contrasts"]))
        self.assertIsNone(r["full_family_lower_bounds_clear_hurdle"])

    def test_unknown_values_are_not_dropped(self):
        matrix = [[float(i)] * 5 for i in range(20)]
        matrix[2][0] = None
        r = self.run_matrix(matrix)
        self.assertFalse(r["resampling_performed"])
        self.assertEqual(r["calendar_opportunities"], 20)
        self.assertEqual(r["contrasts"][0]["unknown_pairs"], 1)
        self.assertIsNone(r["contrasts"][0]["mean_difference_bps"])
        self.assertTrue(all(c["interval"] is None for c in r["contrasts"]))

    def test_exact_clock_partition_and_draw_budget_are_required(self):
        request = dict(calendar=dict(start_ms=0, end_ms=200000, grid_ms=10000))
        for config in (
            {**u.DEFAULT, "block_ms": 5000},
            {**u.DEFAULT, "block_ms": 30000},
            {**u.DEFAULT, "seed": True},
            {**u.DEFAULT, "minimum_effect_bps": float("nan")},
            {**u.DEFAULT, "extra": 1},
        ):
            with self.assertRaises(core.StudyError):
                u.settings(config, request)
        with self.assertRaises(core.StudyError):
            u.settings(
                {**u.DEFAULT, "replications": 10000},
                dict(calendar=dict(start_ms=0, end_ms=10000000, grid_ms=10000)),
            )
        with self.assertRaises(core.StudyError):
            self.run_matrix([[float("nan")] * 5 for _ in range(20)])

    def test_blocking_uses_full_calendar_means_without_shrinking_blocks(self):
        matrix = [[float(i)] * 5 for i in range(40)]
        r = self.run_matrix(matrix, {**u.DEFAULT, "block_ms": 20000, "replications": 1000})
        self.assertEqual(r["complete_clock_blocks"], 20)
        self.assertEqual(r["block_points"], 2)
        self.assertEqual(r["contrasts"][0]["mean_difference_bps"], 19.5)
        self.assertEqual(self.run_matrix(matrix[:19])["status"], "NOT_RUN_TOO_FEW_BLOCKS")


class UncertaintyHTTPTests(unittest.TestCase):
    setUp = case_tests.ModelCaseHTTPTests.setUp
    get = case_tests.ModelCaseHTTPTests.get
    post = case_tests.ModelCaseHTTPTests.post

    def test_prepare_before_measurements_reopen_after_completion(self):
        a = self.post("/model-cases/prepare", case.example("training"))
        id = a["case_id"]
        b = self.post(
            "/model-cases/decide",
            dict(
                case_id=id,
                expected_stage=a["result"]["trained_stage_id"],
                csv=case.example("features")["csv"],
            ),
        )
        p = self.post(
            "/model-cases/uncertainty-plan",
            dict(case_id=id, expected_stage=b["result"]["decision_stage_id"], settings=u.DEFAULT),
        )
        self.post(
            "/model-cases/score",
            dict(
                case_id=id,
                expected_stage=b["result"]["decision_stage_id"],
                csv=case.example("measurements")["csv"],
            ),
        )
        self.assertEqual(self.get("/model-cases/" + id + "/uncertainty-plan.json"), p)
        url = "/model-cases/" + id + "/uncertainty/" + p["plan_id"]
        self.assertEqual(self.get(url + ".json")["analysis"]["status"], "NOT_RUN_TOO_FEW_BLOCKS")
        with self.opener.open(self.base + url + ".html", timeout=20) as response:
            self.assertIn(b"WITHHELD", response.read())
        with self.assertRaises(HTTPError) as cm:
            self.post(
                "/model-cases/uncertainty-plan",
                dict(
                    case_id=id, expected_stage=b["result"]["decision_stage_id"], settings=u.DEFAULT
                ),
            )
        self.assertEqual(cm.exception.code, 400)
        cm.exception.close()


if __name__ == "__main__":
    unittest.main()

"""A combined conclusion cannot promote selected, mismatched or incomplete evidence."""

from contextlib import redirect_stdout
import io
import shutil
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from research.bot import core, model_case as case, model_case_decision as decision
from tests import test_model_case as case_tests, test_model_case_uncertainty as planned_tests


class DecisionMemoTests(unittest.TestCase):
    setUp = planned_tests.PlannedCaseTests.setUp
    decided = planned_tests.PlannedCaseTests.decided
    frozen = planned_tests.PlannedCaseTests.frozen
    completed = planned_tests.PlannedCaseTests.completed

    def result(self, planned=False, missing=False):
        p = self.completed(missing=missing)
        pin = case.verify(self.root)["completion_stage_id"]
        r = decision.build(
            self.root, pin, self.plan if planned else None, p["plan_id"] if planned else None
        )
        return p, pin, r

    def test_unselected_existing_plan_is_not_claimed_absent_or_used(self):
        _, pin, r = self.result()
        self.assertTrue((self.plan / "plan.json").exists())
        self.assertEqual(r["uncertainty_selection"], "NOT_SUPPLIED")
        self.assertIsNone(r["exploratory_uncertainty"])
        self.assertIsNone(r["plan_id"])
        self.assertEqual(r["pins"]["completion_stage_id"], pin)
        self.assertEqual(r["conclusion"], "SYNTHETIC_METHOD_CHECK_ONLY")
        self.assertEqual(r["descriptive_finding"], "OBSERVED_BENCHMARK_NOT_CLEARED")
        self.assertEqual(len(r["contrasts"]), 5)
        self.assertEqual(len(r["policies"]), 5)

    def test_selected_plan_is_reconciled_to_original_case(self):
        p, _, r = self.result(planned=True)
        self.assertEqual(r["plan_id"], p["plan_id"])
        self.assertEqual(r["uncertainty_selection"], "EXPLICIT_ORIGINAL_PLAN_VERIFIED")
        self.assertEqual(r["exploratory_uncertainty"]["status"], "NOT_RUN_TOO_FEW_BLOCKS")
        self.assertTrue(
            all(c["interval"] is None for c in r["exploratory_uncertainty"]["contrasts"])
        )
        self.assertFalse(r["formal_conclusion_authorized"])
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")

    def test_supplied_case_retains_descriptive_benchmark_failure(self):
        original = case.example

        def supplied(kind):
            r = original(kind)
            if kind == "training":
                for name in ("training_request", "trial_request"):
                    r[name].update(evidence_kind="user_supplied", clock="declared_writer_time_ms")
            return r

        with patch.object(case, "example", side_effect=supplied):
            _, _, r = self.result(planned=True)
        self.assertEqual(r["conclusion"], "OBSERVED_BENCHMARK_NOT_CLEARED")
        self.assertEqual(r["research_action"], "DO_NOT_ADVANCE_THIS_CASE")
        self.assertFalse(r["source_authentication_established"])
        self.assertFalse(r["research_advancement_authorized"])

    def test_missing_contrasts_stay_unknown_in_both_views(self):
        _, _, r = self.result(planned=True, missing=True)
        self.assertEqual(r["descriptive_finding"], "INCOMPLETE_MEASUREMENTS")
        self.assertIsNone(r["economic_readout"]["all_original_contrast_means_positive"])
        self.assertEqual(r["exploratory_uncertainty"]["status"], "NOT_RUN_UNKNOWN_FAMILY")
        self.assertTrue(any(c["mean_difference_bps"] is None for c in r["contrasts"]))

    def test_original_fee_controls_conclusion_without_selecting_favorable_fee(self):
        _, _, r = self.result()
        e = r["economic_readout"]
        self.assertGreater(e["fixed_fee_scenarios"][0]["policy_means_bps"]["cross_cost_gate"], 0)
        self.assertLess(e["absolute_cross_mean_bps"], 0)
        self.assertEqual(e["original_fee_bps_per_fill"], 5)
        self.assertEqual(r["descriptive_finding"], "OBSERVED_BENCHMARK_NOT_CLEARED")
        self.assertEqual(len(e["fixed_fee_scenarios"]), 5)

    def test_wrong_completion_pin_precedes_numerical_verification(self):
        self.completed()
        with patch.object(case, "verify", side_effect=AssertionError("must not verify")):
            with self.assertRaises(core.StudyError):
                decision.build(self.root, "0" * 64)

    def test_requested_invalid_plan_does_not_fall_back(self):
        _, pin, _ = self.result()
        with self.assertRaises(core.StudyError):
            decision.build(self.root, pin, self.plan, "0" * 64)
        with self.assertRaises(core.StudyError):
            decision.build(self.root, pin, self.plan)
        with self.assertRaises(core.StudyError):
            decision.build(self.root, pin, expected_plan="0" * 64)

    def test_mismatched_completion_and_mean_providers_block_combination(self):
        p, pin, _ = self.result(planned=True)
        original = decision.uncertainty.inspect(self.root, self.plan, p["plan_id"])
        changed = {**original, "completion_stage_id": "0" * 64}
        with patch.object(decision.uncertainty, "inspect", return_value=changed):
            with self.assertRaises(core.StudyError):
                decision.build(self.root, pin, self.plan, p["plan_id"])
        original["analysis"]["contrasts"][0]["mean_difference_bps"] += 1
        with patch.object(decision.uncertainty, "inspect", return_value=original):
            with self.assertRaises(core.StudyError):
                decision.build(self.root, pin, self.plan, p["plan_id"])

    def test_concurrent_case_change_blocks_memo(self):
        _, pin, _ = self.result()
        inspect = decision.economics.inspect

        def change(*args):
            r = inspect(*args)
            (self.root / "training.csv").write_text("changed after verification")
            return r

        with patch.object(decision.economics, "inspect", side_effect=change):
            with self.assertRaises(core.StudyError):
                decision.build(self.root, pin)

    def test_one_favorable_pair_cannot_override_the_frozen_family(self):
        finding, action, _ = decision.disposition(
            [1, 0, 2, 3, 4], dict(full_family_lower_bounds_clear_hurdle=True)
        )
        self.assertEqual(finding, "OBSERVED_BENCHMARK_NOT_CLEARED")
        self.assertEqual(action, "DO_NOT_ADVANCE_THIS_CASE")
        self.assertEqual(
            decision.disposition([1, None, 2, 3, 4], None)[0], "INCOMPLETE_MEASUREMENTS"
        )

    def test_positive_means_require_complete_planned_support_and_stay_exploratory(self):
        means = [1, 2, 3, 4, 5]
        for support in (None, dict(full_family_lower_bounds_clear_hurdle=None)):
            self.assertEqual(
                decision.disposition(means, support)[0],
                "DESCRIPTIVE_POSITIVE_MEANS_INSUFFICIENT_SUPPORT",
            )
        self.assertEqual(
            decision.disposition(means, dict(full_family_lower_bounds_clear_hurdle=False))[0],
            "EXPLORATORY_FAMILY_HURDLE_NOT_CLEARED",
        )
        finding, action, _ = decision.disposition(
            means, dict(full_family_lower_bounds_clear_hurdle=True)
        )
        self.assertEqual(finding, "EXPLORATORY_POSITIVE_SCREEN_ONLY")
        self.assertEqual(action, "INDEPENDENT_EVIDENCE_REVIEW_REQUIRED")

    def test_private_read_only_export_relocation_and_tamper_detection(self):
        p, pin, _ = self.result(planned=True)
        before = case.snapshot(self.root)
        out = self.base / "memo"
        r = decision.write(self.root, pin, out, self.plan, p["plan_id"])
        self.assertEqual(decision.verify(self.root, pin, out, self.plan, p["plan_id"]), r)
        self.assertEqual(case.snapshot(self.root), before)
        for path in out.iterdir():
            self.assertNotIn("Private context must not escape", path.read_text())
            self.assertNotIn(str(self.root), path.read_text())
        self.assertEqual(r["reuse_audit"], "NOT_CHECKED_BY_THIS_MEMO")
        self.assertIsNone(r["independent_replications"])
        moved = self.base / "moved"
        shutil.move(self.root, moved)
        self.assertEqual(decision.verify(moved, pin, out, self.plan, p["plan_id"]), r)
        r["formal_conclusion_authorized"] = True
        (out / "decision.json").write_bytes(core.encoded(r))
        (out / "checksums.json").write_bytes(
            core.encoded({f.name: core.sha(f) for f in out.iterdir() if f.name != "checksums.json"})
        )
        with self.assertRaises(core.StudyError):
            decision.verify(moved, pin, out, self.plan, p["plan_id"])

    def test_export_destination_must_be_fresh_private_and_separate(self):
        p, pin, _ = self.result(planned=True)
        for out in (self.root / "memo", self.plan / "memo", core.ROOT / "forbidden-memo"):
            with self.assertRaises(core.StudyError):
                decision.write(self.root, pin, out, self.plan, p["plan_id"])
        out = self.base / "memo"
        decision.write(self.root, pin, out)
        with self.assertRaises(core.StudyError):
            decision.write(self.root, pin, out)

    def test_cli_round_trip_and_sanitized_failure(self):
        p, pin, _ = self.result(planned=True)
        args = [
            "--case",
            str(self.root),
            "--expected-stage",
            pin,
            "--out",
            str(self.base / "memo"),
            "--plan",
            str(self.plan),
            "--expected-plan",
            p["plan_id"],
        ]
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(decision.main(["audit", *args]), 0)
            self.assertEqual(decision.main(["verify", *args]), 0)
            with patch.object(decision, "build", side_effect=OSError("private path")):
                self.assertEqual(decision.main(["verify", *args]), 2)
        self.assertNotIn("private path", log.getvalue())


class DecisionHTTPTests(unittest.TestCase):
    setUp = case_tests.ModelCaseHTTPTests.setUp
    get = case_tests.ModelCaseHTTPTests.get
    post = case_tests.ModelCaseHTTPTests.post

    def test_read_only_memo_endpoints_and_no_silent_plan_fallback(self):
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
        r = self.post(
            "/model-cases/score",
            dict(
                case_id=id,
                expected_stage=b["result"]["decision_stage_id"],
                csv=case.example("measurements")["csv"],
            ),
        )
        pin = r["result"]["completion_stage_id"]
        url = "/model-cases/" + id + "/decision/" + pin + "/"
        root = self.store / "model-cases" / id
        before = case.snapshot(root)
        self.assertEqual(
            self.get(url + "unplanned.json")["conclusion"], "SYNTHETIC_METHOD_CHECK_ONLY"
        )
        with self.opener.open(self.base + url + "unplanned.html", timeout=20) as response:
            self.assertIn(b"Conclusion and next action", response.read())
        self.assertEqual(case.snapshot(root), before)
        with self.assertRaises(HTTPError) as cm:
            self.get(url + "0" * 64 + ".json")
        self.assertEqual(cm.exception.code, 409)
        cm.exception.close()
        with self.assertRaises(HTTPError) as cm:
            self.post(url + "unplanned.json", {})
        self.assertEqual(cm.exception.code, 404)
        cm.exception.close()


if __name__ == "__main__":
    unittest.main()

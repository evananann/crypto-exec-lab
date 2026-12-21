"""Conditional case bounds require original pins and a premeasurement plan."""

from contextlib import redirect_stdout
from copy import deepcopy
from fractions import Fraction as F
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from research.bot import core, case_covariance as u, model_case as case
from tests import test_model_case as case_tests


def request(count=8, **settings):
    return dict(
        schema_version=1,
        evidence_kind="synthetic_assumptions",
        opportunity_grid_ms=10000,
        evaluation_points=count,
        **{**u.DEFAULT, **settings},
    )


class ConditionalMathTests(unittest.TestCase):
    def test_constant_samples_have_nonzero_population_radius(self):
        r = u.calculate([[F(100)] * 5 for _ in range(8)], request())
        self.assertEqual(r["conditional_finding"], "CONDITIONAL_POSITIVE_LOWER_BOUNDS")
        self.assertTrue(r["all_stresses_clear_hurdle"])
        for s in r["scenarios"]:
            self.assertGreater(s["radius_bps"], 0)
            self.assertEqual(len(s["intervals"]), 5)
            self.assertTrue(all(a < 100 < b for a, b in s["intervals"]))
        self.assertFalse(r["formal_conclusion_authorized"])
        self.assertFalse(r["assumptions_qualified"])

    def test_one_unknown_withholds_the_complete_family_without_deletion(self):
        values = [[F(1)] * 5 for _ in range(8)]
        values[0][0] = None
        original = deepcopy(values)
        r = u.calculate(values, request())
        self.assertEqual(r["conditional_finding"], "WITHHELD_INCOMPLETE_FAMILY")
        self.assertEqual(r["opportunities"], 8)
        self.assertEqual(r["contrasts"][0]["unknown_pairs"], 1)
        self.assertIsNone(r["contrasts"][0]["mean_difference_bps"])
        self.assertEqual(r["contrasts"][1]["mean_difference_bps"], 1)
        self.assertTrue(all(s["intervals"] is None for s in r["scenarios"]))
        self.assertEqual(values, original)

    def test_zero_means_do_not_clear_the_strict_hurdle(self):
        r = u.calculate([[F(0)] * 5 for _ in range(8)], request())
        self.assertEqual(r["conditional_finding"], "CONDITIONAL_HURDLE_NOT_CLEARED")
        self.assertFalse(r["scenarios"][0]["conditional_lower_bounds_clear_hurdle"])
        self.assertIsNone(r["effective_sample_size"])

    def test_primary_and_all_stresses_remain_distinct(self):
        r = u.calculate([[F(4)] * 5 for _ in range(8)], request(correlation_decay_upper=0))
        self.assertEqual(r["conditional_finding"], "CONDITIONAL_POSITIVE_LOWER_BOUNDS")
        self.assertFalse(r["all_stresses_clear_hurdle"])
        self.assertEqual([s["variance_multiplier"] for s in r["scenarios"]], [1, 2, 4])
        self.assertFalse(r["scenarios"][2]["conditional_lower_bounds_clear_hurdle"])

    def test_power_is_not_reestimated_from_observed_improvement(self):
        r = u.calculate([[F(100)] * 5 for _ in range(8)], request())
        self.assertEqual([s["required_points"] for s in r["scenarios"]], [16200, 32400, 64800])
        self.assertTrue(all(not s["budget_satisfies_conditional_design"] for s in r["scenarios"]))
        self.assertEqual(r["conditional_design"]["request"]["anticipated_effect_bps"], 0.25)

    def test_exact_means_and_case_limit_are_preserved(self):
        r = u.calculate([[F(1, 10)] * 5 for _ in range(3)], request(3))
        self.assertEqual(r["contrasts"][0]["exact_mean"], ["1", "10"])
        for values, config in (
            ([[F(0)] * 5] * 1001, request(1001)),
            ([[0.0] * 5] * 8, request()),
            ([[F(0)] * 4] * 8, request()),
            ([[F(0)] * 5] * 7, request()),
        ):
            with self.assertRaises(core.StudyError):
                u.calculate(values, config)


class CaseCovarianceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root, self.plan = self.base / "case", self.base / "plan"

    def decided(self, supplied=False):
        e = case.example("training")
        if supplied:
            for key in ("training_request", "trial_request"):
                e[key].update(evidence_kind="user_supplied", clock="declared_writer_time_ms")
        r = case.prepare(
            self.root,
            "Private hypothesis must not escape",
            core.encoded(e["training_request"]),
            core.encoded(e["trial_request"]),
            e["training_csv"].encode(),
        )
        return case.decide(
            self.root, r["trained_stage_id"], case.example("features")["csv"].encode()
        )

    def frozen(self, supplied=False):
        d = self.decided(supplied)
        return u.prepare(self.root, d["decision_stage_id"], u.DEFAULT, self.plan)

    def completed(self, supplied=False, missing=False):
        p = self.frozen(supplied)
        labels = (
            (case.models.trial.EXAMPLE / "labels-missing.csv").read_bytes()
            if missing
            else case.example("measurements")["csv"].encode()
        )
        c = case.score(self.root, p["payload"]["decision_stage_id"], labels)
        return p, c

    def test_plan_is_separate_and_reopens_before_and_after_scoring(self):
        d = self.decided()
        before = case.snapshot(self.root)
        p = u.prepare(self.root, d["decision_stage_id"], u.DEFAULT, self.plan)
        self.assertEqual(case.snapshot(self.root), before)
        self.assertEqual(u.load_plan(self.root, self.plan), p)
        self.assertEqual(set(p["payload"]["settings"]), set(u.DEFAULT))
        self.assertEqual(p["payload"]["bound_request"]["evaluation_points"], 8)
        self.assertEqual(p["payload"]["bound_request"]["opportunity_grid_ms"], 10000)
        case.score(self.root, d["decision_stage_id"], case.example("measurements")["csv"].encode())
        self.assertEqual(u.load_plan(self.root, self.plan), p)

    def test_completed_and_started_intake_cannot_receive_a_plan(self):
        for state in ("partial", "completed"):
            with self.subTest(state=state), tempfile.TemporaryDirectory() as temp:
                self.root, self.plan = Path(temp) / "case", Path(temp) / "plan"
                d = self.decided()
                if state == "partial":
                    (self.root / "measurement-intake.csv").write_text("Private partial input")
                else:
                    case.score(
                        self.root,
                        d["decision_stage_id"],
                        case.example("measurements")["csv"].encode(),
                    )
                with patch.object(
                    case,
                    "verify",
                    side_effect=AssertionError("Must block before opening numeric inputs"),
                ):
                    with self.assertRaises(core.StudyError):
                        u.prepare(self.root, d["decision_stage_id"], u.DEFAULT, self.plan)
                self.assertFalse(self.plan.exists())

    def test_wrong_decision_pin_precedes_case_numerics(self):
        self.decided()
        with patch.object(case, "verify", side_effect=AssertionError("Do not parse case")):
            with self.assertRaises(core.StudyError):
                u.prepare(self.root, "0" * 64, u.DEFAULT, self.plan)
        self.assertFalse(self.plan.exists())

    def test_completed_synthetic_result_never_grants_formal_authority(self):
        p, c = self.completed()
        before, plan_before = case.snapshot(self.root), case.snapshot(self.plan)
        r = u.inspect(self.root, c["completion_stage_id"], self.plan, p["plan_id"])
        self.assertEqual(r["finding"], "SYNTHETIC_METHOD_CHECK_ONLY")
        self.assertEqual(len(r["analysis"]["contrasts"]), 5)
        self.assertEqual(len(r["analysis"]["scenarios"]), 3)
        self.assertEqual(r["analysis"]["opportunities"], 8)
        for k in (
            "assumptions_qualified",
            "formal_conclusion_authorized",
            "research_advancement_authorized",
            "deployment_authorized",
            "case_protocol_changed",
            "independent_registration",
            "complete_plan_selection_history",
            "account_actions_performed",
            "new_observations",
        ):
            self.assertFalse(r[k])
        self.assertEqual(case.snapshot(self.root), before)
        self.assertEqual(case.snapshot(self.plan), plan_before)
        self.assertNotIn("Private hypothesis", core.encoded(r).decode())
        self.assertNotIn(str(self.root), core.encoded(r).decode())

    def test_supplied_case_remains_conditional_and_unauthenticated(self):
        p, c = self.completed(supplied=True)
        r = u.inspect(self.root, c["completion_stage_id"], self.plan, p["plan_id"])
        self.assertEqual(r["finding"], "CONDITIONAL_UNQUALIFIED_ASSUMPTIONS")
        self.assertEqual(
            p["payload"]["bound_request"]["evidence_kind"], "user_supplied_assumptions"
        )
        self.assertFalse(r["assumptions_qualified"])
        self.assertFalse(r["formal_conclusion_authorized"])

    def test_real_missing_measurement_withholds_all_interval_families(self):
        p, c = self.completed(missing=True)
        r = u.inspect(self.root, c["completion_stage_id"], self.plan, p["plan_id"])
        self.assertEqual(r["analysis"]["conditional_finding"], "WITHHELD_INCOMPLETE_FAMILY")
        self.assertTrue(all(s["intervals"] is None for s in r["analysis"]["scenarios"]))

    def test_wrong_completion_or_plan_pin_precedes_numeric_verification(self):
        p, c = self.completed()
        for stage, plan in (("0" * 64, p["plan_id"]), (c["completion_stage_id"], "0" * 64)):
            with patch.object(case, "verify", side_effect=AssertionError("Do not open case")):
                with self.assertRaises(core.StudyError):
                    u.inspect(self.root, stage, self.plan, plan)

    def test_reindexed_changed_plan_and_wrong_case_are_blocked(self):
        p = self.frozen()
        raw = core.strict_json((self.plan / "draft.json").read_bytes())
        raw["settings"]["variance_upper_bps2"] = 0.1
        (self.plan / "draft.json").write_bytes(core.encoded(raw))
        (self.plan / "plan.json").write_bytes(
            core.encoded(
                dict(plan_id=case.digest(raw), payload_sha256=core.sha(self.plan / "draft.json"))
            )
        )
        with self.assertRaises(core.StudyError):
            u.load_plan(self.root, self.plan, p["plan_id"])
        with self.assertRaises(core.StudyError):
            u.load_plan(self.root, self.plan)

    def test_existing_partial_plan_is_not_repaired_or_overwritten(self):
        d = self.decided()
        self.plan.mkdir()
        (self.plan / "draft.json").write_text("partial")
        before = case.snapshot(self.plan)
        with self.assertRaises(core.StudyError):
            u.prepare(self.root, d["decision_stage_id"], u.DEFAULT, self.plan)
        self.assertEqual(case.snapshot(self.plan), before)

    def test_malformed_selected_plan_stops_before_case_numeric_reads(self):
        p, c = self.completed()
        (self.plan / "plan.json").write_text("[]")
        with patch.object(case, "verify", side_effect=AssertionError("Do not parse numeric data")):
            with self.assertRaises(core.StudyError):
                u.inspect(self.root, c["completion_stage_id"], self.plan, p["plan_id"])

    def test_invalid_assumptions_cannot_change_calendar_or_choose_new_family(self):
        d = self.decided()
        for setting in (
            {**u.DEFAULT, "evaluation_points": 1000},
            {**u.DEFAULT, "correlation_decay_upper": 1},
            {**u.DEFAULT, "variance_upper_bps2": float("nan")},
            {**u.DEFAULT, "family_alpha": True},
        ):
            with self.assertRaises(core.StudyError):
                u.prepare(self.root, d["decision_stage_id"], setting, self.plan)
        self.assertFalse(self.plan.exists())

    def test_private_export_reproduces_and_reindexed_conclusion_does_not(self):
        p, c = self.completed()
        out = self.base / "export"
        r = u.write(self.root, c["completion_stage_id"], self.plan, p["plan_id"], out)
        self.assertEqual(
            u.verify(self.root, c["completion_stage_id"], self.plan, p["plan_id"], out), r
        )
        changed = {**r, "formal_conclusion_authorized": True}
        (out / "covariance.json").write_bytes(core.encoded(changed))
        (out / "checksums.json").write_bytes(
            core.encoded({v.name: core.sha(v) for v in out.iterdir() if v.name != "checksums.json"})
        )
        with self.assertRaises(core.StudyError):
            u.verify(self.root, c["completion_stage_id"], self.plan, p["plan_id"], out)

    def test_cli_failures_are_sanitized_and_never_read_private_paths_into_errors(self):
        captured = io.StringIO()
        with (
            patch.object(u, "write", side_effect=ValueError("PRIVATE_CREDENTIAL")),
            redirect_stdout(captured),
        ):
            self.assertEqual(
                u.main(
                    [
                        "audit",
                        "--case",
                        str(self.root),
                        "--expected-stage",
                        "0" * 64,
                        "--plan",
                        str(self.plan),
                        "--expected-plan",
                        "0" * 64,
                        "--out",
                        str(self.base / "out"),
                    ]
                ),
                2,
            )
        self.assertNotIn("PRIVATE_CREDENTIAL", captured.getvalue())
        self.assertNotIn(str(self.base), captured.getvalue())

    def test_cli_prepare_reports_original_pin_and_audit_verifies(self):
        d = self.decided()
        settings = self.base / "settings.json"
        settings.write_bytes(core.encoded(u.DEFAULT))
        captured = io.StringIO()
        with redirect_stdout(captured):
            self.assertEqual(
                u.main(
                    [
                        "prepare",
                        "--case",
                        str(self.root),
                        "--expected-stage",
                        d["decision_stage_id"],
                        "--plan",
                        str(self.plan),
                        "--settings",
                        str(settings),
                    ]
                ),
                0,
            )
        p = u.load_plan(self.root, self.plan)
        self.assertIn("FROZEN_LOCAL_COVARIANCE_PLAN " + p["plan_id"], captured.getvalue())
        c = case.score(
            self.root, d["decision_stage_id"], case.example("measurements")["csv"].encode()
        )
        arguments = [
            "--case",
            str(self.root),
            "--expected-stage",
            c["completion_stage_id"],
            "--plan",
            str(self.plan),
            "--expected-plan",
            p["plan_id"],
            "--out",
            str(self.base / "cli-report"),
        ]
        with redirect_stdout(captured):
            self.assertEqual(u.main(["audit", *arguments]), 0)
            self.assertEqual(u.main(["verify", *arguments]), 0)


class ConditionalHTTPTests(unittest.TestCase):
    setUp = case_tests.ModelCaseHTTPTests.setUp
    get = case_tests.ModelCaseHTTPTests.get
    post = case_tests.ModelCaseHTTPTests.post

    def decided(self):
        a = self.post("/model-cases/prepare", case.example("training"))
        identifier = a["case_id"]
        d = self.post(
            "/model-cases/decide",
            dict(
                case_id=identifier,
                expected_stage=a["result"]["trained_stage_id"],
                csv=case.example("features")["csv"],
            ),
        )
        return identifier, d["result"]["decision_stage_id"]

    def complete(self, identifier, decision):
        r = self.post(
            "/model-cases/score",
            dict(
                case_id=identifier, expected_stage=decision, csv=case.example("measurements")["csv"]
            ),
        )
        return r["result"]["completion_stage_id"]

    def test_premeasurement_plan_reopens_and_all_three_stresses_are_reproduced(self):
        identifier, decision = self.decided()
        p = self.post(
            "/model-cases/covariance-plan",
            dict(case_id=identifier, expected_stage=decision, settings=u.DEFAULT),
        )
        self.assertEqual(self.get(f"/model-cases/{identifier}/covariance-plan.json"), p)
        completion = self.complete(identifier, decision)
        self.assertEqual(self.get(f"/model-cases/{identifier}/covariance-plan.json"), p)
        prefix = f"/model-cases/{identifier}/covariance/{completion}/{p['plan_id']}"
        r = self.get(prefix + ".json")
        self.assertEqual(len(r["analysis"]["scenarios"]), 3)
        self.assertFalse(r["formal_conclusion_authorized"])
        with self.opener.open(self.base + prefix + ".html", timeout=20) as response:
            self.assertIn(b"Population assumptions", response.read())
            self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_bad_selected_pin_never_falls_back_and_errors_stay_private(self):
        identifier, decision = self.decided()
        p = self.post(
            "/model-cases/covariance-plan",
            dict(case_id=identifier, expected_stage=decision, settings=u.DEFAULT),
        )
        completion = self.complete(identifier, decision)
        for stage, plan in (("0" * 64, p["plan_id"]), (completion, "0" * 64)):
            with self.assertRaises(HTTPError) as cm:
                self.get(f"/model-cases/{identifier}/covariance/{stage}/{plan}.json")
            self.assertEqual(cm.exception.code, 409)
            self.assertNotIn(str(self.store).encode(), cm.exception.read())
            cm.exception.close()

    def test_completed_case_and_replacement_plan_posts_are_rejected(self):
        identifier, decision = self.decided()
        self.complete(identifier, decision)
        with self.assertRaises(HTTPError) as cm:
            self.post(
                "/model-cases/covariance-plan",
                dict(case_id=identifier, expected_stage=decision, settings=u.DEFAULT),
            )
        self.assertEqual(cm.exception.code, 400)
        cm.exception.close()
        self.assertFalse((self.store / "model-covariance-plans" / identifier).exists())
        identifier, decision = self.decided()
        payload = dict(case_id=identifier, expected_stage=decision, settings=u.DEFAULT)
        original = self.post("/model-cases/covariance-plan", payload)
        with self.assertRaises(HTTPError) as cm:
            self.post(
                "/model-cases/covariance-plan",
                {**payload, "settings": {**u.DEFAULT, "variance_upper_bps2": 0.25}},
            )
        self.assertEqual(cm.exception.code, 400)
        cm.exception.close()
        self.assertEqual(self.get(f"/model-cases/{identifier}/covariance-plan.json"), original)

    def test_external_origin_unknown_fields_and_large_assumptions_are_rejected(self):
        identifier, decision = self.decided()
        payload = dict(case_id=identifier, expected_stage=decision, settings=u.DEFAULT)
        with self.assertRaises(HTTPError) as cm:
            self.post("/model-cases/covariance-plan", payload, "https://example.com")
        self.assertEqual(cm.exception.code, 403)
        cm.exception.close()
        for extra in ({"labels_csv": "not accepted"}, {"extra": "x" * 5000}):
            with self.assertRaises(HTTPError) as cm:
                self.post("/model-cases/covariance-plan", {**payload, **extra})
            self.assertEqual(cm.exception.code, 400)
            cm.exception.close()
        self.assertFalse((self.store / "model-covariance-plans" / identifier).exists())


if __name__ == "__main__":
    unittest.main()

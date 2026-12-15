"""Pinned economic accounting distinguishes relative improvement from positive utility."""

from contextlib import redirect_stdout
from fractions import Fraction as F
import io
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from research.bot import core, model_case as case, model_case_economics as economics
from tests import test_model_case as case_tests, test_model_case_history as history_tests


class CaseEconomicsTests(unittest.TestCase):
    setUp = history_tests.ModelHistoryTests.setUp
    complete = history_tests.ModelHistoryTests.complete

    def result(self, **kwargs):
        root = self.complete(**kwargs)
        pin = case.verify(root)["completion_stage_id"]
        return root, pin, economics.inspect(root, pin)

    def test_original_fee_reconciles_all_policies_and_contrasts(self):
        root, pin, r = self.result()
        original = case.verify(root)["analysis"]
        base = next(s for s in r["scenarios"] if s["fee_bps_per_fill"] == 5)
        self.assertEqual(set(r["policies"]), set(case.models.trial.POLICIES))
        self.assertEqual(len(r["contrasts"]), 5)
        for name, policy in original["policies"].items():
            self.assertAlmostEqual(base["policy_means_bps"][name], policy["mean_net_bps"])
        for c, old in zip(base["paired_mean_differences_bps"], original["contrasts"], strict=True):
            self.assertAlmostEqual(c["mean_bps"], old["mean_difference_bps"])
        self.assertEqual(r["completion_stage_id"], pin)
        self.assertEqual(r["finding"], "SYNTHETIC_METHOD_CHECK_ONLY")
        self.assertFalse(r["decisions_recomputed_for_scenarios"])
        self.assertFalse(r["deployment_authorized"])

    def test_fee_grid_preserves_entire_calendar_and_quoted_crossing(self):
        _, _, r = self.result()
        self.assertEqual([s["fee_bps_per_fill"] for s in r["scenarios"]], [0, 1, 2.5, 5, 10])
        c = r["policies"]["cross_cost_gate"]
        self.assertEqual(c["opportunities"], 8)
        self.assertGreater(economics.value(c, 0), 0)
        self.assertLess(economics.value(c, 5), 0)
        self.assertAlmostEqual(economics.value(c, c["equality_fee_bps_per_fill"]), 0)
        self.assertEqual(c["positive_mean_condition"], "FEE_STRICTLY_BELOW_BOUNDARY")
        self.assertEqual(r["policies"]["do_nothing"]["commission_exposure_factor"], 0)
        for scenario in r["scenarios"]:
            self.assertEqual(scenario["policy_means_bps"]["do_nothing"], 0)

    def test_own_leg_notionals_use_decision_midpoint_denominator(self):
        label = dict(entry_ask="100", exit_bid="200", entry_bid="200", exit_ask="100")
        decision = dict(bid="99", ask="101")
        buy = economics.quoted_pair(1, label, decision)
        sell = economics.quoted_pair(-1, label, decision)
        self.assertEqual(buy, (F(10000), F(3)))
        self.assertEqual(sell, (F(10000), F(3)))
        self.assertEqual(economics.value(economics.curve([buy]), 5), 9985)
        decision = dict(bid="199", ask="201")
        self.assertEqual(economics.quoted_pair(-1, label, decision), (F(5000), F(3, 2)))

    def test_bid_ask_fills_already_include_spread_crosses(self):
        pair = economics.quoted_pair(
            1, dict(entry_ask="102", exit_bid="110"), dict(bid="99", ask="101")
        )
        self.assertEqual(pair[0], 800)
        self.assertEqual(pair[1], F(212, 100))
        self.assertAlmostEqual(economics.value(economics.curve([pair]), 5), 789.4)

    def test_negative_paired_exposure_reverses_inequality(self):
        c = economics.curve([(F(-1), F(-1, 2))])
        self.assertEqual(c["equality_fee_bps_per_fill"], 2)
        self.assertEqual(c["positive_mean_condition"], "FEE_STRICTLY_ABOVE_BOUNDARY")
        self.assertLess(economics.value(c, 1), 0)
        self.assertEqual(economics.value(c, 2), 0)
        self.assertGreater(economics.value(c, 3), 0)

    def test_large_exact_denominators_round_trip_without_global_integer_settings(self):
        original_limit = sys.get_int_max_str_digits()
        pairs = [
            (F(1, 100000000000000000003 + 2 * i), F(2, 100000000000000000003 + 2 * i))
            for i in range(300)
        ]
        expected = sum((p[0] for p in pairs), F()) / len(pairs)
        c = economics.curve(pairs)
        self.assertGreater(len(c["coefficients"]["price_only"][1]), 4300)
        self.assertEqual(economics.value(c, 0), float(expected))
        self.assertEqual(economics.value(c, 1), -float(expected))
        self.assertEqual(c["equality_fee_bps_per_fill"], 0.5)
        self.assertEqual(sys.get_int_max_str_digits(), original_limit)

    def test_signed_negative_boundary_and_zero_exposure_are_not_clipped(self):
        c = economics.curve([(F(-2), F(2))])
        self.assertEqual(c["equality_fee_bps_per_fill"], -1)
        self.assertLess(economics.value(c, 0), 0)
        self.assertEqual(
            economics.curve([(F(1), F(0))])["positive_mean_condition"], "ALL_NONNEGATIVE_FEES"
        )
        for gross in (-1, 0):
            c = economics.curve([(F(gross), F(0))])
            self.assertIsNone(c["equality_fee_bps_per_fill"])
            self.assertEqual(c["positive_mean_condition"], "NO_STRICTLY_POSITIVE_MEAN")

    def test_relative_improvement_is_not_positive_absolute_value(self):
        self.assertEqual(
            economics.accounting_state(-1, 2),
            "INCREMENTAL_IMPROVEMENT_WITHOUT_POSITIVE_ABSOLUTE_VALUE",
        )
        self.assertEqual(
            economics.accounting_state(1, -2), "POSITIVE_ABSOLUTE_WITHOUT_INCREMENTAL_IMPROVEMENT"
        )
        self.assertEqual(
            economics.accounting_state(1, 2), "POSITIVE_ABSOLUTE_AND_INCREMENTAL_QUOTED_MEANS_ONLY"
        )
        self.assertEqual(economics.accounting_state(None, 2), "INCOMPLETE_QUOTED_ECONOMICS")

    def test_unknown_active_utilities_withhold_all_fee_scenarios(self):
        _, _, r = self.result(missing=True)
        self.assertFalse(r["complete_measurement_coverage"])
        self.assertIsNone(r["policies"]["cross_cost_gate"]["coefficients"])
        for scenario in r["scenarios"]:
            self.assertIsNone(scenario["policy_means_bps"]["cross_cost_gate"])
            self.assertEqual(scenario["policy_means_bps"]["do_nothing"], 0)
            self.assertEqual(scenario["accounting_state"], "INCOMPLETE_QUOTED_ECONOMICS")

    def test_missing_market_data_do_not_destroy_known_abstention(self):
        _, _, r = self.result(all_missing=True)
        self.assertFalse(r["complete_measurement_coverage"])
        self.assertEqual(r["policies"]["local_cost_gate"]["price_only_mean_bps"], 0)
        self.assertIsNone(r["policies"]["cross_cost_gate"]["price_only_mean_bps"])

    def test_wrong_pin_precedes_numerical_case_reads(self):
        root = self.complete()
        original = case.body
        touched = []

        def read(p):
            touched.append(Path(p).name)
            return original(p)

        with (
            patch.object(case, "body", side_effect=read),
            patch.object(case, "verify", side_effect=AssertionError("must not verify")),
        ):
            with self.assertRaises(core.StudyError):
                economics.inspect(root, "0" * 64)
        self.assertEqual(touched, ["completed.json"])

    def test_tampered_case_is_not_admitted(self):
        root, pin, _ = self.result()
        (root / "result/result.json").write_text("private broken content")
        with self.assertRaises(ValueError):
            economics.inspect(root, pin)

    def test_source_mutation_during_accounting_blocks_result(self):
        root = self.complete()
        pin = case.verify(root)["completion_stage_id"]
        original = economics.quoted_pair

        def mutate(*args):
            value = original(*args)
            (root / "training.csv").write_text("changed after verification")
            return value

        with patch.object(economics, "quoted_pair", side_effect=mutate):
            with self.assertRaises(core.StudyError):
                economics.inspect(root, pin)

    def test_supplied_cases_remain_descriptive_without_inference(self):
        _, _, r = self.result(supplied=True)
        self.assertEqual(r["finding"], "DESCRIPTIVE_CONDITIONAL_QUOTED_ECONOMICS")
        for key in (
            "statistical_inference_performed",
            "research_advancement_authorized",
            "deployment_authorized",
        ):
            self.assertIs(r[key], False)
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        self.assertEqual(r["new_observations"], 0)
        self.assertEqual(r["account_actions_performed"], 0)

    def test_private_export_is_read_only_and_relocatable(self):
        root, pin, r = self.result()
        before = case.snapshot(root)
        out = self.base / "economics"
        self.assertEqual(economics.write(root, pin, out), r)
        self.assertEqual(economics.verify(root, pin, out), r)
        self.assertEqual(case.snapshot(root), before)
        combined = "\n".join(p.read_text() for p in out.iterdir())
        for private in (
            "Private context must not enter exports",
            "entry_ask",
            "target_bps",
            str(root),
        ):
            self.assertNotIn(private, combined)
        moved = self.base / "moved"
        shutil.move(root, moved)
        self.assertEqual(economics.verify(moved, pin, out), r)
        with self.assertRaises(ValueError):
            economics.verify(root, pin, out)

    def test_reindexed_export_tamper_and_unsafe_destinations_fail(self):
        root, pin, _ = self.result()
        for out in (root / "economics", core.ROOT / "forbidden-economics"):
            with self.assertRaises(core.StudyError):
                economics.write(root, pin, out)
        out = self.base / "export"
        economics.write(root, pin, out)
        with self.assertRaises(core.StudyError):
            economics.write(root, pin, out)
        r = core.strict_json((out / "economics.json").read_bytes())
        r["deployment_authorized"] = True
        (out / "economics.json").write_bytes(core.encoded(r))
        (out / "checksums.json").write_bytes(
            core.encoded({p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"})
        )
        with self.assertRaises(core.StudyError):
            economics.verify(root, pin, out)

    def test_cli_export_verify_and_sanitized_failure(self):
        root, pin, _ = self.result()
        out = self.base / "export"
        args = ["--case", str(root), "--expected-stage", pin, "--out", str(out)]
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(economics.main(["audit", *args]), 0)
            self.assertEqual(economics.main(["verify", *args]), 0)
            with patch.object(economics, "inspect", side_effect=OSError("sensitive source")):
                self.assertEqual(economics.main(["verify", *args]), 2)
        self.assertNotIn("sensitive source", log.getvalue())


class CaseEconomicsHTTPTests(unittest.TestCase):
    setUp = case_tests.ModelCaseHTTPTests.setUp
    get = case_tests.ModelCaseHTTPTests.get
    post = case_tests.ModelCaseHTTPTests.post

    def completed(self):
        root = self.store / "model-cases" / ("a" * 32)
        with redirect_stdout(io.StringIO()):
            case.main(["demo", "--case", str(root)])
        return root, case.verify(root)["completion_stage_id"]

    def test_pinned_get_report_and_json_never_write_or_rescore(self):
        root, pin = self.completed()
        before = case.snapshot(root)
        url = "/model-cases/" + "a" * 32 + "/economics/" + pin
        r = self.get(url + ".json")
        self.assertEqual(r["completion_stage_id"], pin)
        with self.opener.open(self.base + url + ".html", timeout=20) as response:
            self.assertIn(b"Fixed fee scenarios", response.read())
        self.assertEqual(case.snapshot(root), before)
        with self.assertRaises(HTTPError) as cm:
            self.post(url + ".json", {})
        self.assertEqual(cm.exception.code, 404)
        cm.exception.close()

    def test_wrong_pin_and_private_failure_are_blocked(self):
        _, pin = self.completed()
        url = "/model-cases/" + "a" * 32 + "/economics/"
        with self.assertRaises(HTTPError) as cm:
            self.get(url + "0" * 64 + ".json")
        self.assertEqual(cm.exception.code, 409)
        cm.exception.close()
        with patch.object(economics, "inspect", side_effect=OSError("sensitive input")):
            with self.assertRaises(HTTPError) as cm:
                self.get(url + pin + ".json")
            self.assertEqual(cm.exception.code, 409)
            self.assertNotIn(b"sensitive input", cm.exception.read())
            cm.exception.close()


if __name__ == "__main__":
    unittest.main()

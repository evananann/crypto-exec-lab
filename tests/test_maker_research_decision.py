"""Separate research questions, trusted inputs, precision boundaries and source gating."""

import copy
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from research.bot import core, maker_economics as bridge, maker_research_decision as gate
from research.bot.server import handler


def reindex(folder):
    (folder / "checksums.json").write_bytes(
        core.encoded({p.name: core.sha(p) for p in folder.iterdir() if p.name != "checksums.json"})
    )


def positive_worlds(source):
    source = copy.deepcopy(source)
    for w in source["economics"]["scenarios"]:
        w["policy_mean_marked_utility_bps"] = dict(candidate=3.0, local=1.0, always_keep=0.0)
        for control, value in [("local", 2.0), ("always_keep", 3.0)]:
            w["comparisons"][control]["mean_incremental_bps"] = value
    return source


class EconomicScreenTests(unittest.TestCase):
    def setUp(self):
        self.source = bridge.published()

    def test_relative_and_absolute_questions_stay_separate(self):
        r = gate.assess(self.source)
        self.assertEqual(r["incremental_screen"], "ASSUMPTION_SENSITIVE")
        self.assertEqual(r["absolute_marked_utility_screen"], "ALL_SUPPLIED_SCENARIOS_FAIL")
        self.assertEqual(r["scenarios"][0]["incremental_screen"], "PASS")
        self.assertEqual(r["scenarios"][0]["absolute_screen"], "FAIL")
        self.assertEqual(r["research_disposition"], "DO_NOT_ADVANCE_FROM_CURRENT_EVIDENCE")

    def test_incremental_clearance_can_coexist_with_negative_absolute_value(self):
        self.source["economics"]["scenarios"] = self.source["economics"]["scenarios"][:1]
        r = gate.assess(self.source)
        self.assertEqual(r["incremental_screen"], "ALL_SUPPLIED_SCENARIOS_PASS")
        self.assertEqual(r["absolute_marked_utility_screen"], "ALL_SUPPLIED_SCENARIOS_FAIL")
        self.assertFalse(r["economic_value_established"])

    def test_all_positive_conditional_metrics_never_authorize_empirical_advancement(self):
        r = gate.assess(positive_worlds(self.source))
        self.assertEqual(r["incremental_screen"], "ALL_SUPPLIED_SCENARIOS_PASS")
        self.assertEqual(r["absolute_marked_utility_screen"], "ALL_SUPPLIED_SCENARIOS_PASS")
        self.assertFalse(r["candidate_selected_for_forward_evaluation"])
        self.assertFalse(r["formal_conclusion_authorized"])
        self.assertFalse(r["deployment_authorized"])
        self.assertIn("NONEMPIRICAL_EVIDENCE_CLASS", r["reason_codes"])

    def test_only_one_favorable_control_is_insufficient(self):
        source = positive_worlds(self.source)
        w = source["economics"]["scenarios"][0]
        w["policy_mean_marked_utility_bps"]["always_keep"] = 4.0
        w["comparisons"]["always_keep"]["mean_incremental_bps"] = -1.0
        r = gate.assess(source)
        self.assertEqual(r["scenarios"][0]["relative_control_screens"]["local"], "PASS")
        self.assertEqual(r["scenarios"][0]["incremental_screen"], "FAIL")
        self.assertEqual(r["incremental_screen"], "ASSUMPTION_SENSITIVE")

    def test_missing_outcomes_are_not_failed_or_zero_value_estimates(self):
        b = core.strict_json(bridge.EXAMPLE.read_bytes())
        b["economics"]["opportunities"][0]["endpoint_mid_usdt"] = None
        r = gate.assess(bridge.evaluate(b))
        self.assertEqual(r["incremental_screen"], "NOT_ESTIMABLE")
        self.assertEqual(r["absolute_marked_utility_screen"], "NOT_ESTIMABLE")
        self.assertTrue(all(w["candidate_utility_bps"] is None for w in r["scenarios"]))
        self.assertIn("MISSING_EXECUTION_OR_VALUATION_COVERAGE", r["reason_codes"])

    def test_near_zero_is_a_numerical_boundary_not_evidence(self):
        self.assertEqual(gate.screen(1e-13, 0.0, 1e-9), "NUMERICAL_BOUNDARY")
        self.assertEqual(gate.screen(-1e-13, 0.0, 1e-9), "NUMERICAL_BOUNDARY")
        self.assertEqual(gate.screen(2e-9, 0.0, 1e-9), "PASS")
        self.assertEqual(gate.screen(-2e-9, 0.0, 1e-9), "FAIL")
        self.assertEqual(
            gate.robustness(["PASS", "NUMERICAL_BOUNDARY"]), "NUMERICAL_BOUNDARY_UNRESOLVED"
        )
        self.assertEqual(
            gate.robustness(["FAIL", "NUMERICAL_BOUNDARY"]), "NUMERICAL_BOUNDARY_UNRESOLVED"
        )

    def test_zero_incremental_hurdle_cannot_promote_float_roundoff(self):
        self.source["economics"]["minimum_incremental_bps"] = 0.0
        r = gate.assess(self.source)
        self.assertEqual(
            r["scenarios"][2]["relative_control_screens"]["local"], "NUMERICAL_BOUNDARY"
        )
        self.assertEqual(r["scenarios"][2]["incremental_screen"], "NUMERICAL_BOUNDARY")

    def test_empty_or_duplicated_worlds_are_rejected(self):
        for worlds in ([], [self.source["economics"]["scenarios"][0]] * 2):
            s = copy.deepcopy(self.source)
            s["economics"]["scenarios"] = worlds
            with self.assertRaises(ValueError):
                gate.assess(s)
        with self.assertRaises(ValueError):
            gate.robustness([])

    def test_nonfinite_boolean_and_inconsistent_metrics_are_rejected(self):
        for value in (True, float("nan"), float("inf")):
            s = copy.deepcopy(self.source)
            s["economics"]["scenarios"][0]["policy_mean_marked_utility_bps"]["candidate"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                gate.assess(s)
        self.source["economics"]["scenarios"][0]["comparisons"]["local"]["mean_incremental_bps"] = (
            999.0
        )
        with self.assertRaises(ValueError):
            gate.assess(self.source)

    def test_unrecognized_evidence_classes_cannot_claim_empirical_validation(self):
        self.source["evidence_kind"] = "authenticated"
        with self.assertRaises(ValueError):
            gate.assess(self.source)

    def test_claimed_source_flags_do_not_override_evidence_class(self):
        self.source.update(
            source_authenticity_established=True,
            economic_value_established=True,
            deployment_authorized=True,
        )
        r = gate.assess(self.source)
        self.assertEqual(r["evidence_class"], "SYNTHETIC_DEMONSTRATION")
        self.assertFalse(r["deployment_authorized"])
        self.assertFalse(r["economic_value_established"])

    def test_policy_cannot_drop_controls_or_enable_approval(self):
        original = core.strict_json(gate.POLICY.read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "policy.json"
            for key, value in [
                ("controls", ["local"]),
                ("require_all_supplied_scenarios", False),
                ("empirical_admission_enabled", True),
            ]:
                p = dict(original)
                p[key] = value
                path.write_bytes(core.encoded(p))
                with (
                    self.subTest(key=key),
                    patch.object(gate, "POLICY", path),
                    self.assertRaises(ValueError),
                ):
                    gate.policy()


class ResearchDecisionReplayTests(unittest.TestCase):
    def test_saved_gate_recomputes_source_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "gate"
            r = gate.run(out)
            self.assertEqual(gate.verify(out), r)
            (out / "report.md").write_text("Unjustified advance")
            reindex(out)
            with self.assertRaises(ValueError):
                gate.verify(out)

    def test_reindexed_decision_or_empirical_label_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "gate"
            gate.run(out)
            path = out / "result.json"
            r = core.strict_json(path.read_bytes())
            r["candidate_selected_for_forward_evaluation"] = True
            path.write_bytes(core.encoded(r))
            reindex(out)
            with self.assertRaises(ValueError):
                gate.verify(out)

    def test_gate_refuses_an_unverified_source_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "bridge"
            bridge.run(bridge.EXAMPLE, source)
            path = source / "result.json"
            r = core.strict_json(path.read_bytes())
            r["economics"]["scenarios"][0]["policy_mean_marked_utility_bps"]["candidate"] = 100.0
            path.write_bytes(core.encoded(r))
            reindex(source)
            out = Path(tmp) / "gate"
            with self.assertRaises(ValueError):
                gate.run(out, source, bridge.EXAMPLE)
            self.assertFalse(out.exists())

    def test_output_cannot_mutate_the_verified_input_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "bridge"
            bridge.run(bridge.EXAMPLE, source)
            with self.assertRaises(ValueError):
                gate.run(source / "gate", source, bridge.EXAMPLE)
            bridge.verify(source, bridge.EXAMPLE)

    def test_counterfactual_data_stays_private_and_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = core.strict_json(bridge.EXAMPLE.read_bytes())
            bundle["economics"]["evidence_kind"] = "user_supplied_counterfactual"
            path = Path(tmp) / "input.json"
            path.write_bytes(core.encoded(bundle))
            source = Path(tmp) / "bridge"
            bridge.run(path, source)
            with self.assertRaises(ValueError):
                gate.run(core.ROOT / "reports/not-created-research-gate", source, path)
            out = Path(tmp) / "gate"
            r = gate.run(out, source, path)
            self.assertEqual(r["evidence_class"], "UNVERIFIED_COUNTERFACTUAL")
            self.assertEqual(gate.verify(out, source, path), r)
            self.assertFalse(r["formal_conclusion_authorized"])

    def test_modes_cannot_ignore_an_explicit_source(self):
        for args in (
            ["--published", "--bundle", "/not-read"],
            ["--out", "/not-created", "--bundle", str(bridge.EXAMPLE)],
        ):
            with patch("sys.argv", ["maker_research_decision", *args]), patch("sys.stdout"):
                self.assertEqual(gate.main(), 2)

    def test_retained_decision_reproduces(self):
        r = gate.published()
        self.assertEqual(r["incremental_screen"], "ASSUMPTION_SENSITIVE")
        self.assertEqual(r["absolute_marked_utility_screen"], "ALL_SUPPLIED_SCENARIOS_FAIL")
        self.assertFalse(r["statistical_inference_performed"])

    def test_local_view_rejects_bad_origin_and_failed_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(Path(tmp) / "store"))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/maker-research-decision"
                urlopen = build_opener(ProxyHandler({})).open
                with urlopen(url, timeout=10) as response:
                    self.assertEqual(
                        json.load(response)["research_disposition"],
                        "DO_NOT_ADVANCE_FROM_CURRENT_EVIDENCE",
                    )
                with patch.object(gate, "published", side_effect=ValueError("changed")):
                    with self.assertRaises(HTTPError) as error:
                        urlopen(url, timeout=10)
                    self.assertEqual(error.exception.code, 400)
                    error.exception.close()
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(url, headers={"Origin": "https://example.com"}), timeout=10)
                self.assertEqual(error.exception.code, 403)
                error.exception.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join()


if __name__ == "__main__":
    unittest.main()

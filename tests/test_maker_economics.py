"""Draft-policy/economic joins, complete populations and conditional-only conclusions."""

import copy
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from research.bot import core, maker_economics as bridge, maker_policy
from research.bot.server import handler


def reindex(folder):
    (folder / "checksums.json").write_bytes(
        core.encoded({p.name: core.sha(p) for p in folder.iterdir() if p.name != "checksums.json"})
    )


class DraftEconomicsTests(unittest.TestCase):
    def setUp(self):
        self.bundle = core.strict_json(bridge.EXAMPLE.read_bytes())

    def test_all_three_policy_modes_join_the_same_economic_calendar(self):
        r = bridge.evaluate(self.bundle)
        self.assertEqual(r["actions_defined"], 5)
        self.assertEqual(r["joint_feature_opportunities"], 3)
        self.assertEqual(
            r["mode_counts"],
            {"LOCAL_RISK_CANCEL": 1, "LEADER_FALLBACK_TO_LOCAL": 1, "CROSS_VENUE_AVAILABLE": 3},
        )
        self.assertEqual(r["economics"]["total_opportunities"], 5)
        self.assertEqual(r["economics"]["scenario_finding"], "ASSUMPTION_SENSITIVE")
        self.assertEqual(r["decisions"][0]["local_action"], "CANCEL")
        self.assertEqual(r["decisions"][0]["candidate_action"], "CANCEL")
        self.assertIsNone(r["decisions"][0]["local_feature"]["return_bps"])
        self.assertEqual(r["decisions"][1]["candidate_action"], r["decisions"][1]["local_action"])

    def test_positive_incremental_value_does_not_imply_absolute_profit(self):
        r = bridge.evaluate(self.bundle)["economics"]
        fast = r["scenarios"][0]
        self.assertGreater(fast["comparisons"]["local"]["mean_incremental_bps"], 0)
        self.assertGreater(fast["comparisons"]["always_keep"]["mean_incremental_bps"], 0)
        self.assertLess(fast["policy_mean_marked_utility_bps"]["candidate"], 0)
        self.assertAlmostEqual(fast["comparisons"]["local"]["mean_incremental_bps"], 0.1)
        self.assertAlmostEqual(fast["policy_mean_marked_utility_bps"]["candidate"], -2.6)

    def test_late_cancel_retains_adverse_fills_and_request_cost(self):
        late = bridge.evaluate(self.bundle)["economics"]["scenarios"][1]
        self.assertAlmostEqual(late["comparisons"]["local"]["mean_incremental_bps"], -0.1)
        self.assertAlmostEqual(late["comparisons"]["always_keep"]["mean_incremental_bps"], -0.4)

    def test_bridge_matches_existing_engine_with_derived_actions(self):
        r = bridge.evaluate(self.bundle)
        case = copy.deepcopy(self.bundle["economics"])
        for row, d in zip(case["opportunities"], r["decisions"]):
            row.update(
                local_action=d["local_action"],
                candidate_action=d["candidate_action"],
                feature_cutoff_ms=d["feature_cutoff_ms"],
            )
        self.assertEqual(maker_policy.evaluate(case), r["economics"])

    def test_fallbacks_stay_in_denominator_and_fee_attribution(self):
        r = bridge.evaluate(self.bundle)
        self.assertEqual(
            r["economics"]["denominator"],
            "Equal-opportunity mean; each utility divided by that opportunity's requested quote notional",
        )
        fast = r["economics"]["scenarios"][0]
        for comparison in fast["comparisons"].values():
            self.assertAlmostEqual(
                sum(comparison["attribution"].values()), comparison["mean_incremental_bps"]
            )
        self.assertLess(
            fast["comparisons"]["always_keep"]["attribution"]["missed_profitable_bps"], 0
        )

    def test_future_marks_and_tape_never_change_decisions(self):
        before = bridge.evaluate(self.bundle)
        for row in self.bundle["economics"]["opportunities"]:
            row["endpoint_mid_usdt"] = "101"
            row["events"] = []
        after = bridge.evaluate(self.bundle)
        self.assertEqual(before["decisions"], after["decisions"])
        self.assertNotEqual(before["economics"], after["economics"])

    def test_new_future_quotes_do_not_change_prior_decisions(self):
        before = bridge.evaluate(self.bundle)["decisions"]
        for role, s in self.bundle["quote_streams"].items():
            s["quotes"].append(
                dict(
                    s["quotes"][-1],
                    quote_id=role + "-future",
                    receive_time_ms=1005000,
                    sequence=100,
                    bid_usdt="1",
                    ask_usdt="2",
                )
            )
        self.assertEqual(bridge.evaluate(self.bundle)["decisions"], before)

    def test_complete_actions_do_not_fill_missing_outcomes_with_zero(self):
        for field, value in [
            ("endpoint_mid_usdt", None),
            ("coverage_end_offset_ms", None),
            ("endpoint_quote_age_ms", None),
            ("endpoint_quote_age_ms", 501),
        ]:
            b = copy.deepcopy(self.bundle)
            b["economics"]["opportunities"][0][field] = value
            with self.subTest(field=field, value=value):
                r = bridge.evaluate(b)
                self.assertEqual(r["actions_defined"], 5)
                self.assertEqual(r["economics"]["scenario_finding"], "INSUFFICIENT_EVIDENCE")
                self.assertIsNone(r["economics"]["incremental_scenario_envelope_bps"])
                for s in r["economics"]["scenarios"]:
                    self.assertIsNone(s["comparisons"])
                    self.assertIsNone(s["policy_mean_marked_utility_bps"])

    def test_all_local_features_missing_still_requires_execution_coverage(self):
        self.bundle["quote_streams"]["local"]["quotes"] = []
        for row in self.bundle["economics"]["opportunities"]:
            row["coverage_end_offset_ms"] = None
        r = bridge.evaluate(self.bundle)
        self.assertEqual(r["mode_counts"]["LOCAL_RISK_CANCEL"], 5)
        self.assertEqual(r["actions_defined"], 5)
        self.assertIsNone(r["economics"]["incremental_scenario_envelope_bps"])
        self.assertFalse(r["economic_value_established"])

    def test_known_no_fill_tape_is_not_missing_coverage(self):
        for row in self.bundle["economics"]["opportunities"]:
            row["events"] = []
        r = bridge.evaluate(self.bundle)
        self.assertEqual(r["economics"]["missing_valuation_opportunities"], 0)
        self.assertIsNotNone(r["economics"]["incremental_scenario_envelope_bps"])
        self.assertLess(
            r["economics"]["scenarios"][0]["policy_mean_marked_utility_bps"]["candidate"], 0
        )

    def test_scenario_selection_cannot_create_an_authorized_edge(self):
        self.bundle["economics"]["scenarios"] = self.bundle["economics"]["scenarios"][:1]
        r = bridge.evaluate(self.bundle)
        self.assertEqual(r["economics"]["scenario_finding"], "POSITIVE_ON_SUPPLIED_SCENARIOS_ONLY")
        for key in (
            "economic_value_established",
            "formal_conclusion_authorized",
            "candidate_selected_for_forward_evaluation",
            "source_authenticity_established",
            "clock_alignment_verified",
            "statistical_inference_performed",
            "deployment_authorized",
        ):
            self.assertIs(r[key], False)
        self.assertEqual(r["proposal_status"], "DRAFT_NOT_REGISTERED")
        self.assertEqual(r["new_observations_acquired"], 0)
        self.assertEqual(r["orders_submitted"], 0)

    def test_foreign_proposal_clock_or_market_is_rejected(self):
        for change in ("proposal", "clock", "market", "instrument"):
            b = copy.deepcopy(self.bundle)
            if change == "proposal":
                b["proposal_sha256"] = "0" * 64
            elif change == "clock":
                b["quote_streams"]["local"]["clock_id"] = "another-clock"
            elif change == "market":
                b["quote_streams"]["local"]["market"] = "spot"
            else:
                b["economics"]["instrument"] = "BTC-USDT"
            with self.subTest(change=change), self.assertRaises(ValueError):
                bridge.evaluate(b)

    def test_user_actions_cutoffs_and_missing_calendar_rows_are_rejected(self):
        for field, value in [
            ("local_action", "KEEP"),
            ("candidate_action", "CANCEL"),
            ("feature_cutoff_ms", 999950),
        ]:
            b = copy.deepcopy(self.bundle)
            b["economics"]["opportunities"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                bridge.evaluate(b)
        self.bundle["economics"]["opportunities"].pop()
        with self.assertRaises(ValueError):
            bridge.evaluate(self.bundle)

    def test_corrupt_quotes_or_outcomes_are_integrity_errors_not_fallbacks(self):
        for field, value in [("bid_usdt", "NaN"), ("receive_time_ms", True), ("ask_usdt", "1")]:
            b = copy.deepcopy(self.bundle)
            b["quote_streams"]["local"]["quotes"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                bridge.evaluate(b)
        self.bundle["economics"]["opportunities"][0]["requested_qty_btc"] = "NaN"
        with self.assertRaises(ValueError):
            bridge.evaluate(self.bundle)

    def test_run_verify_and_reindexed_report_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            r = bridge.run(bridge.EXAMPLE, out)
            self.assertEqual(bridge.verify(out, bridge.EXAMPLE), r)
            (out / "report.md").write_text("Changed economic conclusion")
            reindex(out)
            with self.assertRaises(ValueError):
                bridge.verify(out, bridge.EXAMPLE)

    def test_edited_input_and_derived_actions_fail_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.json"
            source.write_bytes(bridge.EXAMPLE.read_bytes())
            out = Path(tmp) / "run"
            bridge.run(source, out)
            source.write_bytes(source.read_bytes() + b" ")
            with self.assertRaises(ValueError):
                bridge.verify(out, source)
            source.write_bytes(bridge.EXAMPLE.read_bytes())
            r = core.strict_json((out / "result.json").read_bytes())
            r["decisions"][0]["candidate_action"] = "KEEP"
            (out / "result.json").write_bytes(core.encoded(r))
            reindex(out)
            with self.assertRaises(ValueError):
                bridge.verify(out, source)

    def test_invalid_schema_has_no_partial_economic_estimate(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "bad.json"
            source.write_text("{}")
            out = Path(tmp) / "run"
            r = bridge.run(source, out)
            self.assertEqual(r["status"], "BLOCKED_INTEGRITY")
            self.assertIsNone(r["economics"])
            self.assertFalse(r["economic_value_established"])

    def test_user_supplied_counterfactuals_are_private_and_never_authenticated(self):
        self.bundle["economics"]["evidence_kind"] = "user_supplied_counterfactual"
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.json"
            source.write_bytes(core.encoded(self.bundle))
            with self.assertRaises(ValueError):
                bridge.run(source, core.ROOT / "reports/not-created-fallback-economic")
            r = bridge.run(source, Path(tmp) / "private-run")
            self.assertEqual(r["status"], "CONDITIONAL_DRAFT_ECONOMIC_REPLAY")
            self.assertFalse(r["source_authenticity_established"])
            self.assertEqual(bridge.verify(Path(tmp) / "private-run", source), r)

    def test_verification_mode_cannot_ignore_a_supplied_source(self):
        for args in (
            ["--published", "--bundle", "/private/not-read.json"],
            ["--published", "--out", "/tmp/not-created"],
            ["--bundle", str(bridge.EXAMPLE)],
        ):
            with (
                self.subTest(args=args),
                patch("sys.argv", ["maker_economics", *args]),
                patch("sys.stdout"),
            ):
                self.assertEqual(bridge.main(), 2)

    def test_retained_example_reproduces(self):
        r = bridge.published()
        self.assertEqual(r["status"], "SYNTHETIC_DRAFT_ECONOMIC_MECHANICS_ONLY")
        self.assertEqual(r["economics"]["scenario_finding"], "ASSUMPTION_SENSITIVE")

    def test_local_endpoint_returns_synthetic_only_and_blocks_bad_origin(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(Path(tmp) / "store"))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/maker-economics-example"
                with urlopen(url, timeout=10) as response:
                    self.assertEqual(json.load(response)["evidence_kind"], "synthetic")
                with patch.object(bridge, "published", side_effect=ValueError("changed")):
                    with self.assertRaises(HTTPError) as error:
                        urlopen(url, timeout=10)
                    self.assertEqual(error.exception.code, 400)
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(url, headers={"Origin": "https://example.com"}), timeout=10)
                self.assertEqual(error.exception.code, 403)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()


if __name__ == "__main__":
    unittest.main()

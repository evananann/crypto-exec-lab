"""Receipt-time causality, source identity and a reproducible unfitted policy bridge."""

import copy
import json
from pathlib import Path
import tempfile
import unittest

from research.bot import core, maker_decisions as policy, maker_policy


class CausalMakerDecisionTests(unittest.TestCase):
    def setUp(self):
        self.bundle = core.strict_json(policy.EXAMPLE.read_bytes())

    def actions(self, bundle):
        r = policy.evaluate(bundle)
        return [(d["local_action"], d["candidate_action"]) for d in r["decisions"]]

    def test_published_example_reproduces(self):
        result = policy.verify(policy.PUBLICATION / "synthetic-run", policy.EXAMPLE)
        self.assertEqual(result["economics"]["scenario_finding"], "ASSUMPTION_SENSITIVE")

    def test_expected_rules_feed_existing_paired_economics(self):
        r = policy.evaluate(self.bundle)
        self.assertEqual(
            self.actions(self.bundle), [("KEEP", "CANCEL"), ("KEEP", "CANCEL"), ("CANCEL", "KEEP")]
        )
        previous = maker_policy.evaluate(core.strict_json(maker_policy.EXAMPLE.read_bytes()))
        self.assertEqual(r["economics"], previous)
        self.assertEqual(r["status"], "SYNTHETIC_CAUSAL_POLICY_MECHANICS_ONLY")

    def test_cutoffs_and_exact_source_references(self):
        r = policy.evaluate(self.bundle)
        for i, d in enumerate(r["decisions"]):
            self.assertEqual(d["feature_cutoff_ms"], d["decision_time_ms"] - 50)
            for role, h in d["source_quotes"].items():
                self.assertEqual(h["start"]["quote_id"], f"{role}-{i}-start")
                self.assertEqual(h["end"]["quote_id"], f"{role}-{i}-end")
                self.assertEqual(h["end"]["receive_time_ms"], d["feature_cutoff_ms"])
                self.assertEqual(h["start"]["age_ms"], 0)

    def test_future_quotes_do_not_change_earlier_decisions(self):
        before = policy.evaluate(self.bundle)["decisions"]
        for role, s in self.bundle["quote_streams"].items():
            q = dict(
                s["quotes"][-1],
                quote_id=role + "-future",
                receive_time_ms=1003000,
                sequence=99,
                bid_usdt="1",
                ask_usdt="2",
            )
            s["quotes"].append(q)
        self.assertEqual(policy.evaluate(self.bundle)["decisions"], before)

    def test_quote_inside_guard_is_not_available_to_decision(self):
        before = policy.evaluate(self.bundle)["decisions"][0]
        for role, s in self.bundle["quote_streams"].items():
            # At decision-1ms, but after the declared information cutoff.
            q = dict(
                s["quotes"][1],
                quote_id=role + "-guarded",
                receive_time_ms=999999,
                sequence=3,
                bid_usdt="1",
                ask_usdt="2",
            )
            s["quotes"].insert(2, q)
            for i, item in enumerate(s["quotes"]):
                item["sequence"] = i + 1
        self.assertEqual(policy.evaluate(self.bundle)["decisions"][0], before)

    def test_future_tape_and_endpoint_marks_cannot_change_actions(self):
        before = policy.evaluate(self.bundle)
        for row in self.bundle["economics"]["opportunities"]:
            row["endpoint_mid_usdt"] = "1000"
            row["events"] = []
        after = policy.evaluate(self.bundle)
        self.assertEqual(before["decisions"], after["decisions"])
        self.assertNotEqual(before["economics"], after["economics"])

    def test_local_policy_does_not_read_leader_prices(self):
        before = policy.evaluate(self.bundle)["decisions"]
        for q in self.bundle["quote_streams"]["leader"]["quotes"]:
            q["bid_usdt"], q["ask_usdt"] = "10", "11"
        after = policy.evaluate(self.bundle)["decisions"]
        self.assertEqual([d["local_action"] for d in before], [d["local_action"] for d in after])
        self.assertNotEqual(
            [d["candidate_action"] for d in before], [d["candidate_action"] for d in after]
        )

    def test_zero_augmented_weight_is_exact_local_ablation(self):
        self.bundle["policy_recipe"]["leader_gap_weight"] = "0"
        for local, candidate in self.actions(self.bundle):
            self.assertEqual(local, candidate)
        r = policy.evaluate(self.bundle)
        for s in r["economics"]["scenarios"]:
            self.assertEqual(s["comparisons"]["local"]["mean_incremental_bps"], 0)

    def test_bid_and_ask_use_opposite_adverse_direction(self):
        before = self.actions(self.bundle)
        for row in self.bundle["economics"]["opportunities"]:
            row["side"] = "ask" if row["side"] == "bid" else "bid"
        self.assertNotEqual(self.actions(self.bundle), before)
        self.assertEqual(self.actions(self.bundle)[0], ("KEEP", "KEEP"))

    def test_threshold_equality_cancels(self):
        self.bundle["policy_recipe"]["cancel_threshold_bps"] = "0.5"
        self.assertEqual(self.actions(self.bundle)[0][0], "CANCEL")

    def test_bps_rule_is_invariant_to_price_scale(self):
        before = policy.evaluate(self.bundle)["decisions"]
        for stream in self.bundle["quote_streams"].values():
            for q in stream["quotes"]:
                for field in ("bid_usdt", "ask_usdt"):
                    q[field] = str(policy.Decimal(q[field]) * 100)
        after = policy.evaluate(self.bundle)["decisions"]
        for a, b in zip(before, after):
            for field in (
                "local_return_bps",
                "leader_return_bps",
                "local_action",
                "candidate_action",
            ):
                self.assertEqual(a[field], b[field])

    def test_missing_leader_does_not_become_keep_or_drop_rows(self):
        self.bundle["quote_streams"]["leader"]["quotes"] = []
        r = policy.evaluate(self.bundle)
        self.assertEqual(r["status"], "BLOCKED_CAUSAL_FEATURES")
        self.assertEqual(r["total_opportunities"], 3)
        self.assertEqual(r["unavailable_decisions"], 3)
        self.assertIsNone(r["economics"])
        self.assertTrue(all(d["candidate_action"] is None for d in r["decisions"]))

    def test_single_stale_boundary_blocks_entire_comparison(self):
        self.bundle["quote_streams"]["leader"]["quotes"][0]["receive_time_ms"] -= 21
        r = policy.evaluate(self.bundle)
        self.assertEqual(r["unavailable_decisions"], 1)
        self.assertIsNone(r["economics"])
        self.assertEqual(len(r["decisions"]), 3)

    def test_boundary_age_limit_is_inclusive(self):
        self.bundle["quote_streams"]["leader"]["quotes"][0]["receive_time_ms"] -= 20
        self.assertEqual(policy.evaluate(self.bundle)["unavailable_decisions"], 0)

    def test_missing_start_cannot_use_future_quote(self):
        self.bundle["quote_streams"]["leader"]["quotes"].pop(0)
        r = policy.evaluate(self.bundle)
        self.assertEqual(r["decisions"][0]["status"], "UNAVAILABLE")
        self.assertIsNone(r["decisions"][0]["source_quotes"]["leader"]["start"])

    def test_explicit_sequence_reset_breaks_feature_window(self):
        quotes = self.bundle["quote_streams"]["local"]["quotes"]
        for q in quotes[1:]:
            q["segment_id"] = "after-reconnect"
        quotes[1]["sequence"] = 0
        r = policy.evaluate(self.bundle)
        self.assertEqual(r["unavailable_decisions"], 1)
        self.assertIn("local:DISCONTINUOUS_WINDOW", r["decisions"][0]["reasons"])
        self.assertIsNone(r["economics"])

    def test_unmarked_sequence_regression_is_integrity_failure(self):
        self.bundle["quote_streams"]["local"]["quotes"][1]["sequence"] = 0
        with self.assertRaises(ValueError):
            policy.evaluate(self.bundle)

    def test_clock_identity_and_market_cannot_be_substituted(self):
        for field, value in [
            ("clock_id", "different-clock"),
            ("market", "spot"),
            ("instrument", "BTC-USDT"),
            ("venue", "BYBIT"),
        ]:
            b = copy.deepcopy(self.bundle)
            b["quote_streams"]["local"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                policy.evaluate(b)

    def test_receipt_ties_and_source_id_duplicates_are_rejected(self):
        for field in ("receive_time_ms", "quote_id"):
            b = copy.deepcopy(self.bundle)
            q = b["quote_streams"]["local"]["quotes"]
            q[1][field] = q[0][field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                policy.evaluate(b)

    def test_segments_cannot_reappear_after_gap(self):
        q = self.bundle["quote_streams"]["local"]["quotes"]
        q[1]["segment_id"] = "second"
        with self.assertRaises(ValueError):
            policy.evaluate(self.bundle)

    def test_invalid_prices_and_recipe_are_rejected(self):
        for field, value in [
            ("window_ms", 0),
            ("receipt_guard_ms", 0),
            ("cancel_threshold_bps", "NaN"),
            ("cancel_threshold_bps", "0"),
            ("leader_gap_weight", "-1"),
            ("leader_gap_weight", True),
        ]:
            b = copy.deepcopy(self.bundle)
            b["policy_recipe"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                policy.evaluate(b)
        self.bundle["quote_streams"]["local"]["quotes"][0]["ask_usdt"] = "1"
        with self.assertRaises(ValueError):
            policy.evaluate(self.bundle)

    def test_actions_and_cutoff_cannot_be_supplied(self):
        for field, value in [
            ("local_action", "KEEP"),
            ("candidate_action", "CANCEL"),
            ("feature_cutoff_ms", 999950),
        ]:
            b = copy.deepcopy(self.bundle)
            b["economics"]["opportunities"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                policy.evaluate(b)

    def test_uncovered_economic_marks_still_block_value(self):
        self.bundle["economics"]["opportunities"][0]["endpoint_mid_usdt"] = None
        r = policy.evaluate(self.bundle)
        self.assertEqual(r["unavailable_decisions"], 0)
        self.assertEqual(r["economics"]["scenario_finding"], "INSUFFICIENT_EVIDENCE")
        self.assertIsNone(r["economics"]["incremental_scenario_envelope_bps"])

    def test_missing_features_do_not_hide_invalid_economic_schema(self):
        self.bundle["quote_streams"]["leader"]["quotes"] = []
        self.bundle["economics"]["opportunities"][0]["requested_qty_btc"] = "NaN"
        with self.assertRaises(ValueError):
            policy.evaluate(self.bundle)

    def test_no_authenticity_inference_or_deployment_claim(self):
        r = policy.evaluate(self.bundle)
        for field in (
            "economic_value_established",
            "source_authenticity_established",
            "clock_alignment_verified",
            "models_fitted",
            "statistical_inference_performed",
            "formal_conclusion_authorized",
            "deployment_authorized",
        ):
            self.assertIs(r[field], False)
        self.assertEqual(r["new_observations_acquired"], 0)
        self.assertEqual(r["orders_submitted"], 0)

    def test_run_verify_and_reindexed_render_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            r = policy.run(policy.EXAMPLE, out)
            self.assertEqual(policy.verify(out, policy.EXAMPLE), r)
            (out / "report.md").write_text("Altered conclusion")
            (out / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                )
            )
            with self.assertRaises(ValueError):
                policy.verify(out, policy.EXAMPLE)

    def test_input_and_calculation_tampering_fail_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.json"
            source.write_bytes(policy.EXAMPLE.read_bytes())
            out = Path(tmp) / "run"
            policy.run(source, out)
            source.write_bytes(source.read_bytes() + b" ")
            with self.assertRaises(ValueError):
                policy.verify(out, source)
            source.write_bytes(policy.EXAMPLE.read_bytes())
            r = json.loads((out / "result.json").read_text())
            r["decisions"][0]["local_action"] = "CANCEL"
            (out / "result.json").write_bytes(core.encoded(r))
            (out / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                )
            )
            with self.assertRaises(ValueError):
                policy.verify(out, source)

    def test_non_synthetic_outputs_stay_private(self):
        self.bundle["economics"]["evidence_kind"] = "user_supplied_counterfactual"
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.json"
            source.write_bytes(core.encoded(self.bundle))
            with self.assertRaises(ValueError):
                policy.run(source, core.ROOT / "reports" / "not-created-causal-maker")
            r = policy.run(source, Path(tmp) / "run")
            self.assertEqual(r["status"], "CONDITIONAL_CAUSAL_POLICY_REPLAY")
            self.assertFalse(r["economic_value_established"])


if __name__ == "__main__":
    unittest.main()

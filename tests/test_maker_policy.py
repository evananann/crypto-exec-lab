"""Economic accounting, paired worlds, missingness and source-bound replay."""

import copy
import json
from pathlib import Path
import tempfile
import unittest

from research.bot import core, maker_policy as policy


def overwrite(path, value):
    path.write_bytes(core.encoded(value))


class MakerPolicyTests(unittest.TestCase):
    def setUp(self):
        self.bundle = json.loads(policy.EXAMPLE.read_text())

    def single(self, index=0):
        b = copy.deepcopy(self.bundle)
        b["scenarios"] = b["scenarios"][:1]
        b["opportunities"] = [b["opportunities"][index]]
        b["opportunities"][0]["decision_time_ms"] = b["calendar"]["start_ms"]
        b["opportunities"][0]["feature_cutoff_ms"] = b["calendar"]["start_ms"] - 1
        b["calendar"]["end_ms"] = b["calendar"]["start_ms"] + b["calendar"]["grid_ms"]
        return b

    def comparison(self, b, control="local"):
        return policy.evaluate(b)["scenarios"][0]["comparisons"][control]

    def test_retained_publication_reproduces(self):
        result = policy.verify(policy.PUBLICATION / "synthetic-run", policy.EXAMPLE)
        self.assertEqual(result["scenario_finding"], "ASSUMPTION_SENSITIVE")

    def test_retains_opposing_worlds_and_both_controls(self):
        r = policy.evaluate(self.bundle)
        self.assertEqual(r["scenario_finding"], "ASSUMPTION_SENSITIVE")
        self.assertEqual(len(r["scenarios"]), 3)
        self.assertAlmostEqual(
            r["scenarios"][0]["comparisons"]["local"]["mean_incremental_bps"], 23 / 6
        )
        self.assertAlmostEqual(
            r["scenarios"][0]["comparisons"]["always_keep"]["mean_incremental_bps"], 11 / 3
        )
        self.assertAlmostEqual(
            r["scenarios"][2]["comparisons"]["local"]["mean_incremental_bps"], -1 / 6
        )
        for c, envelope in r["incremental_scenario_envelope_bps"].items():
            values = [w["comparisons"][c]["mean_incremental_bps"] for w in r["scenarios"]]
            self.assertEqual(envelope, dict(lower=min(values), upper=max(values)))

    def test_avoided_adverse_fill_minus_request_cost(self):
        c = self.comparison(self.single())
        self.assertAlmostEqual(c["attribution"]["avoided_adverse_bps"], 21)
        self.assertEqual(c["attribution"]["missed_profitable_bps"], 0)
        self.assertAlmostEqual(c["mean_incremental_bps"], 20.5)

    def test_missed_profitable_fill_is_a_loss(self):
        c = self.comparison(self.single(1))
        self.assertAlmostEqual(c["attribution"]["missed_profitable_bps"], -9)
        self.assertAlmostEqual(c["mean_incremental_bps"], -9.5)

    def test_ineffective_cancel_still_pays_request_cost(self):
        b = self.single()
        b["scenarios"][0]["effective_cancel_delay_ms"] = None
        self.assertAlmostEqual(self.comparison(b)["mean_incremental_bps"], -0.5)

    def test_partial_fill_before_cancel_retains_adverse_inventory(self):
        b = self.single(2)
        c = self.comparison(b)
        self.assertAlmostEqual(c["mean_incremental_bps"], 0.5)
        b["scenarios"][0]["effective_cancel_delay_ms"] = 0
        self.assertAlmostEqual(self.comparison(b)["mean_incremental_bps"], -5)

    def test_shared_actions_have_exact_zero_increment(self):
        for row in self.bundle["opportunities"]:
            row["candidate_action"] = row["local_action"]
        r = policy.evaluate(self.bundle)
        for world in r["scenarios"]:
            self.assertEqual(world["comparisons"]["local"]["mean_incremental_bps"], 0)

    def test_decomposition_conserves_paired_difference(self):
        for w in policy.evaluate(self.bundle)["scenarios"]:
            for c in w["comparisons"].values():
                self.assertAlmostEqual(sum(c["attribution"].values()), c["mean_incremental_bps"])

    def test_positive_synthetic_example_never_establishes_value(self):
        r = policy.evaluate(self.single())
        self.assertEqual(r["scenario_finding"], "POSITIVE_ON_SUPPLIED_SCENARIOS_ONLY")
        self.assertEqual(r["status"], "SYNTHETIC_MECHANICS_ONLY")
        for key in (
            "models_fitted",
            "statistical_inference_performed",
            "identified_bounds_established",
            "economic_value_established",
            "formal_conclusion_authorized",
            "deployment_authorized",
        ):
            self.assertIs(r[key], False)
        self.assertEqual(r["new_observations_acquired"], 0)
        self.assertEqual(r["orders_submitted"], 0)

    def test_supplied_data_does_not_become_an_empirical_conclusion(self):
        b = self.single()
        b["evidence_kind"] = "user_supplied_counterfactual"
        r = policy.evaluate(b)
        self.assertEqual(r["status"], "CONDITIONAL_SCENARIO_EVALUATION")
        self.assertFalse(r["economic_value_established"])

    def test_missingness_blocks_all_aggregate_worlds(self):
        for field, value in [
            ("endpoint_mid_usdt", None),
            ("coverage_end_offset_ms", 999),
            ("endpoint_quote_age_ms", 501),
            ("endpoint_quote_age_ms", None),
            ("coverage_end_offset_ms", None),
        ]:
            with self.subTest(field=field, value=value):
                b = copy.deepcopy(self.bundle)
                b["opportunities"][0][field] = value
                r = policy.evaluate(b)
                self.assertEqual(r["total_opportunities"], 3)
                self.assertEqual(r["missing_valuation_opportunities"], 1)
                self.assertEqual(r["scenario_finding"], "INSUFFICIENT_EVIDENCE")
                self.assertIsNone(r["incremental_scenario_envelope_bps"])
                for w in r["scenarios"]:
                    self.assertIsNone(w["comparisons"])
                    self.assertIsNone(w["policy_mean_marked_utility_bps"])

    def test_no_fill_is_zero_when_tape_is_covered(self):
        b = self.single()
        b["opportunities"][0]["events"] = []
        b["opportunities"][0]["candidate_action"] = "KEEP"
        self.assertEqual(self.comparison(b)["mean_incremental_bps"], 0)

    def test_tie_conventions_change_cancel_race(self):
        b = self.single()
        b["scenarios"][0]["effective_cancel_delay_ms"] = 20
        self.assertAlmostEqual(self.comparison(b)["mean_incremental_bps"], -0.5)
        b["scenarios"][0]["trade_before_cancel"] = False
        self.assertAlmostEqual(self.comparison(b)["mean_incremental_bps"], 20.5)

    def test_signed_maker_rebate(self):
        b = self.single()
        b["scenarios"][0]["maker_fee_bps_charge"] = "-1"
        self.assertAlmostEqual(self.comparison(b)["mean_incremental_bps"], 18.5)

    def test_queue_cancellation_assumptions_apply_to_both_policies(self):
        b = self.single()
        s = b["scenarios"][0]
        s["queue_ahead_fraction"] = "1"
        self.assertAlmostEqual(self.comparison(b)["mean_incremental_bps"], 10)
        b["opportunities"][0]["events"].insert(
            0,
            dict(
                kind="queue_cancel",
                local_ts=1,
                price="100",
                quantity_btc="1",
                quantity_unit="BTC",
                side="bid",
            ),
        )
        s["cancellation_ahead_fraction"] = "1"
        self.assertAlmostEqual(self.comparison(b)["mean_incremental_bps"], 20.5)

    def test_normalizes_by_requested_not_filled_notional(self):
        b = self.single()
        row = b["opportunities"][0]
        row["requested_qty_btc"] = "2"
        row["events"][0]["quantity_btc"] = "1"
        self.assertAlmostEqual(self.comparison(b)["mean_incremental_bps"], 10)

    def test_decimal_price_levels_cannot_collapse_into_same_float(self):
        b = self.single()
        b["opportunities"][0]["quoted_price_usdt"] = "999999999999.999999999999"
        b["opportunities"][0]["events"][0]["price"] = "1000000000000"
        with self.assertRaises(ValueError):
            policy.evaluate(b)

    def test_price_through_does_not_invent_sweep_allocation(self):
        b = self.single()
        b["opportunities"][0]["events"][0]["price"] = "99"
        self.assertAlmostEqual(self.comparison(b)["mean_incremental_bps"], -0.5)

    def test_higher_hurdle_does_not_drop_failed_worlds(self):
        b = self.single()
        b["minimum_incremental_bps"] = "100"
        self.assertEqual(
            policy.evaluate(b)["scenario_finding"], "NO_SUPPLIED_SCENARIO_CLEARS_BOTH_CONTROLS"
        )

    def test_rejects_unpaired_calendar_and_future_features(self):
        for mutation in ("duplicate", "missing", "regressing", "future"):
            b = copy.deepcopy(self.bundle)
            if mutation == "duplicate":
                b["opportunities"][1]["opportunity_id"] = b["opportunities"][0]["opportunity_id"]
            elif mutation == "missing":
                b["opportunities"].pop()
            elif mutation == "regressing":
                b["opportunities"].reverse()
            else:
                b["opportunities"][0]["feature_cutoff_ms"] += 2
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                policy.evaluate(b)

    def test_rejects_invalid_schema_numbers_tape_and_units(self):
        changes = [
            ("requested_qty_btc", "NaN"),
            ("requested_qty_btc", "0"),
            ("requested_qty_btc", True),
            ("quoted_price_usdt", "-1"),
            ("local_action", "SELL"),
            ("endpoint_quote_age_ms", -1),
            ("events", [None]),
        ]
        for field, value in changes:
            b = self.single()
            b["opportunities"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                policy.evaluate(b)
        for field, value in [
            ("kind", "bbo"),
            ("quantity_unit", "contracts"),
            ("quantity_btc", "inf"),
            ("local_ts", 1001),
            ("aggressor", "unknown"),
        ]:
            b = self.single()
            b["opportunities"][0]["events"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                policy.evaluate(b)

    def test_separate_instrument_identity(self):
        b = self.single()
        b["instrument"] = "BTC-USDT"
        self.assertEqual(policy.evaluate(b)["instrument"], "BTC-USDT")
        b["opportunities"][0]["instrument"] = "BTC-USDT-SWAP"
        with self.assertRaises(ValueError):
            policy.evaluate(b)

    def test_run_verify_and_reindexed_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            r = policy.run(policy.EXAMPLE, out)
            self.assertEqual(policy.verify(out, policy.EXAMPLE), r)
            for name in ("result.json", "report.md", "report.html", "started.json"):
                with self.subTest(name=name):
                    original = (out / name).read_bytes()
                    (out / name).write_bytes(original + b" ")
                    # Reindexing cannot hide altered calculations or source/render bindings.
                    overwrite(
                        out / "checksums.json",
                        {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"},
                    )
                    if name in ("result.json", "started.json"):
                        value = json.loads(original)
                        value["tampered"] = True
                        overwrite(out / name, value)
                        overwrite(
                            out / "checksums.json",
                            {
                                p.name: core.sha(p)
                                for p in out.iterdir()
                                if p.name != "checksums.json"
                            },
                        )
                    with self.assertRaises(ValueError):
                        policy.verify(out, policy.EXAMPLE)
                    (out / name).write_bytes(original)
                overwrite(
                    out / "checksums.json",
                    {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"},
                )

    def test_source_changes_fail_even_with_same_economic_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.json"
            source.write_bytes(policy.EXAMPLE.read_bytes())
            out = Path(tmp) / "run"
            policy.run(source, out)
            source.write_bytes(source.read_bytes() + b" ")
            with self.assertRaises(ValueError):
                policy.verify(out, source)

    def test_invalid_input_retains_blocked_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "bad.json"
            source.write_text("{}")
            out = Path(tmp) / "run"
            r = policy.run(source, out)
            self.assertEqual(r["status"], "BLOCKED_INTEGRITY")
            self.assertFalse(r["economic_value_established"])
            self.assertIn("no partial aggregate", (out / "report.md").read_text())

    def test_observed_sources_cannot_be_published_accidentally(self):
        b = self.single()
        b["evidence_kind"] = "user_supplied_counterfactual"
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.json"
            source.write_text(json.dumps(b))
            with self.assertRaises(ValueError):
                policy.run(source, core.ROOT / "reports" / "not-created-maker-policy")


if __name__ == "__main__":
    unittest.main()

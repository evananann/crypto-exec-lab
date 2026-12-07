"""Economic latency contrasts must reconcile on one denominator and retain the full grid."""

import copy
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, latency_value as value


class LatencyValueTests(unittest.TestCase):
    def setUp(self):
        self.source = core.strict_json((value.frontier.SOURCE / "analysis.json").read_bytes())

    def test_verified_primary_finding_and_exact_component_bridge(self):
        r = value.build()
        p = r["primary"]
        self.assertEqual(r["conditional_finding"], "ZERO_DELAY_STILL_BELOW_QUOTED_HURDLE")
        self.assertAlmostEqual(p["reference_net_signal_mid_bps"], -9.739638306490786)
        self.assertAlmostEqual(p["zero_delay_net_signal_mid_bps"], -9.412083673369072)
        self.assertAlmostEqual(p["difference_signal_mid_bps"], 0.3275546331217143)
        self.assertAlmostEqual(
            math.fsum(p["contributions_signal_mid_bps"].values()), p["difference_signal_mid_bps"]
        )
        self.assertNotAlmostEqual(
            p["difference_signal_mid_bps"], p["contributions_signal_mid_bps"]["latency_drag_saving"]
        )
        self.assertLess(p["contributions_signal_mid_bps"]["entry_spread_saving"], 0)
        self.assertLess(p["contributions_signal_mid_bps"]["entry_fee_saving"], 0)
        self.assertAlmostEqual(p["zero_delay_break_even_fee_bps_per_fill"], 0.29396551919627584)
        self.assertEqual(
            r["original_scientific_conclusion"], self.source["original_scientific_conclusion"]
        )

    def test_all_cells_phases_dates_and_exclusions_remain_visible(self):
        r = value.derive(self.source)
        self.assertEqual(set(r["phases"]), {"development", "holdout", "full"})
        for name, p in r["phases"].items():
            self.assertEqual(len(p["all_original_cells"]), 24)
            self.assertEqual(
                {(c["delay_ms"], c["fee_bps_per_fill"]) for c in p["all_original_cells"]},
                {(d, f) for d in value.DELAYS for f in value.FEES},
            )
            self.assertEqual(len(p["fixed_contrasts"]), 4)
            self.assertEqual(p["status_counts"], self.source["phases"][name]["status_counts"])
            for contrast in p["fixed_contrasts"]:
                daily = contrast["daily_paired_differences"]
                self.assertEqual(len(daily), p["observed_dates"])
                self.assertAlmostEqual(
                    value.mean(d["difference_signal_mid_bps"] for d in daily),
                    contrast["difference_signal_mid_bps"],
                )
        self.assertEqual(
            (
                r["phases"]["full"]["available_slots"],
                r["phases"]["full"]["planned_slots"],
                r["phases"]["full"]["observed_dates"],
                r["phases"]["full"]["overlapping_signals"],
            ),
            (22, 56, 21, 11441),
        )

    def test_entry_notional_return_cannot_be_substituted_into_waterfall(self):
        p = self.source["phases"]["full"]
        cell = p["cells"]["50/5"]
        cell["equal_day_mean"][value.METRIC] = cell["equal_day_mean"][
            "roundtrip_entry_notional_bps"
        ]
        with self.assertRaises(ValueError):
            value.phase_result(p)

    def test_daily_component_change_cannot_hide_behind_unchanged_aggregate(self):
        p = self.source["phases"]["full"]
        day = next(iter(p["cells"]["0/5"]["daily_values"]))
        p["cells"]["0/5"]["daily_values"][day]["entry_spread"] += 1
        with self.assertRaises(ValueError):
            value.phase_result(p)

    def test_daily_paired_calendars_cannot_be_dropped_or_shifted(self):
        p = self.source["phases"]["full"]
        days = p["cells"]["0/5"]["daily_values"]
        del days[next(iter(days))]
        with self.assertRaises(ValueError):
            value.phase_result(p)

    def test_fee_label_cannot_change_price_components(self):
        p = self.source["phases"]["full"]
        # Shift all delays consistently at fee 5, keeping each cell's bridge valid.
        # Cross-delay checks alone would miss this illegal fee-dependent price move.
        for delay in value.DELAYS:
            cell = p["cells"][f"{delay}/5"]
            for row in [cell["equal_day_mean"], *cell["daily_values"].values()]:
                row["gross_mid_move"] += 0.1
                row[value.METRIC] += 0.1
        with self.assertRaises(ValueError):
            value.phase_result(p)

    def test_zero_delay_and_fee_scaling_are_mechanical_checks(self):
        for field in ("latency_drag", "entry_fee"):
            p = copy.deepcopy(self.source["phases"]["full"])
            cell = p["cells"]["0/5"]
            for row in [cell["equal_day_mean"], *cell["daily_values"].values()]:
                row[field] += 0.01
                row[value.METRIC] -= 0.01
            with self.subTest(field=field), self.assertRaises(ValueError):
                value.phase_result(p)

    def test_all_nonfinite_boolean_and_missing_scenarios_fail_closed(self):
        for mutation in ("nan", "bool", "cell", "count"):
            p = copy.deepcopy(self.source["phases"]["full"])
            if mutation == "nan":
                p["cells"]["0/5"]["equal_day_mean"]["gross_mid_move"] = float("nan")
            elif mutation == "bool":
                p["cells"]["0/5"]["equal_day_mean"]["entry_fee"] = True
            elif mutation == "cell":
                del p["cells"]["25/3"]
            else:
                p["occupied_days"] = True
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                value.phase_result(p)

    def test_protocol_quantity_horizon_delays_and_fees_are_fixed(self):
        for field, changed in [
            ("quantity_btc", "0.01"),
            ("exit_horizon_from_signal_ms", 5000),
            ("maximum_quote_age_ms", 20),
            ("trigger_usd", 3),
            ("delays_ms", [0, 50]),
            ("fees_bps_per_side", [0, 5]),
        ]:
            source = copy.deepcopy(self.source)
            source["protocol"][field] = changed
            with self.subTest(field=field), self.assertRaises(ValueError):
                value.derive(source)

    def test_scope_does_not_authorize_empirical_advancement_or_new_trades(self):
        r = value.derive(self.source)
        for flag in (
            "models_fitted",
            "statistical_inference_performed",
            "population_latency_effect_established",
            "execution_validated",
            "candidate_selected",
            "formal_conclusion_authorized",
            "deployment_authorized",
        ):
            self.assertFalse(r[flag])
        self.assertTrue(r["historical_holdout_already_inspected"])
        self.assertEqual(r["new_observations"], 0)
        self.assertEqual(r["orders_submitted"], 0)
        self.assertEqual(r["retained_trading_decision"], "DO_NOT_DEPLOY")
        before = copy.deepcopy(self.source)
        value.derive(self.source)
        self.assertEqual(before, self.source)

    def test_positive_quoted_scenario_does_not_become_deployment_or_wrong_narrative(self):
        r = value.derive(self.source)
        self.assertGreater(
            r["phases"]["full"]["fixed_contrasts"][0]["zero_delay_net_signal_mid_bps"], 0
        )
        r["conditional_finding"] = "ZERO_DELAY_QUOTED_SURPLUS_ONLY"
        r["primary"]["zero_delay_net_signal_mid_bps"] = 1.0
        text = value.render(r)[0]
        self.assertIn("does not establish executable economic value", text)
        self.assertNotIn("Faster engineering alone does not fix", text)
        self.assertFalse(r["deployment_authorized"])


class LatencyValueArtifactTests(unittest.TestCase):
    def test_export_verify_and_reindexed_promotion_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report"
            r = value.write(out)
            self.assertEqual(r, value.verify(out))
            r["retained_trading_decision"] = "DEPLOY"
            (out / "result.json").write_bytes(core.encoded(r))
            (out / "checksums.json").write_bytes(
                core.encoded({name: core.sha(out / name) for name in value.CONTENT})
            )
            with self.assertRaises(ValueError):
                value.verify(out)

    def test_reindexed_rendered_report_extra_files_and_symlinks_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report"
            value.write(out)
            (out / "report.html").write_text("edited")
            (out / "checksums.json").write_bytes(
                core.encoded({name: core.sha(out / name) for name in value.CONTENT})
            )
            with self.assertRaises(ValueError):
                value.verify(out)
            (out / "extra").write_text("unknown")
            with self.assertRaises(ValueError):
                value.verify(out)
            link = Path(tmp) / "link"
            link.symlink_to(out, target_is_directory=True)
            with self.assertRaises(ValueError):
                value.verify(link)
        with self.assertRaises(ValueError):
            value.write(value.frontier.SOURCE / "not-created")

    def test_publication_changes_during_verification_block_output(self):
        original = value.frontier.published

        def changed():
            r = original()
            r["source_analysis_sha256"] = "0" * 64
            return r

        with (
            patch.object(value.frontier, "published", side_effect=changed),
            self.assertRaises(ValueError),
        ):
            value.build()

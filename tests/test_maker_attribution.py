"""Mode contribution conservation, missingness and source replay regression tests."""

import copy
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, maker_economics as bridge, maker_attribution as attribution


class ModeAttributionTests(unittest.TestCase):
    def setUp(self):
        self.bundle = core.strict_json(bridge.EXAMPLE.read_bytes())

    def result(self):
        return attribution.attribute(self.bundle, bridge.evaluate(self.bundle))

    def test_all_modes_and_both_controls_conserve_source_means(self):
        result = self.result()
        self.assertEqual(result["total_opportunities"], 5)
        for w in result["scenarios"]:
            self.assertEqual(sum(g["opportunities"] for g in w["groups"]), 5)
            self.assertEqual([g["mode"] for g in w["groups"]], list(attribution.MODES))
            for c in attribution.CONTROLS:
                self.assertAlmostEqual(
                    math.fsum(
                        g["controls"][c]["contribution_bps_per_all_opportunities"]
                        for g in w["groups"]
                    ),
                    w["reconciled_incremental_bps"][c],
                )
                for g in w["groups"]:
                    v = g["controls"][c]
                    self.assertAlmostEqual(
                        math.fsum(v["component_contributions_bps"].values()),
                        v["contribution_bps_per_all_opportunities"],
                    )
                    if g["opportunities"]:
                        self.assertAlmostEqual(
                            v["within_mode_mean_bps"] * g["opportunities"] / 5,
                            v["contribution_bps_per_all_opportunities"],
                        )

    def test_shared_missing_state_protection_is_not_binance_increment(self):
        r = self.result()
        for w in r["scenarios"]:
            for g in w["groups"]:
                if g["mode"] != "CROSS_VENUE_AVAILABLE":
                    self.assertEqual(g["action_disagreements"], 0)
                    self.assertEqual(
                        g["controls"]["local"]["contribution_bps_per_all_opportunities"], 0
                    )
        self.assertTrue(
            any(
                g["controls"]["always_keep"]["contribution_bps_per_all_opportunities"] != 0
                for w in r["scenarios"]
                for g in w["groups"]
                if g["mode"] == "LOCAL_RISK_CANCEL"
            )
        )

    def test_missing_valuation_is_unknown_without_erasing_other_groups(self):
        self.bundle["economics"]["opportunities"][0]["endpoint_mid_usdt"] = None
        r = self.result()
        for w in r["scenarios"]:
            self.assertIsNone(w["reconciled_incremental_bps"]["local"])
            self.assertEqual(sum(g["missing_valuations"] for g in w["groups"]), 1)
            self.assertTrue(
                any(
                    g["controls"]["local"]["contribution_bps_per_all_opportunities"] is not None
                    for g in w["groups"]
                    if not g["missing_valuations"]
                )
            )
        self.assertEqual(r["research_screen"]["incremental_screen"], "NOT_ESTIMABLE")

    def test_empty_mode_has_zero_contribution_but_no_within_mode_mean(self):
        rows = self.bundle["economics"]["opportunities"]
        self.bundle["economics"]["opportunities"] = rows[:1]
        cal = self.bundle["economics"]["calendar"]
        cal["end_ms"] = cal["start_ms"] + cal["grid_ms"]
        r = self.result()
        for w in r["scenarios"]:
            for g in w["groups"]:
                if g["opportunities"] == 0:
                    for c in attribution.CONTROLS:
                        self.assertEqual(
                            g["controls"][c]["contribution_bps_per_all_opportunities"], 0
                        )
                        self.assertIsNone(g["controls"][c]["within_mode_mean_bps"])

    def test_parent_mismatch_is_rejected(self):
        parent = bridge.evaluate(self.bundle)
        parent["economics"]["scenarios"][0]["comparisons"]["local"]["mean_incremental_bps"] += 1
        with self.assertRaises(ValueError):
            attribution.attribute(self.bundle, parent)

    def test_duplicate_or_changed_opportunity_identity_is_rejected(self):
        parent = bridge.evaluate(self.bundle)
        parent["decisions"][0]["opportunity_id"] = "different"
        with self.assertRaises(ValueError):
            attribution.attribute(self.bundle, parent)

    def test_inputs_are_not_mutated(self):
        before = copy.deepcopy(self.bundle)
        r = self.result()
        self.assertEqual(self.bundle, before)
        self.assertFalse(r["inference_performed"])
        self.assertEqual(r["orders_submitted"], 0)
        self.assertFalse(r["research_screen"]["deployment_authorized"])

    def test_roundtrip_and_reindexed_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            r = attribution.run(out)
            self.assertEqual(attribution.verify(out), r)
            path = out / "result.json"
            r["scenarios"][0]["groups"][0]["opportunities"] += 1
            path.write_bytes(core.encoded(r))
            (out / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                )
            )
            with self.assertRaises(ValueError):
                attribution.verify(out)

    def test_render_tampering_and_extra_files_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            attribution.run(out)
            (out / "report.html").write_text("unverified")
            with self.assertRaises(ValueError):
                attribution.verify(out)
            (out / "extra").write_text("unexpected")
            with self.assertRaises(ValueError):
                attribution.verify(out)

    def test_output_cannot_pollute_source_and_requires_fresh_directory(self):
        with self.assertRaises(ValueError):
            attribution.run(bridge.PUBLICATION / "run/attribution")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileExistsError):
                attribution.run(Path(tmp))

    def test_observed_counterfactual_never_becomes_empirical_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.bundle["economics"]["evidence_kind"] = "user_supplied_counterfactual"
            path = Path(tmp) / "input.json"
            path.write_bytes(core.encoded(self.bundle))
            source = Path(tmp) / "source"
            bridge.run(path, source)
            with self.assertRaises(ValueError):
                attribution.run(core.ROOT / "reports/not-created-mode-attribution", source, path)
            out = Path(tmp) / "out"
            r = attribution.run(out, source, path)
            self.assertEqual(r["evidence_kind"], "user_supplied_counterfactual")
            self.assertEqual(attribution.verify(out, source, path), r)
            self.assertFalse(r["research_screen"]["economic_value_established"])

    def test_cli_rejects_ignored_source_and_conflicting_modes(self):
        for args in (
            ["--published", "--bundle", "/not-read"],
            ["--out", "/not-created", "--bundle", str(bridge.EXAMPLE)],
        ):
            with patch("sys.argv", ["maker_attribution", *args]), patch("sys.stdout"):
                self.assertEqual(attribution.main(), 2)

    def test_publication_reproduces(self):
        self.assertEqual(attribution.published()["status"], "CONDITIONAL_MODE_ATTRIBUTION")


if __name__ == "__main__":
    unittest.main()

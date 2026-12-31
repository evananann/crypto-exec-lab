"""Exact receipt geometry, causal input isolation and pinned complete budgets."""

from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from research.marketdata import phase_eligibility as d, phase_eligibility_report as report


def example(old=12_000_000, new=15_000_000, phases=None, step=100_000_000):
    phases = [2_000_000] * 8 if phases is None else phases
    base = 1_000_000_000_000
    window = base - 32_000_000_000
    cutoff = base + 2_000_000_000
    frozen = cutoff + 1
    activation = (frozen + 250_000_000 - window + d.INTERVAL - 1) // d.INTERVAL
    selected = [
        dict(
            frame_id=i + 1,
            received_ns=base + i * step + phase,
            phase_ns=(base + i * step + phase) % d.INTERVAL,
        )
        for i, phase in enumerate(phases)
    ]
    proposal = dict(
        result=dict(
            status="OK", earliest_ns=base, cutoff_ns=cutoff, calibration=dict(selected=selected)
        ),
        calculation_started_ns=cutoff,
        frozen_at_ns=frozen,
        new_offset_ns=(new - window) % d.INTERVAL,
        activation_bucket=activation,
        activation_ns=window + activation * d.INTERVAL,
    )
    return proposal, dict(window_start_ns=window, initial_offset_ns=(old - window) % d.INTERVAL)


class GeometryTests(unittest.TestCase):
    def test_nonzero_shift_can_have_saturated_identical_mask(self):
        p, s = example()
        g = d.geometry(p, s)
        self.assertNotEqual(g["signed_shortest_phase_shift_ns"], 0)
        self.assertTrue(g["frozen_saturated"])
        self.assertEqual(g["category"], "ZERO_IDENTICAL_HIT_MASK")
        self.assertEqual(g["full_post_forecast"], [0, 1])

    def test_partial_plateau_and_cancellation_are_distinguished(self):
        p, s = example(phases=[2_000_000, 32_000_000] * 4)
        g = d.geometry(p, s)
        self.assertFalse(g["frozen_saturated"])
        self.assertEqual(g["transitions"]["BOTH_OUTSIDE"], 4)
        self.assertEqual(g["category"], "ZERO_IDENTICAL_HIT_MASK")
        p, s = example(new=32_000_000, phases=[2_000_000, 22_000_000] * 4)
        g = d.geometry(p, s)
        self.assertEqual(g["category"], "ZERO_CANCELLED_HIT_CHANGES")
        self.assertEqual(g["transitions"]["GAINED"], 4)
        self.assertEqual(g["transitions"]["LOST"], 4)

    def test_negative_and_positive_signs_follow_net_hits(self):
        for old, new, sign in ((40_000_000, 12_000_000, 1), (12_000_000, 40_000_000, -1)):
            p, s = example(old, new)
            g = d.geometry(p, s)
            self.assertEqual((g["net_hits"] > 0) - (g["net_hits"] < 0), sign)
            self.assertEqual(
                Fraction(*g["full_post_forecast"]),
                Fraction(*g["rate"])
                * Fraction(g["net_hits"], g["selected_receipts"])
                * g["active_post_buckets"],
            )

    def test_strict_zero_age_and_inclusive_twenty_ms_boundary(self):
        p, s = example(old=2_000_000, new=22_000_000)
        g = d.geometry(p, s)
        self.assertEqual(g["hit_counts"], dict(frozen=0, recalibrated=8))
        self.assertTrue(
            all(
                x["circular_age_ns"] == dict(frozen=0, recalibrated=20_000_000)
                for x in g["receipts"]
            )
        )

    def test_circular_wrap_uses_exact_integer_age(self):
        p, s = example(old=5_000_000, new=15_000_000, phases=[45_000_000] * 8)
        g = d.geometry(p, s)
        self.assertTrue(
            all(
                x["circular_age_ns"] == dict(frozen=10_000_000, recalibrated=20_000_000)
                for x in g["receipts"]
            )
        )
        self.assertEqual(g["net_hits"], 0)

    def test_rate_cap_is_explicit_and_never_a_zero_factor(self):
        p, s = example(old=40_000_000, new=12_000_000, phases=[0] * 8, step=1_000_000)
        g = d.geometry(p, s)
        self.assertTrue(g["rate_cap_engaged"])
        self.assertEqual(g["rate"], [1, 1])
        self.assertGreater(g["net_hits"], 0)

    def test_later_outcomes_cannot_change_geometry(self):
        p, s = example()
        a = d.geometry(p, s)
        q = deepcopy(p)
        q.update(future_ready=999, actual_activation=False, deadline_misses=999)
        self.assertEqual(d.geometry(q, s), a)

    def test_unavailable_and_noncausal_prefixes_are_not_invented_zeros(self):
        p, s = example()
        p["result"]["status"] = "FAILED"
        g = d.geometry(p, s)
        self.assertEqual(g["status"], "UNAVAILABLE")
        self.assertNotIn("full_post_forecast", g)
        for bad in ("future", "duplicate", "phase"):
            p, s = example()
            rows = p["result"]["calibration"]["selected"]
            if bad == "future":
                rows[-1]["received_ns"] = p["result"]["cutoff_ns"]
            elif bad == "duplicate":
                rows[-1]["frame_id"] = rows[-2]["frame_id"]
            else:
                rows[-1]["phase_ns"] += 1
            with self.assertRaises(ValueError):
                d.geometry(p, s)


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(
            report, "render", side_effect=AssertionError("No plot rendering in verify")
        ):
            cls.result = report.verify(report.PUBLICATION)
        cls.sessions = [
            json.loads(x) for x in (report.PUBLICATION / "sessions.jsonl").read_text().splitlines()
        ]
        cls.receipts = [
            json.loads(x) for x in (report.PUBLICATION / "receipts.jsonl").read_text().splitlines()
        ]
        cls.slots = report.artifacts.read_compressed(
            report.PUBLICATION / "slot-audit.jsonl.gz", 21600
        )

    def test_all_eighteen_prefixes_explain_all_abstentions(self):
        r = self.result
        self.assertEqual(r["available_prefixes"], 18)
        self.assertEqual(
            r["categories"],
            dict(NEGATIVE_NET_HITS=2, POSITIVE_NET_HITS=2, ZERO_IDENTICAL_HIT_MASK=14),
        )
        self.assertEqual((r["zero_saturated"], r["zero_partial"]), (5, 9))
        self.assertEqual(r["nonzero_phase_shifts"], 18)
        self.assertEqual(r["rate_cap_engaged_sessions"], 0)
        self.assertEqual(r["reference_policy_screen"]["status"], "INCONCLUSIVE")
        self.assertEqual(r["reference_policy_screen"]["batches"][0]["guarded_activations"], 0)

    def test_all_slot_statuses_and_proxy_weights_are_retained(self):
        old = d.previous.artifacts.read_compressed(
            d.previous.PUBLICATION / "slot-audit.jsonl.gz", 21600
        )
        self.assertEqual(len(self.slots), 21600)
        for i, (new, prior) in enumerate(zip(self.slots, old)):
            self.assertEqual({k: new[k] for k in prior}, prior)
            self.assertEqual(new["session"], i // 1200)
            self.assertEqual(new["slot"], i % 1200)
            g = self.sessions[new["session"]]["geometry"]
            exact = Fraction(*new["exact_predicted_increment"])
            self.assertEqual(
                exact,
                Fraction(0)
                if new["slot"] < g["activation_bucket"]
                else Fraction(*g["per_active_bucket"]),
            )
        self.assertEqual(self.result["observer_decisions"], 64800)
        self.assertEqual(self.result["post_slots_per_policy"], 10800)

    def test_receipt_transitions_and_rational_factors_conserve_forecast(self):
        for s in self.sessions:
            g = s["geometry"]
            rows = [x for x in self.receipts if x["session"] == s["session"]]
            self.assertEqual(len(rows), g["selected_receipts"])
            self.assertEqual(sum(g["transitions"].values()), len(rows))
            self.assertEqual(g["net_hits"], g["transitions"]["GAINED"] - g["transitions"]["LOST"])
            total = Fraction(*g["per_active_bucket"]) * g["active_post_buckets"]
            self.assertEqual(total, Fraction(*g["full_post_forecast"]))
            self.assertAlmostEqual(float(total), g["original_forecast"], places=10)
            self.assertLess(g["latest_input_ns"], g["prefix_cutoff_ns"])

    def test_no_new_data_policy_tuning_financial_or_production_claim(self):
        r = self.result
        self.assertTrue(r["retrospective"])
        self.assertEqual((r["new_sessions"], r["thresholds_swept"]), (0, 0))
        for key in (
            "statistical_inference_performed",
            "production_policy_selected",
            "orders_enabled",
            "financial_holdout_used",
        ):
            self.assertFalse(r[key])
        self.assertEqual(
            r["timing_limits"],
            dict(
                interval_ns=50000000, maximum_lateness_ns=5000000, maximum_feature_age_ns=20000000
            ),
        )
        self.assertEqual(r["reference_common_computations"], 10912)
        self.assertEqual(r["reference_noncommon_computations"], 0)

    def test_input_and_artifact_changes_fail_closed(self):
        with patch.object(d, "INPUT_SHA256", "0" * 64):
            with self.assertRaises(ValueError):
                d.explain()
        with patch.object(report, "BINDINGS_SHA256", "0" * 64):
            with self.assertRaises(ValueError):
                report.outputs()
        for name in report.ARTIFACTS:
            self.assertEqual(
                sha256((report.PUBLICATION / name).read_bytes()).hexdigest(),
                report.bindings()["artifacts_sha256"][name],
            )
        self.assertIn(
            (
                "plot_data_sha256="
                + sha256((report.PUBLICATION / "plot-data.json").read_bytes()).hexdigest()
            ).encode(),
            (report.PUBLICATION / "figures/receipt-transitions.svg").read_bytes(),
        )


if __name__ == "__main__":
    unittest.main()

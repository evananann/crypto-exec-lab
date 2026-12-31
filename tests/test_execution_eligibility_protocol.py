"""Prospective definition and synthetic execution-aware timing contract only."""

from collections import Counter
from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.marketdata import execution_eligibility as m
from research.marketdata import execution_eligibility_protocol as spec


def fixture(lag=1000000, finish_cost=100000, new_phase=18000000):
    start = 1000000000000
    window = start - 30000000000
    cutoff = start + 2000000000
    frozen = cutoff + 1
    activation = (frozen + 250000000 - window + m.INTERVAL - 1) // m.INTERVAL
    rows = [
        dict(frame_id=i + 1, received_ns=start + i * 100000000 + 2000000, phase_ns=2000000)
        for i in range(16)
    ]
    proposal = dict(
        result=dict(
            status="OK",
            earliest_ns=start,
            cutoff_ns=cutoff,
            connection_id="post-generation",
            calibration=dict(selected=rows),
        ),
        calculation_started_ns=cutoff,
        frozen_at_ns=frozen,
        activation_bucket=activation,
        activation_ns=window + activation * m.INTERVAL,
        new_offset_ns=new_phase,
    )
    schedule = dict(window_start_ns=window, initial_offset_ns=12000000)
    frames = [
        dict(
            frame_id=r["frame_id"],
            received_ns=r["received_ns"],
            processing_started_ns=r["received_ns"],
            completed_ns=r["received_ns"] + lag,
            connection_id="post-generation",
            decision_eligible=True,
            depth_sufficient=True,
        )
        for r in rows
    ]
    polls = []
    for slot in range(600, 640):
        scheduled = window + slot * m.INTERVAL + 12000000
        # A genuinely busy frozen-phase poll cannot precede completion of work
        # on its own single-threaded worker. Unbusy polls retain low cost.
        started = max(
            [
                scheduled,
                *[
                    f["completed_ns"] + 100000
                    for f in frames
                    if f["processing_started_ns"] <= scheduled < f["completed_ns"]
                ],
            ]
        )
        polls.append(
            dict(
                slot=slot,
                scheduled_ns=scheduled,
                started_ns=started,
                finished_ns=started + finish_cost,
            )
        )
    packet = dict(
        schema_version="execution-prefix-v1",
        worker_id="execution_guarded",
        clock_id="single-worker-clock",
        cutoff_ns=cutoff,
        assembled_ns=cutoff + 1000000,
        frames=frames,
        polls=polls,
    )
    return packet, proposal, schedule


class ModelTests(unittest.TestCase):
    def test_completion_evidence_changes_proxy_on_a_receipt_hit_plateau(self):
        packet, p, s = fixture(lag=13000000)
        self.assertEqual(m.receipt.forecast(p, s)["predicted_full_post_ready_difference"], 0)
        r = m.assess(packet, p, s)
        self.assertEqual(r["status"], "AVAILABLE")
        self.assertGreater(Fraction(*r["full_post_forecast"]), 0)
        self.assertTrue(r["forecast_is_model_not_counterfactual_observation"])
        self.assertFalse(r["actions_enabled"])

    def test_finish_age_can_reverse_the_receipt_only_tie(self):
        packet, p, s = fixture(finish_cost=5000000)
        self.assertEqual(m.receipt.forecast(p, s)["predicted_full_post_ready_difference"], 0)
        r = m.assess(packet, p, s)
        self.assertLess(Fraction(*r["full_post_forecast"]), 0)
        self.assertFalse(r["model_gate_positive"])

    def test_completion_equal_to_start_is_excluded(self):
        packet, p, s = fixture(lag=10000000, finish_cost=0)
        r = m.assess(packet, p, s)
        self.assertLess(
            r["modeled_ready_pairs"]["frozen"], r["modeled_ready_pairs"]["recalibrated"]
        )

    def test_missed_prefix_polls_remain_in_the_full_denominator(self):
        packet, p, s = fixture(finish_cost=6000000)
        r = m.assess(packet, p, s)
        self.assertEqual(r["modeled_ready_pairs"], dict(frozen=0, recalibrated=0))
        self.assertEqual(r["pair_denominator"], 16 * 40)
        self.assertEqual(r["full_post_forecast"], [0, 1])
        self.assertFalse(r["model_gate_positive"])

    def test_missing_and_ineligible_evidence_is_unavailable_not_zero(self):
        for kind in ("frame", "poll", "ineligible"):
            packet, p, s = fixture()
            if kind == "frame":
                for key in (
                    "processing_started_ns",
                    "completed_ns",
                    "decision_eligible",
                    "depth_sufficient",
                ):
                    packet["frames"][-1][key] = None
            elif kind == "poll":
                packet["polls"][-1].update(started_ns=None, finished_ns=None)
            else:
                packet["frames"][0]["decision_eligible"] = False
            with self.subTest(kind=kind):
                r = m.assess(packet, p, s)
                self.assertEqual(r["status"], "UNAVAILABLE")
                self.assertNotIn("full_post_forecast", r)
                self.assertFalse(r["model_gate_positive"])

    def test_known_insufficient_depth_is_zero_readiness_not_a_dropped_row(self):
        packet, p, s = fixture(lag=13000000)
        for frame in packet["frames"]:
            frame["depth_sufficient"] = False
        result = m.assess(packet, p, s)
        self.assertEqual(result["status"], "AVAILABLE")
        self.assertEqual(result["modeled_ready_pairs"], dict(frozen=0, recalibrated=0))
        self.assertEqual(result["pair_denominator"], 16 * 40)
        self.assertFalse(result["model_gate_positive"])

    def test_future_timestamps_wrong_generation_and_lost_rows_fail_closed(self):
        for kind in (
            "future_frame",
            "future_poll",
            "clock_order",
            "generation",
            "drop_frame",
            "drop_poll",
            "duplicate",
            "bool",
        ):
            packet, p, s = fixture()
            if kind == "future_frame":
                packet["frames"][-1]["completed_ns"] = packet["cutoff_ns"] + 1
            elif kind == "future_poll":
                packet["polls"][-1]["finished_ns"] = packet["cutoff_ns"] + 1
            elif kind == "clock_order":
                packet["frames"][0]["processing_started_ns"] = (
                    packet["frames"][0]["completed_ns"] + 1
                )
            elif kind == "generation":
                packet["frames"][0]["connection_id"] = "retired-generation"
            elif kind == "drop_frame":
                packet["frames"].pop()
            elif kind == "drop_poll":
                packet["polls"].pop()
            elif kind == "duplicate":
                packet["polls"][1]["slot"] = packet["polls"][0]["slot"]
            else:
                packet["frames"][0]["completed_ns"] = True
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                m.assess(packet, p, s)

    def test_overlapping_same_worker_work_is_invalid(self):
        packet, p, s = fixture()
        f = packet["frames"][0]
        packet["polls"][0].update(
            started_ns=f["processing_started_ns"] + 100, finished_ns=f["completed_ns"]
        )
        # Also set scheduled before work to isolate overlap from start ordering.
        packet["frames"][0]["processing_started_ns"] = packet["polls"][0]["scheduled_ns"]
        packet["frames"][0]["completed_ns"] = packet["polls"][0]["scheduled_ns"] + 2000000
        packet["polls"][0].update(
            started_ns=packet["polls"][0]["scheduled_ns"] + 100,
            finished_ns=packet["polls"][0]["scheduled_ns"] + 1000000,
        )
        with self.assertRaises(ValueError):
            m.assess(packet, p, s)

    def test_exact_fraction_and_nominal_activation_conserve_full_post_forecast(self):
        packet, p, s = fixture(lag=13000000)
        r = m.assess(packet, p, s)
        self.assertEqual(
            r["full_post_forecast"],
            m.ratio(Fraction(*r["per_active_bucket"]) * r["active_post_buckets"]),
        )
        self.assertEqual(r["nominal_activation_bucket"], p["activation_bucket"])
        self.assertEqual(r["expected_prefix_polls"], 40)

    def test_actual_assessment_finish_and_next_slot_bound_activation(self):
        packet, p, s = fixture(lag=13000000)
        r = m.assess(packet, p, s)
        changed = deepcopy(p)
        changed["new_offset_ns"] += 1
        with self.assertRaises(ValueError):
            m.activation_allowed(
                r, changed, 640, packet["assembled_ns"], packet["assembled_ns"] + 1000
            )
        self.assertTrue(
            m.activation_allowed(r, p, 640, packet["assembled_ns"], packet["assembled_ns"] + 1000)
        )
        self.assertFalse(
            m.activation_allowed(r, p, 640, packet["assembled_ns"], p["activation_ns"])
        )
        self.assertFalse(
            m.activation_allowed(
                r,
                p,
                p["activation_bucket"] + 1,
                packet["assembled_ns"],
                packet["assembled_ns"] + 1000,
            )
        )
        with self.assertRaises(ValueError):
            m.activation_allowed(r, p, 640, packet["assembled_ns"] - 1, packet["assembled_ns"])

    def test_unavailable_proposal_and_later_outcomes_cannot_create_a_gate(self):
        packet, p, s = fixture(lag=13000000)
        expected = m.assess(packet, p, s)
        q = deepcopy(p)
        q.update(future_ready=999, actual_misses=0, holdout_pnl=1000000)
        self.assertEqual(m.assess(packet, q, s), expected)
        p["result"]["status"] = "FAILED"
        self.assertEqual(m.assess(packet, p, s)["status"], "UNAVAILABLE")


class ProtocolTests(unittest.TestCase):
    def test_launch_permutations_and_every_batch_are_position_balanced(self):
        orders = spec.launch_orders()
        self.assertEqual(len({tuple(x) for x in orders}), 24)
        for b in range(3):
            block = orders[b * 8 : (b + 1) * 8]
            for pos in range(4):
                self.assertEqual(Counter(x[pos] for x in block), Counter({p: 2 for p in spec.ARMS}))

    def test_definition_has_no_capture_results_or_promotion(self):
        p = spec.PLAN
        self.assertEqual(p["status"], "SPECIFIED_NOT_STARTED_NOT_CAPTURE_READY")
        self.assertIsNone(p["capture_entrypoint"])
        self.assertIsNone(p["empirical_results"])
        self.assertEqual(p["new_sessions"], 0)
        self.assertFalse(p["orders_enabled"])
        self.assertFalse(p["production_policy_selected"])
        self.assertEqual(p["declared_buckets"], 24 * 1200)
        self.assertEqual(p["observer_decisions"], 24 * 1200 * 4)
        self.assertEqual(p["post_slots_per_arm"], 24 * 600)
        self.assertEqual(
            p["timing_limits"],
            dict(
                interval_ns=50000000, maximum_lateness_ns=5000000, maximum_feature_age_ns=20000000
            ),
        )
        self.assertEqual(
            (
                p["metadata_age_limit_ns"],
                p["post_subscription_fit_ns"],
                p["minimum_future_lead_ns"],
            ),
            (30000000000, 2000000000, 250000000),
        )

    def test_published_contract_reproduces_and_baseline_methods_are_frozen(self):
        r = spec.verify(spec.PUBLICATION)
        self.assertEqual(r["arms"], list(spec.ARMS))
        self.assertEqual(r["baseline_methods_sha256"], spec.baseline.methods())
        self.assertEqual(r["launch_orders"], spec.launch_orders())
        self.assertEqual(
            r["specification_methods"]["research/marketdata/execution_eligibility.py"],
            __import__("hashlib").sha256(Path(m.__file__).read_bytes()).hexdigest(),
        )

    def test_changed_protocol_or_source_binding_is_rejected(self):
        with patch.object(spec, "BASELINE_SHA256", "0" * 64):
            with self.assertRaises(ValueError):
                spec.bundle()
        with patch.object(spec, "MOTIVATION_SHA256", "0" * 64):
            with self.assertRaises(ValueError):
                spec.bundle()
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "bundle"
            spec.write(out)
            p = json.loads((out / "protocol.json").read_bytes())
            p["timing_limits"]["maximum_lateness_ns"] += 1
            (out / "protocol.json").write_text(json.dumps(p))
            with self.assertRaises(ValueError):
                spec.verify(out)


class ScreenTests(unittest.TestCase):
    def rows(self):
        return [
            dict(
                attempt=i,
                batch=i // 8,
                outcome="COMPLETED",
                audit_passed=True,
                feature_equivalent=True,
                execution_activated=True,
                halves={
                    p: {
                        h: dict(
                            READY=2 if p == "execution_guarded" else 1,
                            MISSED_SLOT=1,
                            STALE_FEATURE=597 if p == "execution_guarded" else 598,
                        )
                        for h in ("pre", "post")
                    }
                    for p in spec.ARMS
                },
            )
            for i in range(24)
        ]

    def test_every_batch_and_all_three_deadline_controls_must_pass(self):
        self.assertTrue(spec.screen(self.rows())["passes"])
        for p in spec.ARMS[:-1]:
            rows = self.rows()
            counts = rows[8]["halves"][p]["post"]
            counts["MISSED_SLOT"] -= 1
            counts["STALE_FEATURE"] += 1
            r = spec.screen(rows)
            self.assertEqual(r["status"], "NOT_SUPPORTED")
            self.assertFalse(r["batches"][1]["deadline_non_worsening"][p])
        rows = self.rows()
        for row in rows[16:]:
            counts = row["halves"]["execution_guarded"]["post"]
            counts["READY"] -= 1
            counts["STALE_FEATURE"] += 1
        self.assertFalse(spec.screen(rows)["passes"])

    def test_unexcited_incomplete_or_unequal_data_remains_inconclusive(self):
        for case in ("activation", "complete", "parity"):
            rows = self.rows()
            if case == "activation":
                for row in rows[:8]:
                    row["execution_activated"] = False
            elif case == "parity":
                rows[0]["feature_equivalent"] = False
            else:
                rows[0]["outcome"] = "INCOMPLETE"
                for halves in rows[0]["halves"].values():
                    halves["post"] = {"NOT_OBSERVED": 600}
            self.assertEqual(spec.screen(rows)["status"], "INCONCLUSIVE")

    def test_audit_failure_blocks_comparison_and_denominator_changes_fail(self):
        rows = self.rows()
        rows[0]["audit_passed"] = False
        r = spec.screen(rows)
        self.assertEqual(r["status"], "BLOCKED_AUDIT")
        self.assertEqual(r["batches"], [])
        for bad in ("drop", "count", "observed"):
            rows = self.rows()
            if bad == "drop":
                rows.pop()
            elif bad == "count":
                rows[0]["halves"]["frozen"]["post"]["STALE_FEATURE"] -= 1
            else:
                rows[0]["halves"]["frozen"]["post"] = {"NOT_OBSERVED": 600}
            with self.assertRaises(ValueError):
                spec.screen(rows)


if __name__ == "__main__":
    unittest.main()

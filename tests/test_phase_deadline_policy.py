"""Causal gating/rollback cannot inspect future outcomes or alter past buckets."""

from copy import deepcopy
import unittest

from research.marketdata import phase_deadline_policy as p, phase_deadline_capture as r
from test_phase_prediction import inputs


def calendar(arm="guarded", old_phase=5000000, new_phase=20000000):
    proposal, schedule = inputs(old_phase=old_phase, new_phase=new_phase)
    c = p.Calendar(schedule["window_start_ns"], schedule["initial_offset_ns"], arm)
    c.assess(proposal)
    c.accept(proposal, 640, proposal["frozen_at_ns"] + 1, proposal["frozen_at_ns"] + 2)
    return c, proposal


class PolicyTests(unittest.TestCase):
    def test_positive_forecast_arms_guard_but_zero_or_negative_keeps_frozen(self):
        c, proposal = calendar()
        self.assertTrue(c.applied)
        self.assertEqual(c.at(650), c.window + 650 * p.INTERVAL + proposal["new_offset_ns"])
        for old, new in ((5000000, 5000000), (20000000, 5000000)):
            c, proposal = calendar(old_phase=old, new_phase=new)
            self.assertFalse(c.applied)
            self.assertEqual(c.at(650), c.window + 650 * p.INTERVAL + old)

    def test_reference_arms_keep_original_application_rules(self):
        frozen, _ = calendar("frozen")
        unconditional, _ = calendar("recalibrated", new_phase=5000000)
        self.assertFalse(frozen.applied)
        self.assertTrue(unconditional.applied)

    def test_first_observed_miss_schedules_future_only_single_rollback(self):
        c, proposal = calendar()
        slot = 660
        past = c.at(slot)
        event = dict(status="MISSED_SLOT", finished_ns=past + 6000000)
        self.assertTrue(c.feedback_due(event, slot))
        started = event["finished_ns"] + 1
        finished = started + 1
        e = c.feedback(event, slot, slot + 1, started, finished)
        self.assertGreaterEqual(e["rollback_ns"], finished + p.LEAD)
        self.assertGreaterEqual(e["rollback_bucket"], slot + 1)
        self.assertEqual(c.at(slot), past)
        self.assertEqual(c.at(e["rollback_bucket"]), e["rollback_ns"] + c.initial_offset)
        self.assertFalse(c.feedback_due(event, slot + 1))
        with self.assertRaises(ValueError):
            c.feedback(event, slot, slot + 1, started, finished)

    def test_no_feedback_before_activation_or_on_nonmiss_or_on_other_arm(self):
        c, _ = calendar()
        event = dict(status="MISSED_SLOT", finished_ns=c.at(640) + 1)
        self.assertFalse(c.feedback_due(event, 640))
        event["status"] = "READY"
        self.assertFalse(c.feedback_due(event, 660))
        for arm in ("frozen", "recalibrated"):
            c, _ = calendar(arm)
            self.assertFalse(c.feedback_due(dict(status="MISSED_SLOT"), 660))

    def test_feedback_rejects_future_observation_and_wrong_next_slot(self):
        for change in ("future", "slot"):
            c, _ = calendar()
            event = dict(status="MISSED_SLOT", finished_ns=c.at(660) + 6000000)
            with self.assertRaises(ValueError):
                c.feedback(
                    event,
                    660,
                    662 if change == "slot" else 661,
                    event["finished_ns"] - 1 if change == "future" else event["finished_ns"],
                    event["finished_ns"],
                )

    def test_terminal_miss_does_not_create_an_out_of_window_decision(self):
        c, _ = calendar()
        event = dict(status="MISSED_SLOT", finished_ns=c.at(1199) + 6000000)
        e = c.feedback(event, 1199, 1200, event["finished_ns"], event["finished_ns"] + 1)
        self.assertIsNone(e["rollback_bucket"])
        self.assertEqual(e["reason"], "NO_FUTURE_BUCKET")
        self.assertIsNone(c.rollback_bucket)

    def test_every_bucket_survives_activation_and_rollback_with_fixed_spacing_bounds(self):
        c, _ = calendar()
        event = dict(status="MISSED_SLOT", finished_ns=c.at(660) + 6000000)
        c.feedback(event, 660, 661, event["finished_ns"], event["finished_ns"] + 1)
        points = [c.at(i) for i in range(1200)]
        self.assertEqual(len(set(points)), 1200)
        for i, t in enumerate(points):
            self.assertTrue(c.window + i * p.INTERVAL <= t < c.window + (i + 1) * p.INTERVAL)
        gaps = [b - a for a, b in zip(points, points[1:])]
        self.assertTrue(all(0 < gap < 2 * p.INTERVAL for gap in gaps))
        self.assertLessEqual(sum(gap != p.INTERVAL for gap in gaps), 2)

    def test_unavailable_or_late_proposal_cannot_arm_guard(self):
        proposal, schedule = inputs()
        proposal["result"]["status"] = "FAILED"
        proposal["activation_bucket"] = proposal["activation_ns"] = None
        c = p.Calendar(schedule["window_start_ns"], schedule["initial_offset_ns"], "guarded")
        c.assess(proposal)
        event = c.accept(proposal, 640, proposal["frozen_at_ns"] + 1, proposal["frozen_at_ns"] + 2)
        self.assertFalse(event["applied"])
        c, _ = calendar()
        self.assertTrue(c.applied)
        proposal, schedule = inputs()
        c = p.Calendar(schedule["window_start_ns"], schedule["initial_offset_ns"], "guarded")
        c.assess(proposal)
        c.accept(proposal, 651, proposal["activation_ns"] + 1, proposal["activation_ns"] + 2)
        self.assertFalse(c.applied)

    def test_forecast_assessment_ignores_realized_outcomes(self):
        proposal, schedule = inputs()
        altered = deepcopy(proposal)
        altered.update(future_misses=999, frozen_ready=0, guarded_ready=999)
        c = p.Calendar(schedule["window_start_ns"], schedule["initial_offset_ns"], "guarded")
        d = p.Calendar(schedule["window_start_ns"], schedule["initial_offset_ns"], "guarded")
        self.assertEqual(c.assess(proposal), d.assess(altered))

    def test_three_arm_balancing_and_original_limits(self):
        self.assertEqual(set(r.POLICIES), {"frozen", "recalibrated", "guarded"})
        self.assertEqual(len(set(tuple(r.dispatch_order(i)) for i in range(1, 7))), 6)
        self.assertEqual(r.LIMITS, r.reference.LIMITS)
        self.assertEqual(r.PLAN["metadata_age_limit_ns"], 30000000000)
        self.assertEqual(r.PLAN["feature_headroom_ns"], 10000000)
        self.assertEqual(r.PLAN["phase_activation_lead_ns"], 250000000)


if __name__ == "__main__":
    unittest.main()

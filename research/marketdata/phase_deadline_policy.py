"""Causal forecast gate and one future-only deadline rollback; fixed timing bounds."""

from research.marketdata import phase_transport as prior, phase_prediction_audit as prediction

POLICIES = ("frozen", "recalibrated", "guarded")
INTERVAL = 50000000
LEAD = 250000000


class Calendar(prior.Calendar):
    def __init__(self, window, offset, policy):
        prior.check(policy in POLICIES)
        super().__init__(window, offset, "frozen" if policy == "frozen" else "recalibrated")
        self.arm = policy
        self.assessment = None
        self.feedback_seen = False
        self.rollback_bucket = None

    def assess(self, proposal):
        result = prediction.forecast(
            proposal, dict(window_start_ns=self.window, initial_offset_ns=self.initial_offset)
        )
        self.assessment = dict(
            status=result["status"],
            predicted_full_post_ready_difference=result.get("predicted_full_post_ready_difference"),
        )
        return self.assessment

    def accept(self, proposal, next_slot, started, finished):
        prior.check(self.assessment is not None)
        event = super().accept(proposal, next_slot, started, finished)
        positive = (
            self.assessment["status"] == "AVAILABLE"
            and self.assessment["predicted_full_post_ready_difference"] > 0
        )
        if self.arm == "guarded" and not positive:
            self.applied = False
            event.update(
                applied=False, reason="NO_POSITIVE_PREFIX_FORECAST", transition_spacing_ns=INTERVAL
            )
        event.update(policy=self.arm, forecast_assessment=self.assessment)
        return event

    def at(self, slot):
        scheduled = super().at(slot)
        if self.rollback_bucket is not None and slot >= self.rollback_bucket:
            return self.window + slot * INTERVAL + self.initial_offset
        return scheduled

    def feedback_due(self, event, slot):
        return (
            self.arm == "guarded"
            and self.applied
            and not self.feedback_seen
            and slot >= self.proposal["activation_bucket"]
            and event["status"] == "MISSED_SLOT"
        )

    def feedback(self, event, slot, next_slot, started, finished):
        prior.check(self.feedback_due(event, slot))
        prior.check(type(slot) is int and next_slot == slot + 1 and 0 <= slot < 1200)
        started, finished = [prior.l2.integer(x) for x in (started, finished)]
        prior.check(event["finished_ns"] <= started <= finished)
        self.feedback_seen = True
        target = max(next_slot, (finished + LEAD - self.window + INTERVAL - 1) // INTERVAL)
        bucket = target if target < 1200 else None
        self.rollback_bucket = bucket
        return dict(
            kind="deadline_feedback",
            policy=self.arm,
            trigger_slot=slot,
            trigger_status=event["status"],
            observed_finished_ns=event["finished_ns"],
            started_ns=started,
            finished_ns=finished,
            next_slot=next_slot,
            rollback_bucket=bucket,
            rollback_ns=None if bucket is None else self.window + bucket * INTERVAL,
            reason="FUTURE_ONLY_ROLLBACK" if bucket is not None else "NO_FUTURE_BUCKET",
            transition_spacing_ns=None
            if bucket is None
            else INTERVAL + self.initial_offset - self.proposal["new_offset_ns"],
        )

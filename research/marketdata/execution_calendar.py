"""Four-arm control adapter; old calendars remain byte-identical."""

from research.marketdata import phase_deadline_policy as old
from research.marketdata import execution_eligibility as model
from research.marketdata import execution_eligibility_protocol as definition

ARMS = definition.ARMS
check = old.prior.check


class Calendar(old.Calendar):
    def __init__(self, window, offset, arm):
        check(arm in ARMS)
        super().__init__(window, offset, "guarded" if arm == "execution_guarded" else arm)
        self.arm = arm

    def accept_control(
        self, proposal, next_slot, started, finished, assessment, assessment_started
    ):
        event = super().accept(proposal, next_slot, started, finished)
        if self.arm == "execution_guarded":
            allowed = model.activation_allowed(
                assessment, proposal, next_slot, assessment_started, finished
            )
            self.applied = event["timely"] and allowed
            event.update(
                applied=self.applied,
                reason="TIMELY_EXECUTION_VALIDATED"
                if self.applied
                else "EXECUTION_PREFIX_UNAVAILABLE"
                if assessment["status"] != "AVAILABLE"
                else "NO_POSITIVE_EXECUTION_SCORE"
                if not assessment["model_gate_positive"]
                else "LATE_CONTROL",
                transition_spacing_ns=old.INTERVAL + proposal["new_offset_ns"] - self.initial_offset
                if self.applied
                else old.INTERVAL,
            )
        return event

    def feedback_due(self, event, slot):
        if self.arm == "execution_guarded":
            return (
                self.applied
                and not self.feedback_seen
                and slot >= self.proposal["activation_bucket"]
                and event["status"] == "MISSED_SLOT"
            )
        return super().feedback_due(event, slot)

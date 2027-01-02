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

    def prepare_control(self, proposal, next_slot, assessment, assessment_started):
        # Validate the full binding before the caller records assessment finish.
        # Timeliness here is provisional; accept_control also enforces the real
        # final timestamp through the unchanged base-calendar deadline gate.
        gate = model.activation_allowed(
            assessment, proposal, next_slot, assessment_started, assessment_started
        )
        self._prepared_control = (proposal, next_slot, assessment, assessment_started, gate)

    def accept_control(
        self, proposal, next_slot, started, finished, assessment, assessment_started
    ):
        prepared = self._prepared_control
        check(prepared[0] is proposal and prepared[1] == next_slot)
        check(prepared[2] is assessment and prepared[3] == assessment_started)
        check(assessment_started <= finished)
        event = super().accept(proposal, next_slot, started, finished)
        if self.arm == "execution_guarded":
            allowed = prepared[4]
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

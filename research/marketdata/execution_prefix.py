"""Bounded own-worker timing ledger and cutoff-safe prefix packet export."""

from research.marketdata import execution_eligibility as model

check = model.check


class PrefixLedger:
    """Only scalar summaries; authenticity comes from independent event replay."""

    def __init__(self, worker_id, clock_id):
        check(type(worker_id) is str and type(clock_id) is str)
        self.worker_id, self.clock_id = worker_id, clock_id
        self.frames, self.polls = {}, {}

    def wire(self, frame_id, event):
        check(type(frame_id) is int and frame_id == len(self.frames) + 1 and frame_id <= 1000)
        packet = event["feature_packet"]
        self.frames[frame_id] = dict(
            received_ns=event["received_ns"],
            connection_id=event["connection_id"],
            processing_started_ns=event["processing_started_ns"],
            completed_ns=event["completed_ns"],
            decision_eligible=None if packet is None else event["decision_eligible"],
            depth_sufficient=None
            if packet is None
            else all(v is not None for v in packet["values"]["imbalance"].values()),
        )

    def decision(self, slot, event):
        check(type(slot) is int and 0 <= slot < 1200 and slot not in self.polls)
        self.polls[slot] = {k: event[k] for k in ("scheduled_ns", "started_ns", "finished_ns")}

    def export(self, proposal, schedule, assembled_ns):
        if proposal["result"]["status"] != "OK" or proposal["activation_bucket"] is None:
            return None
        cutoff = proposal["result"]["cutoff_ns"]
        check(type(assembled_ns) is int and assembled_ns >= cutoff)
        frames = []
        for source in proposal["result"]["calibration"]["selected"]:
            fid = source["frame_id"]
            row = self.frames.get(fid)
            result = dict(
                frame_id=fid,
                received_ns=source["received_ns"],
                connection_id=proposal["result"]["connection_id"],
                processing_started_ns=None,
                completed_ns=None,
                decision_eligible=None,
                depth_sufficient=None,
            )
            if (
                row is not None
                and row["completed_ns"] <= cutoff
                and row["decision_eligible"] is not None
            ):
                check(
                    row["received_ns"] == result["received_ns"]
                    and row["connection_id"] == result["connection_id"]
                )
                result.update(row)
            frames.append(result)
        polls = []
        for slot in range(600, 1200):
            scheduled = (
                schedule["window_start_ns"] + slot * model.INTERVAL + schedule["initial_offset_ns"]
            )
            if proposal["result"]["earliest_ns"] <= scheduled < cutoff:
                row = self.polls.get(slot)
                result = dict(slot=slot, scheduled_ns=scheduled, started_ns=None, finished_ns=None)
                if row is not None and row["finished_ns"] <= cutoff:
                    check(row["scheduled_ns"] == scheduled)
                    result.update(row)
                polls.append(result)
        check(len(polls) == 40)
        return dict(
            schema_version="execution-prefix-v1",
            worker_id=self.worker_id,
            clock_id=self.clock_id,
            cutoff_ns=cutoff,
            assembled_ns=assembled_ns,
            frames=frames,
            polls=polls,
        )

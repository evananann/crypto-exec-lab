"""FIFO stream reconstruction with an independent fixed-time decision cutover.

A scheduled decision blackout never erases a queued stream prefix. Only the
shared ordered transport controls retire its decoder. Drained old-generation
features remain in the computation audit, but cannot enter the decision cache.
"""

from research.marketdata import phase_transport as base

check, l2 = base.check, base.l2


class Engine(base.Engine):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.post_ids = set()

    def cutover(self):
        started = l2.integer(self.now())
        check(
            not self.cutover_done and self.last_finished <= started and started >= self.cutover_ns
        )
        old = self.packet
        self.packet = None
        self.cutover_done = True
        finished = l2.integer(self.now())
        check(started <= finished)
        self.last_finished = finished
        return dict(
            kind="scheduled_cutover",
            scheduled_ns=self.cutover_ns,
            started_ns=started,
            finished_ns=finished,
            active_connection_id=self.active_connection,
            retired_connection_id=None,
            decoder_preserved=True,
            invalidated_event_id=None if old is None else old["event_id"],
            invalidated_received_ns=None if old is None else old["received_ns"],
        )

    def recover(self, control):
        started = l2.integer(self.now())
        check(self.last_finished <= started and control["available_ns"] <= started)
        check(set(control) == {"available_ns", "connection_id", "era", "reason"})
        check(
            control["era"] in ("initial", "post")
            and control["reason"] in ("DISCONNECT", "CONNECTED")
        )
        check(control["era"] != "post" or control["available_ns"] >= self.cutover_ns)
        cid = control["connection_id"]
        # Source-time classification, never worker scheduling order.
        ignored = control["era"] == "initial" and control["available_ns"] >= self.cutover_ns
        old_id = self.active_connection
        self.decoder.invalidate()
        self.packet = None
        if control["reason"] == "DISCONNECT":
            check(cid is None)
            if not ignored:
                if self.active_connection in self.connected_ids:
                    self.retired.add(self.active_connection)
                self.active_connection = None
        else:
            base.native.identifier(cid)
            check(cid not in self.retired and cid not in self.connected_ids)
            self.connected_ids.add(cid)
            check(cid not in self.known or cid == self.connections["reconnected"])
            self.known.add(cid)
            if ignored:
                self.retired.add(cid)
            else:
                self.active_connection = cid
                if control["era"] == "post":
                    self.post_ids.add(cid)
        finished = l2.integer(self.now())
        check(started <= finished)
        self.last_finished = finished
        return dict(
            kind="transport_control",
            control=control,
            started_ns=started,
            finished_ns=finished,
            old_connection_id=old_id,
            active_connection_id=self.active_connection,
            ignored=ignored,
        )

    def wire(self, raw, *, received_ns, connection_id):
        result = super().wire(raw, received_ns=received_ns, connection_id=connection_id)
        eligible = result["feature_packet"] is not None and (
            result["completed_ns"] < self.cutover_ns or connection_id in self.post_ids
        )
        result["decision_eligible"] = eligible
        if result["feature_packet"] is not None and not eligible:
            self.packet = None
        return result

    def decision(self, slot, scheduled_ns):
        result = super().decision(slot, scheduled_ns)
        if result["status"] == "READY" and result["started_ns"] >= self.cutover_ns:
            check(self.packet["connection_id"] in self.post_ids)
        return result

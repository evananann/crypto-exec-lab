"""Retrospective latency accounting on the immutable two-arm transport trial.

Overlap is repeated slot exposure, not CPU time. Residual wait cannot separate
scheduler, event-loop, previous decision, queue and journal costs.
"""

from bisect import bisect_right
from collections import Counter
from hashlib import sha256
from pathlib import Path

from research.marketdata import phase_transport as old
from research.marketdata.phase_transport_audit import load

check = old.check
ROOT = Path(__file__).resolve().parents[2] / "reports/phase_transport_v1"


def inspect(root=ROOT):
    root = Path(root)
    published = load(root / "result.json")
    rows = []
    summaries = []
    for sid in range(18):
        path = root / "source" / f"session-{sid:02d}"
        proposal_raw = (path / "recalibration.json").read_bytes()
        check(
            sha256(proposal_raw).hexdigest()
            == published["source_files_sha256"][f"session-{sid:02d}/recalibration.json"]
        )
        proposal = load(path / "recalibration.json")
        activation = proposal["activation_bucket"]
        paired = {}
        for policy in old.POLICIES:
            name = f"session-{sid:02d}/{policy}/worker.jsonl.gz"
            raw = (path / policy / "worker.jsonl.gz").read_bytes()
            check(sha256(raw).hexdigest() == published["source_files_sha256"][name])
            operations = []
            operation_ends = []
            decisions = []
            for row in old.read_rows(path / policy / "worker.jsonl.gz"):
                e = row.get("event", {})
                if row["kind"] == "decision":
                    slot = row["global_slot"]
                    check(slot == len(decisions))
                    scheduled, started, finished = [
                        e[k] for k in ("scheduled_ns", "started_ns", "finished_ns")
                    ]
                    check(scheduled <= started <= finished)
                    parts = Counter()
                    for begin, end, kind in operations[bisect_right(operation_ends, scheduled) :]:
                        overlap = max(0, min(end, started) - max(begin, scheduled))
                        if overlap:
                            parts[kind] += overlap
                    parts["unattributed"] = started - scheduled - sum(parts.values())
                    check(parts["unattributed"] >= 0)
                    check(sum(parts.values()) + finished - started == finished - scheduled)
                    record = dict(
                        session=sid,
                        policy=policy,
                        slot=slot,
                        region="pre" if slot < 600 else "lead" if slot < activation else "active",
                        status=e["status"],
                        start_late_ns=started - scheduled,
                        service_ns=finished - started,
                        finish_late_ns=finished - scheduled,
                        op_parts=dict(sorted(parts.items())),
                        near_activation=abs(slot - activation) <= 1,
                    )
                    decisions.append(record)
                else:
                    begin = e.get("processing_started_ns", e.get("started_ns"))
                    end = e.get("completed_ns", e.get("finished_ns"))
                    if begin is not None and end is not None:
                        check(begin <= end)
                        check(not operations or operations[-1][1] <= begin)
                        operations.append((begin, end, row["kind"]))
                        operation_ends.append(end)
            check(len(decisions) == 1200)
            rows.extend(decisions)
            paired[policy] = {x["slot"] for x in decisions[600:] if x["status"] == "MISSED_SLOT"}
        summaries.append(
            dict(
                session=sid,
                batch=sid // 6,
                both_missed=len(set.intersection(*paired.values())),
                frozen_only=len(paired["frozen"] - paired["recalibrated"]),
                recalibrated_only=len(paired["recalibrated"] - paired["frozen"]),
                post_misses={p: len(x) for p, x in paired.items()},
            )
        )
    check(len(rows) == 43200)
    batches = []
    for batch in range(3):
        scope = [x for x in rows if x["session"] // 6 == batch and x["slot"] >= 600]
        counts = {}
        for policy in old.POLICIES:
            missed = [x for x in scope if x["policy"] == policy and x["status"] == "MISSED_SLOT"]
            counts[policy] = dict(
                misses=len(missed),
                start_over_deadline=sum(x["start_late_ns"] > 5000000 for x in missed),
                service_only_over_deadline=sum(x["start_late_ns"] <= 5000000 for x in missed),
                near_activation=sum(x["near_activation"] for x in missed),
                region_counts=dict(sorted(Counter(x["region"] for x in missed).items())),
                exposure_ns=dict(
                    sorted(sum((Counter(x["op_parts"]) for x in missed), Counter()).items())
                ),
                dominant_exposure_counts=dict(
                    sorted(
                        Counter(max(x["op_parts"], key=x["op_parts"].get) for x in missed).items()
                    )
                ),
                max_start_late_ns=max((x["start_late_ns"] for x in missed), default=None),
            )
        group = summaries[batch * 6 : (batch + 1) * 6]
        batches.append(
            dict(
                batch=batch,
                policies=counts,
                both_missed=sum(s["both_missed"] for s in group),
                frozen_only=sum(s["frozen_only"] for s in group),
                recalibrated_only=sum(s["recalibrated_only"] for s in group),
            )
        )
    return dict(
        previous_result_sha256=sha256((root / "result.json").read_bytes()).hexdigest(),
        retrospective=True,
        causal_attribution_established=False,
        exposure_is_wall_cpu_time=False,
        rows=rows,
        batches=batches,
        sessions=summaries,
    )

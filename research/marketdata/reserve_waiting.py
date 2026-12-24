"""Fresh three-policy waiting trial with fixed gates and measured inbox returns."""

import argparse
import base64
from collections import Counter
from hashlib import sha256
import json
import multiprocessing as mp
from pathlib import Path
from queue import Empty, Full
import sys
import time
from urllib.request import Request, urlopen
from uuid import uuid4

from research.clock_telemetry import ClockTelemetry
from research.marketdata import l2, paired_delivery as paired
from research.marketdata import bounded_waiting as previous
from research.marketdata import waiting_miss_diagnosis as diagnosis

LIMITS = paired.LIMITS
POLICIES = ("immediate", "bounded_wait", "reserve_wait")
WAIT_CAPS = dict(immediate=0, bounded_wait=4000000, reserve_wait=2000000)
MAX_CHECKS = 64
PLAN = dict(
    kind="FIXED_GATE_RESERVE_WAIT_TRIAL_V1",
    observer_limits=LIMITS,
    feature_path="Identical fast features for all three policies",
    legs=6,
    worker_launch_orders=[
        ["immediate", "bounded_wait", "reserve_wait"],
        ["bounded_wait", "reserve_wait", "immediate"],
        ["reserve_wait", "immediate", "bounded_wait"],
        ["immediate", "reserve_wait", "bounded_wait"],
        ["reserve_wait", "bounded_wait", "immediate"],
        ["bounded_wait", "immediate", "reserve_wait"],
    ],
    development_source_result_sha256="c9284f3ca25fa67f4d50f6c783cf38127e57b0627959a252e580b2726f558ee3",
    development_evidence="reports/bounded_quote_waiting_v1: 91/150 no-new-frame late resumptions and 34 in-flight crossings motivate 2ms rather than 4ms awaiting; fixed before fresh trials.",
    wait_caps_ns=WAIT_CAPS,
    maximum_checks_per_slot=MAX_CHECKS,
    queue_capacity_frames=32,
    maximum_source_frames=1000,
    join_timeout_seconds=3,
    source_window="All policies receive through the last original +5ms finish deadline.",
    stopping_rule="Six declared legs once each, regardless of outcomes; no outcome-driven retries or cap tuning.",
    safety_screen="Descriptive screen only: reserve has no more misses than 4ms in every leg and strictly fewer pooled. Report READY separately; no post-hoc utility weights or production promotion.",
    clock_scope="Same-host Linux monotonic software observations, not NIC/exchange one-way latency.",
    orders_enabled=False,
)
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/reserve_quote_waiting_v1"
check, Journal, strict_equal, read_rows = (
    paired.check,
    paired.Journal,
    paired.strict_equal,
    paired.read_rows,
)
shadow, native = paired.shadow, paired.native


def source_deadline(anchor):
    return l2.integer(
        anchor + LIMITS["slots"] * LIMITS["interval_ns"] + LIMITS["maximum_lateness_ns"]
    )


def packet_summary(packet):
    if packet is None:
        return None
    return dict(
        event_id=packet["event_id"],
        received_ns=packet["received_ns"],
        completed_ns=packet["completed_ns"],
        depth_complete=all(v is not None for v in packet["values"]["imbalance"].values()),
    )


def policy_check(policy, scheduled_ns, at_ns, processed_count, packet):
    check(policy in POLICIES and type(processed_count) is int and processed_count >= 0)
    s, t = l2.integer(scheduled_ns), l2.integer(at_ns)
    check(s <= t)
    summary = packet_summary(packet)
    eligible = (
        summary is not None
        and summary["depth_complete"]
        and summary["completed_ns"] < t
        and 0 <= t - summary["received_ns"] <= LIMITS["maximum_feature_age_ns"]
    )
    release = (
        "IMMEDIATE"
        if policy == "immediate"
        else "WAIT_BOUND_REACHED"
        if t >= s + WAIT_CAPS[policy]
        else "FRESH_FEATURE"
        if eligible
        else "WAIT"
    )
    return dict(
        at_ns=t,
        processed_count=processed_count,
        packet=summary,
        eligible=eligible,
        release=release,
        await_until_ns=s + WAIT_CAPS[policy],
    )


def worker(root, variant, metadata, envelope, inbox, ready):
    root = Path(root)
    journal = Journal(root / f"{variant}.jsonl")
    engine = paired.QueuedEngine(metadata, envelope, "candidate")
    slot, anchor, count = 0, None, 0
    outcome, failure = "COMPLETED", None
    impl = time.get_clock_info("monotonic").implementation
    probes = []
    await_ops = []
    try:
        ready.put(dict(variant=variant, clock_implementation=impl), timeout=1)
        start = inbox.get(timeout=8)
        check(start[0] == "start" and len(start) == 2)
        anchor = l2.integer(start[1])
        closed = False
        while slot < LIMITS["slots"] or not closed:
            now = time.monotonic_ns()
            check(now <= anchor + LIMITS["slots"] * LIMITS["interval_ns"] + 2500000000)
            awaiting = False
            while slot < LIMITS["slots"] and now >= anchor + (slot + 1) * LIMITS["interval_ns"]:
                scheduled = anchor + (slot + 1) * LIMITS["interval_ns"]
                probe = policy_check(variant, scheduled, time.monotonic_ns(), count, engine.packet)
                check(len(probes) < MAX_CHECKS)
                probes.append(probe)
                if probe["release"] == "WAIT":
                    awaiting = True
                    break
                event = engine.decision(slot, scheduled)
                journal.write(
                    dict(
                        kind="decision",
                        event=event,
                        policy_checks=probes,
                        await_operations=await_ops,
                    )
                )
                probes = []
                await_ops = []
                slot += 1
                now = time.monotonic_ns()
            if closed:
                check(slot == LIMITS["slots"])
                break
            timeout = 0.002
            if slot < LIMITS["slots"]:
                target = (
                    anchor
                    + (slot + 1) * LIMITS["interval_ns"]
                    + (WAIT_CAPS[variant] if awaiting else 0)
                )
                timeout = max(0.000001, (target - time.monotonic_ns()) / 1e9)
                if not awaiting:
                    timeout = min(0.002, timeout)
            called = time.monotonic_ns()
            if awaiting:
                requested = max(1000, target - called)
                timeout = requested / 1e9
            else:
                requested = None
            try:
                event = inbox.get(timeout=timeout)
            except Empty:
                if awaiting:
                    await_ops.append(
                        dict(
                            called_ns=called,
                            returned_ns=time.monotonic_ns(),
                            requested_timeout_ns=requested,
                            result="timeout",
                            frame_id=None,
                        )
                    )
                continue
            if awaiting:
                await_ops.append(
                    dict(
                        called_ns=called,
                        returned_ns=time.monotonic_ns(),
                        requested_timeout_ns=requested,
                        result=event[0],
                        frame_id=event[1] if event[0] == "wire" else None,
                    )
                )
            if event[0] == "end":
                check(len(event) == 2 and event[1] is True)
                check(time.monotonic_ns() >= anchor + LIMITS["slots"] * LIMITS["interval_ns"])
                closed = True
            else:
                check(event[0] == "wire" and len(event) == 4 and event[1] == count + 1)
                count += 1
                row = engine.wire(
                    event[3], received_ns=event[2], connection_id=envelope["clock_id"]
                )
                journal.write(dict(kind="processed", frame_id=count, event=row))
                check(row["receipt"]["status"] != "REJECTED")
    except Exception as error:
        outcome, failure = "RETAINED_FAILURE", type(error).__name__
    finally:
        if probes:
            journal.write(
                dict(
                    kind="aborted_wait", slot=slot, policy_checks=probes, await_operations=await_ops
                )
            )
        if anchor is not None:
            for i in range(slot, LIMITS["slots"]):
                journal.write(shadow.unobserved(i, anchor + (i + 1) * LIMITS["interval_ns"]))
        journal.close()
        (root / f"{variant}-status.json").write_bytes(
            shadow.source.encoded(
                dict(
                    variant=variant,
                    outcome=outcome,
                    failure_class=failure,
                    anchor_ns=anchor,
                    processed_frames=count,
                    clock_implementation=impl,
                )
            )
        )


def capture_leg(root, order):
    from websocket import create_connection, WebSocketTimeoutException

    root.mkdir()
    try:
        req = Request(LIMITS["metadata_url"], headers=LIMITS["metadata_headers"])
        with urlopen(req, timeout=5) as response:
            check(response.status == 200)
            body = response.read(1000001)
        check(len(body) <= 1000000)
        (root / "metadata-response.json").write_bytes(body)
        metadata = l2.decode(body)
        native.metadata(metadata)
    except Exception as error:
        (root / "preflight.json").write_bytes(
            shadow.source.encoded(dict(status="FAILED", error_class=type(error).__name__))
        )
        return
    (root / "preflight.json").write_bytes(
        shadow.source.encoded(dict(status="OK", error_class=None))
    )
    envelope = dict(clock_id=uuid4().hex, available_ns=time.monotonic_ns())
    (root / "metadata-envelope.json").write_bytes(shadow.source.encoded(envelope))
    context = mp.get_context("spawn")
    queues = {v: context.Queue(maxsize=PLAN["queue_capacity_frames"]) for v in POLICIES}
    ready = context.Queue(maxsize=len(POLICIES))
    workers = {
        v: context.Process(target=worker, args=(str(root), v, metadata, envelope, queues[v], ready))
        for v in POLICIES
    }
    ws, anchor, count = None, None, 0
    outcome, failure, started = "COMPLETED", None, []
    clocks = []
    raw = Journal(root / "raw.jsonl")
    dispatched = Journal(root / "dispatch.jsonl")
    try:
        check(sys.platform == "linux")
        for variant in order:
            workers[variant].start()
            started.append(variant)
        clocks = [ready.get(timeout=8) for _ in POLICIES]
        impl = time.get_clock_info("monotonic").implementation
        check(
            {r["variant"] for r in clocks} == set(POLICIES)
            and all(r["clock_implementation"] == impl for r in clocks)
        )
        anchor = time.monotonic_ns()
        for variant in POLICIES:
            queues[variant].put(("start", anchor), timeout=1)
        with ClockTelemetry(root / "clock.jsonl"):
            ws = create_connection(LIMITS["endpoint"], timeout=3)
            ws.send(json.dumps(shadow.source.PROFILE["feeds"][0]["subscribe"][0]))
            ws.settimeout(0.002)
            end = source_deadline(anchor)
            while time.monotonic_ns() < end:
                check(all(workers[v].is_alive() for v in POLICIES))
                try:
                    payload = ws.recv()
                except WebSocketTimeoutException:
                    continue
                received = time.monotonic_ns()
                check(type(payload) in (str, bytes) and len(payload) > 0)
                payload = payload.encode() if type(payload) is str else payload
                check(
                    len(payload) <= LIMITS["maximum_frame_bytes"]
                    and count < PLAN["maximum_source_frames"]
                )
                count += 1
                raw.write(
                    dict(
                        frame_id=count,
                        received_ns=received,
                        payload_base64=base64.b64encode(payload).decode(),
                    )
                )
                dispatch_order = PLAN["worker_launch_orders"][
                    (count - 1) % len(PLAN["worker_launch_orders"])
                ]
                dispatch, accepted = {}, []
                try:
                    for variant in dispatch_order:
                        dispatch[variant] = time.monotonic_ns()
                        queues[variant].put(("wire", count, received, payload), timeout=0.1)
                        accepted.append(variant)
                finally:
                    dispatched.write(
                        dict(
                            frame_id=count,
                            dispatch_order=dispatch_order,
                            dispatch_started_ns=dispatch,
                            accepted=accepted,
                        )
                    )
    except Exception as error:
        outcome, failure = "RETAINED_FAILURE", type(error).__name__
    finally:
        if ws is not None:
            try:
                ws.close(timeout=0.2)
            except Exception:
                outcome, failure = "RETAINED_FAILURE", "ShutdownFailure"
        for variant in started:
            try:
                queues[variant].put(("end", outcome == "COMPLETED"), timeout=1)
            except Full:
                outcome, failure = "RETAINED_FAILURE", "QueueCloseFailure"
        for variant in started:
            workers[variant].join(timeout=PLAN["join_timeout_seconds"])
            if workers[variant].is_alive():
                workers[variant].terminate()
                workers[variant].join(timeout=1)
                outcome, failure = "RETAINED_FAILURE", "WorkerStopFailure"
        raw.close()
        dispatched.close()
        for queue in [*queues.values(), ready]:
            queue.cancel_join_thread()
            queue.close()
    (root / "status.json").write_bytes(
        shadow.source.encoded(
            dict(
                outcome=outcome,
                failure_class=failure,
                anchor_ns=anchor,
                raw_frames=count,
                worker_launch_order=order,
                ready_clocks=clocks,
                parent_clock_implementation=time.get_clock_info("monotonic").implementation,
            )
        )
    )


def methods():
    base = Path(__file__).resolve().parents[2]
    return {
        **previous.methods(),
        "research/marketdata/waiting_miss_diagnosis.py": sha256(
            Path(diagnosis.__file__).read_bytes()
        ).hexdigest(),
        str(Path(__file__).relative_to(base)): sha256(Path(__file__).read_bytes()).hexdigest(),
    }


def capture(root):
    root = Path(root)
    check(not root.exists())
    root.mkdir(parents=True)
    (root / "plan.json").write_bytes(shadow.source.encoded(PLAN))
    (root / "methods.json").write_bytes(shadow.source.encoded(methods()))
    for i, order in enumerate(PLAN["worker_launch_orders"]):
        capture_leg(root / f"leg-{i:02d}", order)


def verify_checks(
    probes,
    policy,
    scheduled,
    history,
    timings,
    previous_count,
    previous_finish,
    current_count,
    decision,
):
    check(type(probes) is list and 0 < len(probes) <= MAX_CHECKS)
    if policy == "immediate":
        check(len(probes) == 1)
    prior_count, prior_at = previous_count, scheduled
    for i, probe in enumerate(probes):
        count, at = probe["processed_count"], l2.integer(probe["at_ns"])
        check(type(count) is int and prior_count <= count <= current_count and prior_at <= at)
        if i:
            check(count - prior_count <= 1)
        packet, completed = history[count]
        check(at >= completed and at >= previous_finish)
        if count < current_count:
            check(at <= timings[count + 1]["processing_started_ns"])
        strict_equal(probe, policy_check(policy, scheduled, at, count, packet))
        check((probe["release"] == "WAIT") == (i < len(probes) - 1))
        prior_count, prior_at = count, at
    check(
        probes[-1]["processed_count"] == current_count
        and probes[-1]["at_ns"] <= decision["started_ns"]
    )


def verify_awaits(ops, probes, policy, scheduled, timings, frames, dispatches):
    check(type(ops) is list and len(ops) == len(probes) - 1)
    for i, op in enumerate(ops):
        first, last = probes[i], probes[i + 1]
        called, returned, requested = [
            l2.integer(op[k]) for k in ["called_ns", "returned_ns", "requested_timeout_ns"]
        ]
        check(first["release"] == "WAIT" and first["at_ns"] <= called <= returned <= last["at_ns"])
        check(requested == max(1000, scheduled + WAIT_CAPS[policy] - called))
        check(set(op) == {"called_ns", "returned_ns", "requested_timeout_ns", "result", "frame_id"})
        if op["result"] == "wire":
            fid = op["frame_id"]
            check(
                type(fid) is int and fid == last["processed_count"] == first["processed_count"] + 1
            )
            check(
                frames[fid - 1]["received_ns"] <= returned <= timings[fid]["processing_started_ns"]
            )
            check(dispatches[fid - 1]["dispatch_started_ns"][policy] <= returned)
        else:
            check(op["result"] in ("timeout", "end") and op["frame_id"] is None)
            check(first["processed_count"] == last["processed_count"])


def pair_counts(decisions, status):
    from itertools import combinations

    result = {}
    for left, right in combinations(POLICIES, 2):
        c = Counter(
            "both"
            if a["status"] == status and b["status"] == status
            else "left_only"
            if a["status"] == status
            else "right_only"
            if b["status"] == status
            else "neither"
            for a, b in zip(decisions[left], decisions[right], strict=True)
        )
        result[left + "__" + right] = {
            k: c[k] for k in ["both", "left_only", "right_only", "neither"]
        }
    return result


def inspect_leg(root, index):
    pre = l2.decode((root / "preflight.json").read_bytes())
    if pre["status"] == "FAILED":
        check({p.name for p in root.iterdir()} <= {"preflight.json", "metadata-response.json"})
        missing = {
            p: [dict(status="NOT_OBSERVED") for _ in range(LIMITS["slots"])] for p in POLICIES
        }
        return dict(
            leg=index,
            outcome="PREFLIGHT_FAILED",
            status_counts={p: {"NOT_OBSERVED": LIMITS["slots"]} for p in POLICIES},
            ready_pairs=pair_counts(missing, "READY"),
            missed_pairs=pair_counts(missing, "MISSED_SLOT"),
            matched_computed_frames=0,
            exact_feature_matches=0,
            common_source_frames=0,
            policy_details={},
        )
    strict_equal(pre, dict(status="OK", error_class=None))
    names = {
        "preflight.json",
        "metadata-response.json",
        "metadata-envelope.json",
        "raw.jsonl",
        "dispatch.jsonl",
        "status.json",
        "clock.jsonl",
        *[f"{p}{suffix}" for p in POLICIES for suffix in [".jsonl", "-status.json"]],
    }
    check({p.name for p in root.iterdir()} == names)
    meta = l2.decode((root / "metadata-response.json").read_bytes())
    env = l2.decode((root / "metadata-envelope.json").read_bytes())
    state = l2.decode((root / "status.json").read_bytes())
    anchor = l2.integer(state["anchor_ns"])
    check(env["available_ns"] <= anchor)
    strict_equal(state["worker_launch_order"], PLAN["worker_launch_orders"][index])
    check(state["outcome"] in ("COMPLETED", "RETAINED_FAILURE"))
    check((state["failure_class"] is None) == (state["outcome"] == "COMPLETED"))
    clocks = state["ready_clocks"]
    check(len(clocks) == len(POLICIES) and {r["variant"] for r in clocks} == set(POLICIES))
    check(all(r["clock_implementation"] == state["parent_clock_implementation"] for r in clocks))
    frames = read_rows(root / "raw.jsonl")
    dispatches = read_rows(root / "dispatch.jsonl")
    check(
        type(state["raw_frames"]) is int
        and state["raw_frames"] == len(frames) <= PLAN["maximum_source_frames"]
    )
    check(len(dispatches) == len(frames))
    previous_at = env["available_ns"]
    for i, (frame, sent) in enumerate(zip(frames, dispatches, strict=True), 1):
        check(
            type(frame["frame_id"]) is int
            and frame["frame_id"] == i
            and type(sent["frame_id"]) is int
            and sent["frame_id"] == i
        )
        received = l2.integer(frame["received_ns"])
        check(received >= previous_at)
        previous_at = received
        raw = base64.b64decode(frame["payload_base64"], validate=True)
        check(0 < len(raw) <= LIMITS["maximum_frame_bytes"])
        order = PLAN["worker_launch_orders"][(i - 1) % len(PLAN["worker_launch_orders"])]
        strict_equal(sent["dispatch_order"], order)
        check(set(sent["dispatch_started_ns"]) <= set(POLICIES))
        for at in sent["dispatch_started_ns"].values():
            check(l2.integer(at) >= received)
        check(sent["accepted"] == order[: len(sent["accepted"])])
        if state["outcome"] == "COMPLETED":
            strict_equal(sent["accepted"], order)
    decisions, outputs, details = {p: [] for p in POLICIES}, {p: {} for p in POLICIES}, {}
    worker_outcomes = []
    for policy in POLICIES:
        status = l2.decode((root / f"{policy}-status.json").read_bytes())
        check(status["variant"] == policy and status["anchor_ns"] == anchor)
        check(status["outcome"] in ("COMPLETED", "RETAINED_FAILURE"))
        check((status["failure_class"] is None) == (status["outcome"] == "COMPLETED"))
        check(status["clock_implementation"] == state["parent_clock_implementation"])
        worker_outcomes.append(status["outcome"])
        engine = paired.QueuedEngine(meta, env, "candidate")
        count, previous_count, previous_finish = 0, 0, env["available_ns"]
        history = {0: (None, env["available_ns"])}
        timings = {}
        released = []
        suffix = False
        packet_times = []
        wait_metrics = []
        for row in read_rows(root / f"{policy}.jsonl"):
            if row["kind"] == "processed":
                check(not suffix and type(row["frame_id"]) is int and row["frame_id"] == count + 1)
                count += 1
                check(count <= len(frames))
                frame = frames[count - 1]
                sent = dispatches[count - 1]
                check(policy in sent["dispatch_started_ns"])
                event = row["event"]
                check(event["processing_started_ns"] >= sent["dispatch_started_ns"][policy])
                engine.now = iter(
                    event[k] for k in ["processing_started_ns", "book_read_ns", "completed_ns"]
                ).__next__
                expected = engine.wire(
                    base64.b64decode(frame["payload_base64"], validate=True),
                    received_ns=frame["received_ns"],
                    connection_id=env["clock_id"],
                )
                strict_equal(expected, event)
                history[count] = (engine.packet, event["completed_ns"])
                timings[count] = event
                if event["feature_packet"] is not None:
                    outputs[policy][count] = native.encoded(event["feature_packet"]["values"])
                    packet_times.append(event["completed_ns"] - frame["received_ns"])
            elif row["kind"] == "aborted_wait":
                check(
                    status["outcome"] == "RETAINED_FAILURE"
                    and row["slot"] == len(decisions[policy])
                )
                check(
                    len(row["policy_checks"]) <= MAX_CHECKS
                    and len(row["await_operations"]) <= MAX_CHECKS
                )
            else:
                slot = len(decisions[policy])
                check(slot < LIMITS["slots"])
                scheduled = anchor + (slot + 1) * LIMITS["interval_ns"]
                if row["kind"] == "unobserved":
                    suffix = True
                    check(status["outcome"] == "RETAINED_FAILURE")
                    strict_equal(row, shadow.unobserved(slot, scheduled))
                    event = row
                else:
                    check(
                        row["kind"] == "decision"
                        and not suffix
                        and set(row) == {"kind", "event", "policy_checks", "await_operations"}
                    )
                    event = row["event"]
                    verify_checks(
                        row["policy_checks"],
                        policy,
                        scheduled,
                        history,
                        timings,
                        previous_count,
                        previous_finish,
                        count,
                        event,
                    )
                    verify_awaits(
                        row["await_operations"],
                        row["policy_checks"],
                        policy,
                        scheduled,
                        timings,
                        frames,
                        dispatches,
                    )
                    engine.now = iter(event[k] for k in ["started_ns", "finished_ns"]).__next__
                    strict_equal(event, engine.decision(slot, scheduled))
                    previous_count, previous_finish = count, event["finished_ns"]
                    released.append(row)
                    for op in row["await_operations"]:
                        if op["result"] == "timeout":
                            wait_metrics.append(
                                op["returned_ns"] - op["called_ns"] - op["requested_timeout_ns"]
                            )
                decisions[policy].append(event)
        check(len(decisions[policy]) == LIMITS["slots"] and status["processed_frames"] == count)
        if status["outcome"] == "COMPLETED":
            check(count == len(frames))
        details[policy] = dict(
            observed_decisions=len(released),
            release_counts=dict(
                sorted(Counter(r["policy_checks"][-1]["release"] for r in released).items())
            ),
            slots_with_wait_check=sum(
                any(p["release"] == "WAIT" for p in r["policy_checks"]) for r in released
            ),
            timeout_return_offset_ns=shadow.distribution(wait_metrics),
            early_timeout_returns=sum(v < 0 for v in wait_metrics),
            observed_check_to_selection_ns=shadow.distribution(
                [r["event"]["started_ns"] - r["policy_checks"][0]["at_ns"] for r in released]
            ),
            selection_start_lateness_ns=shadow.distribution(
                [r["event"]["lateness_ns"] for r in released]
            ),
            receive_to_feature_complete_ns=shadow.distribution(packet_times),
        )
    common = set.intersection(*(set(outputs[p]) for p in POLICIES))
    equal = sum(len({outputs[p][i] for p in POLICIES}) == 1 for i in common)
    clock = read_rows(root / "clock.jsonl")
    check(len(clock) == 2 and [r["phase"] for r in clock] == ["before_session", "after_session"])
    check(clock[0]["monotonic_ns"] <= clock[1]["monotonic_ns"])
    if state["outcome"] == "COMPLETED":
        check(clock[-1]["monotonic_ns"] >= source_deadline(anchor))
    return dict(
        leg=index,
        outcome="COMPLETED"
        if state["outcome"] == "COMPLETED" and all(v == "COMPLETED" for v in worker_outcomes)
        else "RETAINED_FAILURE",
        status_counts={
            p: dict(sorted(Counter(r["status"] for r in decisions[p]).items())) for p in POLICIES
        },
        ready_pairs=pair_counts(decisions, "READY"),
        missed_pairs=pair_counts(decisions, "MISSED_SLOT"),
        common_source_frames=len(frames),
        matched_computed_frames=len(common),
        exact_feature_matches=equal,
        policy_details=details,
        clock_diagnostics=dict(
            samples=2, ntp_available_samples=sum(r["ntp"]["available"] is True for r in clock)
        ),
    )


def fingerprint(root):
    check(root.is_dir() and not root.is_symlink())
    paths = list(root.rglob("*"))
    check(len(paths) <= 110 and all(not p.is_symlink() for p in paths))
    files = sorted(p for p in paths if p.is_file())
    check(sum(p.stat().st_size for p in files) <= 260000000)
    return {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in files}


def inspect(root):
    root = Path(root)
    before = fingerprint(root)
    check(
        {p.name for p in root.iterdir()}
        == {"plan.json", "methods.json", *[f"leg-{i:02d}" for i in range(PLAN["legs"])]}
    )
    strict_equal(l2.decode((root / "plan.json").read_bytes()), PLAN)
    strict_equal(l2.decode((root / "methods.json").read_bytes()), methods())
    legs = [inspect_leg(root / f"leg-{i:02d}", i) for i in range(PLAN["legs"])]
    check(before == fingerprint(root))
    counts = {
        p: dict(sorted(sum((Counter(leg["status_counts"][p]) for leg in legs), Counter()).items()))
        for p in POLICIES
    }
    pooled = {
        name: {
            key: dict(sum((Counter(leg[name][key]) for leg in legs), Counter()))
            for key in legs[0][name]
        }
        for name in ["ready_pairs", "missed_pairs"]
    }
    pooled = {
        name: {
            key: {
                cell: counts.get(cell, 0) for cell in ("both", "left_only", "right_only", "neither")
            }
            for key, counts in pairs.items()
        }
        for name, pairs in pooled.items()
    }

    def misses(leg, policy):
        return leg["status_counts"][policy].get("MISSED_SLOT", 0)

    screen = (
        all(
            leg["outcome"] == "COMPLETED"
            and leg["exact_feature_matches"] == leg["matched_computed_frames"]
            for leg in legs
        )
        and all(misses(leg, "reserve_wait") <= misses(leg, "bounded_wait") for leg in legs)
        and counts["reserve_wait"].get("MISSED_SLOT", 0)
        < counts["bounded_wait"].get("MISSED_SLOT", 0)
    )
    return dict(
        kind=PLAN["kind"],
        evidence_kind="supplied",
        source_files_sha256=before,
        legs=legs,
        declared_paired_triplets=PLAN["legs"] * LIMITS["slots"],
        observer_decisions=PLAN["legs"] * LIMITS["slots"] * len(POLICIES),
        status_counts=counts,
        ready_pairs=pooled["ready_pairs"],
        missed_pairs=pooled["missed_pairs"],
        matched_computed_frames=sum(leg["matched_computed_frames"] for leg in legs),
        exact_feature_matches=sum(leg["exact_feature_matches"] for leg in legs),
        descriptive_deadline_safety_screen=screen,
        wait_caps_ns=WAIT_CAPS,
        fixed_timing_limits={
            k: LIMITS[k]
            for k in ["slots", "interval_ns", "maximum_lateness_ns", "maximum_feature_age_ns"]
        },
        feature_implementation_identical=True,
        pure_os_queue_cause_identified=False,
        new_financial_holdout=False,
        statistical_inference_performed=False,
        clocks_qualified=False,
        production_policy_selected=False,
        economic_outcomes_computed=0,
        account_actions=0,
        deployment_authorized=False,
        scope="Six fixed-budget fresh same-source legs, three independent processes and identical fast features. Launch/dispatch order balance does not isolate shared-host contention or source phase. Only the wait target changes; original actual-finish gates remain. Safety screen is descriptive and READY is reported separately. No financial or deployment conclusion.",
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["capture", "inspect"])
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.mode == "capture":
            capture(args.source)
        print(json.dumps(inspect(args.source), sort_keys=True, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ArithmeticError, StopIteration):
        print(
            "BLOCKED_RESERVE_WAIT: shared source, await returns, causal checks or fixed gates did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

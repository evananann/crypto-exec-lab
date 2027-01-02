"""Bounded engineering qualification and unarmed runtime/start freeze.

No trading, cohort launch, replacement attempt or outcome-dependent sampling.
"""

import argparse
from hashlib import sha256
import multiprocessing as mp
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import time

from research.marketdata import four_arm_capture as capture
from research.marketdata import execution_eligibility_protocol as protocol

check, strict_equal = capture.check, capture.strict_equal
ROOT = Path(__file__).resolve().parents[2]
PUBLICATION = ROOT / "reports/four_arm_live_qualification_v1"
ATTEMPTS = 4
SPACING = 150000000000
ADMISSION = 15000000000
WATCHDOG = 120000000000
PLAN = dict(
    schema_version="four-arm-engineering-qualification-v1",
    purpose="ENGINEERING_QUALIFICATION_ONLY",
    attempts=ATTEMPTS,
    spacing_ns=SPACING,
    admission_ns=ADMISSION,
    watchdog_ns=WATCHDOG,
    slots_per_arm_attempt=1200,
    observer_decisions=19200,
    post_slots_per_arm=2400,
    launch_orders=protocol.launch_orders()[:ATTEMPTS],
    selection="Four original UTC slots, balanced first Latin block; no inspection of READY, gate signs or policy gains between attempts. No replacement, extension, alternate endpoint or retry of the cohort. Only inability to prove a prior process group stopped cancels the remaining slots.",
    qualification="All four attempts complete, native output-set/value parity, all 1200 slots per arm, and each worker's original phase control and non-null prefix packet exactly replay. No READY threshold, positive score, activation or candidate gain is required. Failures remain in the denominator and block qualification.",
    watchdog_probe="One additional no-network stalled-child probe, original 120s watchdog, not a market attempt or scientific sample. Record actual trigger/cleanup overshoot and prove process-group quiescence.",
    freeze="Prepare runtime methods, boot-scoped host and lock digests plus unarmed future-start template. Never start the 24-attempt prospective cohort here; do not treat this ephemeral environment as an always-on host or reuse these inspected qualification observations as holdout.",
    study_started=False,
    orders_enabled=False,
)


def encoded(value):
    return capture.native.encoded(value)


def load(path):
    return capture.l2.decode(Path(path).read_bytes())


def save_new(path, value):
    with Path(path).open("xb") as out:
        out.write(encoded(value))
        out.flush()
        os.fsync(out.fileno())


def methods():
    return {
        **capture.methods(),
        **{
            str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), Path(__file__).with_name("four_arm_live_report.py"))
        },
    }


def runtime_identity():
    check(sys.platform == "linux")
    clock = time.get_clock_info("monotonic")
    check(clock.monotonic and not clock.adjustable)
    files = {}
    for name in ("pyproject.toml", "uv.lock"):
        files[name] = sha256((ROOT / name).read_bytes()).hexdigest()
    return dict(
        schema_version="execution-runtime-identity-v1",
        host_scope="CURRENT_EPHEMERAL_BOOT_ONLY",
        boot_sha256=sha256(Path("/proc/sys/kernel/random/boot_id").read_bytes()).hexdigest(),
        hostname_sha256=sha256(platform.node().encode()).hexdigest(),
        system=platform.system(),
        release=platform.release(),
        machine=platform.machine(),
        python=platform.python_version(),
        executable_sha256=sha256(Path(sys.executable).resolve().read_bytes()).hexdigest(),
        affinity=sorted(os.sched_getaffinity(0)),
        monotonic=dict(
            implementation=clock.implementation,
            resolution_seconds=clock.resolution,
            monotonic=clock.monotonic,
            adjustable=clock.adjustable,
        ),
        dependencies=files,
        utc_synchronization_attested=False,
        persistence_attested=False,
    )


def make_plan(root, start_utc_ns):
    check(type(start_utc_ns) is int)
    before, wall, after = time.monotonic_ns(), time.time_ns(), time.monotonic_ns()
    check(start_utc_ns >= wall + 30000000000)
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    plan = dict(
        plan=PLAN,
        methods=methods(),
        runtime=runtime_identity(),
        protocol_sha256=sha256(protocol.bundle()["protocol.json"]).hexdigest(),
        source_commit=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        mapping=dict(monotonic_before_ns=before, utc_ns=wall, monotonic_after_ns=after),
        start_utc_ns=start_utc_ns,
        start_monotonic_ns=after + start_utc_ns - wall,
    )
    save_new(root / "qualification-plan.json", plan)
    return plan


def check_plan(plan, *, host=True):
    strict_equal(plan["plan"], PLAN)
    strict_equal(plan["methods"], methods())
    check(plan["protocol_sha256"] == sha256(protocol.bundle()["protocol.json"]).hexdigest())
    mapping = plan["mapping"]
    check(mapping["monotonic_before_ns"] <= mapping["monotonic_after_ns"])
    check(
        plan["start_monotonic_ns"]
        == mapping["monotonic_after_ns"] + plan["start_utc_ns"] - mapping["utc_ns"]
    )
    if host:
        strict_equal(plan["runtime"], runtime_identity())


def admission(plan, attempt, utc_ns, monotonic_ns, safe=True):
    check(type(attempt) is int and 0 <= attempt < ATTEMPTS)
    utc_due = plan["start_utc_ns"] + attempt * SPACING
    mono_due = plan["start_monotonic_ns"] + attempt * SPACING
    if not safe:
        status = "CANCELED_UNSAFE_STOP"
    elif utc_ns > utc_due + ADMISSION or monotonic_ns > mono_due + ADMISSION:
        status = "MISSED_START"
    elif utc_ns < utc_due or monotonic_ns < mono_due:
        status = "WAIT"
    else:
        status = "ADMIT"
    return dict(
        attempt=attempt,
        status=status,
        due_utc_ns=utc_due,
        due_monotonic_ns=mono_due,
        utc_ns=utc_ns,
        monotonic_ns=monotonic_ns,
        utc_lateness_ns=utc_ns - utc_due,
        monotonic_lateness_ns=monotonic_ns - mono_due,
        original_slots_per_arm=1200,
    )


def _stall_child(root, attempt):
    os.setsid()
    save_new(
        Path(root) / "stalled-child.json",
        dict(attempt=attempt, pid=os.getpid(), network_enabled=False),
    )
    while True:
        time.sleep(1)


def group_absent(pid):
    try:
        os.killpg(pid, 0)
    except ProcessLookupError:
        return True
    return False


def run_attempt(root, attempt, deadline_monotonic_ns, deadline_utc_ns, *, probe=False):
    """Own the process group; absolute slot deadline includes startup lateness."""
    root = Path(root)
    root.mkdir()
    save_new(
        root / "manifest.json",
        dict(
            purpose="ENGINEERING_WATCHDOG_ONLY" if probe else "ENGINEERING_QUALIFICATION_ONLY",
            attempt=attempt,
            plan=capture.PLAN,
            methods=capture.methods(),
            study_started=False,
            capture_ready=False,
            orders_enabled=False,
        ),
    )
    child = _stall_child if probe else capture._qualification_child
    process = mp.get_context("spawn").Process(
        target=child, args=(str(root) if probe else str(root / "source"), attempt)
    )
    began = time.monotonic_ns()
    remaining = min(deadline_monotonic_ns - began, deadline_utc_ns - time.time_ns(), WATCHDOG)
    check(remaining > 0)
    process.start()
    # Process creation and import are inside the same absolute envelope.
    remaining = max(
        0,
        min(
            deadline_monotonic_ns - time.monotonic_ns(), deadline_utc_ns - time.time_ns(), WATCHDOG
        ),
    )
    process.join(timeout=remaining / 1e9)
    trigger = time.monotonic_ns()
    timed_out = process.is_alive()
    if timed_out:
        try:
            if os.getpgid(process.pid) == process.pid:
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
        except ProcessLookupError:
            pass
        process.join(timeout=1)
    stopped = not process.is_alive() and group_absent(process.pid)
    finished = time.monotonic_ns()
    result = dict(
        timed_out=timed_out,
        exitcode=process.exitcode,
        stopped=stopped,
        original_slots_per_arm=1200,
        study_started=False,
        capture_ready=False,
        started_ns=began,
        trigger_ns=trigger,
        finished_ns=finished,
        deadline_ns=deadline_monotonic_ns,
        deadline_utc_ns=deadline_utc_ns,
        trigger_overshoot_ns=max(0, trigger - deadline_monotonic_ns) if timed_out else None,
        probe=probe,
    )
    save_new(root / "qualification-status.json", result)
    return result


def run(root, *, allow_public_network=False):
    check(allow_public_network is True)
    root = Path(root)
    plan = load(root / "qualification-plan.json")
    check_plan(plan)
    # Exclusive journal prevents restart/catch-up replay of market requests.
    with (root / "admissions.jsonl").open("x") as journal:
        safe = True
        for attempt in range(ATTEMPTS):
            while True:
                row = admission(plan, attempt, time.time_ns(), time.monotonic_ns(), safe)
                if row["status"] != "WAIT":
                    break
                time.sleep(
                    min(1, max(0.001, (row["due_monotonic_ns"] - row["monotonic_ns"]) / 1e9))
                )
            row["operation"] = None
            if row["status"] == "ADMIT":
                try:
                    operation = run_attempt(
                        root / f"attempt-{attempt:02d}",
                        attempt,
                        row["due_monotonic_ns"] + WATCHDOG,
                        row["due_utc_ns"] + WATCHDOG,
                    )
                    row["operation"] = operation
                    safe = operation["stopped"]
                except Exception as error:
                    row["operation"] = dict(error_class=type(error).__name__, stopped=False)
                    safe = False
            journal.write(encoded(row).decode() + "\n")
            journal.flush()
            os.fsync(journal.fileno())
    save_new(
        root / "completion.json",
        dict(
            attempts=ATTEMPTS,
            safe=safe,
            runtime_after=runtime_identity(),
            study_started=False,
            orders_enabled=False,
        ),
    )


def freeze_template(qualification_digest, runtime, qualified):
    check(type(qualification_digest) is str and len(qualification_digest) == 64)
    return dict(
        schema_version="execution-runtime-start-freeze-v1",
        status="PREPARED_NOT_ARMED",
        qualification_bundle_sha256=qualification_digest,
        qualification_passed=qualified,
        runtime=runtime,
        methods=methods(),
        protocol_sha256=sha256(protocol.bundle()["protocol.json"]).hexdigest(),
        future_start_utc_ns=None,
        utc_attempt_slots=[],
        runtime_commit=None,
        required_attempts=24,
        spacing_ns=SPACING,
        admission_ns=ADMISSION,
        watchdog_ns=WATCHDOG,
        observer_decisions=115200,
        post_slots_per_arm=14400,
        blockers=[
            "Qualify cohort admission/cancellation and durable state on the intended host.",
            "Bind the merged runtime commit, exact qualification bundle and same host/runtime.",
            "Freeze a genuinely future UTC T0 and all 24 immutable UTC slots before any cohort request.",
            "No persistent host or UTC synchronization is attested by this ephemeral-cloud qualification.",
        ],
        study_started=False,
        capture_ready=False,
        orders_enabled=False,
    )


def validate_start(manifest, now_utc_ns, runtime):
    """Fail closed: a prepared template can never authorize collection."""
    check(manifest["status"] == "ARMED_FOR_PROSPECTIVE_CAPTURE")
    check(manifest["qualification_passed"] is True)
    check(manifest["capture_ready"] is True and manifest["study_started"] is False)
    check(manifest["orders_enabled"] is False)
    check(manifest["blockers"] == [])
    check(type(manifest["runtime_commit"]) is str and len(manifest["runtime_commit"]) == 40)
    check(type(now_utc_ns) is int and type(manifest["future_start_utc_ns"]) is int)
    check(manifest["future_start_utc_ns"] > now_utc_ns)
    strict_equal(manifest["runtime"], runtime)
    strict_equal(manifest["methods"], methods())
    check(manifest["protocol_sha256"] == sha256(protocol.bundle()["protocol.json"]).hexdigest())
    strict_equal(
        manifest["utc_attempt_slots"],
        [manifest["future_start_utc_ns"] + i * SPACING for i in range(24)],
    )
    check(manifest["required_attempts"] == 24 and manifest["spacing_ns"] == SPACING)
    check(manifest["admission_ns"] == ADMISSION and manifest["watchdog_ns"] == WATCHDOG)
    check(manifest["observer_decisions"] == 115200 and manifest["post_slots_per_arm"] == 14400)
    # This only validates structure. No cohort runner or arming action is exposed.
    return dict(
        structural_validation=True, source_authenticity_verified=False, launch_authorized=False
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "run", "watchdog"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--start-utc-ns", type=int)
    parser.add_argument("--allow-public-network", action="store_true")
    args = parser.parse_args()
    if args.command == "plan":
        make_plan(args.root, args.start_utc_ns)
    elif args.command == "run":
        run(args.root, allow_public_network=args.allow_public_network)
    else:
        began, wall = time.monotonic_ns(), time.time_ns()
        run_attempt(args.root, 0, began + WATCHDOG, wall + WATCHDOG, probe=True)


if __name__ == "__main__":
    main()

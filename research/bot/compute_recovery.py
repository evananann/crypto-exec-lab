"""Read-only compute-journal recovery audits and isolated process-death fixtures."""

import argparse
from html import escape
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys

from research.bot import core, compute_timing as timing, design_restore

PUBLICATION = core.ROOT / "reports/compute_recovery_20261214"
CONTENT = {
    "protocol.json",
    "observations.json",
    "intents.jsonl",
    "receipts.jsonl",
    "result.json",
    "README.md",
    "report.html",
    "checksums.json",
}
CASES = {
    "before_commit": "EMPTY_STARTED_ATTEMPT",
    "torn_intent": "TORN_LOG_TAIL",
    "after_intent_fsync": "UNACKNOWLEDGED_INTENT",
    "after_logs_fsync": "COMPLETE_LOGS_UNSEALED",
    "clean": "NORMAL_COMPLETE",
}
INTENT_FIELDS = {
    "sequence",
    "source_case",
    "previous_intent_sha256",
    "feature_sha256",
    "prediction_performed",
    "prediction_sha256",
    "feature_started_replay_ns",
    "feature_completed_replay_ns",
    "prediction_started_replay_ns",
    "prediction_completed_replay_ns",
}
ACK_FIELDS = {"sequence", "intent_sha256", "commit_started_replay_ns", "commit_ack_replay_ns"}
LIMITS = [
    "Local engineering recovery rehearsal on the fixed compute-timing workload only. The model is synthetic and inputs are retained source-derived witnesses; no strategy or account actions are executed.",
    "Only subprocesses created by this controller are terminated. Four instrumented fixtures pause at predetermined boundaries before SIGKILL; a fifth is the unmodified recorder's clean control. The partial-write fixture deliberately persists half an intent line before termination.",
    "A fresh reader process audits files after each writer exits. It recomputes deterministic source/model arithmetic for validation, but never resumes a producer, appends intents, creates acknowledgements or backfills timestamps.",
    "A complete intent without a recorded acknowledgement remains uncertain even in the fixture killed after fsync. Surviving bytes do not supply a missing producer-clock acknowledgement. Complete logs without the original final receipt remain unsealed.",
    "Torn tails are fingerprinted and left untouched. A valid prefix is a file/arithmetic observation, not permission to rerun an unknown operation. Corrupt complete records, invalid source bindings or inconsistent acknowledgements block the audit.",
    "This tests controlled process death, not kernel failure, hardware power loss, remote/WORM preservation, an exchange timeout, fill reconciliation, exactly-once trading or production restart qualification.",
    "Controller process IDs and return codes are locally reported observations. Artifact verification checks their internal consistency and file results, not independently authenticated process events or clock truth.",
    "Every fixed failure case remains. Expected incomplete states are successful fault handling, not failed market samples. No host, model, candidate, automatic resume, enrollment or deployment is authorized.",
]


def require(ok):
    if not ok:
        raise ValueError("Compute recovery evidence did not verify")


def snapshot(folder):
    folder = Path(folder)
    require(folder.is_dir() and not folder.is_symlink())
    require({p.name for p in folder.iterdir()} <= CONTENT and (folder / "protocol.json").is_file())
    return {p.name: read(p) for p in folder.iterdir()}


def read(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 8000000)
    with path.open("rb") as stream:
        value = stream.read(8000001)
    require(len(value) <= 8000000)
    return value


def inventory(raw):
    return {name: timing.models.trial.digest(value) for name, value in raw.items()}


def complete_lines(raw):
    lines = raw.splitlines(keepends=True)
    tail = lines.pop() if lines and not lines[-1].endswith(b"\n") else b""
    require(all(line.endswith(b"\n") for line in lines))
    return lines, dict(bytes=len(tail), sha256=timing.models.trial.digest(tail) if tail else None)


def audit_prefix(folder):
    """No journal writes, producer callbacks, acknowledgement repair or new clocks."""
    raw = snapshot(folder)
    p = core.strict_json(raw["protocol.json"])
    frozen = timing.model()
    expected = dict(
        kind="FIXED_OFFLINE_TIMING_WORKLOAD_V1",
        model_id=frozen["model_id"],
        bindings=timing.bindings(),
        illustrative_budget_ns=timing.BUDGET_NS,
        source_clock_alignment_authorized=False,
        host_qualification_authorized=False,
    )
    require(design_restore.equivalent(p, expected) and type(p["illustrative_budget_ns"]) is int)
    cases = timing.cases()
    ilines, itail = complete_lines(raw.get("intents.jsonl", b""))
    alines, atail = complete_lines(raw.get("receipts.jsonl", b""))
    require(len(alines) <= len(ilines) <= len(cases) == 390)
    intents, acks = [], []
    previous = timing.ZERO
    previous_end = 0
    for index, line in enumerate(ilines):
        intent = core.strict_json(line)
        require(timing.line(intent) == line and set(intent) == INTENT_FIELDS)
        key, witness = cases[index]
        require(type(intent["sequence"]) is int and intent["sequence"] == index)
        require(intent["source_case"] == key and intent["previous_intent_sha256"] == previous)
        row = timing.features.feature_row(
            int(witness["row"]["decision_time_ms"]), witness["source_quotes"]
        )
        performed = row["decision_status"] == "AVAILABLE"
        require(
            intent["feature_sha256"] == timing.models.trial.digest(core.encoded(row))
            and intent["prediction_performed"] is performed
        )
        require(
            intent["prediction_sha256"]
            == (
                timing.models.trial.digest(core.encoded(timing.predict(row, frozen)))
                if performed
                else None
            )
        )
        points = [
            intent[k]
            for k in (
                "feature_started_replay_ns",
                "feature_completed_replay_ns",
                "prediction_started_replay_ns",
                "prediction_completed_replay_ns",
            )
        ]
        require(all(timing.integer(a) <= timing.integer(b) for a, b in zip(points, points[1:])))
        require(points[0] >= previous_end)
        previous_end = points[-1]
        previous = timing.models.trial.digest(line)
        intents.append(intent)
    for index, line in enumerate(alines):
        ack = core.strict_json(line)
        require(timing.line(ack) == line and set(ack) == ACK_FIELDS)
        require(
            type(ack["sequence"]) is int
            and ack["sequence"] == index
            and ack["intent_sha256"] == timing.models.trial.digest(ilines[index])
        )
        timing.metrics(intents[index], ack)
        if index + 1 < len(intents):
            require(ack["commit_ack_replay_ns"] <= intents[index + 1]["feature_started_replay_ns"])
        acks.append(ack)
    normal = False
    invalid_seal = False
    if "checksums.json" in raw:
        try:
            timing.verify(folder)
            normal = True
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            ArithmeticError,
            RecursionError,
            UnicodeError,
        ):
            invalid_seal = True
    if normal:
        state = "NORMAL_COMPLETE"
    elif itail["bytes"] or atail["bytes"]:
        state = "TORN_LOG_TAIL"
    elif invalid_seal:
        state = "INVALID_FINAL_RECEIPT"
    elif len(intents) > len(acks):
        state = "UNACKNOWLEDGED_INTENT"
    elif len(intents) == 390:
        state = "COMPLETE_LOGS_UNSEALED"
    elif not intents:
        state = "EMPTY_STARTED_ATTEMPT"
    else:
        state = "ACKNOWLEDGED_PREFIX_ONLY"
    require(inventory(raw) == inventory(snapshot(folder)))
    return dict(
        kind="READ_ONLY_COMPUTE_PREFIX_AUDIT_V1",
        status=state,
        expected_opportunities=390,
        complete_intents=len(intents),
        recorded_commit_acknowledgements=len(acks),
        unacknowledged_intents=len(intents) - len(acks),
        opportunities_without_complete_intent=390 - len(intents),
        unacknowledged_source_cases=[r["source_case"] for r in intents[len(acks) :]],
        last_recorded_ack_sequence=len(acks) - 1 if acks else None,
        intent_tail=itail,
        receipt_tail=atail,
        missing_profile_files=sorted(CONTENT - set(raw)),
        input_files_sha256=inventory(raw),
        normal_receipt_verified=normal,
        automatic_resume_authorized=False,
        journal_mutated=False,
        producer_resumed=False,
        new_acknowledgements_created=False,
        missing_timestamps_backfilled=False,
        independent_process_authentication=False,
    )


def bindings():
    return {
        **timing.bindings(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
    }


def offline():
    def deny(event, args):
        if event in ("socket.connect", "socket.getaddrinfo"):
            raise RuntimeError("Network unavailable during recovery rehearsal")

    sys.addaudithook(deny)


def barrier(case):
    print(
        core.encoded(dict(kind="FAULT_BOUNDARY_READY", phase=case, pid=os.getpid()))
        .decode()
        .replace("\n", ""),
        flush=True,
    )
    sys.stdin.buffer.read(1)
    raise ValueError("Failure boundary must be terminated by its controller")


def writer(case, out):
    offline()
    out = Path(out)
    original_commit = timing.IntentSink.commit
    original_save = core.save
    if case in ("before_commit", "torn_intent", "after_intent_fsync"):

        def commit(self, raw):
            if case == "before_commit":
                barrier(case)
            elif case == "torn_intent":
                half = raw[: len(raw) // 2]
                require(self.stream.write(half) == len(half))
                self.stream.flush()
                os.fsync(self.stream.fileno())
                barrier(case)
            else:
                original_commit(self, raw)
                barrier(case)

        timing.IntentSink.commit = commit
    elif case == "after_logs_fsync":

        def save(path, value):
            if Path(path) == out / "observations.json":
                barrier(case)
            original_save(path, value)

        core.save = save
    timing.record(out)
    require(case == "clean")
    print(
        core.encoded(dict(kind="CLEAN_WRITER_COMPLETE", phase=case, pid=os.getpid()))
        .decode()
        .replace("\n", ""),
        flush=True,
    )


def command(*args):
    return [sys.executable, "-m", "research.bot.compute_recovery", *map(str, args)]


def terminate_writer(case, journal):
    process = subprocess.Popen(
        command("_writer", "--case", case, "--journal", journal),
        cwd=core.ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        if case == "clean":
            stdout, _ = process.communicate(timeout=30)
            require(process.returncode == 0 and len(stdout) <= 65536)
            event = core.strict_json(stdout)
        else:
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                require(bool(selector.select(30)))
                message = process.stdout.readline(65537)
            require(0 < len(message) <= 65536)
            event = core.strict_json(message)
            require(event == dict(kind="FAULT_BOUNDARY_READY", phase=case, pid=process.pid))
            process.kill()
            process.communicate(timeout=10)
            require(process.returncode == -signal.SIGKILL)
        require(
            event
            == dict(
                kind="CLEAN_WRITER_COMPLETE" if case == "clean" else "FAULT_BOUNDARY_READY",
                phase=case,
                pid=process.pid,
            )
        )
        return dict(
            writer_pid=process.pid,
            writer_returncode=process.returncode,
            boundary_observed=case != "clean",
            termination_requested="SIGKILL" if case != "clean" else "NONE",
        )
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=10)


def render(r):
    headers = [
        "Fixed case",
        "Writer exit",
        "Complete intents",
        "Recorded commit acks",
        "Unacknowledged intents",
        "Read-only disposition",
    ]
    rows = [
        [
            name,
            str(v["control"]["writer_returncode"]),
            str(v["audit"]["complete_intents"]),
            str(v["audit"]["recorded_commit_acknowledgements"]),
            str(v["audit"]["unacknowledged_intents"]),
            v["audit"]["status"],
        ]
        for name, v in r["cases"].items()
    ]
    intro = "Five isolated process-lifecycle fixtures. No producer is resumed, no missing acknowledgement or timestamp is invented, and every journal is preserved. This does not validate exchange recovery or power-loss durability."
    md = (
        "# Compute-journal process-death rehearsal\n\n**Local engineering evidence only. No automatic recovery or trading qualification.**\n\n"
        + intro
        + "\n\n"
    )
    md += (
        "| "
        + " | ".join(headers)
        + " |\n|"
        + "---|" * len(headers)
        + "\n"
        + "".join("| " + " | ".join(row) + " |\n" for row in rows)
        + "\n"
        + "\n".join("- " + v for v in LIMITS)
        + "\n"
    )
    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Compute journal recovery rehearsal</title><style>'
        + timing.models.trial.STYLE
        + "</style><h1>Compute-journal process-death rehearsal</h1><p><strong>Local engineering evidence only. No automatic recovery or trading qualification.</strong></p><p>"
        + escape(intro)
        + '</p><div class="scroll" tabindex="0"><table><thead><tr>'
        + "".join("<th>" + escape(v) + "</th>" for v in headers)
        + "</tr></thead><tbody>"
    )
    page += (
        "".join(
            "<tr>" + "".join("<td>" + escape(v) + "</td>" for v in row) + "</tr>" for row in rows
        )
        + "</tbody></table></div><ul>"
        + "".join("<li>" + escape(v) + "</li>" for v in LIMITS)
        + "</ul></html>"
    )
    return md, page


def plan():
    return dict(
        kind="FIXED_COMPUTE_RECOVERY_REHEARSAL_V1",
        cases=CASES,
        source_and_methods=bindings(),
        process_failure_mode="SIGKILL of controller-owned paused writers",
        reader_mode="new Python process reading files only",
        automatic_resume_authorized=False,
        power_loss_qualification=False,
        exchange_recovery_qualification=False,
    )


def summary(cases):
    return dict(
        kind="COMPUTE_PROCESS_RECOVERY_OBSERVATIONS_V1",
        cases=cases,
        fixed_cases=len(CASES),
        faulted_writer_processes=4,
        clean_controls=1,
        automatic_resume_authorized=False,
        host_qualified=False,
        power_loss_recovery_validated=False,
        exchange_recovery_validated=False,
        independent_process_authentication=False,
        new_market_observations=0,
        account_actions_performed=0,
        research_advancement_authorized=False,
        deployment_authorized=False,
        source_and_methods=bindings(),
        limitations=list(LIMITS),
    )


def rehearse(out):
    out = Path(out)
    require(not out.exists() and os.name == "posix")
    out.mkdir(parents=True, mode=0o700)
    core.save(out / "plan.json", plan())
    results = {}
    for case, expected in CASES.items():
        root = out / "cases" / case
        root.mkdir(parents=True)
        journal = root / "journal"
        control = terminate_writer(case, journal)
        before = inventory(snapshot(journal))
        reader = subprocess.run(
            command("_reader", "--journal", journal, "--out", root / "audit.json"),
            cwd=core.ROOT,
            capture_output=True,
            timeout=30,
        )
        require(reader.returncode == 0 and len(reader.stdout) <= 65536)
        event = core.strict_json(reader.stdout)
        require(
            type(event) is dict
            and set(event) == {"kind", "pid"}
            and event["kind"] == "FRESH_READER_COMPLETE"
            and type(event["pid"]) is int
            and event["pid"] > 0
        )
        require(before == inventory(snapshot(journal)))
        control.update(
            reader_pid=event["pid"],
            reader_returncode=reader.returncode,
            reader_started_after_writer_exit=True,
            journal_unchanged_by_reader=True,
        )
        core.save(root / "control.json", control)
        audit = core.strict_json((root / "audit.json").read_bytes())
        require(audit["status"] == expected)
        results[case] = dict(control=control, audit=audit)
    r = summary(results)
    core.save(out / "result.json", r)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(
        out / "checksums.json",
        {str(p.relative_to(out)): core.sha(p) for p in out.rglob("*") if p.is_file()},
    )
    require(design_restore.equivalent(verify(out), r))
    return r


def verify(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    entries = list(out.rglob("*"))
    require(len(entries) <= 80 and all(not p.is_symlink() for p in entries))
    raw = {str(p.relative_to(out)): read(p) for p in entries if p.is_file()}
    require(
        core.strict_json(raw["checksums.json"])
        == {
            name: timing.models.trial.digest(value)
            for name, value in raw.items()
            if name != "checksums.json"
        }
    )
    require(design_restore.equivalent(core.strict_json(raw["plan.json"]), plan()))
    results = {}
    allowed = {"plan.json", "result.json", "README.md", "report.html", "checksums.json"}
    for case, expected in CASES.items():
        root = out / "cases" / case
        audit = audit_prefix(root / "journal")
        require(
            audit["status"] == expected
            and design_restore.equivalent(core.strict_json(raw[f"cases/{case}/audit.json"]), audit)
        )
        control = core.strict_json(raw[f"cases/{case}/control.json"])
        require(
            set(control)
            == {
                "writer_pid",
                "writer_returncode",
                "boundary_observed",
                "termination_requested",
                "reader_pid",
                "reader_returncode",
                "reader_started_after_writer_exit",
                "journal_unchanged_by_reader",
            }
        )
        require(
            all(type(control[k]) is int and control[k] > 0 for k in ("writer_pid", "reader_pid"))
        )
        require(
            type(control["writer_returncode"]) is int
            and control["writer_returncode"] == (0 if case == "clean" else -signal.SIGKILL)
        )
        require(
            control["boundary_observed"] is (case != "clean")
            and control["termination_requested"] == ("NONE" if case == "clean" else "SIGKILL")
        )
        require(
            type(control["reader_returncode"]) is int
            and control["reader_returncode"] == 0
            and control["reader_started_after_writer_exit"] is True
            and control["journal_unchanged_by_reader"] is True
        )
        allowed.update(f"cases/{case}/" + name for name in ("audit.json", "control.json"))
        allowed.update(f"cases/{case}/journal/" + name for name in audit["input_files_sha256"])
        results[case] = dict(control=control, audit=audit)
    require(set(raw) == allowed)
    r = summary(results)
    require(design_restore.equivalent(core.strict_json(raw["result.json"]), r))
    md, page = render(r)
    require(raw["README.md"].decode() == md and raw["report.html"].decode() == page)
    return r


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for name in ("rehearse", "verify"):
        p = sub.add_parser(name)
        p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("audit")
    p.add_argument("--journal", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("_writer", help=argparse.SUPPRESS)
    p.add_argument("--case", choices=tuple(CASES), required=True)
    p.add_argument("--journal", type=Path, required=True)
    p = sub.add_parser("_reader", help=argparse.SUPPRESS)
    p.add_argument("--journal", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        if a.mode in ("audit", "_reader"):
            require(not a.out.resolve().is_relative_to(a.journal.resolve()))
        if a.mode == "_writer":
            writer(a.case, a.journal)
        elif a.mode == "_reader":
            offline()
            core.save(a.out, audit_prefix(a.journal))
            print(
                core.encoded(dict(kind="FRESH_READER_COMPLETE", pid=os.getpid()))
                .decode()
                .replace("\n", "")
            )
        else:
            if a.mode == "rehearse":
                rehearse(a.out)
            elif a.mode == "verify":
                verify(a.out)
            else:
                core.save(a.out, audit_prefix(a.journal))
            print(
                "READ_ONLY_RECOVERY_EVIDENCE_VERIFIED; no producer resume, acknowledgement repair or qualification authorized."
            )
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        RecursionError,
        UnicodeError,
        subprocess.SubprocessError,
    ):
        print(
            "BLOCKED_COMPUTE_RECOVERY: preserve the original logs; source-bound read-only reconciliation required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

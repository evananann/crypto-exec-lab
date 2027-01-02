"""Source-bound fresh engineering qualification; never a prospective endpoint."""

from collections import Counter
import gzip
from hashlib import sha256
from pathlib import Path

from research.marketdata import four_arm_runtime as runtime
from research.marketdata import four_arm_audit as audit

PUBLICATION = runtime.PUBLICATION
check, strict_equal = runtime.check, runtime.strict_equal


def source_digest(root):
    root = Path(root)
    return {
        str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def evaluate(root):
    root = Path(root)
    source = root / "source"
    plan = runtime.load(source / "qualification-plan.json")
    runtime.check_plan(plan, host=False)
    admissions = [
        runtime.capture.l2.decode(line)
        for line in (source / "admissions.jsonl").read_bytes().splitlines()
    ]
    check(len(admissions) == runtime.ATTEMPTS)
    completion = runtime.load(source / "completion.json")
    check(completion["attempts"] == runtime.ATTEMPTS)
    check(completion["study_started"] is False and completion["orders_enabled"] is False)
    runtime_stable = completion["runtime_after"] == plan["runtime"]
    rows, summaries = [], []
    safe = True
    all_pass = runtime_stable
    for i, row in enumerate(admissions):
        operation = row["operation"]
        expected = runtime.admission(plan, i, row["utc_ns"], row["monotonic_ns"], safe)
        strict_equal({k: v for k, v in row.items() if k != "operation"}, expected)
        path = source / f"attempt-{i:02d}"
        summary = dict(
            attempt=i,
            admission=row["status"],
            outcome="INCOMPLETE",
            audit_passed=False,
            error_class=None,
            feature_parity=False,
            matched=0,
            exact=0,
            noncommon=None,
            prefix_packets={},
            mechanically_qualified=False,
        )
        bucket_rows = [
            dict(attempt=i, slot=s, policies={p: "NOT_OBSERVED" for p in runtime.capture.POLICIES})
            for s in range(1200)
        ]
        if row["status"] == "ADMIT":
            check(type(operation) is dict and type(operation["stopped"]) is bool)
            safe = operation["stopped"]
            if "error_class" not in operation:
                strict_equal(runtime.load(path / "qualification-status.json"), operation)
                check(operation["deadline_ns"] == row["due_monotonic_ns"] + runtime.WATCHDOG)
                check(operation["deadline_utc_ns"] == row["due_utc_ns"] + runtime.WATCHDOG)
                check(operation["started_ns"] >= row["monotonic_ns"])
                check(operation["probe"] is False)
                try:
                    audited = audit.verify_qualification(path)
                    summary.update(
                        outcome=audited["outcome"],
                        audit_passed=True,
                        feature_parity=audited["feature_parity"],
                        matched=audited["matched"],
                        exact=audited["exact"],
                        noncommon=audited["noncommon"],
                    )
                    bucket_rows = [
                        dict(attempt=i, slot=r["slot"], policies=r["policies"])
                        for r in audited["rows"]
                    ]
                    prefixes = {}
                    if audited["outcome"] == "COMPLETED":
                        for arm in runtime.capture.POLICIES:
                            journal = runtime.capture.read_rows(
                                path / "source" / arm / "worker.jsonl.gz"
                            )
                            phase = [r for r in journal if r["kind"] == "recalibrated"]
                            check(len(phase) == 1)
                            packet = phase[0]["prefix_packet"]
                            prefixes[arm] = dict(
                                present=packet is not None,
                                score_status=phase[0]["execution_assessment"]["status"],
                                selected_frames=0 if packet is None else len(packet["frames"]),
                                original_prefix_polls=0 if packet is None else len(packet["polls"]),
                                censored_frames=0
                                if packet is None
                                else sum(f["completed_ns"] is None for f in packet["frames"]),
                                censored_polls=0
                                if packet is None
                                else sum(p["finished_ns"] is None for p in packet["polls"]),
                            )
                    summary["prefix_packets"] = prefixes
                    summary["mechanically_qualified"] = (
                        audited["outcome"] == "COMPLETED"
                        and audited["feature_parity"]
                        and audited["matched"] > 0
                        and set(prefixes) == set(runtime.capture.POLICIES)
                        and all(
                            p["present"] and p["original_prefix_polls"] == 40
                            for p in prefixes.values()
                        )
                        and operation["finished_ns"] <= operation["deadline_ns"]
                    )
                except (ValueError, KeyError, TypeError, OSError, EOFError) as error:
                    summary["audit_passed"] = False
                    summary["error_class"] = type(error).__name__
            else:
                summary["error_class"] = operation["error_class"]
        else:
            check(operation is None and not path.exists())
        check(len(bucket_rows) == 1200 and [r["slot"] for r in bucket_rows] == list(range(1200)))
        rows.extend(bucket_rows)
        summaries.append(summary)
        all_pass = all_pass and summary["mechanically_qualified"]
    check(completion["safe"] is safe)
    probe = runtime.load(root / "watchdog" / "qualification-status.json")
    probe_manifest = runtime.load(root / "watchdog" / "manifest.json")
    check(probe_manifest["purpose"] == "ENGINEERING_WATCHDOG_ONLY")
    strict_equal(probe_manifest["methods"], runtime.capture.methods())
    check(probe["probe"] is True and probe["study_started"] is False)
    probe_pass = (
        probe["timed_out"]
        and probe["stopped"]
        and probe["exitcode"] == -9
        and 0 < probe["deadline_ns"] - probe["started_ns"] <= runtime.WATCHDOG
        and probe["trigger_ns"] >= probe["deadline_ns"]
        and probe["finished_ns"] >= probe["trigger_ns"]
        and probe["trigger_overshoot_ns"] == probe["trigger_ns"] - probe["deadline_ns"]
    )
    all_pass = all_pass and probe_pass
    result = dict(
        status="FRESH_ENGINEERING_QUALIFIED_NOT_ARMED" if all_pass else "NOT_QUALIFIED_NOT_ARMED",
        scope="This boot/runtime and these four engineering attempts only; no prospective support, alpha, persistent-host guarantee or production permission.",
        attempts=runtime.ATTEMPTS,
        observer_decisions=19200,
        post_slots_per_arm=2400,
        qualification_passed=all_pass,
        watchdog_passed=probe_pass,
        watchdog=probe,
        all_gap_slots_retained=True,
        attempts_detail=summaries,
        status_counts={
            p: dict(sorted(Counter(r["policies"][p] for r in rows).items()))
            for p in runtime.capture.POLICIES
        },
        runtime=plan["runtime"],
        runtime_stable=runtime_stable,
        methods=runtime.methods(),
        protocol_sha256=plan["protocol_sha256"],
        source_sha256=source_digest(source),
        prospective_sessions=0,
        study_started=False,
        capture_ready=False,
        orders_enabled=False,
        scientific_endpoint=None,
    )
    return result, rows


def verify(root=PUBLICATION):
    root = Path(root)
    checksums = runtime.load(root / "checksums.json")
    strict_equal(
        checksums,
        {
            str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*"))
            if p.is_file() and p.name != "checksums.json"
        },
    )
    result, rows = evaluate(root)
    strict_equal(result, runtime.load(root / "result.json"))
    with gzip.open(root / "slot-audit.jsonl.gz", "rb") as stream:
        saved = [runtime.capture.l2.decode(line) for line in stream]
    strict_equal(rows, saved)
    digest = sha256(runtime.encoded(result["source_sha256"])).hexdigest()
    strict_equal(
        runtime.load(root / "runtime-start-freeze.json"),
        runtime.freeze_template(digest, result["runtime"], result["qualification_passed"]),
    )
    return result

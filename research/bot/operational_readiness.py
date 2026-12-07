"""Allowlisted, replay-checked operational receipts; never qualifies a production host."""

import argparse
from datetime import datetime, timezone
import hashlib
import math
import re
from html import escape
from pathlib import Path
import shutil
import tempfile

from research.bot import core, target_preflight, source_probe
from research.roadmap import qualification_soak as soak

PUBLICATION = core.ROOT / "reports/roadmap_readiness_20261207"
CONTENT = {"observations.json", "result.json", "README.md", "report.html"}
FEEDS = {"binance-bbo", "okx-bbo"}
METRICS = (
    "wire_counts",
    "recognized_bbo_counts",
    "parse_or_subscription_errors",
    "maximum_receive_gap_ms",
    "receive_span_seconds",
    "enqueue_to_writer",
    "clock_samples",
    "all_daemon_sync_estimates_available",
)
require = target_preflight.require
ERRORS = (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError)


def fields(value, names):
    require(isinstance(value, dict) and set(value) == set(names))


def read(path):
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= core.MAX_BYTES)
    raw = path.read_bytes()
    require(len(raw) <= core.MAX_BYTES)
    return core.strict_json(raw)


def fixed_sources():
    paths = (
        Path(__file__),
        Path(target_preflight.__file__),
        Path(target_preflight.native_capture.__file__),
        Path(soak.__file__),
        Path(source_probe.__file__),
        core.ROOT / "research/continuous_capture.py",
        core.ROOT / "research/clock_telemetry.py",
        core.ROOT / "deploy/continuous-capture/feeds.example.json",
    )
    return {str(p.relative_to(core.ROOT)): core.sha(p) for p in paths}


def protocol_check(p):
    expected = dict(
        planned_seconds=600,
        restart_seconds=15,
        minimum_main_span_seconds=590,
        maximum_main_receive_gap_ms=2000,
        maximum_queue_p99_ms=100,
    )
    fields(
        p,
        set(expected)
        | {
            "scope",
            "requires_both_recognized_feeds",
            "requires_no_capture_or_integrity_faults",
            "requires_clock_daemon_sync_diagnostics",
            "production_qualification",
            "source_sha256",
            "frozen_at_utc",
            "config",
        },
    )
    require(
        p["scope"] == "Independent cloud acquisition qualification only; zero strategy outcomes"
    )
    require(
        isinstance(p["frozen_at_utc"], str)
        and datetime.fromisoformat(p["frozen_at_utc"]).utcoffset() is not None
    )
    require(all(type(p[k]) is int and p[k] == v for k, v in expected.items()))
    require(
        p["requires_both_recognized_feeds"] is True
        and p["requires_no_capture_or_integrity_faults"] is True
        and p["requires_clock_daemon_sync_diagnostics"] is True
        and p["production_qualification"] is False
    )
    require(
        p["source_sha256"]
        == {
            k: core.sha(core.ROOT / k)
            for k in (
                "research/continuous_capture.py",
                "research/clock_telemetry.py",
                "research/roadmap/qualification_soak.py",
            )
        }
    )
    config = read(core.ROOT / "deploy/continuous-capture/feeds.example.json")
    config.update(
        segment_seconds=30,
        maximum_spool_bytes=1000000000,
        reserve_free_bytes=1000000000,
        maximum_silence_seconds=15,
    )
    require(p["config"] == config)


def metrics_check(m):
    fields(m, METRICS)
    for name in ("wire_counts", "recognized_bbo_counts", "parse_or_subscription_errors"):
        require(isinstance(m[name], dict) and set(m[name]) <= FEEDS)
        require(all(type(n) is int and n >= 0 for n in m[name].values()))
    for name in ("maximum_receive_gap_ms", "receive_span_seconds"):
        require(isinstance(m[name], dict) and set(m[name]) <= FEEDS)
        require(
            all(type(n) in (int, float) and math.isfinite(n) and n >= 0 for n in m[name].values())
        )
    q = m["enqueue_to_writer"]
    fields(q, ("n", "maximum_ms", "p99_ms"))
    require(type(q["n"]) is int and q["n"] >= 0)
    require(q["n"] == sum(m["wire_counts"].values()))
    for key in ("maximum_ms", "p99_ms"):
        require(
            q[key] is None
            if q["n"] == 0
            else type(q[key]) in (int, float) and math.isfinite(q[key]) and q[key] >= 0
        )
    if q["n"]:
        require(q["p99_ms"] <= q["maximum_ms"])
    require(not m["all_daemon_sync_estimates_available"] or m["clock_samples"] > 0)
    require(
        type(m["clock_samples"]) is int
        and m["clock_samples"] >= 0
        and type(m["all_daemon_sync_estimates_available"]) is bool
    )


def process_check(p):
    fields(p, ("exit_code", "forced_kill", "elapsed_seconds"))
    require(type(p["exit_code"]) is int and type(p["forced_kill"]) is bool)
    require(not p["forced_kill"] or p["exit_code"] != 0)
    require(
        type(p["elapsed_seconds"]) in (int, float)
        and math.isfinite(p["elapsed_seconds"])
        and p["elapsed_seconds"] >= 0
    )


def rehearsal_checks(r):
    fields(
        r,
        (
            "protocol",
            "main_process",
            "restart_process",
            "main_metrics",
            "final_metrics",
            "final_integrity",
            "original_files_retained",
            "main_measurements_reproduced",
            "final_measurements_reproduced",
            "recorded_checks",
            "recorded_status",
            "clock_diagnostic_counts",
        ),
    )
    protocol_check(r["protocol"])
    metrics_check(r["main_metrics"])
    metrics_check(r["final_metrics"])
    clocks = r["clock_diagnostic_counts"]
    fields(clocks, ("total_samples", "available_samples", "synchronized_samples"))
    require(all(type(v) is int for v in clocks.values()))
    require(
        0
        <= clocks["synchronized_samples"]
        <= clocks["available_samples"]
        <= clocks["total_samples"]
        == r["final_metrics"]["clock_samples"]
    )
    require(
        r["final_metrics"]["all_daemon_sync_estimates_available"]
        == (
            clocks["total_samples"] > 0
            and clocks["synchronized_samples"] == clocks["total_samples"]
        )
    )
    first, restart = r["main_process"], r["restart_process"]
    process_check(first)
    if restart is not None:
        process_check(restart)
    for key in (
        "original_files_retained",
        "main_measurements_reproduced",
        "final_measurements_reproduced",
    ):
        require(type(r[key]) is bool)
    i = r["final_integrity"]
    fields(
        i,
        (
            "integrity_state",
            "reported_capture_fault_count",
            "pending_session_count",
            "verified_segments",
        ),
    )
    require(i["integrity_state"] in ("verified", "incomplete", "empty"))
    require(
        all(
            type(i[k]) is int and i[k] >= 0
            for k in ("reported_capture_fault_count", "pending_session_count", "verified_segments")
        )
    )
    m = r["main_metrics"]
    q = m["enqueue_to_writer"]
    checks = dict(
        main_duration=first["elapsed_seconds"] >= 600,
        main_exit_clean=first["exit_code"] == 0,
        both_feeds=set(m["recognized_bbo_counts"]) == FEEDS,
        minimum_receive_span=set(m["receive_span_seconds"]) == FEEDS
        and min(m["receive_span_seconds"].values(), default=0) >= 590,
        receive_gaps=set(m["maximum_receive_gap_ms"]) == FEEDS
        and max(m["maximum_receive_gap_ms"].values(), default=99999) <= 2000,
        queue_p99=q["p99_ms"] is not None and q["p99_ms"] <= 100,
        no_source_errors=not m["parse_or_subscription_errors"],
        integrity=i["integrity_state"] == "verified"
        and i["reported_capture_fault_count"] == 0
        and i["pending_session_count"] == 0,
        restart_clean=restart is not None and restart["exit_code"] == 0,
        old_files_retained=r["original_files_retained"],
        daemon_clock_diagnostics=r["final_metrics"]["all_daemon_sync_estimates_available"],
    )
    require(
        r["recorded_checks"] == checks
        and all(type(v) is bool for v in r["recorded_checks"].values())
    )
    status = "BOUNDED_REHEARSAL_PASSED" if all(checks.values()) else "QUALIFICATION_INCOMPLETE"
    require(r["recorded_status"] == status)
    return status, checks


def derive(data):
    fields(
        data,
        (
            "schema_version",
            "evidence_kind",
            "exported_at_utc",
            "metadata_probe",
            "target_preflight",
            "rehearsal",
            "private_source_sha256",
            "methods",
        ),
    )
    require(
        type(data["schema_version"]) is int
        and data["schema_version"] == 1
        and data["evidence_kind"] == "allowlisted_operational_receipt"
    )
    require(data["methods"] == fixed_sources())
    require(
        isinstance(data["exported_at_utc"], str)
        and datetime.fromisoformat(data["exported_at_utc"]).utcoffset() is not None
    )
    probe = data["metadata_probe"]
    fields(
        probe,
        ("observed_at_utc", "status", "sources", "outcomes_computed", "models_fitted", "scope"),
    )
    require(
        set(probe["sources"]) == {"binance", "okx"}
        and probe["outcomes_computed"] == 0
        and probe["models_fitted"] is False
    )
    available = {}
    require(type(probe["outcomes_computed"]) is int)
    require(
        isinstance(probe["observed_at_utc"], str)
        and datetime.fromisoformat(probe["observed_at_utc"]).utcoffset() is not None
    )
    require(
        probe["scope"]
        == "Connectivity only; no WebSocket, data-quality, host-uptime or scientific qualification guarantee."
    )
    for name, row in probe["sources"].items():
        require(isinstance(row, dict) and type(row.get("available")) is bool)
        fields(row, ("available",) if row["available"] else ("available", "reason"))
        require(row["available"] or row["reason"] == "OFFICIAL_PUBLIC_METADATA_UNAVAILABLE")
        available[name] = row["available"]
    require(
        probe["status"]
        == ("PUBLIC_METADATA_REACHABLE" if all(available.values()) else "SOURCE_HOST_NOT_READY")
    )
    profile = data["target_preflight"]["config"]
    if profile is not None:
        require(profile["acctLv"] in ("1", "2", "3", "4", "unsupported"))
        require(profile["posMode"] in ("net_mode", "long_short_mode", "unsupported"))
        require(
            profile["perm"] == "unsupported"
            or bool(profile["perm"])
            and set(profile["perm"].split(",")) <= {"read_only", "trade", "withdraw"}
        )
    target = target_preflight.derive(data["target_preflight"])
    status, checks = rehearsal_checks(data["rehearsal"])
    require(
        set(data["private_source_sha256"])
        == {"rehearsal_report", "rehearsal_protocol", "retained_original_map"}
    )
    require(
        all(
            isinstance(s, str) and re.fullmatch("[0-9a-f]{64}", s)
            for s in data["private_source_sha256"].values()
        )
    )
    repro = (
        data["rehearsal"]["main_measurements_reproduced"]
        and data["rehearsal"]["final_measurements_reproduced"]
    )
    return dict(
        status="OPERATIONAL_EVIDENCE_GATES_REMAIN",
        exported_at_utc=data["exported_at_utc"],
        public_metadata=available,
        metadata_observed_at_utc=probe["observed_at_utc"],
        target_status=target["status"],
        target_authenticated_get_succeeded=target["recorded_authenticated_get_succeeded"],
        target_mode_changed=False,
        orders_submitted=0,
        target_execution_validated=False,
        rehearsal_status=status,
        rehearsal_checks=checks,
        private_rehearsal_measurements_reproduced=repro,
        main_process=data["rehearsal"]["main_process"],
        restart_process=data["rehearsal"]["restart_process"],
        main_metrics=data["rehearsal"]["main_metrics"],
        final_metrics=data["rehearsal"]["final_metrics"],
        clock_diagnostic_counts=data["rehearsal"]["clock_diagnostic_counts"],
        production_host_qualified=False,
        remote_retention_verified=False,
        absolute_utc_accuracy_verified=False,
        study_enrolled=False,
        strategy_outcomes_evaluated=0,
        candidate_selected=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        scope="Dated sequential local observations, not an atomic live status query. Public metadata reachability and a bounded workspace rehearsal do not qualify an always-on acquisition host. Export replays private captured measurements when originals remain available; public hashes do not independently authenticate venue/account responses or private originals. Exact account observation UTC is not established by the software monotonic journal. Raw private account bodies, public-feed frames, host clock details and order/session identifiers are omitted. No orders, mode changes, scientific enrollment or strategy outcomes.",
    )


def project(readiness, rehearsal):
    readiness, rehearsal = Path(readiness), Path(rehearsal)
    anchors = {
        p: core.sha(p)
        for p in (
            readiness / "public-metadata.json",
            rehearsal / "summary/protocol.json",
            rehearsal / "summary/report.json",
        )
    }
    target = target_preflight.packet(readiness / "private-target-capture")
    protocol = read(rehearsal / "summary/protocol.json")
    protocol_check(protocol)
    report = read(rehearsal / "summary/report.json")
    require(
        all(
            report[k] is False
            for k in (
                "production_host_qualified",
                "remote_retention_verified",
                "absolute_utc_accuracy_verified",
                "study_enrollment",
            )
        )
        and report["strategy_outcomes_evaluated"] == 0
    )
    spool = rehearsal / "private/spool"
    final = soak.inspect(spool)
    require(final == report["final_measurements"])
    original = report["original_file_sha256"]
    require(isinstance(original, dict) and len(original) <= 10000)
    require(
        all(isinstance(n, str) and Path(n).name == n and n not in (".", "..") for n in original)
    )
    retained = all(
        (spool / n).is_file() and not (spool / n).is_symlink() and core.sha(spool / n) == h
        for n, h in original.items()
    )
    require(retained == report["checks"]["old_files_retained"])
    main_reproduced = False
    if retained:
        with tempfile.TemporaryDirectory(prefix="cel-rehearsal-original-") as tmp:
            for name in original:
                shutil.copyfile(spool / name, Path(tmp) / name)
            require(soak.inspect(Path(tmp)) == report["main_measurements"])
            main_reproduced = True
    i = final["inventory"]
    r = dict(
        protocol=protocol,
        main_process=report["main_process"],
        restart_process=report["restart_process"],
        main_metrics={k: report["main_measurements"][k] for k in METRICS},
        final_metrics={k: final[k] for k in METRICS},
        final_integrity=dict(
            integrity_state=i["integrity_state"],
            reported_capture_fault_count=len(i["reported_capture_faults"]),
            pending_session_count=len(i["pending_session_status"]),
            verified_segments=len(i["verified_segments"]),
        ),
        original_files_retained=retained,
        main_measurements_reproduced=main_reproduced,
        final_measurements_reproduced=True,
        recorded_checks=report["checks"],
        recorded_status=report["status"],
        clock_diagnostic_counts=dict(
            total_samples=len(final["clock_samples_data"]),
            available_samples=sum(
                c.get("ntp", {}).get("available") is True for c in final["clock_samples_data"]
            ),
            synchronized_samples=sum(
                c.get("ntp", {}).get("daemon_reports_synchronised") is True
                for c in final["clock_samples_data"]
            ),
        ),
    )
    data = dict(
        schema_version=1,
        evidence_kind="allowlisted_operational_receipt",
        exported_at_utc=datetime.now(timezone.utc).isoformat(),
        metadata_probe=read(readiness / "public-metadata.json"),
        target_preflight=target,
        rehearsal=r,
        private_source_sha256=dict(
            rehearsal_report=core.sha(rehearsal / "summary/report.json"),
            rehearsal_protocol=core.sha(rehearsal / "summary/protocol.json"),
            retained_original_map=hashlib.sha256(core.encoded(original)).hexdigest(),
        ),
        methods=fixed_sources(),
    )
    require(anchors == {p: core.sha(p) for p in anchors})
    derive(data)
    return data


def render(result):
    text = "# Fresh operational readiness observations\n\n**Evidence gates remain. No production host or target execution is qualified.**\n\n"
    text += (
        "Receipt exported at "
        + result["exported_at_utc"]
        + ". Checks were sequential, not an atomic live status query.\n\n"
    )
    text += (
        "Target GET-only status: **"
        + result["target_status"]
        + "**. Orders submitted: 0. Account-mode changes: 0.\n\n"
    )
    text += (
        "Public metadata: "
        + ", ".join(
            k + (" reachable" if v else " unavailable")
            for k, v in result["public_metadata"].items()
        )
        + ".\n\nBounded rehearsal: **"
        + result["rehearsal_status"]
        + "**.\n\n"
    )
    text += "| Fixed rehearsal check | Result |\n|---|---|\n" + "".join(
        "| " + k.replace("_", " ") + " | " + ("PASS" if v else "NOT PASSED") + " |\n"
        for k, v in result["rehearsal_checks"].items()
    )
    text += (
        "\nPrivate main/final measurement replay: "
        + str(result["private_rehearsal_measurements_reproduced"])
        + ". Main elapsed seconds: "
        + str(result["main_process"]["elapsed_seconds"])
        + ".\n\n"
    )
    c = result["clock_diagnostic_counts"]
    text += f"Daemon synchronization estimates available in {c['available_samples']}/{c['total_samples']} samples; synchronized estimates in {c['synchronized_samples']}/{c['total_samples']}. Missing daemon diagnostics do not prove clock inaccuracy.\n\n"
    text += (
        "Raw market records are acquisition observations only; zero strategy outcomes were calculated and no study session was enrolled. A bounded rehearsal does not certify long-term uptime, independent UTC accuracy, remote retention or a compatible trading account.\n\n"
        + result["scope"]
        + "\n\n```json\n"
        + core.encoded(result).decode()
        + "```\n"
    )
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Operational readiness observations</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def write(data, out):
    result = derive(data)
    out = Path(out)
    resolved = out.resolve()
    if resolved.is_relative_to(core.ROOT):
        parts = resolved.relative_to(core.ROOT).parts
        require(
            (len(parts) > 2 and parts[:2] == ("data", "raw"))
            or (len(parts) == 2 and parts[0] == "reports")
        )
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    core.save(out / "observations.json", data)
    core.save(out / "result.json", result)
    md, html = render(result)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {k: core.sha(out / k) for k in CONTENT})
    return result


def verify(out):
    out = Path(out)
    require(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()} == CONTENT | {"checksums.json"}
    )
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(read(out / "checksums.json") == {k: core.sha(out / k) for k in CONTENT})
    data = read(out / "observations.json")
    result = derive(data)
    require(result == read(out / "result.json"))
    md, html = render(result)
    require((out / "README.md").read_text() == md and (out / "report.html").read_text() == html)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    q = sub.add_parser("export")
    q.add_argument("--readiness", type=Path, required=True)
    q.add_argument("--rehearsal", type=Path, required=True)
    q.add_argument("--out", type=Path, required=True)
    q = sub.add_parser("verify")
    q.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    try:
        if a.action == "export":
            require(
                not a.out.resolve().is_relative_to(a.readiness.resolve())
                and not a.out.resolve().is_relative_to(a.rehearsal.resolve())
            )
            r = write(project(a.readiness, a.rehearsal), a.out)
        else:
            r = verify(a.out)
        print(r["status"] + ": " + r["target_status"] + "; " + r["rehearsal_status"])
        return 0
    except ERRORS:
        print(
            "BLOCKED_READINESS_RECEIPT: preserve private originals; bounded capture, replay or redaction did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

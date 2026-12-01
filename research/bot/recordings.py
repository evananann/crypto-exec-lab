"""Outcome-free recording diagnostics and fixed-recipe study planning."""

from collections import Counter
import gzip
from html import escape
import json
from pathlib import Path

from research.bot import core, market
from research.continuous_capture import verify_spool
from research.autolab.qualification import input_files

# Recovery means recover original bytes, never manufacture metadata or fix timestamps.
REMEDIES = {
    "SOURCE_UNAVAILABLE": (
        "recover_original",
        "Restore the original recording and metadata directories; do not substitute a different session.",
    ),
    "SOURCE_CHANGED": (
        "investigate",
        "Stop using the changing source; retain this audit and take a new explicit snapshot.",
    ),
    "METADATA_MISSING": (
        "recover_original_or_recapture",
        "Recover the exact original before/after instrument responses. If unavailable, collect a new session with metadata on both sides; current responses cannot qualify an old tape.",
    ),
    "READ_BUDGET_EXCEEDED": (
        "review_scope",
        "Use a separately declared bounded session or explicitly review the read budget; do not trim records to obtain a passing result.",
    ),
    "INVALID_RECORD": (
        "recover_original_or_recapture",
        "Check the original bytes at the first witness. If the original is corrupt, preserve it as failed and collect a new session.",
    ),
    "UNEXPECTED_FEED": (
        "review_scope",
        "The price-study adapter supports Binance bookTicker and OKX bbo-tbt only; declare a separate adapter for another feed.",
    ),
    "UNSUPPORTED_RECORD_KIND": (
        "review_scope",
        "Review the source schema without dropping the unrecognized records.",
    ),
    "TRANSPORT_ERROR": (
        "new_capture_required",
        "Preserve the failed attempt and investigate the feed connection. Start a separate declared capture; do not remove the error or reuse a convenient prefix.",
    ),
    "CONNECTION_REPLACED": (
        "new_capture_required",
        "Use one uninterrupted session for this adapter; do not stitch connections together.",
    ),
    "WIRE_AFTER_CLOSE": (
        "new_capture_required",
        "Investigate callback/shutdown ordering and collect a new session; retain the invalid original.",
    ),
    "INVALID_CLOCK": (
        "new_capture_required",
        "Investigate the recorder clock fields. Do not repair, sort or impute the original timestamps.",
    ),
    "WRITER_REGRESSION": (
        "new_capture_required",
        "Investigate single-writer availability ordering. Preserve original order and collect a new session.",
    ),
    "RECEIVE_REGRESSION": (
        "new_capture_required",
        "Investigate per-feed callback receipt order. Do not sort by receive time to repair the tape.",
    ),
    "INTEGRITY_FAILURE": (
        "recover_original_or_recapture",
        "Restore and checksum original segment/manifest pairs; do not recompute hashes to disguise changed observations.",
    ),
    "UNSEALED_RECORDING": (
        "recover_original_or_recapture",
        "Recover the completed original session status and sealed files if they exist. Do not mark an interrupted attempt successful.",
    ),
    "CAPTURE_FAULTS": (
        "new_capture_required",
        "Retain the reported capture faults and investigate their cause before a new separately declared session.",
    ),
    "MULTIPLE_SESSIONS": (
        "review_scope",
        "Declare each original capture separately before examining outcomes; this adapter does not pool or stitch sessions.",
    ),
    "METADATA_NOT_BRACKETING": (
        "recover_original_or_recapture",
        "Find the original public instrument responses whose monotonic request times bracket this capture. Otherwise collect a new session.",
    ),
    "SEQUENCE_REGRESSION": (
        "new_capture_required",
        "Investigate the venue connection/sequence reset and collect a new session; never rewrite sequence numbers.",
    ),
    "CONFLICTING_DUPLICATE": (
        "new_capture_required",
        "Investigate conflicting book updates and retain the original conflicting records.",
    ),
    "MISSING_MARKET_QUOTES": (
        "new_capture_required",
        "Check the official subscription and collect both recognized BBO feeds, not just connection notices.",
    ),
    "READER_REJECTED": (
        "investigate",
        "The strict reader rejected this recording. Inspect the original schema and metadata; no model is fitted.",
    ),
}
READER_ERRORS = {
    "per-connection receive regression": "RECEIVE_REGRESSION",
    "per-connection sequence regression": "SEQUENCE_REGRESSION",
    "invalid recorded availability order; no repair allowed": "INVALID_CLOCK",
    "metadata does not bracket this recording on its monotonic clock": "METADATA_NOT_BRACKETING",
    "inconsistent session wall/monotonic anchor": "INVALID_CLOCK",
    "conflicting duplicate quote": "CONFLICTING_DUPLICATE",
    "both instruments required": "MISSING_MARKET_QUOTES",
}


def bindings(spool, metadata):
    return {
        key: dict(path=str(path.resolve()), sha256=core.sha(path))
        for key, path in input_files(Path(spool), Path(metadata)).items()
    }


def methods():
    return {
        name: core.sha(core.ROOT / name) for name in market.METHODS + ["research/bot/recordings.py"]
    }


def assess(spool, metadata):
    """Report failures using original clock order; never compute returns or fit models."""
    result = dict(
        schema_version=1,
        product="recording_diagnostics",
        status="BLOCKED_RECORDING",
        source_bindings={},
        method_bindings=methods(),
        sources=dict(spool=str(Path(spool).resolve()), metadata=str(Path(metadata).resolve())),
        issues=[],
        metrics={},
        models_fitted=False,
        outcomes_computed=0,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        scope="Outcome-free mechanics and planning only; no independent UTC, source completeness, holdout eligibility or trading clearance.",
    )
    issues = {}

    def add(code, file=None, line=None):
        if code not in issues:
            category, action = REMEDIES[code]
            issues[code] = dict(
                code=code, category=category, action=action, count=0, first_witness=None
            )
        item = issues[code]
        item["count"] += 1
        if item["first_witness"] is None and file is not None:
            item["first_witness"] = dict(file=file, raw_line_1based=line)

    try:
        result["source_bindings"] = bindings(spool, metadata)
    except (OSError, ValueError, TypeError):
        add("SOURCE_UNAVAILABLE")
        result["issues"] = list(issues.values())
        return result
    spool, metadata = Path(spool), Path(metadata)
    missing = [
        f"{v}-{r}.json"
        for v in ("binance", "okx")
        for r in ("before", "after")
        if not (metadata / f"{v}-{r}.json").is_file()
    ]
    if missing:
        add("METADATA_MISSING")
    result["missing_metadata_files"] = missing
    total = size = 0
    counts, byfeed = Counter(), {}
    last_writer = None
    first_writer = None
    last_receive, connection_by_feed, closed = {}, {}, set()
    budget_ok = True
    try:
        for path in sorted(spool.glob("*.jsonl.gz")):
            with gzip.open(path, "rb") as stream:
                for line_number, line in enumerate(
                    iter(lambda: stream.readline(2_000_001), b""), 1
                ):
                    total += 1
                    size += len(line)
                    if (
                        len(line) > 2_000_000
                        or size > market.MAX_UNCOMPRESSED
                        or total > market.MAX_RECORDS
                    ):
                        add("READ_BUDGET_EXCEEDED", path.name, line_number)
                        budget_ok = False
                        break
                    try:
                        row = core.strict_json(line)
                        if not isinstance(row, dict):
                            raise ValueError("object required")
                        feed, kind, conn = row["feed"], row["kind"], row["connection_id"]
                        if feed not in ("binance-bbo", "okx-bbo"):
                            add("UNEXPECTED_FEED", path.name, line_number)
                            continue
                        counts[
                            kind
                            if kind
                            in ("wire", "connection_open", "connection_close", "transport_error")
                            else "unsupported_kind"
                        ] += 1
                        if kind == "transport_error":
                            add("TRANSPORT_ERROR", path.name, line_number)
                        elif kind not in ("wire", "connection_open", "connection_close"):
                            add("UNSUPPORTED_RECORD_KIND", path.name, line_number)
                        if not isinstance(conn, str) or not conn:
                            raise ValueError("connection required")
                        if feed in connection_by_feed and conn != connection_by_feed[feed]:
                            add("CONNECTION_REPLACED", path.name, line_number)
                        connection_by_feed[feed] = conn
                        if kind == "connection_close":
                            closed.add(feed)
                        if kind == "wire" and feed in closed:
                            add("WIRE_AFTER_CLOSE", path.name, line_number)
                        receive, enqueue, writer, wall = (
                            row[k]
                            for k in (
                                "receive_monotonic_ns",
                                "enqueue_monotonic_ns",
                                "writer_start_monotonic_ns",
                                "local_utc_ns",
                            )
                        )
                        if (
                            any(
                                type(v) is not int or v < 0
                                for v in (receive, enqueue, writer, wall)
                            )
                            or not receive <= enqueue <= writer
                        ):
                            add("INVALID_CLOCK", path.name, line_number)
                            continue
                        if last_writer is not None and writer < last_writer:
                            add("WRITER_REGRESSION", path.name, line_number)
                        if feed in last_receive and receive < last_receive[feed]:
                            add("RECEIVE_REGRESSION", path.name, line_number)
                        first_writer = writer if first_writer is None else first_writer
                        last_writer = writer
                        last_receive[feed] = receive
                        if kind == "wire":
                            item = byfeed.setdefault(
                                feed,
                                dict(
                                    wire_records=0,
                                    first_writer_ns=writer,
                                    last_writer_ns=writer,
                                    maximum_writer_gap_ns=0,
                                ),
                            )
                            item["wire_records"] += 1
                            item["maximum_writer_gap_ns"] = max(
                                item["maximum_writer_gap_ns"], writer - item["last_writer_ns"]
                            )
                            item["last_writer_ns"] = writer
                    except (ValueError, KeyError, TypeError):
                        add("INVALID_RECORD", path.name, line_number)
                if not budget_ok:
                    break
    except (OSError, EOFError):
        add("INTEGRITY_FAILURE")
        budget_ok = False
    result["metrics"] = dict(
        raw_records_scanned=total,
        uncompressed_bytes_scanned=size,
        counts=dict(counts),
        by_feed=byfeed,
        first_writer_ns=first_writer,
        last_writer_ns=last_writer,
    )
    if budget_ok:
        try:
            inventory = verify_spool(spool)
            result["inventory_summary"] = {
                key: inventory[key] for key in ("integrity_state", "records")
            }
            if inventory["invalid_files"] or inventory["orphaned_segments"]:
                add("INTEGRITY_FAILURE")
            if inventory["interrupted_files"] or inventory["pending_session_status"]:
                add("UNSEALED_RECORDING")
            if inventory["reported_capture_faults"]:
                add("CAPTURE_FAULTS")
            sessions = {r["session_id"] for r in inventory["verified_segments"]}
            if len(sessions) > 1:
                add("MULTIPLE_SESSIONS")
            if not inventory["verified_segments"]:
                add("MISSING_MARKET_QUOTES")
        except (ValueError, OSError, KeyError, TypeError):
            add("INTEGRITY_FAILURE")
    if budget_ok and not issues:
        try:
            books, receipt = market.bounded_spool(dict(spool=str(spool), metadata=str(metadata)))
            result["metrics"]["recognized_quotes"] = {v: len(rows) for v, rows in books.items()}
            result["metrics"]["common_quote_start_ns"] = max(
                rows[0].available_ns for rows in books.values()
            )
            result["metrics"]["common_quote_end_ns"] = min(
                rows[-1].available_ns for rows in books.values()
            )
            result["strict_reader_passed"] = True
            result["recording_receipt"] = receipt
        except (ValueError, OSError, KeyError, TypeError, ArithmeticError) as error:
            add(READER_ERRORS.get(str(error), "READER_REJECTED"))
    try:
        if result["source_bindings"] != bindings(spool, metadata):
            add("SOURCE_CHANGED")
    except (ValueError, OSError, TypeError):
        add("SOURCE_CHANGED")
    result["issues"] = list(issues.values())
    result["status"] = (
        "READY_FOR_EXPLORATORY_PLANNING"
        if not issues and result.get("strict_reader_passed")
        else "BLOCKED_RECORDING"
    )
    return result


def write(spool, metadata, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    result = assess(spool, metadata)
    core.save(out / "audit.json", result)
    text = "# Recording readiness\n\n" + result["status"] + "\n\n" + result["scope"] + "\n\n"
    text += "\n".join("- **" + i["code"] + "**: " + i["action"] for i in result["issues"]) + "\n"
    (out / "report.md").write_text(text)
    (out / "report.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Recording readiness</title><main style="font:17px/1.6 system-ui;max-width:1000px;margin:40px auto;padding:20px"><h1>'
        + escape(result["status"])
        + "</h1><p>"
        + escape(result["scope"])
        + "</p><ul>"
        + "".join(
            "<li><strong>" + escape(i["code"]) + "</strong>: " + escape(i["action"]) + "</li>"
            for i in result["issues"]
        )
        + '</ul><details><summary>Original-order diagnostics and source bindings</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(json.dumps(result, indent=2))
        + "</pre></details></main>"
    )
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir() if p.is_file()})
    return result


def verify(folder):
    folder = Path(folder)
    inventory = core.strict_json((folder / "checksums.json").read_bytes())
    if set(inventory) != {"audit.json", "report.md", "report.html"} or {
        p.name for p in folder.iterdir()
    } != {"audit.json", "report.md", "report.html", "checksums.json"}:
        raise core.StudyError("BLOCKED_INTEGRITY", "Diagnostic inventory differs.")
    for name, expected in inventory.items():
        if (folder / name).is_symlink() or core.sha(folder / name) != expected:
            raise core.StudyError("BLOCKED_INTEGRITY", "Diagnostic bytes differ.")
    report = core.strict_json((folder / "audit.json").read_bytes())
    if report["method_bindings"] != methods() or report["source_bindings"] != bindings(
        **report["sources"]
    ):
        raise core.StudyError("BLOCKED_INTEGRITY", "Diagnostic sources or methods changed.")
    return report


def plan(audit_folder, recipe_path, out):
    """Convert explicitly declared relative windows to the original writer clock."""
    audit = verify(audit_folder)
    if audit["status"] != "READY_FOR_EXPLORATORY_PLANNING":
        raise core.StudyError(
            "BLOCKED_RECORDING", "No study plan can be produced from a failed audit."
        )
    recipe = core.strict_json(Path(recipe_path).read_bytes())
    required = {
        "question",
        "train_offsets_ms",
        "test_offsets_ms",
        "grid_ms",
        "horizon_ms",
        "lookback_ms",
        "leader_lag_ms",
        "max_quote_age_ms",
        "embargo_ms",
        "metric",
        "evidence_kind",
        "inference",
    }
    if not isinstance(recipe, dict) or set(recipe) != required:
        raise core.StudyError("NEEDS_SPECIFICATION", "Use the exact relative-window recipe schema.")
    grid = core.number(recipe["grid_ms"], "grid_ms", 1, 86400000, integer=True)
    anchor = (
        (audit["metrics"]["first_writer_ns"] + grid * market.NS - 1) // (grid * market.NS)
    ) * grid
    calendars = {}
    for kind in ("train", "test"):
        pair = recipe[kind + "_offsets_ms"]
        if not isinstance(pair, list) or len(pair) != 2:
            raise core.StudyError(
                "NEEDS_SPECIFICATION", "Each relative window needs exactly two integer offsets."
            )
        for value in pair:
            core.number(value, "relative offset", 0, 86400000, integer=True)
        calendars[kind] = dict(start_ms=anchor + pair[0], end_ms=anchor + pair[1], grid_ms=grid)
    config = {
        key: recipe[key]
        for key in (
            "question",
            "horizon_ms",
            "lookback_ms",
            "leader_lag_ms",
            "max_quote_age_ms",
            "embargo_ms",
            "metric",
            "evidence_kind",
            "inference",
        )
    }
    config.update(schema_version=1, mode="sealed_spool", **audit["sources"], **calendars)
    market.specification(config)
    training_span = calendars["train"]["end_ms"] - calendars["train"]["start_ms"]
    maximum_train = max(
        0, (training_span - recipe["horizon_ms"] - recipe["embargo_ms"] + grid - 1) // grid
    )
    if maximum_train < 100:
        raise core.StudyError(
            "BLOCKED_INSUFFICIENT_TRAINING",
            "Even complete coverage cannot supply 100 purged training points under this recipe.",
        )
    if (calendars["test"]["end_ms"] - calendars["test"]["start_ms"]) // grid < core.MIN_POINTS:
        raise core.StudyError(
            "BLOCKED_COVERAGE",
            "The declared evaluation window is below the administrative observation floor; do not silently extend it.",
        )
    common_start = audit["metrics"]["common_quote_start_ns"]
    common_end = audit["metrics"]["common_quote_end_ns"]
    required_start = (
        calendars["train"]["start_ms"] - recipe["lookback_ms"] - recipe["leader_lag_ms"]
    )
    required_end = calendars["test"]["end_ms"] - grid + recipe["horizon_ms"]
    if required_start * market.NS <= common_start or required_end * market.NS > common_end:
        raise core.StudyError(
            "BLOCKED_COVERAGE",
            "Declared windows extend outside the original common quote coverage; do not trim them after inspecting outcomes.",
        )
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "market-config.json", config)
    core.save(
        out / "planning-receipt.json",
        dict(
            audit_sha256=core.sha(Path(audit_folder) / "audit.json"),
            recipe_sha256=core.sha(Path(recipe_path)),
            anchor_ms=anchor,
            anchor_rule="Ceiling of first recorded writer timestamp to the declared grid",
            config_sha256=core.sha(out / "market-config.json"),
            outcomes_computed=0,
            models_fitted=False,
            formal_conclusion_authorized=False,
            limits="Mechanical conversion of a supplied recipe; not proof of preregistration, power or unseen data.",
        ),
    )
    return config

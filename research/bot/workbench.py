"""Guided local recording preparation and verified, dated campaign visibility."""

from pathlib import Path
import re

from research.bot import core, decisions, recordings

CAMPAIGN = core.ROOT / "reports/forecast_replication_20261204"
IDENTIFIER = r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}"


def recording(root, identifier):
    root = Path(root)
    if not re.fullmatch(IDENTIFIER, identifier) or root.is_symlink():
        raise core.StudyError("INVALID_REQUEST", "Choose a recording from the configured inbox.")
    folder = root / identifier
    if not folder.is_dir() or folder.is_symlink():
        raise core.StudyError("NEEDS_DATA", "Original recording directory is unavailable.")
    for name in ("spool", "metadata"):
        path = folder / name
        if not path.is_dir() or path.is_symlink():
            raise core.StudyError(
                "NEEDS_DATA", "Recording needs original spool and metadata directories."
            )
    path = folder / "recipe.json"
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16384:
        raise core.StudyError(
            "NEEDS_SPECIFICATION", "Supply a regular, bounded recipe.json alongside this recording."
        )
    return folder


def inventory(root):
    root = Path(root)
    if root.is_symlink():
        raise core.StudyError("INVALID_REQUEST", "Recording inbox must be a regular directory.")
    entries = []
    if root.exists():
        for path in sorted(root.iterdir()):
            if len(entries) >= 100:
                break
            if path.is_dir() and not path.is_symlink() and re.fullmatch(IDENTIFIER, path.name):
                try:
                    folder = recording(root, path.name)
                    recipe = core.strict_json((folder / "recipe.json").read_bytes())
                    if not isinstance(recipe, dict):
                        raise ValueError("Recipe object required")
                    question = recipe.get("question")
                    if not isinstance(question, str) or not 1 <= len(question) <= 2000:
                        raise ValueError("Invalid question")
                    entries.append(dict(id=path.name, question=question, status="NOT_AUDITED"))
                except (OSError, ValueError, KeyError, TypeError):
                    entries.append(
                        dict(
                            id=path.name,
                            question="Recording needs inspection",
                            status="NEEDS_INPUTS",
                        )
                    )
    return dict(
        recordings=entries,
        scope="Local inbox only. Listing does not audit data, fit models, qualify capture or start collection.",
    )


def prepare(root, identifier, job):
    folder, job = recording(root, identifier), Path(job)
    # Preserve the original recipe before the outcome-free audit; never tune it from outcomes.
    recipe = core.strict_json((folder / "recipe.json").read_bytes())
    core.save(job / "recipe.json", recipe)
    audit = recordings.write(folder / "spool", folder / "metadata", job / "recording-audit")
    if audit["status"] != "READY_FOR_EXPLORATORY_PLANNING":
        return dict(status="BLOCKED_RECORDING", audit=audit, protocol=None)
    config = recordings.plan(job / "recording-audit", job / "recipe.json", job / "planning")
    protocol = decisions.prepare_market(config)
    core.save(job / "protocol.json", protocol)
    return dict(status="PREPARED", audit=audit, protocol=protocol)


def campaign():
    files = core.strict_json((CAMPAIGN / "checksums.json").read_bytes())
    expected = {p.name for p in CAMPAIGN.iterdir() if p.is_file() and p.name != "checksums.json"}
    if CAMPAIGN.is_symlink() or set(files) != expected:
        raise core.StudyError("BLOCKED_INTEGRITY", "Campaign publication inventory differs.")
    if not isinstance(files, dict):
        raise core.StudyError("BLOCKED_INTEGRITY", "Campaign inventory must be an object.")
    for name, digest in files.items():
        if (
            Path(name).name != name
            or (CAMPAIGN / name).is_symlink()
            or core.sha(CAMPAIGN / name) != digest
        ):
            raise core.StudyError("BLOCKED_INTEGRITY", "Campaign publication bytes changed.")
    summary = core.strict_json((CAMPAIGN / "result.json").read_bytes())
    first = core.strict_json((CAMPAIGN / "first-session.json").read_bytes())
    attempt = core.strict_json((CAMPAIGN / "latest-attempt.json").read_bytes())
    latest_slot = next((slot for slot in summary["slots"] if slot["day"] == attempt["day"]), None)
    if (
        latest_slot is None
        or latest_slot["status"] != attempt["status"]
        or attempt["plan_sha256"] != summary["plan_sha256"]
        or any(latest_slot.get(k) != v for k, v in attempt.items())
    ):
        raise core.StudyError(
            "BLOCKED_INTEGRITY", "Latest receipt does not match its declared slot."
        )
    if core.sha(CAMPAIGN / "first-session.json") != summary["slots"][0]["result_sha256"]:
        raise core.StudyError(
            "BLOCKED_INTEGRITY", "First-session alias differs from its original receipt."
        )
    sessions = []
    completed = [slot for slot in summary["slots"] if slot["status"] == "COMPLETED"]
    if (
        len(completed) != summary["completed_sessions"]
        or len(summary["slots"]) != summary["expected_sessions"]
    ):
        raise core.StudyError("BLOCKED_INTEGRITY", "Campaign counts differ from declared slots.")
    for slot in completed:
        filename = "session-" + slot["day"] + ".json"
        if filename not in files:
            raise core.StudyError(
                "BLOCKED_INTEGRITY", "Completed session has no checked observation report."
            )
        session = core.strict_json((CAMPAIGN / filename).read_bytes())
        if (
            session["conclusion"] != slot["conclusion"]
            or core.sha(CAMPAIGN / filename) != slot["result_sha256"]
        ):
            raise core.StudyError(
                "BLOCKED_INTEGRITY", "Session finding differs from the campaign table."
            )
        sessions.append(
            dict(
                day=slot["day"],
                conclusion=session["conclusion"],
                metrics=session.get("metrics"),
                eligible_opportunities=session.get("eligible_opportunities"),
                total_opportunities=session.get("total_opportunities"),
            )
        )
    return dict(
        status="VERIFIED_PUBLISHED_SNAPSHOT",
        as_of=attempt["ended_at"],
        conclusion=summary["conclusion"],
        completed_sessions=summary["completed_sessions"],
        expected_sessions=summary["expected_sessions"],
        slots=summary["slots"],
        completed_session_results=sessions,
        first_session=dict(
            conclusion=first["conclusion"],
            metrics=first["metrics"],
            eligible_opportunities=first["eligible_opportunities"],
            total_opportunities=first["total_opportunities"],
        ),
        collection_installed=False,
        live_status=False,
        scope="Dated publication, not a live scheduler or current capture check. Replaying or running a new study does not enroll it in the frozen daily campaign.",
        report_url="https://github.com/evananann/crypto-exec-lab/blob/main/reports/forecast_replication_20261204/report.md",
    )


def jobs(store):
    entries = []
    for path in sorted(Path(store).iterdir(), key=lambda p: p.lstat().st_mtime_ns, reverse=True):
        if not re.fullmatch(r"[0-9a-f]{32}", path.name) or path.is_symlink() or not path.is_dir():
            continue
        state, question = "INCOMPLETE_PREPARATION", "Retained request"
        protocol = path / "protocol.json"
        try:
            if protocol.is_symlink() or protocol.stat().st_size > core.MAX_BYTES:
                raise ValueError("Invalid protocol")
            p = core.strict_json(protocol.read_bytes())
            if not isinstance(p, dict):
                raise ValueError("Protocol object required")
            inner = p.get("evaluation", p)
            if not isinstance(inner, dict) or not isinstance(inner.get("config", inner), dict):
                raise ValueError("Evaluation object required")
            question = inner.get("config", inner).get("question", "Retained study")
            if not isinstance(question, str):
                question = "Retained study"
            state = "PREPARED"
            if (path / ".lock").exists() or (path / "run").exists():
                state = (
                    "SAVED_REPORT_REQUIRES_VERIFICATION"
                    if (path / "run/checksums.json").is_file()
                    else "INCOMPLETE_OR_RUNNING"
                )
        except (OSError, ValueError, TypeError, KeyError):
            state = "NEEDS_INSPECTION"
        entries.append(dict(id=path.name, question=question[:2000], state=state))
        if len(entries) >= 100:
            break
    return dict(
        jobs=entries,
        scope="Disk-backed request history. Saved reports are verified on reopen; partial runs are never restarted automatically.",
    )

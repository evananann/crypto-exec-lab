"""Reproduce a published frozen daily forecast from its exact public Release asset."""

import argparse
import hashlib
import json
from pathlib import Path
import tarfile

from research.bot import core, decisions, recordings, replication
from research.roadmap.archive_transfer import checked_archive

SUPPORTED_DAYS = ("2026-12-02", "2026-12-03", "2026-12-04")
MAX_ARCHIVE_BYTES = 32_000_000
PUBLICATION = core.ROOT / "reports/forecast_replication_20261202"
PLAN = Path(__file__).parent / "examples/replication-20261202.json"
FIELDS = (
    "metrics",
    "benchmark_decision",
    "conclusion",
    "eligible_opportunities",
    "total_opportunities",
)


def reproduce(archive, out, session_day="2026-12-02"):
    if session_day not in SUPPORTED_DAYS:
        raise ValueError("Choose a supported published session, never an arbitrary directory.")
    publication = (
        PUBLICATION
        if session_day == "2026-12-02"
        else core.ROOT / ("reports/forecast_replication_" + session_day.replace("-", ""))
    )
    expected_name = (
        "first-session.json" if session_day == "2026-12-02" else "session-" + session_day + ".json"
    )
    archive, out = Path(archive), Path(out)
    plan = replication.load(PLAN)
    binding = core.strict_json((publication / "archive.json").read_bytes())
    if (
        archive.is_symlink()
        or not 0 < archive.stat().st_size <= MAX_ARCHIVE_BYTES
        or archive.stat().st_size != binding["bytes"]
        or core.sha(archive) != binding["sha256"]
    ):
        raise ValueError("Only the exact published bounded public archive is supported.")
    checked_archive(archive)
    index = core.strict_json((publication / "archive-members.json").read_bytes())
    expected = core.strict_json((publication / expected_name).read_bytes())
    metadata_names = {
        f"{venue}-{role}.json" for venue in ("binance", "okx") for role in ("before", "after")
    }
    with tarfile.open(archive, "r:gz") as saved:
        if {m.name for m in saved.getmembers()} != set(index):
            raise ValueError("Release member inventory differs from publication.")
        for member in saved.getmembers():
            with saved.extractfile(member) as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != index[member.name]:
                    raise ValueError("Original public member bytes differ.")
        out.mkdir(parents=True, exist_ok=False)
        (out / "spool").mkdir()
        (out / "metadata").mkdir()
        core.save(
            out / "started.json",
            dict(archive_sha256=core.sha(archive), plan_sha256=core.sha(PLAN), new_observations=0),
        )
        for member in saved.getmembers():
            name = member.name
            if name.startswith("spool/"):
                target = out / "spool" / Path(name).name
            elif name.removeprefix("source/metadata--") in metadata_names:
                target = out / "metadata" / name.removeprefix("source/metadata--")
            elif name == "source/recipe.json":
                target = out / "recipe.json"
            else:
                continue
            with saved.extractfile(member) as source, target.open("xb") as dest:
                dest.write(source.read())
    if core.strict_json((out / "recipe.json").read_bytes()) != plan["recipe"]:
        raise ValueError("Original recipe differs from the frozen replication.")
    audit = recordings.write(out / "spool", out / "metadata", out / "audit")
    if audit["status"] != "READY_FOR_EXPLORATORY_PLANNING":
        raise ValueError("Restored recording failed original-order audit.")
    config = recordings.plan(out / "audit", out / "recipe.json", out / "planning")
    core.save(
        out / "protocol.json",
        decisions.prepare_market(config, family_size=plan["policy"]["family_size"]),
    )
    result = decisions.run(out / "protocol.json", out / "study")
    decisions.verify(out / "study")
    if any(result[key] != expected[key] for key in FIELDS):
        raise ValueError(
            "Published numeric decision did not reproduce; retain the complete failed replay."
        )
    receipt = dict(
        status="RELEASED_SOURCE_NUMERICALLY_REPRODUCED",
        archive_sha256=core.sha(archive),
        verified_members=len(index),
        model_refitted_from_training_only=True,
        matched_fields=list(FIELDS),
        metrics=result["metrics"],
        conclusion=result["conclusion"],
        new_observations=0,
        independent_replication_count_increment=0,
        deployment_authorized=False,
        scope=f"Retrospective relocated replay of the same {session_day} observations; no new evidence, deployment or immutable storage claim.",
        session_day=session_day,
    )
    core.save(out / "reproduction.json", receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--session-day", choices=SUPPORTED_DAYS, default="2026-12-02")
    args = parser.parse_args()
    try:
        print(json.dumps(reproduce(args.archive, args.out, args.session_day), indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError):
        print(
            "BLOCKED_INTEGRITY: Published source did not reproduce; retain original files and failed replay."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

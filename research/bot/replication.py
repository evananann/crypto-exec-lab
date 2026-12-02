"""Finite, prospectively frozen daily replications; no pooling or deployment verdicts."""

import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path

from research.bot import core, decisions, market, recordings


def today():
    return datetime.now(timezone.utc).date().isoformat()


def methods():
    return {
        name: core.sha(core.ROOT / name)
        for name in sorted(
            set(market.METHODS)
            | {
                "research/bot/decisions.py",
                "research/bot/recordings.py",
                "research/bot/replication.py",
                "research/roadmap/qualification_soak.py",
            }
        )
    }


def freeze(recipe_path, days, out):
    if not 2 <= len(days) <= 10 or days != sorted(set(days)):
        raise ValueError("Declare 2–10 unique chronological UTC dates.")
    for day in days:
        if date.fromisoformat(day).isoformat() != day or day < today():
            raise ValueError(
                "Replication dates must be today or later; inspected historical tapes are excluded."
            )
    recipe = core.strict_json(Path(recipe_path).read_bytes())
    reference = core.strict_json(
        (Path(__file__).parent / "examples/recording-recipe.json").read_bytes()
    )
    if recipe != reference:
        raise ValueError(
            "This finite replication supports only the unchanged published pilot recipe."
        )
    config = core.strict_json(
        (core.ROOT / "deploy/continuous-capture/feeds.example.json").read_bytes()
    )
    config.update(
        segment_seconds=30,
        maximum_spool_bytes=500_000_000,
        reserve_free_bytes=100_000_000,
        maximum_silence_seconds=20,
    )
    plan = dict(
        schema_version=1,
        product="daily_forecast_replication_v1",
        days=days,
        created_at=datetime.now(timezone.utc).isoformat(),
        recipe=recipe,
        capture_seconds=360,
        attempts_per_day=1,
        collector_config=config,
        policy=decisions.policy(recipe["inference"], 2 * len(days)),
        methods=methods(),
        deployment_authorized=False,
        formal_conclusion_authorized=False,
        scope="Exploratory fixed-recipe daily replication. Local timestamps and hashes do not prove independent preregistration or unseen data. No pooling across days; all declared slots retained.",
    )
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("xb") as stream:
        stream.write(core.encoded(plan))
    return plan


def load(path):
    plan = core.strict_json(Path(path).read_bytes())
    if (
        plan["product"] != "daily_forecast_replication_v1"
        or plan["methods"] != methods()
        or plan["policy"] != decisions.policy(plan["recipe"]["inference"], 2 * len(plan["days"]))
        or plan["deployment_authorized"] is not False
        or plan["formal_conclusion_authorized"] is not False
    ):
        raise ValueError("Replication method or frozen policy changed.")
    return plan


def capture(plan_path, root, day=None):
    """Exactly one directory reservation before any network request; never retry a slot."""
    from research.roadmap.public_instruments import fetch
    from research.roadmap.qualification_soak import run_capture

    plan_path, root = Path(plan_path), Path(root)
    plan = load(plan_path)
    day = today() if day is None else day
    if day not in plan["days"] or day != today():
        raise ValueError("Only the current declared UTC day can be captured.")
    if datetime.fromisoformat(plan["created_at"]) >= datetime.now(timezone.utc):
        raise ValueError("Freeze must precede acquisition.")
    out = root / day
    out.mkdir(parents=True, exist_ok=False)
    receipt = dict(
        day=day,
        plan_sha256=core.sha(plan_path),
        status="ATTEMPT_STARTED",
        started_at=datetime.now(timezone.utc).isoformat(),
        attempts=1,
    )
    core.save(out / "attempt.json", receipt)
    try:
        metadata = out / "metadata"
        metadata.mkdir()
        core.save(out / "collector-config.json", plan["collector_config"])
        core.save(out / "recipe.json", plan["recipe"])
        for venue in ("binance", "okx"):
            core.save(metadata / (venue + "-before.json"), fetch(venue))
        process = run_capture(
            out / "collector-config.json",
            out / "spool",
            out / "capture.log",
            plan["capture_seconds"],
        )
        core.save(out / "capture-process.json", process)
        for venue in ("binance", "okx"):
            core.save(metadata / (venue + "-after.json"), fetch(venue))
        if today() != day or process["forced_kill"] or process["exit_code"] != 0:
            raise ValueError("Capture did not finish cleanly within the declared day.")
        audit = recordings.write(out / "spool", metadata, out / "audit")
        if audit["status"] != "READY_FOR_EXPLORATORY_PLANNING":
            raise ValueError("Recording failed original-order readiness checks.")
        config = recordings.plan(out / "audit", out / "recipe.json", out / "planning")
        protocol = decisions.prepare_market(config, family_size=2 * len(plan["days"]))
        core.save(out / "protocol.json", protocol)
        result = decisions.run(out / "protocol.json", out / "study")
        decisions.verify(out / "study")
        receipt.update(
            status="COMPLETED",
            conclusion=result["conclusion"],
            result_sha256=core.sha(out / "study/result.json"),
        )
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        receipt.update(
            status="FAILED",
            reason=type(error).__name__,
            detail="Retain the complete attempt; inspect original capture/audit files. No retry or replacement in this slot.",
        )
    receipt["ended_at"] = datetime.now(timezone.utc).isoformat()
    core.save(out / "completion.json", receipt)
    return receipt


def combine(plan, slots):
    """Pure decision table. Missing/faulted windows dominate any selected successes."""
    complete = all(slot.get("status") == "COMPLETED" for slot in slots)
    verdicts = [slot.get("conclusion") for slot in slots]
    if not complete:
        conclusion = "INCONCLUSIVE_INCOMPLETE_REPLICATION"
    elif "OBSERVED_BENCHMARK_FAILURE" in verdicts:
        conclusion = "OBSERVED_BENCHMARK_FAILURE"
    elif all(v == "FURTHER_RESEARCH_ONLY" for v in verdicts):
        conclusion = "CONSISTENT_FURTHER_RESEARCH_ONLY"
    else:
        conclusion = "INCONCLUSIVE_UNCERTAINTY"
    return dict(
        conclusion=conclusion,
        slots=slots,
        expected_sessions=len(plan["days"]),
        completed_sessions=sum(s.get("status") == "COMPLETED" for s in slots),
        deployment_authorized=False,
        formal_conclusion_authorized=False,
        scope=plan["scope"],
        policy=plan["policy"],
        answer="Advance only to further research if every declared day clears both benchmark hurdles and adjusted intervals. A missing or failed day prevents a complete replication claim. Forecast accuracy does not establish tradable value.",
    )


def summarize(plan_path, root, out):
    plan_path, root, out = Path(plan_path), Path(root), Path(out)
    plan = load(plan_path)
    slots, sessions, source_hashes = [], set(), set()
    for day in plan["days"]:
        folder = root / day
        slot = dict(day=day, status="MISSED" if day < today() else "PENDING")
        if (folder / "attempt.json").exists():
            slot["status"] = "INTERRUPTED_OR_RUNNING"
        if (folder / "completion.json").exists():
            slot = core.strict_json((folder / "completion.json").read_bytes())
            attempt = core.strict_json((folder / "attempt.json").read_bytes())
            if (
                slot["day"] != day
                or slot["plan_sha256"] != core.sha(plan_path)
                or any(
                    slot.get(k) != attempt.get(k)
                    for k in ("day", "started_at", "attempts", "plan_sha256")
                )
                or not (plan["created_at"] < slot["started_at"] <= slot["ended_at"])
                or datetime.fromisoformat(slot["started_at"]).date().isoformat() != day
                or datetime.fromisoformat(slot["ended_at"]).date().isoformat() != day
            ):
                raise ValueError("Attempt does not match its declared prospective slot.")
            if slot["status"] == "COMPLETED":
                report = decisions.verify(folder / "study")
                protocol = core.strict_json((folder / "study/protocol.json").read_bytes())
                audit = recordings.verify(folder / "audit")
                config = protocol["evaluation"]["config"]
                if (
                    core.sha(folder / "study/result.json") != slot["result_sha256"]
                    or report["conclusion"] != slot["conclusion"]
                    or protocol["policy"] != plan["policy"]
                    or core.strict_json((folder / "recipe.json").read_bytes()) != plan["recipe"]
                    or config
                    != core.strict_json((folder / "planning/market-config.json").read_bytes())
                ):
                    raise ValueError(
                        "Completed replication differs from the frozen recipe or result."
                    )
                # Recompute the outcome-free window conversion to bind the recipe to this tape.
                grid = plan["recipe"]["grid_ms"]
                anchor = (
                    (audit["metrics"]["first_writer_ns"] + grid * market.NS - 1)
                    // (grid * market.NS)
                ) * grid
                for kind in ("train", "test"):
                    pair = plan["recipe"][kind + "_offsets_ms"]
                    if config[kind] != dict(
                        start_ms=anchor + pair[0], end_ms=anchor + pair[1], grid_ms=grid
                    ):
                        raise ValueError("Replication calendar changed.")
                for key, value in plan["recipe"].items():
                    if (
                        key not in ("train_offsets_ms", "test_offsets_ms", "grid_ms")
                        and config[key] != value
                    ):
                        raise ValueError("Replication fitting recipe changed.")
                from research.continuous_capture import verify_spool

                inventory = verify_spool(Path(config["spool"]))
                for key in ("spool", "metadata"):
                    if Path(config[key]).resolve() != Path(audit["sources"][key]).resolve():
                        raise ValueError(
                            "Audit and evaluation reference different original sources."
                        )
                start_ns = int(datetime.fromisoformat(slot["started_at"]).timestamp() * 1e9)
                end_ns = int(datetime.fromisoformat(slot["ended_at"]).timestamp() * 1e9)
                for segment in inventory["verified_segments"]:
                    manifest_path = Path(config["spool"]) / segment["file"].replace(
                        ".jsonl.gz", ".manifest.json"
                    )
                    manifest = core.strict_json(manifest_path.read_bytes())
                    if not (
                        start_ns
                        <= manifest["clock_before"]["wall_ns"]
                        <= manifest["clock_after"]["wall_ns"]
                        <= end_ns
                    ):
                        raise ValueError(
                            "Original capture clocks fall outside the reserved attempt."
                        )
                identities = {s["session_id"] for s in inventory["verified_segments"]}
                hashes = {
                    v["sha256"]
                    for k, v in protocol["evaluation"]["sources"].items()
                    if k.endswith(".jsonl.gz")
                }
                if sessions & identities or source_hashes & hashes:
                    raise ValueError(
                        "Repeated source session cannot count as independent replication."
                    )
                sessions |= identities
                source_hashes |= hashes
                slot["benchmarks"] = report["benchmark_decision"]["benchmarks"]
        slots.append(slot)
    result = combine(plan, slots)
    result["plan_sha256"] = core.sha(plan_path)
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "result.json", result)
    (out / "report.md").write_text(
        "# Daily replication decision\n\n**"
        + result["conclusion"]
        + "**\n\n"
        + result["scope"]
        + "\n\n"
        + result["answer"]
        + "\n\n| UTC day | Status | Finding |\n|---|---|---|\n"
        + "\n".join(
            "| "
            + s["day"]
            + " | "
            + s["status"]
            + " | "
            + s.get("conclusion", "Not available")
            + " |"
            for s in slots
        )
        + "\n"
    )
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir() if p.is_file()})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("freeze")
    p.add_argument("--recipe", type=Path, required=True)
    p.add_argument("--days", nargs="+", required=True)
    p.add_argument("--out", type=Path, required=True)
    for action in ("capture", "summarize"):
        p = sub.add_parser(action)
        p.add_argument("--plan", type=Path, required=True)
        p.add_argument("--root", type=Path, required=True)
        if action == "summarize":
            p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "freeze":
            result = freeze(args.recipe, args.days, args.out)
        elif args.action == "capture":
            result = capture(args.plan, args.root)
        else:
            result = summarize(args.plan, args.root, args.out)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError):
        print("BLOCKED_INTEGRITY: Preserve the original plan and attempts; no automatic retries.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

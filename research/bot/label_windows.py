"""Read-only declared forecast-window overlap; never infer independent replications."""

import argparse
import csv
import io
from bisect import bisect_left, bisect_right
from html import escape
from pathlib import Path
import re

from research.bot import core, history, history_overlap

MAX_QUERIES = history_overlap.MAX_COMPARISONS
LIMITS = [
    "Declared windows use [decision_ms, decision_ms + horizon_ms). Positive-duration intersections and boundary-only contact are reported separately; sharing a price endpoint may still induce dependence.",
    "Overlapping windows are a dependence warning, not proof of data leakage, matching physical observations, equal targets or a causal effect. No-overlap does not prove independence.",
    "Comparisons require equal declared instrument, clock and evidence kind; horizons may differ. Clock origins and instrument identity are not authenticated. Renamed instruments, shifted clock origins and transformed labels remain unresolved.",
    "Only retained, completed, verified and fingerprintable forecast cohorts are examined. Prepared, failed, unsupported and unscorable requests stay visible and do not become zero-overlap evidence.",
    "Shared outcomes inside a paired challenger family are collapsed before comparisons across studies. Pair counts are window intersections, not independent trades or additional observations.",
    "This audit does not see training-label intervals, source tapes, omitted/deleted research or complete search history. It performs no purging, resampling, multiplicity correction, effective-sample-size estimation, ranking or advancement.",
]


def require(ok):
    if not ok:
        raise ValueError("Declared label-window audit did not verify.")


def count(left, left_horizon, right, right_horizon):
    """Count intersecting interval pairs without materializing the quadratic pair set."""
    positive = aligned = boundary = 0
    for start in left:
        end = start + left_horizon
        positive += bisect_left(right, end) - bisect_right(right, start - right_horizon)
        aligned += bisect_right(right, start) - bisect_left(right, start)
        for stamp in (end, start - right_horizon):
            boundary += bisect_right(right, stamp) - bisect_left(right, stamp)
    return dict(
        positive_duration_pairs=positive,
        aligned_start_pairs=aligned,
        identical_window_pairs=aligned if left_horizon == right_horizon else 0,
        shifted_start_overlap_pairs=positive - aligned,
        boundary_only_pairs=boundary,
    )


def summarize(series):
    """Internal verified coordinates only. No target values or coordinates leave this function."""
    require(isinstance(series, list) and len(series) <= 1000)
    points = queries = 0
    prepared, cohorts = [], []
    candidate_keys = set()
    for item in series:
        require(
            isinstance(item, dict)
            and set(item) == {"study_id", "candidate_ids", "context", "horizon_ms", "points"}
        )
        h, rows = item["horizon_ms"], item["points"]
        require(type(h) is int and 1 <= h <= 86400000 and isinstance(rows, dict))
        require(set(item["context"]) == {"instrument", "clock", "evidence_kind"})
        require(all(isinstance(v, str) and v for v in item["context"].values()))
        require(
            isinstance(item["study_id"], str) and re.fullmatch("[0-9a-f]{32}", item["study_id"])
        )
        require(isinstance(item["candidate_ids"], list) and bool(item["candidate_ids"]))
        require(
            all(
                isinstance(n, str) and re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,39}", n)
                for n in item["candidate_ids"]
            )
        )
        keys = {(item["study_id"], c) for c in item["candidate_ids"]}
        require(len(keys) == len(item["candidate_ids"]) and not keys.intersection(candidate_keys))
        candidate_keys.update(keys)
        stamps = list(rows)
        require(all(type(t) is int and 0 <= t <= 10**16 for t in stamps))
        require(all(a < b for a, b in zip(stamps, stamps[1:])))
        require(all(type(v) is bool for v in rows.values()))
        eligible = [t for t, ok in rows.items() if ok]
        points += len(stamps)
        require(points <= history_overlap.MAX_POINTS)
        prepared.append((item, stamps, eligible))

    def compare(a, ha, b, hb):
        nonlocal queries
        if len(a) > len(b):
            a, ha, b, hb = b, hb, a, ha
        queries += len(a)
        require(queries <= MAX_QUERIES)
        return count(a, ha, b, hb)

    for item, stamps, eligible in prepared:
        within = {}
        for name, times in [("declared_calendar", stamps), ("eligible_targets", eligible)]:
            result = compare(times, item["horizon_ms"], times, item["horizon_ms"])
            within[name] = dict(
                positive_duration_pairs=(result["positive_duration_pairs"] - len(times)) // 2,
                boundary_only_pairs=result["boundary_only_pairs"] // 2,
            )
        cohorts.append(
            dict(
                study_id=item["study_id"],
                candidate_ids=item["candidate_ids"],
                context=item["context"],
                horizon_ms=item["horizon_ms"],
                calendar_points=len(stamps),
                eligible_points=len(eligible),
                within_cohort=within,
            )
        )
    pairs = []
    for i, (left, la, le) in enumerate(prepared):
        for j in range(i + 1, len(prepared)):
            right, ra, re_ = prepared[j]
            if left["study_id"] == right["study_id"] or left["context"] != right["context"]:
                continue
            calendar = compare(la, left["horizon_ms"], ra, right["horizon_ms"])
            eligible = compare(le, left["horizon_ms"], re_, right["horizon_ms"])
            if calendar["positive_duration_pairs"] or calendar["boundary_only_pairs"]:
                pairs.append(
                    dict(
                        cohort_indexes=[i, j],
                        study_ids=[left["study_id"], right["study_id"]],
                        declared_calendar=calendar,
                        jointly_eligible_targets=eligible,
                    )
                )
    return dict(
        cohorts=cohorts, cross_study_pairs=pairs, point_count=points, window_start_queries=queries
    )


def inspect(store):
    store = Path(store)
    require(store.is_dir() and not store.is_symlink())

    def folders():
        return sorted(
            (p for p in store.iterdir() if re.fullmatch("[0-9a-f]{32}", p.name)),
            key=lambda p: p.name,
        )

    before = folders()
    require(len(before) <= history.MAX_STUDIES)
    studies, series, anchors = [], [], []
    point_count = 0
    for folder in before:
        try:
            require(folder.is_dir() and not folder.is_symlink())
            entry = history.study(folder)
            local = {}
            skipped = 0
            for candidate in entry["candidates"]:
                private = candidate.get("_overlap")
                if private is None:
                    skipped += 1
                    continue
                digest = candidate["outcome_fingerprint"]
                if digest in local:
                    local[digest]["candidate_ids"].append(candidate["id"])
                    continue
                context = private["context"]
                local[digest] = dict(
                    study_id=folder.name,
                    candidate_ids=[candidate["id"]],
                    context={k: context[k] for k in ("instrument", "clock", "evidence_kind")},
                    horizon_ms=context["horizon_ms"],
                    points={t: value[0] for t, value in private["points"].items()},
                )
            summary = dict(
                id=folder.name,
                state=entry["state"],
                checked_cohorts=len(local),
                unscored_candidates=skipped,
            )
            anchor = None
            if entry["state"] == "VERIFIED_COMPLETED":
                anchor = (
                    folder,
                    core.sha(folder / "protocol.json"),
                    core.sha(folder / "run/checksums.json"),
                )
                summary.update(protocol_sha256=anchor[1], run_inventory_sha256=anchor[2])
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            ArithmeticError,
            AttributeError,
            core.StudyError,
        ):
            studies.append(
                dict(
                    id=folder.name,
                    state="UNVERIFIABLE",
                    checked_cohorts=0,
                    unscored_candidates=None,
                )
            )
            continue
        point_count += sum(len(value["points"]) for value in local.values())
        require(point_count <= history_overlap.MAX_POINTS)
        series.extend(local.values())
        studies.append(summary)
        if anchor is not None:
            anchors.append(anchor)
    result = summarize(series)
    require(folders() == before)
    for folder, protocol, inventory in anchors:
        require(
            not (folder / ".lock").exists()
            and core.sha(folder / "protocol.json") == protocol
            and core.sha(folder / "run/checksums.json") == inventory
        )
    unresolved = sum(
        s["state"] != "VERIFIED_COMPLETED" or s["unscored_candidates"] != 0 for s in studies
    )
    cross = sum(
        p["jointly_eligible_targets"]["positive_duration_pairs"] > 0
        for p in result["cross_study_pairs"]
    )
    boundary = sum(
        p["jointly_eligible_targets"]["boundary_only_pairs"] > 0
        for p in result["cross_study_pairs"]
    )
    within = sum(
        c["within_cohort"]["eligible_targets"]["positive_duration_pairs"] > 0
        for c in result["cohorts"]
    )
    return dict(
        schema_version=1,
        status="SCOPED_DECLARED_WINDOW_AUDIT",
        finding="DECLARED_CROSS_STUDY_WINDOW_OVERLAP"
        if cross
        else "DECLARED_CROSS_STUDY_ENDPOINT_CONTACT"
        if boundary
        else "INCOMPLETE_LOCAL_HISTORY"
        if unresolved
        else "NO_COMPLETED_FORECASTS"
        if not result["cohorts"]
        else "WITHIN_COHORT_WINDOW_OVERLAP"
        if within
        else "NO_ELIGIBLE_WINDOW_CONTACT_DETECTED",
        studies=studies,
        retained_requests=len(studies),
        unresolved_requests=unresolved,
        eligible_cross_study_overlap_pairs=cross,
        eligible_cross_study_boundary_pairs=boundary,
        cohorts_with_internal_overlap=within,
        **result,
        independent_replications=None,
        selection_history_complete=False,
        statistical_inference_performed=False,
        cross_study_multiplicity_corrected=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        new_observations=0,
        methods={
            str(p.relative_to(core.ROOT)): core.sha(p)
            for p in (
                Path(__file__),
                Path(core.__file__),
                Path(history.__file__),
                Path(history_overlap.__file__),
            )
        },
        limitations=LIMITS,
    )


def render(result):
    text = "# Declared forecast-window audit\n\n" + result["finding"] + "\n\n"
    text += f"Retained requests: {result['retained_requests']}; unresolved: {result['unresolved_requests']}; checked cohorts: {len(result['cohorts'])}.\n\n"
    text += f"Cross-study cohort pairs with eligible positive-duration overlap: {result['eligible_cross_study_overlap_pairs']}; endpoint contact: {result['eligible_cross_study_boundary_pairs']}. These are not independent observations or leakage verdicts.\n\n"
    text += (
        "\n".join("- " + v for v in LIMITS)
        + "\n\n```json\n"
        + core.encoded(result).decode()
        + "```\n"
    )
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Forecast label windows</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def demo_store(root):
    """Two invented verified cohorts with shifted starts/different horizons, plus an unscored request."""
    from research.bot import decisions

    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    example = core.ROOT / "research/bot/examples"
    for index, offset, horizon in [(0, 0, 5000), (1, 500, 10000), (2, 0, 5000)]:
        folder = root / (f"{index + 1:032x}")
        folder.mkdir()
        rows = list(csv.DictReader(io.StringIO((example / "synthetic_forecasts.csv").read_text())))
        for row in rows:
            row["decision_time_ms"] = str(int(row["decision_time_ms"]) + offset)
            if row["eligible"] == "1":
                row["feature_cutoff_ms"] = str(int(row["feature_cutoff_ms"]) + offset)
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=core.FORECAST_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        data = folder / "predictions.csv"
        data.write_text(stream.getvalue())
        meta = core.strict_json((example / "synthetic_forecasts.json").read_bytes())
        require(meta["evidence_kind"] == "synthetic" and meta["clock"] == "synthetic_time_ms")
        for key in ("start_ms", "end_ms"):
            meta["calendar"][key] += offset
        meta["model_training_end_ms"] += offset
        meta["data_end_ms"] += offset + horizon
        meta["horizon_ms"] = horizon
        metadata = folder / "metadata.json"
        core.save(metadata, meta)
        protocol = decisions.prepare(
            "Does the candidate improve a forecast?",
            core.FAMILIES[0],
            "csv",
            dict(metric="mae", horizon_ms=horizon),
            data,
            metadata,
            None,
        )
        core.save(folder / "protocol.json", protocol)
        if index < 2:
            decisions.run(folder / "protocol.json", folder / "run")
    return root


def write(result, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "result.json", result)
    md, html = render(result)
    (out / "report.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--store", type=Path)
    mode.add_argument("--demo", action="store_true")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if args.out.exists() or args.out.is_symlink():
        cli.error("Choose a fresh report directory; prior audits are retained.")
    if args.demo:
        args.out.mkdir(parents=True, exist_ok=False)
        result = inspect(demo_store(args.out / "studies"))
        write(result, args.out / "audit")
    else:
        result = inspect(args.store)
        write(result, args.out)
    print(result["finding"])


if __name__ == "__main__":
    main()

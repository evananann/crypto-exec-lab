"""Read-only local study history, exact reuse and declared-calendar overlap."""

import argparse
from collections import defaultdict
import hashlib
from html import escape
from pathlib import Path
import re

from research.bot import challengers, core, decisions, history_overlap

MAX_STUDIES = 100
LIMITATIONS = [
    "Only retained requests in this local store are visible; deleted, omitted and external studies remain unknown.",
    "Overlap uses equal declared timestamps, instrument, clock type, horizon and evidence kind. Clock origins and physical source identity are not authenticated; differing grids without shared timestamps, overlapping label intervals, rounded or transformed targets remain unresolved.",
    "Matching targets are a reuse warning, not authenticated dataset identity. Distinct fingerprints do not prove independent evidence.",
    "Prepared, locked, incomplete, unsupported and unverifiable studies supply no outcome fingerprint and remain visible.",
    "Within-family shared outcomes are expected for paired comparisons. Separate studies' correction families are not combined or statistically corrected here.",
]


def read(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= core.MAX_BYTES:
        raise ValueError("A bounded regular protocol is required.")
    value = core.strict_json(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError("A protocol object is required.")
    return value


def canonical(text):
    value = core.decimal(text)
    if not value:
        return "0"
    fixed = format(value, "f")
    return fixed.rstrip("0").rstrip(".") if "." in fixed else fixed


def fingerprint(p, result):
    """Called only on completed verified reports; preparation never inspects targets."""
    core.validate_protocol(p)
    if p["family"] != core.FAMILIES[0] or p["source"] != "csv" or p["data_state"] != "ATTACHED":
        return None
    rows = core.ledger(p)
    # Reconcile descriptive losses only; never recompute the original interval.
    fresh = core.supplied_forecast(dict(p, inference=None), rows)
    for key in ("metrics", "total_opportunities", "eligible_opportunities"):
        if fresh[key] != result.get(key):
            raise ValueError("Retained losses or coverage did not reconcile to source outcomes.")
    meta = p["metadata"]
    identity = {
        k: meta[k] for k in ("instrument", "clock", "horizon_ms", "calendar", "evidence_kind")
    }
    outcomes, forecasts = hashlib.sha256(), hashlib.sha256()
    points = {}
    outcomes.update(core.encoded(identity))
    forecasts.update(core.encoded(identity))
    for row in rows:
        eligible = row["eligible"] == "1"
        # IDs, predictions, metric and training cutoff do not define the target series.
        target = [
            row["decision_time_ms"],
            row["eligible"],
            canonical(row["target_bps"]) if eligible else None,
        ]
        outcomes.update(core.encoded(target))
        points[int(row["decision_time_ms"])] = (
            eligible,
            hashlib.sha256(core.encoded(target[2])).hexdigest() if eligible else None,
        )
        forecasts.update(
            core.encoded(
                target + [canonical(row["candidate_prediction_bps"]) if eligible else None]
            )
        )
    if not fresh["eligible_opportunities"]:
        return None
    core.validate_protocol(p)
    return dict(
        outcome_fingerprint=outcomes.hexdigest(),
        prediction_fingerprint=forecasts.hexdigest(),
        eligible_opportunities=fresh["eligible_opportunities"],
        total_opportunities=len(rows),
        metric=p["parameters"]["metric"],
        evidence_kind=meta["evidence_kind"],
        _overlap=dict(
            context={k: identity[k] for k in identity if k != "calendar"}, points=points
        ),
    )


def scored(p, run, result):
    if p.get("product") == decisions.PRODUCT:
        return fingerprint(p["evaluation"], result)
    if p.get("product") == decisions.MARKET_PRODUCT:
        path = run / "evaluation/evaluation/report"
        if not path.exists():
            return None
        raw = core.verify_completed(path)
        inner = read(path / "protocol.json")
        for key in ("metrics", "total_opportunities", "eligible_opportunities"):
            if raw.get(key) != result.get(key):
                raise ValueError("Generated ledger differs from the retained market result.")
        return fingerprint(inner, result)
    if p.get("family") == core.FAMILIES[0] and p.get("source") == "csv":
        return fingerprint(p, result)
    return None


def study(folder):
    p = read(folder / "protocol.json")
    entry = dict(
        id=folder.name,
        product=p.get("product", p.get("workflow", p.get("family", "UNKNOWN"))),
        state="PREPARED_UNSCORED",
        candidates=[],
    )
    run = folder / "run"
    if (folder / ".lock").exists():
        return dict(entry, state="IN_PROGRESS_OR_INTERRUPTED")
    if not run.exists():
        return entry
    if run.is_symlink():
        raise ValueError("A retained run cannot be a symlink.")
    if not (run / "checksums.json").is_file():
        return dict(entry, state="INCOMPLETE_RUN")
    if core.sha(folder / "protocol.json") != core.sha(run / "protocol.json"):
        raise ValueError("Prepared and executed protocols differ.")
    engine = challengers if p.get("product") == challengers.PRODUCT else decisions
    inventory_sha = core.sha(run / "checksums.json")
    result = engine.verify(run)
    entry.update(state="VERIFIED_COMPLETED", conclusion=result["conclusion"])
    contracts = p["candidates"] if engine is challengers else [dict(id="single", protocol=p)]
    for c in contracts:
        cp = c["protocol"]
        if result["conclusion"].startswith(("BLOCKED", "NEEDS", "UNSUPPORTED")):
            entry["candidates"].append(
                dict(id=c["id"], conclusion=result["conclusion"], outcome_state="NOT_FINGERPRINTED")
            )
            continue
        crun = run / c["id"] if engine is challengers else run
        report = decisions.verify(crun) if engine is challengers else result
        if report.get("metrics") is None or report.get("conclusion", "").startswith(
            ("BLOCKED", "NEEDS", "UNSUPPORTED")
        ):
            value = None
        else:
            value = scored(cp, crun, report)
        entry["candidates"].append(
            dict(
                id=c["id"],
                conclusion=report["conclusion"],
                outcome_state="CHECKED" if value else "NOT_FINGERPRINTED",
                declared_family_size=cp.get("policy", {}).get("family_size"),
                **(value or {}),
            )
        )
    if (
        (folder / ".lock").exists()
        or core.sha(folder / "protocol.json") != core.sha(run / "protocol.json")
        or core.sha(run / "checksums.json") != inventory_sha
    ):
        raise ValueError("The request acquired a writer during history inspection.")
    return entry


def inspect(store):
    store = Path(store)
    if store.is_symlink() or not store.is_dir():
        raise ValueError("Use an existing regular local run store.")
    folders = sorted(
        (p for p in store.iterdir() if re.fullmatch(r"[0-9a-f]{32}", p.name)), key=lambda p: p.name
    )
    if len(folders) > MAX_STUDIES:
        raise ValueError("Store exceeds the audit bound; no truncated clean history is reported.")
    studies, groups, overlap_series = [], defaultdict(list), []
    point_count = 0
    for folder in folders:
        try:
            if folder.is_symlink() or not folder.is_dir():
                raise ValueError("Invalid retained request.")
            entry = study(folder)
            # Collapse shared outcomes within a paired family before cross-study checks.
            local = {}
            for candidate in entry["candidates"]:
                private = candidate.pop("_overlap", None)
                if private is not None:
                    local.setdefault(candidate["outcome_fingerprint"], private)
            new_points = sum(len(v["points"]) for v in local.values())
            point_count += new_points
            overlap_series.extend(
                dict(study_id=folder.name, outcome_fingerprint=digest, **private)
                for digest, private in local.items()
            )
            studies.append(entry)
            for candidate in entry["candidates"]:
                if candidate.get("outcome_fingerprint"):
                    groups[candidate["outcome_fingerprint"]].append(
                        dict(study_id=folder.name, **candidate)
                    )
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            ArithmeticError,
            AttributeError,
            core.StudyError,
        ):
            studies.append(dict(id=folder.name, state="UNVERIFIABLE", candidates=[]))
        if point_count > history_overlap.MAX_POINTS:
            raise ValueError("History overlap point budget exceeded; no truncated audit.")
    matches = []
    for digest, members in sorted(groups.items()):
        if len(members) > 1:
            ids = sorted({m["study_id"] for m in members})
            matches.append(
                dict(
                    outcome_fingerprint=digest,
                    study_ids=ids,
                    members=members,
                    scope="ACROSS_STUDIES" if len(ids) > 1 else "WITHIN_PAIRED_FAMILY",
                    distinct_prediction_vectors=len({m["prediction_fingerprint"] for m in members}),
                )
            )
    across = sum(g["scope"] == "ACROSS_STUDIES" for g in matches)
    overlaps = history_overlap.compare(overlap_series)
    unresolved = sum(s["state"] != "VERIFIED_COMPLETED" for s in studies)
    unfingerprinted = sum(c["outcome_state"] != "CHECKED" for s in studies for c in s["candidates"])
    return dict(
        status="SCOPED_LOCAL_HISTORY",
        studies=studies,
        matching_outcome_groups=matches,
        retained_requests=len(studies),
        verified_completed_requests=sum(s["state"] == "VERIFIED_COMPLETED" for s in studies),
        unresolved_requests=unresolved,
        unfingerprinted_candidates=unfingerprinted,
        across_study_reuse_groups=across,
        overlapping_calendar_pairs=overlaps,
        cross_study_overlap_pairs=len(overlaps),
        finding="REPEATED_DECLARED_OUTCOMES"
        if across
        else "OVERLAPPING_DECLARED_CALENDARS"
        if overlaps
        else "INCOMPLETE_LOCAL_HISTORY"
        if unresolved or unfingerprinted
        else "NO_COMPLETED_FORECASTS"
        if not groups
        else "NO_EXACT_CROSS_STUDY_MATCH_DETECTED",
        independent_replications=None,
        selection_history_complete=False,
        cross_study_multiplicity_corrected=False,
        implementation_sha256=core.sha(Path(__file__)),
        evaluator_sha256=core.sha(Path(core.__file__)),
        overlap_implementation_sha256=core.sha(Path(history_overlap.__file__)),
        deployment_authorized=False,
        formal_conclusion_authorized=False,
        models_fitted=False,
        statistical_inference_performed=False,
        new_observations=0,
        limitations=LIMITATIONS,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--store", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        result = inspect(args.store)
        args.out.mkdir(parents=True, exist_ok=False)
        core.save(args.out / "result.json", result)
        text = "# Local research-history audit\n\n" + result["finding"] + "\n\n"
        text += f"Retained requests: {result['retained_requests']}; verified completed: {result['verified_completed_requests']}; unresolved: {result['unresolved_requests']}.\n\n"
        text += "Independent replication count: unknown. This local scan does not authorize advancement or correct cross-study selection.\n\n"
        text += (
            "\n".join("- " + v for v in LIMITATIONS)
            + "\n\n```json\n"
            + core.encoded(result).decode()
            + "```\n"
        )
        (args.out / "report.md").write_text(text)
        (args.out / "report.html").write_text(
            '<!doctype html><meta charset="utf-8"><title>Research history</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
            + escape(text)
            + "</pre>"
        )
        core.save(args.out / "checksums.json", {p.name: core.sha(p) for p in args.out.iterdir()})
        print(result["finding"])
        return 0
    except (OSError, ValueError, KeyError, TypeError, OverflowError, core.StudyError):
        print(
            "BLOCKED_INTEGRITY: Local history could not be inspected; preserve original requests."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

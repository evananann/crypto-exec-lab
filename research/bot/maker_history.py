"""Local maker attempt history and declared observation reuse; never replication counts."""

import argparse
from collections import defaultdict
from decimal import Decimal
import hashlib
from html import escape
from pathlib import Path
import re

from research.bot import core, maker_case as case, maker_intake as intake

MAX_ATTEMPTS = 200
MAX_CASES = 100
MAX_POINTS = 100_000
MAX_COMPARISONS = 5_000_000
require = case.require
LIMITATIONS = [
    "Only retained IDs in this configured local store are inspected. Deleted, omitted, external and older code-incompatible attempts remain unknown.",
    "Fingerprints identify declared content reuse, not authenticated market observations or independent evidence. Distinct fingerprints, clock IDs or timestamps never prove independence.",
    "Coordinate overlap requires the same declared instrument, units, clock ID, and horizon. Evidence labels do not establish physical identity. Physical clock origins, different grids without matching timestamps and overlapping label intervals are not resolved.",
    "Execution observation identity covers declared tape events, endpoint marks and coverage only. It excludes quote histories, scenario assumptions, sizing intents, hypothesis text and opportunity names. Quote histories are fingerprinted separately, ignoring quote IDs and arbitrary segment names. Numerical formatting is normalized. Prepared and unverifiable cases supply no observation fingerprints.",
    "Matching endpoint marks are declared values only, including marks that may be stale. Missing marks are not matching observed outcomes. No eligibility qualification, statistical correction, pooled result or automatic promotion is performed.",
]


def digest(value):
    return hashlib.sha256(core.encoded(value)).hexdigest()


def numeric(value):
    if value is None:
        return None
    d = Decimal(str(value))
    require(d.is_finite())
    if not d:
        return "0"
    text = format(d, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def fingerprints(bundle):
    """Called only after full case verification; no per-opportunity values exported."""
    e = bundle["economics"]
    context = dict(
        clock_id=bundle["clock_id"],
        **{
            k: e[k]
            for k in (
                "instrument",
                "quantity_unit",
                "quote_currency",
                "horizon_ms",
            )
        },
    )
    points, observations, intents = {}, [], []
    for row in e["opportunities"]:
        coordinate = (row["decision_time_ms"], row["side"])
        events = [
            dict(event, price=numeric(event["price"]), quantity_btc=numeric(event["quantity_btc"]))
            for event in row["events"]
        ]
        outcome = dict(
            events=events,
            endpoint_mid_usdt=numeric(row["endpoint_mid_usdt"]),
            endpoint_quote_age_ms=row["endpoint_quote_age_ms"],
            coverage_end_offset_ms=row["coverage_end_offset_ms"],
        )
        endpoint = (
            None if row["endpoint_mid_usdt"] is None else digest(numeric(row["endpoint_mid_usdt"]))
        )
        points[coordinate] = (digest(outcome), endpoint)
        observations.append([coordinate, outcome])
        intents.append(
            [
                coordinate,
                {
                    k: numeric(row[k])
                    for k in ("quoted_price_usdt", "requested_qty_btc", "displayed_depth_btc")
                },
            ]
        )
    streams = {}
    for role, s in bundle["quote_streams"].items():
        segments, quotes = {}, []
        for q in s["quotes"]:
            segment = segments.setdefault(q["segment_id"], len(segments))
            quotes.append(
                dict(
                    receive_time_ms=q["receive_time_ms"],
                    segment=segment,
                    sequence=q["sequence"],
                    bid_usdt=numeric(q["bid_usdt"]),
                    ask_usdt=numeric(q["ask_usdt"]),
                )
            )
        streams[role] = dict(
            identity={k: s[k] for k in ("venue", "instrument", "market", "clock_id")}, quotes=quotes
        )
    scenarios = []
    for s in e["scenarios"]:
        scenarios.append(
            {
                k: (
                    numeric(v)
                    if k
                    in (
                        "queue_ahead_fraction",
                        "cancellation_ahead_fraction",
                        "maker_fee_bps_charge",
                        "cancel_request_cost_bps",
                    )
                    else v
                )
                for k, v in s.items()
                if k != "id"
            }
        )
    scenarios.sort(key=core.encoded)
    return dict(
        observation_fingerprint=digest(dict(context=context, observations=observations)),
        quote_history_fingerprint=digest(streams),
        intent_fingerprint=digest(intents),
        scenario_family_fingerprint=digest(scenarios),
        minimum_incremental_bps=numeric(e["minimum_incremental_bps"]),
        max_endpoint_quote_age_ms=e["max_endpoint_quote_age_ms"],
        _context=context,
        _points=points,
    )


def folders(store, name):
    parent = store / name
    require(not parent.is_symlink() and (not parent.exists() or parent.is_dir()))
    return (
        {p.name: p for p in parent.iterdir() if re.fullmatch(r"[0-9a-f]{32}", p.name)}
        if parent.exists()
        else {}
    )


def receipt(folder):
    return hashlib.sha256(
        case.read(folder / "checksums.json", case.bridge.economic.LIMIT)
    ).hexdigest()


def groups(entries, key):
    buckets = defaultdict(list)
    for e in entries:
        if key in e:
            buckets[e[key]].append(e)
    results = []
    for fingerprint, members in sorted(buckets.items()):
        if len(members) < 2:
            continue
        results.append(
            dict(
                fingerprint=fingerprint,
                case_ids=[e["id"] for e in members],
                hypothesis_contexts=len({e["hypothesis_context_fingerprint"] for e in members}),
                scenario_families=len({e["scenario_family_fingerprint"] for e in members}),
                sizing_intent_sets=len({e["intent_fingerprint"] for e in members}),
                quote_histories=len({e["quote_history_fingerprint"] for e in members}),
                incremental_hurdles=len({e["minimum_incremental_bps"] for e in members}),
                endpoint_age_limits=len({e["max_endpoint_quote_age_ms"] for e in members}),
                evidence_classes=len({e["evidence_class"] for e in members}),
            )
        )
    return results


def overlap(series):
    require(sum(len(s["_points"]) for s in series) <= MAX_POINTS)
    pairs, work = [], 0
    for i, left in enumerate(series):
        for right in series[i + 1 :]:
            if left["_context"] != right["_context"]:
                continue
            a, b = left["_points"], right["_points"]
            if len(a) > len(b):
                a, b = b, a
            work += len(a)
            require(work <= MAX_COMPARISONS)
            shared = same = joint = marks = different = 0
            for point, value in a.items():
                if point not in b:
                    continue
                shared += 1
                other = b[point]
                same += value[0] == other[0]
                if value[1] is not None and other[1] is not None:
                    joint += 1
                    marks += value[1] == other[1]
                    different += value[1] != other[1]
            if shared:
                pairs.append(
                    dict(
                        case_ids=[left["id"], right["id"]],
                        shared_declared_coordinates=shared,
                        matching_execution_observation_points=same,
                        jointly_declared_endpoint_marks=joint,
                        matching_declared_endpoint_marks=marks,
                        differing_declared_endpoint_marks=different,
                    )
                )
    return pairs


def assess(store):
    store = Path(store)
    require(store.is_dir() and not store.is_symlink())
    cases, intakes = folders(store, "maker-cases"), folders(store, "maker-intakes")
    identifiers = sorted(set(cases) | set(intakes))
    require(len(identifiers) <= MAX_ATTEMPTS and len(cases) <= MAX_CASES)
    entries, series, receipts = [], [], []
    for identifier in identifiers:
        row = dict(
            id=identifier, case_state="ABSENT", intake_state="ABSENT", state="NEEDS_INSPECTION"
        )
        prepared = None
        completed = None
        if identifier in intakes:
            folder = intakes[identifier]
            try:
                require(folder.is_dir() and not folder.is_symlink())
                if not (folder / "checksums.json").exists():
                    row["intake_state"] = "INCOMPLETE_RETAINED"
                else:
                    prepared = intake.verify(folder)
                    row["intake_state"] = "VERIFIED_HEADER_REVIEW"
                    receipts.append((folder, receipt(folder)))
            except (core.StudyError, *case.bridge.causal.ERRORS):
                row["intake_state"] = "INTEGRITY_FAILED"
        if identifier in cases:
            folder = cases[identifier]
            try:
                require(folder.is_dir() and not folder.is_symlink())
                if not (folder / "checksums.json").exists():
                    row["case_state"] = "INCOMPLETE_RETAINED"
                else:
                    completed = case.verify(folder)
                    row["case_state"] = "VERIFIED_CASE"
                    receipts.append((folder, receipt(folder)))
                    if identifier in intakes:
                        require(prepared is not None)
                        for name in ("bundle.json", "request.json"):
                            require(
                                case.read(folder / name, case.bridge.economic.LIMIT)
                                == case.read(intakes[identifier] / name, case.bridge.economic.LIMIT)
                            )
                    bundle_bytes = case.read(folder / "bundle.json", case.bridge.economic.LIMIT)
                    require(
                        hashlib.sha256(bundle_bytes).hexdigest() == completed["evidence_sha256"]
                    )
                    bundle = core.strict_json(bundle_bytes)
                    f = fingerprints(bundle)
                    row.update(
                        state="VERIFIED_CASE",
                        bundle_sha256=completed["evidence_sha256"],
                        hypothesis_context_fingerprint=digest(completed["user_hypothesis_context"]),
                        evidence_class=completed["evidence_class"],
                        opportunities=completed["opportunities"],
                        disposition=completed["disposition"],
                        incremental_screen=completed["incremental_screen"],
                        absolute_screen=completed["absolute_marked_utility_screen"],
                        **{k: v for k, v in f.items() if not k.startswith("_")},
                    )
                    series.append(dict(id=identifier, **f))
            except (core.StudyError, *case.bridge.causal.ERRORS):
                if completed is not None and identifier in intakes:
                    row["case_state"] = "VERIFIED_CASE_INTAKE_LINK_FAILED"
                else:
                    row["case_state"] = "INTEGRITY_FAILED"
        elif prepared is not None:
            row["state"] = "PREPARED_ONLY_NO_OUTCOMES_INSPECTED"
        entries.append(row)
    pairs = overlap(series)
    require(all(receipt(folder) == old for folder, old in receipts))
    # Refuse an inventory that changed during this snapshot rather than silently
    # omitting a newly created or removed attempt.
    require(
        set(cases) == set(folders(store, "maker-cases"))
        and set(intakes) == set(folders(store, "maker-intakes"))
    )
    return dict(
        status="LOCAL_MAKER_HISTORY",
        retained_attempt_ids=len(entries),
        verified_cases=len(series),
        prepared_only=sum(e["state"] == "PREPARED_ONLY_NO_OUTCOMES_INSPECTED" for e in entries),
        needs_inspection=sum(e["state"] == "NEEDS_INSPECTION" for e in entries),
        attempts=entries,
        exact_bundle_reuse_groups=groups(entries, "bundle_sha256"),
        shared_observation_groups=groups(entries, "observation_fingerprint"),
        coordinate_overlap=pairs,
        observation_scope="DECLARED_EXECUTION_TAPE_ENDPOINT_AND_COVERAGE",
        methods={
            str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
            **intake.methods(),
        },
        limitations=LIMITATIONS,
        independent_replication_count=None,
        statistical_inference_performed=False,
        deployment_authorized=False,
        orders_submitted=0,
        new_observations_acquired=0,
    )


def render(result):
    text = "# Local maker research history\n\n"
    text += f"Retained attempt IDs: {result['retained_attempt_ids']}. Verified cases: {result['verified_cases']}. Prepared only: {result['prepared_only']}. Needs inspection: {result['needs_inspection']}.\n\n"
    text += "Case IDs and verified runs are not independent replications. No study is selected or promoted.\n\n"
    text += "| Attempt ID | Case | Intake | Audit state |\n|---|---|---|---|\n"
    for e in result["attempts"]:
        text += f"| {e['id']} | {e['case_state']} | {e['intake_state']} | {e['state']} |\n"
    text += "\n## Scope and limitations\n\n" + "".join(
        "- " + s + "\n" for s in result["limitations"]
    )
    text += "\n```json\n" + core.encoded(result).decode() + "```\n"
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Local maker research history</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--store", type=Path, required=True)
    args = cli.parse_args()
    try:
        print(core.encoded(assess(args.store)).decode(), end="")
        return 0
    except (core.StudyError, *case.bridge.causal.ERRORS):
        print(
            "BLOCKED_HISTORY: retained sources or inventory limits could not be verified; no truncated audit produced."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

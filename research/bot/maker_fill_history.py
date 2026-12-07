"""Read-only audit of retained fill cases and declared development/evaluation reuse."""

import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
from html import escape
from pathlib import Path
import re

from research.bot import core, maker_fill_case as case

require = case.require
MAX_ATTEMPTS = 200
MAX_CASES = 100
MAX_BYTES = 64_000_000
MAX_POINTS = 100_000
MAX_MATCHES = 5_000_000
PARENTS = ("fill-validation-inputs", "fill-validation-results")
LIMITS = [
    "Only retained attempts in this configured local store are inspected. Omitted, deleted, external and code-incompatible cases remain unknown. No chronology or complete search history is established.",
    "Matching declared content is a reuse warning, not authenticated physical order identity, proven leakage or independent evidence. Distinct fingerprints never prove independence.",
    "Normalized content ignores order/trade/request IDs, evidence labels, declared session names, numeric formatting and duplicate fill notifications. It retains the declared intent clock coordinate, side, contract metadata, terminal state/quantity and every unique fill payload with multiplicity. It excludes forecasts, split, intent price/quantity and receipt timing.",
    "Coordinate overlap requires the same declared session, local clock and normalized contract metadata. Changed session names with cropped or shifted clocks, differing origins, instruments or contract metadata remain unresolved. Whole-cohort identical content can be flagged across renamed sessions, but cannot authenticate identity.",
    "Development/evaluation roles are caller-declared assignments, not proof that labels trained a model, were previously unseen or appeared in that chronological order. Shared evaluation labels across challengers may be intentional.",
    "Prepared, incomplete, unverifiable and unreconciled cases contribute no observation fingerprints. No pooled inference, cross-study statistical correction, winner selection, model promotion or deployment is performed.",
]


def digest(value):
    return hashlib.sha256(core.encoded(value)).hexdigest()


def numeric(value):
    d = Decimal(value)
    require(d.is_finite())
    s = format(d, "f")
    return "0" if not d else s.rstrip("0").rstrip(".") if "." in s else s


def folders(store):
    result = []
    for name in PARENTS:
        parent = Path(store) / name
        require(not parent.is_symlink() and (not parent.exists() or parent.is_dir()))
        result.append(
            {p.name: p for p in parent.iterdir() if re.fullmatch(r"[0-9a-f]{32}", p.name)}
            if parent.exists()
            else {}
        )
    require(len(set(result[0]) | set(result[1])) <= MAX_ATTEMPTS and len(result[1]) <= MAX_CASES)
    return result


def snapshot(store):
    """Bound reads, reject changing used evidence, never follow source symlinks."""
    roots = folders(store)
    state, total = {}, 0
    for index, group in enumerate(roots):
        expected = (case.REVIEW_NAMES if index == 0 else case.RESULT_NAMES) | {"checksums.json"}
        for id, folder in group.items():
            if folder.is_symlink() or not folder.is_dir():
                state[(index, id)] = "INVALID_FOLDER"
                continue
            children = list(folder.iterdir())
            require(len(children) <= 16)
            entries = {}
            for p in children:
                if p.is_symlink() or not p.is_file():
                    entries[p.name] = "INVALID_MEMBER"
                elif p.name not in expected:
                    entries[p.name] = "UNEXPECTED_MEMBER"
                else:
                    size = p.stat().st_size
                    require(size <= 4_000_000)
                    total += size
                    require(total <= MAX_BYTES)
                    entries[p.name] = hashlib.sha256(case.read(p)).hexdigest()
            state[(index, id)] = entries
    return roots, state


def fingerprints(source, split):
    """Only fully verified, reconciled source content reaches this function."""
    numeric_meta = {"ctVal", "ctMult", "lotSz", "tickSz"}
    metadata = {
        k: numeric(v) if k in numeric_meta else v for k, v in source["instrument_metadata"].items()
    }
    context = digest(dict(session=source["session_id"], clock=source["clock"], metadata=metadata))
    by_id = defaultdict(list)
    for event in source["events"]:
        by_id[event["order_id"]].append(event)
    points, rows = {}, []
    for id in source["declared_order_ids"]:
        events = by_id[id]
        intent = next(e for e in events if e["kind"] == "intent")
        terminal = next(e for e in events if e["kind"] == "terminal")
        time, side = intent["local_ns"], intent["side"]
        require(time != split)
        role = "development" if time < split else "evaluation"
        # Lifecycle verification has already checked duplicate payload agreement.
        fills = {e["trade_id"]: e for e in events if e["kind"] == "fill"}
        payloads = sorted(
            [
                dict(
                    instId=e["instId"],
                    side=e["side"],
                    fillSz=numeric(e["fillSz"]),
                    fillPx=numeric(e["fillPx"]),
                    fee=numeric(e["fee"]),
                    feeCcy=e["feeCcy"],
                    liquidity=e["liquidity"],
                    venue_time_ms=e["venue_time_ms"],
                )
                for e in fills.values()
            ],
            key=core.encoded,
        )
        observation = dict(
            state=terminal["state"], accFillSz=numeric(terminal["accFillSz"]), fills=payloads
        )
        coordinate = (time, side)
        group = points.setdefault(coordinate, dict(role=role, observations=Counter()))
        group["observations"][digest(observation)] += 1
        rows.append(dict(time=time, side=side, observation=observation))
    return dict(
        _context=context,
        _points=points,
        normalized_content_fingerprint=digest(
            dict(metadata=metadata, rows=sorted(rows, key=core.encoded))
        ),
    )


def groups(entries, key):
    buckets = defaultdict(list)
    for row in entries:
        if key in row:
            buckets[row[key]].append(row["id"])
    return [dict(fingerprint=k, case_ids=ids) for k, ids in sorted(buckets.items()) if len(ids) > 1]


def overlaps(series):
    require(
        sum(sum(sum(p["observations"].values()) for p in s["_points"].values()) for s in series)
        <= MAX_POINTS
    )
    result, work = [], 0
    for i, a in enumerate(series):
        for b in series[i + 1 :]:
            if a["_context"] != b["_context"]:
                continue
            work += min(len(a["_points"]), len(b["_points"]))
            require(work <= MAX_MATCHES)
            common = a["_points"].keys() & b["_points"].keys()
            if not common:
                continue
            roles = Counter()
            matched, different = 0, 0
            for point in common:
                left, right = a["_points"][point], b["_points"][point]
                n = sum((left["observations"] & right["observations"]).values())
                matched += n
                different += left["observations"] != right["observations"]
                roles[left["role"] + "_vs_" + right["role"]] += n
            result.append(
                dict(
                    case_ids=[a["id"], b["id"]],
                    shared_declared_coordinates=len(common),
                    matching_declared_outcome_records=matched,
                    differing_outcome_multiset_coordinates=different,
                    matching_records_by_declared_role=dict(sorted(roles.items())),
                    cross_role_matching_records=roles["development_vs_evaluation"]
                    + roles["evaluation_vs_development"],
                )
            )
    return result


def assess(store):
    store = Path(store)
    require(store.is_dir() and not store.is_symlink())
    bindings = dict(
        case.methods(), **{str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))}
    )
    (intakes, results), before = snapshot(store)
    entries, series = [], []
    for id in sorted(set(intakes) | set(results)):
        row = dict(id=id, review_state="ABSENT", result_state="ABSENT", state="NEEDS_INSPECTION")
        prepared = None
        if id in intakes:
            try:
                prepared = case.verify_review(intakes[id])
                row["review_state"] = "VERIFIED_HEADER_REVIEW"
                row["state"] = "PREPARED_ONLY"
            except case.ERRORS:
                row["review_state"] = "INCOMPLETE_OR_UNVERIFIABLE"
        if id in results:
            try:
                require(prepared is not None)
                r = case.verify(intakes[id], results[id])
                row.update(
                    result_state="VERIFIED_RESULT",
                    state="VERIFIED_RESULT",
                    disposition=r["status"],
                    scored_evaluation_orders=r["benchmark"]["scored_evaluation_orders"],
                    development_prior_fitted=r["benchmark"]["development_prior"] is not None,
                )
                if r["benchmark"]["source_lifecycle_status"] == "LIFECYCLE_RECONCILED":
                    data = case.read(intakes[id] / "lifecycle.json")
                    plan = case.read(intakes[id] / "split.json", 16384)
                    require(
                        hashlib.sha256(data).hexdigest() == r["input_sha256"]["lifecycle"]
                        and hashlib.sha256(plan).hexdigest() == r["input_sha256"]["split"]
                    )
                    f = fingerprints(
                        core.strict_json(data), core.strict_json(plan)["split_local_ns"]
                    )
                    row.update(
                        lifecycle_sha256=r["input_sha256"]["lifecycle"],
                        normalized_content_fingerprint=f["normalized_content_fingerprint"],
                    )
                    series.append(dict(id=id, **f))
                else:
                    row["state"] = "VERIFIED_UNRECONCILED_NO_FINGERPRINTS"
            except case.ERRORS:
                row.update(result_state="INCOMPLETE_OR_UNVERIFIABLE", state="NEEDS_INSPECTION")
        entries.append(row)
    pairs = overlaps(series)
    _, after = snapshot(store)
    require(
        before == after
        and bindings
        == dict(
            case.methods(), **{str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))}
        )
    )
    return dict(
        status="LOCAL_FILL_HISTORY_AUDIT",
        attempts=entries,
        retained_attempts=len(entries),
        verified_results=sum(r["result_state"] == "VERIFIED_RESULT" for r in entries),
        prepared_only=sum(r["state"] == "PREPARED_ONLY" for r in entries),
        needs_inspection=sum(r["state"] == "NEEDS_INSPECTION" for r in entries),
        fingerprinted_cases=len(series),
        exact_lifecycle_groups=groups(entries, "lifecycle_sha256"),
        normalized_content_groups=groups(entries, "normalized_content_fingerprint"),
        overlap_pairs=pairs,
        cross_role_pair_count=sum(p["cross_role_matching_records"] > 0 for p in pairs),
        independent_replication_count=None,
        pooled_inference_performed=False,
        cross_study_selection_corrected=False,
        formal_conclusion_authorized=False,
        candidate_selected=False,
        deployment_authorized=False,
        orders_submitted=0,
        new_observations_acquired=0,
        methods=bindings,
        limitations=LIMITS,
    )


def render(r):
    text = "# Fill-validation history and declared role overlap\n\n"
    text += f"Retained attempts: {r['retained_attempts']}; verified results: {r['verified_results']}; prepared only: {r['prepared_only']}; inspection needed: {r['needs_inspection']}.\n\n"
    text += f"Repeated normalized-content groups: {len(r['normalized_content_groups'])}; cross-role pairs: {r['cross_role_pair_count']}. Independent replication: unknown.\n\n"
    text += (
        "\n".join("- " + s for s in r["limitations"])
        + "\n\n```json\n"
        + core.encoded(r).decode()
        + "```\n"
    )
    return (
        text,
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Fill-validation history</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--store", type=Path, required=True)
    a = p.parse_args()
    try:
        print(core.encoded(assess(a.store)).decode(), end="")
        return 0
    except case.ERRORS:
        print(
            "BLOCKED_FILL_HISTORY: retained files, code or audit budgets did not verify; preserve the store."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

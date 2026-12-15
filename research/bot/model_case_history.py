"""Read-only reuse warnings across private staged model cases; no independence claims."""

import argparse
import csv
from decimal import Decimal
from fractions import Fraction
import io
from pathlib import Path

from research.bot import core, model_case as case, brief

MAX_CASES = 20
LIMITS = [
    "Read-only snapshot of one selected private model-cases directory, bounded at 20 entries. Deleted, other-store, external or unpublished attempts remain outside coverage. No global selection-history or independence certificate is produced.",
    "Unfinished attempts remain visible without opening their training, feature or measurement bodies. Completed attempts must pass the full case verifier before any fingerprint is admitted; invalid completed cases supply no partial fingerprint.",
    "Verification recomputes the existing model derivation and result arithmetic. It does not train a new candidate, change a case, rescore new measurements, resume a producer or contact an exchange.",
    "Measurement fingerprints exclude case/opportunity names, model identity, forecasts and decision eligibility. Numeric formatting is normalized without rounding; missing rows remain missing. A renamed case or new model cannot by itself create new measurements.",
    "Matches and overlaps concern declared instrument, clock type, horizon, evidence kind and timestamp coordinates only. Relative clocks can reset; identical quotes on flat markets can occur independently. A match is a reuse warning, not authenticated source identity or physical-time alignment.",
    "Exact groups retain missing-row layouts too; an all-missing match is not observed-data reuse. Overlap counts separately retain jointly available, matching, differing and availability-disagreeing points. Different fingerprints or coordinates do not establish independent data.",
    "Training-label fingerprints ignore feature values and model settings but retain declared observation/target endpoints and exact labels. They do not identify evaluation quotes as training targets or prove absence of training/evaluation contamination beyond the parent engine's declared-time gates.",
    "The audit exports case IDs and fingerprints, not raw targets, prices, forecasts, hypothesis text or source paths. Keep exports private; hashes are not anonymization guarantees. Verification needs the selected case store and blocks if it changed after the snapshot.",
    "No cases are ranked or promoted and no cross-study multiplicity correction is performed. Independent replications and effective sample size remain unknown; untouched evaluation, execution validation and qualified collection remain required.",
]


def require(ok):
    if not ok:
        raise core.StudyError(
            "BLOCKED_MODEL_HISTORY",
            "The bounded private case store or retained history snapshot did not verify. Preserve all attempts.",
        )


def digest(value):
    return case.digest(value)


def numeric(value):
    if value == "":
        return None
    require(type(value) is str and len(value) <= 128)
    parsed = Decimal(value)
    require(parsed.is_finite() and abs(parsed.as_tuple().exponent) <= 128)
    number = Fraction(parsed)
    return [str(number.numerator), str(number.denominator)]


def parse(raw):
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))


def material(folder, summary):
    """Only called after the complete original case has verified."""
    context = {
        k: summary["declared_trial_request"][k] for k in ("instrument", "clock", "evidence_kind")
    }
    context["horizon_ms"] = case.models.RECIPE["horizon_ms"]
    rows = parse(case.body(folder / "result/labels.csv"))
    points = {}
    canonical = []
    for row in rows:
        stamp = int(row["decision_time_ms"])
        require(stamp not in points)
        available = row["label_status"] == "AVAILABLE"
        token = [row["label_status"], *[numeric(row[k]) for k in case.models.trial.LABELS[4:]]]
        key = digest(token)
        points[stamp] = (available, key)
        canonical.append([stamp, token])
    training = parse(case.body(folder / "training.csv"))
    train = [
        [int(r["observation_time_ms"]), int(r["target_end_ms"]), numeric(r["target_bps"])]
        for r in training
    ]
    decisions = parse(case.body(folder / "origin/journal/decisions.csv"))
    predictions = [
        [
            int(r["decision_time_ms"]),
            r["decision_status"],
            numeric(r["baseline_prediction_bps"]),
            numeric(r["candidate_prediction_bps"]),
        ]
        for r in decisions
    ]
    return dict(
        context=context,
        points=points,
        measurement_fingerprint=digest(dict(context=context, rows=canonical)),
        training_label_fingerprint=digest(dict(context=context, rows=train)),
        prediction_fingerprint=digest(dict(context=context, rows=predictions)),
        available_measurement_points=sum(v[0] for v in points.values()),
    )


def summarize(entries, materials):
    exact = []
    for key in ("measurement_fingerprint", "training_label_fingerprint"):
        groups = {}
        for identifier, m in materials.items():
            groups.setdefault(m[key], []).append(identifier)
        for fingerprint, ids in groups.items():
            if len(ids) > 1:
                exact.append(
                    dict(
                        kind=key,
                        fingerprint=fingerprint,
                        case_ids=ids,
                        distinct_model_ids=len(
                            {e["model_id"] for e in entries if e["case_id"] in ids}
                        ),
                        distinct_prediction_fingerprints=len(
                            {materials[i]["prediction_fingerprint"] for i in ids}
                        ),
                        available_measurement_points=[
                            materials[i]["available_measurement_points"] for i in ids
                        ],
                    )
                )
    pairs = []
    ids = list(materials)
    for i, left in enumerate(ids):
        a = materials[left]
        for right in ids[i + 1 :]:
            b = materials[right]
            if (
                a["context"] != b["context"]
                or a["measurement_fingerprint"] == b["measurement_fingerprint"]
            ):
                continue
            shared = sorted(set(a["points"]) & set(b["points"]))
            if not shared:
                continue
            values = [(a["points"][t], b["points"][t]) for t in shared]
            joint = sum(x[0] and y[0] for x, y in values)
            matching = sum(x[0] and y[0] and x[1] == y[1] for x, y in values)
            pairs.append(
                dict(
                    case_ids=[left, right],
                    scope="DECLARED_COORDINATE_OVERLAP_ONLY",
                    shared_calendar_points=len(shared),
                    jointly_available_points=joint,
                    matching_available_measurements=matching,
                    differing_available_measurements=joint - matching,
                    availability_disagreements=sum(x[0] != y[0] for x, y in values),
                )
            )
    incomplete = any(e["state"] != "VERIFIED_COMPLETED" for e in entries)
    status = (
        "NO_CASES"
        if not entries
        else "PARTIAL_HISTORY"
        if incomplete
        else "REUSE_WARNINGS"
        if exact or pairs
        else "NO_MATCH_DETECTED_WITHIN_SELECTED_STORE"
    )
    return dict(
        kind="PRIVATE_MODEL_CASE_HISTORY_V1",
        status=status,
        cases=entries,
        verified_completed_cases=len(materials),
        exact_reuse_groups=exact,
        declared_coordinate_overlaps=pairs,
        all_selected_cases_verified=not incomplete and bool(entries),
        global_selection_history_complete=False,
        independent_replications=None,
        effective_sample_size=None,
        untouched_evaluation_established=False,
        new_observations=0,
        account_actions_performed=0,
        research_advancement_authorized=False,
        deployment_authorized=False,
        limitations=list(LIMITS),
    )


def inspect(root):
    root = case.private(root)
    listing = case.inventory(root)
    if len(listing["cases"]) > MAX_CASES:
        raise core.StudyError(
            "MODEL_HISTORY_LIMIT",
            "History supports at most 20 retained case entries per selected directory; preserve existing stores rather than deleting attempts.",
        )
    entries = []
    materials = {}
    snapshots = {}
    names = {}
    for item in listing["cases"]:
        identifier = item["case_id"]
        folder = case.case_path(root, identifier)
        names[identifier] = {p.name for p in folder.iterdir()}
        if "completed.json" not in names[identifier]:
            entries.append(
                dict(case_id=identifier, state="UNFINISHED_OR_INCOMPLETE", fingerprinted=False)
            )
            continue
        try:
            before = case.snapshot(folder)
            summary = case.verify(folder)
            require(summary["state"] in ("COMPLETED_DESCRIPTIVE", "COMPLETED_WITH_UNKNOWNS"))
            m = material(folder, summary)
            require(before == case.snapshot(folder))
            snapshots[identifier] = before
            materials[identifier] = m
            entries.append(
                dict(
                    case_id=identifier,
                    state="VERIFIED_COMPLETED",
                    case_state=summary["state"],
                    finding=summary["finding"],
                    model_id=summary["model_id"],
                    completion_stage_id=summary["completion_stage_id"],
                    measurement_fingerprint=m["measurement_fingerprint"],
                    training_label_fingerprint=m["training_label_fingerprint"],
                    prediction_fingerprint=m["prediction_fingerprint"],
                    measurement_points=len(m["points"]),
                    available_measurement_points=m["available_measurement_points"],
                    complete_measurement_coverage=summary["analysis"][
                        "complete_measurement_coverage"
                    ],
                    inventory_sha256=digest(before),
                    fingerprinted=True,
                )
            )
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            ArithmeticError,
            RecursionError,
            UnicodeError,
        ):
            snapshots.pop(identifier, None)
            materials.pop(identifier, None)
            entries.append(
                dict(
                    case_id=identifier, state="UNVERIFIABLE_COMPLETED_ATTEMPT", fingerprinted=False
                )
            )
    require(case.inventory(root) == listing)
    for identifier, top in names.items():
        require({p.name for p in case.case_path(root, identifier).iterdir()} == top)
    for identifier, snapshot in snapshots.items():
        require(case.snapshot(case.case_path(root, identifier)) == snapshot)
    r = summarize(entries, materials)
    r["methods"] = {
        **case.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
    }
    return r


def render(r):
    text = (
        "# Private model-case history\n\n**"
        + r["status"]
        + " · independent replications unknown · DO_NOT_DEPLOY**\n\n"
    )
    text += "| Case ID | State | Measurements fingerprinted |\n|---|---|---|\n" + "".join(
        "| " + e["case_id"] + " | " + e["state"] + " | " + str(e["fingerprinted"]) + " |\n"
        for e in r["cases"]
    )
    text += "\n## Exact declared-input matches\n\n"
    text += (
        "\n".join(
            "- "
            + g["kind"]
            + ": "
            + ", ".join(g["case_ids"])
            + "; distinct model IDs: "
            + str(g["distinct_model_ids"])
            + "; distinct forecast fingerprints: "
            + str(g["distinct_prediction_fingerprints"])
            + "; available measurement points by case: "
            + str(g["available_measurement_points"])
            for g in r["exact_reuse_groups"]
        )
        or "No exact match detected within the fingerprinted subset.\n"
    )
    text += "\n\n## Declared-coordinate overlaps\n\n"
    text += (
        "\n".join(
            "- "
            + ", ".join(p["case_ids"])
            + ": shared="
            + str(p["shared_calendar_points"])
            + ", jointly available="
            + str(p["jointly_available_points"])
            + ", matching="
            + str(p["matching_available_measurements"])
            + ", differing="
            + str(p["differing_available_measurements"])
            + ", availability disagreement="
            + str(p["availability_disagreements"])
            for p in r["declared_coordinate_overlaps"]
        )
        or "No additional declared-coordinate overlap detected.\n"
    )
    text += "\n\n" + "\n".join("- " + v for v in LIMITS) + "\n"
    return text, brief.html_document(text)


def write(root, out):
    out = case.private(out)
    root = case.private(root)
    require(not out.resolve().is_relative_to(root.resolve()) and not out.exists())
    r = inspect(root)
    out.mkdir(parents=True, mode=0o700)
    core.save(out / "audit.json", r)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(root, out):
    out = case.private(out)
    require(
        out.is_dir()
        and {p.name for p in out.iterdir()}
        == {"audit.json", "README.md", "report.html", "checksums.json"}
    )
    raw = {p.name: case.body(p) for p in out.iterdir()}
    require(
        core.strict_json(raw["checksums.json"])
        == {n: case.models.trial.digest(v) for n, v in raw.items() if n != "checksums.json"}
    )
    r = inspect(root)
    require(core.strict_json(raw["audit.json"]) == r)
    md, page = render(r)
    require(raw["README.md"].decode() == md and raw["report.html"].decode() == page)
    return r


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("audit", "verify"))
    p.add_argument("--cases", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args(argv)
    try:
        (write if a.mode == "audit" else verify)(a.cases, a.out)
        print(
            "VERIFIED_PRIVATE_HISTORY_SNAPSHOT; independence unknown; no case changed or advanced."
        )
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        RecursionError,
        UnicodeError,
    ):
        print(
            "BLOCKED_MODEL_HISTORY: preserve private stores and verify the selected bounded snapshot."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

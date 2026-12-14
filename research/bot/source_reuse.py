"""Read-only source/target reuse index for a bounded subset of the research library."""

import argparse
from html import escape
from pathlib import Path

from research.bot import core, research_library as library, retained_model_ablation as models
from research.bot import mae_scaling, matured_calibration

PUBLICATION = core.ROOT / "reports/source_reuse_20261214"
MAPPED = (
    "forecast_value",
    "magnitude_scaling",
    "matured_calibration",
    "development_models",
    "training_constants",
    "development_loss_metrics",
)
UNMAPPED = {
    "latency_economics": "Different quoted-cost evidence; no evaluation-target archive adapter in this index.",
    "readiness_gates": "Dated operational/account receipts; no evaluation-target archive adapter in this index.",
}
TRAIN = {"TRAINING", "DERIVED_TRAINING_DEPENDENCY"}
LIMITS = [
    "Bounded index of six forecast-related answer scopes in the eight-question library. The cost and readiness scopes remain explicitly unmapped, not declared independent, source-free or unverifiable.",
    "Dataset identity binds the original archive hash, declared instrument/clock/horizon/calendar and exact normalized target fingerprint. Forecast values, derived report names and opportunity IDs do not create new target datasets. Archive identity remains a byte-level provenance claim, not authenticated exchange truth or UTC accuracy.",
    "All indexed source calendars contain 130 overlapping five-second targets on one-second grids. Unique archive count and unique target-row count are not independent replications, effective sample size, full market days or a basis for statistical inference.",
    "The index covers original evaluation-target inputs and their later reuse only. Original base-model training tapes, all other repository studies, private stores, unpublished attempts, external research and differently packaged source aliases are not comprehensively indexed.",
    "December 2 original evaluation labels are explicitly reused as training inputs in the later declared development recipe. This role transition is disclosed provenance, not an assertion of misconduct or a fresh holdout. The December 3–4 development evaluation labels were already inspected too.",
    "Matching normalized target fingerprints under different archive hashes are flagged as unresolved source aliases, not merged or declared independent. Different fingerprints or archives do not prove independence, nonoverlap in physical time or complete selection history.",
    "Derived verification rechecks the library, relevant parent studies, member bindings and target arithmetic. The separate original-archive replay is needed to prove raw-line selection and membership; this index does not reopen raw archives or authenticate creation times.",
    "Repeated answer/report exports add no market observations. This is not a complete cross-study multiplicity registry, independence certificate, new experiment or promotion gate. All original findings, DO_NOT_DEPLOY, execution requirements and host/evaluation blockers remain unchanged.",
]


def require(ok):
    if not ok:
        raise ValueError("Source reuse index did not verify")


def digest(value):
    return library.legacy.hashlib.sha256(core.encoded(value)).hexdigest()


def target_fingerprint(rows):
    """No forecasts or row IDs; preserve exact values and declared coordinates."""
    require(len(rows) == 130)
    values = []
    previous = -1
    for row in rows:
        stamp = int(row["decision_time_ms"])
        require(str(stamp) == row["decision_time_ms"] and stamp > previous)
        value = models.number(row["target_bps"])
        values.append([stamp, str(value.numerator), str(value.denominator)])
        previous = stamp
    return digest(values)


def identity(dataset):
    return digest(
        {
            k: dataset[k]
            for k in (
                "archive_sha256",
                "instrument",
                "clock",
                "horizon_ms",
                "calendar",
                "target_fingerprint",
            )
        }
    )


def role(question, day):
    require(question in MAPPED and day in models.DAYS)
    if question == "magnitude_scaling":
        return "DIAGNOSTIC_INPUT"
    if question == "matured_calibration":
        return "ADAPTIVE_EVALUATION"
    if question == "forecast_value":
        return "EVALUATION"
    if question == "development_loss_metrics":
        return "DERIVED_TRAINING_DEPENDENCY" if day == models.DAYS[0] else "DERIVED_EVALUATION"
    return "TRAINING" if day == models.DAYS[0] else "EVALUATION"


def source_records():
    require(set(MAPPED).isdisjoint(UNMAPPED) and set(MAPPED) | set(UNMAPPED) == set(library.IDS))
    book = library.verify(library.PUBLICATION)
    inputs = models.source_inputs()
    scaling = mae_scaling.verify(mae_scaling.PUBLICATION)
    calibration = matured_calibration.verify(matured_calibration.PUBLICATION)
    receipts = {}
    for a in book["answers"]:
        receipts.update(a["source_receipts"])
    datasets = []
    for i, (day, context) in enumerate(models.features.contexts().items()):
        root = models.execution.maker_shadow.publication(day)
        archive = core.strict_json((root / "archive.json").read_bytes())
        members = core.strict_json((root / "archive-members.json").read_bytes())
        original_data = mae_scaling.parent.PUBLICATION / (day + ".csv")
        metadata = mae_scaling.parent.PUBLICATION / (day + ".json")
        raw = models.execution.forecast_execution.read(original_data, 8000000)
        original = models.rows(raw)
        meta = core.strict_json(metadata.read_bytes())
        require(
            meta["instrument"] == "BTC-USDT-SWAP"
            and meta["clock"] == "recorded_writer_time_ms"
            and meta["horizon_ms"] == 5000
            and meta["calendar"] == context["calendar"]
        )
        require(archive["sha256"] == context["archive_sha256"])
        require(
            core.sha(original_data)
            == members["source/study--evaluation--evaluation--predictions.csv"]
            and core.sha(metadata) == members["source/study--evaluation--evaluation--metadata.json"]
        )
        targets = models.rows(inputs[day + "-targets.csv"])
        require(
            len(original) == len(targets) == 130 and all(r["eligible"] == "1" for r in original)
        )
        fingerprint = target_fingerprint(targets)
        require(fingerprint == target_fingerprint(original))
        for r in (scaling, calibration):
            s = r["sessions"][i]
            require(
                s["day"] == day
                and s["archive_sha256"] == archive["sha256"]
                and s["source_sha256"]["data"] == core.sha(original_data)
            )
        dataset = dict(
            day=day,
            archive_sha256=archive["sha256"],
            archive_bytes=archive["bytes"],
            release_tag=archive["release_tag"],
            instrument=meta["instrument"],
            clock=meta["clock"],
            horizon_ms=meta["horizon_ms"],
            calendar=meta["calendar"],
            target_rows=130,
            target_fingerprint=fingerprint,
            original_predictions_member_sha256=core.sha(original_data),
            original_metadata_member_sha256=core.sha(metadata),
        )
        dataset["dataset_id"] = identity(dataset)
        datasets.append(dataset)
        for p in (root / "archive.json", root / "archive-members.json", original_data, metadata):
            receipts[str(p.relative_to(core.ROOT))] = core.sha(p)
    uses = [
        dict(question_id=q, dataset_id=d["dataset_id"], role=role(q, d["day"]))
        for q in MAPPED
        for d in datasets
    ]
    require(
        models.RECIPE["train_dates"] == [models.DAYS[0]]
        and models.RECIPE["evaluation_dates"] == list(models.DAYS[1:])
    )
    for module in (library, models, mae_scaling, matured_calibration, library.constants):
        receipts[str(Path(module.__file__).relative_to(core.ROOT))] = core.sha(
            Path(module.__file__)
        )
        receipts[str((module.PUBLICATION / "checksums.json").relative_to(core.ROOT))] = core.sha(
            module.PUBLICATION / "checksums.json"
        )
    return datasets, uses, receipts


def analyze(datasets, uses):
    require(len(datasets) == 3 and len(uses) == 18)
    lookup = {d["dataset_id"]: d for d in datasets}
    require(
        len(lookup) == 3
        and all(
            d["dataset_id"] == identity(d)
            and type(d["target_rows"]) is int
            and d["target_rows"] == 130
            for d in datasets
        )
    )
    expected = {(q, d["dataset_id"], role(q, d["day"])) for q in MAPPED for d in datasets}
    require(
        len({(u["question_id"], u["dataset_id"], u["role"]) for u in uses}) == 18
        and {(u["question_id"], u["dataset_id"], u["role"]) for u in uses} == expected
    )
    groups = {q: {u["dataset_id"] for u in uses if u["question_id"] == q} for q in MAPPED}
    pairs = []
    for i, q in enumerate(MAPPED):
        for other in MAPPED[i + 1 :]:
            shared = sorted(groups[q] & groups[other])
            pairs.append(
                dict(
                    question_ids=[q, other],
                    shared_dataset_ids=shared,
                    shared_target_input_rows=sum(lookup[k]["target_rows"] for k in shared),
                    independence_established=False,
                )
            )
    transitions = []
    for d in datasets:
        qs = [
            u["question_id"]
            for u in uses
            if u["dataset_id"] == d["dataset_id"] and u["role"] in TRAIN
        ]
        if qs:
            transitions.append(
                dict(
                    dataset_id=d["dataset_id"],
                    original_role="EVALUATION",
                    original_question="forecast_value",
                    training_dependency_questions=qs,
                    unique_target_rows=d["target_rows"],
                    interpretation="Disclosed reuse in declared retrospective development; no fresh holdout claimed",
                )
            )
    aliases = []
    for i, d in enumerate(datasets):
        for other in datasets[i + 1 :]:
            if (
                d["archive_sha256"] != other["archive_sha256"]
                and d["target_fingerprint"] == other["target_fingerprint"]
            ):
                aliases.append(
                    dict(
                        dataset_ids=[d["dataset_id"], other["dataset_id"]],
                        status="UNRESOLVED_MATCHING_TARGET_FINGERPRINT_ACROSS_ARCHIVES",
                    )
                )
    return dict(
        kind="BOUNDED_RESEARCH_SOURCE_REUSE_V1",
        catalog_answer_scopes=len(library.IDS),
        mapped_answer_scopes=list(MAPPED),
        unmapped_answer_scopes=dict(UNMAPPED),
        source_index_coverage="PARTIAL_CATALOG_SOURCE_INDEX",
        datasets=datasets,
        uses=uses,
        shared_target_input_pairs=pairs,
        original_evaluation_to_training_dependencies=transitions,
        unresolved_source_aliases=aliases,
        unique_indexed_archives=len({d["archive_sha256"] for d in datasets}),
        unique_indexed_target_datasets=len(datasets),
        unique_indexed_target_rows=sum(d["target_rows"] for d in datasets),
        answer_dataset_links=len(uses),
        referenced_target_rows_with_repetition=sum(
            lookup[u["dataset_id"]]["target_rows"] for u in uses
        ),
        unique_original_evaluation_rows_reused_as_training=sum(
            t["unique_target_rows"] for t in transitions
        ),
        independent_replications=None,
        effective_sample_size=None,
        global_selection_history_complete=False,
        fresh_holdout_established=False,
        new_observations=0,
        account_actions_performed=0,
        statistical_inference_performed=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        decision="DO_NOT_DEPLOY",
        limitations=list(LIMITS),
    )


def build():
    datasets, uses, receipts = source_records()
    r = analyze(datasets, uses)
    r["input_receipts"] = receipts
    r["methods"] = {str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))}
    require(all(core.sha(core.ROOT / name) == value for name, value in receipts.items()))
    return r


def render(r):
    headers = ["Answer scope", *[d["day"] for d in r["datasets"]]]
    by_use = {(u["question_id"], u["dataset_id"]): u["role"] for u in r["uses"]}
    rows = [[q, *[by_use[(q, d["dataset_id"])] for d in r["datasets"]]] for q in MAPPED]
    intro = f"{r['catalog_answer_scopes']} answer scopes; {len(MAPPED)} mapped to {r['unique_indexed_archives']} archive identities and {r['unique_indexed_target_rows']} unique indexed target rows. Repeated references total {r['referenced_target_rows_with_repetition']} rows. These are provenance counts, not independent observations or effective sample size."
    md = (
        "# Where the research answers reuse evidence\n\n**Partial source index · independent replications unknown · DO_NOT_DEPLOY**\n\n"
        + intro
        + "\n\n"
    )
    md += (
        "| "
        + " | ".join(headers)
        + " |\n|"
        + "---|" * len(headers)
        + "\n"
        + "".join("| " + " | ".join(row) + " |\n" for row in rows)
    )
    md += (
        "\nDecember 2's 130 original evaluation labels become training dependencies in the later declared development work. December 3–4 remain already-inspected evaluation inputs. New question/report counts add no fresh data.\n\n## Explicitly unmapped scopes\n\n"
        + "\n".join("- `" + q + "`: " + why for q, why in UNMAPPED.items())
        + "\n\n"
        + "\n".join("- " + v for v in LIMITS)
        + "\n"
    )
    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Research source reuse</title><style>'
        + models.models.trial.STYLE
        + "</style><h1>Where the research answers reuse evidence</h1><p><strong>Partial source index · independent replications unknown · DO_NOT_DEPLOY</strong></p><p>"
        + escape(intro)
        + '</p><div class="scroll" tabindex="0"><table><thead><tr>'
        + "".join("<th>" + escape(v) + "</th>" for v in headers)
        + "</tr></thead><tbody>"
        + "".join(
            "<tr>" + "".join("<td>" + escape(v) + "</td>" for v in row) + "</tr>" for row in rows
        )
        + "</tbody></table></div><p>December 2’s 130 original evaluation labels become training dependencies in later declared development. December 3–4 remain already-inspected evaluation inputs. More questions and reports add no fresh data.</p><h2>Explicitly unmapped scopes</h2><ul>"
        + "".join("<li>" + escape(q) + ": " + escape(why) + "</li>" for q, why in UNMAPPED.items())
        + "</ul><ul>"
        + "".join("<li>" + escape(v) + "</li>" for v in LIMITS)
        + "</ul></html>"
    )
    return md, page


def write(out):
    r = build()
    out = Path(out)
    require(not out.exists())
    out.mkdir(parents=True, mode=0o700)
    core.save(out / "result.json", r)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return verify(out)


def verify(out):
    out = Path(out)
    require(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()}
        == {"result.json", "README.md", "report.html", "checksums.json"}
    )
    raw = {p.name: models.execution.forecast_execution.read(p, 8000000) for p in out.iterdir()}
    require(
        core.strict_json(raw["checksums.json"])
        == {
            name: library.legacy.hashlib.sha256(value).hexdigest()
            for name, value in raw.items()
            if name != "checksums.json"
        }
    )
    r = build()
    require(core.strict_json(raw["result.json"]) == r)
    md, page = render(r)
    require(raw["README.md"].decode() == md and raw["report.html"].decode() == page)
    return r


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("write", "verify"))
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    try:
        (write if a.mode == "write" else verify)(a.out)
        print(
            "VERIFIED_PARTIAL_SOURCE_INDEX; independent replications unknown; no advancement authorized."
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
            "BLOCKED_SOURCE_REUSE_INDEX: retained source identities and role adapters must verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

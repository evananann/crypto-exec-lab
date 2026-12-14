"""Versioned scoped access to original and later development research answers."""

import argparse
from copy import deepcopy
from pathlib import Path

from research.bot import core, research_answers as legacy
from research.bot import retained_model_ablation as models, constant_controls as constants

PUBLICATION = core.ROOT / "reports/research_library_20261214"
EXTRA = (
    dict(
        id="development_models",
        question="Did the source-derived development models beat local-only and zero forecasts?",
        scope="Separate retrospective development recipe: December 2 training, all December 3–4 130-second calendars; these dates were already inspected.",
        examples=[
            "How did the source-derived development models compare?",
            "Did the development models beat zero?",
        ],
    ),
    dict(
        id="training_constants",
        question="Did the development models beat training-only mean and median forecasts?",
        scope="Supplement introduced after the development result was inspected; December 2 constants, all December 3–4 evaluation opportunities. No new holdout.",
        examples=[
            "Are the development gains just a constant forecast?",
            "Did the models beat training-only constants?",
        ],
    ),
    dict(
        id="development_loss_metrics",
        question="Do MAE and MSE agree about the development models?",
        scope="Secondary-loss diagnostic of the same inspected December 3–4 development windows. The primary MAE metric and parent failure remain unchanged.",
        examples=["Do the development loss metrics agree?", "Did MSE reverse the MAE conclusion?"],
    ),
)
QUESTIONS = (*deepcopy(legacy.QUESTIONS), *EXTRA)
IDS = tuple(q["id"] for q in QUESTIONS)
AMBIGUOUS = {
    **deepcopy(legacy.AMBIGUOUS),
    **{
        legacy.normalize(t): ["forecast_value", "development_models"]
        for t in legacy.QUESTIONS[0]["examples"]
    },
    "did the model improve": ["forecast_value", "development_models", "training_constants"],
    "did the models improve": ["forecast_value", "development_models", "training_constants"],
}
LIMITS = [
    *legacy.GLOBAL_LIMITS,
    "Original closed-campaign findings and later source-derived development findings have distinct recipes and model identities. A generic forecast-value question requires explicit scope; no newer result silently replaces an older result.",
    "Later development and control questions reuse already-inspected dates. Their chronological split, constant-control gains and secondary MSE comparisons are not a fresh holdout, original campaign success or trading profitability.",
    "This versioned library verifies and explains retained calculations only. It does not interpret arbitrary hypotheses, fit a new candidate, enroll a campaign, refresh account/host status or authorize deployment.",
]


def require(ok):
    if not ok:
        raise ValueError("Scoped research library did not verify")


def methods():
    return {
        **legacy.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
    }


def catalog():
    return dict(
        status="SUPPORTED_RETAINED_QUESTIONS",
        library_version=1,
        questions=deepcopy(list(QUESTIONS)),
        routing_policy=legacy.GLOBAL_LIMITS[-1],
        scope_policy=LIMITS[-3],
        live_status_checked=False,
        new_study_created=False,
        methods=methods(),
    )


def resolve(payload):
    if type(payload) is not dict or set(payload) not in ({"question"}, {"question_id"}):
        raise core.StudyError(
            "INVALID_REQUEST", "Supply one bounded question or exact question ID."
        )
    value = next(iter(payload.values()))
    if type(value) is not str or not 1 <= len(value.strip()) <= 1000 or len(value) > 1000:
        raise core.StudyError(
            "INVALID_REQUEST", "Use a nonempty question or ID within 1000 characters."
        )
    if "question_id" in payload:
        if value not in IDS:
            raise core.StudyError("INVALID_REQUEST", "Choose an exact supported question ID.")
        return dict(status="RESOLVED_RETAINED_QUESTION", question_id=value)
    text = legacy.normalize(value)
    if text in AMBIGUOUS:
        return dict(
            status="NEEDS_SCOPE",
            question_id=None,
            choices=list(AMBIGUOUS[text]),
            message="Choose an explicit experiment and decision. Original campaign and later inspected-data development are separate scopes.",
            new_study_created=False,
        )
    matches = [
        q["id"]
        for q in QUESTIONS
        if text in [legacy.normalize(t) for t in [q["question"], *q["examples"]]]
    ]
    if len(matches) == 1:
        return dict(status="RESOLVED_RETAINED_QUESTION", question_id=matches[0])
    return dict(
        status="UNSUPPORTED_RETAINED_QUESTION",
        question_id=None,
        choices=list(IDS),
        message="No declared scoped question matched. Extra assets, dates, parameters and future predictions are not inferred.",
        new_study_created=False,
    )


def new_evidence(question_id):
    if question_id == "development_models":
        r = models.verify(models.PUBLICATION)
        require(
            list(r["sessions"]) == list(models.DAYS[1:])
            and r["trading_decision"] == "DO_NOT_DEPLOY"
        )
        require(
            all(
                s["opportunities"] == 130
                and models.number(s["metrics"]["cross_venue"]["mae_bps"])
                < models.number(s["metrics"]["zero"]["mae_bps"])
                for s in r["sessions"].values()
            )
        )
        require(
            models.number(r["sessions"][models.DAYS[1]]["metrics"]["cross_venue"]["mae_bps"])
            > models.number(r["sessions"][models.DAYS[1]]["metrics"]["local"]["mae_bps"])
        )
        require(
            not r["sessions"][models.DAYS[1]]["observed_beats_both"]
            and r["finding"] == "DESCRIPTIVE_BENCHMARK_FAILURE"
        )
        rows = [
            dict(
                day=day,
                points=s["opportunities"],
                zero=float(s["metrics"]["zero"]["mae_bps"]),
                local=float(s["metrics"]["local"]["mae_bps"]),
                cross=float(s["metrics"]["cross_venue"]["mae_bps"]),
                increment=float(s["cross_venue_mae_reduction_vs_local_bps"]),
            )
            for day, s in r["sessions"].items()
        ]
        return dict(
            conclusion="The source-derived cross-venue model beats zero descriptively in both inspected evaluation windows, but loses to local-only on December 3. A small pooled MAE gain does not override the mixed-session result or establish incremental trading value.",
            finding=r["finding"],
            controls=["Zero-return forecast", "Local-only fixed ridge model"],
            columns=[
                legacy.column("day", "Evaluation date"),
                legacy.column("points", "Opportunities", "integer"),
                legacy.column("zero", "Zero MAE bps", "decimal6"),
                legacy.column("local", "Local MAE bps", "decimal6"),
                legacy.column("cross", "Cross-venue MAE bps", "decimal6"),
                legacy.column("increment", "Reduction vs local bps", "decimal6"),
            ],
            rows=rows,
            next_action="Retain the development failure and separate model identity. A future candidate needs frozen development procedures and qualified untouched evaluation; these inspected windows cannot supply it.",
            module=models,
            evidence=r,
        )
    r = constants.verify(constants.PUBLICATION)
    require(
        list(r["sessions"]) == list(models.DAYS[1:])
        and r["parent_finding"] == "DESCRIPTIVE_BENCHMARK_FAILURE"
        and r["parent_trading_decision"] == "DO_NOT_DEPLOY"
    )
    require(
        all(
            s["opportunities"] == 130
            and models.number(s["metrics"][p]["mae_bps"])
            < models.number(s["metrics"][c]["mae_bps"])
            for s in r["sessions"].values()
            for p in ("local", "cross_venue")
            for c in ("training_mean", "training_median")
        )
    )
    disagreement = r["sessions"][models.DAYS[1]]["cross_venue_vs_controls"]["local"]
    require(
        disagreement["descriptive_cross_venue_mae_lower"] is False
        and disagreement["descriptive_cross_venue_mse_lower"] is True
    )
    if question_id == "training_constants":
        rows = [
            dict(
                day=day,
                points=s["opportunities"],
                mean=float(s["metrics"]["training_mean"]["mae_bps"]),
                median=float(s["metrics"]["training_median"]["mae_bps"]),
                local=float(s["metrics"]["local"]["mae_bps"]),
                cross=float(s["metrics"]["cross_venue"]["mae_bps"]),
            )
            for day, s in r["sessions"].items()
        ]
        return dict(
            conclusion="Both fitted models beat both training-only constants by MAE on the two inspected evaluation windows. Local-only also clears those controls, so this does not isolate Binance's incremental value or reverse the parent MAE failure.",
            finding=r["finding"],
            controls=[
                "December 2 training mean",
                "December 2 training median",
                "Unchanged local-only parent forecasts",
            ],
            columns=[
                legacy.column("day", "Evaluation date"),
                legacy.column("points", "Opportunities", "integer"),
                legacy.column("mean", "Mean MAE bps", "decimal6"),
                legacy.column("median", "Median MAE bps", "decimal6"),
                legacy.column("local", "Local MAE bps", "decimal6"),
                legacy.column("cross", "Cross-venue MAE bps", "decimal6"),
            ],
            rows=rows,
            next_action="Keep both constants and all parent controls in future frozen comparisons. The supplemental control was added after inspection; obtain fresh evaluation before an incremental-information claim.",
            module=constants,
            evidence=r,
        )
    require(question_id == "development_loss_metrics")
    rows = []
    for day, s in r["sessions"].items():
        c = s["cross_venue_vs_controls"]["local"]
        rows.append(
            dict(
                day=day,
                mae=float(c["mae_reduction_bps"]),
                mse=float(c["mse_reduction_bps_squared"]),
                mae_lower=c["descriptive_cross_venue_mae_lower"],
                mse_lower=c["descriptive_cross_venue_mse_lower"],
            )
        )
    return dict(
        conclusion="MAE and MSE disagree on December 3: the cross-venue forecast has worse MAE but slightly better MSE than local-only. The parent primary metric is MAE; a favorable secondary metric does not replace its failure.",
        finding="LOSS_METRIC_DISAGREEMENT_PRIMARY_UNCHANGED",
        controls=[
            "Unchanged local-only forecasts",
            "Primary MAE versus secondary MSE on identical targets and opportunities",
        ],
        columns=[
            legacy.column("day", "Evaluation date"),
            legacy.column("mae", "MAE reduction bps", "decimal6"),
            legacy.column("mse", "MSE reduction bps²", "decimal6"),
            legacy.column("mae_lower", "Cross-venue MAE lower"),
            legacy.column("mse_lower", "Cross-venue MSE lower"),
        ],
        rows=rows,
        next_action="Keep MAE as the declared primary metric and retain both loss tables. Choose a future metric from the economic decision before inspecting new outcomes; do not switch metrics to obtain success.",
        module=constants,
        evidence=r,
    )


def answer(payload):
    resolution = resolve(payload)
    if resolution["status"] != "RESOLVED_RETAINED_QUESTION":
        return resolution
    identifier = resolution["question_id"]
    try:
        if identifier in {q["id"] for q in legacy.QUESTIONS}:
            result = legacy.answer(dict(question_id=identifier))
            return {
                **result,
                "evidence_family": "ORIGINAL_RETAINED_FINDING",
                "library_methods": methods(),
            }
        question = next(q for q in EXTRA if q["id"] == identifier)
        raw = new_evidence(identifier)
        module = raw["module"]
        return dict(
            schema_version=1,
            status="VERIFIED_RETAINED_ANSWER",
            question_id=identifier,
            canonical_question=question["question"],
            interpreted_scope=question["scope"],
            evidence_family="INSPECTED_DATA_DEVELOPMENT",
            evidence_window="December 2, 2026 training; December 3–4, 2026 evaluation windows. Each window is 130 seconds, not a full trading day.",
            **{
                k: raw[k]
                for k in ("conclusion", "finding", "controls", "columns", "rows", "next_action")
            },
            limitations=[*raw["evidence"]["limitations"], *LIMITS],
            sources=[
                dict(
                    label="Verified source report",
                    url="https://github.com/evananann/crypto-exec-lab/blob/main/"
                    + str((module.PUBLICATION / "README.md").relative_to(core.ROOT)),
                )
            ],
            source_receipts={
                str(p.relative_to(core.ROOT)): core.sha(p)
                for p in (
                    module.PUBLICATION / "checksums.json",
                    module.PUBLICATION / "result.json",
                    Path(module.__file__),
                )
            },
            recomputed_evidence_sha256=legacy.hashlib.sha256(
                core.encoded(raw["evidence"])
            ).hexdigest(),
            methods=methods(),
            library_methods=methods(),
            decision="DO_NOT_DEPLOY",
            research_advancement_authorized=False,
            formal_conclusion_authorized=False,
            deployment_authorized=False,
            new_study_created=False,
            new_observations=0,
            live_status_checked=False,
            account_actions_performed=0,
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
        raise core.StudyError(
            "BLOCKED_RETAINED_EVIDENCE",
            "Relevant scoped sources or report identities did not verify. No answer is issued.",
        ) from None


def package(question_id=None):
    require(question_id is None or (type(question_id) is str and question_id in IDS))
    before = methods()
    answers = [answer(dict(question_id=q)) for q in (IDS if question_id is None else [question_id])]
    require(
        all(
            a["status"] == "VERIFIED_RETAINED_ANSWER" and a["library_methods"] == before
            for a in answers
        )
    )
    receipts = {}
    for a in answers:
        for name, digest in a["source_receipts"].items():
            require(name not in receipts or receipts[name] == digest)
            receipts[name] = digest
    require(
        all(core.sha(core.ROOT / name) == digest for name, digest in receipts.items())
        and before == methods()
    )
    return dict(
        schema_version=1,
        kind="SCOPED_RETAINED_RESEARCH_LIBRARY_V1",
        selection=question_id,
        catalog=catalog(),
        answers=answers,
        methods=before,
        scope=list(LIMITS),
    )


def render(bundle):
    return legacy.render(bundle)


def write(bundle, out):
    legacy.write(bundle, out)


def verify(out):
    out = Path(out)
    require(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()} == legacy.CONTENT | {"checksums.json"}
    )
    raw = {
        p.name: models.execution.forecast_execution.read(p, core.MAX_BYTES) for p in out.iterdir()
    }
    require(
        core.strict_json(raw["checksums.json"])
        == {name: legacy.hashlib.sha256(raw[name]).hexdigest() for name in legacy.CONTENT}
    )
    stored = core.strict_json(raw["answers.json"])
    require(
        type(stored) is dict
        and stored.get("kind") == "SCOPED_RETAINED_RESEARCH_LIBRARY_V1"
        and "selection" in stored
    )
    expected = package(stored["selection"])
    require(stored == expected)
    md, page = render(expected)
    require(raw["README.md"].decode() == md and raw["report.html"].decode() == page)
    return expected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("catalog")
    ask = sub.add_parser("ask")
    choice = ask.add_mutually_exclusive_group(required=True)
    choice.add_argument("--id")
    choice.add_argument("--question")
    ask.add_argument("--out", type=Path)
    for mode in ("book", "verify"):
        sub.add_parser(mode).add_argument("--out", type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        if a.mode == "catalog":
            result = catalog()
        elif a.mode == "verify":
            result = verify(a.out)
        elif a.mode == "book":
            result = package()
            write(result, a.out)
        else:
            result = answer(
                dict(question_id=a.id) if a.id is not None else dict(question=a.question)
            )
            if a.out is not None:
                require(result["status"] == "VERIFIED_RETAINED_ANSWER")
                write(package(result["question_id"]), a.out)
        print(core.encoded(result).decode(), end="")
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
        print("BLOCKED_RESEARCH_LIBRARY: choose a supported scope and verify its retained sources.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

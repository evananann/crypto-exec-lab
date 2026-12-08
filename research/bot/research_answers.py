"""Bounded economic questions to recomputed retained conclusions; no new studies or live status."""

import argparse
import hashlib
from pathlib import Path
import re

from research.bot import (
    core,
    brief,
    campaign_diagnostics,
    latency_value,
    mae_scaling,
    matured_calibration,
    operational_readiness,
    rehearsal_archive,
)

PUBLICATION = core.ROOT / "reports/research_answers_20261208"
CONTENT = {"answers.json", "README.md", "report.html"}
QUESTIONS = (
    dict(
        id="forecast_value",
        question="Did cross-venue information beat local and zero forecasts in the closed campaign?",
        scope="BTC-USDT-SWAP, five-second forecast horizon, December 2–4 closed campaign; observed/exploratory losses, not trading profit.",
        examples=[
            "Does Binance add forecast value?",
            "Did the forecasts beat zero?",
            "Does Binance improve OKX forecasts?",
        ],
    ),
    dict(
        id="latency_economics",
        question="Would faster entry close the retained quoted execution cost gap?",
        scope="Original 50ms versus zero-delay recorded-book contrast at 5 bps commission per fill; signal-mid units.",
        examples=[
            "Would faster entry help?",
            "Can latency fix the cost gap?",
            "Would removing 50ms of delay clear fees?",
        ],
    ),
    dict(
        id="magnitude_scaling",
        question="Can a positive constant multiplier make the retained cross-venue forecasts beat zero MAE?",
        scope="BTC-USDT-SWAP five-second forecasts on the three inspected samples; exact convexity diagnosis, no fitted repair or future guarantee.",
        examples=[
            "Can shrinking fix forecasts?",
            "Would magnitude scaling beat zero?",
            "Can forecast rescaling repair the benchmark failure?",
        ],
    ),
    dict(
        id="matured_calibration",
        question="Did the matured-error correction beat zero and matched adaptive controls?",
        scope="BTC-USDT-SWAP five-second forecasts; fixed retrospective median-calibration replay with nominal maturity, not authenticated delivery or fixed holdout.",
        examples=[
            "Does past-error calibration help?",
            "Did adaptive residual correction beat the controls?",
            "Can matured errors improve the forecasts?",
        ],
    ),
    dict(
        id="readiness_gates",
        question="Which readiness gates remain in the retained operational receipts?",
        scope="Dated capability and acquisition receipts plus subsequent archive readback; not current account or host status.",
        examples=[
            "Can I deploy?",
            "Is the research ready for live trading?",
            "What readiness gates remain?",
        ],
    ),
)
AMBIGUOUS = {
    "is it profitable": ["forecast_value", "latency_economics", "readiness_gates"],
    "is this profitable": ["forecast_value", "latency_economics", "readiness_gates"],
    "can the model be improved": ["magnitude_scaling", "matured_calibration"],
    "does calibration help": ["magnitude_scaling", "matured_calibration"],
}
GLOBAL_LIMITS = [
    "Answers concern declared retained evidence only. Separate experiments, dates, units and controls are not pooled into one backtest.",
    "Verification concerns retained report identities and replayed calculations. It does not independently authenticate market/account observations, qualify a host or validate execution.",
    "This lookup recomputes existing published work. It does not create a new study, acquire new observations, authenticate live status, authorize research advancement or submit account actions.",
    "Text routing uses exact declared examples after case/punctuation normalization. Unrecognized modifiers, assets, periods or assumptions are unresolved; no general hypothesis interpretation or silent parameter substitution is performed.",
]


def require(ok):
    if not ok:
        raise ValueError("Retained research answer did not verify.")


def normalize(text):
    return " ".join(re.findall("[a-z0-9]+", text.lower()))


def methods():
    return {
        str(p.relative_to(core.ROOT)): core.sha(p)
        for p in (Path(__file__), Path(core.__file__), Path(brief.__file__))
    }


def catalog():
    return dict(
        status="SUPPORTED_RETAINED_QUESTIONS",
        questions=[dict(q, examples=list(q["examples"])) for q in QUESTIONS],
        routing_policy=GLOBAL_LIMITS[-1],
        live_status_checked=False,
        new_study_created=False,
        methods=methods(),
    )


def resolve(payload):
    if not isinstance(payload, dict) or set(payload) not in ({"question"}, {"question_id"}):
        raise core.StudyError(
            "INVALID_REQUEST", "Supply either a bounded question or a supported question ID."
        )
    value = next(iter(payload.values()))
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 1000 or len(value) > 1000:
        raise core.StudyError(
            "INVALID_REQUEST", "Use a nonempty question or ID within 1000 characters."
        )
    ids = {q["id"] for q in QUESTIONS}
    if "question_id" in payload:
        if value not in ids:
            raise core.StudyError(
                "INVALID_REQUEST", "Choose an exact supported retained-question ID."
            )
        return dict(status="RESOLVED_RETAINED_QUESTION", question_id=value)
    normalized = normalize(value)
    if normalized in AMBIGUOUS:
        return dict(
            status="NEEDS_SCOPE",
            question_id=None,
            choices=list(AMBIGUOUS[normalized]),
            message="Choose the economic decision: forecast accuracy, quoted costs, calibration or readiness are distinct questions.",
            new_study_created=False,
        )
    matches = [
        q["id"]
        for q in QUESTIONS
        if normalized in [normalize(t) for t in [q["question"], *q["examples"]]]
    ]
    if len(matches) == 1:
        return dict(status="RESOLVED_RETAINED_QUESTION", question_id=matches[0])
    return dict(
        status="UNSUPPORTED_RETAINED_QUESTION",
        question_id=None,
        choices=[q["id"] for q in QUESTIONS],
        message="No declared question matched. Select a supported question; additional assets, dates, parameters and future predictions are not inferred.",
        new_study_created=False,
    )


def column(key, label, format="text"):
    return dict(key=key, label=label, format=format)


def _forecast():
    r = campaign_diagnostics.published()
    require(all(s["original_conclusion"] == "OBSERVED_BENCHMARK_FAILURE" for s in r["sessions"]))
    rows = [
        dict(
            day=s["day"],
            points=s["eligible_opportunities"],
            local=s["models"]["baseline"]["mae_bps"],
            candidate=s["models"]["candidate"]["mae_bps"],
            zero=s["models"]["zero"]["mae_bps"],
            original_verdict=s["original_conclusion"],
        )
        for s in r["sessions"]
    ]
    failed = sum(row["candidate"] > row["zero"] for row in rows)
    return dict(
        conclusion=f"The retained candidate has higher observed MAE than zero on {failed}/{len(rows)} campaign dates. Relative local-model gains do not establish success against both controls.",
        finding="CLOSED_CAMPAIGN_BENCHMARK_FAILURE",
        evidence_window="2026-12-02 through 2026-12-04; all three closed sessions retained separately.",
        controls=["Original local-only forecast", "Zero-return forecast"],
        columns=[
            column("day", "UTC session"),
            column("points", "Eligible points", "integer"),
            column("local", "Local MAE bps", "decimal6"),
            column("candidate", "Candidate MAE bps", "decimal6"),
            column("zero", "Zero MAE bps", "decimal6"),
            column("original_verdict", "Original verdict"),
        ],
        rows=rows,
        limits=campaign_diagnostics.legacy.LIMITATIONS,
        next_action="Keep the closed benchmark failures. Declare a separate development procedure and obtain qualified untouched evaluation before advancing a new candidate.",
        module=campaign_diagnostics,
        publication=campaign_diagnostics.PUBLICATION,
        report="README.md",
        evidence=r,
    )


def _latency():
    r = latency_value.verify(latency_value.PUBLICATION)
    p = r["primary"]
    rows = []
    for name, phase in r["phases"].items():
        c = next(c for c in phase["fixed_contrasts"] if c["fee_bps_per_fill"] == 5)
        rows.append(
            dict(
                phase="Historical holdout (already inspected)" if name == "holdout" else name,
                slots=f"{phase['available_slots']}/{phase['planned_slots']}",
                reference=c["reference_net_signal_mid_bps"],
                zero=c["zero_delay_net_signal_mid_bps"],
                gain=c["difference_signal_mid_bps"],
            )
        )
    return dict(
        conclusion=f"At 5 bps commission per fill, moving from 50ms to zero modeled delay gains {p['difference_signal_mid_bps']:.6f} signal-mid bps; the retained full-set zero-delay net remains {p['zero_delay_net_signal_mid_bps']:.6f} bps.",
        finding=r["conditional_finding"],
        evidence_window=f"Original November 24 recorded-book replay; full set has {r['phases']['full']['available_slots']}/{r['phases']['full']['planned_slots']} planned slots across {r['phases']['full']['observed_dates']} observed dates. Historical holdout already inspected.",
        controls=[
            "Fixed 50ms recorded-book case",
            "Zero-delay recorded-book counterfactual; same common-set weights",
        ],
        columns=[
            column("phase", "Original phase"),
            column("slots", "Available/planned slots"),
            column("reference", "50ms net signal-mid bps", "decimal6"),
            column("zero", "Zero-delay net signal-mid bps", "decimal6"),
            column("gain", "Change signal-mid bps", "decimal6"),
        ],
        rows=rows,
        limits=r["limitations"],
        next_action="Do not treat lower modeled latency as validated execution. Retain missing coverage and obtain target-matched execution evidence before any tradability claim.",
        module=latency_value,
        publication=latency_value.PUBLICATION,
        report="README.md",
        evidence=r,
    )


def _scaling():
    r = mae_scaling.verify(mae_scaling.PUBLICATION)
    s = r["candidate_scaling_summary"]
    rows = [
        dict(
            day=day["day"],
            comparison=name,
            points=c["points"],
            reference=c["reference_mae_bps"],
            alternative=c["alternative_mae_bps"],
            slope=c["right_derivative_bps_per_unit_alpha"],
            certificate=c["certificate"],
        )
        for day in r["sessions"]
        for name, c in day["comparisons"].items()
    ]
    strict = len(s["every_positive_weight_strictly_worse_dates"])
    return dict(
        conclusion=f"On {strict}/{len(s['dates_checked'])} retained sessions, every positive constant multiplier of the fixed cross-venue forecast has strictly higher sample MAE than zero. Shrinking can reduce full-weight error without beating zero.",
        finding=s["finding"],
        evidence_window="All inspected December 2–4 samples; all nine fixed date/comparison combinations retained.",
        controls=["Zero to local", "Zero to cross-venue", "Local to cross-venue"],
        columns=[
            column("day", "UTC session"),
            column("comparison", "Fixed path"),
            column("points", "Points", "integer"),
            column("reference", "Reference MAE bps", "decimal6"),
            column("alternative", "Alternative MAE bps", "decimal6"),
            column("slope", "Initial slope bps/unit weight", "decimal9"),
            column("certificate", "Exact sample certificate"),
        ],
        rows=rows,
        limits=r["limitations"],
        next_action="A positive constant multiplier does not repair these fixed sample forecasts. Any different calibration rule needs its own development procedure and fresh qualified evaluation.",
        module=mae_scaling,
        publication=mae_scaling.PUBLICATION,
        report="README.md",
        evidence=r,
    )


def _adaptive():
    r = matured_calibration.verify(matured_calibration.PUBLICATION)
    rows = [
        dict(
            day=s["day"],
            points=s["eligible_opportunities"],
            startup=s["startup_opportunities"],
            **{p: s["metrics"][p]["mae_bps"] for p in matured_calibration.POLICIES},
        )
        for s in r["sessions"]
    ]
    failed = len(r["observed_control_fail_dates"])
    example = r["sessions"][-1]
    m = example["metrics"]
    return dict(
        conclusion=f"The corrected candidate fails at least one fixed observed control on {failed}/{len(rows)} retained dates. On {example['day']}, original candidate MAE is {m['candidate']['mae_bps']:.6f}, corrected MAE is {m['candidate_residual_median']['mae_bps']:.6f}, zero is {m['zero']['mae_bps']:.6f} and the adaptive target median is {m['matured_target_median']['mae_bps']:.6f} bps.",
        finding="ADAPTIVE_CORRECTION_DOES_NOT_CLEAR_ALL_RETAINED_CONTROLS"
        if failed
        else "DESCRIPTIVE_ADAPTIVE_IMPROVEMENT_REQUIRES_NEW_EVIDENCE",
        evidence_window="Fixed retrospective December 2–4 replay; 130 points per date including six startup points. Nominal label maturity only.",
        controls=[
            "Zero",
            "Local plus the same past-residual median rule",
            "Median of the same matured past targets",
        ],
        columns=[
            column("day", "UTC session"),
            column("points", "Points", "integer"),
            column("startup", "Startup points", "integer"),
            *[
                column(p, p.replace("_", " ") + " MAE bps", "decimal6")
                for p in matured_calibration.POLICIES
            ],
        ],
        rows=rows,
        limits=r["limitations"],
        next_action="Keep all six policies and their failed controls. Validate actual label delivery and current eligibility on a qualified host before a newly declared independent learning study.",
        module=matured_calibration,
        publication=matured_calibration.PUBLICATION,
        report="README.md",
        evidence=r,
    )


def _readiness():
    r = operational_readiness.verify(operational_readiness.PUBLICATION)
    archive = rehearsal_archive.receipt()
    count = r["clock_diagnostic_counts"]
    rows = [
        dict(
            exported=r["exported_at_utc"],
            target=r["target_status"],
            checks=f"{sum(r['rehearsal_checks'].values())}/{len(r['rehearsal_checks'])}",
            clock=f"{count['available_samples']}/{count['total_samples']}",
            bbo=sum(r["final_metrics"]["recognized_bbo_counts"].values()),
            host=r["production_host_qualified"],
            execution=r["target_execution_validated"],
            readback=archive["status"],
        )
    ]
    return dict(
        conclusion="The retained receipts do not establish a qualified acquisition host or target-matched execution. Public archive readback was subsequently verified; this does not qualify the host or authenticate label delivery.",
        finding="RETAINED_READINESS_GATES_OPEN",
        evidence_window="Dated December 7 operational receipt and separate subsequent archive-readback receipt. No current account or host query.",
        controls=[
            "Declared acquisition checks",
            "Target execution evidence requirement",
            "Separate archive integrity/readback check",
        ],
        columns=[
            column("exported", "Receipt export UTC"),
            column("target", "Account gate recorded then"),
            column("checks", "Bounded rehearsal checks passed"),
            column("clock", "Daemon estimates available"),
            column("bbo", "Recognized BBO records", "integer"),
            column("host", "Host qualified"),
            column("execution", "Target execution validated"),
            column("readback", "Later archive readback"),
        ],
        rows=rows,
        limits=[
            "The spot-only profile is a dated retained observation, not a statement of current account settings. Receipt export time is not an authenticated account-observation UTC timestamp.",
            "A 600-second workspace rehearsal and restart do not qualify a multi-day unattended host. Unavailable clock diagnostics do not prove clock inaccuracy.",
            "Later readback verification does not alter the earlier capture report. GitHub Releases are not WORM/Object Lock or a retention SLA.",
        ],
        next_action="Obtain a qualified collection host with clock diagnostics, authenticated prediction/label delivery and target-matched order/fill evidence. This answer performs no account or hosting action.",
        module=operational_readiness,
        publication=operational_readiness.PUBLICATION,
        report="README.md",
        evidence=dict(readiness=r, preservation=archive),
        extra_publications=[rehearsal_archive.PUBLICATION],
    )


PROVIDERS = dict(
    forecast_value=_forecast,
    latency_economics=_latency,
    magnitude_scaling=_scaling,
    matured_calibration=_adaptive,
    readiness_gates=_readiness,
)


def answer(payload):
    resolution = resolve(payload)
    if resolution["status"] != "RESOLVED_RETAINED_QUESTION":
        return resolution
    question = next(q for q in QUESTIONS if q["id"] == resolution["question_id"])
    try:
        raw = PROVIDERS[question["id"]]()
        publications = [raw["publication"], *raw.get("extra_publications", [])]
        receipts = {
            str((p / "checksums.json").relative_to(core.ROOT)): core.sha(p / "checksums.json")
            for p in publications
        }
        receipts[str(Path(raw["module"].__file__).relative_to(core.ROOT))] = core.sha(
            Path(raw["module"].__file__)
        )
        return dict(
            schema_version=1,
            status="VERIFIED_RETAINED_ANSWER",
            question_id=question["id"],
            canonical_question=question["question"],
            interpreted_scope=question["scope"],
            **{
                k: raw[k]
                for k in (
                    "conclusion",
                    "finding",
                    "evidence_window",
                    "controls",
                    "columns",
                    "rows",
                    "next_action",
                )
            },
            limitations=[*raw["limits"], *GLOBAL_LIMITS],
            sources=[
                dict(
                    label="Verified source report",
                    url="https://github.com/evananann/crypto-exec-lab/blob/main/"
                    + str((raw["publication"] / raw["report"]).relative_to(core.ROOT)),
                )
            ],
            source_receipts=receipts,
            recomputed_evidence_sha256=hashlib.sha256(core.encoded(raw["evidence"])).hexdigest(),
            methods=methods(),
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
        core.StudyError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        ArithmeticError,
        RecursionError,
    ):
        raise core.StudyError(
            "BLOCKED_RETAINED_EVIDENCE",
            "Relevant retained sources, published reports or evidence identities did not verify. No answer is issued.",
        ) from None


def package(question_id=None):
    selected = [q["id"] for q in QUESTIONS] if question_id is None else [question_id]
    before = methods()
    answers = [answer(dict(question_id=q)) for q in selected]
    require(
        all(a["status"] == "VERIFIED_RETAINED_ANSWER" and a["methods"] == before for a in answers)
    )
    receipts = {}
    for a in answers:
        for name, digest in a["source_receipts"].items():
            require(name not in receipts or receipts[name] == digest)
            receipts[name] = digest
    require(all(core.sha(core.ROOT / name) == digest for name, digest in receipts.items()))
    require(methods() == before)
    return dict(
        schema_version=1,
        kind="RETAINED_ANSWER_BOOK" if question_id is None else "SINGLE_RETAINED_ANSWER",
        catalog=catalog(),
        answers=answers,
        methods=methods(),
        scope=list(GLOBAL_LIMITS),
    )


def display(value, format):
    if value is None:
        return "unestablished"
    if type(value) is bool:
        return "yes" if value else "no"
    if format == "decimal6":
        return f"{value:.6f}"
    if format == "decimal9":
        return f"{value:.9f}"
    return str(value).replace("_", " ")


def render(bundle):
    text = "# Retained research: questions to scoped conclusions\n\n"
    text += "These answers recompute supported retained evidence. They do not create a new study or establish current live status. Different experiments and units remain separate.\n\n"
    for a in bundle["answers"]:
        text += "## " + a["canonical_question"] + "\n\n**" + a["conclusion"] + "**\n\n"
        text += (
            "Matched scope: "
            + a["interpreted_scope"]
            + "\n\nEvidence window: "
            + a["evidence_window"]
            + "\n\n"
        )
        text += "Controls: " + "; ".join(a["controls"]) + ".\n\n"
        text += (
            "| "
            + " | ".join(c["label"] for c in a["columns"])
            + " |\n|"
            + "|".join("---" for _ in a["columns"])
            + "|\n"
        )
        for row in a["rows"]:
            text += (
                "| "
                + " | ".join(display(row[c["key"]], c["format"]) for c in a["columns"])
                + " |\n"
            )
        text += (
            "\nNext action: "
            + a["next_action"]
            + "\n\nDecision: **"
            + a["decision"]
            + "**. Research advancement is not authorized.\n\n"
        )
        text += "\n".join("- " + v for v in a["limitations"]) + "\n\n"
        text += "\n".join("[" + s["label"] + "](" + s["url"] + ")" for s in a["sources"]) + "\n\n"
    text = text.rstrip() + "\n"
    html = brief.html_document(text).replace(
        "<title>Research decision brief</title>", "<title>Retained research answers</title>"
    )
    return text, html


def write(bundle, out):
    out = Path(out)
    resolved = out.resolve()
    if resolved.is_relative_to(core.ROOT):
        parts = resolved.relative_to(core.ROOT).parts
        require(
            (len(parts) > 2 and parts[:2] == ("data", "raw"))
            or (len(parts) == 2 and parts[0] == "reports")
        )
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "answers.json", bundle)
    md, html = render(bundle)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {name: core.sha(out / name) for name in CONTENT})


def verify(out):
    out = Path(out)
    require(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()} == CONTENT | {"checksums.json"}
    )
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {name: core.sha(out / name) for name in CONTENT}
    )
    stored = core.strict_json((out / "answers.json").read_bytes())
    require(isinstance(stored, dict))
    if stored.get("kind") == "RETAINED_ANSWER_BOOK":
        expected = package()
    else:
        require(
            stored.get("kind") == "SINGLE_RETAINED_ANSWER"
            and isinstance(stored.get("answers"), list)
            and len(stored["answers"]) == 1
        )
        expected = package(stored["answers"][0]["question_id"])
    require(stored == expected)
    md, html = render(expected)
    require((out / "README.md").read_text() == md and (out / "report.html").read_text() == html)
    return expected


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="mode", required=True)
    commands.add_parser("catalog")
    ask = commands.add_parser("ask")
    choice = ask.add_mutually_exclusive_group(required=True)
    choice.add_argument("--id")
    choice.add_argument("--question")
    ask.add_argument("--out", type=Path)
    for mode in ("book", "verify"):
        commands.add_parser(mode).add_argument("--out", type=Path, required=True)
    args = cli.parse_args(argv)
    if args.mode == "catalog":
        result = catalog()
    elif args.mode == "verify":
        result = verify(args.out)
    elif args.mode == "book":
        result = package()
        write(result, args.out)
    else:
        resolution = resolve(
            {"question_id": args.id} if args.id is not None else {"question": args.question}
        )
        if resolution["status"] != "RESOLVED_RETAINED_QUESTION":
            print(core.encoded(resolution).decode())
            return 2
        bundle = package(resolution["question_id"])
        result = bundle["answers"][0]
        if args.out is not None:
            write(bundle, args.out)
    if args.mode in ("book", "verify"):
        print(
            f"VERIFIED_RETAINED_ANSWERS: {len(result['answers'])} canonical answers; no new study or live status check."
        )
    else:
        print(core.encoded(result).decode())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

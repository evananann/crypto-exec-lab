"""Private staged cases: training to pinned decisions to later quoted measurements."""

import argparse
from pathlib import Path
import re

from research.bot import core, prelabel_models as models, design_restore, brief

QUESTION = models.trial.QUESTION
BASE = {"training-request.json", "trial-request.json", "training.csv", "model.json"}
SCREEN = "All five fixed paired contrast means must be strictly positive on the complete supplied opportunity calendar; descriptive only, never deployment clearance"
LIMITS = [
    "A supported offline case only. Hypothesis text is context; the fixed ridge recipe, five policies, five contrasts and descriptive screen are not generated or tuned from that text.",
    "Training, decision features and later measurements enter separate phases. Each transition requires the caller's preceding stage pin before parsing or persisting the next numerical input. HTTP transport may already hold the uploaded string in memory; it is not numerical admission or authenticated temporal separation.",
    "Pins establish local byte identity relative to a caller-retained reference. Keep original stage/model/origin pins independently. Reopening without an external reference verifies internal coherence, not original creation time, untouched evaluation, authentic source clocks or historical delivery.",
    "All cases, including synthetic fixtures, live outside the repository because model/origin files embed raw training and evaluation inputs. No credentials are requested. Incomplete transitions remain blocked and preserved; producers and submissions are never automatically retried or resumed.",
    "Both fixed ridge models use common training labels and local inputs; only the candidate adds leader momentum. Declared availability and embargo checks come from the existing engine, not independently observed live timing.",
    "Scoring uses later supplied quotes, fixed latency, depth and per-fill fee assumptions. Quoted utility is not an actual fill, portfolio return, calibrated execution model, confidence interval or independently validated economic edge.",
    "Every fixed policy and contrast remains. Unknown active utilities withhold affected means and the complete descriptive screen. Missing measurements never become invented zero-P&L trades or permission to drop opportunities.",
    "Synthetic cases are invented method checks only; supplied cases are descriptive, unauthenticated evidence. No campaign enrollment, new observations, account actions, research advancement, formal conclusion or deployment is authorized.",
]


def require(ok):
    if not ok:
        raise core.StudyError(
            "BLOCKED_MODEL_CASE",
            "The private staged case, original pins or bounded inputs did not verify. Preserve incomplete attempts.",
        )


def private(path):
    path = Path(path)
    if path.resolve().is_relative_to(core.ROOT):
        raise core.StudyError(
            "PRIVATE_STORE_REQUIRED",
            "Model cases embed raw inputs. Restart with --store ../private-model-store; preserve existing attempts.",
        )
    require(not any(p.is_symlink() for p in (path, *path.parents)))
    return path


def methods():
    return {
        **models.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
        str(Path(brief.__file__).relative_to(core.ROOT)): core.sha(Path(brief.__file__)),
    }


def body(value):
    if isinstance(value, Path):
        return models.trial.execution.read(value, models.trial.MAX_BYTES)
    require(type(value) is bytes and 0 < len(value) <= models.trial.MAX_BYTES)
    return value


def digest(value):
    return models.trial.digest(core.encoded(value))


def marker(payload):
    return dict(stage_id=digest(payload), payload=payload)


def load_marker(path):
    value = core.strict_json(body(path))
    require(
        type(value) is dict
        and set(value) == {"stage_id", "payload"}
        and value["stage_id"] == digest(value["payload"])
    )
    return value


def snapshot(root):
    entries = list(root.rglob("*"))
    require(len(entries) <= 80 and all(not p.is_symlink() for p in entries))
    result = {}
    for p in entries:
        require(p.is_dir() or p.is_file())
        if p.is_file():
            result[str(p.relative_to(root))] = models.trial.digest(body(p))
    require(sum(p.stat().st_size for p in entries if p.is_file()) <= 25000000)
    return result


def trained_payload(root, context, model):
    require(type(context) is str and 1 <= len(context.strip()) <= 2000)
    config = core.strict_json(body(root / "training-request.json"))
    request = core.strict_json(body(root / "trial-request.json"))
    contract = models.trial.contract(request)
    require(
        model["payload"]["request"] == config
        and model["payload"]["training_csv"].encode() == body(root / "training.csv")
    )
    require(
        config["clock"] == request["clock"] and config["evidence_kind"] == request["evidence_kind"]
    )
    require(
        config["training_cutoff_ms"] + models.RECIPE["embargo_ms"]
        <= request["calendar"]["start_ms"]
        and config["model_available_ms"] < request["calendar"]["start_ms"]
    )
    return dict(
        kind="PRIVATE_TRAINED_MODEL_STAGE_V1",
        question=QUESTION,
        hypothesis_context=context,
        model_id=model["model_id"],
        training_points=model["payload"]["training_points"],
        contract_sha256=digest(contract),
        descriptive_screen=SCREEN,
        files_sha256={n: core.sha(root / n) for n in BASE},
        methods=methods(),
        creation_time_authenticated=False,
        deployment_authorized=False,
    )


def prepare(root, context, training_request, trial_request, training):
    root = private(root)
    require(not root.exists())
    config = core.strict_json(body(training_request))
    request = core.strict_json(body(trial_request))
    raw = body(training)
    model = models.train(config, raw)
    models.trial.contract(request)
    require(type(context) is str and 1 <= len(context.strip()) <= 2000)
    require(
        config["clock"] == request["clock"]
        and config["evidence_kind"] == request["evidence_kind"]
        and config["training_cutoff_ms"] + 5000 <= request["calendar"]["start_ms"]
        and config["model_available_ms"] < request["calendar"]["start_ms"]
    )
    root.mkdir(parents=True, mode=0o700)
    for name, value in (
        ("training-request.json", config),
        ("trial-request.json", request),
        ("model.json", model),
    ):
        core.save(root / name, value)
    with (root / "training.csv").open("xb") as stream:
        stream.write(raw)
    core.save(root / "trained.json", marker(trained_payload(root, context, model)))
    return verify(root)


def verify(root):
    root = private(root)
    require(root.is_dir())
    before = snapshot(root)
    require(BASE | {"trained.json"} <= set(before))
    trained = load_marker(root / "trained.json")
    p = trained["payload"]
    model = models.verify_model(body(root / "model.json"), p["model_id"])
    require(design_restore.equivalent(p, trained_payload(root, p["hypothesis_context"], model)))
    top = {f.name for f in root.iterdir()}
    allowed = BASE | {"trained.json"}
    summary = dict(
        kind="PRIVATE_MODEL_RESEARCH_CASE_V1",
        state="TRAINED_AWAITING_FEATURES",
        question=QUESTION,
        hypothesis_context=p["hypothesis_context"],
        evidence_kind=model["payload"]["request"]["evidence_kind"],
        model_id=model["model_id"],
        trained_stage_id=trained["stage_id"],
        training_points=p["training_points"],
        declared_training_request=model["payload"]["request"],
        declared_trial_request=core.strict_json(body(root / "trial-request.json")),
        descriptive_rule=SCREEN,
        fixed_policies=list(models.trial.POLICIES),
        decision_stage_id=None,
        origin_id=None,
        journal_id=None,
        completion_stage_id=None,
        finding="NOT_SCORED",
        analysis=None,
        decision="DO_NOT_DEPLOY",
        creation_time_authenticated=False,
        source_origin_authenticated=False,
        external_pin_authentication=False,
        historical_delivery_authenticated=False,
        new_observations=0,
        account_actions_performed=0,
        research_advancement_authorized=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        limitations=list(LIMITS),
    )
    if "decided.json" in top:
        decision = load_marker(root / "decided.json")
        origin = models.verify_origin(root / "origin", decision["payload"]["origin_id"])
        expected = dict(
            kind="PRIVATE_MODEL_DECISION_STAGE_V1",
            trained_stage_id=trained["stage_id"],
            model_id=model["model_id"],
            origin_id=origin["origin_id"],
            journal_id=origin["payload"]["journal_id"],
            features_sha256=core.sha(root / "feature-intake.csv"),
            methods=methods(),
        )
        require(
            design_restore.equivalent(decision["payload"], expected)
            and core.sha(root / "feature-intake.csv") == core.sha(root / "origin/features.csv")
        )
        require(
            origin["payload"]["model_id"] == model["model_id"]
            and body(root / "origin/model.json") == body(root / "model.json")
        )
        c, _, _, _ = models.trial.verify_journal(
            root / "origin/journal", origin["payload"]["journal_id"]
        )
        require(c == models.trial.contract(core.strict_json(body(root / "trial-request.json"))))
        allowed |= {"decided.json", "origin", "feature-intake.csv"}
        summary.update(
            state="DECISIONS_PINNED_AWAITING_MEASUREMENTS",
            decision_stage_id=decision["stage_id"],
            origin_id=origin["origin_id"],
            journal_id=origin["payload"]["journal_id"],
        )
        if "completed.json" in top:
            completed = load_marker(root / "completed.json")
            result = models.verify_score(root / "origin", origin["origin_id"], root / "result")
            require(
                core.sha(root / "measurement-intake.csv") == core.sha(root / "result/labels.csv")
            )
            expected = dict(
                kind="PRIVATE_MODEL_COMPLETED_STAGE_V1",
                decision_stage_id=decision["stage_id"],
                origin_id=origin["origin_id"],
                journal_id=origin["payload"]["journal_id"],
                result_sha256=core.sha(root / "result/result.json"),
                files_sha256={n: h for n, h in before.items() if n != "completed.json"},
                methods=methods(),
            )
            require(design_restore.equivalent(completed["payload"], expected))
            allowed |= {"completed.json", "result", "measurement-intake.csv"}
            complete = all(c["mean_difference_bps"] is not None for c in result["contrasts"])
            screen = (
                "INCOMPLETE_MEASUREMENTS"
                if not complete
                else "DESCRIPTIVE_ALL_CONTRASTS_POSITIVE"
                if all(c["mean_difference_bps"] > 0 for c in result["contrasts"])
                else "DESCRIPTIVE_BENCHMARK_NOT_CLEARED"
            )
            summary.update(
                state="COMPLETED_DESCRIPTIVE" if complete else "COMPLETED_WITH_UNKNOWNS",
                completion_stage_id=completed["stage_id"],
                finding="SYNTHETIC_METHOD_CHECK_ONLY"
                if summary["evidence_kind"] == "synthetic"
                else screen,
                descriptive_screen=screen,
                analysis={
                    k: result[k]
                    for k in (
                        "status",
                        "total_opportunities",
                        "missing_label_rows",
                        "complete_measurement_coverage",
                        "policies",
                        "contrasts",
                    )
                },
            )
    require(top == allowed and before == snapshot(root))
    return summary


def decide(root, expected_stage, features):
    root = private(root)
    r = verify(root)
    require(
        r["state"] == "TRAINED_AWAITING_FEATURES"
        and type(expected_stage) is str
        and expected_stage == r["trained_stage_id"]
    )
    raw = body(features)
    with (root / "feature-intake.csv").open("xb") as stream:
        stream.write(raw)
    contract = models.trial.contract(core.strict_json(body(root / "trial-request.json")))
    origin = models.predict(
        root / "model.json", r["model_id"], contract, root / "feature-intake.csv", root / "origin"
    )
    payload = dict(
        kind="PRIVATE_MODEL_DECISION_STAGE_V1",
        trained_stage_id=r["trained_stage_id"],
        model_id=r["model_id"],
        origin_id=origin["origin_id"],
        journal_id=origin["payload"]["journal_id"],
        features_sha256=core.sha(root / "feature-intake.csv"),
        methods=methods(),
    )
    core.save(root / "decided.json", marker(payload))
    return verify(root)


def score(root, expected_stage, measurements):
    root = private(root)
    r = verify(root)
    require(
        r["state"] == "DECISIONS_PINNED_AWAITING_MEASUREMENTS"
        and type(expected_stage) is str
        and expected_stage == r["decision_stage_id"]
    )
    raw = body(measurements)
    with (root / "measurement-intake.csv").open("xb") as stream:
        stream.write(raw)
    models.score(root / "origin", r["origin_id"], root / "measurement-intake.csv", root / "result")
    payload = dict(
        kind="PRIVATE_MODEL_COMPLETED_STAGE_V1",
        decision_stage_id=r["decision_stage_id"],
        origin_id=r["origin_id"],
        journal_id=r["journal_id"],
        result_sha256=core.sha(root / "result/result.json"),
        files_sha256=snapshot(root),
        methods=methods(),
    )
    core.save(root / "completed.json", marker(payload))
    return verify(root)


def render(r):
    text = (
        "# Private model research case\n\n**"
        + r["state"]
        + " · DO_NOT_DEPLOY**\n\nQuestion: "
        + QUESTION
        + "\n\nHypothesis context: "
        + " ".join(r["hypothesis_context"].split())
        + "\n\nFinding: "
        + r["finding"]
        + ".\n\n"
    )
    for k in (
        "trained_stage_id",
        "model_id",
        "decision_stage_id",
        "origin_id",
        "journal_id",
        "completion_stage_id",
    ):
        text += k + ": `" + str(r[k]) + "`\n\n"
    if r["analysis"] is not None:
        text += "## All fixed policy means\n\n| Policy | Active intents | Unknown utilities | Mean net bps |\n|---|---|---|---|\n"
        for name, p in r["analysis"]["policies"].items():
            text += (
                "| "
                + name
                + " | "
                + str(p["active_intents"])
                + " | "
                + str(p["unknown_utilities"])
                + " | "
                + ("withheld" if p["mean_net_bps"] is None else str(p["mean_net_bps"]))
                + " |\n"
            )
        text += "\n## All fixed paired contrasts\n\n| Candidate | Control | Unknown pairs | Mean difference bps |\n|---|---|---|---|\n"
        for c in r["analysis"]["contrasts"]:
            text += (
                "| "
                + c["candidate"]
                + " | "
                + c["control"]
                + " | "
                + str(c["unknown_pairs"])
                + " | "
                + (
                    "withheld"
                    if c["mean_difference_bps"] is None
                    else str(c["mean_difference_bps"])
                )
                + " |\n"
            )
    text += "\n" + "\n".join("- " + v for v in LIMITS) + "\n"
    return text, brief.html_document(text)


def case_path(root, identifier):
    require(type(identifier) is str and re.fullmatch(r"[0-9a-f]{32}", identifier))
    return private(Path(root) / identifier)


def inventory(root):
    root = private(root)
    if not root.exists():
        return dict(
            cases=[], scope="Private local identifiers only; listing does not verify a case."
        )
    require(root.is_dir())
    entries = list(root.iterdir())
    require(len(entries) <= 100)
    require(
        all(
            p.is_dir() and not p.is_symlink() and re.fullmatch(r"[0-9a-f]{32}", p.name)
            for p in entries
        )
    )
    return dict(
        cases=[dict(case_id=p.name, status="NOT_VERIFIED") for p in sorted(entries)],
        scope="Private local identifiers only; reopen verifies the selected case. No producer resumes automatically.",
    )


def example(phase):
    if phase == "training":
        return dict(
            hypothesis_context="Synthetic method demonstration of fixed local/cross models and shared cost gates",
            training_request=core.strict_json(body(models.EXAMPLE / "request.json")),
            trial_request=core.strict_json(body(models.trial.EXAMPLE / "request.json")),
            training_csv=body(models.EXAMPLE / "training.csv").decode(),
        )
    require(phase in ("features", "measurements"))
    path = (
        models.EXAMPLE / "features.csv"
        if phase == "features"
        else models.trial.EXAMPLE / "labels-complete.csv"
    )
    return dict(
        csv=body(path).decode(),
        evidence_kind="synthetic",
        scope="Invented method fixture only; no empirical conclusion",
    )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="mode", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--context", required=True)
    prep.add_argument("--training-request", required=True, type=Path)
    prep.add_argument("--trial-request", required=True, type=Path)
    prep.add_argument("--training", required=True, type=Path)
    for name in ("decide", "score"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--expected-stage", required=True)
        cmd.add_argument("--input", required=True, type=Path)
    sub.add_parser("verify")
    sub.add_parser("demo")
    for cmd in sub.choices.values():
        cmd.add_argument("--case", type=Path, required=True)
    a = p.parse_args(argv)
    try:
        if a.mode == "demo":
            e = example("training")
            r = prepare(
                a.case,
                e["hypothesis_context"],
                core.encoded(e["training_request"]),
                core.encoded(e["trial_request"]),
                e["training_csv"].encode(),
            )
            r = decide(a.case, r["trained_stage_id"], example("features")["csv"].encode())
            r = score(a.case, r["decision_stage_id"], example("measurements")["csv"].encode())
        elif a.mode == "prepare":
            r = prepare(a.case, a.context, a.training_request, a.trial_request, a.training)
        elif a.mode == "decide":
            r = decide(a.case, a.expected_stage, a.input)
        elif a.mode == "score":
            r = score(a.case, a.expected_stage, a.input)
        else:
            r = verify(a.case)
        print(core.encoded(r).decode(), end="")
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
            "BLOCKED_MODEL_CASE: preserve original files and pins; use a private store outside the repository."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

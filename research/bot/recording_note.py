"""Publish and reproduce the supervised pilot without promoting it to a holdout."""

from pathlib import Path
import zipfile
from html import escape

from research.bot import core, market, recordings

REPORT = core.ROOT / "reports/supervised_forecast_20261201"
ARCHIVE_NAME = "supervised-public-capture-20261201.zip"
TOP_LEVEL = {
    "spool",
    "metadata",
    "capture-plan.json",
    "capture-process.json",
    "collector-config.json",
    "driver.py",
    "recipe-consistency.json",
    "recipe.json",
    "readiness",
    "planning",
    "study-contract",
    "study",
}


def publication(source, out, archive):
    source, out, archive = Path(source), Path(out), Path(archive)
    study = market.verify(source / "study")
    audit = recordings.verify(source / "readiness")
    detail = core.verify_completed(source / "study/evaluation/report")
    plan = core.strict_json((source / "capture-plan.json").read_bytes())
    consistency = core.strict_json((source / "recipe-consistency.json").read_bytes())
    recipe = core.strict_json((source / "recipe.json").read_bytes())
    if (
        audit["status"] != "READY_FOR_EXPLORATORY_PLANNING"
        or study["deployment_authorized"] is not False
    ):
        raise core.StudyError(
            "BLOCKED_INTEGRITY", "Only the audited exploratory result can be published."
        )
    if consistency["recipe_sha256"] != core.sha(source / "recipe.json") or consistency[
        "capture_plan_sha256"
    ] != core.sha(source / "capture-plan.json"):
        raise core.StudyError("BLOCKED_INTEGRITY", "Capture recipe consistency differs.")
    for key in (
        "train_offsets_ms",
        "test_offsets_ms",
        "grid_ms",
        "horizon_ms",
        "lookback_ms",
        "leader_lag_ms",
        "max_quote_age_ms",
        "embargo_ms",
        "metric",
        "inference",
    ):
        if recipe[key] != plan[key]:
            raise core.StudyError(
                "BLOCKED_INTEGRITY",
                "The evaluated recipe differs from the pre-capture numeric settings.",
            )
    if any(
        core.sha(core.ROOT / name) != expected for name, expected in plan["source_sha256"].items()
    ):
        raise core.StudyError(
            "BLOCKED_INTEGRITY", "Estimator source differs from the pre-capture freeze."
        )
    out.mkdir(parents=True, exist_ok=False)
    archive.parent.mkdir(parents=True, exist_ok=True)
    inventory = {}
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as saved:
        for path in sorted(source.rglob("*")):
            relative = path.relative_to(source)
            if not path.is_file() or relative.parts[0] not in TOP_LEVEL:
                continue
            if path.is_symlink():
                raise core.StudyError(
                    "BLOCKED_INTEGRITY", "Archive sources must be regular original files."
                )
            name = "source/" + relative.as_posix()
            inventory[name] = core.sha(path)
            item = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = 0o100644 << 16
            saved.writestr(item, path.read_bytes())
        item = zipfile.ZipInfo("INVENTORY.json", (1980, 1, 1, 0, 0, 0))
        item.compress_type = zipfile.ZIP_DEFLATED
        item.external_attr = 0o100644 << 16
        saved.writestr(item, core.encoded(inventory))
    metrics = detail["metrics"]
    key = detail["primary_metric"]
    loses_zero = metrics["candidate"][key] >= metrics["zero"][key]
    result = dict(
        schema_version=1,
        study_id="supervised-writer-clock-20261201",
        evidence_class="EXPLORATORY_SUPERVISED_CAPTURE",
        decision="DO_NOT_DEPLOY",
        decision_reason="CANDIDATE_FAILS_OBSERVED_ZERO_FORECAST_CONTROL"
        if loses_zero
        else "INDEPENDENT_VALIDATION_AND_EXECUTION_ECONOMICS_UNESTABLISHED",
        model_comparison=study["conclusion"],
        primary_metric=key,
        paired_loss_reduction=detail["paired_loss_reduction"],
        metrics=metrics,
        training_mean_control=study["training_mean_control"],
        uncertainty=detail.get("uncertainty"),
        training_points=study["training_points"],
        evaluation_opportunities=study["evaluation_opportunities"],
        eligible_opportunities=study["eligible_opportunities"],
        capture_seconds=plan["capture_seconds"],
        raw_records=audit["metrics"]["raw_records_scanned"],
        recognized_quotes=audit["metrics"]["recognized_quotes"],
        capture_attempts=1,
        pre_capture_numeric_settings_unchanged=True,
        estimator_sources_unchanged=True,
        independent_utc_accuracy_verified=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        execution_value_computed=False,
        orders_submitted=0,
        archive=dict(
            name=archive.name,
            sha256=core.sha(archive),
            files=len(inventory),
            release_tag="supervised-forecast-20261201-v1",
            download_url="https://github.com/evananann/crypto-exec-lab/releases/download/supervised-forecast-20261201-v1/"
            + archive.name,
        ),
        bindings=dict(
            study_result_sha256=core.sha(source / "study/result.json"),
            forecast_result_sha256=core.sha(source / "study/evaluation/report/result.json"),
            capture_plan_sha256=core.sha(source / "capture-plan.json"),
            renderer_sha256=core.sha(Path(__file__)),
        ),
        limitations=[
            "One six-minute supervised capture; the 130-second evaluation is not a multi-day replication.",
            "The block interval is exploratory and assumes stationarity and adequate dependence capture; neither is independently established.",
            "Twenty-six five-second blocks are not a power calculation or a population guarantee.",
            "Observed relative MAE improvement over a weak local model does not establish absolute forecasting skill or execution value.",
            "Single-writer software availability is causal within the recorder; independent UTC accuracy, physical venue leadership and a qualified always-on host are not established.",
            "The local numeric recipe and estimator hashes were saved before collection, without independent preregistration or a formal enrollment.",
        ],
    )
    core.save(out / "decision.json", result)
    core.save(
        out / "source-inventory.json", dict(archive_sha256=core.sha(archive), files=inventory)
    )
    table = "| Model/control | MAE (bps) | MSE (bps²) |\n| --- | ---: | ---: |\n"
    for name in ("baseline", "candidate", "zero"):
        table += f"| {name} | {metrics[name]['mae_bps']:.8f} | {metrics[name]['mse_bps_squared']:.8f} |\n"
    interval = detail.get("uncertainty", {})
    ci = interval.get("ci_95")
    text = "# Supervised cross-venue forecast pilot — December 1, 2026\n\n"
    text += (
        "**Decision: DO NOT DEPLOY. Exploratory evidence, not a formal holdout conclusion.**\n\n"
    )
    text += "Question: does a fixed lagged Binance return improve a five-second OKX forecast over local OKX information?\n\n"
    text += f"One public-feed capture completed its declared {plan['capture_seconds']}-second duration without a transport fault. Original instrument responses bracket the tape. A fixed recipe, relative training/evaluation windows and estimator source hashes were saved before collection; no capture retry, outcome-based trimming or tuning was used. The fixed ridge comparison trained on {study['training_points']} eligible points and evaluated all {study['eligible_opportunities']}/{study['evaluation_opportunities']} declared opportunities.\n\n"
    text += table + "\n"
    text += f"Baseline minus candidate MAE is **{detail['paired_loss_reduction']:+.8f} bps of forecast loss**. "
    if ci:
        text += f"The exploratory 95% fixed-clock-block interval is [{ci[0]:+.8f}, {ci[1]:+.8f}], using {interval['complete_blocks']} predeclared five-second blocks and seed {interval['settings']['seed']}. "
    text += "This is a conditional comparison, not proof of a population advantage.\n\n"
    text += "The zero-return forecast has lower observed MAE and MSE than either fitted model. The candidate improves an inferior baseline but fails the absolute control. **Do not advance this fitted candidate as a validated forecaster or use it to authorize trading.** No fee-adjusted P&L, execution edge or maker saving was measured.\n\n"
    text += "## Reproduce\n\nDownload the ZIP from the linked GitHub Release, then use the archived inputs and fixed recipe:\n\n"
    text += (
        "```bash\nuv run --frozen python -m research.bot recording-reproduce \\\n  --archive /path/to/"
        + archive.name
        + " --out data/raw/supervised-reproduction\n```\n\n"
    )
    text += (
        "[Source archive]("
        + result["archive"]["download_url"]
        + ") · [Structured decision](decision.json) · [Archive/file hashes](source-inventory.json)\n\n"
    )
    text += "## Limits\n\n" + "\n".join("- " + line for line in result["limitations"]) + "\n\n"
    text += "This pilot is separate from the closed V1 registered study and its frozen inconclusive finding. The existing OKX cash-spot demo records were not used as perpetual forecast observations. No order was submitted.\n"
    (out / "MEMO.md").write_text(text)
    (out / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Supervised forecast pilot</title><main style="font:17px/1.6 system-ui;max-width:1000px;margin:40px auto;padding:20px"><h1>Relative forecast improvement, failed absolute control</h1><p><strong>DO NOT DEPLOY — exploratory pilot.</strong></p><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + '</pre><p><a href="decision.json">Structured decision</a> · <a href="'
        + escape(result["archive"]["download_url"], quote=True)
        + '">Public source archive</a></p></main>'
    )
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir() if p.is_file()})
    return result


def reproduce(archive, out, report=REPORT):
    expected = core.strict_json((Path(report) / "decision.json").read_bytes())
    listed = core.strict_json((Path(report) / "source-inventory.json").read_bytes())
    if core.sha(Path(archive)) != expected["archive"]["sha256"]:
        raise core.StudyError("BLOCKED_INTEGRITY", "Source ZIP differs from the published archive.")
    with zipfile.ZipFile(archive) as saved:
        infos = saved.infolist()
        if (
            len(infos) > 1024
            or len({i.filename for i in infos}) != len(infos)
            or sum(i.file_size for i in infos) > 64_000_000
        ):
            raise core.StudyError(
                "BLOCKED_INTEGRITY", "Archive inventory exceeds bounds or repeats members."
            )
        if set(i.filename for i in infos) != set(listed["files"]) | {"INVENTORY.json"}:
            raise core.StudyError("BLOCKED_INTEGRITY", "Archive contains unexpected members.")
        if core.strict_json(saved.read("INVENTORY.json")) != listed["files"]:
            raise core.StudyError("BLOCKED_INTEGRITY", "Internal archive inventory differs.")
        for info in infos:
            parts = Path(info.filename).parts
            if (
                Path(info.filename).is_absolute()
                or ".." in parts
                or (info.external_attr >> 16) & 0o170000 == 0o120000
            ):
                raise core.StudyError("BLOCKED_INTEGRITY", "Unsafe archive member.")
        out = Path(out)
        out.mkdir(parents=True, exist_ok=False)
        for info in infos:
            target = out / info.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            with saved.open(info) as stream, target.open("xb") as file:
                file.write(stream.read())
            if (
                info.filename != "INVENTORY.json"
                and core.sha(target) != listed["files"][info.filename]
            ):
                raise core.StudyError("BLOCKED_INTEGRITY", "Extracted source hash differs.")
    source = out / "source"
    plan = core.strict_json((source / "capture-plan.json").read_bytes())
    if any(core.sha(core.ROOT / p) != s for p, s in plan["source_sha256"].items()):
        raise core.StudyError(
            "BLOCKED_INTEGRITY",
            "Use the published implementation revision to replay these frozen estimators.",
        )
    audit = recordings.write(source / "spool", source / "metadata", out / "readiness")
    if audit["status"] != "READY_FOR_EXPLORATORY_PLANNING":
        raise core.StudyError("BLOCKED_RECORDING", "Restored original recording did not pass.")
    config = recordings.plan(out / "readiness", source / "recipe.json", out / "planning")
    core.save(out / "protocol.json", market.prepare(config))
    result = market.run(out / "protocol.json", out / "study")
    if result.get("metrics") is None:
        raise core.StudyError("BLOCKED_INTEGRITY", "Restored study did not complete.")
    from research.autolab.native_forecast import assert_close

    assert_close(result["metrics"], expected["metrics"])
    detail = core.verify_completed(out / "study/evaluation/report")
    assert_close(detail["uncertainty"]["ci_95"], expected["uncertainty"]["ci_95"])
    receipt = dict(
        status="REPRODUCED_EXPLORATORY_PILOT",
        new_observations=0,
        metrics=result["metrics"],
        decision=expected["decision"],
        deployment_authorized=False,
    )
    core.save(out / "reproduction.json", receipt)
    return receipt


def verify_note(report=REPORT):
    report = Path(report)
    inventory = core.strict_json((report / "checksums.json").read_bytes())
    if set(inventory) != {"decision.json", "source-inventory.json", "MEMO.md", "index.html"}:
        raise core.StudyError("BLOCKED_INTEGRITY", "Pilot report inventory differs.")
    for name, sha in inventory.items():
        if (report / name).is_symlink() or core.sha(report / name) != sha:
            raise core.StudyError("BLOCKED_INTEGRITY", "Pilot report changed.")
    result = core.strict_json((report / "decision.json").read_bytes())
    if (
        result["decision"] != "DO_NOT_DEPLOY"
        or result["deployment_authorized"]
        or result["formal_conclusion_authorized"]
    ):
        raise core.StudyError(
            "BLOCKED_INTEGRITY", "Exploratory report cannot grant deployment or formal clearance."
        )
    metrics = result["metrics"]
    key = result["primary_metric"]
    from math import isclose

    if not isclose(
        metrics["baseline"][key] - metrics["candidate"][key],
        result["paired_loss_reduction"],
        abs_tol=1e-10,
        rel_tol=0,
    ):
        raise core.StudyError("BLOCKED_INTEGRITY", "Published paired loss arithmetic differs.")
    if (
        result["decision_reason"] == "CANDIDATE_FAILS_OBSERVED_ZERO_FORECAST_CONTROL"
        and metrics["candidate"][key] < metrics["zero"][key]
    ):
        raise core.StudyError("BLOCKED_INTEGRITY", "Published absolute control conclusion differs.")
    return result

"""Frozen recording-to-forecast workflows; no network, orders or study enrollment."""

from bisect import bisect_left
from collections import Counter
import csv
import base64
import gzip
from html import escape
import json
from pathlib import Path

import numpy as np

from research.bot import core, uncertainty
from research.autolab import native_forecast, native_grid
from research.autolab.qualification import input_files
from research.continuous_capture import verify_spool
from research.roadmap import empirical_pipeline

ROOT = core.ROOT
NS = 1_000_000
MAX_RECORDS = 2_000_000
MAX_UNCOMPRESSED = 512_000_000
METHODS = [
    "research/bot/market.py",
    "research/bot/core.py",
    "research/bot/uncertainty.py",
    "research/autolab/native_forecast.py",
    "research/autolab/native_grid.py",
    "research/autolab/qualification.py",
    "research/roadmap/empirical_pipeline.py",
    "research/roadmap/feed_activity.py",
    "research/continuous_capture.py",
    "research/roadmap/public_instruments.py",
]


def calendar(value):
    if not isinstance(value, dict) or set(value) != {"start_ms", "end_ms", "grid_ms"}:
        raise core.StudyError(
            "NEEDS_SPECIFICATION", "Declare a complete train/test clock calendar."
        )
    for k, v in value.items():
        core.number(v, k, 1 if k == "grid_ms" else 0, 10**16, integer=True)
    span = value["end_ms"] - value["start_ms"]
    if span <= 0 or span % value["grid_ms"] or not 1 <= span // value["grid_ms"] <= core.MAX_ROWS:
        raise core.StudyError(
            "NEEDS_SPECIFICATION", "Calendar must contain 1–100000 exact grid points."
        )


def specification(config):
    if (
        not isinstance(config, dict)
        or type(config.get("schema_version")) is not int
        or config["schema_version"] != 1
    ):
        raise core.StudyError(
            "NEEDS_SPECIFICATION", "Market configuration schema_version must be 1."
        )
    if config.get("mode") == "retained_native":
        if set(config) != {"schema_version", "mode", "samples_dir"}:
            raise core.StudyError(
                "UNSUPPORTED_CONTRACT",
                "Retained example cannot change its original design, lags or inference rules.",
            )
    elif config.get("mode") == "sealed_spool":
        if set(config) != {
            "schema_version",
            "mode",
            "spool",
            "metadata",
            "question",
            "train",
            "test",
            "horizon_ms",
            "lookback_ms",
            "leader_lag_ms",
            "max_quote_age_ms",
            "embargo_ms",
            "metric",
            "evidence_kind",
            "inference",
        }:
            raise core.StudyError(
                "NEEDS_SPECIFICATION",
                "Sealed-spool configuration fields differ from the documented schema.",
            )
        core.identify(config["question"], core.FAMILIES[0])
        core.parameters(
            core.FAMILIES[0], dict(metric=config["metric"], horizon_ms=config["horizon_ms"])
        )
        for key in ("train", "test"):
            calendar(config[key])
        for key, low, high in [
            ("lookback_ms", 1, 60000),
            ("leader_lag_ms", 0, 60000),
            ("max_quote_age_ms", 1, 2000),
            ("embargo_ms", config["horizon_ms"], 86400000),
        ]:
            core.number(config[key], key, low, high, integer=True)
        if config["train"]["end_ms"] + config["embargo_ms"] > config["test"]["start_ms"]:
            raise core.StudyError(
                "NEEDS_SPECIFICATION", "Training and evaluation require a nonoverlapping embargo."
            )
        if config["evidence_kind"] not in ("synthetic", "user_supplied"):
            raise core.StudyError(
                "NEEDS_SPECIFICATION", "Explicit synthetic or user_supplied evidence kind required."
            )
        try:
            uncertainty.contract(config["inference"], config["horizon_ms"], config["test"])
        except ValueError as error:
            raise core.StudyError("NEEDS_SPECIFICATION", str(error)) from None
    else:
        raise core.StudyError(
            "UNSUPPORTED_CONTRACT", "Use sealed_spool or the fixed retained_native example."
        )
    return config


def sources(config):
    if config["mode"] == "retained_native":
        folder = Path(config["samples_dir"])
        files = {n: folder / n for n in ("sampling.json", "okx.npz", "binance.npz")}
        for name in ("result.json", "features.npz", "checksums.json"):
            files["published/" + name] = ROOT / "reports/native_forecast_20261130" / name
        files["design"] = native_grid.DESIGN
    else:
        files = input_files(Path(config["spool"]), Path(config["metadata"]))
    if len(files) > 1024 or sum(p.stat().st_size for p in files.values()) > 8_000_000_000:
        raise core.StudyError("BLOCKED_DATA_QUALITY", "Source inventory exceeds budget.")
    result = {}
    for name, path in files.items():
        if path.is_symlink() or not path.is_file():
            raise core.StudyError(
                "BLOCKED_DATA_QUALITY", "Original regular source files are required."
            )
        result[name] = dict(path=str(path.resolve()), sha256=core.sha(path))
    return result


def prepare(config):
    config = dict(specification(config))
    for name in ("samples_dir",) if config["mode"] == "retained_native" else ("spool", "metadata"):
        config[name] = str(Path(config[name]).resolve())
    # Do not read market outcomes or fit models until this contract is saved.
    return dict(
        schema_version=1,
        workflow="market_evidence_bridge",
        config=config,
        sources=sources(config),
        methods={name: core.sha(ROOT / name) for name in METHODS},
        fitting_rule="Spool: fixed ridge lambda=1 with intercept and training-only normalization. No validation selection. Retained native: all four original frozen models; never refit.",
        minimum_training_points=100,
        maximum_records=MAX_RECORDS,
        scope="Exploratory only; a local freeze does not prove an unseen holdout.",
        deployment_authorized=False,
        registered_study_eligible=False,
    )


def validate(protocol):
    if prepare(protocol["config"]) != protocol:
        raise core.StudyError(
            "BLOCKED_INTEGRITY",
            "Recording, metadata, settings or implementation changed after freeze.",
        )


def write_ledger(folder, rows, metadata):
    folder.mkdir(parents=True, exist_ok=False)
    with (folder / "predictions.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=core.FORECAST_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    core.save(folder / "metadata.json", metadata)


def evaluate_ledger(folder, question, metric, horizon, inference=None):
    p = core.prepare(
        question,
        core.FAMILIES[0],
        "csv",
        dict(metric=metric, horizon_ms=horizon),
        folder / "predictions.csv",
        folder / "metadata.json",
        inference,
    )
    core.save(folder / "protocol.json", p)
    return core.run(folder / "protocol.json", folder / "report")


def retained_native(protocol, out):
    """Original sampled native quotes → original features/models → all four ledgers."""
    config = protocol["config"]
    folder, spec = Path(config["samples_dir"]), native_grid.design()
    receipt = core.strict_json((folder / "sampling.json").read_bytes())
    native_forecast.verify_published(ROOT / "reports/native_forecast_20261130")
    original = core.strict_json(
        (ROOT / "reports/native_forecast_20261130/result.json").read_bytes()
    )
    if receipt != original["sampling"]:
        raise core.StudyError(
            "BLOCKED_INTEGRITY",
            "Retained sample receipt differs from the original published source bindings.",
        )
    if receipt["design_sha256"] != native_grid.DESIGN_SHA256 or receipt[
        "implementation_sha256"
    ] != core.sha(Path(native_grid.__file__)):
        raise core.StudyError(
            "BLOCKED_INTEGRITY", "Native sampling design or implementation differs."
        )
    arrays = {}
    import hashlib

    for venue in ("okx", "binance"):
        path = folder / (venue + ".npz")
        item = receipt["venues"][venue]
        if (
            core.sha(path) != item["sample_file_sha256"]
            or item["source_archive_sha256"] != spec["archives"][venue]["sha256"]
        ):
            raise core.StudyError(
                "BLOCKED_INTEGRITY", "Sample/archive bindings differ from the fixed native example."
            )
        with np.load(path, allow_pickle=False) as stored:
            arrays[venue] = stored["samples"]
        if (
            arrays[venue].dtype != native_grid.DTYPE
            or hashlib.sha256(arrays[venue].tobytes()).hexdigest() != item["sample_content_sha256"]
        ):
            raise core.StudyError("BLOCKED_INTEGRITY", "Sample content or schema differs.")
    data = native_forecast.build_features(arrays["okx"], arrays["binance"], spec)
    native_forecast.verify_training_equations(data, spec, original["models"])
    with (out / "native-features.npz").open("xb") as stream:
        np.savez_compressed(stream, **data)
    # No fitting here: this is an explicit replay of already-inspected evidence.
    keys = np.flatnonzero((data["times"] >= data["times"][0] + 16 * 3600000))
    cal = dict(
        start_ms=int(data["times"][keys[0]]), end_ms=int(data["times"][-1]) + 1000, grid_ms=1000
    )
    train = data["eligible"] & (data["phase"] == 1)
    training_end = int(np.max(data["times"][train])) + spec["target_horizon_ms"]
    baseline = native_forecast.predict(original["models"]["local"], data["baseline"])
    cases = []
    for i, lag in enumerate(spec["binance_information_lags_ms"]):
        name = f"local_plus_binance_lag_{lag}"
        candidate = native_forecast.predict(
            original["models"][name], np.column_stack([data["baseline"], data["leader"][i]])
        )
        rows = []
        for j in keys:
            eligible = bool(data["eligible"][j] and data["phase"][j] == 3)
            reason = "native_masks:" + ",".join(
                str(i) for i, mask in enumerate(data["rejection_masks"]) if mask[j]
            )
            row = dict.fromkeys(core.FORECAST_FIELDS, "")
            row.update(
                opportunity_id=f"native-{int(data['times'][j])}",
                decision_time_ms=int(data["times"][j]),
                eligible=int(eligible),
                exclusion_reason="" if eligible else reason,
            )
            if eligible:
                row.update(
                    feature_cutoff_ms=int(data["times"][j]) - 1,
                    baseline_prediction_bps=float(baseline[j]),
                    candidate_prediction_bps=float(candidate[j]),
                    target_bps=float(data["target"][j]),
                )
            rows.append(row)
        meta = dict(
            schema_version=1,
            family=core.FAMILIES[0],
            evidence_kind="user_supplied",
            clock="native_publisher_time_ms",
            instrument="BTC-USDT-SWAP",
            calendar=cal,
            data_end_ms=cal["end_ms"],
            model_training_end_ms=training_end,
            horizon_ms=5000,
            limitations=[
                "Already-inspected 2023-09-01 evidence, original frozen models and all four lags; no new validation or fitting.",
                "Native exchange clocks assume alignment; neither receive-time causality nor physical venue leadership is verified.",
                "Sample bytes and original published arithmetic are checked; original multi-gigabyte archives are not replayed by this command.",
                "Original descriptive-only scope is retained; optional interval requests and winner selection are unsupported.",
            ],
        )
        dest = out / f"lag-{lag}"
        write_ledger(dest, rows, meta)
        report = evaluate_ledger(dest, spec["question"], "mae", 5000)
        if report["conclusion"].startswith("BLOCKED"):
            raise core.StudyError(
                "BLOCKED_INTEGRITY", "Generated native ledger did not pass the bot audit."
            )
        scores = report["metrics"]
        expected = original["phases"]["evaluation"]["metrics"]
        for model, published in [("baseline", "local"), ("candidate", name), ("zero", "zero")]:
            for metric in ("mae_bps", "mse_bps_squared"):
                native_forecast.assert_close(scores[model][metric], expected[published][metric])
        cases.append(
            dict(
                lag_ms=lag,
                evaluation_opportunities=len(rows),
                eligible_opportunities=report["eligible_opportunities"],
                paired_mae_reduction=report["paired_loss_reduction"],
                metrics=scores,
                report=f"lag-{lag}/report/report.html",
            )
        )
    return dict(
        conclusion="INCONCLUSIVE_REUSED_NATIVE_EVIDENCE",
        models_fitted=False,
        new_market_observations=0,
        all_original_lags_retained=True,
        independent_receive_time_verified=False,
        raw_archives_replayed=False,
        cases=cases,
        answer="All four source-backed sampled-quote ledgers reproduce the published forecast metrics. Each candidate worsens MAE and improves MSE on this already-inspected window; no new validation or execution edge is established.",
    )


def bounded_spool(config):
    spool = Path(config["spool"])
    if any(
        not (Path(config["metadata"]) / f"{v}-{r}.json").is_file()
        for v in ("binance", "okx")
        for r in ("before", "after")
    ):
        raise core.StudyError(
            "BLOCKED_INSTRUMENT_METADATA",
            "Original before/after instrument metadata is missing; records cannot be qualified by substituting current specifications.",
        )
    count = size = 0
    connections, closed = {}, set()
    # Bound every compressed input before the inherited verifier decompresses it.
    # Unreferenced segments are also bounded here and rejected by inventory below.
    for path in sorted(spool.glob("*.jsonl.gz")):
        if path.is_symlink() or not path.is_file():
            raise core.StudyError("BLOCKED_DATA_QUALITY", "Regular original segments required.")
        with gzip.open(path, "rb") as stream:
            while raw := stream.readline(2_000_001):
                count += 1
                size += len(raw)
                if len(raw) > 2_000_000 or count > MAX_RECORDS or size > MAX_UNCOMPRESSED:
                    raise core.StudyError(
                        "BLOCKED_DATA_QUALITY", "Decompressed recording budget exceeded."
                    )
                row = core.strict_json(raw)
                if row.get("kind") == "wire":
                    core.strict_json(base64.b64decode(row["payload"], validate=True))
                feed, connection = row["feed"], row["connection_id"]
                if feed not in ("binance-bbo", "okx-bbo") or row["kind"] not in (
                    "wire",
                    "connection_open",
                    "connection_close",
                ):
                    raise core.StudyError(
                        "BLOCKED_RECORDING", "Unexpected feed or transport record."
                    )
                if feed in connections and connections[feed] != connection:
                    raise core.StudyError(
                        "BLOCKED_RECORDING",
                        "Connection replacement requires a separate study; no stitching.",
                    )
                connections[feed] = connection
                if row["kind"] == "connection_close":
                    closed.add(feed)
                if row["kind"] == "wire" and feed in closed:
                    raise core.StudyError(
                        "BLOCKED_RECORDING", "Wire record after connection close."
                    )
    inventory = verify_spool(spool)
    segments = inventory["verified_segments"]
    if (
        inventory["integrity_state"] != "verified"
        or inventory["pending_session_status"]
        or inventory["reported_capture_faults"]
        or len({s["session_id"] for s in segments}) != 1
    ):
        raise core.StudyError(
            "BLOCKED_RECORDING",
            "A single sealed, fault-free capture is required; incomplete or mixed attempts are not merged.",
        )
    return empirical_pipeline.load_session(spool, Path(config["metadata"]), max_records=MAX_RECORDS)


class Features:
    def __init__(self, books, config):
        self.books, self.config = books, config
        self.keys = {v: [b.available_ns for b in rows] for v, rows in books.items()}

    def at(self, venue, ms):
        ns = ms * NS
        keys = self.keys[venue]
        i = bisect_left(keys, ns) - 1
        if i < 0 or ns > keys[-1]:
            return None
        book = self.books[venue][i]
        return book if 0 < ns - book.available_ns <= self.config["max_quote_age_ms"] * NS else None

    def point(self, t):
        c = self.config
        local = self.at("okx", t)
        old = self.at("okx", t - c["lookback_ms"])
        leader = self.at("binance", t - c["leader_lag_ms"])
        previous = self.at("binance", t - c["leader_lag_ms"] - c["lookback_ms"])
        target = self.at("okx", t + c["horizon_ms"])
        quotes = [local, old, leader, previous, target]
        names = ["local_current", "local_lookback", "leader_current", "leader_lookback", "target"]
        reasons = [name + "_unavailable" for name, quote in zip(names, quotes) if quote is None]
        if not reasons and (
            local.session != old.session
            or local.session != target.session
            or leader.session != previous.session
        ):
            reasons.append("connection_boundary")
        trace = {
            name: None
            if quote is None
            else dict(
                available_ns=quote.available_ns,
                segment_sha256=quote.segment_sha256,
                raw_line_1based=quote.raw_line_1based,
                uncompressed_byte_offset=quote.uncompressed_byte_offset,
            )
            for name, quote in zip(names, quotes)
        }
        if reasons:
            return None, "|".join(reasons), trace
        baseline = [
            float(10000 * (local.mid / old.mid - 1)),
            float(10000 * (local.ask - local.bid) / local.mid),
        ]
        candidate = baseline + [float(10000 * (leader.mid / previous.mid - 1))]
        target_return = float(10000 * (target.mid / local.mid - 1))
        return (
            (
                baseline,
                candidate,
                target_return,
                (max(b.available_ns for b in quotes[:4]) + NS - 1) // NS,
            ),
            "",
            trace,
        )


def spool_study(protocol, out):
    c = protocol["config"]
    books, receipt = bounded_spool(c)
    core.save(out / "recording-audit.json", receipt)
    features = Features(books, c)
    train, training_reasons = [], Counter()
    with (out / "training-trace.jsonl").open("x") as audit:
        for t in range(c["train"]["start_ms"], c["train"]["end_ms"], c["train"]["grid_ms"]):
            point, reason, trace = features.point(t)
            if t + c["horizon_ms"] + c["embargo_ms"] >= c["train"]["end_ms"]:
                point, reason = None, "training_endpoint_embargo"
            audit.write(
                json.dumps(dict(decision_time_ms=t, reason=reason, source_quotes=trace)) + "\n"
            )
            if point is None:
                training_reasons[reason] += 1
            else:
                train.append((t, point))
    if len(train) < protocol["minimum_training_points"]:
        raise core.StudyError(
            "BLOCKED_INSUFFICIENT_TRAINING",
            "Fewer than 100 eligible training points; no fitting or test evaluation performed.",
        )
    y = np.array([p[2] for _, p in train])
    models = {
        name: native_forecast.fit(np.array([p[index] for _, p in train]), y, penalty=1.0)
        for index, name in enumerate(("baseline", "candidate"))
    }
    core.save(
        out / "models.json",
        dict(
            models=models,
            training_points=len(train),
            training_rejections=dict(training_reasons),
            training_label_end_ms=max(t + c["horizon_ms"] for t, _ in train),
            training_mean_target_bps=float(np.mean(y)),
            estimator="Training-standardized ridge lambda=1; unpenalized intercept",
        ),
    )
    # Fitting has ended before we compute any test features or labels.
    rows, eligible_targets = [], []
    with (out / "evaluation-trace.jsonl").open("x") as audit:
        for t in range(c["test"]["start_ms"], c["test"]["end_ms"], c["test"]["grid_ms"]):
            point, reason, trace = features.point(t)
            audit.write(
                json.dumps(dict(decision_time_ms=t, reason=reason, source_quotes=trace)) + "\n"
            )
            row = dict.fromkeys(core.FORECAST_FIELDS, "")
            row.update(
                opportunity_id=f"writer-{t}",
                decision_time_ms=t,
                eligible=int(point is not None),
                exclusion_reason=reason,
            )
            if point is not None:
                b, x, target, cutoff = point
                row.update(
                    feature_cutoff_ms=cutoff,
                    baseline_prediction_bps=float(
                        native_forecast.predict(models["baseline"], np.array([b]))[0]
                    ),
                    candidate_prediction_bps=float(
                        native_forecast.predict(models["candidate"], np.array([x]))[0]
                    ),
                    target_bps=target,
                )
                eligible_targets.append(target)
            rows.append(row)
    metadata = dict(
        schema_version=1,
        family=core.FAMILIES[0],
        evidence_kind=c["evidence_kind"],
        clock="synthetic_time_ms"
        if c["evidence_kind"] == "synthetic"
        else "recorded_writer_time_ms",
        instrument="BTC-USDT-SWAP",
        calendar=c["test"],
        data_end_ms=receipt["end_ns"] // NS,
        model_training_end_ms=max(t + c["horizon_ms"] for t, _ in train),
        horizon_ms=c["horizon_ms"],
        limitations=[
            "Recorded single-writer availability is used conservatively after receipt; independent UTC accuracy and physical venue leadership are not verified.",
            "Raw segment and instrument metadata hashes plus source-line pointers are retained; checksums do not authenticate exchange responses.",
            "A fixed ridge comparison fitted on training only; test eligibility is retrospective and requires both venues and the future target.",
            "No execution, fill simulation, profitability, model selection or prospective enrollment. See parent models.json for training provenance.",
        ],
    )
    folder = out / "evaluation"
    write_ledger(folder, rows, metadata)
    report = evaluate_ledger(folder, c["question"], c["metric"], c["horizon_ms"], c["inference"])
    if report["conclusion"].startswith("BLOCKED"):
        raise core.StudyError(
            "BLOCKED_LEDGER",
            "Generated evaluation ledger failed validation; inspect its retained report.",
        )
    control = (
        native_forecast.metrics(
            np.array(eligible_targets), np.full(len(eligible_targets), np.mean(y))
        )
        if eligible_targets
        else None
    )
    return dict(
        conclusion=report["conclusion"],
        answer=report["answer"],
        models_fitted=True,
        model_sha256=core.sha(out / "models.json"),
        training_points=len(train),
        evaluation_opportunities=len(rows),
        eligible_opportunities=report["eligible_opportunities"],
        training_mean_control=control,
        metrics=report["metrics"],
        report="evaluation/report/report.html",
        recording_mechanics_checked=True,
        independent_receive_time_verified=False,
    )


def run(protocol_path, out):
    if (
        Path(protocol_path).is_symlink()
        or not 0 < Path(protocol_path).stat().st_size <= core.MAX_BYTES
    ):
        raise core.StudyError("BLOCKED_INTEGRITY", "A bounded regular market protocol is required.")
    protocol = core.strict_json(Path(protocol_path).read_bytes())
    if not isinstance(protocol, dict):
        raise core.StudyError("BLOCKED_INTEGRITY", "Market protocol must be an object.")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "protocol.json", protocol)
    core.save(out / "started.json", dict(protocol_sha256=core.sha(Path(protocol_path))))
    result = dict(
        schema_version=1,
        workflow="market_evidence_bridge",
        protocol_sha256=core.sha(out / "protocol.json"),
        deployment_authorized=False,
        registered_study_eligible=False,
        formal_conclusion_authorized=False,
        scope="SYNTHETIC PIPELINE DEMONSTRATION; no market evidence"
        if protocol.get("config", {}).get("evidence_kind") == "synthetic"
        else "Exploratory workflow; local freeze is not proof of untouched data or a formal holdout.",
    )
    try:
        validate(protocol)
        result.update(
            retained_native(protocol, out)
            if protocol["config"]["mode"] == "retained_native"
            else spool_study(protocol, out)
        )
        validate(protocol)
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError) as error:
        result.update(
            conclusion=error.code
            if isinstance(error, core.StudyError) and error.code.startswith("BLOCKED")
            else "BLOCKED_RECORDING",
            answer=str(error)
            if isinstance(error, core.StudyError)
            else "Source mechanics, metadata or schema did not qualify. Original timestamps are not repaired; no valid research conclusion is produced.",
        )
    core.save(out / "result.json", result)
    links = (
        [case["report"] for case in result["cases"]]
        if "cases" in result
        else [result["report"]]
        if "report" in result
        else []
    )
    (out / "report.md").write_text(
        "# Market evidence workflow\n\n"
        + result["conclusion"]
        + "\n\n"
        + result["answer"]
        + "\n\n"
        + result["scope"]
        + "\n\n"
        + "\n".join(f"- [Forecast report]({p})" for p in links)
        + "\n"
    )
    (out / "report.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Market evidence workflow</title><main style="font:17px/1.6 system-ui;max-width:1000px;margin:40px auto;padding:24px"><h1>'
        + escape(result["conclusion"])
        + "</h1><p>"
        + escape(result["answer"])
        + "</p><p>"
        + escape(result["scope"])
        + "</p>"
        + "".join(
            '<p><a href="' + escape(p, quote=True) + '">Open forecast report</a></p>' for p in links
        )
        + '<details><summary>Full workflow record</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(json.dumps(result, indent=2))
        + "</pre></details></main>"
    )
    core.save(
        out / "checksums.json",
        {str(p.relative_to(out)): core.sha(p) for p in sorted(out.rglob("*")) if p.is_file()},
    )
    return result


def verify(out):
    """Check the complete saved inventory and current bindings, without refitting."""
    out = Path(out)
    inventory = core.strict_json((out / "checksums.json").read_bytes())
    required = {"protocol.json", "started.json", "result.json", "report.md", "report.html"}
    actual = {
        str(p.relative_to(out))
        for p in out.rglob("*")
        if p.is_file() and p != out / "checksums.json"
    }
    if (
        not isinstance(inventory, dict)
        or not required <= set(inventory)
        or set(inventory) != actual
    ):
        raise core.StudyError(
            "BLOCKED_INTEGRITY", "Market report inventory is incomplete or changed."
        )
    for name, expected in inventory.items():
        relative = Path(name)
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or (out / relative).is_symlink()
            or core.sha(out / relative) != expected
        ):
            raise core.StudyError(
                "BLOCKED_INTEGRITY", "Market report bytes differ from the completion inventory."
            )
    protocol = core.strict_json((out / "protocol.json").read_bytes())
    validate(protocol)
    result = core.strict_json((out / "result.json").read_bytes())
    started = core.strict_json((out / "started.json").read_bytes())
    if (
        result["protocol_sha256"] != core.sha(out / "protocol.json")
        or started["protocol_sha256"] != result["protocol_sha256"]
        or result["deployment_authorized"] is not False
    ):
        raise core.StudyError("BLOCKED_INTEGRITY", "Market report provenance differs.")
    return result

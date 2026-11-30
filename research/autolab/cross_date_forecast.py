"""Frozen-model chronological replication; no fitting, tuning or order execution."""

import argparse
from copy import deepcopy
from datetime import date
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile
import zipfile

import numpy as np

from research.autolab import native_forecast as engine, native_grid
from research.autolab.native_book_inspection import BudgetReader
from research.autolab.qualification import digest
from research.autolab.replication_sources import ROOT, PLAN_SHA, plan, profile_gate
from research.autolab.reversal_depth import save

SOURCES = ROOT / "research/historical/cross_date_sources_v1.json"


def day_design(day):
    spec = deepcopy(native_grid.design())
    spec["data_day_utc"] = day
    spec["splits_utc_hours"] = {"replication": [0, 24]}
    return spec


def frozen_models():
    spec = plan()
    engine.verify_published(ROOT / "reports/native_forecast_20261130")
    original = json.loads((ROOT / spec["frozen_model_result"]).read_bytes())
    features = engine.load_features(ROOT / spec["frozen_training_features"])
    train = features["eligible"] & (features["phase"] == 1)
    return original["models"], float(np.mean(features["target"][train]))


def verify_committed_sources(commit):
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("exact source-identity commit required")
    rel = str(SOURCES.relative_to(ROOT))
    committed = subprocess.run(
        ["git", "show", f"{commit}:{rel}"], cwd=ROOT, check=True, capture_output=True
    ).stdout
    if committed != SOURCES.read_bytes():
        raise ValueError("source identities differ from supplied pre-evaluation commit")
    value = json.loads(committed)
    if value["plan_sha256"] != PLAN_SHA or set(value["dates"]) != set(plan()["dates_utc"]):
        raise ValueError("complete fixed date membership required")
    validate_source_manifest(value)
    return value


def validate_source_manifest(value):
    if value["plan_sha256"] != PLAN_SHA or set(value["dates"]) != set(plan()["dates_utc"]):
        raise ValueError("complete fixed date membership required")
    for day, entry in value["dates"].items():
        if set(entry["archives"]) != {"okx", "binance"}:
            raise ValueError("both exact source identities required")
        failures = []
        for venue, source in entry["archives"].items():
            expected_name = (
                f"BTCUSDT-bookTicker-{day}.zip"
                if venue == "binance"
                else f"BTC-USDT-SWAP-L2orderbook-400lv-{day}.tar.gz"
            )
            if source["filename"] != expected_name or not re.fullmatch(
                "[0-9a-f]{64}", source["sha256"]
            ):
                raise ValueError("source filename or hash changed")
            if "inspection" in source:
                report = source["inspection"]
                if report["archive_sha256"] != source["sha256"] or report["day_utc"] != day:
                    raise ValueError("source profile binding differs")
                try:
                    profile_gate(venue, report)
                except ValueError:
                    failures.append(venue + "_STRUCTURE_GATE_FAILED")
            elif venue == "okx" and "initial_row_utf8" in source:
                raw = source["initial_row_utf8"].encode()
                if hashlib.sha256(raw).hexdigest() != source["initial_row_sha256"]:
                    raise ValueError("initial-row witness changed")
                first = json.loads(raw)
                if first["instId"] != "BTC-USDT-SWAP" or first["action"] == "snapshot":
                    raise ValueError("no witnessed snapshot-initialization failure")
                failures.append("okx_INITIAL_SNAPSHOT_MISSING")
            else:
                raise ValueError("missing source scan without failure witness")
        if failures:
            if entry["status"] != "BLOCKED_SOURCE_PROFILE" or entry["gate_failures"] != failures:
                raise ValueError("source failure cannot be silently dropped")
        elif entry["status"] != "SOURCE_STRUCTURE_PASSED":
            raise ValueError("valid source cannot be marked blocked without evidence")


def blocked_result(day, entry):
    if entry["status"] != "BLOCKED_SOURCE_PROFILE":
        raise ValueError("source was not blocked")
    return dict(
        day_utc=day,
        status="BLOCKED_SOURCE_PROFILE",
        calendar_points=86400,
        eligible_points=None,
        evaluated_points=0,
        gate_failures=entry["gate_failures"],
        note="No features, forecasts or losses computed for this date. No date replacement.",
        plan_sha256=PLAN_SHA,
        source_manifest_sha256=digest(SOURCES),
        implementation_sha256=digest(Path(__file__)),
    )


def sample_day(day, directory, out, identities, source_commit):
    """Second raw pass must reproduce the precommitted complete member profile."""
    if identities["status"] != "SOURCE_STRUCTURE_PASSED":
        raise ValueError("cannot sample a source-blocked date")
    spec = day_design(day)
    _, grids = native_grid.query_grids(spec)
    out.mkdir(parents=True, exist_ok=False)
    result = {}
    for venue in ("okx", "binance"):
        source = identities["archives"][venue]
        path = directory / source["filename"]
        if path.name != source["filename"] or digest(path) != source["sha256"]:
            raise ValueError("original source differs before replay")
        if venue == "okx":
            with gzip.open(path, "rb") as decoded:
                budget = BudgetReader(decoded)
                with tarfile.open(fileobj=budget, mode="r|") as archive:
                    members = 0
                    for member in archive:
                        members += 1
                        if (
                            members != 1
                            or not member.isfile()
                            or member.name != path.name.removesuffix(".tar.gz") + ".data"
                        ):
                            raise ValueError("wrong native member")
                        with archive.extractfile(member) as stream:
                            data, audit = native_grid.sample_okx(stream, grids[venue])
                while budget.read(1024 * 1024):
                    pass
        else:
            with zipfile.ZipFile(path) as archive:
                items = archive.infolist()
                if len(items) != 1 or items[0].filename != path.name.removesuffix(".zip") + ".csv":
                    raise ValueError("wrong native member")
                with archive.open(items[0]) as stream:
                    data, audit = native_grid.sample_binance(stream, grids[venue])
        expected = source["inspection"]["inspection"]
        if (
            audit["records"] != expected["counts"]["records"]
            or audit["member_bytes"] != expected["native_member_bytes"]
            or audit["member_sha256"] != expected["native_member_sha256"]
            or digest(path) != source["sha256"]
        ):
            raise ValueError("complete raw member identity differs after replay")
        target = out / (venue + ".npz")
        with target.open("xb") as stream:
            np.savez_compressed(stream, samples=data)
        result[venue] = dict(
            source_archive_sha256=source["sha256"],
            sample_sha256=digest(target),
            content_sha256=hashlib.sha256(data.tobytes()).hexdigest(),
            audit=audit,
        )
    receipt = dict(
        day_utc=day,
        source_identity_commit=source_commit,
        source_manifest_sha256=digest(SOURCES),
        plan_sha256=PLAN_SHA,
        implementation_sha256=digest(Path(__file__)),
        venues=result,
    )
    save(out / "sampling.json", receipt)
    return receipt


def feature_gate(day, data):
    times, _ = native_grid.query_grids(day_design(day))
    n = len(times)
    if not np.array_equal(data["times"], times):
        raise ValueError("feature calendar date/grid changed")
    shapes = {
        "baseline": (n, 3),
        "leader": (4, n, 2),
        "target": (n,),
        "eligible": (n,),
        "phase": (n,),
        "rejection_masks": (17, n),
        "rejection_names": (17,),
    }
    if any(data[k].shape != shape for k, shape in shapes.items()):
        raise ValueError("feature dimensions changed")
    if data["eligible"].dtype != bool or data["rejection_masks"].dtype != bool:
        raise ValueError("boolean eligibility and reasons required")
    if len(set(data["rejection_names"])) != 17:
        raise ValueError("unique rejection reasons required")
    if not np.array_equal(data["eligible"], ~np.any(data["rejection_masks"], axis=0)):
        raise ValueError("eligibility differs from rejection masks")
    for k in ("baseline", "leader", "target"):
        if not np.all(np.isfinite(data[k])):
            raise ValueError("non-finite features or targets")
    boundary = (times < times[0] + 6000) | (times + 10000 >= times[0] + 86400000)
    if not np.array_equal(data["phase"], (~boundary).astype(np.int8)):
        raise ValueError("replication boundary changed")
    where = list(data["rejection_names"]).index("split_boundary_or_embargo")
    if not np.array_equal(data["rejection_masks"][where], boundary):
        raise ValueError("boundary rejection reason differs")


def score_day(data, models, training_mean, minimum):
    mask = data["eligible"]
    result = dict(
        calendar_points=len(mask),
        eligible_points=int(np.sum(mask)),
        rejection_counts={
            str(n): int(np.sum(m)) for n, m in zip(data["rejection_names"], data["rejection_masks"])
        },
        status="BLOCKED_INSUFFICIENT_COMMON_SUPPORT",
    )
    if result["eligible_points"] < minimum:
        return result
    xs = {"local": data["baseline"]}
    for i, lag in enumerate(native_grid.design()["binance_information_lags_ms"]):
        xs[f"local_plus_binance_lag_{lag}"] = np.column_stack([data["baseline"], data["leader"][i]])
    if set(xs) != set(models):
        raise ValueError("fixed model membership changed")
    predictions = {n: engine.predict(models[n], x) for n, x in xs.items()}
    predictions.update(zero=np.zeros(len(mask)), training_mean=np.full(len(mask), training_mean))

    def losses(selected):
        if not np.any(selected):
            return dict(count=0)
        scores = {
            n: engine.metrics(data["target"][selected], p[selected]) for n, p in predictions.items()
        }
        paired = {
            n: {
                metric: scores["local"][metric] - scores[n][metric]
                for metric in ("mae_bps", "mse_bps_squared")
            }
            for n in xs
            if n != "local"
        }
        return dict(count=int(np.sum(selected)), metrics=scores, paired_improvement=paired)

    result.update(status="DESCRIPTIVE_ONLY", losses=losses(mask), hourly={})
    hours = (data["times"] - data["times"][0]) // 3600000
    for hour in range(24):
        result["hourly"][str(hour)] = losses(mask & (hours == hour))
    return result


def aggregate(by_day, spec):
    if set(by_day) != set(spec["dates_utc"]):
        raise ValueError("must retain every fixed date")
    result = dict(
        status="BLOCKED_INCOMPLETE_REPLICATION",
        required_dates=spec["dates_utc"],
        deployment_authorized=False,
        execution_value_computed=False,
        statistical_inference_performed=False,
    )
    if any(v["status"] != "DESCRIPTIVE_ONLY" for v in by_day.values()):
        return result
    names = list(by_day[spec["dates_utc"][0]]["losses"]["metrics"])
    scores = {
        n: {
            m: float(np.mean([by_day[d]["losses"]["metrics"][n][m] for d in spec["dates_utc"]]))
            for m in ("mae_bps", "mse_bps_squared")
        }
        for n in names
    }
    result.update(
        status="DESCRIPTIVE_ONLY",
        equal_date_metrics=scores,
        eligible_points=sum(v["eligible_points"] for v in by_day.values()),
        paired_improvement={
            n: {m: scores["local"][m] - scores[n][m] for m in ("mae_bps", "mse_bps_squared")}
            for n in names
            if n.startswith("local_plus_")
        },
    )
    return result


def evaluate_date(day, samples, out):
    spec = plan()
    if day not in spec["dates_utc"]:
        raise ValueError("date not declared")
    receipt = json.loads((samples / "sampling.json").read_bytes())
    if (
        receipt["implementation_sha256"] != digest(Path(__file__))
        or receipt["day_utc"] != day
        or receipt["source_manifest_sha256"] != digest(SOURCES)
        or receipt["plan_sha256"] != PLAN_SHA
    ):
        raise ValueError("sampling bindings changed")
    verify_committed_sources(receipt["source_identity_commit"])
    arrays = {}
    for venue in ("okx", "binance"):
        path = samples / (venue + ".npz")
        if digest(path) != receipt["venues"][venue]["sample_sha256"]:
            raise ValueError("sample bytes changed")
        with np.load(path, allow_pickle=False) as loaded:
            arrays[venue] = loaded["samples"]
        if (
            hashlib.sha256(arrays[venue].tobytes()).hexdigest()
            != receipt["venues"][venue]["content_sha256"]
        ):
            raise ValueError("sample content changed")
    data = engine.build_features(arrays["okx"], arrays["binance"], day_design(day))
    feature_gate(day, data)
    out.mkdir(parents=True, exist_ok=False)
    with (out / "features.npz").open("xb") as stream:
        np.savez_compressed(stream, **data)
    models, mean = frozen_models()
    result = score_day(data, models, mean, spec["minimum_eligible_per_date"])
    result.update(
        day_utc=day,
        feature_sha256=digest(out / "features.npz"),
        sampling=receipt,
        implementation_sha256=digest(Path(__file__)),
        plan_sha256=PLAN_SHA,
        original_training_mean_bps=mean,
        model_result_sha256=spec["frozen_model_result_sha256"],
    )
    save(out / "result.json", result)
    return result


def verify_published(folder):
    spec = plan()
    models, mean = frozen_models()
    by_day = {}
    identities = json.loads(SOURCES.read_bytes())
    if identities["plan_sha256"] != PLAN_SHA or set(identities["dates"]) != set(spec["dates_utc"]):
        raise ValueError("source identity date membership changed")
    validate_source_manifest(identities)
    for day in spec["dates_utc"]:
        result = json.loads((folder / (day + "-result.json")).read_bytes())
        if identities["dates"][day]["status"] == "BLOCKED_SOURCE_PROFILE":
            engine.assert_close(result, blocked_result(day, identities["dates"][day]))
            if (folder / (day + "-features.npz")).exists():
                raise ValueError("blocked date cannot contain an evaluated feature artifact")
            by_day[day] = result
            continue
        path = folder / (day + "-features.npz")
        if (
            result["feature_sha256"] != digest(path)
            or result["implementation_sha256"] != digest(Path(__file__))
            or result["plan_sha256"] != PLAN_SHA
            or result["model_result_sha256"] != spec["frozen_model_result_sha256"]
        ):
            raise ValueError("published replication binding changed")
        if (
            result["day_utc"] != day
            or result["sampling"]["source_manifest_sha256"] != digest(SOURCES)
            or result["sampling"]["implementation_sha256"] != digest(Path(__file__))
        ):
            raise ValueError("replication provenance changed")
        for venue, source in identities["dates"][day]["archives"].items():
            profile_gate(venue, source["inspection"])
            audit = result["sampling"]["venues"][venue]["audit"]
            expected = source["inspection"]["inspection"]
            if (
                audit["member_sha256"] != expected["native_member_sha256"]
                or audit["member_bytes"] != expected["native_member_bytes"]
                or audit["records"] != expected["counts"]["records"]
                or result["sampling"]["venues"][venue]["source_archive_sha256"] != source["sha256"]
            ):
                raise ValueError("published raw profile differs")
        engine.assert_close(result["original_training_mean_bps"], mean)
        data = engine.load_features(path)
        feature_gate(day, data)
        fresh = score_day(data, models, mean, spec["minimum_eligible_per_date"])
        for k, v in fresh.items():
            engine.assert_close(v, result[k])
        by_day[day] = result
    summary = json.loads((folder / "summary.json").read_bytes())
    engine.assert_close(aggregate(by_day, spec), summary)
    return dict(
        status=summary["status"],
        dates_verified=len(by_day),
        arithmetic_verified=True,
        models_refitted=False,
        raw_archives_replayed=False,
        execution_value_computed=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["sample", "evaluate", "verify"])
    parser.add_argument("--day", type=date.fromisoformat)
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source-commit")
    args = parser.parse_args()
    if args.action == "verify":
        print(json.dumps(verify_published(args.out), sort_keys=True))
    else:
        if not args.day or not args.directory:
            parser.error("--day and --directory required")
        day = str(args.day)
        if day not in plan()["dates_utc"]:
            parser.error("date not declared")
        if args.action == "sample":
            manifest = verify_committed_sources(args.source_commit or "")
            sample_day(day, args.directory, args.out, manifest["dates"][day], args.source_commit)
        else:
            evaluate_date(day, args.directory, args.out)

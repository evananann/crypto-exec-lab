"""Post-hoc loss attribution with training-only cutoffs and frozen forecasts."""

import argparse
import json
from pathlib import Path
import shutil

import numpy as np

from research.autolab import cross_date_forecast as cross, native_forecast as engine
from research.autolab.qualification import digest
from research.autolab.reversal_depth import save

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / "research/historical/error_attribution_v1.json"
PROTOCOL_SHA = "5603c821faa639583fe49c76ae40f5e0731a2d7494ef800955cbfd8dcfd3fa51"
ORIGINAL = ROOT / "reports/native_forecast_20261130"
REPLICATION = ROOT / "reports/cross_date_forecast_20261130"
BINS = ("ordinary", "large", "extreme")


def protocol():
    if digest(PROTOCOL) != PROTOCOL_SHA:
        raise ValueError("attribution protocol changed")
    value = json.loads(PROTOCOL.read_bytes())
    for name, expected in value["input_sha256"].items():
        if digest(ROOT / name) != expected:
            raise ValueError("bound attribution input changed")
    return value


def cutoffs(data):
    mask = data["eligible"] & (data["phase"] == 1)
    y = np.asarray(data["target"][mask], dtype=float)
    if len(y) == 0 or not np.all(np.isfinite(y)):
        raise ValueError("finite eligible training targets required")
    values = np.quantile(np.abs(y), [0.9, 0.99], method="linear")
    return dict(training_points=len(y), p90_bps=float(values[0]), p99_bps=float(values[1]))


def attribute(y, predictions, edges):
    y = np.asarray(y, dtype=float)
    if y.ndim != 1 or len(y) == 0 or not np.all(np.isfinite(y)):
        raise ValueError("nonempty finite target vector required")
    edges = np.asarray(edges, dtype=float)
    if edges.shape != (2,) or not np.all(np.isfinite(edges)) or not 0 <= edges[0] <= edges[1]:
        raise ValueError("ordered nonnegative cutoffs required")
    if not {"local", "zero", "training_mean"} <= set(predictions):
        raise ValueError("local and controls required")
    preds = {n: np.asarray(p, dtype=float) for n, p in predictions.items()}
    if any(p.shape != y.shape or not np.all(np.isfinite(p)) for p in preds.values()):
        raise ValueError("aligned finite predictions required")
    n = len(y)
    ids = np.searchsorted(edges, np.abs(y), side="left")
    errors = {name: np.abs(p - y) for name, p in preds.items()}
    result = dict(
        points=n,
        overall={name: engine.metrics(y, p) for name, p in preds.items()},
        groups={},
        comparisons={},
    )
    for i, name in enumerate(BINS):
        selected = ids == i
        count = int(np.sum(selected))
        group = dict(points=count, share=count / n, models={})
        for policy, error in errors.items():
            abs_sum = float(np.sum(error[selected]))
            squared_sum = float(np.sum(error[selected] ** 2))
            group["models"][policy] = dict(
                mae_bps=None if count == 0 else abs_sum / count,
                mse_bps_squared=None if count == 0 else squared_sum / count,
                mae_contribution_bps=abs_sum / n,
                mse_contribution_bps_squared=squared_sum / n,
            )
        result["groups"][name] = group
    pairs = [
        (name, ref)
        for name in preds
        if name.startswith("local_plus_binance_lag_")
        for ref in ("local", "zero")
    ]
    pairs += [("local", "zero"), ("training_mean", "zero")]
    for candidate, reference in pairs:
        absolute = errors[reference] - errors[candidate]
        squared = errors[reference] ** 2 - errors[candidate] ** 2
        adjustment = preds[candidate] - preds[reference]
        alignment = 2 * adjustment * (y - preds[reference])
        penalty = adjustment**2
        overall = dict(
            mae_improvement_bps=float(np.mean(absolute)),
            mse_improvement_bps_squared=float(np.mean(squared)),
        )
        comparison = dict(candidate=candidate, reference=reference, overall=overall, groups={})
        for i, name in enumerate(BINS):
            selected = ids == i
            a, s = absolute[selected], squared[selected]
            comparison["groups"][name] = dict(
                points=int(np.sum(selected)),
                improved_points=int(np.sum(a > 0)),
                worsened_points=int(np.sum(a < 0)),
                tied_points=int(np.sum(a == 0)),
                mae_contribution_bps=float(np.sum(a) / n),
                mse_contribution_bps_squared=float(np.sum(s) / n),
                mae_gross_improvement_bps=float(np.sum(np.maximum(a, 0)) / n),
                mae_gross_harm_bps=float(np.sum(np.maximum(-a, 0)) / n),
                mse_gross_improvement_bps_squared=float(np.sum(np.maximum(s, 0)) / n),
                mse_gross_harm_bps_squared=float(np.sum(np.maximum(-s, 0)) / n),
                mse_alignment_contribution_bps_squared=float(np.sum(alignment[selected]) / n),
                mse_adjustment_penalty_bps_squared=float(np.sum(penalty[selected]) / n),
            )
        result["comparisons"][candidate + "_vs_" + reference] = comparison
    conserve(result)
    return result


def conserve(result):
    """Check weights, additive losses and the independent squared-loss identity."""
    groups = list(result["groups"].values())
    if sum(g["points"] for g in groups) != result["points"]:
        raise ValueError("bin counts do not conserve the full opportunity set")
    engine.assert_close(sum(g["share"] for g in groups), 1.0)
    for name, metrics in result["overall"].items():
        for metric, contribution in [
            ("mae_bps", "mae_contribution_bps"),
            ("mse_bps_squared", "mse_contribution_bps_squared"),
        ]:
            engine.assert_close(
                sum(g["models"][name][contribution] for g in groups), metrics[metric]
            )
    for value in result["comparisons"].values():
        for metric, total, gross, harm in (
            (
                "mae_contribution_bps",
                "mae_improvement_bps",
                "mae_gross_improvement_bps",
                "mae_gross_harm_bps",
            ),
            (
                "mse_contribution_bps_squared",
                "mse_improvement_bps_squared",
                "mse_gross_improvement_bps_squared",
                "mse_gross_harm_bps_squared",
            ),
        ):
            engine.assert_close(
                sum(g[metric] for g in value["groups"].values()), value["overall"][total]
            )
            for g in value["groups"].values():
                engine.assert_close(g[metric], g[gross] - g[harm])
        for g in value["groups"].values():
            if g["improved_points"] + g["worsened_points"] + g["tied_points"] != g["points"]:
                raise ValueError("paired outcome counts do not conserve")
            engine.assert_close(
                g["mse_contribution_bps_squared"],
                g["mse_alignment_contribution_bps_squared"]
                - g["mse_adjustment_penalty_bps_squared"],
            )


def compute():
    spec = protocol()
    engine.verify_published(ORIGINAL)
    cross.verify_published(REPLICATION)
    training = engine.load_features(ORIGINAL / "features.npz")
    threshold = cutoffs(training)
    edges = [threshold["p90_bps"], threshold["p99_bps"]]
    models, mean = cross.frozen_models()
    original_result = json.loads((ORIGINAL / "result.json").read_bytes())
    result = dict(
        status="POSTHOC_DESCRIPTIVE_ATTRIBUTION",
        protocol_sha256=PROTOCOL_SHA,
        implementation_sha256=digest(Path(__file__)),
        thresholds=threshold,
        windows={},
        blocked_date=json.loads((REPLICATION / "2023-09-02-result.json").read_bytes()),
        models_refitted=False,
        thresholds_use_evaluation_data=False,
        new_market_observations=0,
        statistical_inference_performed=False,
        execution_value_computed=False,
        deployment_authorized=False,
    )
    for day in spec["windows"]:
        if day == "2023-09-01":
            data = training
            mask = data["eligible"] & (data["phase"] == 3)
            expected = original_result["phases"]["evaluation"]
        else:
            data = engine.load_features(REPLICATION / (day + "-features.npz"))
            mask = data["eligible"]
            expected = json.loads((REPLICATION / (day + "-result.json")).read_bytes())["losses"]
        y = data["target"][mask]
        xs = {"local": data["baseline"][mask]}
        for i, lag in enumerate((0, 100, 500, 1000)):
            xs[f"local_plus_binance_lag_{lag}"] = np.column_stack(
                [data["baseline"][mask], data["leader"][i, mask]]
            )
        predictions = {name: engine.predict(models[name], x) for name, x in xs.items()}
        predictions.update(zero=np.zeros(len(y)), training_mean=np.full(len(y), mean))
        window = attribute(y, predictions, edges)
        if window["points"] != expected["count"]:
            raise ValueError("attribution opportunity membership differs")
        engine.assert_close(window["overall"], expected["metrics"])
        result["windows"][day] = window
    return result


def verify_published(folder):
    if digest(folder / "protocol.json") != PROTOCOL_SHA:
        raise ValueError("published attribution protocol copy changed")
    saved = json.loads((folder / "result.json").read_bytes())
    engine.assert_close(compute(), saved)
    return dict(
        status=saved["status"],
        windows_verified=len(saved["windows"]),
        attribution_verified=True,
        models_refitted=False,
        new_market_observations=0,
        blocked_date_retained=True,
        execution_value_computed=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        print(json.dumps(verify_published(args.out), sort_keys=True))
    else:
        value = compute()
        args.out.mkdir(parents=True, exist_ok=False)
        shutil.copyfile(PROTOCOL, args.out / "protocol.json")
        save(args.out / "result.json", value)

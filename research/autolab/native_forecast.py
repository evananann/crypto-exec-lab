"""Fixed retrospective price ablation; no execution, inference or model selection."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from research.autolab.native_grid import DESIGN_SHA256, DESIGN_COMMIT, design, query_grids
from research.autolab.qualification import digest
from research.autolab.reversal_depth import save


def quotes(samples, queries, max_age):
    """Exact declared queries, never a nearest-row substitution."""
    idx = np.searchsorted(samples["query_ms"], queries)
    if np.any(idx >= len(samples)) or not np.array_equal(samples["query_ms"][idx], queries):
        raise ValueError("sample query grid differs")
    rows = samples[idx]
    age = queries - rows["event_ms"]
    valid = (rows["state"] == 1) & (age > 0) & (age <= max_age)
    if np.any(
        (rows["state"] == 1)
        & ((rows["bid"] <= 0) | (rows["ask"] < rows["bid"]) | ~np.isfinite(rows["ask"]))
    ):
        raise ValueError("invalid sampled prices")
    mid = (rows["bid"] + rows["ask"]) / 2
    return np.where(valid, mid, 1.0), valid, rows


def build_features(local, leader, spec):
    times, grids = query_grids(spec)
    for venue, samples in [("okx", local), ("binance", leader)]:
        if not np.array_equal(samples["query_ms"], grids[venue]):
            raise ValueError("incomplete sampling grid")
    age = spec["maximum_native_quote_age_ms"]
    mid, valid, rows = quotes(local, times, age)
    reasons = {"local_current_unavailable": ~valid}
    baseline = []
    for back in spec["lookbacks_ms"]:
        past, ok, _ = quotes(local, times - back, age)
        reasons[f"local_lookback_{back}_unavailable"] = ~ok
        baseline.append(10000 * (mid / past - 1))
    baseline.append(10000 * (rows["ask"] - rows["bid"]) / mid)
    future, ok, _ = quotes(local, times + spec["target_horizon_ms"], age)
    reasons["target_unavailable"] = ~ok
    target = 10000 * (future / mid - 1)
    leaders = []
    for lag in spec["binance_information_lags_ms"]:
        now, ok, _ = quotes(leader, times - lag, age)
        reasons[f"leader_{lag}_current_unavailable"] = ~ok
        features = []
        for back in spec["lookbacks_ms"]:
            past, ok, _ = quotes(leader, times - lag - back, age)
            reasons[f"leader_{lag}_lookback_{back}_unavailable"] = ~ok
            features.append(10000 * (now / past - 1))
        leaders.append(np.column_stack(features))
    mechanical = ~np.logical_or.reduce(list(reasons.values()))
    # Every split uses identical conservative maximum lookback/lag and endpoint embargo.
    phase = np.zeros(len(times), dtype=np.int8)
    start = times[0]
    lookback = max(spec["lookbacks_ms"]) + max(spec["binance_information_lags_ms"])
    for i, (_, (lo, hi)) in enumerate(spec["splits_utc_hours"].items(), 1):
        inside = (times >= start + lo * 3600000 + lookback) & (
            times + spec["target_horizon_ms"] + spec["embargo_ms"] < start + hi * 3600000
        )
        phase[inside] = i
    reasons["split_boundary_or_embargo"] = phase == 0
    eligible = mechanical & (phase != 0)
    x0 = np.column_stack(baseline)
    x1 = np.stack(leaders)
    # Invalid arithmetic placeholders are never represented as observed zero returns.
    x0[~eligible] = 0
    x1[:, ~eligible] = 0
    target[~eligible] = 0
    return dict(
        times=times,
        baseline=x0,
        leader=x1,
        target=target,
        eligible=eligible,
        phase=phase,
        rejection_masks=np.stack(list(reasons.values())),
        rejection_names=np.array(list(reasons)),
    )


def fit(x, y, penalty=1.0):
    center, scale = x.mean(axis=0), x.std(axis=0)
    scale = np.where(scale == 0, 1.0, scale)
    z = np.column_stack([np.ones(len(x)), (x - center) / scale])
    regularizer = np.diag([0.0, *([penalty] * x.shape[1])])
    beta = np.linalg.solve(z.T @ z + regularizer, z.T @ y)
    return dict(center=center.tolist(), scale=scale.tolist(), beta=beta.tolist())


def predict(model, x):
    z = np.column_stack(
        [np.ones(len(x)), (x - np.array(model["center"])) / np.array(model["scale"])]
    )
    return z @ np.array(model["beta"])


def metrics(y, prediction):
    error = prediction - y
    mse = float(np.mean(error**2))
    zero_mse = float(np.mean(y**2))
    return dict(
        mae_bps=float(np.mean(np.abs(error))),
        mse_bps_squared=mse,
        mean_error_bps=float(np.mean(error)),
        mse_skill_vs_zero=None if zero_mse == 0 else 1 - mse / zero_mse,
    )


def evaluate(data, spec, models=None):
    """Supplying fixed models only audits predictions; it never refits."""
    eligible, phase, y = data["eligible"], data["phase"], data["target"]
    names = list(spec["splits_utc_hours"])
    counts = {name: int(np.sum(eligible & (phase == i))) for i, name in enumerate(names, 1)}
    result = dict(
        status="BLOCKED_INSUFFICIENT_COMMON_SUPPORT",
        eligible_counts=counts,
        total_calendar_points=len(y),
        rejection_counts={
            str(n): int(np.sum(m)) for n, m in zip(data["rejection_names"], data["rejection_masks"])
        },
        execution_value_computed=False,
        registered_study_eligible=False,
        deployment_authorized=False,
        statistical_inference_performed=False,
    )
    if any(counts[n] < spec["minimum_eligible_points"][n] for n in names):
        if models is not None:
            raise ValueError("published models lack minimum common support")
        return result
    train = eligible & (phase == 1)
    xs = {"local": data["baseline"]}
    for i, lag in enumerate(spec["binance_information_lags_ms"]):
        xs[f"local_plus_binance_lag_{lag}"] = np.column_stack([data["baseline"], data["leader"][i]])
    if models is None:
        models = {
            name: fit(x[train], y[train], spec["estimator"]["ridge_l2"]) for name, x in xs.items()
        }
    if set(models) != set(xs):
        raise ValueError("fixed model set differs")
    predictions = {n: predict(models[n], x) for n, x in xs.items()}
    predictions["zero"] = np.zeros(len(y))
    predictions["training_mean"] = np.full(len(y), np.mean(y[train]))
    result.update(status="DESCRIPTIVE_ONLY", models=models, phases={})
    groups = [(n, eligible & (phase == i)) for i, n in enumerate(names, 1)]
    groups += [
        (
            f"evaluation_hour_{h:02d}",
            eligible & (phase == 3) & ((data["times"] - data["times"][0]) // 3600000 == h),
        )
        for h in range(16, 24)
    ]
    for name, mask in groups:
        if not np.any(mask):
            result["phases"][name] = dict(count=0)
            continue
        scores = {n: metrics(y[mask], p[mask]) for n, p in predictions.items()}
        differences = {
            n: scores["local"]["mae_bps"] - scores[n]["mae_bps"] for n in xs if n != "local"
        }
        result["phases"][name] = dict(
            count=int(np.sum(mask)), metrics=scores, paired_mae_improvement_bps=differences
        )
    return result


def load_features(path):
    with np.load(path, allow_pickle=False) as data:
        return {k: data[k] for k in data.files}


def run(sample_dir, out):
    spec = design()
    receipt = json.loads((sample_dir / "sampling.json").read_bytes())
    from research.autolab import native_grid

    if receipt["design_sha256"] != DESIGN_SHA256 or receipt["implementation_sha256"] != digest(
        Path(native_grid.__file__)
    ):
        raise ValueError("sampling provenance differs")
    arrays = {}
    for venue in ("okx", "binance"):
        path = sample_dir / (venue + ".npz")
        if digest(path) != receipt["venues"][venue]["sample_file_sha256"]:
            raise ValueError("sample hash differs")
        with np.load(path, allow_pickle=False) as stored:
            arrays[venue] = stored["samples"]
        if (
            hashlib.sha256(arrays[venue].tobytes()).hexdigest()
            != receipt["venues"][venue]["sample_content_sha256"]
        ):
            raise ValueError("sample content differs")
    data = build_features(arrays["okx"], arrays["binance"], spec)
    out.mkdir(parents=True, exist_ok=False)
    with (out / "features.npz").open("xb") as stream:
        np.savez_compressed(stream, **data)
    result = evaluate(data, spec)
    result.update(
        design_sha256=DESIGN_SHA256,
        design_precommit=DESIGN_COMMIT,
        implementation_sha256=digest(Path(__file__)),
        feature_sha256=digest(out / "features.npz"),
        sampling=receipt,
        scope=spec["scope"],
        clock=spec["clock"],
        inference=spec["inference"],
    )
    save(out / "result.json", result)
    return result


def assert_close(actual, expected):
    """Permit documented roundoff across supported NumPy/BLAS platforms only."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or actual.keys() != expected.keys():
            raise ValueError("published result keys differ")
        for key in expected:
            assert_close(actual[key], expected[key])
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise ValueError("published result sequence differs")
        for a, e in zip(actual, expected):
            assert_close(a, e)
    elif type(expected) is float:
        if (
            type(actual) not in (int, float)
            or not math.isfinite(actual)
            or not math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-10)
        ):
            raise ValueError("published arithmetic differs beyond 1e-10 tolerance")
    elif type(actual) is not type(expected) or actual != expected:
        raise ValueError("published result value differs")


def verify_training_equations(data, spec, models):
    """Check stored normalization and ridge equations without solving or refitting."""
    train = data["eligible"] & (data["phase"] == 1)
    xs = {"local": data["baseline"]}
    for i, lag in enumerate(spec["binance_information_lags_ms"]):
        xs[f"local_plus_binance_lag_{lag}"] = np.column_stack([data["baseline"], data["leader"][i]])
    for name, x in xs.items():
        x = x[train]
        model = models[name]
        center = x.mean(axis=0)
        scale = x.std(axis=0)
        scale = np.where(scale == 0, 1.0, scale)
        assert_close(model["center"], center.tolist())
        assert_close(model["scale"], scale.tolist())
        z = np.column_stack([np.ones(len(x)), (x - center) / scale])
        beta = np.array(model["beta"])
        penalty = np.diag([0.0, *([spec["estimator"]["ridge_l2"]] * x.shape[1])])
        left = (z.T @ z + penalty) @ beta
        right = z.T @ data["target"][train]
        if not np.allclose(left, right, rtol=1e-9, atol=1e-8):
            raise ValueError("stored training normal equations differ")


def verify_published(out):
    spec = design()
    result = json.loads((out / "result.json").read_bytes())
    from research.autolab import native_grid

    if (
        result["implementation_sha256"] != digest(Path(__file__))
        or result["design_sha256"] != DESIGN_SHA256
        or result["sampling"]["implementation_sha256"] != digest(Path(native_grid.__file__))
        or result["feature_sha256"] != digest(out / "features.npz")
    ):
        raise ValueError("published price-study bindings changed")
    data = load_features(out / "features.npz")
    if result.get("models"):
        verify_training_equations(data, spec, result["models"])
    reproduced = evaluate(data, spec, result.get("models"))
    for k, v in reproduced.items():
        assert_close(v, result[k])
    return dict(
        status=result["status"],
        arithmetic_verified=True,
        refitted=False,
        raw_archives_replayed=False,
        execution_value_computed=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        print(json.dumps(verify_published(args.out), sort_keys=True))
    else:
        if args.samples is None:
            parser.error("--samples required for a new evaluation")
        run(args.samples, args.out)

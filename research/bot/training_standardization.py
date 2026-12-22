"""Training-only z-score ridge comparison retaining the entire fixed-scale study."""

import argparse
from decimal import Decimal, localcontext
from fractions import Fraction as F
from pathlib import Path

from research.bot import core, brief, microstructure_ablation as base

PLAN = Path(__file__).with_name("examples") / "training-standardization.json"
PLAN_SHA256 = "b35a6ee517e4783127be9e95e6ce5ef13e30faa9f0d1aa63bf9d5b156182611f"
PUBLICATION = core.ROOT / "reports/training_standardization_v1"
DAYS = base.DAYS
LIMITS = [
    "Development follow-up introduced after inspecting the fixed-scale feature failure. This recipe was saved locally before standardized calculations, not independently registered. The same three inspected 130-second recordings remain; there is no new holdout or independent replication.",
    "Means and population variances (ddof=0) use the 130 December 2 feature rows only, once per shared non-intercept feature. The intercept is unscaled/unpenalized and targets retain bps units. Neither evaluation features nor labels can refit the scaler or coefficients.",
    "Authoritative fitting uses exact rational centered normal equations with diagonal penalty equal to training variance. This is algebraically the same sum-of-squared-errors plus ridge=1 objective on z-scores. Equivalent coefficients are exported in the original fixed physical coordinates, avoiding rounded irrational square roots; displayed standard deviations are not fitting inputs.",
    "A training-constant feature has zero raw slope, even if it varies in evaluation. This training-only rule is not imputation: missing, invalid, duplicate, shifted or unavailable source rows still block the entire common-calendar benchmark. No epsilon, winsorization, clipping, scale search or evaluation adaptation is introduced.",
    "All eleven fixed-scale models and their forecasts, metrics, controls and prior failure remain unchanged. Eleven standardized counterparts use the same features, targets, ridge parameter and calendars. Standardized baselines and bridge models separate rescaling existing inputs, local feature additions and additional Binance features.",
    "Standardization changes regularization geometry by design; it does not guarantee equal effective capacity across feature sets. Correlated or duplicate standardized columns can also change shrinkage. Microprice offset is a spread/imbalance interaction, not an independent measurement or proof of new information.",
    "Primary MAE, secondary MSE, both evaluation sessions, all 58 feature/scaling contrasts and all 66 model/constant contrasts remain. Same-feature scaling gains, gains versus standardized family baselines, gains versus fixed original baselines and matched-local gains are distinct. Pooled or secondary-metric gains cannot override a failed primary session screen.",
    "The 130 unique training targets are reused across 22 fits. The 260 overlapping five-second evaluation targets yield 6500 forecast values including three shared constants, not independent trades or replications. No p-values, confidence intervals, effective sample size, Sharpe or population conclusion is supplied.",
    "The parent study and source packages are reverified; a separate offline original-archive CI pipeline reconstructs the parent inputs and both studies. Hashes support replay consistency, not venue truth, complete selection history, authenticated UTC chronology or historical model/feature/forecast delivery.",
    "No model, feature or winning normalization is selected. Forecast accuracy is not execution utility, maker savings or profitability. No new market observation, account action, research advancement or deployment is authorized; qualified fresh evaluation and target execution remain required.",
]


def require(ok):
    if not ok:
        raise ValueError("Training-only standardization study did not verify")


def plan():
    require(core.sha(PLAN) == PLAN_SHA256)
    p = core.strict_json(PLAN.read_bytes())
    require(p["parent_recipe_sha256"] == base.PLAN_SHA256)
    return p


def pair(value):
    return [str(value.numerator), str(value.denominator)]


def rational(value):
    return F(int(value[0]), int(value[1]))


def methods():
    result = {
        **base.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
        str(PLAN.relative_to(core.ROOT)): core.sha(PLAN),
    }
    for p in base.PUBLICATION.iterdir():
        require(p.is_file() and not p.is_symlink())
        result[str(p.relative_to(core.ROOT))] = core.sha(p)
    return result


def source_inputs(parent_study=None):
    plan()
    root = Path(parent_study or base.PUBLICATION)
    base.verify(root)
    return {name: (root / name).read_bytes() for name in base.INPUT_NAMES}


def fit_scaler(features):
    """Features only: no targets, evaluation rows, intercept fitting or epsilon."""
    require(len(features) == 130)
    names = plan()["standardized_feature_order"]
    rows = [base.design(f, names) for f in features]
    columns = {}
    for index, name in enumerate(names):
        values = [row[index] for row in rows]
        mean = sum(values, F()) / len(values)
        variance = sum(((x - mean) ** 2 for x in values), F()) / len(values)
        with localcontext() as ctx:
            ctx.prec = 50
            std = (Decimal(variance.numerator) / Decimal(variance.denominator)).sqrt()
            display = format(std, ".8E") if variance else "0 (constant in training)"
        columns[name] = dict(
            mean=pair(mean),
            population_variance=pair(variance),
            constant_in_training=variance == 0,
            standard_deviation_display=display,
        )
    return dict(
        training_rows=130,
        ddof=0,
        columns=columns,
        intercept_scaled=False,
        standard_deviation_used="Implicit exact positive sqrt(population variance); display values never enter fitting",
    )


def solve(matrix):
    """Exact elimination of the positive-definite variance-penalized Gram matrix."""
    matrix = [list(row) for row in matrix]
    n = len(matrix)
    for i in range(n):
        require(matrix[i][i] > 0)
        divisor = matrix[i][i]
        matrix[i] = [v / divisor for v in matrix[i]]
        for j in range(n):
            if j != i:
                scale = matrix[j][i]
                matrix[j] = [a - scale * b for a, b in zip(matrix[j], matrix[i], strict=True)]
    return [row[-1] for row in matrix]


def fit_standardized(training):
    require(len(training) == 130)
    scaler = fit_scaler([f for f, _ in training])
    y = [base.parent.number(target["target_bps"]) for _, target in training]
    mean_y = sum(y, F()) / len(y)
    fitted = {}
    for name in plan()["standardized_models"]:
        names = plan()["models"][name]
        require(names[0] == "intercept" and len(set(names)) == len(names))
        active = [col for col in names[1:] if not scaler["columns"][col]["constant_in_training"]]
        centered = [
            [
                x - rational(scaler["columns"][col]["mean"])
                for x, col in zip(base.design(f, active), active, strict=True)
            ]
            for f, _ in training
        ]
        matrix = [
            [
                sum((row[i] * row[j] for row in centered), F())
                + (rational(scaler["columns"][active[i]]["population_variance"]) if i == j else 0)
                for j in range(len(active))
            ]
            + [
                sum(
                    (row[i] * (target - mean_y) for row, target in zip(centered, y, strict=True)),
                    F(),
                )
            ]
            for i in range(len(active))
        ]
        slopes = dict(zip(active, solve(matrix), strict=True))
        intercept = mean_y - sum(
            (value * rational(scaler["columns"][col]["mean"]) for col, value in slopes.items()), F()
        )
        weights = [intercept, *[slopes.get(col, F()) for col in names[1:]]]
        fitted[name] = dict(
            features=names,
            coefficients=[pair(v) for v in weights],
            inactive_training_constant_features=[col for col in names[1:] if col not in slopes],
            coefficient_coordinates="Original fixed physical feature coordinates; training centering and scaling already incorporated",
        )
    return scaler, fitted


def predict(model, feature):
    """No evaluation transformation fit: use equivalent raw-coordinate weights."""
    return {
        name: base.parent.models.forecast(
            spec["coefficients"], base.design(feature, spec["features"])
        )
        for name, spec in model["standardized_models"].items()
    }


def screens(sessions, recipe):
    result = {}
    for old in recipe["fixed_models"]:
        name = "standardized_" + old
        is_base = old in ("local_base", "cross_base")
        bundle = old.rsplit("_", 1)[1]
        parent_prefix = (
            "local_gain_"
            if old.startswith("local_")
            else "local_gain_in_cross_"
            if old.startswith("cross_local_")
            else "full_cross_gain_"
        )

        def lower(key):
            return all(s["comparisons"][key]["mae_lower"] for s in sessions.values())

        scaling = lower("scaling_" + old)
        standardized_family = None if is_base else lower("standardized_" + parent_prefix + bundle)
        fixed_family = scaling if is_base else lower("standardized_vs_fixed_family_" + old)
        matched = (
            None
            if old.startswith("local_")
            else lower(
                "standardized_"
                + (
                    "leader_momentum_"
                    if old == "cross_base" or old.startswith("cross_local_")
                    else "full_leader_gain_"
                )
                + bundle
            )
        )
        constants = all(lower(name + "_vs_" + c) for c in recipe["constant_controls"])
        result[name] = dict(
            improves_same_fixed_model_both_sessions=scaling,
            improves_standardized_family_both_sessions=standardized_family,
            improves_fixed_original_family_both_sessions=fixed_family,
            beats_matched_standardized_local_both_sessions=matched,
            beats_constants_both_sessions=constants,
            clears_joint_feature_screen=None
            if is_base
            else scaling
            and standardized_family
            and fixed_family
            and matched is not False
            and constants,
        )
    return result


def calculate(inputs):
    recipe = plan()
    before = methods()
    fixed_model, fixed_rows, fixed_result = base.calculate(inputs)
    data = base.aligned(inputs)
    scaler, standardized = fit_standardized(data[DAYS[0]])
    payload = dict(
        kind="TRAINING_STANDARDIZED_RIDGE_COLLECTION_V1",
        recipe_sha256=PLAN_SHA256,
        fixed_model=fixed_model,
        scaler=scaler,
        standardized_models=standardized,
        training_date=DAYS[0],
        training_rows=130,
        live_delivery_claimed=False,
    )
    model = {
        **payload,
        "model_id": base.parent.execution.forecast_packet.digest(core.encoded(payload)),
    }
    records, sessions = [], {}
    for day_index, day in enumerate(DAYS[1:]):
        rows = []
        for old, (feature, target) in zip(
            fixed_rows[day_index * 130 : (day_index + 1) * 130], data[day], strict=True
        ):
            require(old["opportunity_id"] == target["opportunity_id"] and old["date"] == day)
            rows.append(
                {**old, **{p + "_prediction_bps": v for p, v in predict(model, feature).items()}}
            )
        sessions[day] = base.metrics(rows, recipe)
        records.extend(rows)
    flags = screens(sessions, recipe)
    r = dict(
        kind="TRAINING_STANDARDIZATION_DEVELOPMENT_COMPARISON_V1",
        recipe=recipe,
        model_id=model["model_id"],
        scaler=scaler,
        sessions=sessions,
        combined=base.metrics(records, recipe),
        standardized_screens=flags,
        fixed_scale_screens=fixed_result["model_screens"],
        fixed_scale_finding=fixed_result["finding"],
        finding="DESCRIPTIVE_STANDARDIZED_FEATURE_GAIN_UNVALIDATED"
        if any(f["clears_joint_feature_screen"] is True for f in flags.values())
        else "STANDARDIZATION_GAINS_WITH_FEATURE_SCREEN_FAILURES"
        if any(f["improves_same_fixed_model_both_sessions"] for f in flags.values())
        else "NO_CONSISTENT_STANDARDIZATION_GAIN",
        decision="DO_NOT_DEPLOY",
        fixed_scale_models=11,
        standardized_models=11,
        constant_controls=3,
        feature_scaling_contrasts=58,
        model_constant_contrasts=66,
        unique_training_rows=130,
        unique_evaluation_rows=len(records),
        stored_forecast_values=len(records) * 25,
        independent_holdout=False,
        effective_sample_size=None,
        independent_replications=None,
        feature_delivery_observed=False,
        forecast_delivery_observed=False,
        statistical_inference_performed=False,
        model_selected=False,
        normalization_selected=False,
        new_market_observations=0,
        account_actions_performed=0,
        formal_conclusion_authorized=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        methods=before,
        source_inputs_sha256={
            name: base.parent.execution.forecast_packet.digest(raw) for name, raw in inputs.items()
        },
        limitations=list(LIMITS),
    )
    require(before == methods())
    return model, records, r


def fixed_parity(model, records, result, inputs):
    expected = base.generated(inputs)
    require(all((base.PUBLICATION / name).read_bytes() == raw for name, raw in expected.items()))
    require(core.encoded(model["fixed_model"]) == expected["models.json"])
    policies = base.plan()["constant_controls"] + list(base.plan()["models"])
    fields = ("date", *base.parent.TARGET_FIELDS, *[p + "_prediction_bps" for p in policies])
    require(
        base.parent.models.csv_bytes([{k: row[k] for k in fields} for row in records], fields)
        == expected["predictions.csv"]
    )
    old = core.strict_json(expected["result.json"])
    for name, scope in [*result["sessions"].items(), ("combined", result["combined"])]:
        original = old["combined"] if name == "combined" else old["sessions"][name]
        require(all(scope["metrics"][p] == original["metrics"][p] for p in policies))
        require(
            all(
                scope["comparisons"][key] == value for key, value in original["comparisons"].items()
            )
        )
    require(result["fixed_scale_screens"] == old["model_screens"])
    require(result["fixed_scale_finding"] == old["finding"])


def render(r):
    scopes = [r["sessions"][d] for d in DAYS[1:]] + [r["combined"]]
    scale_pass = sum(
        f["improves_same_fixed_model_both_sessions"] for f in r["standardized_screens"].values()
    )
    feature_pass = sum(
        f["clears_joint_feature_screen"] is True for f in r["standardized_screens"].values()
    )
    text = f"# Training-only feature standardization\n\n**{r['finding']} / DO_NOT_DEPLOY**\n\nDevelopment follow-up after the fixed-scale failure. Same December 2 training and December 3–4 evaluation rows; no fresh holdout. {scale_pass}/11 standardized models improve their same-feature fixed counterparts in both sessions; {feature_pass}/9 enriched models clear the complete descriptive feature screen. No winner is selected.\n\n"
    text += "## All models and controls\n\nLower MAE is better; all values below are bps of forecast error, not returns.\n\n| Model/control | Dec 3 MAE | Dec 4 MAE | Pooled MAE |\n|---|---:|---:|---:|\n"
    for p in r["recipe"]["constant_controls"] + sorted(r["recipe"]["models"]):
        text += "| " + " | ".join([p, *[s["metrics"][p]["mae_bps"] for s in scopes]]) + " |\n"
    text += "\n## Same-feature effect of standardization\n\nPositive reduction means lower error after standardization.\n\n| Fixed counterpart | Dec 3 reduction | Dec 4 reduction | Pooled reduction |\n|---|---:|---:|---:|\n"
    for old in r["recipe"]["fixed_models"]:
        text += (
            "| "
            + " | ".join(
                [old, *[s["comparisons"]["scaling_" + old]["mae_reduction_bps"] for s in scopes]]
            )
            + " |\n"
        )
    text += "\n## Training-only scaler\n\nThe intercept stays unscaled. Standard deviations are display approximations; fitting uses exact means/variances and equivalent raw-coordinate penalties.\n\n| Feature in original physical coordinates | Training mean | Training standard deviation | Constant? |\n|---|---:|---:|---|\n"
    for name in r["recipe"]["standardized_feature_order"]:
        s = r["scaler"]["columns"][name]
        text += (
            "| "
            + " | ".join(
                [
                    name,
                    base.parent.exported(rational(s["mean"])),
                    s["standard_deviation_display"],
                    str(s["constant_in_training"]),
                ]
            )
            + " |\n"
        )
    text += "\n## Separate standardized-model screens\n\nAll entries below require both evaluation sessions; a pooled gain cannot override a failure.\n\n| Model | Scaling vs same fixed | Features vs standardized family | Vs fixed original family | Vs matched standardized local | Vs constants | Joint feature screen |\n|---|---|---|---|---|---|---|\n"
    keys = (
        "improves_same_fixed_model_both_sessions",
        "improves_standardized_family_both_sessions",
        "improves_fixed_original_family_both_sessions",
        "beats_matched_standardized_local_both_sessions",
        "beats_constants_both_sessions",
        "clears_joint_feature_screen",
    )
    for name, flags in sorted(r["standardized_screens"].items()):
        text += (
            "| "
            + " | ".join(
                [name, *[str(flags[k]) if flags[k] is not None else "Not applicable" for k in keys]]
            )
            + " |\n"
        )
    text += "\n## Research decision\n\nRetain both scaling regimes, every feature bundle and every session. All 58 feature/scaling contrasts, all 66 model/constant contrasts and secondary MSE are in result.json. Scaling gains do not establish feature information value; gains against a standardized baseline do not automatically beat the fixed original. The prior fixed-scale finding remains unchanged.\n\nNo model or normalization is promoted. This report can guide a separately frozen fresh evaluation; it does not supply qualified inference, executable P&L or deployment permission.\n\n"
    text += "\n".join("- " + s for s in LIMITS) + "\n"
    return text, brief.html_document(text)


def generated(inputs):
    model, records, result = calculate(inputs)
    fixed_parity(model, records, result, inputs)
    md, page = render(result)
    policies = result["recipe"]["constant_controls"] + list(result["recipe"]["models"])
    return {
        **inputs,
        "recipe.json": PLAN.read_bytes(),
        "models.json": core.encoded(model),
        "predictions.csv": base.parent.models.csv_bytes(
            records,
            ("date", *base.parent.TARGET_FIELDS, *[p + "_prediction_bps" for p in policies]),
        ),
        "result.json": core.encoded(result),
        "README.md": md.encode(),
        "report.html": page.encode(),
    }


def write(out, parent_study=None):
    out = Path(out)
    require(not out.exists())
    data = generated(source_inputs(parent_study))
    out.mkdir(parents=True)
    for name, raw in data.items():
        (out / name).write_bytes(raw)
    core.save(out / "checksums.json", {name: core.sha(out / name) for name in data})


def verify(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    names = set(base.INPUT_NAMES) | {
        "recipe.json",
        "models.json",
        "predictions.csv",
        "result.json",
        "README.md",
        "report.html",
    }
    require({p.name for p in out.iterdir()} == names | {"checksums.json"})
    for p in out.iterdir():
        require(p.is_file() and not p.is_symlink() and 0 < p.stat().st_size <= core.MAX_BYTES)
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {n: core.sha(out / n) for n in names}
    )
    data = generated(source_inputs())
    require(all((out / name).read_bytes() == raw for name, raw in data.items()))
    return core.strict_json(data["result.json"])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("write", "verify", "replay"))
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--parent-study", type=Path)
    a = p.parse_args(argv)
    try:
        if a.mode == "verify":
            require(a.parent_study is None)
            verify(a.out)
        else:
            if a.mode == "replay":
                require(a.parent_study is not None)
            write(a.out, a.parent_study)
            if a.mode == "replay":
                require(
                    {p.name: p.read_bytes() for p in a.out.iterdir()}
                    == {p.name: p.read_bytes() for p in PUBLICATION.iterdir()}
                )
        print(
            "VERIFIED_TRAINING_ONLY_STANDARDIZATION: development comparison; no promotion or deployment."
        )
        return 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        ArithmeticError,
        RecursionError,
        UnicodeError,
    ):
        print(
            "BLOCKED_TRAINING_STANDARDIZATION: recipe, parent, scaler, fit or report did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

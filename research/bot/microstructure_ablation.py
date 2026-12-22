"""Fixed OFI/microprice forecast ablation on inspected development recordings."""

import argparse
from base64 import b64decode
from fractions import Fraction as F
from pathlib import Path

from research.bot import core, brief, constant_controls as controls
from research.bot import retained_model_ablation as parent, source_microstructure as source

PLAN = Path(__file__).with_name("examples") / "microstructure-ablation.json"
PLAN_SHA256 = "7a4e82aff7e63eb2455a92d564cf6a37c42dd33cd75ff9c2031c3407c5cca61a"
PUBLICATION = core.ROOT / "reports/microstructure_ablation_v1"
DAYS = parent.DAYS
INPUT_NAMES = tuple(
    day + suffix
    for day in DAYS
    for suffix in (
        "-base.csv",
        "-microstructure.csv",
        "-targets.csv",
    )
)
FEATURE_FIELDS = {
    "opportunity_id",
    "decision_time_ms",
    "local_momentum",
    "local_imbalance",
    "leader_momentum",
    "local_ofi",
    "local_microprice",
    "leader_ofi",
    "leader_microprice",
}
LIMITS = [
    "Retrospective development on three already-inspected 130-second recordings. The recipe was saved locally before this calculation after parent outcomes and feature coverage were inspected; it is not independent preregistration, untouched evaluation or replication.",
    "Eleven fixed ridge models use the identical 130 December 2 targets, ridge=1, unpenalized intercept and physical feature scales. No parameter, horizon, scale, feature bundle or winning model is selected. Adding columns changes capacity and penalty geometry even at the same ridge parameter.",
    "OFI uses the dimensionless observed quote-flow/depth ratio; microprice uses offset from midpoint in bps divided by ten. Absolute BTC price levels and raw BTC OFI are not model inputs. These transformations are fixed, not fitted or normalized on evaluation data.",
    "Microprice offset is algebraically half the relative spread times L1 imbalance before export rounding. It is a spread/imbalance interaction proxy, not an independent measurement or proof of new information. Any improvement can reflect this interaction and regularization geometry.",
    "Intermediate cross models add only local OFI/microprice while keeping original Binance momentum. Full cross models additionally add the corresponding Binance features. Full-versus-original cross gains combine both venues; the full-versus-intermediate contrast isolates the added Binance feature bundle within this recipe.",
    "All 260 December 3–4 targets, both evaluation sessions, eleven models, three constants, nineteen feature contrasts and thirty-three model/constant contrasts remain. Any missing input blocks the full benchmark; there is no pairwise deletion, zero imputation, clipping or favorable-session selection.",
    "Primary MAE and secondary MSE use exact errors on twelve-decimal exported forecasts. Positive reduction means lower error. Every per-session comparison remains; pooled improvements and favorable secondary metrics cannot override a failed primary session screen.",
    "The 130 unique training targets are reused across eleven fits. The 260 overlapping five-second evaluation targets on one-second grids yield 3640 stored forecast values including controls, not independent trades or replications. No p-values, confidence intervals, effective sample size, Sharpe or population conclusion is supplied.",
    "Original source-feature and target packages are verified before calculation. The separate offline original-archive CI replay checks raw-source membership and selection. Hashes and declared date order do not authenticate venue truth, cross-session UTC chronology or historical model/feature/forecast delivery.",
    "Forecast accuracy is not execution utility, maker savings or profitability. No new market observation or account action occurs; original studies and verdicts remain unchanged. Fresh qualified evaluation, target-instrument execution and justified inference are required before advancement or deployment.",
]


def require(ok):
    if not ok:
        raise ValueError("Development microstructure ablation did not verify")


def plan():
    require(core.sha(PLAN) == PLAN_SHA256)
    return core.strict_json(PLAN.read_bytes())


def methods():
    result = {**parent.methods(), **source.methods()}
    for p in (Path(__file__), PLAN, Path(controls.__file__), Path(brief.__file__)):
        result[str(p.relative_to(core.ROOT))] = core.sha(p)
    for root in (parent.PUBLICATION, source.PUBLICATION, controls.PUBLICATION):
        for p in root.iterdir():
            require(p.is_file() and not p.is_symlink())
            result[str(p.relative_to(core.ROOT))] = core.sha(p)
    return result


def source_inputs(microstructure_root=None, feature_root=None, execution_root=None):
    plan()
    microstructure_root = Path(microstructure_root or source.PUBLICATION)
    feature_root = Path(feature_root or parent.features.PUBLICATION)
    execution_root = Path(execution_root or parent.execution.PUBLICATION)
    source.verify(microstructure_root)
    parent.features.verify(feature_root)
    parent.execution.verify(execution_root)
    parent.verify(parent.PUBLICATION)
    result = {}
    for day in DAYS:
        packet = core.strict_json((execution_root / (day + "-packet.json")).read_bytes())
        metadata = core.strict_json(b64decode(packet["inputs"]["metadata_base64"], validate=True))
        require(metadata["horizon_ms"] == 5000)
        targets = parent.rows(b64decode(packet["inputs"]["csv_base64"], validate=True))
        require(len(targets) == 130 and all(r["eligible"] == "1" for r in targets))
        result[day + "-targets.csv"] = parent.models.csv_bytes(
            [{k: r[k] for k in parent.TARGET_FIELDS} for r in targets],
            parent.TARGET_FIELDS,
        )
        result[day + "-base.csv"] = (feature_root / (day + "-features.csv")).read_bytes()
        result[day + "-microstructure.csv"] = (
            microstructure_root / (day + "-features.csv")
        ).read_bytes()
    return result


def aligned(inputs):
    require(set(inputs) == set(INPUT_NAMES))
    columns = plan()["models"]["cross_full_both"]
    old = {
        day + suffix: inputs[day + ("-base.csv" if suffix == "-features.csv" else suffix)]
        for day in DAYS
        for suffix in ("-features.csv", "-targets.csv")
    }
    parent.aligned(old)
    result = {}
    for day in DAYS:
        base_rows = parent.rows(inputs[day + "-base.csv"])
        extra_rows = parent.rows(inputs[day + "-microstructure.csv"])
        targets = parent.rows(inputs[day + "-targets.csv"])
        require(len(base_rows) == len(extra_rows) == len(targets) == 130)
        joined = []
        for b, x, y in zip(base_rows, extra_rows, targets, strict=True):
            require(set(x) == set(source.adapter.FIELDS))
            require(x["opportunity_id"] == b["opportunity_id"] == y["opportunity_id"])
            require(x["decision_time_ms"] == b["decision_time_ms"] == y["decision_time_ms"])
            require(x["information_cutoff_ns"] == b["information_cutoff_ns"])
            for role in ("local", "leader"):
                for group in ("snapshot", "window"):
                    require(x[role + "_" + group + "_status"] == "AVAILABLE")
                    require(x[role + "_" + group + "_reason"] == "")
                require(
                    0 <= int(x[role + "_max_source_available_ns"]) < int(x["information_cutoff_ns"])
                )
                require(x[role + "_momentum_bps"] == b[role + "_momentum_bps"])
            require(x["local_imbalance"] == b["local_imbalance"])
            require(int(x["local_max_source_available_ns"]) == int(b["quote_available_ns"]))
            require(
                max(int(x[r + "_max_source_available_ns"]) for r in ("local", "leader"))
                == int(b["max_source_available_ns"])
            )
            for field in ("bid", "ask"):
                require(
                    parent.features.number(x["local_" + field + "_usdt"])
                    == parent.features.number(b[field])
                )
            feature = dict(
                opportunity_id=b["opportunity_id"],
                decision_time_ms=b["decision_time_ms"],
                local_momentum=b["local_momentum_bps"],
                local_imbalance=b["local_imbalance"],
                leader_momentum=b["leader_momentum_bps"],
                **{
                    r + "_" + f: x[r + "_" + col]
                    for r in ("local", "leader")
                    for f, col in (
                        ("ofi", "ofi_per_mean_side_depth"),
                        ("microprice", "microprice_offset_bps"),
                    )
                },
            )
            design(feature, columns)
            joined.append((feature, y))
        result[day] = joined
    return result


def design(feature, names):
    require(type(feature) is dict and set(feature) == FEATURE_FIELDS)
    values = {
        k: parent.features.number(feature[k])
        for k in FEATURE_FIELDS - {"opportunity_id", "decision_time_ms"}
    }
    values["intercept"] = F(1)
    for k in ("local_momentum", "leader_momentum", "local_microprice", "leader_microprice"):
        values[k] /= 10
    return [values[name] for name in names]


def fit(training, training_inputs):
    require(len(training) == 130)
    recipe = plan()
    constants = controls.constants([target for _, target in training])
    fitted = {}
    for name, columns in recipe["models"].items():
        weights = parent.models.solve(
            [design(feature, columns) for feature, _ in training],
            [parent.number(target["target_bps"]) for _, target in training],
        )
        fitted[name] = dict(features=columns, coefficients=weights)
    payload = dict(
        kind="FIXED_MICROSTRUCTURE_RIDGE_MODELS_V1",
        recipe_sha256=PLAN_SHA256,
        training_date=DAYS[0],
        training_rows=130,
        models=fitted,
        constants=constants,
        training_inputs_sha256={
            name: parent.execution.forecast_packet.digest(raw)
            for name, raw in training_inputs.items()
        },
        live_delivery_claimed=False,
    )
    return {**payload, "model_id": parent.execution.forecast_packet.digest(core.encoded(payload))}


def predict(model, feature):
    result = {
        name: parent.models.forecast(spec["coefficients"], design(feature, spec["features"]))
        for name, spec in model["models"].items()
    }
    result.update(
        zero="0.000000000000",
        **{p: model["constants"][p] for p in ("training_mean", "training_median")},
    )
    return result


def metrics(records, recipe):
    require(bool(records))
    policies = recipe["constant_controls"] + list(recipe["models"])
    exact, exported = {}, {}
    for name in policies:
        errors = [
            parent.features.number(r[name + "_prediction_bps"])
            - parent.features.number(r["target_bps"])
            for r in records
        ]
        n = len(errors)
        exact[name] = (sum(map(abs, errors), F()) / n, sum((e * e for e in errors), F()) / n)
        exported[name] = dict(
            mae_bps=parent.exported(exact[name][0]), mse_bps_squared=parent.exported(exact[name][1])
        )
    contrasts = recipe["comparisons"] + [
        dict(id=model + "_vs_" + control, candidate=model, control=control)
        for model in recipe["models"]
        for control in recipe["constant_controls"]
    ]
    comparisons = {}
    for c in contrasts:
        mae, mse = [a - b for a, b in zip(exact[c["control"]], exact[c["candidate"]], strict=True)]
        comparisons[c["id"]] = dict(
            control=c["control"],
            candidate=c["candidate"],
            mae_reduction_bps=parent.exported(mae),
            mse_reduction_bps_squared=parent.exported(mse),
            mae_lower=mae > 0,
            mse_lower=mse > 0,
        )
    return dict(opportunities=len(records), metrics=exported, comparisons=comparisons)


def calculate(inputs):
    recipe = plan()
    before = methods()
    data = aligned(inputs)
    training_inputs = {name: raw for name, raw in inputs.items() if name.startswith(DAYS[0])}
    model = fit(data[DAYS[0]], training_inputs)
    records, sessions = [], {}
    for day in DAYS[1:]:
        rows = [
            dict(
                date=day,
                **target,
                **{p + "_prediction_bps": value for p, value in predict(model, feature).items()},
            )
            for feature, target in data[day]
        ]
        sessions[day] = metrics(rows, recipe)
        records.extend(rows)
    flags = {}
    for name in recipe["models"]:
        if name in ("local_base", "cross_base"):
            continue
        bundle = name.rsplit("_", 1)[1]
        prefix = (
            "local_gain_"
            if name.startswith("local_")
            else "local_gain_in_cross_"
            if name.startswith("cross_local_")
            else "full_cross_gain_"
        )
        against_parent = all(
            s["comparisons"][prefix + bundle]["mae_lower"] for s in sessions.values()
        )
        constants = all(
            s["comparisons"][name + "_vs_" + c]["mae_lower"]
            for s in sessions.values()
            for c in recipe["constant_controls"]
        )
        matched = (
            None
            if name.startswith("local_")
            else all(
                s["comparisons"][
                    ("leader_momentum_" if name.startswith("cross_local_") else "full_leader_gain_")
                    + bundle
                ]["mae_lower"]
                for s in sessions.values()
            )
        )
        flags[name] = dict(
            improves_parent_both_sessions=against_parent,
            beats_constants_both_sessions=constants,
            beats_matched_local_both_sessions=matched,
            clears_descriptive_screen=against_parent and constants and matched is not False,
        )
    r = dict(
        kind="DEVELOPMENT_MICROSTRUCTURE_FORECAST_ABLATION_V1",
        recipe=recipe,
        model_id=model["model_id"],
        sessions=sessions,
        combined=metrics(records, recipe),
        model_screens=flags,
        finding="DESCRIPTIVE_FEATURE_GAIN_UNVALIDATED"
        if any(f["clears_descriptive_screen"] for f in flags.values())
        else "FEATURE_GAINS_WITH_BENCHMARK_FAILURES"
        if any(f["improves_parent_both_sessions"] for f in flags.values())
        else "NO_CONSISTENT_DEVELOPMENT_FEATURE_GAIN",
        decision="DO_NOT_DEPLOY",
        learned_models=len(recipe["models"]),
        constant_controls=3,
        feature_contrasts=19,
        model_constant_contrasts=33,
        unique_training_rows=130,
        unique_evaluation_rows=len(records),
        stored_forecast_values=len(records) * 14,
        independent_holdout=False,
        effective_sample_size=None,
        independent_replications=None,
        feature_delivery_observed=False,
        forecast_delivery_observed=False,
        statistical_inference_performed=False,
        model_selected=False,
        new_market_observations=0,
        account_actions_performed=0,
        formal_conclusion_authorized=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        methods=before,
        source_inputs_sha256={
            name: parent.execution.forecast_packet.digest(raw) for name, raw in inputs.items()
        },
        limitations=list(LIMITS),
    )
    require(before == methods())
    return model, records, r


def reference_parity(model, records):
    old_model = core.strict_json((parent.PUBLICATION / "model.json").read_bytes())
    for name, old in (("local_base", "local"), ("cross_base", "cross_venue")):
        require(model["models"][name]["coefficients"] == old_model["coefficients"][old])
    old_rows = [
        dict(
            date=r["date"],
            **{k: r[k] for k in parent.TARGET_FIELDS},
            zero_prediction_bps=r["zero_prediction_bps"],
            local_prediction_bps=r["local_base_prediction_bps"],
            cross_venue_prediction_bps=r["cross_base_prediction_bps"],
        )
        for r in records
    ]
    fields = ("date", *parent.TARGET_FIELDS, *[p + "_prediction_bps" for p in parent.POLICIES])
    require(
        parent.models.csv_bytes(old_rows, fields)
        == (parent.PUBLICATION / "predictions.csv").read_bytes()
    )


def render(r):
    scopes = [r["sessions"][day] for day in DAYS[1:]] + [r["combined"]]
    text = f"# OFI and microprice development forecast ablation\n\n**{r['finding']} / DO_NOT_DEPLOY**\n\nFit on December 2 only; retain every December 3–4 opportunity. Inspected development data, not a holdout. Positive paired reduction means lower forecast error, not trading profit.\n\n"
    improved = sum(f["improves_parent_both_sessions"] for f in r["model_screens"].values())
    cleared = sum(f["clears_descriptive_screen"] for f in r["model_screens"].values())
    text += f"{improved}/{len(r['model_screens'])} new models improve their original family baseline in both sessions; {cleared}/{len(r['model_screens'])} clear the complete descriptive screen. These counts do not select a model or establish statistical significance.\n\n"
    text += "| Model/control | Dec 3 MAE (bps) | Dec 4 MAE (bps) | Pooled MAE (bps) |\n|---|---:|---:|---:|\n"
    for p in r["recipe"]["constant_controls"] + sorted(r["recipe"]["models"]):
        text += "| " + " | ".join([p, *[s["metrics"][p]["mae_bps"] for s in scopes]]) + " |\n"
    text += "\n## Fixed paired feature comparisons\n\n| Contrast | Dec 3 MAE reduction | Dec 4 MAE reduction | Pooled reduction |\n|---|---:|---:|---:|\n"
    for c in r["recipe"]["comparisons"]:
        text += (
            "| "
            + " | ".join(
                [
                    c["id"],
                    *[s["comparisons"][c["id"]]["mae_reduction_bps"] for s in scopes],
                ]
            )
            + " |\n"
        )
    text += "\n## Separate descriptive screens\n\n| New model | Improves original family in both sessions | Beats all constants in both | Beats matched local in both | Full descriptive screen |\n|---|---|---|---|---|\n"
    for p, f in sorted(r["model_screens"].items()):
        flags = [
            f[k]
            for k in (
                "improves_parent_both_sessions",
                "beats_constants_both_sessions",
                "beats_matched_local_both_sessions",
                "clears_descriptive_screen",
            )
        ]
        text += (
            "| "
            + " | ".join([p, *[str(v) if v is not None else "Not applicable" for v in flags]])
            + " |\n"
        )
    text += "\n## Research decision\n\nRetain all models, controls and session results. The intermediate cross models isolate local feature changes; new_leader_gain isolates the additional Binance feature bundle. Full-cross-versus-original comparisons combine both venues. No feature or model is selected for advancement.\n\nA cleared descriptive screen is not population evidence or deployment permission. Any next candidate needs a separately frozen fresh evaluation and realistic target execution. All MSE results and all 33 model/constant contrasts remain in result.json.\n\n"
    text += "\n".join("- " + s for s in LIMITS) + "\n"
    return text, brief.html_document(text)


def generated(inputs):
    model, rows, r = calculate(inputs)
    reference_parity(model, rows)
    md, page = render(r)
    policies = r["recipe"]["constant_controls"] + list(r["recipe"]["models"])
    return {
        **inputs,
        "recipe.json": PLAN.read_bytes(),
        "models.json": core.encoded(model),
        "predictions.csv": parent.models.csv_bytes(
            rows, ("date", *parent.TARGET_FIELDS, *[p + "_prediction_bps" for p in policies])
        ),
        "result.json": core.encoded(r),
        "README.md": md.encode(),
        "report.html": page.encode(),
    }


def write(out, **sources):
    out = Path(out)
    require(not out.exists())
    data = generated(source_inputs(**sources))
    out.mkdir(parents=True)
    for name, raw in data.items():
        (out / name).write_bytes(raw)
    core.save(out / "checksums.json", {name: core.sha(out / name) for name in data})


def verify(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    names = set(INPUT_NAMES) | {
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
        == {name: core.sha(out / name) for name in names}
    )
    data = generated(source_inputs())
    require(all((out / name).read_bytes() == raw for name, raw in data.items()))
    return core.strict_json(data["result.json"])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("write", "verify", "replay"))
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--microstructure-source", type=Path)
    p.add_argument("--feature-source", type=Path)
    p.add_argument("--execution-source", type=Path)
    a = p.parse_args(argv)
    try:
        if a.mode == "verify":
            require(not any((a.microstructure_source, a.feature_source, a.execution_source)))
            verify(a.out)
        else:
            if a.mode == "replay":
                require(all((a.microstructure_source, a.feature_source, a.execution_source)))
            write(
                a.out,
                microstructure_root=a.microstructure_source,
                feature_root=a.feature_source,
                execution_root=a.execution_source,
            )
            if a.mode == "replay":
                require(
                    {p.name: p.read_bytes() for p in a.out.iterdir()}
                    == {p.name: p.read_bytes() for p in PUBLICATION.iterdir()}
                )
        print(
            "VERIFIED_DEVELOPMENT_MICROSTRUCTURE_ABLATION: inspected data; no advancement or deployment."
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
            "BLOCKED_MICROSTRUCTURE_ABLATION: recipe, sources, alignment, fit or report did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

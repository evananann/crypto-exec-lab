"""Fixed training-row deletion diagnosis on the inspected retained model study."""

import argparse
from fractions import Fraction as F
import hashlib
from pathlib import Path

from research.bot import core, brief, retained_model_ablation as parent

PLAN = Path(__file__).with_name("examples") / "training-stability.json"
PLAN_SHA256 = "7e748dbf87b6d3e8797e3ac57ec80664ab57eabcf077010a7aacc4a529ba2f23"
PUBLICATION = core.ROOT / "reports/training_stability_v1"
FIELDS = (
    "variant",
    "date",
    "opportunity_id",
    "decision_time_ms",
    "target_bps",
    *[p + "_prediction_bps" for p in parent.POLICIES],
)
LIMITS = [
    "Retrospective development diagnosis on three already-inspected 130-second recordings. No new market observation, untouched evaluation, independent replication, authenticated chronology or forecast delivery is established.",
    "The recipe was recorded locally before this diagnostic calculation, after the parent findings and dates were already inspected. This is not independent preregistration or a new holdout. All six paired fits and both evaluation sessions remain.",
    "Five fixed contiguous 26-observation training deletions leave 104 rows each. Overlapping five-second labels, adjacent features and repeated evaluation remain dependent. These deletions do not purge complete market events, create five independent training samples or define a jackknife standard error.",
    "Both local and augmented models are refitted on the same retained rows with the original exact ridge=1 recipe, scaling and unpenalized intercept. Reduced sample size and removed observations can both change coefficients. The zero control is unchanged; no omission, parameter, date or replacement model is selected.",
    "Every fit uses the same complete December 3–4 evaluation calendar: 260 unique overlapping targets, repeated six times in 1,560 prediction rows. Training uses 130 unique targets, reused in 650 row memberships. None of these counts is effective sample size or evidence of independent replication.",
    "Pooled and date-specific MAE comparisons measure forecast error, not execution return or profitability. A stable pooled sign would not reverse the parent's failed per-session MAE screen, qualify inferential assumptions or establish an executable edge.",
    "Verification rechecks derived source packages and recomputes every fit, prediction and metric. Original archive selection and raw-line membership use the separate archive replay. Local hashes do not authenticate venues, source clocks, registration or complete selection history.",
]


def require(ok):
    if not ok:
        raise ValueError("Fixed training-stability diagnosis did not verify.")


def methods():
    return {
        **parent.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
        str(PLAN.relative_to(core.ROOT)): core.sha(PLAN),
        **{
            str(p.relative_to(core.ROOT)): core.sha(p)
            for p in (
                parent.PUBLICATION / "checksums.json",
                parent.PUBLICATION / "result.json",
                parent.PUBLICATION / "model.json",
                parent.PUBLICATION / "predictions.csv",
            )
        },
    }


def fit(rows):
    require(len(rows) in (104, 130))
    x = [parent.models.inputs(feature) for feature, _ in rows]
    targets = [target for _, target in rows]
    return dict(
        local=parent.models.solve([v[:3] for v in x], targets),
        cross_venue=parent.models.solve(x, targets),
    )


def gain(rows):
    return sum(
        (
            abs(parent.number(r["local_prediction_bps"]) - parent.number(r["target_bps"]))
            - abs(parent.number(r["cross_venue_prediction_bps"]) - parent.number(r["target_bps"]))
            for r in rows
        ),
        F(0),
    ) / len(rows)


def calculate():
    require(core.sha(PLAN) == PLAN_SHA256)
    recipe = core.strict_json(PLAN.read_bytes())
    before = methods()
    original = parent.verify(parent.PUBLICATION)
    inputs = parent.source_inputs()
    joined = parent.aligned(inputs)
    require(
        recipe["training_rows"] == 130
        and recipe["training_date"] == parent.DAYS[0]
        and recipe["evaluation_dates"] == list(parent.DAYS[1:])
    )
    require(recipe["omission_ranges"] == [[i * 26, (i + 1) * 26] for i in range(5)])
    training = joined[parent.DAYS[0]]
    targets = {day: parent.rows(inputs[day + "-targets.csv"]) for day in parent.DAYS[1:]}
    model_records, trace, results, exact_gains = [], [], [], []
    conditions = [
        ("full", None),
        *[
            (f"omit_{start:03d}_{end - 1:03d}", (start, end))
            for start, end in recipe["omission_ranges"]
        ],
    ]
    for name, omitted in conditions:
        indices = (
            list(range(130))
            if omitted is None
            else [i for i in range(130) if not omitted[0] <= i < omitted[1]]
        )
        rows = [training[i] for i in indices]
        weights = fit(rows)
        evaluation, sessions = [], {}
        for day in parent.DAYS[1:]:
            selected = []
            for (feature, target), label in zip(joined[day], targets[day], strict=True):
                require(parent.number(label["target_bps"]) == target)
                selected.append(
                    dict(
                        variant=name,
                        date=day,
                        **label,
                        **{
                            p + "_prediction_bps": v
                            for p, v in parent.predict(weights, feature).items()
                        },
                    )
                )
            sessions[day] = parent.metrics(selected)
            evaluation.extend(selected)
        pooled = parent.metrics(evaluation)
        delta = gain(evaluation)
        exact_gains.append(delta)
        coefficient = F(int(weights["cross_venue"][3][0]), int(weights["cross_venue"][3][1]))
        if omitted is None:
            reference = core.strict_json((parent.PUBLICATION / "model.json").read_bytes())
            require(
                weights == reference["coefficients"]
                and pooled == original["combined"]
                and sessions == original["sessions"]
            )
            require(
                parent.models.csv_bytes(
                    [{k: r[k] for k in FIELDS[1:]} for r in evaluation], FIELDS[1:]
                )
                == (parent.PUBLICATION / "predictions.csv").read_bytes()
            )
        model_records.append(
            dict(
                variant=name,
                coefficients=weights,
                retained_training_ids=[training[i][0]["opportunity_id"] for i in indices],
                omitted_training_ids=[
                    training[i][0]["opportunity_id"] for i in range(130) if i not in indices
                ],
            )
        )
        results.append(
            dict(
                variant=name,
                training_rows=len(rows),
                omitted_range=list(omitted) if omitted is not None else None,
                sessions=sessions,
                combined=pooled,
                exact_pooled_mae_gain=[str(delta.numerator), str(delta.denominator)],
                pooled_gain_positive=delta > 0,
                leader_coefficient_per_scaled_feature=parent.exported(coefficient),
                leader_coefficient_sign=(coefficient > 0) - (coefficient < 0),
                per_session_parent_screen_cleared=all(
                    s["observed_beats_both"] for s in sessions.values()
                ),
            )
        )
        trace.extend(evaluation)
    require(exact_gains[0] > 0 and len(trace) == 1560)
    omitted_gains = exact_gains[1:]
    result = dict(
        kind="RETAINED_TRAINING_STABILITY_DIAGNOSTIC_V1",
        question="Does the retained model's small pooled incremental forecast gain depend on a particular contiguous training slice?",
        finding="TRAINING_SENSITIVE_POOLED_GAIN"
        if any(g <= 0 for g in omitted_gains)
        else "POOLED_GAIN_RETAINED_UNDER_FIXED_DELETIONS",
        decision="DO_NOT_DEPLOY",
        parent_finding=original["finding"],
        recipe=recipe,
        variants=results,
        omitted_fits_with_nonpositive_pooled_gain=sum(g <= 0 for g in omitted_gains),
        omitted_fits_with_positive_pooled_gain=sum(g > 0 for g in omitted_gains),
        omitted_gain_range_bps=[
            parent.exported(min(omitted_gains)),
            parent.exported(max(omitted_gains)),
        ],
        unique_training_rows=130,
        unique_evaluation_rows=260,
        training_row_memberships=sum(v["training_rows"] for v in results),
        prediction_rows=len(trace),
        paired_model_fits=6,
        effective_sample_size=None,
        independent_replications=None,
        new_market_observations=0,
        independent_holdout=False,
        formal_conclusion_authorized=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        model_selected=False,
        source_sha256={name: hashlib.sha256(raw).hexdigest() for name, raw in inputs.items()},
        methods=before,
        limitations=list(LIMITS),
    )
    require(before == methods())
    return result, model_records, trace


def render(r):
    text = f"# Training stability of the retained incremental forecast gain\n\n**{r['finding']} / DO_NOT_DEPLOY**\n\n{r['question']}\n\nThe full reference reproduces the original weights, predictions and metrics exactly. Among five fixed training deletions, {r['omitted_fits_with_nonpositive_pooled_gain']}/5 have nonpositive pooled gain; range: {r['omitted_gain_range_bps'][0]} to {r['omitted_gain_range_bps'][1]} bps of MAE reduction. This is forecast accuracy, not a trading return.\n\n"
    text += "| Fit | Training rows | Dec 3 gain vs local (bps) | Dec 4 gain vs local (bps) | Pooled gain (bps) | Leader coefficient | Per-session screen cleared? |\n|---|---:|---:|---:|---:|---:|---|\n"
    for v in r["variants"]:
        values = [
            v["variant"],
            v["training_rows"],
            *[v["sessions"][d]["cross_venue_mae_reduction_vs_local_bps"] for d in parent.DAYS[1:]],
            v["combined"]["cross_venue_mae_reduction_vs_local_bps"],
            v["leader_coefficient_per_scaled_feature"],
            v["per_session_parent_screen_cleared"],
        ]
        text += "| " + " | ".join(map(str, values)) + " |\n"
    text += (
        "\n## Research decision\n\nRetain every diagnosis and the original failed per-session screen. No omission becomes a selected model or a replacement evaluation. A separate predeclared candidate and qualified fresh evaluation are needed for advancement.\n\nThere are 130 unique training rows and 260 unique evaluation rows. The 650 training memberships and 1,560 scored rows reuse those data. No significance, confidence interval, effective sample size or independent replication is inferred.\n\n"
        + "\n".join("- " + line for line in LIMITS)
        + "\n"
    )
    return text, brief.html_document(text)


def generated():
    r, models, trace = calculate()
    md, page = render(r)
    return {
        "result.json": core.encoded(r),
        "models.json": core.encoded(models),
        "predictions.csv": parent.models.csv_bytes(trace, FIELDS),
        "README.md": md.encode(),
        "report.html": page.encode(),
    }


def write(out):
    out = Path(out)
    require(not out.exists())
    data = generated()
    out.mkdir(parents=True)
    for name, raw in data.items():
        (out / name).write_bytes(raw)
    core.save(out / "checksums.json", {name: core.sha(out / name) for name in data})


def verify(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    expected = generated()
    require({p.name for p in out.iterdir()} == set(expected) | {"checksums.json"})
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {name: core.sha(out / name) for name in expected}
    )
    require(all((out / name).read_bytes() == raw for name, raw in expected.items()))
    return core.strict_json(expected["result.json"])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("write", "verify"))
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args(argv)
    try:
        (write if a.mode == "write" else verify)(a.out)
        print("VERIFIED_TRAINING_STABILITY: inspected development only; DO_NOT_DEPLOY.")
        return 0
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, core.StudyError):
        print("BLOCKED_TRAINING_STABILITY: recipe, parent source, fits or exports did not verify.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

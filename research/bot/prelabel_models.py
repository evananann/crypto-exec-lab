"""Frozen local/cross ridge models to decision-only policy journals; offline only."""

import argparse
import csv
from fractions import Fraction
from html import escape
import io
from pathlib import Path
import re
import shutil
import tempfile

from research.bot import core, cost_gate_trial as trial, design_restore

EXAMPLE = Path(__file__).with_name("examples") / "prelabel-models"
PUBLICATION = core.ROOT / "reports/prelabel_models_synthetic_20261210"
TRAIN = (
    "observation_time_ms",
    "feature_cutoff_ns",
    "feature_available_ns",
    "target_end_ms",
    "label_available_ns",
    "local_momentum_bps",
    "local_imbalance",
    "leader_momentum_bps",
    "target_bps",
)
FEATURES = (
    "opportunity_id",
    "decision_time_ms",
    "decision_status",
    "missing_reason",
    "feature_cutoff_ns",
    "feature_available_ns",
    "forecast_available_ns",
    "quote_available_ns",
    "bid",
    "ask",
    "local_momentum_bps",
    "local_imbalance",
    "leader_momentum_bps",
)
RECIPE = dict(
    kind="FIXED_EXACT_RIDGE_V1",
    horizon_ms=5000,
    embargo_ms=5000,
    baseline_features=["intercept", "local_momentum_bps / 10", "local_imbalance"],
    candidate_features=[
        "intercept",
        "local_momentum_bps / 10",
        "local_imbalance",
        "leader_momentum_bps / 10",
    ],
    ridge_penalty="1",
    intercept_penalized=False,
    training_points_min=100,
    training_points_max=1000,
    scaling="fixed physical units, no evaluation normalization or parameter selection",
    prediction_rounding="12 decimal places, HALF_EVEN; this defines the exported point forecast",
)
LIMITS = [
    "Offline model derivation only. Fixed ridge=1, fixed physical feature scales and both model classes are declared in code; there is no hyperparameter search or policy selection.",
    "Training, feature and label-availability times are declarations on the same local writer clock, not authenticated timestamps. Hashes do not prove creation time, unseen data, training-source completeness or real model delivery.",
    "Fitting admits only training rows whose targets and labels precede the declared training cutoff. Prediction requires an embargo and declared model/feature availability before each decision. Evaluation features contain no evaluation targets; later labels enter only through the separate scorer.",
    "The model artifact carries raw private training rows. Origin bundles also carry raw evaluation features and the full decision journal. Keep supplied-data artifacts outside the checkout and preserve original model/origin IDs independently.",
    "Exact rational fitting and 12-decimal exported predictions provide deterministic replay, not model calibration, predictive skill, measured compute latency or a guarantee about arbitrary datasets.",
    "Feature names and declared times do not authenticate feature extraction, exchange identity, as-of source selection or target construction. A qualified source adapter and independently witnessed per-event recording remain required.",
    "Both policies share training targets and local features; only the candidate adds leader momentum. Original policy execution assumptions, unknown outcomes, full-calendar comparisons and all five controls/contrasts remain unchanged.",
    "Synthetic results are method checks only. No inference, new market observations, authenticated enrollment, target-matched execution validation, research advancement or deployment is authorized.",
]


def require(ok):
    if not ok:
        raise ValueError("Frozen model origin did not verify")


def methods():
    return {**trial.methods(), str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))}


def stamp(v):
    return trial.execution.integer(v)


def number(v, limit=1000):
    require(type(v) is str and re.fullmatch(r"-?(0|[1-9][0-9]{0,3})(\.[0-9]{1,6})?", v))
    q = Fraction(v)
    require(abs(q) <= limit)
    return q


def inputs(row):
    return [
        Fraction(1),
        number(row["local_momentum_bps"]) / 10,
        number(row["local_imbalance"], 1),
        number(row["leader_momentum_bps"]) / 10,
    ]


def solve(x, y):
    """Exact small ridge normal equation; no floating-point linear algebra."""
    d = len(x[0])
    matrix = [
        [
            sum((r[i] * r[j] for r in x), Fraction(0)) + (1 if i == j and i > 0 else 0)
            for j in range(d)
        ]
        + [sum((r[i] * t for r, t in zip(x, y, strict=True)), Fraction(0))]
        for i in range(d)
    ]
    for i in range(d):
        require(matrix[i][i] != 0)
        divisor = matrix[i][i]
        matrix[i] = [v / divisor for v in matrix[i]]
        for j in range(d):
            if j != i:
                scale = matrix[j][i]
                matrix[j] = [a - scale * b for a, b in zip(matrix[j], matrix[i], strict=True)]
    return [[str(row[-1].numerator), str(row[-1].denominator)] for row in matrix]


def request(value):
    require(
        type(value) is dict
        and set(value)
        == {"schema_version", "evidence_kind", "clock", "training_cutoff_ms", "model_available_ms"}
    )
    require(type(value["schema_version"]) is int and value["schema_version"] == 1)
    require(value["evidence_kind"] in ("synthetic", "user_supplied"))
    require(
        value["clock"]
        == (
            "synthetic_time_ms"
            if value["evidence_kind"] == "synthetic"
            else "declared_writer_time_ms"
        )
    )
    require(
        all(
            type(value[k]) is int and 0 <= value[k] <= 9000000000
            for k in ("training_cutoff_ms", "model_available_ms")
        )
    )
    require(value["training_cutoff_ms"] < value["model_available_ms"])
    return core.strict_json(core.encoded(value))


def train(config, raw):
    c = request(config)
    require(type(raw) is bytes and 0 < len(raw) <= trial.MAX_BYTES)
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    require(reader.fieldnames == list(TRAIN))
    rows = []
    previous = -1
    for row in reader:
        require(
            len(rows) < RECIPE["training_points_max"]
            and set(row) == set(TRAIN)
            and all(type(v) is str for v in row.values())
        )
        t = stamp(row["observation_time_ms"])
        cutoff, available, end, label = (
            stamp(row[k])
            for k in (
                "feature_cutoff_ns",
                "feature_available_ns",
                "target_end_ms",
                "label_available_ns",
            )
        )
        require(previous < t and cutoff <= available < t * trial.NS)
        require(
            end == t + RECIPE["horizon_ms"]
            and end * trial.NS <= label <= c["training_cutoff_ms"] * trial.NS
        )
        previous = t
        rows.append((inputs(row), number(row["target_bps"])))
    require(len(rows) >= RECIPE["training_points_min"])
    payload = dict(
        kind="FROZEN_LOCAL_CROSS_MODEL_V1",
        request=c,
        recipe=RECIPE,
        instrument="BTC-USDT-SWAP",
        training_csv=raw.decode("utf-8"),
        training_sha256=trial.digest(raw),
        training_points=len(rows),
        coefficients={
            name: solve([x[:d] for x, _ in rows], [y for _, y in rows])
            for name, d in (("baseline", 3), ("candidate", 4))
        },
        methods=methods(),
        creation_time_authenticated=False,
        source_origin_authenticated=False,
        deployment_authorized=False,
        limitations=list(LIMITS),
    )
    model = dict(model_id=trial.digest(core.encoded(payload)), payload=payload)
    require(len(core.encoded(model)) <= trial.MAX_BYTES)
    return model


def verify_model(raw, expected_id):
    require(type(raw) is bytes and 0 < len(raw) <= trial.MAX_BYTES)
    require(type(expected_id) is str and re.fullmatch(r"[0-9a-f]{64}", expected_id))
    model = core.strict_json(raw)
    require(set(model) == {"model_id", "payload"} and model["model_id"] == expected_id)
    require(trial.digest(core.encoded(model["payload"])) == expected_id)
    fresh = train(model["payload"]["request"], model["payload"]["training_csv"].encode())
    require(design_restore.equivalent(model, fresh))
    return model


def fit(config, training_raw, out):
    model = train(config, training_raw)
    out = Path(out)
    trial.execution.forecast_packet.permitted(out, config["evidence_kind"])
    out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    core.save(out, model)
    out.chmod(0o600)
    return model


def forecast(weights, features):
    exact = sum(
        (Fraction(int(n), int(d)) * x for (n, d), x in zip(weights, features, strict=True)),
        Fraction(0),
    )
    scale = 10**12
    scaled = abs(exact) * scale
    whole, remainder = divmod(scaled.numerator, scaled.denominator)
    if 2 * remainder > scaled.denominator or (2 * remainder == scaled.denominator and whole % 2):
        whole += 1
    sign = "-" if exact < 0 and whole else ""
    return f"{sign}{whole // scale}.{whole % scale:012d}"


def csv_bytes(rows, fields):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode()


def decisions(model, contract, raw):
    c = model["payload"]["request"]
    require(
        c["evidence_kind"] == contract["request"]["evidence_kind"]
        and c["clock"] == contract["request"]["clock"]
    )
    first = contract["request"]["calendar"]["start_ms"]
    require(
        c["training_cutoff_ms"] + RECIPE["embargo_ms"] <= first and c["model_available_ms"] < first
    )
    rows = []
    for row in trial.parsed(raw, FEATURES, contract):
        derived = {k: row[k] for k in trial.DECISIONS if k in row}
        if trial.availability(row, "decision_status", FEATURES):
            cutoff, available, delivered = (
                stamp(row[k])
                for k in ("feature_cutoff_ns", "feature_available_ns", "forecast_available_ns")
            )
            require(cutoff <= available <= delivered < stamp(row["decision_time_ms"]) * trial.NS)
            require(c["model_available_ms"] * trial.NS <= delivered)
            x = inputs(row)
            for name, d in (("baseline", 3), ("candidate", 4)):
                derived[name + "_prediction_bps"] = forecast(
                    model["payload"]["coefficients"][name], x[:d]
                )
        else:
            derived.update(baseline_prediction_bps="", candidate_prediction_bps="")
        rows.append(derived)
    result = csv_bytes(rows, trial.DECISIONS)
    trial.actions(contract, result)
    return result


def predict(model_path, expected_model_id, contract, feature_path, out):
    model_raw = trial.execution.read(model_path, trial.MAX_BYTES)
    model = verify_model(model_raw, expected_model_id)
    # Model integrity is checked before any evaluation features are opened.
    raw = trial.execution.read(feature_path, trial.MAX_BYTES)
    derived = decisions(model, contract, raw)
    out = Path(out)
    trial.execution.forecast_packet.permitted(out, model["payload"]["request"]["evidence_kind"])
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    receipt = trial.record(contract, derived, out / "journal")
    (out / "model.json").write_bytes(model_raw)
    (out / "features.csv").write_bytes(raw)
    payload = dict(
        kind="FROZEN_MODEL_DECISION_ORIGIN_V1",
        model_id=expected_model_id,
        model_sha256=trial.digest(model_raw),
        features_sha256=trial.digest(raw),
        journal_id=receipt["journal_id"],
        methods=methods(),
        creation_time_authenticated=False,
        feature_origin_authenticated=False,
        live_prediction_delivery_verified=False,
        deployment_authorized=False,
    )
    origin = dict(origin_id=trial.digest(core.encoded(payload)), payload=payload)
    core.save(out / "origin.json", origin)
    core.save(
        out / "checksums.json",
        {str(p.relative_to(out)): core.sha(p) for p in out.rglob("*") if p.is_file()},
    )
    verify_origin(out, origin["origin_id"])
    return origin


def verify_origin(out, expected_id):
    out = Path(out)
    require(
        out.is_dir()
        and not out.is_symlink()
        and type(expected_id) is str
        and re.fullmatch(r"[0-9a-f]{64}", expected_id)
    )
    require(
        {p.name for p in out.iterdir()}
        == {"journal", "model.json", "features.csv", "origin.json", "checksums.json"}
    )
    origin = core.strict_json(trial.execution.read(out / "origin.json", 65536))
    require(
        set(origin) == {"origin_id", "payload"}
        and origin["origin_id"] == expected_id
        and trial.digest(core.encoded(origin["payload"])) == expected_id
    )
    p = origin["payload"]
    model_raw = trial.execution.read(out / "model.json", trial.MAX_BYTES)
    require(trial.digest(model_raw) == p["model_sha256"])
    model = verify_model(model_raw, p["model_id"])
    c, derived, _, _ = trial.verify_journal(out / "journal", p["journal_id"])
    raw = trial.execution.read(out / "features.csv", trial.MAX_BYTES)
    require(trial.digest(raw) == p["features_sha256"] and decisions(model, c, raw) == derived)
    expected = dict(
        kind="FROZEN_MODEL_DECISION_ORIGIN_V1",
        model_id=model["model_id"],
        model_sha256=trial.digest(model_raw),
        features_sha256=trial.digest(raw),
        journal_id=p["journal_id"],
        methods=methods(),
        creation_time_authenticated=False,
        feature_origin_authenticated=False,
        live_prediction_delivery_verified=False,
        deployment_authorized=False,
    )
    require(design_restore.equivalent(p, expected))
    require(
        core.strict_json(trial.execution.read(out / "checksums.json", 65536))
        == {
            str(f.relative_to(out)): core.sha(f)
            for f in out.rglob("*")
            if f.is_file() and f != out / "checksums.json"
        }
    )
    return origin


def score(origin_dir, expected_id, labels, out):
    origin = verify_origin(origin_dir, expected_id)
    return trial.score(Path(origin_dir) / "journal", labels, origin["payload"]["journal_id"], out)


def verify_score(origin_dir, expected_id, result):
    origin = verify_origin(origin_dir, expected_id)
    return trial.verify_result(result, origin["payload"]["journal_id"])


def demonstration(out):
    out = Path(out)
    require(not out.exists())
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        config = core.strict_json((EXAMPLE / "request.json").read_bytes())
        model = fit(config, (EXAMPLE / "training.csv").read_bytes(), root / "model.json")
        c = trial.contract(core.strict_json((trial.EXAMPLE / "request.json").read_bytes()))
        origin = predict(
            root / "model.json", model["model_id"], c, EXAMPLE / "features.csv", root / "origin"
        )
        (root / "model.json").unlink()
        results = {
            name: score(
                root / "origin",
                origin["origin_id"],
                trial.EXAMPLE / ("labels-" + name + ".csv"),
                root / name,
            )
            for name in ("complete", "missing")
        }
        summary = dict(
            kind="SYNTHETIC_FROZEN_MODEL_TO_DECISION_DEMONSTRATION_V1",
            model_id=model["model_id"],
            origin_id=origin["origin_id"],
            journal_id=origin["payload"]["journal_id"],
            training_points=model["payload"]["training_points"],
            recipe=RECIPE,
            declared_times=config,
            cases={
                name: {k: r[k] for k in ("status", "policies", "contrasts", "missing_label_rows")}
                for name, r in results.items()
            },
            example_sha256={
                str(p.relative_to(core.ROOT)): core.sha(p)
                for p in (
                    *sorted(EXAMPLE.iterdir()),
                    trial.EXAMPLE / "request.json",
                    trial.EXAMPLE / "labels-complete.csv",
                    trial.EXAMPLE / "labels-missing.csv",
                )
            },
            real_market_evidence=False,
            creation_time_authenticated=False,
            research_advancement_authorized=False,
            deployment_authorized=False,
            methods=methods(),
            limitations=list(LIMITS),
        )
        core.save(root / "demonstration.json", summary)
        text = "# Synthetic frozen-model decision workflow\n\n**Invented method demonstration only. No authenticated chronology, market finding or deployment authorization.**\n\n"
        text += f"Training points: {summary['training_points']}. Two fixed ridge models, one common training target and fixed physical feature scales.\n\nModel `{model['model_id']}`\n\nOrigin `{origin['origin_id']}`\n\nDecision journal `{origin['payload']['journal_id']}`\n\n"
        text += "The verified model is admitted before evaluation features. Both score cases retain the same model, forecasts and policy actions. Later missing measurements do not refit a model or select a policy.\n\n"
        coefficient_rows = []
        text += "| Model | Normalized feature | Exact coefficient (bps) |\n|---|---|---:|\n"
        for name in ("baseline", "candidate"):
            for feature, (n, d) in zip(
                RECIPE[name + "_features"], model["payload"]["coefficients"][name], strict=True
            ):
                coefficient_rows.append([name, feature, str(Fraction(int(n), int(d)))])
                text += "| " + " | ".join(coefficient_rows[-1]) + " |\n"
        text += "\n"
        text += (
            "- [Complete synthetic measurements](complete/README.md)\n- [Missing synthetic measurement](missing/README.md)\n\n"
            + "\n".join("- " + v for v in LIMITS)
            + "\n"
        )
        (root / "README.md").write_text(text)
        page = (
            '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Frozen model to policy journal</title><style>'
            + trial.STYLE
            + "</style><h1>Frozen model to policy journal</h1><p><strong>Invented method demonstration only. No authenticated chronology, market finding or deployment authorization.</strong></p>"
        )
        page += f"<p>{summary['training_points']} training points; fixed ridge=1; local features versus the same local features plus Binance momentum. Exact rational coefficients; exported forecasts rounded to 12 decimals.</p>"
        page += '<div class="scroll" tabindex="0"><table><thead><tr><th>Model</th><th>Normalized feature</th><th>Exact coefficient (bps)</th></tr></thead><tbody>'
        page += (
            "".join(
                "<tr>" + "".join("<td>" + escape(cell) + "</td>" for cell in row) + "</tr>"
                for row in coefficient_rows
            )
            + "</tbody></table></div>"
        )
        page += (
            "<dl>"
            + "".join(
                "<dt>" + escape(k) + "</dt><dd><code>" + escape(summary[k]) + "</code></dd>"
                for k in ("model_id", "origin_id", "journal_id")
            )
            + "</dl>"
        )
        for name, result in results.items():
            page += (
                "<section><h2>"
                + name
                + " measurements</h2>"
                + trial.render(result)[1].split("<main>", 1)[1].split("</main>", 1)[0]
                + "</section>"
            )
        page += "<ul>" + "".join("<li>" + escape(v) + "</li>" for v in LIMITS) + "</ul></html>"
        (root / "report.html").write_text(page)
        core.save(
            root / "checksums.json",
            {str(p.relative_to(root)): core.sha(p) for p in root.rglob("*") if p.is_file()},
        )
        shutil.copytree(root, out)
    return summary


def verify_demonstration(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    files = list(out.rglob("*"))
    require(len(files) <= 60 and all(not p.is_symlink() for p in files))
    for p in files:
        if p.is_file():
            trial.execution.read(p, 8000000)
    with tempfile.TemporaryDirectory() as directory:
        fresh = Path(directory) / "fresh"
        result = demonstration(fresh)
        require(
            {str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*") if p.is_file()}
            == {str(p.relative_to(fresh)): p.read_bytes() for p in fresh.rglob("*") if p.is_file()}
        )
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    p = commands.add_parser("fit")
    for key in ("request", "training", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    p = commands.add_parser("predict")
    for key in ("model", "contract", "features", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--expected-model-id", required=True)
    for mode in ("verify-origin", "score", "verify-score"):
        p = commands.add_parser(mode)
        p.add_argument("--origin", type=Path, required=True)
        p.add_argument("--expected-origin-id", required=True)
        for key in {"score": ["labels", "out"], "verify-score": ["result"]}.get(mode, []):
            p.add_argument("--" + key, type=Path, required=True)
    for mode in ("demonstration", "verify-demonstration"):
        p = commands.add_parser(mode)
        p.add_argument("--out", type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        if a.mode == "fit":
            result = fit(
                core.strict_json(trial.execution.read(a.request, 65536)),
                trial.execution.read(a.training, trial.MAX_BYTES),
                a.out,
            )
            print(result["model_id"])
        elif a.mode == "predict":
            result = predict(
                a.model,
                a.expected_model_id,
                core.strict_json(trial.execution.read(a.contract, 65536)),
                a.features,
                a.out,
            )
            print(result["origin_id"])
        else:
            if a.mode == "verify-origin":
                verify_origin(a.origin, a.expected_origin_id)
            elif a.mode == "score":
                score(a.origin, a.expected_origin_id, a.labels, a.out)
            elif a.mode == "verify-score":
                verify_score(a.origin, a.expected_origin_id, a.result)
            elif a.mode == "demonstration":
                demonstration(a.out)
            else:
                verify_demonstration(a.out)
            print(
                "VERIFIED_OFFLINE_MODEL_WORKFLOW; no authenticated timing, inference or deployment."
            )
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        RecursionError,
        UnicodeError,
        csv.Error,
    ):
        print(
            "BLOCKED_MODEL_ORIGIN: frozen model, causal declarations, full calendar and original pins required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Verify existing V1 evidence and reproduce its final presentation; no new study."""

import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import re
import shutil
from string import Template
import textwrap

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "reports/v1_closeout_20261201"
FILES = {"README.md", "final-memo.pdf", "index.html", "v1-decision.json", "loss-contributions.svg"}
SOURCE = "https://github.com/evananann/crypto-exec-lab/blob/main/reports"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def derive():
    inputs = {}

    def evidence(name):
        path = ROOT / name
        inventory = path.parent / "checksums.json"
        if path.is_symlink() or sha(path) != json.loads(inventory.read_text())[path.name]:
            raise ValueError("closeout evidence checksum mismatch")
        inputs[name] = sha(path)
        inputs[str(inventory.relative_to(ROOT))] = sha(inventory)
        return json.loads(path.read_bytes())

    formal = evidence("reports/formal_decision_20261123/decision.json")
    costs = evidence("reports/latency_cost_20261124/analysis.json")["phases"]["full"]
    initial = evidence("reports/native_forecast_20261130/result.json")
    replication = evidence("reports/cross_date_forecast_20261130/summary.json")
    attribution = evidence("reports/error_attribution_20261201/result.json")
    chart = ROOT / "reports/error_attribution_20261201/contributions.svg"
    if sha(chart) != json.loads((chart.parent / "checksums.json").read_text())[chart.name]:
        raise ValueError("closeout chart checksum mismatch")
    inputs[str(chart.relative_to(ROOT))] = sha(chart)
    from research.autolab.controller import FROZEN

    bindings = 0
    for name, key in FROZEN:
        inputs[name] = sha(ROOT / name)
        bindings += len(json.loads((ROOT / name).read_text())[key])
    for name in (
        "research/v1_closeout.py",
        "research/presentation/v1_memo.md",
        "research/presentation/v1_index.html",
    ):
        inputs[name] = sha(ROOT / name)
    pairs = []
    for window in attribution["windows"].values():
        for lag in (0, 100, 500, 1000):
            pairs.append(window["comparisons"][f"local_plus_binance_lag_{lag}_vs_local"])
    valid = {}
    for day in ("2023-09-03", "2023-09-04"):
        value = evidence(f"reports/cross_date_forecast_20261130/{day}-result.json")
        if value["status"] != "DESCRIPTIVE_ONLY":
            raise ValueError("V1 valid-date disposition changed")
        valid[day] = value["eligible_points"]
    blocked = evidence("reports/cross_date_forecast_20261130/2023-09-02-result.json")
    if (
        formal["original_scientific_conclusion"] != "inconclusive_missing_coverage_or_precision"
        or formal["deployment_decision"] != "DO_NOT_DEPLOY"
        or replication["status"] != "BLOCKED_INCOMPLETE_REPLICATION"
        or blocked["status"] != "BLOCKED_SOURCE_PROFILE"
        or blocked["eligible_points"] is not None
    ):
        raise ValueError("V1 scientific disposition changed; do not silently promote the closeout")
    return dict(
        schema_version=1,
        case_study_version="V1",
        as_of="2026-12-01",
        project_lifecycle="V1_CLOSED_WITH_LIMITATIONS",
        scientific_conclusion=formal["original_scientific_conclusion"],
        deployment_decision="DO_NOT_DEPLOY",
        economic_execution_value="UNESTABLISHED",
        question="Does Binance information improve an OKX execution decision after costs compared with OKX alone?",
        primary=formal["primary_phases"]["full"],
        holdout=formal["primary_phases"]["holdout"],
        round_trip=dict(
            scope="POST_RELEASE_EXPLORATORY_QUOTE_COUNTERFACTUAL",
            denominator="entry-price notional",
            delay_ms=50,
            fee_bps_per_fill=5,
            common_points=costs["common_opportunities"],
            dates=costs["occupied_days"],
            before_fee_bps=costs["cells"]["50/0"]["equal_day_mean"]["roundtrip_entry_notional_bps"],
            after_fee_bps=costs["cells"]["50/5"]["equal_day_mean"]["roundtrip_entry_notional_bps"],
        ),
        forecasts=dict(
            initial_evaluation_points=initial["phases"]["evaluation"]["count"],
            valid_replication_points=valid,
            replication_status=replication["status"],
            blocked_date=blocked,
        ),
        attribution=dict(
            scope=attribution["status"],
            thresholds=attribution["thresholds"],
            comparisons=len(pairs),
            ordinary_mse_harm=sum(
                p["groups"]["ordinary"]["mse_contribution_bps_squared"] < 0 for p in pairs
            ),
            large_mse_gain=sum(
                p["groups"]["large"]["mse_contribution_bps_squared"] > 0 for p in pairs
            ),
            extreme_mse_gain=sum(
                p["groups"]["extreme"]["mse_contribution_bps_squared"] > 0 for p in pairs
            ),
            extreme_mse_harm=sum(
                p["groups"]["extreme"]["mse_contribution_bps_squared"] < 0 for p in pairs
            ),
        ),
        frozen_source_bindings=bindings,
        inputs_sha256=dict(sorted(inputs.items())),
        closure_boundary="V1 scope is complete. New models, data, hypotheses and source-admission rules require a separately scoped V2.",
        automatic_new_experiments=False,
        new_market_observations=0,
        models_refitted=False,
        deployment_authorized=False,
    )


def substitutions(data):
    primary, costs, forecasts, attribution = (
        data["primary"],
        data["round_trip"],
        data["forecasts"],
        data["attribution"],
    )
    return dict(
        eligible=str(primary["eligible_slots"]),
        planned=str(primary["planned_slots"]),
        dates=str(primary["occupied_days"]),
        holdout_dates=str(data["holdout"]["occupied_days"]),
        primary_mean=f"{primary['equal_day_mean_bps']:.4f}",
        cost_points=f"{costs['common_points']:,}",
        cost_dates=str(costs["dates"]),
        before_fee=f"{costs['before_fee_bps']:+.4f}",
        after_fee=f"{costs['after_fee_bps']:.4f}",
        initial_points=f"{forecasts['initial_evaluation_points']:,}",
        additional_points=f"{sum(forecasts['valid_replication_points'].values()):,}",
        training_points=f"{attribution['thresholds']['training_points']:,}",
        ordinary_harm=str(attribution["ordinary_mse_harm"]),
        large_gain=str(attribution["large_mse_gain"]),
        extreme_gain=str(attribution["extreme_mse_gain"]),
        extreme_harm=str(attribution["extreme_mse_harm"]),
        bindings=str(data["frozen_source_bindings"]),
        source=SOURCE,
    )


def texts(data):
    values = substitutions(data)
    memo = Template((ROOT / "research/presentation/v1_memo.md").read_text()).substitute(values)
    html = Template((ROOT / "research/presentation/v1_index.html").read_text()).substitute(
        {k: escape(v, quote=True) for k, v in values.items()}
    )
    return memo, html


def pdf_memo(path, memo):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_pdf import PdfPages

    pages = memo.split("<!-- pagebreak -->")
    if len(pages) != 2:
        raise ValueError("the V1 memo must have exactly two declared pages")
    metadata = dict(
        Title="crypto-exec-lab — final V1 research memo",
        Subject="Inconclusive evidence; do not deploy",
        CreationDate=None,
        ModDate=None,
    )
    with PdfPages(path, metadata=metadata) as pdf:
        for number, body in enumerate(pages, 1):
            fig = Figure(figsize=(8.27, 11.69))
            y = 0.94
            for raw in body.strip().splitlines():
                line = raw.strip()
                if not line:
                    y -= 0.010
                    continue
                if line.startswith("# "):
                    content = line[2:]
                    size, step, color = 15, 0.025, "#173e3c"
                elif line.startswith("## "):
                    content = line[3:]
                    y -= 0.008
                    size, step, color = 11.5, 0.019, "#173e3c"
                else:
                    content = re.sub(r"[`*]", "", line)
                    size, step, color = 9.5, 0.0155, "#1d2d36"
                for piece in textwrap.wrap(
                    content, width=74 if size > 12 else 106, break_long_words=False
                ):
                    if y < 0.075:
                        raise ValueError("memo text exceeds its page; shorten the presentation")
                    fig.text(
                        0.075,
                        y,
                        piece,
                        fontsize=size,
                        color=color,
                        va="top",
                        fontfamily="DejaVu Sans",
                    )
                    y -= step
            fig.text(
                0.075,
                0.035,
                "crypto-exec-lab | Evidence and reproduction",
                fontsize=8,
                color="#1d615b",
                url="https://github.com/evananann/crypto-exec-lab/blob/main/docs/V1_CLOSEOUT.md",
            )
            fig.text(0.90, 0.035, str(number), fontsize=8)
            pdf.savefig(fig)


def _write_bundle(output):
    data = derive()
    memo, html = texts(data)
    output.mkdir(parents=True, exist_ok=False)
    (output / "README.md").write_text(memo)
    (output / "index.html").write_text(html)
    (output / "v1-decision.json").write_text(
        json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n"
    )
    shutil.copyfile(
        ROOT / "reports/error_attribution_20261201/contributions.svg",
        output / "loss-contributions.svg",
    )
    pdf_memo(output / "final-memo.pdf", memo)
    (output / "checksums.json").write_text(
        json.dumps({name: sha(output / name) for name in sorted(FILES)}, sort_keys=True, indent=2)
        + "\n"
    )
    verify_package(output)
    return data


def verify_package(folder=PACKAGE):
    """Standard-library presentation audit; scientific replay remains a separate step."""
    inventory = json.loads((folder / "checksums.json").read_text())
    if set(inventory) != FILES or {p.name for p in folder.iterdir()} != FILES | {"checksums.json"}:
        raise ValueError("unexpected V1 package membership")
    for name, expected in inventory.items():
        path = folder / name
        if path.is_symlink() or not path.is_file() or sha(path) != expected:
            raise ValueError("V1 package checksum mismatch")
    data = derive()
    if json.loads((folder / "v1-decision.json").read_text()) != data:
        raise ValueError("V1 disposition or source snapshot differs")
    memo, html = texts(data)
    if (folder / "README.md").read_text() != memo or (folder / "index.html").read_text() != html:
        raise ValueError("V1 presentation differs from its decision")
    if (
        sha(folder / "loss-contributions.svg")
        != data["inputs_sha256"]["reports/error_attribution_20261201/contributions.svg"]
    ):
        raise ValueError("V1 chart source differs")
    if len(re.findall(rb"/Type /Page\b", (folder / "final-memo.pdf").read_bytes())) != 2:
        raise ValueError("V1 memo page count differs")
    return dict(
        project_lifecycle=data["project_lifecycle"],
        scientific_conclusion=data["scientific_conclusion"],
        deployment_decision=data["deployment_decision"],
        presentation_verified=True,
    )


def reproduce(output):
    if output.exists():
        raise FileExistsError("choose a fresh demonstration directory")
    from research.autolab import controller

    config = controller.load_plan()
    frozen = controller.frozen_integrity(config)
    controller.released_integrity(config)
    data = _write_bundle(output)
    if frozen["verified_source_bindings"] != data["frozen_source_bindings"]:
        raise ValueError("frozen source count differs")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    # A managed workspace can have a read-only home; keep presentation caches temporary.
    import os
    import tempfile

    with tempfile.TemporaryDirectory(prefix="v1-render-cache-") as v1_cache_dir:
        os.environ.setdefault("MPLCONFIGDIR", str(Path(v1_cache_dir) / "matplotlib"))
        os.environ.setdefault("XDG_CACHE_HOME", v1_cache_dir)
        value = reproduce(args.out)
    print(f"V1 closeout reproduced: {args.out}")
    print(
        f"Project: {value['project_lifecycle']}; science: {value['scientific_conclusion']}; decision: DO_NOT_DEPLOY"
    )
    print("Verified existing evidence; no new observations, fitting or trading.")

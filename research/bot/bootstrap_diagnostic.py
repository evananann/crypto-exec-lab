"""Finite synthetic operating characteristics of the unchanged forecast benchmark screen."""

import argparse
from collections import Counter
import csv
from fractions import Fraction
import hashlib
import io
import math
from pathlib import Path
from random import Random
from statistics import NormalDist
import tempfile

from research.bot import core, decisions, uncertainty, brief

PLAN = Path(__file__).with_name("examples") / "bootstrap-operating-plan.json"
PLAN_SHA256 = "39c2495459d6b71b159b9eadaf21114911985e16eb5a6307b61bbe954d8ebe47"
PUBLICATION = core.ROOT / "reports/bootstrap_operating_characteristics_20261208"
TRACE_FIELDS = (
    "positive_probability",
    "persistence",
    "block_ms",
    "trial",
    "target_seed",
    "bootstrap_seed",
    "source_csv_sha256",
    "positive_targets",
    "interval_status",
    "verdict",
    "baseline_mean_gain_bps",
    "zero_mean_gain_bps",
    "baseline_lower",
    "baseline_upper",
    "zero_lower",
    "zero_upper",
    "issued_and_covered",
    "any_false_claim",
    "all_control_screen_passed",
)
LIMITS = [
    "Synthetic method diagnostic, not market evidence, cross-venue alpha, execution validation, independent holdout evaluation or a power guarantee for real observations.",
    "Targets are stationary binary refresh chains with known marginal probability and persistence. Baseline and candidate forecasts are constants, so every forecast is available before its label. This stylized process is not a fitted trading model.",
    "The null case gives both controls zero true expected MAE reduction; the alternative gives positive reductions. Persistent targets deliberately challenge the independent-block approximation. A failure under that stress is not proof of an implementation bug.",
    "The paired gain series against the two controls are exactly proportional in this construction. This exercises the two-control code path, not calibration across diverse candidates or arbitrary cross-comparison dependence.",
    "All twelve fixed cells and every trial remain. Neither a block length nor a candidate is selected or qualified. Common random numbers pair cells; their estimates must not be treated as independent replications or pooled observations.",
    "Each rate has a pointwise 95% Wilson Monte Carlo interval across independent seeded synthetic trials within that cell. These intervals describe simulation sampling precision, not market uncertainty or simultaneous coverage across the diagnostic grid.",
    "No-interval trials stay in screen/false-claim denominators. Issued-and-covered frequency uses all trials; interval coverage conditional on issuance has its own explicit denominator. Missing intervals are never counted as covered.",
    "The fixed 500 bootstrap draws are the existing supported reporting minimum, not proof of tail accuracy. The 20-block floor does not establish independence, coverage or power.",
    "The experiment exercises unchanged CSV validation, descriptive loss evaluation and the actual benchmark assessment/paired bootstrap. It does not run or enroll a market campaign, authenticate source timing or validate the normal-model design planner.",
    "All original publications and closed campaign verdicts remain unchanged. New market observations: zero; research advancement and deployment remain unauthorized.",
]


def require(ok):
    if not ok:
        raise ValueError("Synthetic bootstrap diagnostic did not verify.")


def seed(master, trial, kind):
    return int.from_bytes(hashlib.sha256(f"{master}:{trial}:{kind}".encode()).digest()[:4], "big")


def targets(probability, persistence, count, random_seed):
    require(type(count) is int and 1 <= count <= 10000)
    require(
        all(
            type(x) in (int, float) and math.isfinite(x) and 0 <= x <= 1
            for x in (probability, persistence)
        )
    )
    rng = Random(random_seed)
    state = 1 if rng.random() < probability else -1
    result = [state]
    for _ in range(count - 1):
        keep, new = rng.random(), rng.random()
        if keep >= persistence:
            state = 1 if new < probability else -1
        result.append(state)
    return result


def true_gains(probability):
    mean = 2 * Fraction(str(probability)) - 1
    return dict(baseline=float(mean), zero=float(mean / 2))


def wilson(successes, trials):
    require(type(trials) is int and type(successes) is int and 0 <= successes <= trials)
    if trials == 0:
        return dict(successes=0, trials=0, rate=None, mc_ci_95=None)
    z = NormalDist().inv_cdf(0.975)
    p = successes / trials
    denom = 1 + z * z / trials
    center = (p + z * z / (2 * trials)) / denom
    half = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denom
    return dict(
        successes=successes,
        trials=trials,
        rate=p,
        mc_ci_95=[max(0.0, center - half), min(1.0, center + half)],
    )


def source_files(root, values):
    start = 1000000
    grid = 1000
    end = start + len(values) * grid
    data = root / "predictions.csv"
    meta = root / "metadata.json"
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=core.FORECAST_FIELDS, lineterminator="\n")
    writer.writeheader()
    for i, value in enumerate(values):
        stamp = start + i * grid
        writer.writerow(
            dict(
                zip(
                    core.FORECAST_FIELDS,
                    [f"synthetic-{i}", stamp, "1", "", stamp - 1, "-0.5", "0.5", value],
                )
            )
        )
    data.write_text(stream.getvalue())
    core.save(
        meta,
        dict(
            schema_version=1,
            family=core.FAMILIES[0],
            evidence_kind="synthetic",
            clock="synthetic_time_ms",
            instrument="SYNTHETIC_BINARY_TARGET",
            calendar=dict(start_ms=start, end_ms=end, grid_ms=grid),
            data_end_ms=end + 1000,
            model_training_end_ms=start - 1,
            horizon_ms=1000,
            limitations=[
                "Invented targets and constant forecasts; no empirical market or execution claim."
            ],
        ),
    )
    return data, meta


def trial(values, blocks, bootstrap_seed):
    with tempfile.TemporaryDirectory() as directory:
        data, meta = source_files(Path(directory), values)
        descriptive = core.prepare(
            "Does the candidate improve a forecast?",
            core.FAMILIES[0],
            "csv",
            dict(metric="mae", horizon_ms=1000),
            data,
            meta,
            None,
        )
        raw = core.evaluate(descriptive)
        results = []
        for block in blocks:
            inf = dict(block_ms=block, replications=500, seed=bootstrap_seed, minimum_effect=0)
            p = core.prepare(
                "Does the candidate improve a forecast?",
                core.FAMILIES[0],
                "csv",
                dict(metric="mae", horizon_ms=1000),
                data,
                meta,
                inf,
            )
            core.validate_protocol(p)
            result = decisions.assess(p, raw, decisions.policy(inf, 2))
            core.validate_protocol(p)
            results.append(result)
        return results, core.sha(data)


def record(result, truth):
    intervals = result["simultaneous_uncertainty"]
    issued = intervals["performed"]
    covered = (
        None
        if not issued
        else all(
            intervals["intervals"][name]["lower"] - 1e-12
            <= truth[name]
            <= intervals["intervals"][name]["upper"] + 1e-12
            for name in decisions.BENCHMARKS
        )
    )
    false_claim = bool(
        issued
        and any(
            truth[name] <= 0
            and result["benchmarks"][name]["observed_clear"]
            and intervals["intervals"][name]["lower"] > 1e-12
            for name in decisions.BENCHMARKS
        )
    )
    row = dict(
        interval_status=intervals["status"],
        verdict=result["verdict"],
        issued_and_covered=covered,
        any_false_claim=false_claim,
        all_control_screen_passed=result["verdict"] == "FURTHER_RESEARCH_ONLY",
    )
    for name in decisions.BENCHMARKS:
        row[name + "_mean_gain_bps"] = result["benchmarks"][name]["loss_reduction"]
        for end in ("lower", "upper"):
            row[name + "_" + end] = intervals["intervals"][name][end] if issued else None
    return row


def simulate(trials=100):
    require(type(trials) is int and 1 <= trials <= 100)
    all_rows = []
    cells = []
    for probability in (0.5, 0.65):
        truth = true_gains(probability)
        for persistence in (0.0, 0.8):
            groups = {b: [] for b in (1000, 3000, 6000)}
            for index in range(trials):
                target_seed = seed(20261208, index, "target")
                boot = seed(20261208, index, "bootstrap")
                values = targets(probability, persistence, 120, target_seed)
                results, checksum = trial(values, list(groups), boot)
                for block, result in zip(groups, results):
                    r = dict(
                        positive_probability=probability,
                        persistence=persistence,
                        block_ms=block,
                        trial=index,
                        target_seed=target_seed,
                        bootstrap_seed=boot,
                        source_csv_sha256=checksum,
                        positive_targets=values.count(1),
                        **record(result, truth),
                    )
                    groups[block].append(r)
                    all_rows.append(r)
            for block, rows in groups.items():
                issued = [r for r in rows if r["issued_and_covered"] is not None]
                covered = sum(r["issued_and_covered"] is True for r in rows)
                cells.append(
                    dict(
                        positive_probability=probability,
                        persistence=persistence,
                        block_ms=block,
                        planned_blocks=120000 // block,
                        trials=trials,
                        true_mean_mae_reduction_bps=truth,
                        interval_status_counts=dict(
                            sorted(Counter(r["interval_status"] for r in rows).items())
                        ),
                        intervals_issued=len(issued),
                        no_interval_trials=trials - len(issued),
                        family_false_claim_rate=None
                        if probability != 0.5
                        else wilson(sum(r["any_false_claim"] for r in rows), trials),
                        all_control_screen_rate=wilson(
                            sum(r["all_control_screen_passed"] for r in rows), trials
                        ),
                        issued_and_covered_frequency=wilson(covered, trials),
                        conditional_coverage_when_issued=wilson(covered, len(issued)),
                    )
                )
    return cells, all_rows


def methods():
    paths = [
        Path(__file__),
        PLAN,
        core.ROOT / "uv.lock",
        *(Path(m.__file__) for m in (core, decisions, uncertainty, brief)),
    ]
    return {str(p.relative_to(core.ROOT)): core.sha(p) for p in paths}


def calculate():
    require(core.sha(PLAN) == PLAN_SHA256)
    plan = core.strict_json(PLAN.read_bytes())
    before = methods()
    # Public reproduction is fixed. The smaller helper trial count is for tests,
    # never an export option or a selectable published sample.
    require(
        plan["trials_per_cell"] == 100
        and plan["points_per_trial"] == 120
        and plan["block_ms"] == [1000, 3000, 6000]
        and plan["bootstrap_replications"] == 500
    )
    for kind in ("target", "bootstrap"):
        require(len({seed(20261208, i, kind) for i in range(100)}) == 100)
    require(
        not (
            {seed(20261208, i, "target") for i in range(100)}
            & {seed(20261208, i, "bootstrap") for i in range(100)}
        )
    )
    cells, rows = simulate(100)
    require(before == methods() and core.sha(PLAN) == PLAN_SHA256)
    result = dict(
        schema_version=1,
        status="SYNTHETIC_BOOTSTRAP_OPERATING_CHARACTERISTICS",
        plan=plan,
        cells=cells,
        methods=before,
        trace_rows=len(rows),
        evidence_kind="synthetic",
        market_observations=0,
        market_campaign_enrolled=False,
        block_length_selected=False,
        formal_power_established=False,
        market_interval_coverage_validated=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        limitations=LIMITS,
    )
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=TRACE_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return result, stream.getvalue()


def chart_svg(result):
    from matplotlib import rc_context, rcParamsDefault
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_svg import FigureCanvasSVG
    from matplotlib.ticker import PercentFormatter

    settings = {key: value for key, value in rcParamsDefault.items() if key != "backend"}
    settings.update(
        {
            "svg.hashsalt": "cel-bootstrap-diagnostic-v1",
            "svg.fonttype": "none",
            "font.family": "DejaVu Sans",
            "font.size": 9,
        }
    )
    with rc_context(settings):
        figure = Figure(figsize=(9, 3.7))
        FigureCanvasSVG(figure)
        axes = figure.subplots(1, 2)
        figure.subplots_adjust(left=0.08, right=0.98, bottom=0.23, top=0.80, wspace=0.32)
        for persistence, color, marker, label in [
            (0.0, "#245e8d", "o", "Independent targets"),
            (0.8, "#b34e14", "s", "Persistent targets (rho = 0.8)"),
        ]:
            cells = [
                c
                for c in result["cells"]
                if c["positive_probability"] == 0.5 and c["persistence"] == persistence
            ]
            for axis, field in zip(
                axes, ["family_false_claim_rate", "conditional_coverage_when_issued"]
            ):
                rates = [c[field] for c in cells]
                axis.errorbar(
                    [c["block_ms"] / 1000 for c in cells],
                    [v["rate"] for v in rates],
                    yerr=[
                        [v["rate"] - v["mc_ci_95"][0] for v in rates],
                        [v["mc_ci_95"][1] - v["rate"] for v in rates],
                    ],
                    color=color,
                    marker=marker,
                    capsize=3,
                    label=label,
                )
        for axis in axes:
            axis.set_xticks([1, 3, 6])
            axis.set_xlabel("Fixed block duration (seconds)")
            axis.yaxis.set_major_formatter(PercentFormatter(1))
            axis.grid(alpha=0.2)
        axes[0].axhline(
            0.05, color="#555555", linestyle="--", linewidth=1, label="5% family error budget"
        )
        axes[0].set_ylabel("Trials with any false positive claim")
        axes[0].set_ylim(0, 0.4)
        axes[1].axhline(
            0.95, color="#555555", linestyle="--", linewidth=1, label="95% family coverage target"
        )
        axes[1].set_ylabel("Joint coverage, conditional on issuance")
        axes[1].set_ylim(0, 1.05)
        axes[0].legend(loc="upper right", fontsize=7)
        axes[1].legend(loc="lower right", fontsize=7)
        figure.suptitle("Known-null diagnostic: 100 synthetic trials per cell", y=0.95, fontsize=12)
        figure.text(
            0.5,
            0.04,
            "Bars: pointwise 95% Wilson Monte Carlo intervals. No block length is qualified.",
            ha="center",
            fontsize=8,
        )
        stream = io.StringIO()
        figure.savefig(stream, format="svg", metadata={"Date": None, "Creator": "crypto-exec-lab"})
        return "\n".join(line.rstrip() for line in stream.getvalue().splitlines()) + "\n"


def rate(value):
    if value is None:
        return "Not applicable"
    if value["rate"] is None:
        return "No intervals issued"
    lo, hi = value["mc_ci_95"]
    return f"{value['successes']}/{value['trials']} = {value['rate']:.3f} [{lo:.3f}, {hi:.3f}]"


def render(r):
    text = "# How does the actual bootstrap screen behave under known synthetic truths?\n\n"
    text += "**Synthetic method diagnostic. No market validation or block-size qualification.** All twelve cells and all trials remain. Brackets are pointwise 95% Wilson Monte Carlo intervals, not market confidence intervals.\n\n"
    text += "Targets are ±1 bps. The baseline always predicts −0.5 bps, candidate +0.5 bps and zero predicts zero. True MAE gains are (2p−1) against baseline and (2p−1)/2 against zero. At p=0.5 both null means are exactly zero; at p=0.65 gains are 0.30 and 0.15 bps. The target chain starts in its stationary distribution and retains its prior value with probability ρ, otherwise refreshing a Bernoulli(p) sign.\n\n"
    image = "![Known-null false claims and interval coverage](operating-characteristics.svg)"
    text += image + "\n\n"
    text += "| p | Persistence | Block ms | Blocks | Issued / trials | Any false positive claim under null | Both-control screen clears | Conditional simultaneous coverage when issued |\n|---|---|---:|---:|---:|---|---|---|\n"
    for c in r["cells"]:
        text += f"| {c['positive_probability']} | {c['persistence']} | {c['block_ms']} | {c['planned_blocks']} | {c['intervals_issued']}/{c['trials']} | {rate(c['family_false_claim_rate'])} | {rate(c['all_control_screen_rate'])} | {rate(c['conditional_coverage_when_issued'])} |\n"
    text += "\nThe JSON also reports issued-and-covered frequency over all trials and every no-interval status. The trace CSV retains all 1,200 scenario/trial decisions, source CSV hashes, seeds, means and both intervals. Common innovations pair cells; do not pool their rates.\n\n## Research decision\n\nKeep the original intervals exploratory. A reporting floor is not evidence that chosen blocks remove dependence. Do not choose a block size from this diagnostic or substitute these synthetic rates for a new-data design and justified dependence analysis. No forecast or study is advanced.\n\n## Limits\n\n"
    text += "\n".join("- " + v for v in LIMITS) + "\n"
    html = brief.html_document(text.replace(image, "")).replace(
        "<title>Research decision brief</title>", "<title>Synthetic bootstrap diagnostic</title>"
    )
    svg = chart_svg(r)
    html = html.replace(
        "</h1>",
        '</h1><figure style="margin:1em 0">'
        + svg[svg.index("<svg") : svg.index("</svg>") + 6]
        + "<figcaption>Known null only. Pointwise Monte Carlo intervals; no block length qualified.</figcaption></figure>",
        1,
    )
    html = html.replace("<svg ", '<svg style="max-width:100%;height:auto" ', 1)
    return text, html


def write(out):
    out = Path(out)
    if out.resolve().is_relative_to(core.ROOT):
        parts = out.resolve().relative_to(core.ROOT).parts
        require(
            (len(parts) > 2 and parts[:2] == ("data", "raw"))
            or (len(parts) == 2 and parts[0] == "reports")
        )
    r, trace = calculate()
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "result.json", r)
    md, html = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(html)
    (out / "trials.csv").write_text(trace)
    (out / "operating-characteristics.svg").write_text(chart_svg(r))
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    names = {
        "result.json",
        "README.md",
        "report.html",
        "trials.csv",
        "operating-characteristics.svg",
    }
    require({p.name for p in out.iterdir()} == names | {"checksums.json"})
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {n: core.sha(out / n) for n in names}
    )
    r, trace = calculate()
    require(core.encoded(core.strict_json((out / "result.json").read_bytes())) == core.encoded(r))
    md, html = render(r)
    require(
        (out / "README.md").read_text() == md
        and (out / "report.html").read_text() == html
        and (out / "trials.csv").read_text() == trace
        and (out / "operating-characteristics.svg").read_text() == chart_svg(r)
    )
    return r


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["export", "verify"])
    cli.add_argument("--out", type=Path, required=True)
    a = cli.parse_args(argv)
    r = write(a.out) if a.mode == "export" else verify(a.out)
    print(
        f"{r['status']}: {len(r['cells'])} fixed cells, {r['trace_rows']} retained trial decisions; no market validation."
    )


if __name__ == "__main__":
    main()

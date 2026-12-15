"""Fixed known-truth stress experiment for the actual five-comparison case engine."""

import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path

import numpy as np

from research.bot import core, brief, bootstrap_diagnostic as legacy
from research.bot import model_case_uncertainty as engine, model_case_decision as decision

PLAN = Path(__file__).with_name("examples") / "case-bootstrap-diagnostic.json"
PLAN_SHA256 = "bdbf0b881c71da5b0f025726e20b5e51c5ca484fe2ddf1f0f04b1656fc0535d5"
PUBLICATION = core.ROOT / "reports/case_bootstrap_diagnostic_v1"
POLICIES = ("local_nominal", "cross_nominal", "local_cost_gate", "cross_cost_gate")
MEANS = dict(
    global_null=[0, 0, 0, 0],
    partial_null=[0.25, 0.25, 0.25, 0.5],
    positive=[-0.25, -0.25, 0.25, 0.5],
)
TRACE = (
    "scenario",
    "persistence",
    "block_ms",
    "trial",
    "source_seed",
    "bootstrap_seed",
    "matrix_sha256",
    "true_contrasts",
    "observed_means",
    "intervals",
    "status",
    "full_family_intervals_issued",
    "any_false_positive",
    "full_family_screen_cleared",
    "issued_and_covered",
)
LIMITS = [
    "Known-truth synthetic method diagnostic, not new market observations, a trading strategy, execution calibration, market power or validation of real-data interval coverage. No account or collector is contacted.",
    "Four synthetic policy-utility series share one common and four idiosyncratic stationary Rademacher refresh chains. Their contrast identities match the actual five-comparison family. These utilities are not simulated quotes, generated strategy actions, calibrated fills or an inventory-constrained portfolio.",
    "The unchanged case resampling engine and actual memo screen are exercised. Fixed persistence 0 and 0.8 challenge block assumptions; 20 blocks and Bonferroni nominal allocation do not establish calibrated coverage under residual serial dependence.",
    "All eighteen fixed cells and every trial are retained. Common innovations and bootstrap seeds pair scenarios and blocks; the 1,800 trace rows are not independent market datasets, and cell estimates must not be pooled or used to select a favorable block length.",
    "False-positive rates use trials in scenarios containing true-null comparisons. The all-positive scenario has no null and reports that rate as not applicable. A claim requires a positive observed mean and an issued lower endpoint above zero for at least one true-null contrast.",
    "No-interval and partially supported trials remain in full-family screen and issued-and-covered denominators. Conditional joint coverage uses only trials issuing all five intervals and has its own denominator. Missing intervals are never counted as covered.",
    "Wilson intervals describe pointwise Monte Carlo sampling precision within a cell, not simultaneous grid inference, market confidence intervals, validated power or proof that the nominal family error budget is met. One hundred trials give limited precision even when zero false claims occur.",
    "No settings, case plans, frozen engines, original conclusions or deployment gates are modified. Further method and empirical validation remain required; this diagnostic never authorizes formal conclusions, advancement or deployment.",
]


def require(ok):
    if not ok:
        raise ValueError("Fixed synthetic case-bootstrap diagnostic did not verify.")


def noise(count, persistence, seed):
    require(type(count) is int and 1 <= count <= 1000)
    require(type(persistence) in (int, float) and 0 <= persistence <= 1)
    rng = np.random.default_rng(seed)
    state = np.where(rng.random(5) < 0.5, -1.0, 1.0)
    rows = []
    for i in range(count):
        if i:
            # Consume both innovations regardless of retention: common random
            # numbers pair persistence settings without changing marginal truth.
            values = rng.random((5, 2))
            state = np.where(
                values[:, 0] < persistence, state, np.where(values[:, 1] < 0.5, -1.0, 1.0)
            )
        rows.append(((state[0] + state[1:]) / 2).tolist())
    return rows


def contrasts(values):
    a, b, c, d = values
    return [c - a, d - b, d - c, c, d]


def record(analysis, truths):
    cs = analysis["contrasts"]
    require(len(cs) == len(truths) == 5)
    issued = all(c["interval"] is not None for c in cs)
    has_null = any(v <= 0 for v in truths)
    false = any(
        t <= 0
        and c["mean_difference_bps"] > 0
        and c["interval"] is not None
        and c["interval"][0] > 0
        for t, c in zip(truths, cs, strict=True)
    )
    cleared = (
        decision.disposition([c["mean_difference_bps"] for c in cs], analysis)[0]
        == "EXPLORATORY_POSITIVE_SCREEN_ONLY"
    )
    return dict(
        full_family_intervals_issued=issued,
        any_false_positive=false if has_null else None,
        full_family_screen_cleared=cleared,
        issued_and_covered=issued
        and all(c["interval"][0] <= t <= c["interval"][1] for c, t in zip(cs, truths, strict=True)),
    )


def simulate(trials):
    """Bounded small counts are for tests; exports always use the full pinned 100."""
    require(type(trials) is int and 1 <= trials <= 100)
    rows = []
    for i in range(trials):
        source_seed, bootstrap_seed = (
            legacy.seed(20261215, i, kind) for kind in ("source", "bootstrap")
        )
        for persistence in (0, 0.8):
            innovations = noise(120, persistence, source_seed)
            for scenario, means in MEANS.items():
                truths = contrasts(means)
                matrix = [
                    contrasts([a + b for a, b in zip(means, values, strict=True)])
                    for values in innovations
                ]
                matrix_hash = engine.case.digest(matrix)
                for block in (10000, 30000, 60000):
                    a = engine.resample(
                        matrix,
                        dict(
                            block_ms=block,
                            replications=1000,
                            seed=bootstrap_seed,
                            minimum_effect_bps=0,
                        ),
                        dict(start_ms=0, end_ms=1200000, grid_ms=10000),
                    )
                    rows.append(
                        dict(
                            scenario=scenario,
                            persistence=persistence,
                            block_ms=block,
                            trial=i,
                            source_seed=source_seed,
                            bootstrap_seed=bootstrap_seed,
                            matrix_sha256=matrix_hash,
                            true_contrasts=truths,
                            observed_means=[c["mean_difference_bps"] for c in a["contrasts"]],
                            intervals=[c["interval"] for c in a["contrasts"]],
                            status=a["status"],
                            **record(a, truths),
                        )
                    )
    cells = []
    for scenario in MEANS:
        for persistence in (0, 0.8):
            for block in (10000, 30000, 60000):
                selected = [
                    r
                    for r in rows
                    if (r["scenario"], r["persistence"], r["block_ms"])
                    == (scenario, persistence, block)
                ]
                issued = sum(r["full_family_intervals_issued"] for r in selected)
                covered = sum(r["issued_and_covered"] for r in selected)
                null_trials = sum(r["any_false_positive"] is not None for r in selected)
                cells.append(
                    dict(
                        scenario=scenario,
                        persistence=persistence,
                        block_ms=block,
                        complete_clock_blocks=1200000 // block,
                        trials=trials,
                        true_contrasts=contrasts(MEANS[scenario]),
                        true_null_comparisons=sum(v <= 0 for v in contrasts(MEANS[scenario])),
                        false_positive_rate=legacy.wilson(
                            sum(r["any_false_positive"] is True for r in selected), null_trials
                        ),
                        full_family_screen_rate=legacy.wilson(
                            sum(r["full_family_screen_cleared"] for r in selected), trials
                        ),
                        issued_and_covered_frequency=legacy.wilson(covered, trials),
                        conditional_joint_coverage=legacy.wilson(covered, issued),
                        trials_without_full_family_intervals=trials - issued,
                        status_counts=dict(Counter(r["status"] for r in selected)),
                    )
                )
    return cells, rows


def methods():
    return {
        **engine.case.methods(),
        **{
            str(p.relative_to(core.ROOT)): core.sha(p)
            for p in (
                Path(__file__),
                PLAN,
                core.ROOT / "uv.lock",
                Path(engine.__file__),
                Path(decision.__file__),
                Path(legacy.__file__),
                Path(brief.__file__),
                Path(core.__file__),
            )
        },
    }


def calculate():
    require(core.sha(PLAN) == PLAN_SHA256)
    before = methods()
    plan = core.strict_json(PLAN.read_bytes())
    require(plan["policy_means"] == MEANS and plan["policy_order"] == list(POLICIES))
    require(
        plan["trials_per_cell"] == 100
        and plan["points_per_trial"] == 120
        and plan["bootstrap_replications"] == 1000
    )
    require(
        plan["grid_ms"] == 10000
        and plan["horizon_ms"] == 5000
        and plan["block_ms"] == [10000, 30000, 60000]
        and plan["persistence"] == [0, 0.8]
    )
    source = {legacy.seed(20261215, i, "source") for i in range(100)}
    bootstrap = {legacy.seed(20261215, i, "bootstrap") for i in range(100)}
    require(len(source) == len(bootstrap) == 100 and not source & bootstrap)
    cells, rows = simulate(100)
    require(before == methods())
    r = dict(
        kind="FIVE_CONTRAST_SYNTHETIC_OPERATING_CHARACTERISTICS_V1",
        evidence_kind="synthetic",
        plan=plan,
        cells=cells,
        trace_rows=len(rows),
        methods=before,
        numpy_version=np.__version__,
        market_observations=0,
        case_or_plan_mutations=0,
        market_coverage_validated=False,
        formal_power_established=False,
        block_length_selected=False,
        formal_conclusion_authorized=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        limitations=list(LIMITS),
    )
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=TRACE, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                k: json.dumps(v, separators=(",", ":")) if isinstance(v, list) else v
                for k, v in row.items()
            }
        )
    return r, out.getvalue()


def chart(r):
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_svg import FigureCanvasSVG

    settings = {k: v for k, v in mpl.rcParamsDefault.items() if k != "backend"}
    settings.update(
        {
            "svg.hashsalt": "case-bootstrap-diagnostic-v1",
            "font.family": "DejaVu Sans",
            "font.size": 9,
            "svg.fonttype": "none",
        }
    )
    with mpl.rc_context(settings):
        fig = Figure(figsize=(12, 6))
        FigureCanvasSVG(fig)
        axes = fig.subplots(2, 3, sharex=True, sharey=True)
        for col, scenario in enumerate(MEANS):
            axes[0, col].set_title(scenario.replace("_", " "))
            for rho, color in ((0, "#21766a"), (0.8, "#b94d34")):
                cells = [
                    c for c in r["cells"] if c["scenario"] == scenario and c["persistence"] == rho
                ]
                for row, metric in (
                    (
                        0,
                        "full_family_screen_rate"
                        if scenario == "positive"
                        else "false_positive_rate",
                    ),
                    (1, "conditional_joint_coverage"),
                ):
                    rates = [c[metric] for c in cells]
                    x = [c["block_ms"] / 1000 for c in cells]
                    y = [v["rate"] if v["rate"] is not None else np.nan for v in rates]
                    err = [
                        [
                            v["rate"] - v["mc_ci_95"][0] if v["rate"] is not None else 0
                            for v in rates
                        ],
                        [
                            v["mc_ci_95"][1] - v["rate"] if v["rate"] is not None else 0
                            for v in rates
                        ],
                    ]
                    axes[row, col].errorbar(
                        x,
                        y,
                        yerr=err,
                        marker="o",
                        capsize=3,
                        color=color,
                        label=f"persistence {rho}",
                    )
            if scenario != "positive":
                axes[0, col].axhline(0.05, color="gray", linestyle="--", linewidth=1)
            axes[1, col].axhline(0.95, color="gray", linestyle="--", linewidth=1)
            axes[0, col].set_ylabel(
                "All-five screen frequency"
                if scenario == "positive"
                else "Any true-null false claim"
            )
            axes[1, col].set_ylabel("Joint coverage, when all issued")
            axes[1, col].set_xlabel("Synthetic clock-block seconds")
            for ax in axes[:, col]:
                ax.set_ylim(0, 1.03)
                ax.set_xticks([10, 30, 60])
                ax.grid(alpha=0.2)
        axes[0, 0].legend(loc="upper right")
        fig.suptitle(
            "Known-truth five-comparison method stress · synthetic only\nDashed: nominal 5% error / 95% coverage; bars: 95% Monte Carlo intervals; no block selected"
        )
        fig.tight_layout(rect=(0, 0, 1, 0.92))
        out = io.StringIO()
        fig.savefig(out, format="svg", metadata={"Date": None})
        return "\n".join(line.rstrip() for line in out.getvalue().splitlines()) + "\n"


def render(r):
    text = "# Five-comparison bootstrap operating characteristics\n\n**Synthetic method validation experiment; no market edge or coverage qualification.**\n\n"
    text += "| Scenario | Persistence | Block seconds | Any false claim | All-five screen | Joint coverage when all issued | No full interval family |\n|---|---:|---:|---|---|---|---:|\n"

    def count(v):
        return "N/A" if not v["trials"] else f"{v['successes']}/{v['trials']}"

    for c in r["cells"]:
        text += f"| {c['scenario']} | {c['persistence']} | {c['block_ms'] / 1000:g} | {count(c['false_positive_rate'])} | {count(c['full_family_screen_rate'])} | {count(c['conditional_joint_coverage'])} | {c['trials_without_full_family_intervals']} |\n"
    text += "\n![Known-truth method stress](operating-characteristics.svg)\n\n"
    text += "All 18 cells and 1,800 trace rows remain. Rate uncertainty is pointwise Monte Carlo precision. Intervals issued on synthetic utilities do not validate market inference, acquisition or execution.\n\n"
    text += "\n".join("- " + s for s in LIMITS) + "\n"
    page = brief.html_document(
        text.replace("![Known-truth method stress](operating-characteristics.svg)", "")
    )
    svg = chart(r)
    page = page.replace(
        "<title>Research decision brief</title>", "<title>Five-comparison method diagnostic</title>"
    )
    page = page.replace(
        "</main>",
        svg[svg.index("<svg") :].replace("<svg", '<svg style="max-width:100%;height:auto"', 1)
        + "</main>",
    )
    return text, page


def permitted(out):
    out = Path(out)
    require(not any(p.is_symlink() for p in (out, *out.parents)))
    if out.resolve().is_relative_to(core.ROOT):
        parts = out.resolve().relative_to(core.ROOT).parts
        require(
            (len(parts) > 2 and parts[:2] == ("data", "raw"))
            or (len(parts) == 2 and parts[0] == "reports")
        )
    return out


def write(out):
    out = permitted(out)
    require(not out.exists())
    r, trace = calculate()
    out.mkdir(parents=True)
    core.save(out / "result.json", r)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    (out / "trials.csv").write_text(trace)
    (out / "operating-characteristics.svg").write_text(chart(r))
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(out):
    out = permitted(out)
    names = {
        "result.json",
        "README.md",
        "report.html",
        "trials.csv",
        "operating-characteristics.svg",
        "checksums.json",
    }
    require(out.is_dir() and {p.name for p in out.iterdir()} == names)
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {n: core.sha(out / n) for n in names - {"checksums.json"}}
    )
    r, trace = calculate()
    require(core.strict_json((out / "result.json").read_bytes()) == r)
    md, page = render(r)
    require(
        (out / "README.md").read_text() == md
        and (out / "report.html").read_text() == page
        and (out / "trials.csv").read_text() == trace
        and (out / "operating-characteristics.svg").read_text() == chart(r)
    )
    return r


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("export", "verify"))
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    try:
        (write if a.mode == "export" else verify)(a.out)
        print("VERIFIED_SYNTHETIC_FIVE_CONTRAST_DIAGNOSTIC; market coverage remains unvalidated.")
        return 0
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError):
        print("BLOCKED_SYNTHETIC_DIAGNOSTIC: fixed recipe or original computation did not verify.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Fixed method-development experiment for an assumption-explicit covariance bound."""

import argparse
import csv
from fractions import Fraction as F
import hashlib
import io
import json
from pathlib import Path

import numpy as np

from research.bot import core, brief, dependence_bound as bound
from research.bot import case_bootstrap_diagnostic as previous

PLAN = Path(__file__).with_name("examples") / "covariance-bound-experiment.json"
PLAN_SHA256 = "a6564e830b47b410134c7236080179bf2a2d9b4dd36bcdde54f3ff45d577a09b"
PUBLICATION = core.ROOT / "reports/covariance_bound_method_v1"
TRACE = (
    "scenario",
    "actual_persistence",
    "points",
    "trial",
    "source_seed",
    "sign_stream_sha256",
    "means_rational",
    "intervals",
    "radius_bps",
    "any_false_positive",
    "jointly_covered",
    "all_lower_bounds_positive",
)
LIMITS = [
    "New method development after inspecting the bootstrap failure, not an untouched market holdout. The fixed seed stream is separate from the earlier diagnostic; this does not authenticate independent financial evidence.",
    "The covariance assumptions are true by construction for these synthetic policy utilities: each contrast has variance 0.5 and lag-k covariance 0.5*rho^k. The bound supplied to the method remains 0.8 for both actual persistence values; no oracle setting is chosen per cell.",
    "The confidence and design bounds are mathematical implications of declared population assumptions. Their validity for real quotes, returns or strategy utilities is not established by this simulation, observed sample variance or a plausible-looking autocorrelation.",
    "Both fixed sample counts, all three truth scenarios and both persistence levels remain. Larger samples are complete computer-generated synthetic sequences, not 45 hours of recorded market data. Prefixes, shifted scenarios and persistence cells share seeds; do not pool them as independent trials.",
    "Monte Carlo Wilson intervals describe finite simulation precision, not proof of the theorem, market power, calibrated execution or a multiple-testing correction over the experiment grid. The positive scenario has no true null and its false-claim rate is not applicable.",
    "No original resampling engine, case plan, row limit, source recording, account or historical conclusion is modified. The conditional planner does not enroll an experiment or remove the need for justified assumptions, fresh qualified evidence and execution validation.",
]


def require(ok):
    if not ok:
        raise ValueError("Fixed covariance-bound method experiment did not verify.")


def prefix_statistics(counts, rho, seed):
    require(
        type(counts) is tuple
        and counts
        and all(type(n) is int and 1 <= n <= 1000000 for n in counts)
    )
    require(type(rho) in (int, float) and 0 <= rho <= 1)
    n = max(counts)
    rng = np.random.default_rng(seed)
    states = np.empty((n, 5), dtype=np.int8)
    states[0] = np.where(rng.random(5) < 0.5, -1, 1)
    if n > 1:
        states[1:] = np.where(rng.random((n - 1, 5)) < (1 - rho) / 2, -1, 1)
    np.multiply.accumulate(states, axis=0, dtype=np.int8, out=states)
    sums = np.cumsum(states, axis=0, dtype=np.int64)
    return {
        count: dict(
            sums=[int(v) for v in sums[count - 1]],
            sha256=hashlib.sha256(states[:count].tobytes(order="C")).hexdigest(),
        )
        for count in counts
    }


def simulate(trials):
    require(type(trials) is int and 1 <= trials <= 100)
    rows = []
    for i in range(trials):
        seed = previous.legacy.seed(20261216, i, "source")
        for rho in (0, 0.8):
            statistics = prefix_statistics((120, 16200), rho, seed)
            for n, s in statistics.items():
                means_noise = [F(s["sums"][0] + s["sums"][j + 1], 2 * n) for j in range(4)]
                for scenario, mus in previous.MEANS.items():
                    means = previous.contrasts(
                        [F(str(mu)) + noise for mu, noise in zip(mus, means_noise, strict=True)]
                    )
                    truths = previous.contrasts([F(str(v)) for v in mus])
                    result = bound.interval(means, n, F(1, 2), F(4, 5), F(1, 20))
                    ci = result["intervals"]
                    has_null = any(v <= 0 for v in truths)
                    rows.append(
                        dict(
                            scenario=scenario,
                            actual_persistence=rho,
                            points=n,
                            trial=i,
                            source_seed=seed,
                            sign_stream_sha256=s["sha256"],
                            means_rational=[[str(v.numerator), str(v.denominator)] for v in means],
                            intervals=ci,
                            radius_bps=result["radius_bps"],
                            any_false_positive=any(
                                t <= 0 and m > 0 and c[0] > 0
                                for t, m, c in zip(truths, means, ci, strict=True)
                            )
                            if has_null
                            else None,
                            jointly_covered=all(
                                c[0] <= float(t) <= c[1] for c, t in zip(ci, truths, strict=True)
                            ),
                            all_lower_bounds_positive=all(c[0] > 0 for c in ci),
                        )
                    )
    cells = []
    for scenario in previous.MEANS:
        for rho in (0, 0.8):
            for n in (120, 16200):
                selected = [
                    r
                    for r in rows
                    if (r["scenario"], r["actual_persistence"], r["points"]) == (scenario, rho, n)
                ]
                cells.append(
                    dict(
                        scenario=scenario,
                        actual_persistence=rho,
                        points=n,
                        trials=trials,
                        synthetic_opportunity_hours=n * 10000 / 3600000,
                        covariance_assumptions_hold_by_construction=True,
                        radius_bps=selected[0]["radius_bps"],
                        any_false_claim_rate=previous.legacy.wilson(
                            sum(r["any_false_positive"] is True for r in selected),
                            trials if scenario != "positive" else 0,
                        ),
                        joint_coverage=previous.legacy.wilson(
                            sum(r["jointly_covered"] for r in selected), trials
                        ),
                        all_lower_bounds_positive_rate=previous.legacy.wilson(
                            sum(r["all_lower_bounds_positive"] for r in selected), trials
                        ),
                    )
                )
    return cells, rows


def methods():
    return {
        **bound.evaluate(core.strict_json(bound.EXAMPLE.read_bytes()))["methods"],
        **previous.methods(),
        str(PLAN.relative_to(core.ROOT)): core.sha(PLAN),
        str(bound.EXAMPLE.relative_to(core.ROOT)): core.sha(bound.EXAMPLE),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
    }


def calculate():
    require(core.sha(PLAN) == PLAN_SHA256)
    before = methods()
    recipe = core.strict_json(PLAN.read_bytes())
    require(
        recipe["trials_per_cell"] == 100
        and recipe["sample_counts"] == [120, 16200]
        and recipe["actual_persistence"] == [0, 0.8]
        and recipe["policy_means"] == previous.MEANS
    )
    require(
        bound.evaluate(core.strict_json(bound.EXAMPLE.read_bytes()))["scenarios"][0][
            "required_points"
        ]
        == 16200
    )
    new = {previous.legacy.seed(20261216, i, "source") for i in range(100)}
    old = {
        previous.legacy.seed(20261215, i, k) for i in range(100) for k in ("source", "bootstrap")
    }
    require(len(new) == 100 and not new & old)
    cells, rows = simulate(100)
    require(before == methods())
    result = dict(
        kind="CONDITIONAL_COVARIANCE_BOUND_METHOD_DEVELOPMENT_V1",
        evidence_kind="synthetic",
        recipe=recipe,
        design=bound.evaluate(core.strict_json(bound.EXAMPLE.read_bytes())),
        cells=cells,
        trace_rows=len(rows),
        numpy_version=np.__version__,
        methods=before,
        market_covariance_assumptions_validated=False,
        market_observations=0,
        formal_conclusion_authorized=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        limitations=list(LIMITS),
    )
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=TRACE, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                k: json.dumps(v, separators=(",", ":")) if isinstance(v, list) else v
                for k, v in row.items()
            }
        )
    return result, stream.getvalue()


def render(r):
    text = "# Conditional covariance-bound method experiment\n\n**Synthetic method development; population assumptions remain unvalidated for market data.**\n\n"
    text += "For every comparison: variance <= 0.5 bps squared and absolute lag-k covariance <= 0.5*0.8^k. All five comparisons share family alpha 0.05. These are analytic truths of the chosen simulator, not estimated market properties.\n\n"
    text += "| Scenario | Actual persistence | Points | Synthetic opportunity hours | Radius (bps) | Any false claim | Joint coverage | All lower bounds positive |\n|---|---:|---:|---:|---:|---|---|---|\n"

    def rate(v):
        return "N/A" if not v["trials"] else f"{v['successes']}/{v['trials']}"

    for c in r["cells"]:
        text += f"| {c['scenario']} | {c['actual_persistence']} | {c['points']} | {c['synthetic_opportunity_hours']:.3f} | {c['radius_bps']:.6f} | {rate(c['any_false_claim_rate'])} | {rate(c['joint_coverage'])} | {rate(c['all_lower_bounds_positive_rate'])} |\n"
    text += "\n## Conditional evidence budget\n\n"
    text += "The hypothetical 0.25 bps minimum anticipated improvement, 0.5 bps-squared variance bound and covariance-decay bound 0.8 require 16,200 opportunities for the conservative 80% all-five detection lower bound. A ten-second grid represents 45 hours of complete opportunities, not observed uptime or a finish date. Variance stresses 2x and 4x require 32,400 and 64,800 points. Existing private-case protocol caps are not changed.\n\n"
    text += "\n".join("- " + s for s in LIMITS) + "\n"
    return text, brief.html_document(text)


def write(out):
    out = previous.permitted(out)
    require(not out.exists())
    r, trace = calculate()
    out.mkdir(parents=True)
    core.save(out / "result.json", r)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    (out / "trials.csv").write_text(trace)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(out):
    out = previous.permitted(out)
    names = {"result.json", "README.md", "report.html", "trials.csv"}
    require(out.is_dir() and {p.name for p in out.iterdir()} == names | {"checksums.json"})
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
    require(core.strict_json((out / "result.json").read_bytes()) == r)
    md, page = render(r)
    require(
        (out / "README.md").read_text() == md
        and (out / "report.html").read_text() == page
        and (out / "trials.csv").read_text() == trace
    )
    return r


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("export", "verify"))
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    try:
        (write if a.mode == "export" else verify)(a.out)
        print("VERIFIED_CONDITIONAL_METHOD_EXPERIMENT; market assumptions remain unvalidated.")
        return 0
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError):
        print("BLOCKED_COVARIANCE_EXPERIMENT: fixed source or runtime did not verify.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

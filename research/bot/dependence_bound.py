"""Conditional finite-sample planning from a declared covariance upper bound."""

import argparse
from fractions import Fraction as F
import math
from pathlib import Path

from research.bot import core, brief

MAX_POINTS = 10_000_000
FAMILY = 5
EXAMPLE = Path(__file__).with_name("examples") / "covariance-bound-plan.json"
FIELDS = {
    "schema_version",
    "evidence_kind",
    "opportunity_grid_ms",
    "evaluation_points",
    "variance_upper_bps2",
    "correlation_decay_upper",
    "minimum_effect_bps",
    "anticipated_effect_bps",
    "family_alpha",
    "family_power",
}
LIMITS = [
    "Conditional design calculation only. No outcomes are read, no variance or serial dependence is estimated, no case plan is created and no experiment is enrolled. Inputs are hypothetical or caller-declared assumptions.",
    "For each of the five paired utility differences, assume Var(X_t) <= v and absolute Cov(X_t, X_(t+k)) <= v*rho^k at every lag. These are unverified uniform population bounds, not sample variance or an observed autocorrelation fit. Cross-comparison independence is not required.",
    "The interval targets each fixed-calendar average expectation. Chebyshev and a union bound give conditional simultaneous coverage when the declared covariance bounds hold. There is no normal approximation, bootstrap calibration, optional-stopping guarantee or protection against assumption violations.",
    "The power bound additionally assumes every comparison's true average improvement exceeds the fixed hurdle by at least the anticipated gap. It is a conservative lower bound for all five clearing, not a market power guarantee or a forecast of future returns.",
    "The covariance decay parameter is a per-grid-step bound. Changing grid changes the meaning of rho; it is not an automatic thinning rule. The inflation factor is not measured effective sample size, independent block count or host qualification.",
    "All three fixed variance stresses remain; none is selected. A large requirement cannot be met by treating reused rows or overlapping outcomes as independent. The original private-case row limits and frozen analysis plans remain unchanged; this calculator does not bypass them.",
    "Training, warm-up, final outcome completion, outages and metadata qualification require additional acquisition. Required opportunity span is not a completion date, a campaign stopping rule, permission to extend inspected evaluations or deployment clearance.",
]


def require(ok):
    if not ok:
        raise core.StudyError(
            "INVALID_COVARIANCE_BOUND",
            "Supply the exact bounded assumption schema. Variance, geometric covariance decay and anticipated improvement must be declared before evaluation; no empirical qualification is inferred.",
        )


def q(value):
    require(type(value) in (int, float) and math.isfinite(value))
    return F(str(value))


def validate(r):
    require(type(r) is dict and set(r) == FIELDS)
    require(type(r["schema_version"]) is int and r["schema_version"] == 1)
    require(r["evidence_kind"] in ("synthetic_assumptions", "user_supplied_assumptions"))
    for k, lo, hi in (("opportunity_grid_ms", 1, 86400000), ("evaluation_points", 1, MAX_POINTS)):
        require(type(r[k]) is int and lo <= r[k] <= hi)
    for k, lo, hi in (
        ("variance_upper_bps2", F(1, 10**12), F(10**12)),
        ("correlation_decay_upper", F(0), F(999, 1000)),
        ("minimum_effect_bps", F(0), F(10**6)),
        ("anticipated_effect_bps", F(0), F(10**6)),
        ("family_alpha", F(1, 1000), F(1, 10)),
        ("family_power", F(1, 2), F(99, 100)),
    ):
        require(lo <= q(r[k]) <= hi)
    require(q(r["anticipated_effect_bps"]) - q(r["minimum_effect_bps"]) >= F(1, 10**12))
    return dict(r)


def variance_bound(n, variance, rho):
    require(type(n) is int and 1 <= n <= MAX_POINTS)
    require(isinstance(variance, F) and isinstance(rho, F))
    require(variance > 0 and 0 <= rho < 1)
    return min(variance, variance * (1 + rho) / ((1 - rho) * n))


def clears_design(n, variance, rho, gap, alpha, power):
    """Exact rational equivalent of gap >= sqrt(m*V/alpha)+sqrt(m*V/beta)."""
    require(all(isinstance(x, F) for x in (gap, alpha, power)))
    require(gap > 0 and 0 < alpha < 1 and 0 < power < 1)
    v = variance_bound(n, variance, rho)
    z = gap * gap / (FAMILY * v) - 1 / alpha - 1 / (1 - power)
    return z >= 0 and z * z >= 4 / (alpha * (1 - power))


def required_points(variance, rho, gap, alpha, power):
    if not clears_design(MAX_POINTS, variance, rho, gap, alpha, power):
        return None
    lo, hi = 1, MAX_POINTS
    while lo < hi:
        mid = (lo + hi) // 2
        if clears_design(mid, variance, rho, gap, alpha, power):
            hi = mid
        else:
            lo = mid + 1
    return lo


def sqrt_upper(value):
    """Round outward without changing process-wide arithmetic settings."""
    require(isinstance(value, F) and value > 0)
    approximate = float(value)
    require(math.isfinite(approximate) and approximate > 0)
    result = math.sqrt(approximate)
    while F.from_float(result) ** 2 < value:
        result = math.nextafter(result, math.inf)
    return result


def interval(means, n, variance, rho, alpha):
    require(len(means) == FAMILY and isinstance(alpha, F) and 0 < alpha < 1)
    mean_variance = variance_bound(n, variance, rho)
    if any(v is None for v in means):
        return dict(status="WITHHELD_UNKNOWN_MEAN", radius_bps=None, intervals=None)
    require(all(isinstance(v, F) for v in means))
    radius = sqrt_upper(FAMILY * mean_variance / alpha)
    intervals = []
    for center in means:
        approximate = float(center)
        require(math.isfinite(approximate))
        # Include conversion and endpoint rounding error, then round outward.
        error = abs(F.from_float(approximate) - center)
        allowance = radius if not error else math.nextafter(radius + float(error), math.inf)
        intervals.append(
            [
                math.nextafter(approximate - allowance, -math.inf),
                math.nextafter(approximate + allowance, math.inf),
            ]
        )
    return dict(
        status="CONDITIONAL_COVARIANCE_BOUND_INTERVAL", radius_bps=radius, intervals=intervals
    )


def evaluate(request):
    r = validate(request)
    v, rho, alpha, power = (
        q(r[k])
        for k in ("variance_upper_bps2", "correlation_decay_upper", "family_alpha", "family_power")
    )
    gap = q(r["anticipated_effect_bps"]) - q(r["minimum_effect_bps"])
    scenarios = []
    for multiplier in (1, 2, 4):
        worst = v * multiplier
        n = required_points(worst, rho, gap, alpha, power)
        bound = variance_bound(r["evaluation_points"], worst, rho)
        scenarios.append(
            dict(
                variance_multiplier=multiplier,
                required_points=n,
                opportunity_span_ms=None if n is None else n * r["opportunity_grid_ms"],
                mean_variance_upper_bps2=float(bound),
                simultaneous_radius_at_budget_bps=sqrt_upper(FAMILY * bound / alpha),
                budget_satisfies_conditional_design=clears_design(
                    r["evaluation_points"], worst, rho, gap, alpha, power
                ),
                exact_requirement_verified=n is not None
                and clears_design(n, worst, rho, gap, alpha, power),
                predecessor_fails=None
                if n is None or n == 1
                else not clears_design(n - 1, worst, rho, gap, alpha, power),
            )
        )
    return dict(
        kind="CONDITIONAL_COVARIANCE_BOUND_DESIGN_V1",
        status="CONDITIONAL_ASSUMPTIONS_ONLY",
        request=r,
        family_size=FAMILY,
        geometric_variance_inflation_upper=float((1 + rho) / (1 - rho)),
        scenarios=scenarios,
        maximum_supported_points=MAX_POINTS,
        all_stresses_meet_design=all(s["budget_satisfies_conditional_design"] for s in scenarios),
        covariance_assumptions_validated=False,
        market_coverage_validated=False,
        formal_power_established=False,
        original_case_protocol_changed=False,
        holdout_enrolled=False,
        outcomes_read=0,
        research_advancement_authorized=False,
        deployment_authorized=False,
        decision="DO_NOT_DEPLOY",
        methods={
            str(p.relative_to(core.ROOT)): core.sha(p)
            for p in (
                Path(__file__),
                Path(core.__file__),
                Path(brief.__file__),
                core.ROOT / "uv.lock",
            )
        },
        limitations=list(LIMITS),
    )


def render(r):
    text = "# Conditional covariance-bound evidence budget\n\n**Assumptions only. No market qualification or enrollment.**\n\n"
    text += "Var(mean) <= min(v, v*(1+rho)/((1-rho)*n)). Chebyshev allocates the family alpha across five comparisons; a second union bound targets joint detection under the declared effect gap.\n\n"
    text += "| Variance stress | Required opportunities | Opportunity hours | Radius at current budget (bps) | Budget meets conditional design |\n|---|---:|---:|---:|---|\n"
    for s in r["scenarios"]:
        hours = (
            "BEYOND CAP"
            if s["opportunity_span_ms"] is None
            else f"{s['opportunity_span_ms'] / 3600000:.3f}"
        )
        text += f"| {s['variance_multiplier']} | {s['required_points']} | {hours} | {s['simultaneous_radius_at_budget_bps']:.6f} | {s['budget_satisfies_conditional_design']} |\n"
    text += "\nAll requirements are conditional on unverified uniform population bounds and the declared future effect. They do not certify actual variance, dependence, sufficient market data or a safe stopping rule.\n\n"
    text += "\n".join("- " + v for v in LIMITS) + "\n"
    return text, brief.html_document(text)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--request", type=Path, required=True)
    a = p.parse_args(argv)
    try:
        print(core.encoded(evaluate(core.strict_json(a.request.read_bytes()))).decode())
        return 0
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError):
        print("INVALID_COVARIANCE_BOUND: provide bounded assumptions only.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

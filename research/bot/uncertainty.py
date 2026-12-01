"""Exploratory paired fixed-clock-block intervals; no formal holdout enrollment."""

import math
from random import Random
from statistics import stdev

MIN_BLOCKS = 20
MAX_DRAWS = 2_000_000


def contract(value, horizon_ms, calendar=None):
    """Validate prespecified settings using metadata only, never loss outcomes."""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {
        "block_ms",
        "replications",
        "seed",
        "minimum_effect",
    }:
        raise ValueError("Specify block_ms, replications, seed and minimum_effect.")
    for key, lo, hi in [
        ("block_ms", horizon_ms, 86_400_000),
        ("replications", 500, 10_000),
        ("seed", 0, 2**32 - 1),
    ]:
        if type(value[key]) is not int or not lo <= value[key] <= hi:
            raise ValueError(f"Invalid {key}; block duration must cover the label horizon.")
    effect = value["minimum_effect"]
    if type(effect) not in (int, float) or not math.isfinite(effect) or not 0 <= effect <= 1e12:
        raise ValueError("minimum_effect must be a finite nonnegative primary-loss increment.")
    if calendar is not None:
        if value["block_ms"] % calendar["grid_ms"]:
            raise ValueError("Block duration must be an exact multiple of the calendar grid.")
        blocks = (calendar["end_ms"] - calendar["start_ms"]) // value["block_ms"]
        if blocks * value["replications"] > MAX_DRAWS:
            raise ValueError(
                "Bootstrap draw budget exceeded; prespecify a larger block or fewer replications."
            )
    return dict(value)


def percentile(ordered, fraction):
    index = (len(ordered) - 1) * fraction
    low = math.floor(index)
    high = math.ceil(index)
    return ordered[low] + (ordered[high] - ordered[low]) * (index - low)


def evaluate(differences, *, calendar, horizon_ms, settings, total_opportunities, unit):
    """Resample paired loss differences in nonoverlapping equal-duration clock blocks.

    No dropping excluded rows, shrinking blocks, wrapping endpoints or choosing
    a block size from evaluation losses. Intervals depend on stationarity and a
    sufficiently long block; no automatic calibration claims those assumptions hold.
    """
    settings = contract(settings, horizon_ms, calendar)
    block_points = settings["block_ms"] // calendar["grid_ms"]
    expected = (calendar["end_ms"] - calendar["start_ms"]) // calendar["grid_ms"]
    if total_opportunities != expected or any(
        type(x) not in (float, int) or not math.isfinite(x) for x in differences
    ):
        raise ValueError("Finite paired differences on the declared calendar are required.")
    n = len(differences)
    result = dict(
        method="paired_nonoverlapping_fixed_clock_block_percentile_bootstrap",
        settings=settings,
        confidence_level=0.95,
        unit=unit,
        minimum_blocks=MIN_BLOCKS,
        calendar_anchor_ms=calendar["start_ms"],
        block_points=block_points,
        complete_blocks=n // block_points if n == expected else None,
        total_opportunities=expected,
        eligible_opportunities=n,
        performed=False,
        ci_95=None,
        bootstrap_se=None,
        decision_hurdle=settings["minimum_effect"],
        formal_conclusion_authorized=False,
        assumptions=[
            "Paired loss differences are approximately stationary within the evaluated calendar.",
            "Fixed clock blocks adequately capture serial dependence, including overlapping labels; covering the horizon alone does not establish this.",
            "Model selection, repeated inspections and multiple questions are not adjusted by this exploratory interval.",
            "Twenty blocks is an administrative floor, not a power or coverage guarantee.",
        ],
    )
    if n != expected:
        result["status"] = "NOT_RUN_INCOMPLETE_COVERAGE"
        return result
    if expected % block_points:
        result["status"] = "NOT_RUN_PARTIAL_CLOCK_BLOCK"
        return result
    if n // block_points < MIN_BLOCKS:
        result["status"] = "NOT_RUN_TOO_FEW_BLOCKS"
        return result
    means = [
        math.fsum(differences[i : i + block_points]) / block_points
        for i in range(0, n, block_points)
    ]
    if max(means) == min(means):
        result["status"] = "NOT_RUN_DEGENERATE_BLOCKS"
        return result
    rng = Random(settings["seed"])
    count = len(means)
    replicates = sorted(
        math.fsum(means[rng.randrange(count)] for _ in range(count)) / count
        for _ in range(settings["replications"])
    )
    lower, upper = percentile(replicates, 0.025), percentile(replicates, 0.975)
    result.update(
        performed=True,
        ci_95=[lower, upper],
        bootstrap_se=stdev(replicates),
        mean_paired_loss_reduction=math.fsum(differences) / n,
        status="EXPLORATORY_POSITIVE_INCREMENT"
        if lower > settings["minimum_effect"]
        else "EXPLORATORY_BELOW_REQUIRED_INCREMENT"
        if upper < settings["minimum_effect"]
        else "INCONCLUSIVE_INTERVAL_OVERLAPS_HURDLE",
    )
    return result

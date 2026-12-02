"""Benchmark-aware forecast decisions around immutable evaluation/fitting APIs."""

from html import escape
import json
import math
from pathlib import Path
from random import Random
from statistics import stdev

from research.bot import core, market, uncertainty

PRODUCT = "benchmark_decision_v1"
MARKET_PRODUCT = "benchmark_market_v1"
BENCHMARKS = ("baseline", "zero")


def policy(inference, family_size=2):
    core.number(family_size, "family_size", 2, 200, integer=True)
    return dict(
        version=1,
        benchmarks=list(BENCHMARKS),
        minimum_effect=0 if inference is None else inference["minimum_effect"],
        family_size=family_size,
        familywise_confidence=0.95,
        interval_method="Paired fixed-clock blocks, shared resampling indices, Bonferroni two-sided percentile intervals",
        policy_sha256=core.sha(Path(__file__)),
        deployment_authorized=False,
        formal_conclusion_authorized=False,
        positive_verdict="FURTHER_RESEARCH_ONLY",
        scope="Exploratory benchmark screening; no deployment, independent preregistration, power or population guarantee.",
    )


def prepare(*args, **kwargs):
    inner = core.prepare(*args, **kwargs)
    if inner["family"] != core.FAMILIES[0]:
        return inner
    return dict(
        schema_version=1,
        product=PRODUCT,
        evaluation=inner,
        policy=policy(inner["inference"]),
        data_state=inner["data_state"],
        inference=inner["inference"],
        family=inner["family"],
    )


def prepare_market(config, family_size=2):
    inner = market.prepare(config)
    inference = inner["config"].get("inference")
    return dict(
        schema_version=1,
        product=MARKET_PRODUCT,
        evaluation=inner,
        policy=policy(inference, family_size),
        family=core.FAMILIES[0],
        data_state="ATTACHED",
        inference=inference,
    )


def validate(p):
    if p.get("product") not in (PRODUCT, MARKET_PRODUCT):
        raise core.StudyError("BLOCKED_INTEGRITY", "A benchmark protocol is required.")
    inner = p["evaluation"]
    expected = policy(
        inner.get("inference") if p["product"] == PRODUCT else inner["config"].get("inference"),
        p["policy"]["family_size"],
    )
    if (
        p["policy"] != expected
        or set(p)
        != {
            "schema_version",
            "product",
            "evaluation",
            "policy",
            "family",
            "data_state",
            "inference",
        }
        or type(p["schema_version"]) is not int
        or p["schema_version"] != 1
    ):
        raise core.StudyError("BLOCKED_INTEGRITY", "Frozen benchmark policy differs.")
    if (
        p.get("inference")
        != (inner.get("inference") if p["product"] == PRODUCT else inner["config"].get("inference"))
        or p["family"] != core.FAMILIES[0]
    ):
        raise core.StudyError("BLOCKED_INTEGRITY", "Benchmark inference or family mirror differs.")
    if p["product"] == PRODUCT:
        core.validate_protocol(inner)
        if p["family"] != inner["family"] or p["data_state"] != inner["data_state"]:
            raise core.StudyError(
                "BLOCKED_INTEGRITY", "Benchmark envelope differs from its evaluation contract."
            )
    else:
        if p["data_state"] != "ATTACHED":
            raise core.StudyError("BLOCKED_INTEGRITY", "Market attachment mirror differs.")
        market.validate(inner)


def paired_intervals(differences, p, rule):
    """Simultaneous exploratory intervals, preserving pairing and original time order."""
    settings = p.get("inference")
    result = dict(
        performed=False,
        intervals={},
        family_size=rule["family_size"],
        familywise_confidence=rule["familywise_confidence"],
        assumptions=[
            "Stationary paired loss differences and clock blocks long enough to capture dependence are unverified assumptions.",
            "Bonferroni coverage is conditional on the marginal bootstrap approximation; block/observation floors are not power guarantees.",
            "Repeated model selection or unplanned questions are not corrected by this declared family.",
        ],
    )
    if settings is None:
        return dict(result, status="NOT_REQUESTED")
    cal = p["metadata"]["calendar"]
    uncertainty.contract(settings, p["parameters"]["horizon_ms"], cal)
    count = (cal["end_ms"] - cal["start_ms"]) // cal["grid_ms"]
    block = settings["block_ms"] // cal["grid_ms"]
    n = len(differences["baseline"])
    result.update(
        block_points=block,
        planned_blocks=count // block,
        replications=settings["replications"],
        seed=settings["seed"],
    )
    if n != count:
        return dict(result, status="INCOMPLETE_COVERAGE")
    if count % block:
        return dict(result, status="PARTIAL_CLOCK_BLOCK")
    if count // block < uncertainty.MIN_BLOCKS:
        return dict(result, status="TOO_FEW_BLOCKS")
    means = {
        name: [math.fsum(values[i : i + block]) / block for i in range(0, n, block)]
        for name, values in differences.items()
    }
    if any(max(values) == min(values) for values in means.values()):
        return dict(result, status="DEGENERATE_BENCHMARK_BLOCKS")
    rng = Random(settings["seed"])
    blocks = count // block
    replicas = {name: [] for name in BENCHMARKS}
    for _ in range(settings["replications"]):
        indices = [rng.randrange(blocks) for _ in range(blocks)]
        for name in BENCHMARKS:
            replicas[name].append(math.fsum(means[name][i] for i in indices) / blocks)
    tail = (1 - rule["familywise_confidence"]) / (2 * rule["family_size"])
    result["per_comparison_confidence"] = 1 - 2 * tail
    for name, values in replicas.items():
        values.sort()
        result["intervals"][name] = dict(
            lower=uncertainty.percentile(values, tail),
            upper=uncertainty.percentile(values, 1 - tail),
            bootstrap_se=stdev(values),
        )
    return dict(result, performed=True, status="EXPLORATORY_SIMULTANEOUS_INTERVALS")


def assess(p, raw, rule):
    """Never let a relative win erase a failed absolute control or coverage gate."""
    if raw.get("message") or raw.get("conclusion", "").startswith(
        ("BLOCKED", "NEEDS", "UNSUPPORTED")
    ):
        return dict(verdict=raw["conclusion"], benchmarks={}, research_candidate=False)
    if "metrics" not in raw:
        return dict(verdict="INCONCLUSIVE_DATA_SCOPE", benchmarks={}, research_candidate=False)
    rows = core.ledger(p)
    key = raw["primary_metric"]
    diffs = {name: [] for name in BENCHMARKS}
    for row in rows:
        if row["eligible"] == "0":
            continue
        b, c, y = (
            float(core.decimal(row[name]))
            for name in ("baseline_prediction_bps", "candidate_prediction_bps", "target_bps")
        )
        loss = (lambda x: abs(x - y)) if key == "mae_bps" else (lambda x: (x - y) ** 2)
        for name, value in [("baseline", b), ("zero", 0.0)]:
            diffs[name].append(loss(value) - loss(c))
    n = len(diffs["baseline"])
    gates = {
        name: dict(
            loss_reduction=None if n == 0 else math.fsum(values) / n,
            observed_clear=False
            if n == 0
            else math.fsum(values) / n > rule["minimum_effect"] + 1e-12,
        )
        for name, values in diffs.items()
    }
    intervals = paired_intervals(diffs, p, rule)
    incomplete = core.coverage(n, len(rows))
    if incomplete:
        verdict = incomplete
    elif not all(g["observed_clear"] for g in gates.values()):
        verdict = "OBSERVED_BENCHMARK_FAILURE"
    elif not intervals["performed"]:
        verdict = "INCONCLUSIVE_UNCERTAINTY"
    elif all(
        intervals["intervals"][name]["lower"] > rule["minimum_effect"] + 1e-12
        for name in BENCHMARKS
    ):
        verdict = "FURTHER_RESEARCH_ONLY"
    else:
        verdict = "INCONCLUSIVE_UNCERTAINTY"
    return dict(
        verdict=verdict,
        benchmarks=gates,
        simultaneous_uncertainty=intervals,
        minimum_effect=rule["minimum_effect"],
        primary_metric=key,
        research_candidate=verdict == "FURTHER_RESEARCH_ONLY",
    )


def narrative(result):
    verdict = result["conclusion"]
    if verdict == "OBSERVED_BENCHMARK_FAILURE":
        failed = ", ".join(
            k
            for k, v in result["benchmark_decision"]["benchmarks"].items()
            if not v["observed_clear"]
        )
        return f"The candidate failed the declared observed improvement requirement against: {failed}. A relative win alone is insufficient. Decision: withhold advancement and deployment; this does not establish a population loss."
    if verdict == "FURTHER_RESEARCH_ONLY":
        return "The candidate cleared both declared loss benchmarks and adjusted interval hurdles on this complete window. It merits further independent research; no deployment, economic execution edge or population guarantee is established."
    return f"Benchmark decision: {verdict}. Missing coverage, data scope or uncertainty prevents a positive research verdict. Forecast loss is not trading P&L; deployment remains unauthorized."


def finish(out, p, result):
    result.update(
        policy=p["policy"],
        deployment_authorized=False,
        formal_conclusion_authorized=False,
        answer=narrative(result),
        protocol_sha256=core.sha(out / "protocol.json"),
    )
    core.save(out / "result.json", result)
    body = (
        "# Benchmark research decision\n\n**"
        + result["conclusion"]
        + "**\n\n"
        + result["answer"]
        + "\n\n"
        + result.get("scope", "")
        + "\n\n"
    )
    body += "```json\n" + json.dumps(result, indent=2, allow_nan=False) + "\n```\n"
    (out / "report.md").write_text(body)
    (out / "report.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Benchmark decision</title><main style="font:17px/1.6 system-ui;max-width:1000px;margin:40px auto;padding:20px"><h1>'
        + escape(result["conclusion"])
        + "</h1><p>"
        + escape(result["answer"])
        + "</p><p>"
        + escape(result.get("scope", ""))
        + '</p><details><summary>Benchmarks, adjusted uncertainty and original findings</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(json.dumps(result, indent=2, allow_nan=False))
        + "</pre></details></main>"
    )
    core.save(
        out / "checksums.json",
        {str(f.relative_to(out)): core.sha(f) for f in sorted(out.rglob("*")) if f.is_file()},
    )
    return result


def run(protocol_path, out):
    p = core.strict_json(Path(protocol_path).read_bytes())
    if p.get("product") not in (PRODUCT, MARKET_PRODUCT):
        return (
            market.run(protocol_path, out)
            if p.get("workflow") == "market_evidence_bridge"
            else core.run(protocol_path, out)
        )
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "protocol.json", p)
    core.save(out / "started.json", dict(protocol_sha256=core.sha(out / "protocol.json")))
    result = dict(
        statistical_inference_performed=False,
        models_fitted=False,
        scope="Exploratory benchmark decision; local freeze is not independent preregistration.",
        limitations=[
            "Both baseline and zero-return controls must clear the same predeclared primary-loss hurdle.",
            "Intervals are exploratory and conditional on stationarity and adequate block length; formal validation and execution value remain unestablished.",
        ],
    )
    try:
        validate(p)
        core.save(out / "evaluation-protocol.json", p["evaluation"])
        if p["product"] == PRODUCT:
            raw = core.run(out / "evaluation-protocol.json", out / "evaluation")
            result.update(raw)
            if p["evaluation"]["source"] == "csv" and p["evaluation"]["data_state"] == "ATTACHED":
                decision = assess(p["evaluation"], raw, p["policy"])
            else:
                decision = dict(
                    verdict=raw["conclusion"]
                    if raw["conclusion"].startswith(("NEEDS", "BLOCKED", "UNSUPPORTED"))
                    else "INCONCLUSIVE_DATA_SCOPE",
                    benchmarks={},
                    research_candidate=False,
                )
        else:
            raw = market.run(out / "evaluation-protocol.json", out / "evaluation")
            result.update(raw)
            if "cases" in raw:
                decision = dict(
                    verdict="INCONCLUSIVE_DATA_SCOPE", benchmarks={}, research_candidate=False
                )
            elif "metrics" in raw:
                inner = core.strict_json((out / "evaluation/evaluation/protocol.json").read_bytes())
                evaluated = core.verify_completed(out / "evaluation/evaluation/report")
                decision = assess(inner, evaluated, p["policy"])
                result.update(
                    metrics=evaluated["metrics"],
                    primary_metric=evaluated["primary_metric"],
                    total_opportunities=evaluated["total_opportunities"],
                    eligible_opportunities=evaluated["eligible_opportunities"],
                )
            else:
                decision = dict(verdict=raw["conclusion"], benchmarks={}, research_candidate=False)
        result["evaluation_conclusion"] = raw["conclusion"]
        result["benchmark_decision"] = decision
        result["conclusion"] = decision["verdict"]
        result["scope"] = raw.get("scope", result["scope"])
        validate(p)
    except (core.StudyError, OSError, ValueError, KeyError, TypeError) as error:
        result.update(
            conclusion=error.code
            if isinstance(error, core.StudyError)
            and error.code.startswith(("BLOCKED", "NEEDS", "UNSUPPORTED"))
            else "BLOCKED_INTEGRITY",
            benchmark_decision=dict(research_candidate=False, benchmarks={}),
        )
    return finish(out, p, result)


def verify(out):
    out = Path(out)
    p = core.strict_json((out / "protocol.json").read_bytes())
    if p.get("product") not in (PRODUCT, MARKET_PRODUCT):
        return (
            market.verify(out)
            if p.get("workflow") == "market_evidence_bridge"
            else core.verify_completed(out)
        )
    files = core.strict_json((out / "checksums.json").read_bytes())
    actual = {
        str(f.relative_to(out))
        for f in out.rglob("*")
        if f.is_file() and f != out / "checksums.json"
    }
    if set(files) != actual or not {
        "result.json",
        "report.html",
        "report.md",
        "protocol.json",
        "started.json",
    } <= set(files):
        raise core.StudyError("BLOCKED_INTEGRITY", "Benchmark report inventory differs.")
    for name, expected in files.items():
        relative = Path(name)
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or (out / relative).is_symlink()
            or core.sha(out / relative) != expected
        ):
            raise core.StudyError("BLOCKED_INTEGRITY", "Benchmark report bytes changed.")
    validate(p)
    started = core.strict_json((out / "started.json").read_bytes())
    result = core.strict_json((out / "result.json").read_bytes())
    if (
        result["protocol_sha256"] != core.sha(out / "protocol.json")
        or started.get("protocol_sha256") != result["protocol_sha256"]
        or result["formal_conclusion_authorized"] is not False
        or result["policy"] != p["policy"]
        or result["deployment_authorized"] is not False
    ):
        raise core.StudyError("BLOCKED_INTEGRITY", "Benchmark provenance differs.")
    return result

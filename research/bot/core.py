"""Compile bounded studies, freeze inputs and produce scoped research conclusions."""

from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation, localcontext
import hashlib
from html import escape
import io
import json
import math
from pathlib import Path
import re

from research.bot import uncertainty

ROOT = Path(__file__).resolve().parents[2]
FAMILIES = ("forecast_information_value", "execution_cost_feasibility")
MAX_BYTES = 16 * 1024 * 1024
MAX_ROWS = 100_000
MIN_POINTS = 30
FORECAST_FIELDS = (
    "opportunity_id",
    "decision_time_ms",
    "eligible",
    "exclusion_reason",
    "feature_cutoff_ms",
    "baseline_prediction_bps",
    "candidate_prediction_bps",
    "target_bps",
)
COST_FIELDS = (
    "opportunity_id",
    "decision_time_ms",
    "eligible",
    "exclusion_reason",
    "signal_time_ms",
    "entry_quote_time_ms",
    "entry_bid",
    "entry_ask",
    "entry_bid_size",
    "entry_ask_size",
    "exit_quote_time_ms",
    "exit_bid",
    "exit_ask",
    "exit_bid_size",
    "exit_ask_size",
    "side",
)


class StudyError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(path, value):
    with path.open("xb") as stream:
        stream.write(encoded(value))


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise StudyError("INVALID_REQUEST", "Duplicate JSON field.")
            result[key] = value
        return result

    try:
        return json.loads(
            raw,
            object_pairs_hook=pairs,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError()),
        )
    except (ValueError, UnicodeError, TypeError) as exc:
        if isinstance(exc, StudyError):
            raise
        raise StudyError("INVALID_REQUEST", "Finite, unambiguous JSON is required.") from None


def number(value, name, lo=0, hi=1e9, integer=False):
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or not lo <= value <= hi
        or integer
        and type(value) is not int
    ):
        raise StudyError("NEEDS_SPECIFICATION", f"Invalid {name}.")
    return value


def identify(question, requested=None):
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1500:
        raise StudyError("NEEDS_SPECIFICATION", "Enter a specific research question.")
    text = question.lower()
    # Deliberately bounded intent matching. The displayed structured contract defines the test.
    if re.search(
        r"\b(maker|cancel|queue|funding|borrow|betting|options|portfolio optimization)\b", text
    ):
        raise StudyError(
            "UNSUPPORTED_HYPOTHESIS", "This MVP does not model that mechanism or cost."
        )
    forecast = bool(re.search(r"\b(forecast|forecasts|prediction|predictions|predictive)\b", text))
    cost = bool(
        re.search(
            r"\b(fee|fees|commission|commissions|taker|spread|latency|execution cost|execution costs)\b",
            text,
        )
    )
    if forecast and re.search(r"\b(profit|profitable|pnl|money|net return)\b", text):
        raise StudyError(
            "NEEDS_SPECIFICATION",
            "Forecast-loss improvement cannot answer a profitability question.",
        )
    if forecast and cost:
        raise StudyError(
            "NEEDS_SPECIFICATION", "Separate forecast-loss value from execution-cost feasibility."
        )
    inferred = FAMILIES[0] if forecast else FAMILIES[1] if cost else None
    if inferred is None:
        raise StudyError(
            "UNSUPPORTED_HYPOTHESIS", "Choose a forecast-loss or quoted execution-cost question."
        )
    if requested is not None and requested != inferred:
        raise StudyError("NEEDS_SPECIFICATION", "The question and selected study family disagree.")
    return inferred


def parameters(family, values):
    if not isinstance(values, dict):
        raise StudyError("NEEDS_SPECIFICATION", "Study parameters must be an object.")
    common = {"horizon_ms"}
    if family == FAMILIES[0]:
        allowed = common | {"metric"}
        if set(values) != allowed or values["metric"] not in ("mae", "mse"):
            raise StudyError(
                "NEEDS_SPECIFICATION",
                "Forecast studies require metric (mae or mse) and horizon_ms.",
            )
    else:
        allowed = common | {
            "delay_ms",
            "fee_bps_per_fill",
            "quantity_base",
            "max_quote_age_ms",
            "hurdle_bps",
        }
        if set(values) != allowed:
            raise StudyError(
                "NEEDS_SPECIFICATION",
                "Specify horizon, entry delay, per-fill fees, base quantity, quote age and hurdle.",
            )
        for name in ("delay_ms", "max_quote_age_ms"):
            number(values[name], name, 0, 60_000, integer=True)
        number(values["fee_bps_per_fill"], "fee_bps_per_fill", 0, 1000)
        number(values["quantity_base"], "quantity_base", 1e-12, 1e6)
        number(values["hurdle_bps"], "hurdle_bps", 0, 10_000)
    number(values["horizon_ms"], "horizon_ms", 1, 86_400_000, integer=True)
    if family == FAMILIES[1] and values["delay_ms"] >= values["horizon_ms"]:
        raise StudyError(
            "NEEDS_SPECIFICATION", "Entry delay must precede the decision-relative exit horizon."
        )
    return dict(values)


def metadata(value, family, params):
    required = {
        "schema_version",
        "family",
        "evidence_kind",
        "clock",
        "instrument",
        "calendar",
        "data_end_ms",
        "limitations",
    }
    required |= (
        {"model_training_end_ms", "horizon_ms"} if family == FAMILIES[0] else {"quantity_unit"}
    )
    if (
        not isinstance(value, dict)
        or set(value) != required
        or type(value["schema_version"]) is not int
        or value["schema_version"] != 1
        or value["family"] != family
    ):
        raise StudyError(
            "BLOCKED_DATA_QUALITY", "Metadata does not match the versioned family schema."
        )
    if value["evidence_kind"] not in ("user_supplied", "synthetic") or value["clock"] not in (
        "native_publisher_time_ms",
        "declared_receive_time_ms",
        "recorded_writer_time_ms",
        "synthetic_time_ms",
    ):
        raise StudyError(
            "BLOCKED_DATA_QUALITY", "Evidence and clock must use supported declared types."
        )
    if not isinstance(value["instrument"], str) or not 1 <= len(value["instrument"]) <= 100:
        raise StudyError("BLOCKED_DATA_QUALITY", "An instrument identity is required.")
    if (value["evidence_kind"] == "synthetic") != (value["clock"] == "synthetic_time_ms"):
        raise StudyError(
            "BLOCKED_DATA_QUALITY",
            "Synthetic evidence and synthetic clocks must be labelled consistently.",
        )
    limits = value["limitations"]
    if (
        not isinstance(limits, list)
        or not 1 <= len(limits) <= 12
        or any(not isinstance(s, str) or not 1 <= len(s) <= 500 for s in limits)
    ):
        raise StudyError("BLOCKED_DATA_QUALITY", "Declare the supplied data limitations.")
    cal = value["calendar"]
    if not isinstance(cal, dict) or set(cal) != {"start_ms", "end_ms", "grid_ms"}:
        raise StudyError("BLOCKED_DATA_QUALITY", "Declare the complete decision calendar.")
    for key in cal:
        number(cal[key], key, 0 if key != "grid_ms" else 1, 10**16, integer=True)
    span = cal["end_ms"] - cal["start_ms"]
    if span <= 0 or span % cal["grid_ms"] or not 1 <= span // cal["grid_ms"] <= MAX_ROWS:
        raise StudyError("BLOCKED_DATA_QUALITY", "Decision calendar must be a bounded exact grid.")
    number(value["data_end_ms"], "data_end_ms", cal["end_ms"], 10**16, integer=True)
    if family == FAMILIES[0]:
        number(
            value["model_training_end_ms"],
            "model_training_end_ms",
            0,
            cal["start_ms"] - 1,
            integer=True,
        )
        if value["horizon_ms"] != params["horizon_ms"] or type(value["horizon_ms"]) is not int:
            raise StudyError(
                "NEEDS_SPECIFICATION", "The forecast label horizon and requested horizon differ."
            )
    elif value["quantity_unit"] != "base_asset":
        raise StudyError(
            "BLOCKED_DATA_QUALITY",
            "Cost ledgers require base-asset quantities; no contract conversion is inferred.",
        )
    return value


def prepare(
    question, family=None, source="published", params=None, data=None, meta=None, inference=None
):
    """Read metadata/hash bytes only; do not inspect evaluation outcomes here."""
    selected = identify(question, family)
    values = parameters(selected, params or {})
    if inference is not None and (selected != FAMILIES[0] or source != "csv"):
        raise StudyError(
            "UNSUPPORTED_CONTRACT",
            "Intervals support supplied forecast ledgers only; published evidence and cost studies retain their existing scope.",
        )
    try:
        inference = uncertainty.contract(inference, values["horizon_ms"])
    except ValueError as error:
        raise StudyError("NEEDS_SPECIFICATION", str(error)) from None
    stated = re.findall(
        r"\b(\d+(?:\.\d+)?)\s*(milliseconds?|ms|seconds?|secs?|minutes?|mins?|hours?|[sh])\b",
        question.lower(),
    )
    allowed_times = {values["horizon_ms"]}
    if selected == FAMILIES[1]:
        allowed_times.update((values["delay_ms"], values["max_quote_age_ms"]))
    for amount, unit in stated:
        factor = (
            1
            if unit in ("ms", "millisecond", "milliseconds")
            else 3600000
            if unit in ("h", "hour", "hours")
            else 60000
            if unit.startswith(("min",))
            else 1000
        )
        if float(amount) * factor not in allowed_times:
            raise StudyError(
                "NEEDS_SPECIFICATION",
                "A time stated in the question differs from the structured contract.",
            )
    protocol = dict(
        schema_version=1,
        product="research_bot_mvp",
        family=selected,
        question=question.strip(),
        parameters=values,
        source=source,
        minimum_points=MIN_POINTS,
        source_bindings={},
        inference=inference,
        uncertainty_method_sha256=sha(Path(uncertainty.__file__)),
        method_sha256=sha(Path(__file__)),
        evidence_scope="EXPLORATORY_NOT_INDEPENDENTLY_PREREGISTERED",
        protocol_freeze="Written before this run evaluates outcomes; this is not proof of an untouched holdout.",
        deployment_authorized=False,
    )
    if source == "published":
        if data is not None or meta is not None:
            raise StudyError(
                "NEEDS_SPECIFICATION", "Published evidence does not accept an uploaded ledger."
            )
        if selected == FAMILIES[0] and values["horizon_ms"] != 5000:
            raise StudyError(
                "UNSUPPORTED_CONTRACT",
                "Published forecast evidence has a fixed five-second horizon.",
            )
        if selected == FAMILIES[1] and (
            values["horizon_ms"] != 1000
            or values["delay_ms"] not in (0, 25, 50, 100, 250, 500)
            or values["fee_bps_per_fill"] not in (0, 1, 3, 5)
            or values["quantity_base"] != 0.001
            or values["max_quote_age_ms"] != 2000
        ):
            raise StudyError(
                "UNSUPPORTED_CONTRACT",
                "Published cost evidence supports only its original 24 cells, 0.001 BTC and 2000 ms quote-age bound.",
            )
        from research.autolab.controller import bindings

        protocol["source_bindings"] = {
            k: v
            for k, v in bindings().items()
            if k.startswith(("reports/", "research/", "configs/", "scripts/", "cel/", ".github/"))
        }
    elif source == "csv":
        if (data is None) != (meta is None):
            raise StudyError("NEEDS_DATA", "Supply both the CSV and its metadata, or neither.")
        if data is None and meta is None:
            protocol["estimand"] = (
                "Mean baseline loss minus candidate loss on the declared common calendar; zero forecast control retained."
                if selected == FAMILIES[0]
                else "Mean quoted round-trip bps on entry notional after the specified two-fill commissions; compare with declared hurdle."
            )
            protocol["data_state"] = "NEEDS_DATA"
            return protocol
        for label, path in [("data", Path(data)), ("metadata", Path(meta))]:
            if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= MAX_BYTES:
                raise StudyError(
                    "BLOCKED_DATA_QUALITY", "Provide bounded regular CSV and metadata files."
                )
            protocol["source_bindings"][label] = {"path": str(path.resolve()), "sha256": sha(path)}
        raw_meta = Path(meta).read_bytes()
        if (
            hashlib.sha256(raw_meta).hexdigest()
            != protocol["source_bindings"]["metadata"]["sha256"]
        ):
            raise StudyError("BLOCKED_INTEGRITY", "Metadata changed while preparing the protocol.")
        value = strict_json(raw_meta)
        metadata(value, selected, values)
        try:
            uncertainty.contract(inference, values["horizon_ms"], value["calendar"])
        except ValueError as error:
            raise StudyError("NEEDS_SPECIFICATION", str(error)) from None
        protocol["metadata"] = value
    else:
        raise StudyError("NEEDS_SPECIFICATION", "Choose published or csv evidence.")
    protocol["estimand"] = (
        "Mean baseline loss minus candidate loss on the declared common calendar; zero forecast control retained."
        if selected == FAMILIES[0]
        else "Mean quoted round-trip bps on entry notional after the specified two-fill commissions; compare with declared hurdle."
    )
    protocol["data_state"] = "ATTACHED"
    return protocol


def validate_protocol(p):
    """Recompile the contract and source hashes; callers cannot forge a frozen run."""
    if not isinstance(p, dict) or p.get("method_sha256") != sha(Path(__file__)):
        raise StudyError("BLOCKED_INTEGRITY", "The frozen method differs.")
    source = p.get("source")
    paths = p.get("source_bindings", {})
    data = paths.get("data", {}).get("path") if source == "csv" else None
    meta = paths.get("metadata", {}).get("path") if source == "csv" else None
    fresh = prepare(
        p.get("question"),
        p.get("family"),
        source,
        p.get("parameters"),
        data,
        meta,
        p.get("inference"),
    )
    if fresh != p:
        raise StudyError(
            "BLOCKED_INTEGRITY", "Contract or input bytes changed after protocol freeze."
        )


def integer(text):
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{1,17}", text):
        raise StudyError(
            "BLOCKED_DATA_QUALITY", "Timestamp fields require unsigned integer milliseconds."
        )
    return int(text)


def decimal(text, positive=False, nonnegative=False):
    if not isinstance(text, str) or len(text) > 64:
        raise StudyError("BLOCKED_DATA_QUALITY", "Bounded decimal fields required.")
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise StudyError("BLOCKED_DATA_QUALITY", "Invalid decimal field.") from None
    if (
        not value.is_finite()
        or value.copy_abs() > Decimal("1e12")
        or (value and value.adjusted() < -18)
        or positive
        and value <= 0
        or nonnegative
        and value < 0
    ):
        raise StudyError("BLOCKED_DATA_QUALITY", "Decimal outside finite supported bounds.")
    return value


def ledger(p):
    path = Path(p["source_bindings"]["data"]["path"])
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != p["source_bindings"]["data"]["sha256"]:
        raise StudyError("BLOCKED_INTEGRITY", "Ledger bytes differ from the frozen source.")
    if len(raw) > MAX_BYTES:
        raise StudyError("BLOCKED_DATA_QUALITY", "Ledger exceeds byte budget.")
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
        expected = FORECAST_FIELDS if p["family"] == FAMILIES[0] else COST_FIELDS
        if reader.fieldnames != list(expected):
            raise StudyError(
                "BLOCKED_DATA_QUALITY", "Ledger header/order differs from the published schema."
            )
        rows = []
        seen = set()
        cal = p["metadata"]["calendar"]
        count = (cal["end_ms"] - cal["start_ms"]) // cal["grid_ms"]
        for i, row in enumerate(reader):
            if (
                i >= count
                or i >= MAX_ROWS
                or set(row) != set(expected)
                or any(v is None for v in row.values())
            ):
                raise StudyError(
                    "BLOCKED_DATA_QUALITY", "Unexpected, missing or extra ledger cells."
                )
            identifier = row["opportunity_id"]
            if not re.fullmatch("[A-Za-z0-9_.:-]{1,100}", identifier) or identifier in seen:
                raise StudyError("BLOCKED_DATA_QUALITY", "Unique bounded opportunity IDs required.")
            seen.add(identifier)
            stamp = integer(row["decision_time_ms"])
            if stamp != cal["start_ms"] + i * cal["grid_ms"]:
                raise StudyError(
                    "BLOCKED_DATA_QUALITY",
                    "Calendar row missing, duplicated or out of order; do not sort.",
                )
            if row["eligible"] not in ("0", "1"):
                raise StudyError("BLOCKED_DATA_QUALITY", "Eligibility must be exactly 0 or 1.")
            if row["eligible"] == "0":
                if not 1 <= len(row["exclusion_reason"]) <= 200 or any(
                    row[k] != "" for k in expected[4:]
                ):
                    raise StudyError(
                        "BLOCKED_DATA_QUALITY",
                        "Excluded rows need a reason and empty measurement cells.",
                    )
            elif row["exclusion_reason"] != "":
                raise StudyError(
                    "BLOCKED_DATA_QUALITY", "Eligible rows cannot carry an exclusion reason."
                )
            elif stamp + p["parameters"]["horizon_ms"] > p["metadata"]["data_end_ms"]:
                raise StudyError(
                    "BLOCKED_DATA_QUALITY", "Target/exit exceeds the declared source endpoint."
                )
            rows.append(row)
        if len(rows) != count:
            raise StudyError(
                "BLOCKED_DATA_QUALITY", "Ledger does not preserve the full declared calendar."
            )
        return rows
    except (UnicodeError, csv.Error):
        raise StudyError("BLOCKED_DATA_QUALITY", "CSV must be valid bounded UTF-8.") from None


def classify(value, positive, negative):
    return positive if value > 1e-12 else negative if value < -1e-12 else "NUMERICALLY_EQUAL"


def coverage(n, total):
    return (
        "INCONCLUSIVE_NO_ELIGIBLE_DATA"
        if n == 0
        else "INCONCLUSIVE_INCOMPLETE_COVERAGE"
        if n != total
        else "INCONCLUSIVE_INSUFFICIENT_OBSERVATIONS"
        if n < MIN_POINTS
        else None
    )


def supplied_forecast(p, rows):
    pairs = []
    for row in rows:
        if row["eligible"] == "0":
            continue
        if integer(row["feature_cutoff_ms"]) > integer(row["decision_time_ms"]):
            raise StudyError(
                "BLOCKED_DATA_QUALITY", "A forecast uses features declared after its decision."
            )
        pairs.append(
            tuple(
                float(decimal(row[k]))
                for k in ("baseline_prediction_bps", "candidate_prediction_bps", "target_bps")
            )
        )
    metrics = {}
    if pairs:
        n = len(pairs)
        for name, index in [("baseline", 0), ("candidate", 1), ("zero", None)]:
            errors = [(0 if index is None else r[index]) - r[2] for r in pairs]
            metrics[name] = {
                "mae_bps": math.fsum(abs(e) for e in errors) / n,
                "mse_bps_squared": math.fsum(e * e for e in errors) / n,
            }
    key = "mae_bps" if p["parameters"]["metric"] == "mae" else "mse_bps_squared"
    losses = [
        (abs(b - y) - abs(c - y)) if key == "mae_bps" else ((b - y) ** 2 - (c - y) ** 2)
        for b, c, y in pairs
    ]
    delta = None if not pairs else math.fsum(losses) / len(pairs)
    state = coverage(len(pairs), len(rows)) or classify(
        delta, "DESCRIPTIVE_IMPROVEMENT", "DESCRIPTIVE_DETERIORATION"
    )
    result = dict(
        conclusion=state,
        primary_metric=key,
        paired_loss_reduction=delta,
        metrics=metrics,
        total_opportunities=len(rows),
        eligible_opportunities=len(pairs),
        excluded_opportunities=len(rows) - len(pairs),
    )
    if p.get("inference") is not None:
        interval = uncertainty.evaluate(
            losses,
            calendar=p["metadata"]["calendar"],
            horizon_ms=p["parameters"]["horizon_ms"],
            settings=p["inference"],
            total_opportunities=len(rows),
            unit=key,
        )
        result["uncertainty"] = interval
        result["statistical_inference_performed"] = interval["performed"]
        result["descriptive_conclusion"] = state
        result["conclusion"] = (
            interval["status"]
            if interval["performed"]
            else (coverage(len(pairs), len(rows)) or "INCONCLUSIVE_UNCERTAINTY")
        )
    return result


def supplied_cost(p, rows):
    params = p["parameters"]
    results = []
    unavailable = []
    qty = Decimal(str(params["quantity_base"]))
    rate = Decimal(str(params["fee_bps_per_fill"])) / Decimal(10000)
    with localcontext() as ctx:
        ctx.prec = 40
        for row in rows:
            if row["eligible"] == "0":
                unavailable.append(
                    {"opportunity_id": row["opportunity_id"], "reason": row["exclusion_reason"]}
                )
                continue
            stamp = integer(row["decision_time_ms"])
            arrival = stamp + params["delay_ms"]
            exit_time = stamp + params["horizon_ms"]
            if integer(row["signal_time_ms"]) > stamp:
                raise StudyError("BLOCKED_DATA_QUALITY", "Signal declared after decision.")
            quotes = {}
            for prefix, when in [("entry", arrival), ("exit", exit_time)]:
                age = when - integer(row[prefix + "_quote_time_ms"])
                if not 0 <= age <= params["max_quote_age_ms"]:
                    raise StudyError(
                        "BLOCKED_DATA_QUALITY", "Future or stale quote in a declared eligible row."
                    )
                bid, ask = (
                    decimal(row[prefix + "_" + side], positive=True) for side in ("bid", "ask")
                )
                bs, asize = (
                    decimal(row[prefix + "_" + side + "_size"], nonnegative=True)
                    for side in ("bid", "ask")
                )
                if bid > ask:
                    raise StudyError("BLOCKED_DATA_QUALITY", "Crossed book.")
                quotes[prefix] = (bid, ask, bs, asize)
            e, x = quotes["entry"], quotes["exit"]
            if row["side"] == "buy":
                entry, exit_price, size0, size1, sign = e[1], x[0], e[3], x[2], 1
            elif row["side"] == "sell":
                entry, exit_price, size0, size1, sign = e[0], x[1], e[2], x[3], -1
            else:
                raise StudyError("BLOCKED_DATA_QUALITY", "Side must be buy or sell.")
            if min(size0, size1) < qty:
                unavailable.append(
                    {
                        "opportunity_id": row["opportunity_id"],
                        "reason": "INSUFFICIENT_DISPLAYED_DEPTH",
                    }
                )
                continue
            gross = qty * sign * (exit_price - entry)
            fees = rate * qty * (entry + exit_price)
            net = gross - fees
            results.append(
                dict(
                    opportunity_id=row["opportunity_id"],
                    entry_price=str(entry),
                    exit_price=str(exit_price),
                    gross_quote_pnl=str(gross),
                    commissions_quote=str(fees),
                    net_after_specified_fees_quote=str(net),
                    net_bps=float(net / (qty * entry) * 10000),
                )
            )
    mean = None if not results else math.fsum(r["net_bps"] for r in results) / len(results)
    state = coverage(len(results), len(rows)) or classify(
        mean - params["hurdle_bps"],
        "CONDITIONAL_MEAN_ABOVE_HURDLE",
        "CONDITIONAL_MEAN_BELOW_HURDLE",
    )
    return dict(
        conclusion=state,
        total_opportunities=len(rows),
        eligible_opportunities=len(results),
        unavailable_opportunities=unavailable,
        mean_net_bps=mean,
        no_trade_control_bps=0.0,
        trades=results,
    )


def published_forecast(p):
    from research.autolab import cross_date_forecast as cross, native_forecast
    from research.autolab.qualification import digest

    native_forecast.verify_published(ROOT / "reports/native_forecast_20261130")
    cross.verify_published(ROOT / "reports/cross_date_forecast_20261130")
    cases = []
    metric = "mae_bps" if p["parameters"]["metric"] == "mae" else "mse_bps_squared"
    for day in ("2023-09-01", "2023-09-03", "2023-09-04"):
        path = (
            ROOT / "reports/native_forecast_20261130/result.json"
            if day == "2023-09-01"
            else ROOT / f"reports/cross_date_forecast_20261130/{day}-result.json"
        )
        report = strict_json(path.read_bytes())
        scores = report["phases"]["evaluation"] if day == "2023-09-01" else report["losses"]
        for lag in (0, 100, 500, 1000):
            name = f"local_plus_binance_lag_{lag}"
            delta = scores["metrics"]["local"][metric] - scores["metrics"][name][metric]
            cases.append(
                dict(
                    window=day,
                    lag_ms=lag,
                    points=scores["count"],
                    primary_loss_reduction=delta,
                    assessment=classify(
                        delta, "DESCRIPTIVE_IMPROVEMENT", "DESCRIPTIVE_DETERIORATION"
                    ),
                    local=scores["metrics"]["local"],
                    candidate=scores["metrics"][name],
                    zero=scores["metrics"]["zero"],
                    training_mean=scores["metrics"]["training_mean"],
                    source_sha256=digest(path),
                )
            )
    return dict(
        conclusion="INCONCLUSIVE_INCOMPLETE_REPLICATION",
        primary_metric=metric,
        cases=cases,
        blocked_dates=[
            strict_json(
                (ROOT / "reports/cross_date_forecast_20261130/2023-09-02-result.json").read_bytes()
            )
        ],
        aggregate_computed=False,
        new_market_observations=0,
    )


def published_cost(p):
    from research.autolab.controller import latency_reproduction
    from research.roadmap.latency_publication import verify_inputs

    latency_reproduction({})
    report, _ = verify_inputs(ROOT / "reports/latency_cost_20261124")
    params = p["parameters"]
    full = report["phases"]["full"]
    cells = []
    selected = f"{params['delay_ms']}/{params['fee_bps_per_fill']:g}"
    for name, cell in full["cells"].items():
        delay, fee = name.split("/")
        mean = cell["equal_day_mean"]["roundtrip_entry_notional_bps"]
        cells.append(
            dict(
                delay_ms=int(delay),
                fee_bps_per_fill=float(fee),
                mean_net_bps=mean,
                assessment=classify(
                    mean - params["hurdle_bps"],
                    "CONDITIONAL_MEAN_ABOVE_HURDLE",
                    "CONDITIONAL_MEAN_BELOW_HURDLE",
                ),
            )
        )
    mean = full["cells"][selected]["equal_day_mean"]["roundtrip_entry_notional_bps"]
    return dict(
        conclusion="INCONCLUSIVE_DATA_SCOPE",
        selected_case=dict(
            delay_ms=params["delay_ms"],
            fee_bps_per_fill=params["fee_bps_per_fill"],
            mean_net_bps=mean,
            assessment=classify(
                mean - params["hurdle_bps"],
                "CONDITIONAL_MEAN_ABOVE_HURDLE",
                "CONDITIONAL_MEAN_BELOW_HURDLE",
            ),
        ),
        all_predeclared_cases=cells,
        common_opportunities=full["common_opportunities"],
        observed_dates=full["occupied_days"],
        planned_slots=full["planned_slots"],
        available_slots=full["supplement_available_slots"],
        new_market_observations=0,
    )


def evaluate(p):
    validate_protocol(p)
    if p["data_state"] == "NEEDS_DATA":
        return dict(conclusion="NEEDS_DATA")
    if p["source"] == "published":
        result = published_forecast(p) if p["family"] == FAMILIES[0] else published_cost(p)
    else:
        rows = ledger(p)
        result = (
            supplied_forecast(p, rows) if p["family"] == FAMILIES[0] else supplied_cost(p, rows)
        )
        result["evidence_kind"] = p["metadata"]["evidence_kind"]
        result["raw_provenance_independently_verified"] = False
        result["declared_clock"] = p["metadata"]["clock"]
    validate_protocol(p)  # source mutation during evaluation invalidates the result
    return result


def answer(p, result):
    if result.get("message"):
        return "No research conclusion was produced: " + result["message"]
    if result["conclusion"] == "NEEDS_DATA":
        return "Attach a full-calendar ledger and matching metadata. No outcome was evaluated."
    if p["family"] == FAMILIES[0]:
        if "cases" in result:
            wins = sum(row["primary_loss_reduction"] > 1e-12 for row in result["cases"])
            return (
                f"On the valid retained windows, {wins}/{len(result['cases'])} fixed cases reduce the selected {p['parameters']['metric'].upper()} loss. "
                "The required replication includes a blocked date, so no complete-replication aggregate is produced. All metrics and controls remain in the evidence record."
            )
        delta = result.get("paired_loss_reduction")
        if delta is None:
            return "No eligible forecast pairs are available; missing outcomes remain unknown."
        interval = result.get("uncertainty")
        detail = ""
        if interval is not None:
            detail = (
                f" Exploratory 95% clock-block interval: [{interval['ci_95'][0]:+.8f}, {interval['ci_95'][1]:+.8f}] {interval['unit']}; required improvement {interval['decision_hurdle']:.8f}. Its stationarity/dependence assumptions remain unverified."
                if interval["performed"]
                else f" No interval computed: {interval['status']}."
            )
        return (
            f"On {result['eligible_opportunities']} supplied comparable points, baseline minus candidate {p['parameters']['metric'].upper()} is {delta:+.8f}. "
            f"Disposition: {result['conclusion']}. Positive means lower candidate loss. MAE, MSE and the zero control are retained; this is not execution value."
            + detail
        )
    selected = result.get("selected_case", result)
    mean = selected.get("mean_net_bps")
    if mean is None:
        return (
            "No depth-supported quoted round trips are available; no strategy return is inferred."
        )
    return (
        f"The modeled mean after specified fees is {mean:+.8f} bps per entry notional. "
        f"Disposition: {result['conclusion']}. This is an independent-opportunity quote counterfactual, not realized portfolio P&L. "
        "See retained coverage, every declared cost case and omitted costs before interpreting the result."
    )


def reject(out, question, error):
    out.mkdir(parents=True, exist_ok=False)
    value = dict(
        schema_version=1,
        question=question,
        conclusion=error.code,
        message=str(error),
        deployment_authorized=False,
        statistical_inference_performed=False,
    )
    save(out / "result.json", value)
    (out / "report.md").write_text(
        "# Research request not evaluated\n\n" + error.code + "\n\n" + str(error) + "\n"
    )
    return value


def verify_completed(out):
    inventory = strict_json((out / "checksums.json").read_bytes())
    expected = {"protocol.json", "started.json", "result.json", "report.md", "report.html"}
    if set(inventory) != expected or {p.name for p in out.iterdir()} != expected | {
        "checksums.json"
    }:
        raise StudyError(
            "BLOCKED_INTEGRITY", "Incomplete or unexpected result inventory; do not overwrite it."
        )
    for name, expected_sha in inventory.items():
        path = out / name
        if path.is_symlink() or sha(path) != expected_sha:
            raise StudyError("BLOCKED_INTEGRITY", "Completed result inventory changed.")
    p = strict_json((out / "protocol.json").read_bytes())
    validate_protocol(p)
    result = strict_json((out / "result.json").read_bytes())
    started = strict_json((out / "started.json").read_bytes())
    if (
        result.get("protocol_sha256") != sha(out / "protocol.json")
        or started.get("protocol_sha256") != sha(out / "protocol.json")
        or result.get("method_sha256") != sha(Path(__file__))
        or result.get("deployment_authorized") is not False
    ):
        raise StudyError(
            "BLOCKED_INTEGRITY", "Cached result provenance differs from its frozen protocol."
        )
    return result


def run(protocol_path, out):
    """Validate a frozen protocol, then keep its receipt and a fail-closed report."""
    if protocol_path.stat().st_size > MAX_BYTES:
        raise StudyError("INVALID_REQUEST", "Protocol exceeds budget.")
    p = strict_json(protocol_path.read_bytes())
    if not isinstance(p, dict):
        raise StudyError("INVALID_REQUEST", "Protocol must be an object.")
    out.mkdir(parents=True, exist_ok=False)
    save(out / "protocol.json", p)
    save(
        out / "started.json",
        {"protocol_sha256": sha(protocol_path), "method_sha256": sha(Path(__file__))},
    )
    result = dict(
        schema_version=1,
        question=p.get("question"),
        family=p.get("family"),
        protocol_sha256=sha(protocol_path),
        method_sha256=sha(Path(__file__)),
        scope="Exploratory supplied-ledger study"
        if p.get("source") == "csv"
        else "Reused published evidence; no new validation",
        statistical_inference_performed=False,
        deployment_authorized=False,
        models_fitted=False,
    )
    try:
        result.update(evaluate(p))
    except (StudyError, OSError, ValueError, KeyError, TypeError) as error:
        result.update(
            conclusion=error.code if isinstance(error, StudyError) else "BLOCKED_INTEGRITY",
            message=str(error)
            if isinstance(error, StudyError)
            else "Study integrity check failed; inspect inputs and method bindings.",
        )
    result["limitations"] = [
        "A locally frozen protocol is not independent preregistration or proof of untouched data.",
        "The optional exploratory interval is conditional on stationarity and the chosen block capturing dependence; formal significance, a population advantage and deployment readiness are not established."
        if p.get("inference") is not None
        else "No confidence interval, significance, population advantage or deployment readiness is established.",
        "Ledger timestamps and training boundaries are declarations, not independently authenticated raw-data provenance."
        if p.get("source") == "csv"
        else "Retained source exclusions and historical clock assumptions remain; no date is replaced.",
        "Forecast loss does not establish economic execution value."
        if p.get("family") == FAMILIES[0]
        else "Quoted full-fill counterfactuals only; competition, extra slippage, funding, borrowing and portfolio exposure are not modeled. Each opportunity is independent; quote depth is not replenished into a simulated portfolio.",
    ]
    if p.get("metadata", {}).get("evidence_kind") == "synthetic":
        result["scope"] = "SYNTHETIC PIPELINE DEMONSTRATION; no market evidence"
    result["limitations"].extend(p.get("metadata", {}).get("limitations", []))
    if p.get("metadata", {}).get("evidence_kind") == "synthetic":
        result["limitations"].insert(
            0, "SYNTHETIC EXAMPLE: invented data tests the pipeline and is not market evidence."
        )
    result["answer"] = answer(p, result)
    save(out / "result.json", result)
    title = str(result["conclusion"])
    text = f"# Research bot report\n\n**{title}**\n\nQuestion: {p.get('question', 'Unspecified')}\n\nScope: {result['scope']}\n\n"
    text += (
        "## Evidence and calculations\n\n```json\n"
        + json.dumps(result, indent=2, allow_nan=False)
        + "\n```\n\n"
    )
    text += (
        "## Interpretation limits\n\n" + "\n".join("- " + s for s in result["limitations"]) + "\n"
    )
    (out / "report.md").write_text(
        text.replace(
            "## Evidence and calculations", result["answer"] + "\n\n## Evidence and calculations"
        )
    )
    (out / "report.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Research bot result</title><style>body{font:16px/1.6 system-ui;max-width:1000px;margin:40px auto;padding:20px;color:#18352f}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f1f5f2;padding:20px}h1{overflow-wrap:anywhere}.answer{padding:24px;background:#e7f1eb;border-radius:8px;font-size:1.1rem}</style><h1>'
        + escape(title)
        + "</h1><p>"
        + escape(str(p.get("question", "")))
        + '</p><p class="answer">'
        + escape(result["answer"])
        + "</p><p>"
        + escape(result["scope"])
        + "</p><ul>"
        + "".join("<li>" + escape(s) + "</li>" for s in result["limitations"])
        + "</ul><details><summary>Full evidence, metrics and provenance</summary><pre>"
        + escape(json.dumps(result, indent=2, allow_nan=False))
        + "</pre></details></html>"
    )
    save(out / "checksums.json", {f.name: sha(f) for f in sorted(out.iterdir()) if f.is_file()})
    return result

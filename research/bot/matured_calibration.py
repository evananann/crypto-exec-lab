"""Retrospective median calibration with nominally matured labels and matched adaptive controls."""

import argparse
from collections import deque
import csv
from fractions import Fraction
import hashlib
import heapq
import io
import math
from pathlib import Path

from research.bot import core, mae_scaling as source, brief

PLAN = core.ROOT / "research/bot/examples/matured-calibration-replay.json"
PLAN_SHA256 = "93d1b64d38b63fa264b306c187f6bdc6af8a2c9fec265d5c20d5d56b99d81588"
PUBLICATION = core.ROOT / "reports/matured_calibration_20261208"
POLICIES = (
    "zero",
    "baseline",
    "candidate",
    "matured_target_median",
    "baseline_residual_median",
    "candidate_residual_median",
)
CONTROLS = ("zero", "baseline_residual_median", "matured_target_median")
TRACE_FIELDS = (
    "opportunity_id",
    "decision_time_ms",
    "eligible",
    "exclusion_reason",
    "matured_prior_labels",
    "latest_admitted_label_available_ms",
    "current_label_available_ms",
    "baseline_correction_bps_exact",
    "candidate_correction_bps_exact",
    *(p + "_bps_exact" for p in POLICIES),
    "target_bps_exact",
)
LIMITS = [
    "Retrospective policy development on already-inspected December 2–4 recordings, motivated by prior forecast failures. No fresh observations, untouched holdout or independent replication.",
    "A historical label is admitted only when its declared decision time + target horizon + 1ms is no later than the current decision. This nominal availability contract is not authenticated label delivery or independent UTC accuracy.",
    "The source common eligibility set is retrospective and requires future target availability. Missing rows remain excluded for every policy; their absent forecasts are not reconstructed. The replay does not establish executable online eligibility.",
    "Corrections estimate an expanding median of past residuals against original unadjusted forecasts. They learn from matured evaluation-stream labels; base models are not refitted, but this is not a fixed held-out forecast comparison.",
    "All six policies, three dates and startup observations remain. State resets each session. No window, scale, candidate ranking or winner selection is performed; the same admitted labels feed both residual corrections and the adaptive target-median control.",
    "Exact rational replay arithmetic concerns retained decimal values. It does not remove source/measurement uncertainty. Forecast MAE is not execution utility, returns or trading profit.",
    "No inference or calibration-estimation uncertainty is computed. Overlapping targets and adaptive parameter estimation prevent these point results from establishing population advantage or deployment readiness.",
    "The original campaign stays closed at OBSERVED_BENCHMARK_FAILURE / DO_NOT_DEPLOY. Qualified acquisition, target execution evidence and genuinely new evaluation remain separate gates.",
]


def require(ok):
    if not ok:
        raise ValueError("Matured-label calibration replay did not verify.")


def rational(text):
    value = core.decimal(text)
    return Fraction(value) if value else Fraction(0)


def ratio(value):
    return dict(numerator=str(value.numerator), denominator=str(value.denominator))


def unpack(value):
    return Fraction(int(value["numerator"]), int(value["denominator"]))


class Median:
    """Exact expanding median with O(log n) admission and deterministic even-count midpoint."""

    def __init__(self):
        self.low, self.high = [], []

    def add(self, value):
        require(isinstance(value, Fraction))
        if not self.low or value <= -self.low[0]:
            heapq.heappush(self.low, -value)
        else:
            heapq.heappush(self.high, value)
        if len(self.low) > len(self.high) + 1:
            heapq.heappush(self.high, -heapq.heappop(self.low))
        if len(self.high) > len(self.low):
            heapq.heappush(self.low, -heapq.heappop(self.high))

    def value(self):
        if not self.low:
            return Fraction(0)
        return -self.low[0] if len(self.low) > len(self.high) else (-self.low[0] + self.high[0]) / 2


def replay(rows, horizon_ms):
    require(type(horizon_ms) is int and 1 <= horizon_ms <= 86400000)
    require(isinstance(rows, list) and len(rows) <= core.MAX_ROWS)
    pending = deque()
    target_median, baseline_median, candidate_median = Median(), Median(), Median()
    total = {p: dict(absolute=Fraction(0), signed=Fraction(0)) for p in POLICIES}
    trace = []
    mature = eligible = startup = adaptive = 0
    latest = None
    previous = -1
    seen = set()
    for row in rows:
        require(isinstance(row, dict) and set(row) == set(core.FORECAST_FIELDS))
        stamp = core.integer(row["decision_time_ms"])
        require(
            stamp > previous
            and isinstance(row["opportunity_id"], str)
            and 1 <= len(row["opportunity_id"]) <= 100
            and row["opportunity_id"] not in seen
            and row["eligible"] in ("0", "1")
        )
        previous = stamp
        seen.add(row["opportunity_id"])
        while pending and pending[0][0] <= stamp:
            available, target, base, candidate = pending.popleft()
            require(available <= stamp)
            target_median.add(target)
            baseline_median.add(target - base)
            candidate_median.add(target - candidate)
            mature += 1
            latest = available
        record = dict.fromkeys(TRACE_FIELDS, "")
        record.update(
            opportunity_id=row["opportunity_id"],
            decision_time_ms=stamp,
            eligible=row["eligible"],
            exclusion_reason=row["exclusion_reason"],
            matured_prior_labels=mature,
            latest_admitted_label_available_ms="" if latest is None else latest,
            current_label_available_ms=stamp + horizon_ms + 1,
        )
        if row["eligible"] == "0":
            require(
                bool(row["exclusion_reason"])
                and all(row[k] == "" for k in core.FORECAST_FIELDS[4:])
            )
            trace.append(record)
            continue
        require(row["exclusion_reason"] == "" and core.integer(row["feature_cutoff_ms"]) <= stamp)
        base, candidate = (
            rational(row[k]) for k in ("baseline_prediction_bps", "candidate_prediction_bps")
        )
        b_correction, c_correction = baseline_median.value(), candidate_median.value()
        predictions = dict(
            zero=Fraction(0),
            baseline=base,
            candidate=candidate,
            matured_target_median=target_median.value(),
            baseline_residual_median=base + b_correction,
            candidate_residual_median=candidate + c_correction,
        )
        target = rational(row["target_bps"])
        for policy, prediction in predictions.items():
            error = prediction - target
            total[policy]["absolute"] += abs(error)
            total[policy]["signed"] += error
            record[policy + "_bps_exact"] = str(prediction)
        record.update(
            baseline_correction_bps_exact=str(b_correction),
            candidate_correction_bps_exact=str(c_correction),
            target_bps_exact=str(target),
        )
        trace.append(record)
        eligible += 1
        startup += mature == 0
        adaptive += mature > 0
        # The current target is enqueued only after every current prediction is fixed.
        pending.append((stamp + horizon_ms + 1, target, base, candidate))
    metrics = {
        p: None
        if not eligible
        else dict(
            points=eligible,
            mae_bps=float(v["absolute"] / eligible),
            mae_exact=ratio(v["absolute"] / eligible),
            mean_error_bps=float(v["signed"] / eligible),
            mean_error_exact=ratio(v["signed"] / eligible),
        )
        for p, v in total.items()
    }
    comparisons = {}
    if eligible:
        primary = unpack(metrics["candidate_residual_median"]["mae_exact"])
        for control in CONTROLS:
            gain = unpack(metrics[control]["mae_exact"]) - primary
            comparisons[control] = dict(
                mae_reduction_bps=float(gain),
                mae_reduction_exact=ratio(gain),
                strict_observed_improvement=gain > 0,
            )
    return dict(
        status="NO_ELIGIBLE_POINTS" if not eligible else "NOMINAL_MATURITY_REPLAY",
        total_opportunities=len(rows),
        eligible_opportunities=eligible,
        excluded_opportunities=len(rows) - eligible,
        startup_opportunities=startup,
        adaptive_opportunities=adaptive,
        matured_labels_at_last_decision=mature,
        metrics=metrics,
        primary_comparisons=comparisons,
        observed_control_screen_passed=bool(eligible)
        and all(c["strict_observed_improvement"] for c in comparisons.values()),
        trace=trace,
    )


def ledger_text(trace):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=TRACE_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(trace)
    return stream.getvalue()


def methods():
    paths = (
        Path(__file__),
        PLAN,
        Path(core.__file__),
        Path(source.__file__),
        Path(source.parent.__file__),
        Path(brief.__file__),
    )
    return {str(p.relative_to(core.ROOT)): core.sha(p) for p in paths}


def calculate():
    require(core.sha(PLAN) == PLAN_SHA256)
    plan = source.legacy.read(PLAN)
    require(plan["policies"] == list(POLICIES) and plan["primary_controls"] == list(CONTROLS))
    original = source.build()
    require([s["day"] for s in original["sessions"]] == plan["sessions"])
    anchors = source.legacy.checked_files(source.parent.PUBLICATION)
    sessions = []
    ledgers = {}
    for prior in original["sessions"]:
        day = prior["day"]
        folder = source.parent.PUBLICATION
        data, meta_path = folder / (day + ".csv"), folder / (day + ".json")
        meta = source.legacy.read(meta_path)
        require(
            core.sha(data) == prior["source_sha256"]["data"]
            and core.sha(meta_path) == prior["source_sha256"]["metadata"]
        )
        protocol = core.prepare(
            "Does the candidate improve a forecast?",
            core.FAMILIES[0],
            "csv",
            dict(metric="mae", horizon_ms=meta["horizon_ms"]),
            data,
            meta_path,
            None,
        )
        core.validate_protocol(protocol)
        rows = core.ledger(protocol)
        result = replay(rows, meta["horizon_ms"])
        require(
            result["eligible_opportunities"] == prior["eligible_opportunities"]
            and result["total_opportunities"] == prior["total_opportunities"]
        )
        for policy, cell, field in [
            ("zero", "zero_to_candidate", "reference_mae_bps"),
            ("candidate", "zero_to_candidate", "alternative_mae_bps"),
            ("baseline", "zero_to_baseline", "alternative_mae_bps"),
        ]:
            require(
                math.isclose(
                    result["metrics"][policy]["mae_bps"],
                    prior["comparisons"][cell][field],
                    rel_tol=1e-12,
                    abs_tol=1e-12,
                )
            )
        core.validate_protocol(protocol)
        trace = result.pop("trace")
        filename = day + "-trace.csv"
        ledgers[filename] = ledger_text(trace)
        sessions.append(
            dict(
                day=day,
                original_conclusion=prior["original_conclusion"],
                source_sha256=prior["source_sha256"],
                archive_sha256=prior["archive_sha256"],
                trace_file=filename,
                trace_sha256=hashlib.sha256(ledgers[filename].encode()).hexdigest(),
                **result,
            )
        )
    require(
        anchors == source.legacy.checked_files(source.parent.PUBLICATION)
        and core.sha(PLAN) == PLAN_SHA256
    )
    result = dict(
        schema_version=1,
        status="RETROSPECTIVE_NOMINAL_MATURITY_REPLAY",
        plan=plan,
        sessions=sessions,
        methods=methods(),
        source_publication_sha256=core.sha(source.parent.PUBLICATION / "checksums.json"),
        observed_control_screen_passed_on_all_dates=all(
            s["observed_control_screen_passed"] for s in sessions
        ),
        observed_control_pass_dates=[
            s["day"] for s in sessions if s["observed_control_screen_passed"]
        ],
        observed_control_fail_dates=[
            s["day"] for s in sessions if not s["observed_control_screen_passed"]
        ],
        original_campaign_verdict="OBSERVED_BENCHMARK_FAILURE",
        decision="DO_NOT_DEPLOY",
        base_models_refitted=False,
        online_calibration_estimated=True,
        calibration_uses_matured_evaluation_stream=True,
        fixed_holdout=False,
        production_online_learning_enabled=False,
        label_delivery_authenticated=False,
        current_eligibility_is_retrospective=True,
        hyperparameter_search=False,
        model_selected=False,
        independent_replications=None,
        new_observations=0,
        statistical_inference_performed=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        limitations=LIMITS,
    )
    return result, ledgers


def build():
    return calculate()[0]


def render(result):
    text = "# Can matured past errors improve the next forecast?\n\n"
    text += "**Retrospective nominal-maturity replay. Decision: DO_NOT_DEPLOY.** Original benchmark failures remain closed; these are new experimental adaptive policies on the same inspected data.\n\n"
    text += (
        "All-control screen: "
        + str(len(result["observed_control_pass_dates"]))
        + "/"
        + str(len(result["sessions"]))
        + " dates pass the descriptive point comparison. Failed dates: "
        + ", ".join(result["observed_control_fail_dates"])
        + ". No policy is promoted.\n\n"
    )
    text += "The correction is the expanding median of previously admitted (target - original forecast) residuals. A label enters only when its original decision + horizon + 1ms is no later than the current decision. State resets each date. Startup predictions stay in the scored denominator. Actual label delivery and executable eligibility are not authenticated.\n\n"
    text += (
        "| Retained date | Policy | Points | MAE bps | Mean error bps |\n|---|---|---:|---:|---:|\n"
    )
    for session in result["sessions"]:
        for policy in POLICIES:
            m = session["metrics"][policy]
            text += f"| {session['day']} | {policy.replace('_', ' ')} | {m['points']} | {m['mae_bps']:.6f} | {m['mean_error_bps']:+.6f} |\n"
    text += "\n## Candidate residual correction versus all fixed controls\n\n| Date | Control | MAE reduction bps (positive helps corrected candidate) |\n|---|---|---:|\n"
    for session in result["sessions"]:
        for control, c in session["primary_comparisons"].items():
            text += f"| {session['day']} | {control.replace('_', ' ')} | {c['mae_reduction_bps']:+.6f} |\n"
    for session in result["sessions"]:
        text += f"\n{session['day']}: {session['startup_opportunities']} startup points retained; {session['adaptive_opportunities']} adaptive points; {session['matured_labels_at_last_decision']} labels admitted by the last decision.\n\n"
    text += (
        "\nAll-date descriptive control screen passed: "
        + str(result["observed_control_screen_passed_on_all_dates"])
        + ". This is an exact point comparison, not an inferential admission or model promotion.\n\n"
    )
    text += "## Reproduction and limits\n\nEach dated trace retains the full original calendar, nominal label availability, admitted-label count, corrections, all six predictions and target as exact rational strings. These audit CSVs are not fixed-holdout forecast-intake ledgers. Recompute them from the original released ledgers; no report-only metric input is accepted.\n\n"
    text += "\n".join("- " + v for v in LIMITS) + "\n"
    html = brief.html_document(text).replace(
        "<title>Research decision brief</title>", "<title>Matured-label calibration replay</title>"
    )
    return text, html


def write(out):
    out = Path(out)
    resolved = out.resolve()
    if resolved.is_relative_to(core.ROOT):
        parts = resolved.relative_to(core.ROOT).parts
        require(
            (len(parts) > 2 and parts[:2] == ("data", "raw"))
            or (len(parts) == 2 and parts[0] == "reports")
        )
    result, ledgers = calculate()
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "result.json", result)
    md, html = render(result)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(html)
    for name, text in ledgers.items():
        (out / name).write_text(text)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def verify(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    result, ledgers = calculate()
    content = {"result.json", "README.md", "report.html", *ledgers}
    require({p.name for p in out.iterdir()} == content | {"checksums.json"})
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(
        source.legacy.read(out / "checksums.json")
        == {name: core.sha(out / name) for name in content}
    )
    require(result == source.legacy.read(out / "result.json"))
    md, html = render(result)
    require((out / "README.md").read_text() == md and (out / "report.html").read_text() == html)
    require(all((out / name).read_text() == text for name, text in ledgers.items()))
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["export", "verify"])
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    result = write(args.out) if args.mode == "export" else verify(args.out)
    print(result["status"])


if __name__ == "__main__":
    main()

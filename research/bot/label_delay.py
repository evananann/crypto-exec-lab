"""Fixed label-delivery stress scenarios for retained adaptive forecasts; no selection."""

import argparse
import hashlib
from pathlib import Path

from research.bot import core, matured_calibration as calibration, brief

PUBLICATION = core.ROOT / "reports/label_delivery_stress_20261208"
DELAYS_MS = (1, 50, 250, 1000, 5000, 30000)
DAYS = ("2026-12-02", "2026-12-03", "2026-12-04")
LIMITS = [
    "Retrospective stress test on the same inspected December 2–4 observations. No new observations, untouched holdout or independent replication.",
    "The six fixed delays are illustrative stress assumptions, not measured latency percentiles or a fitted delay distribution. All scenarios are retained; none is selected or promoted.",
    "Label availability equals original decision time + original target horizon + the scenario delay. Delays change when feedback enters calibration, never the target return horizon, forecasts, scoring calendar or zero benchmark.",
    "Fixed per-label delay does not represent variable, missing, out-of-order or stress-correlated delivery. Independent UTC accuracy and actual label delivery remain unauthenticated.",
    "Residual medians and the target-median control receive identical admitted labels. Startup points remain scored; state resets each session. More available labels need not improve forecast error.",
    "Eligibility remains retrospective and depends on future target availability. This replay does not establish executable online eligibility or authenticated pre-decision predictions.",
    "Exact rational point comparisons are not confidence intervals, population evidence, trading profit or a guarantee about untested delays. Adaptive estimation and overlapping targets remain.",
    "Original source publications and closed campaign verdicts are unchanged. Host qualification and target-matched execution evidence remain open; no live learning or account actions are enabled.",
]


def require(ok):
    if not ok:
        raise ValueError("Label-delivery stress did not verify.")


def replay(rows, target_horizon_ms, label_delay_ms):
    require(type(target_horizon_ms) is int and 1 <= target_horizon_ms <= 86400000)
    require(type(label_delay_ms) is int and label_delay_ms in DELAYS_MS)
    # The unchanged engine uses its horizon argument ONLY for admission timestamps;
    # it reads targets directly from rows. Adapt that admission offset explicitly,
    # rather than recomputing or relabeling the original target returns.
    admission_offset = target_horizon_ms + label_delay_ms - 1
    require(admission_offset <= 86400000)
    result = calibration.replay(rows, admission_offset)
    result.update(target_horizon_ms=target_horizon_ms, label_delay_ms=label_delay_ms)
    for row, record in zip(rows, result["trace"]):
        stamp = core.integer(row["decision_time_ms"])
        require(record["current_label_available_ms"] == stamp + target_horizon_ms + label_delay_ms)
        if record["latest_admitted_label_available_ms"] != "":
            require(record["latest_admitted_label_available_ms"] <= stamp)
    return result


def methods():
    paths = [Path(__file__), Path(calibration.__file__), Path(core.__file__), Path(brief.__file__)]
    return {str(p.relative_to(core.ROOT)): core.sha(p) for p in paths}


def calculate():
    original = calibration.verify(calibration.PUBLICATION)
    require(tuple(s["day"] for s in original["sessions"]) == DAYS)
    anchors = calibration.source.legacy.checked_files(calibration.source.parent.PUBLICATION)
    original_hash = core.sha(calibration.PUBLICATION / "checksums.json")
    before = methods()
    cells, ledgers = [], {}
    for session in original["sessions"]:
        day = session["day"]
        root = calibration.source.parent.PUBLICATION
        metadata = calibration.source.legacy.read(root / (day + ".json"))
        protocol = core.prepare(
            "Does the candidate improve a forecast?",
            core.FAMILIES[0],
            "csv",
            dict(metric="mae", horizon_ms=metadata["horizon_ms"]),
            root / (day + ".csv"),
            root / (day + ".json"),
            None,
        )
        core.validate_protocol(protocol)
        rows = core.ledger(protocol)
        previous_trace = None
        for delay in DELAYS_MS:
            r = replay(rows, metadata["horizon_ms"], delay)
            trace = r.pop("trace")
            require(r["eligible_opportunities"] == session["eligible_opportunities"])
            require(r["total_opportunities"] == session["total_opportunities"])
            require(
                r["startup_opportunities"] + r["adaptive_opportunities"]
                == r["eligible_opportunities"]
            )
            for name in ("zero", "baseline", "candidate"):
                require(r["metrics"][name] == session["metrics"][name])
            if delay == 1:
                for key in (
                    "metrics",
                    "primary_comparisons",
                    "startup_opportunities",
                    "adaptive_opportunities",
                ):
                    require(r[key] == session[key])
            if previous_trace is not None:
                require(
                    all(
                        a["matured_prior_labels"] >= b["matured_prior_labels"]
                        for a, b in zip(previous_trace, trace)
                    )
                )
            previous_trace = trace
            filename = f"{day}-delay-{delay}ms.csv"
            ledgers[filename] = calibration.ledger_text(trace)
            cells.append(
                dict(
                    day=day,
                    trace_file=filename,
                    trace_sha256=hashlib.sha256(ledgers[filename].encode()).hexdigest(),
                    **r,
                )
            )
        core.validate_protocol(protocol)
    require(before == methods())
    require(original_hash == core.sha(calibration.PUBLICATION / "checksums.json"))
    require(
        anchors == calibration.source.legacy.checked_files(calibration.source.parent.PUBLICATION)
    )
    return dict(
        schema_version=1,
        status="RETROSPECTIVE_LABEL_DELIVERY_STRESS",
        question="How sensitive are retained adaptive forecasts to delayed label feedback?",
        delays_ms=list(DELAYS_MS),
        sessions=list(DAYS),
        policies=list(calibration.POLICIES),
        primary_controls=list(calibration.CONTROLS),
        cells=cells,
        passed_scenario_dates=sum(c["observed_control_screen_passed"] for c in cells),
        total_scenario_dates=len(cells),
        methods=before,
        original_calibration_checksums_sha256=original_hash,
        original_calibration_methods=original["methods"],
        source_publication_checksums=anchors,
        decision="DO_NOT_DEPLOY",
        original_campaign_verdict="OBSERVED_BENCHMARK_FAILURE",
        model_selected=False,
        base_models_refitted=False,
        fixed_holdout=False,
        calibration_estimated=True,
        label_delivery_authenticated=False,
        statistical_inference_performed=False,
        deployment_authorized=False,
        formal_conclusion_authorized=False,
        new_observations=0,
        account_actions=0,
        limitations=LIMITS,
    ), ledgers


def render(result):
    text = "# Does delayed feedback change the adaptive forecast result?\n\n"
    text += f"**Retrospective stress test; DO NOT DEPLOY.** {result['passed_scenario_dates']}/{result['total_scenario_dates']} scenario-date cells pass the descriptive screen against all three controls. No scenario is selected.\n\n"
    text += "The target horizon stays fixed at its original value. Only feedback admission changes: decision + target horizon + scenario delay. All six policies and all eligible startup points remain. These are illustrative assumptions, not measured delivery percentiles.\n\n"
    text += "| Date | Label delay ms | Startup / all points | Corrected candidate MAE bps | Zero MAE | Corrected local MAE | Past-target median MAE | All controls beaten? |\n|---|---:|---:|---:|---:|---:|---:|---|\n"
    for cell in result["cells"]:
        m = cell["metrics"]
        text += f"| {cell['day']} | {cell['label_delay_ms']} | {cell['startup_opportunities']} / {cell['eligible_opportunities']} | {m['candidate_residual_median']['mae_bps']:.6f} | {m['zero']['mae_bps']:.6f} | {m['baseline_residual_median']['mae_bps']:.6f} | {m['matured_target_median']['mae_bps']:.6f} | {cell['observed_control_screen_passed']} |\n"
    text += "\nAll 108 policy/scenario/date MAEs and exact per-decision traces are in the exported files. Equal outcomes across short delays can reflect the one-second decision grid; they do not prove those delays are operationally equivalent.\n\n"
    text += "## Decision and next evidence\n\nKeep the original campaign closed. This stress test changes no advancement or deployment gate. A future evaluation needs actual label availability receipts and a prospectively declared policy, followed by target-matched untouched observations. Do not choose a favorable delay from this report.\n\n"
    text += "## Limits\n\n" + "\n".join("- " + v for v in LIMITS) + "\n"
    html = brief.html_document(text).replace(
        "<title>Research decision brief</title>", "<title>Label delivery stress</title>"
    )
    return text, html


def write(out):
    out = Path(out)
    if out.resolve().is_relative_to(core.ROOT):
        parts = out.resolve().relative_to(core.ROOT).parts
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
    expected = {"result.json", "README.md", "report.html", *ledgers}
    require({p.name for p in out.iterdir()} == expected | {"checksums.json"})
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {n: core.sha(out / n) for n in expected}
    )
    require(core.strict_json((out / "result.json").read_bytes()) == result)
    md, html = render(result)
    require((out / "README.md").read_text() == md and (out / "report.html").read_text() == html)
    require(all((out / n).read_text() == body for n, body in ledgers.items()))
    return result


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["export", "verify"])
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args(argv)
    r = write(args.out) if args.mode == "export" else verify(args.out)
    print(
        f"{r['status']}: {r['total_scenario_dates']} retained scenario-dates; {r['passed_scenario_dates']} pass the descriptive screen; no advancement."
    )


if __name__ == "__main__":
    main()

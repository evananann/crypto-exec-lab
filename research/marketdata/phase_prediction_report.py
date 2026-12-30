"""Bound, offline-reproducible fresh receipt-phase prediction results."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import zlib

from research.marketdata import phase_prediction as p, phase_prediction_audit as audit
from research.marketdata import phase_concentration_report as artifacts

PUBLICATION = p.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "phase-prediction-bindings.json"
BINDINGS_SHA256 = "dce4a2d842d3cd1e7c3f4147b8dff8c7bbdbde581b4c1c2e7c263e84fce7912b"
MARKER = "VERIFIED_PHASE_PREDICTION: 18 planned fresh sessions; 21600 buckets / 43200 decision slots; all 10800 post slots per arm; fixed receipt-only prefix forecast; unchanged timing gates; no promotion."
check, strict_equal = p.check, p.strict_equal
encoded = artifacts.encoded
FILES = {
    "source",
    "result.json",
    "README.md",
    "sessions.jsonl",
    "forecasts.jsonl",
    "plot-data.json",
    "slot-audit.jsonl.gz",
    "figures",
    "checksums.json",
}


def decision(result):
    status = result["predictive_screen"]["status"]
    if status == "DESCRIPTIVE_SUPPORT":
        finding = (
            "The frozen receipt-alignment proxy beats zero-gain MAE overall and in all three "
            "batches with positive rank agreement on these fresh sessions. This is descriptive "
            "support for the mechanism under the declared model assumptions."
        )
    elif status.startswith("INCONCLUSIVE"):
        finding = (
            "The fresh-session test is inconclusive under the frozen completeness/variation "
            "gate. Do not claim validated prediction or replace unavailable forecasts with zero."
        )
    else:
        finding = (
            "The frozen receipt-alignment proxy fails its fresh-session predictive screen. "
            "The earlier retrospective explanation is not a validated predictor of incremental READY."
        )
    return finding + (
        " Retain the frozen control and keep recalibration experimental. The previous "
        "three-batch replication remains failed; no production or financial conclusion follows."
    )


def plot_data(result):
    return dict(
        plan_sha256=sha256(p.trial.native.encoded(p.PLAN)).hexdigest(),
        full_post_slots_per_policy=10800,
        sessions=[
            dict(
                session=s["session"],
                batch=s["batch"],
                prediction=s["forecast"].get("predicted_full_post_ready_difference"),
                actual_ready=s["post_ready_difference"],
                actual_receipt_opportunity=s["post_receipt_opportunity_difference"],
            )
            for s in result["sessions"]
        ],
    )


def render(data):
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    import io

    digest = sha256(encoded(data)).hexdigest()
    with plt.rc_context(
        {
            "svg.hashsalt": "phase-prediction-v1",
            "svg.fonttype": "none",
            "font.family": "DejaVu Sans",
            "font.size": 9,
        }
    ):
        fig, axes = plt.subplots(1, 2, figsize=(10, 4.4))
        values = [s for s in data["sessions"] if s["prediction"] is not None]
        for ax, field, title in zip(
            axes,
            ("actual_ready", "actual_receipt_opportunity"),
            ("Executable READY (primary)", "Receipt-fresh at schedule (secondary)"),
        ):
            for b, marker in enumerate(("o", "s", "^")):
                rows = [s for s in values if s["batch"] == b and s[field] is not None]
                ax.scatter(
                    [s["prediction"] for s in rows],
                    [s[field] for s in rows],
                    label=f"Batch {b} (n={len(rows)})",
                    marker=marker,
                    s=38,
                    alpha=0.75,
                )
                for s in rows:
                    if s["prediction"] == 0:
                        continue  # Their overlapping coordinates remain visible; IDs are tabulated.
                    ax.annotate(
                        str(s["session"]),
                        (s["prediction"], s[field]),
                        xytext=(4, 3),
                        textcoords="offset points",
                        fontsize=7,
                    )
            bounds = [v for s in values for v in (s["prediction"], s[field]) if v is not None]
            low, high = min([0, *bounds]) - 8, max([0, *bounds]) + 8
            ax.plot(
                [low, high],
                [low, high],
                color=".5",
                linestyle="--",
                linewidth=0.8,
                label="Perfect count prediction",
            )
            ax.axhline(0, color=".8", linewidth=0.7)
            ax.axvline(0, color=".8", linewidth=0.7)
            ax.set(
                xlim=(low, high),
                ylim=(low, high),
                xlabel="Prefix forecast: incremental slots",
                ylabel="Observed full-post difference",
                title=title,
            )
            ax.grid(alpha=0.15)
        axes[0].legend(fontsize=7, loc="best")
        fig.suptitle(
            "Fresh-session receipt alignment: observed pairs; missing forecasts not imputed"
        )
        fig.text(
            0.5,
            0.01,
            f"Available forecasts: {len(values)}/18; all 18 planned sessions and missing slots remain in the report.",
            ha="center",
            fontsize=8,
        )
        fig.tight_layout(rect=(0, 0.045, 1, 1))
        output = io.BytesIO()
        fig.savefig(
            output,
            format="svg",
            metadata=dict(
                Date=None, Creator="crypto-exec-lab", Description="plot_data_sha256=" + digest
            ),
        )
        plt.close(fig)
    return b"\n".join(line.rstrip() for line in output.getvalue().splitlines()) + b"\n"


def bindings():
    body = BINDINGS.read_bytes()
    check(sha256(body).hexdigest() == BINDINGS_SHA256)
    return p.trial.l2.decode(body)


def outputs(out):
    bound = bindings()
    check(p.replication.fingerprint(out / "source") == bound["files_sha256"])
    receipt = bound["capture_cli"]
    check(receipt["module"] == "research.marketdata.phase_prediction" and receipt["exit_code"] == 0)
    check(
        receipt["pre_capture_commit"] == "febab83"
        and receipt["outcomes_inspected_during_capture"] is False
    )
    result = audit.inspect(out / "source")
    root = Path(__file__).resolve().parents[2]
    result.update(
        source_bindings_sha256=BINDINGS_SHA256,
        numerical_aggregation="math.fsum of unchanged original forecast weights; no formula or gate change",
        capture_cli=receipt,
        plan_sha256=sha256(p.trial.native.encoded(p.PLAN)).hexdigest(),
        publication_methods={
            str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest()
            for path in (Path(__file__), Path(audit.__file__), BINDINGS)
        },
    )
    rows = result.pop("slot_rows")
    result["decision"] = decision(result)
    data = plot_data(result)
    text = [
        "# Does receipt-phase alignment predict fresh recalibration gains?",
        "",
        "**A fixed formula evaluated over 18 planned fresh sessions. Every original bucket, gap and missing slot retained.**",
        "",
        result["decision"],
        "",
        "## Capture disposition and blocked primary evaluation",
        "",
        f"**{result['completed_sessions']}/18 sessions completed; {result['forecast_available_sessions']}/18 forecasts are available.** Unobserved decision slots per arm: **{result['unobserved_decision_slots_per_policy']}**; unobserved post slots per arm: **{result['unobserved_post_slots_per_policy']}**. No missing forecast is replaced with zero and no available-case MAE is substituted for the primary screen.",
        "",
        "The source notice below is retained exactly as captured. The original decoder and workers were not changed to admit it or reconnect again. Later handshake failures retain their exception classes; the tape does not record their HTTP status/reason, so no more specific cause is asserted.",
        "",
        "| Session | Outcome | Parent failure | Captured source notice |",
        "|---|---|---|---|",
        *[
            f"| {row['session']} | {row['outcome']} | {row['failure_class']} | {json.dumps(row['source_notice'], sort_keys=True)} |"
            for row in result["operational_failures"]
        ],
        "",
        f"Original replication wrapper status: **{result['legacy_wrapper_status']}**. Its unchanged batch-envelope guard rejects a configured early termination whose planned deadline lies after batch completion. This failed original verification is not represented as a pass.",
        "",
        "Failure-aware diagnostic accounting was added **after capture**. It invokes the exact original leaf replay for every batch, validates actual recorded receipt/worker/clock timestamps inside the real capture envelopes, and preserves the full future NOT_OBSERVED suffix. For complete sessions it still requires the entire planned interval inside the capture envelope. A partial session's future scheduled deadline is not mislabeled an observed timestamp. This supports an auditable failure publication only; it does not rescue the blocked experiment or change any freshness/deadline/calibration gate.",
        "",
        "## What was frozen before capture",
        "",
        "The predictor and protocol were committed before capture (`febab83`); runtime method hashes "
        "and the explicit parent plan were saved before the first session. All three batches were "
        "collected once without mid-collection outcome inspection, retries, tuning or extension. "
        "The original capture and both workers remain byte-identical; partial failure accounting is explicitly identified above as post-capture diagnostic work. Old nested plans retain their "
        "disclosed inherited prose; this new parent plan specifies the actual prediction test.",
        "",
        "For each session, use only the original proposal’s two-second new-connection calibration "
        "prefix (last 16/minimum 8 admitted receipts). At each arm’s poll phase, score receipt ages "
        "strictly greater than zero and at most 20 ms. Multiply the difference in mean hits by "
        "the capped mean calibration update rate per 50 ms bucket. Before nominal activation the "
        "forecast is zero; afterwards it is this fixed difference per original bucket. Sum over "
        "**all 600 post slots**, including the outage/calibration/lead region. The comparator "
        "forecasts zero incremental READY throughout. No coefficient is fitted. Publication totals use stable `math.fsum` over the original weights across Python versions.",
        "",
        "**Forecasts are reconstructed offline from the causal prefix. They were not written by a "
        "live prediction process.** No later receipt, observed feature completion, READY outcome, "
        "actual activation success or other fresh-session outcome enters the formula. Native "
        "admission and the proposal are independently replayed first. This is local pre-capture "
        "protocol evidence, not independently timestamped preregistration.",
        "",
        "The score deliberately treats receipt opportunities as an optimistic proxy for READY. "
        "It assumes representative cadence and stable receipt phase; processing, queuing, start "
        "drift, depth and actual deadline feasibility are unmodeled. The rate is capped at one "
        "update per bucket during bursts. Receipt time never substitutes for actual completion "
        "in the measured outcome.",
        "",
        "## Frozen scoring and fresh results",
        "",
        "Support requires complete/equivalent data and forecasts in all 18 sessions, variation in "
        "both forecast and outcome ranks, positive average-tie Spearman correlation, and lower "
        "READY mean absolute error (MAE) than zero both pooled and separately in every fixed "
        "batch. Unavailable or invariant ranks are inconclusive. This is a descriptive engineering "
        "screen with no significance claim, fitted slope or policy-selection authority.",
        "",
        f"Predictive screen: **{result['predictive_screen']['status']}**.",
        "",
        "| Scope | Forecast MAE (READY slots) | Zero-gain MAE | MAE improvement | Rank correlation | Sign agreement (ties included) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    scores = result["predictive_screen"]

    def fmt(value):
        return "unavailable" if value is None else f"{value:.6f}"

    if scores["ready"] is None:
        text.append(
            "| All 18: blocked by incomplete data | unavailable | unavailable | unavailable | unavailable | unavailable |"
        )
    if scores["ready"] is not None:
        for label, m in [
            ("All 18", scores["ready"]),
            *[(f"Batch {b['batch']}", b["ready"]) for b in scores["batches"]],
        ]:
            text.append(
                f"| {label} | {fmt(m['prediction_mae'])} | {fmt(m['zero_baseline_mae'])} | {fmt(m['mae_improvement_over_zero'])} | {fmt(m['spearman_average_ties'])} | {m['exact_sign_agreements_including_ties']}/{m['sessions']} |"
            )
        m = scores["ready"]
        text.extend(
            [
                "",
                f"Forecast total: **{fmt(m['predicted_total'])}**; observed READY difference: **{m['actual_total']:+d}**. Signed mean prediction error: **{fmt(m['mean_signed_error'])}** slots/session. Positive / negative / zero forecasts: **{m['positive_prediction_sessions']} / {m['negative_prediction_sessions']} / {m['zero_prediction_sessions']}**.",
            ]
        )
        m = scores["receipt_opportunity"]
        text.extend(
            [
                "",
                f"Secondary scheduled receipt-opportunity target: forecast MAE **{fmt(m['prediction_mae'])}**, zero MAE **{fmt(m['zero_baseline_mae'])}**, rank **{fmt(m['spearman_average_ties'])}**, actual total **{m['actual_total']:+d}**. This is an outcome check, never a prediction input or substitute for READY.",
            ]
        )
    text.extend(
        [
            "",
            "## Every session, without removing large gains",
            "",
            "| Session | Batch | Outcome / forecast | Forecast READY difference | Observed READY difference | Receipt-opportunity difference | Forecast error |",
            "|---|---:|---|---:|---:|---:|---:|",
        ]
    )
    for s in result["sessions"]:
        forecast = s["forecast"].get("predicted_full_post_ready_difference")
        error = None if forecast is None else forecast - s["post_ready_difference"]
        text.append(
            f"| {s['session']} | {s['batch']} | {s['outcome']} / {s['forecast']['status']} | {fmt(forecast)} | {s['post_ready_difference']:+d} | {s['post_receipt_opportunity_difference']} | {fmt(error)} |"
        )
    post = result["half_counts"]["post"]
    text.extend(
        [
            "",
            "An incomplete session's observed READY difference does not estimate its unobserved decisions. "
            "NOT_OBSERVED remains a separate status in the full budget. No available-case pooled score "
            "is substituted for the blocked all-session predictive screen.",
            "",
            "## Original execution gates and complete budgets",
            "",
            "| Full post status / 10,800 per arm | Frozen | Recalibrated |",
            "|---|---:|---:|",
        ]
    )
    for status in sorted(set(post["frozen"]) | set(post["recalibrated"])):
        text.append(
            f"| {status} | {post['frozen'].get(status, 0)} | {post['recalibrated'].get(status, 0)} |"
        )
    text.extend(
        [
            "",
            f"All **{result['declared_buckets']:,} buckets / {result['observer_decisions']:,} declared decision slots** remain, including all **10,800 post slots per arm**. Full per-bucket predictions, both statuses, scheduled timestamps and native receipt opportunities are preserved in `slot-audit.jsonl.gz`. Missing predictions stay unavailable and block the screen. Pre-period, outage, snapshot, calibration, lead, transition, stale, missed, fallback and unobserved slots cannot be removed.",
            "",
            "Limits stay **50 ms original buckets, 5 ms actual start/finish deadline, 20 ms receipt "
            "age and 30 s metadata expiry**. One phase transition can have spacing strictly between "
            "0 and 100 ms; other scheduled spacings stay 50 ms. The unchanged offline worker replay "
            "validates all causal controls, future-only activation, snapshots, book/features and "
            "actual decision timestamps. Both arms validate the proposal, so this does not estimate "
            "the cost of introducing calibration into a baseline that does no calibration work.",
            "",
            f"Completed sessions / reconnects / timely activations: **{result['completed_sessions']} / {result['completed_reconnects']} / {result['timely_candidate_activations']}**. Common computed frames / exact feature matches / noncommon: **{result['matched_computed_frames']} / {result['exact_feature_matches']} / {result['noncommon_computed_frames']}**. Metadata renewals: **{result['metadata_used']}**; clock rows: **{result['clock_samples']}**, periodic **{result['periodic_clock_samples']}**, NTP available **{result['ntp_available_samples']}**.",
            "",
            f"Fresh READY consistency screen: **{result['fresh_ready_replication_screen']}** ({result['ready_screen_passing_batches']}/3 batches). Pooled deadline non-worsening: **{result['pooled_deadline_non_worsening']}**; all-batch deadline screen: **{result['consistent_deadline_non_worsening']}**. These are separate from prediction performance. READY gains never offset deadline misses. The earlier failed replication remains failed and is not pooled into this test.",
            "",
            "## Limits and research decision",
            "",
            result["decision"],
            "",
            "Consecutive same-host sessions are not independent market regimes, multi-day validation "
            "or proof of transfer. Software receipt clocks do not locate transport or pre-callback "
            "delays. There is no hardware/NTP host qualification, financial holdout, economic P&L "
            "result, production deployment, account access or order submission. Fresh data are "
            "development-only engineering observations. The original diagnosis remains retrospective.",
            "",
            "![Available forecast pairs; all missing sessions retained in the table](figures/prediction-vs-observed.svg)",
            "",
            "```bash",
            "uv run --frozen python -m research.marketdata.phase_prediction_report verify --out reports/phase_prediction_v1",
            "uv run --frozen python -m unittest discover -s tests -p 'test_phase_prediction*.py' -q",
            "```",
            "",
            "Checksums and code-owned bindings protect every source and publication artifact. Numeric "
            "outputs and uncompressed slot content are recomputed offline. SVG/gzip bytes are pinned "
            "rather than requiring identical Matplotlib/zlib output across platforms. The SVG embeds "
            "the recomputed plot-data digest.",
            "",
        ]
    )
    forecasts = [
        dict(session=s["session"], batch=s["batch"], **s["forecast"]) for s in result["sessions"]
    ]
    return {
        "result.json": encoded(result),
        "README.md": "\n".join(text).encode(),
        "sessions.jsonl": artifacts.jsonl(result["sessions"]),
        "forecasts.jsonl": artifacts.jsonl(forecasts),
        "plot-data.json": encoded(data),
    }, rows


def write(out):
    out = Path(out)
    check(out.is_dir() and {x.name for x in out.iterdir()} == {"source"})
    expected, rows = outputs(out)
    for name, body in expected.items():
        with (out / name).open("xb") as stream:
            stream.write(body)
    (out / "figures").mkdir()
    (out / "figures/prediction-vs-observed.svg").write_bytes(
        render(json.loads(expected["plot-data.json"]))
    )
    (out / "slot-audit.jsonl.gz").write_bytes(artifacts.compressed(artifacts.jsonl(rows)))
    checks = {
        str(path.relative_to(out)): sha256(path.read_bytes()).hexdigest()
        for path in sorted(out.rglob("*"))
        if path.is_file()
    }
    (out / "checksums.json").write_bytes(encoded(checks))


def verify(out):
    out = Path(out)
    check(out.is_dir() and not out.is_symlink() and {x.name for x in out.iterdir()} == FILES)
    paths = list(out.rglob("*"))
    check(len(paths) <= 660 and all(not x.is_symlink() for x in paths))
    check(sum(x.stat().st_size for x in paths if x.is_file()) <= 900000000)
    checks = {
        str(path.relative_to(out)): sha256(path.read_bytes()).hexdigest()
        for path in paths
        if path.is_file() and path != out / "checksums.json"
    }
    strict_equal(json.loads((out / "checksums.json").read_bytes()), checks)
    expected, rows = outputs(out)
    check(all((out / name).read_bytes() == body for name, body in expected.items()))
    strict_equal(artifacts.read_compressed(out / "slot-audit.jsonl.gz", 21600), rows)
    bound = bindings()
    check({x.name for x in (out / "figures").iterdir()} == {"prediction-vs-observed.svg"})
    for name in ("slot-audit.jsonl.gz", "figures/prediction-vs-observed.svg"):
        check(checks[name] == bound["artifacts_sha256"][name])
    digest = sha256(expected["plot-data.json"]).hexdigest()
    check(
        ("plot_data_sha256=" + digest).encode()
        in (out / "figures/prediction-vs-observed.svg").read_bytes()
    )
    return json.loads(expected["result.json"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["write", "verify"])
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.mode == "write":
            write(args.out)
        else:
            verify(args.out)
        print(MARKER)
        return 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        ArithmeticError,
        StopIteration,
        EOFError,
        zlib.error,
    ):
        print(
            "BLOCKED_PHASE_PREDICTION: prefix, source binding, original replay, full budget or fixed scoring did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

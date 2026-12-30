"""Source-bound transport recovery and frozen fresh prediction publication."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from research.marketdata import phase_transport as r, phase_transport_audit as audit
from research.marketdata import phase_concentration_report as artifacts
from research.marketdata import phase_prediction_report as previous

PUBLICATION = r.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "phase-transport-bindings.json"
BINDINGS_SHA256 = "5ec62e1272173b9bbde583cfe3ffa43b40db084f98d9f594715eb74ae0640b75"
MARKER = "VERIFIED_PHASE_TRANSPORT: all 18 declared sessions and 21600 buckets; original timing limits; missing and recovery slots retained; frozen predictor; no promotion."
encoded, jsonl = artifacts.encoded, artifacts.jsonl
check, strict_equal = r.check, r.strict_equal
GENERATED = {"result.json", "README.md", "sessions.jsonl", "forecasts.jsonl", "plot-data.json"}


def bindings():
    body = BINDINGS.read_bytes()
    check(sha256(body).hexdigest() == BINDINGS_SHA256)
    return json.loads(body)


def outputs(out):
    bound = bindings()
    check(r.prediction.replication.fingerprint(out / "source") == bound["files_sha256"])
    check(
        r.prediction.replication.fingerprint(out / "engineering-abort")
        == bound["engineering_abort_sha256"]
    )
    abort = json.loads((out / "engineering-abort/abort.json").read_bytes())
    check(abort["commit"] == "de62b38" and abort["model_outcomes_inspected"] is False)
    original = json.loads((out / "engineering-abort/source/methods.json").read_bytes())
    for name in ("phase_transport.py", "okx_transport.py"):
        check(
            sha256((out / "engineering-abort" / name).read_bytes()).hexdigest()
            == original["research/marketdata/" + name]
        )
    result = audit.inspect(out / "source")
    rows = result.pop("slot_rows")
    root = Path(__file__).resolve().parents[2]
    result.update(
        source_bindings_sha256=BINDINGS_SHA256,
        publication_methods={
            str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest()
            for path in (Path(__file__), Path(audit.__file__), BINDINGS)
        },
        frozen_capture_commit="c643faf",
        engineering_abort=abort,
        per_session_predictions_written_live=False,
        thresholds_swept=0,
    )
    result["decision"] = previous.decision(result)
    if not result["consistent_deadline_non_worsening"]:
        result["decision"] += (
            " Deadline non-worsening does not pass in every batch; pooled miss counts do not override that inconsistency."
        )
    data = previous.plot_data(result)
    data["transport_plan_sha256"] = sha256(r.native.encoded(r.PLAN)).hexdigest()
    score = result["predictive_screen"]
    handshakes = [x for s in result["sessions"] for x in s["handshakes"]]
    notices = sum(
        x["reason"] == "UPGRADE_64008" for s in result["sessions"] for x in s["lifecycle"]
    )
    retries = sum(x["attempt"] > 0 for x in handshakes)
    statuses = {
        str(code): sum(x["http_status"] == code for x in handshakes)
        for code in sorted({x["http_status"] for x in handshakes if x["http_status"] is not None})
    }
    result["transport_summary"] = dict(
        handshake_attempts=len(handshakes),
        retry_attempts=retries,
        failed_handshakes=sum(x["status"] == "FAILED" for x in handshakes),
        http_status_counts=statuses,
        upgrade_recoveries_attempted=notices,
        successful_connections=sum(x["status"] == "CONNECTED" for x in handshakes),
    )

    def fmt(x):
        return "unavailable" if x is None else f"{x:.6f}"

    text = [
        "# Transport-aware receipt-phase prediction study",
        "",
        result["decision"],
        "",
        f"**{result['completed_sessions']}/18 sessions completed.** All **21,600 buckets / 43,200 declared decision slots** and **10,800 post slots per policy** remain. Missing sessions and future gaps are never replaced or omitted.",
        "",
        "## Frozen protocol and transport changes",
        "",
        "The corrected source, transport policy and unchanged predictor were committed before this capture (`c643faf`). The root plan and runtime source hashes were written before the first session. Eighteen sessions were attempted once in three fixed batches, with no mid-collection READY inspection, gain-based tuning, replacements or outcome-driven extension. This is local pre-capture evidence, not an independently timestamped registration.",
        "",
        "A strictly shaped OKX `notice` with code `64008` is routed outside the book decoder. At worker processing it clears the cached feature and invalidates the book; it never refreshes a quote or becomes a feature. A replacement physical connection needs a new snapshot. Both workers receive the same ordered controls and rotate dispatch order. A retired physical generation cannot overwrite the new book. Late initial-era recovery cannot restore a pre-cutover generation.",
        "",
        "Each connection open has at most three attempts, 1s/2s backoff, and bounded numeric Retry-After support. Only the declared 429/5xx codes and transport timeout/connection errors retry. HTTP 401/403/404, long or unsupported Retry-After, and exhausted time budgets stop that open. No alternate host, proxy or authorization bypass is used. Logs contain only error class, HTTP status and whitelisted retry timing; response bodies, exception strings, cookies and credentials are excluded. Initial open has a 15s budget. In-window reconnects cannot start attempts past the existing source deadline.",
        "",
        "At most two unplanned recoveries are allowed per session. The planned +30s cutover stays fixed. Neither outage recovery nor handshake backoff moves a bucket, extends the session, widens the age gate or grants extra calibration. If the selected planned-generation two-second prefix is interrupted, the proposal fails/falls back without a new fit. Transport exhaustion retains the original worker calendar and marks the trial incomplete. A failed initial setup leaves the full 1,200-slot unknown budget.",
        "",
        "**Timing limits remain 50 ms original buckets, 5 ms actual start/finish deadline, 20 ms receipt age and 30 s metadata expiry.** The medoid/last-16/minimum-8 fit, 10 ms headroom and >=250 ms future activation lead are unchanged. One phase transition can have spacing in (0,100ms); other scheduled spacings are 50ms. Control-routing overhead is measured in both workers. These data do not isolate performance relative to the previous implementation.",
        "",
        "## Frozen prediction and findings",
        "",
        "Use the same receipt-only predictor as the previous trial: circular receipt-age alignment at each poll phase, multiplied by the capped calibration update rate per bucket. Forecast zero before nominal activation and the fixed difference afterwards, summed over every original post slot. The comparator forecasts zero incremental READY. No later receipt, completion, READY, realized activation success or other fresh-session outcome enters the forecast. Forecasts are reconstructed offline from the causal prefix; they were not written by a live predictor. Stable summation changes no input, weight or gate.",
        "",
        "Support requires complete/equivalent records and forecasts in all eighteen sessions, rank variation and positive rank agreement, and lower READY MAE than zero both pooled and in every fixed batch. Missing data or invariant ranks are inconclusive. Receipt-fresh opportunity is a separate secondary target; it never substitutes for measured READY. Deadline non-worsening is reported separately and cannot be traded against READY gains.",
        "",
        f"Predictive screen: **{score['status']}**.",
        "",
        "| Scope | Forecast MAE | Zero-gain MAE | MAE improvement | Rank correlation | Sign agreement including ties |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    if score["ready"] is None:
        text.append(
            "| All 18: blocked by incomplete data | unavailable | unavailable | unavailable | unavailable | unavailable |"
        )
    else:
        for label, m in [
            ("All 18", score["ready"]),
            *[(f"Batch {b['batch']}", b["ready"]) for b in score["batches"]],
        ]:
            text.append(
                f"| {label} | {fmt(m['prediction_mae'])} | {fmt(m['zero_baseline_mae'])} | {fmt(m['mae_improvement_over_zero'])} | {fmt(m['spearman_average_ties'])} | {m['exact_sign_agreements_including_ties']}/{m['sessions']} |"
            )
        sec = score["receipt_opportunity"]
        text.extend(
            [
                "",
                f"Secondary receipt-opportunity MAE: **{fmt(sec['prediction_mae'])}**, zero baseline **{fmt(sec['zero_baseline_mae'])}**, rank **{fmt(sec['spearman_average_ties'])}**. No available-case summary replaces a blocked primary evaluation.",
            ]
        )
    text.extend(
        [
            "",
            "## Every planned session",
            "",
            "| Session | Batch | Outcome | Forecast READY difference | Observed READY difference | Receipt-opportunity difference |",
            "|---|---:|---|---:|---:|---:|",
        ]
    )
    for s in result["sessions"]:
        text.append(
            f"| {s['session']} | {s['batch']} | {s['outcome']} | {fmt(s['forecast'].get('predicted_full_post_ready_difference'))} | {s['post_ready_difference']:+d} | {s['post_receipt_opportunity_difference']} |"
        )
    text.extend(
        [
            "",
            "An observed count in an incomplete session does not estimate its missing outcomes. Missing forecasts remain unavailable, with no available-case pooled score.",
            "",
            "## Complete post budget and execution checks",
            "",
            "| Status / 10,800 slots per arm | Frozen | Recalibrated |",
            "|---|---:|---:|",
        ]
    )
    post = result["half_counts"]["post"]
    for status in sorted(set(post["frozen"]) | set(post["recalibrated"])):
        text.append(
            f"| {status} | {post['frozen'].get(status, 0)} | {post['recalibrated'].get(status, 0)} |"
        )
    text.extend(
        [
            "",
            f"Observed READY difference in the declared budget: **{result['post_ready_difference']:+d}**. Pooled deadline non-worsening: **{result['pooled_deadline_non_worsening']}**; this is a descriptive count check, not a non-inferiority test or permission to ignore incomplete sessions.",
            "",
            f"Common computed frames / exact matches / noncommon: **{result['matched_computed_frames']} / {result['exact_feature_matches']} / {result['noncommon_computed_frames']}**. Source native admission, worker feature values, every candidate selection/status and causal proposal are recomputed from genuine recorded clocks. Handshake/lifecycle intervals bind generation changes. The exact transport control is observed identically in both worker journals, bounded by source lifecycle, handshake completion and dispatch clocks; a separate parent copy of the control timestamp is not claimed. All actual decision gates are replayed exactly.",
            "",
            "| Batch | Complete comparison | Frozen post misses | Candidate post misses | Non-worsening |",
            "|---|---|---:|---:|---|",
            *[
                f"| {b['batch']} | {b['complete']} | {b['post_misses']['frozen']} | {b['post_misses']['recalibrated']} | {b['non_worsening']} |"
                for b in result["deadline_batches"]
            ],
            "",
            f"Clock records: **{result['clock_samples']}**; periodic: **{result['periodic_clock_samples']}**; NTP available: **{result['ntp_available_samples']}**. These remain software diagnostics, with no qualified clock/host claim.",
            "",
            "## Transport observations",
            "",
            f"Handshake attempts: **{len(handshakes)}**; retry attempts: **{retries}**; HTTP failure-status counts: **{statuses}**; upgrade recoveries attempted: **{notices}**. Synthetic regression tests exercise upgrade invalidation, recovery, handshake retries, denial handling and all-slot replay. Live recovery is evidenced only when the recorded lifecycle actually contains that event; absence of a notice is not live validation of its recovery path.",
            "",
            "## Retained engineering abort and scope",
            "",
            "The earlier `de62b38` engineering capture was stopped after a code-review finding: planned cutover reserved the future connection ID, then DISCONNECT could retire that unestablished ID. No READY/model outcomes were inspected to make this decision. Its original raw files, plan, method hashes, original source and abort receipt remain under `engineering-abort/`, including unattempted/missing budget. It is mechanically invalid and excluded from the separately frozen corrected endpoint, without empirical performance claims. A regression test now covers that exact order.",
            "",
            "The previous incomplete prediction trial and earlier failed replication remain unchanged and are not pooled into this endpoint. Consecutive same-host development sessions are dependent; software clocks are not hardware/NTP qualification. This is an engineering prediction test, not financial alpha, a financial holdout, economic P&L or production clearance. Recalibration remains experimental regardless of the descriptive screen. No account action or order is submitted.",
            "",
            result["decision"],
            "",
            "![Available forecast pairs; missing sessions remain in the table](figures/prediction-vs-observed.svg)",
            "",
            "```bash",
            "uv run --frozen python -m research.marketdata.phase_transport_report verify --out reports/phase_transport_v1",
            "uv run --frozen python -m unittest discover -s tests -p 'test_*transport*.py' -q",
            "```",
            "",
        ]
    )
    return {
        "result.json": encoded(result),
        "README.md": "\n".join(text).encode(),
        "sessions.jsonl": jsonl(result["sessions"]),
        "forecasts.jsonl": jsonl(
            [dict(session=s["session"], **s["forecast"]) for s in result["sessions"]]
        ),
        "plot-data.json": encoded(data),
    }, rows


def write(out):
    out = Path(out)
    check({p.name for p in out.iterdir()} == {"source", "engineering-abort"})
    expected, rows = outputs(out)
    for name, body in expected.items():
        (out / name).write_bytes(body)
    (out / "figures").mkdir()
    (out / "figures/prediction-vs-observed.svg").write_bytes(
        previous.render(json.loads(expected["plot-data.json"]))
    )
    (out / "slot-audit.jsonl.gz").write_bytes(artifacts.compressed(jsonl(rows)))
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }
    (out / "checksums.json").write_bytes(encoded(checks))


def verify(out):
    out = Path(out)
    check(out.is_dir() and not out.is_symlink())
    check(
        {x.name for x in out.iterdir()}
        == GENERATED
        | {"source", "engineering-abort", "figures", "slot-audit.jsonl.gz", "checksums.json"}
    )
    paths = list(out.rglob("*"))
    check(len(paths) <= 1000 and all(not p.is_symlink() for p in paths))
    check(sum(p.stat().st_size for p in paths if p.is_file()) <= 1200000000)
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in paths
        if p.is_file() and p != out / "checksums.json"
    }
    strict_equal(load_json(out / "checksums.json"), checks)
    expected, rows = outputs(out)
    check(all((out / name).read_bytes() == body for name, body in expected.items()))
    strict_equal(artifacts.read_compressed(out / "slot-audit.jsonl.gz", 21600), rows)
    check({p.name for p in (out / "figures").iterdir()} == {"prediction-vs-observed.svg"})
    bound = bindings()
    for name in ("figures/prediction-vs-observed.svg", "slot-audit.jsonl.gz"):
        check(checks[name] == bound["artifacts_sha256"][name])
    check(
        ("plot_data_sha256=" + sha256(expected["plot-data.json"]).hexdigest()).encode()
        in (out / "figures/prediction-vs-observed.svg").read_bytes()
    )
    return json.loads(expected["result.json"])


def load_json(path):
    return json.loads(path.read_bytes())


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
    ):
        print(
            "BLOCKED_PHASE_TRANSPORT: source, handshake policy, exact worker replay or complete budget did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

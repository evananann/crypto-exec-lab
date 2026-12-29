"""Source-bound all-slot concentration diagnosis, with pinned rendered artifacts."""

import argparse
import csv
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import zlib

from research.marketdata import phase_concentration as d

PUBLICATION = d.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "phase-concentration-bindings.json"
BINDINGS_SHA256 = "5d35676917ac2bebf8d735fa322174e150f0c21ab197a215dd7541f304f0fcb3"
MARKER = "VERIFIED_PHASE_CONCENTRATION: retrospective 18-session diagnosis; 21600 buckets / 43200 decisions; all 10800 post slots per arm; exact READY and latency accounting; unchanged 50ms buckets, 5/20ms gates; no promotion."
ARTIFACTS = {
    "figures/phase-vs-coverage.svg",
    "figures/gain-accounting.svg",
    "slot-audit.jsonl.gz",
    "source-admissions.jsonl.gz",
}
OUTPUTS = {
    "plan.json",
    "result.json",
    "README.md",
    "sessions.csv",
    "stages.jsonl",
    "plot-data.json",
}


def encoded(value):
    return json.dumps(value, sort_keys=True, indent=2, allow_nan=False).encode() + b"\n"


def jsonl(rows):
    return b"".join(d.trial.native.encoded(row) + b"\n" for row in rows)


def compressed(body):
    output = io.BytesIO()
    with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0, compresslevel=6) as stream:
        stream.write(body)
    return output.getvalue()


def read_compressed(path, maximum_rows):
    expanded = 0
    rows = []
    with gzip.open(path, "rb") as stream:
        while True:
            line = stream.readline(65537)
            if not line:
                break
            expanded += len(line)
            d.check(
                len(line) <= 65536
                and line.endswith(b"\n")
                and len(rows) < maximum_rows
                and expanded <= 100000000
            )
            rows.append(d.trial.l2.decode(line))
    return rows


def plot_data(result):
    return dict(
        input_result_sha256=d.INPUT_SHA256,
        post_slots_per_policy=10800,
        components_order=list(d.COMPONENTS),
        components=result["regions"]["post"]["components"],
        ready_difference=result["regions"]["post"]["ready_difference"],
        top_two_gain_sessions=result["top_two_gain_sessions"],
        sessions=[
            dict(
                session=s["session"],
                batch=s["batch"],
                phase_shift_ms=s["phase_shift_ns"] / 1000000,
                receipt_opportunity_gain=s["regions"]["post"]["components"][
                    "scheduled_receipt_opportunity"
                ],
                ready_gain=s["regions"]["post"]["ready_difference"],
            )
            for s in result["sessions"]
        ],
    )


def render_figures(data):
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    digest = sha256(encoded(data)).hexdigest()
    metadata = dict(Date=None, Creator="crypto-exec-lab", Description="plot_data_sha256=" + digest)
    output = {}
    with plt.rc_context(
        {
            "svg.hashsalt": "phase-concentration-v1",
            "svg.fonttype": "none",
            "font.family": "DejaVu Sans",
            "font.size": 9,
        }
    ):
        fig, ax = plt.subplots(figsize=(8, 4.8))
        points = ax.scatter(
            [s["phase_shift_ms"] for s in data["sessions"]],
            [s["ready_gain"] for s in data["sessions"]],
            c=[s["receipt_opportunity_gain"] for s in data["sessions"]],
            cmap="viridis",
            s=55,
            edgecolors="black",
            linewidths=0.4,
        )
        for s in data["sessions"]:
            if s["session"] in data["top_two_gain_sessions"]:
                ax.annotate(
                    str(s["session"]),
                    (s["phase_shift_ms"], s["ready_gain"]),
                    xytext=(6, 5),
                    textcoords="offset points",
                )
        ax.axhline(0, color="gray", linewidth=0.7)
        ax.set(
            xlabel="Signed circular phase update (ms)",
            ylabel="Actual READY difference / 600 post slots",
            title="All eighteen sessions: large phase updates do not uniformly create gains",
        )
        fig.colorbar(points, ax=ax, label="Scheduled receipt-fresh opportunity difference")
        fig.text(
            0.02,
            0.02,
            "Top-two gain labels are retrospective. All gap slots remain; no threshold is fitted.",
            fontsize=8,
        )
        fig.tight_layout(rect=(0, 0.06, 1, 1))
        stream = io.BytesIO()
        fig.savefig(stream, format="svg", metadata=metadata)
        output["figures/phase-vs-coverage.svg"] = stream.getvalue()
        plt.close(fig)
        fig, ax = plt.subplots(figsize=(9.5, 4.8))
        labels = [
            "Receipt\nopportunity",
            "Completion\ngap",
            "Start-clock\ndrift",
            "Decision\nage",
            "Depth",
            "Deadline",
            "READY\ngain",
        ]
        total = 0
        for index, name in enumerate(d.COMPONENTS):
            value = data["components"][name]
            after = total + value
            ax.bar(
                index,
                abs(value),
                bottom=min(total, after),
                color="#267c73" if value >= 0 else "#a15960",
                width=0.7,
            )
            ax.text(index, max(total, after) + 6, f"{value:+d}", ha="center", fontsize=9)
            if index:
                ax.plot([index - 0.65, index - 0.35], [total, total], color="gray", linewidth=0.7)
            total = after
        d.check(total == data["ready_difference"])
        ax.bar(6, total, color="#273c54", width=0.7)
        ax.text(6, total + 6, str(total), ha="center")
        ax.axhline(0, color="gray", linewidth=0.7)
        ax.set_xticks(range(7), labels)
        ax.set(
            ylabel="Candidate minus frozen counts",
            title="Exact accounting of the full-post READY difference",
        )
        lower, upper = ax.get_ylim()
        ax.set_ylim(lower, upper + 30)
        fig.text(
            0.02,
            0.02,
            "All 10,800 post slots/arm. Ordered accounting, not independent causal effects or executable retiming.",
            fontsize=8,
        )
        fig.tight_layout(rect=(0, 0.06, 1, 1))
        stream = io.BytesIO()
        fig.savefig(stream, format="svg", metadata=metadata)
        output["figures/gain-accounting.svg"] = stream.getvalue()
        plt.close(fig)
    return output


def stage(out):
    out = Path(out)
    d.check(not out.exists())
    result = d.diagnose()
    data = plot_data(result)
    artifacts = {
        **render_figures(data),
        "slot-audit.jsonl.gz": compressed(jsonl(result["bucket_rows"])),
        "source-admissions.jsonl.gz": compressed(jsonl(result["source_admissions"])),
    }
    out.mkdir(parents=True)
    (out / "figures").mkdir()
    for name, body in artifacts.items():
        (out / name).write_bytes(body)
    return dict(
        input_result_sha256=d.INPUT_SHA256,
        input_bindings_sha256=d.upstream.BINDINGS_SHA256,
        plan_sha256=sha256(encoded(d.PLAN)).hexdigest(),
        plot_data_sha256=sha256(encoded(data)).hexdigest(),
        rendered_artifacts_sha256={
            name: sha256(body).hexdigest() for name, body in artifacts.items()
        },
    )


def bindings():
    d.check(sha256(BINDINGS.read_bytes()).hexdigest() == BINDINGS_SHA256)
    value = d.trial.l2.decode(BINDINGS.read_bytes())
    d.check(
        value["input_result_sha256"] == d.INPUT_SHA256
        and value["input_bindings_sha256"] == d.upstream.BINDINGS_SHA256
    )
    d.check(
        value["plan_sha256"] == sha256(encoded(d.PLAN)).hexdigest()
        and set(value["rendered_artifacts_sha256"]) == ARTIFACTS
    )
    return value


def expected_outputs():
    bound = bindings()
    result = d.diagnose()
    data = plot_data(result)
    d.check(sha256(encoded(data)).hexdigest() == bound["plot_data_sha256"])
    bucket_rows = result.pop("bucket_rows")
    admissions = result.pop("source_admissions")
    root = Path(__file__).resolve().parents[2]
    result.update(
        evidence_kind="retrospective_observational_all_slot_accounting",
        diagnostic_methods={
            str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), Path(d.__file__), BINDINGS)
        },
        rendered_artifacts_sha256=bound["rendered_artifacts_sha256"],
        plan_sha256=bound["plan_sha256"],
        frozen_original_result_unchanged=True,
    )
    post = result["regions"]["post"]
    by_id = {session["session"]: session for session in result["sessions"]}
    leading = [by_id[sid] for sid in result["top_two_gain_sessions"]]
    lead_source = sum(
        session["regions"]["post"]["components"]["scheduled_receipt_opportunity"]
        for session in leading
    )
    lead_ready = sum(session["regions"]["post"]["ready_difference"] for session in leading)
    combined_completion = (
        post["components"]["recorded_completion_gap"] + post["components"]["start_clock_drift"]
    )
    case_notes = []
    for session in leading:
        stages = session["regions"]["post"]["stage_counts"]
        frozen, candidate = [stages[p] for p in d.POLICIES]
        old_poll = (session["initial_receipt_medoid_ns"] + 10000000) % d.INTERVAL
        old_lead = d.displacement(old_poll, session["post_fit_receipt_medoid_ns"]) / 1000000
        latency = [
            session["packet_latencies_ns"][p]["update"]["receipt_to_feature_ns"]["p95"] / 1000000
            for p in d.POLICIES
        ]
        case_notes.extend(
            [
                f"Session {session['session']}: the circular phase update is {session['phase_shift_ns'] / 1000000:+.6f} ms. The frozen poll is {old_lead:+.6f} ms relative to the fitted new receipt-phase medoid; the recalibrated target adds the unchanged 10 ms headroom. Scheduled receipt-fresh counts are {frozen['receipt_scheduled']} → {candidate['receipt_scheduled']}; completion-qualified scheduled cache counts {frozen['cache_scheduled']} → {candidate['cache_scheduled']}; timing-eligible cache at actual start {frozen['cache_started']} → {candidate['cache_started']}; final READY {frozen['ready']} → {candidate['ready']}. Observed post-update receipt→feature p95 is {latency[0]:.6f} → {latency[1]:.6f} ms. These are stored clocks, not a faster-computation counterfactual.",
                "",
            ]
        )
    text = [
        "# Why are phase-recalibration gains concentrated?",
        "",
        "**Retrospective diagnosis of all eighteen original sessions. No new captures, tuned thresholds, omitted slots or changed policies.**",
        "",
        "## Scope and the unchanged finding",
        "",
        "The original three-batch comparison remains unchanged: 4,565 → 4,869 READY / 10,800 post-reconnect slots per arm, with 146 → 117 deadline misses. Only two of three batches pass the original consistency rule. Session 15 contributes +202 and session 16 +57 of the net +304. This diagnosis explains recorded mechanics; it is not an independent confirmation, financial holdout or license to filter those sessions into a new strategy.",
        "",
        "All 21,600 paired buckets / 43,200 decisions are reconciled to the original source-bound publication. The 50 ms bucket grid, 5 ms actual start/finish deadline, 20 ms receipt-age gate, 30 s metadata expiry, reconnect boundary and one allowed phase update remain fixed. All 10,800 post slots include outage, snapshot, calibration, activation lead, transition, stale and missed opportunities. The original failed replication decision is preserved.",
        "",
        "## Exact full-post timing account",
        "",
        "Each stage uses the policy's own recorded timestamp and the same complete bucket population. Receipt freshness is a necessary input-only condition: native admission is reconstructed at receipt using genuinely available unchanged metadata and connection retirement. It never computes feature values or substitutes receipt for actual feature-completion time. Recorded-completion screens use actual worker history; no faster worker or retimed execution is simulated.",
        "",
        "| Stage / 10,800 post slots | Frozen | Recalibrated | Difference |",
        "|---|---:|---:|---:|",
    ]
    for name in d.STAGES:
        f, c = [post["stage_counts"][p][name] for p in d.POLICIES]
        text.append(f"| {name} | {f} | {c} | {c - f:+d} |")
    text += ["", "| Ordered accounting term | Contribution to READY difference |", "|---|---:|"]
    for name in d.COMPONENTS:
        text.append(f"| {name} | {post['components'][name]:+d} |")
    text += [
        f"| **Sum** | **{sum(post['components'].values()):+d}** |",
        "",
        "The terms telescope exactly, but their ordering matters. Scheduled completion gaps and actual start-clock drift can offset: a delayed start may catch a feature completed after the nominal schedule, yet still remain inside the original 5 ms gate. Calling either large intermediate term an independent causal benefit would be misleading. The final deadline term counts otherwise-eligible READY opportunities lost to lateness; it is not the count of every MISSED_SLOT, which can also lack a fresh feature.",
        "",
        "![Ordered full-post accounting](figures/gain-accounting.svg)",
        "",
        "## All sessions: phase placement and source cadence",
        "",
        "A phase update's magnitude alone does not predict benefit. Its direction, the existing phase's position relative to actual incoming receipts, timing variability and already-available completion headroom all matter. The full table retains winners, losers and ties; the two plot labels are a retrospective rank annotation, not a selected denominator or predictive threshold.",
        "",
        "| Session | Signed phase update (ms) | Post receipt-gap p50 (ms) | Frozen / candidate receipt-fresh slots | Frozen / candidate READY | READY gain |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    csv_rows = []
    for s in result["sessions"]:
        counts = s["regions"]["post"]["stage_counts"]
        f, c = counts["frozen"], counts["recalibrated"]
        text.append(
            f"| {s['session']} | {s['phase_shift_ns'] / 1000000:.6f} | {s['post_source_cadence_ns']['p50'] / 1000000:.6f} | {f['receipt_scheduled']} / {c['receipt_scheduled']} | {f['ready']} / {c['ready']} | {c['ready'] - f['ready']:+d} |"
        )
        csv_rows.append(
            dict(
                session=s["session"],
                batch=s["batch"],
                leg=s["leg"],
                phase_shift_ns=s["phase_shift_ns"],
                post_cadence_p50_ns=s["post_source_cadence_ns"]["p50"],
                first_new_snapshot_delay_ns=s["first_new_snapshot_delay_ns"],
                frozen_receipt_fresh=f["receipt_scheduled"],
                candidate_receipt_fresh=c["receipt_scheduled"],
                frozen_ready=f["ready"],
                candidate_ready=c["ready"],
                ready_difference=c["ready"] - f["ready"],
                **s["regions"]["post"]["components"],
            )
        )
    text += [
        "",
        "![All-session phase and coverage diagnosis](figures/phase-vs-coverage.svg)",
        "",
        "Interarrival quantiles describe adjacent observed native-admitted post-reconnect book receipts, including bursts and stalls; the initial no-book interval is reported separately as planned-cutover → new-snapshot receipt. Neither conditional statistic replaces the full-slot denominator. A missing source/candidate age stays missing in its auxiliary distribution, with the missing count exposed; it is never imputed fresh.",
        "",
        "## Outage, calibration and activation remain inside the result",
        "",
        "| Region | Buckets per arm | READY difference |",
        "|---|---:|---:|",
    ]
    for scope in ("pre", "gap_calibration_lead", "post_activation", "post"):
        region = result["regions"][scope]
        text.append(f"| {scope} | {region['buckets']} | {region['ready_difference']:+d} |")
    text += [
        "",
        "Post is the sum of gap/calibration/lead and post-activation buckets. The latter is only a supplementary region; it does not replace the all-gap primary endpoint. Before activation both arms have the same scheduled phase. Residual pre-activation and pre-reconnect differences expose worker/scheduling variation even with identical schedules.",
        "",
        "## Queueing, computation and scheduling: observed, not invented",
        "",
        "Every cached candidate's age at finish is split exactly into receipt→dispatch, dispatch→worker, decode/book work, feature work, completed-cache wait and decision service. Packet latency distributions in result.json distinguish snapshots and updates and count each computed packet once. The decision distributions retain missing candidate mass. Producer delay excludes unobserved exchange→host transport; receipt is a software/library observation, not a hardware timestamp.",
        "",
        "For every decision, disjoint recorded wire, metadata, phase-validation and cutover operations intersecting scheduled→actual-start time are measured. The remaining start wait contains loop, journaling, inbox/queue and OS time; the logs do not identify pure OS scheduling or queue residence separately. These components plus decision service equal finish lateness exactly.",
        "",
        "| Post MISSED_SLOT delay exposure (ms) | Frozen | Recalibrated |",
        "|---|---:|---:|",
    ]
    for name in (
        *[k + "_ns" for k in d.OP_KINDS],
        "unattributed_start_wait_ns",
        "decision_service_ns",
    ):
        f, c = [post["missed_slot_lateness_exposure_ns"][p][name] / 1000000 for p in d.POLICIES]
        text.append(f"| {name} | {f:.6f} | {c:.6f} |")
    text += [
        "",
        "These are summed per-slot delay exposures, not CPU utilization or elapsed service totals: overlapping lateness windows can count the same operation for more than one delayed slot. No quote, feature or decision timestamp is refreshed. Missing/unobserved or unreconciled decisions block this diagnosis instead of being dropped.",
        "",
        "## Interpretation and research decision",
        "",
        *case_notes,
        f"The two leading gain sessions {result['top_two_gain_sessions']} supply {lead_ready} of the net {post['ready_difference']} READY gain and {lead_source} of the {post['components']['scheduled_receipt_opportunity']} additional scheduled receipt-fresh opportunities. Across all sessions, the large recorded-completion term ({post['components']['recorded_completion_gap']:+d}) and start-clock drift ({post['components']['start_clock_drift']:+d}) combine to only {combined_completion:+d}. Their cancellation is why scheduled cache availability alone would overstate realized benefit.",
        "",
        "The tapes identify relative receipt/schedule alignment, not whether a phase change originated in exchange batching, network transport, WebSocket buffering or scheduling before the callback. No NIC/kernel/exchange transport clock is available. Receipt opportunity is not an executable fill or independent forecast advantage.",
        "",
        "Read the exact accounting and all-session table together. A large gain associated with new receipt opportunities is evidence of schedule alignment in this recorded trace, not proof of faster decoding, an independent causal effect or profitable information. Signed phase changes need not translate to new receipt opportunities; quote cadence, phase placement and processing completion interact. The intermediate completion and start-drift terms must be considered together.",
        "",
        "Keep the frozen control and leave recalibration experimental. The original three-batch consistency screen remains failed. No threshold, subset, delay limit or policy is selected from this retrospective diagnosis. A proposed condition-dependent update would require a separate frozen experiment on new data. These software-clock, same-host, preannounced-reconnect observations do not qualify a production host, unannounced outage response or financial edge.",
        "",
        "## Reproduce",
        "",
        "```bash",
        "uv run --frozen python -m research.marketdata.phase_concentration_report verify --out reports/phase_concentration_v1",
        "```",
        "",
        "Verification first reproduces the bound original 18-session report with no network calls needed, then reconciles every decision and accounting identity. Numeric outputs and uncompressed audit content are reproduced exactly. Stored SVG/gzip artifacts are pinned to code-owned bindings and to the recomputed plot-data hash; verification does not depend on identical renderer/compressor versions. Plot regeneration is optional with `render --out NEW_DIRECTORY` and does not mutate the authoritative publication.",
        "",
    ]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(csv_rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(csv_rows)
    stages = [
        dict(session=s["session"], scope=scope, **s["regions"][scope])
        for s in result["sessions"]
        for scope in d.SCOPES
    ]
    numeric = {
        "plan.json": encoded(d.PLAN),
        "result.json": encoded(result),
        "README.md": "\n".join(text).encode(),
        "sessions.csv": stream.getvalue().encode(),
        "stages.jsonl": jsonl(stages),
        "plot-data.json": encoded(data),
    }
    audit_bodies = {
        "slot-audit.jsonl.gz": jsonl(bucket_rows),
        "source-admissions.jsonl.gz": jsonl(admissions),
    }
    return numeric, audit_bodies


def check_artifacts(out, bound):
    for name in ARTIFACTS:
        p = out / name
        d.check(p.is_file() and not p.is_symlink() and p.stat().st_size <= 15000000)
        d.check(sha256(p.read_bytes()).hexdigest() == bound["rendered_artifacts_sha256"][name])
        if name.endswith(".svg"):
            d.check(("plot_data_sha256=" + bound["plot_data_sha256"]).encode() in p.read_bytes())


def write(out):
    out = Path(out)
    bound = bindings()
    d.check(
        out.is_dir()
        and {p.name for p in out.iterdir()}
        == {"figures", "slot-audit.jsonl.gz", "source-admissions.jsonl.gz"}
    )
    check_artifacts(out, bound)
    numeric, audits = expected_outputs()
    for name, body in audits.items():
        d.check(
            jsonl(read_compressed(out / name, 21600 if name.startswith("slot") else 18000)) == body
        )
    for name, body in numeric.items():
        with (out / name).open("xb") as stream:
            stream.write(body)
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }
    (out / "checksums.json").write_bytes(encoded(checks))


def verify(out):
    out = Path(out)
    d.check(out.is_dir() and not out.is_symlink())
    paths = list(out.rglob("*"))
    d.check(len(paths) <= 20 and all(not p.is_symlink() for p in paths))
    files = {str(p.relative_to(out)) for p in paths if p.is_file()}
    d.check(
        files == OUTPUTS | ARTIFACTS | {"checksums.json"}
        and sum(p.stat().st_size for p in paths if p.is_file()) <= 50000000
    )
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in paths
        if p.is_file() and p.name != "checksums.json"
    }
    d.check(checks == json.loads((out / "checksums.json").read_bytes()))
    bound = bindings()
    check_artifacts(out, bound)
    numeric, audits = expected_outputs()
    d.check(all((out / name).read_bytes() == body for name, body in numeric.items()))
    for name, body in audits.items():
        d.check(
            jsonl(read_compressed(out / name, 21600 if name.startswith("slot") else 18000)) == body
        )
    return json.loads(numeric["result.json"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["render", "write", "verify"])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.mode == "render":
            print(json.dumps(stage(args.out), sort_keys=True, indent=2))
        else:
            (write if args.mode == "write" else verify)(args.out)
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
            "BLOCKED_PHASE_CONCENTRATION: original input, full budgets, source admission, cache/deadline accounting or bound artifacts did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

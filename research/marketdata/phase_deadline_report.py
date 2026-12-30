"""Reproduce the diagnosis and frozen three-arm safety trial without network access."""

import argparse
from hashlib import sha256
import io
import json
from pathlib import Path

from research.marketdata import phase_deadline_capture as r, phase_deadline_audit as audit
from research.marketdata import phase_deadline_diagnosis as diagnosis
from research.marketdata import phase_concentration_report as artifacts

PUBLICATION = r.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "phase-deadline-bindings.json"
BINDINGS_SHA256 = "78f30f39811742087af5abe57e60b3501a84c6d9186d12d32a6bf2f3fd556920"
MARKER = "VERIFIED_PHASE_DEADLINE: retrospective batch-0 diagnosis; 18 fresh attempts; all 21600 buckets / 64800 decisions; unchanged timing limits; future-only rollback; no promotion."
encoded, jsonl = artifacts.encoded, artifacts.jsonl
check, strict_equal = r.check, r.strict_equal
GENERATED = {"result.json", "README.md", "sessions.jsonl", "diagnosis.json", "plot-data.json"}
ARTIFACTS = {"slot-audit.jsonl.gz", "diagnosis-slots.jsonl.gz", "figures/policy-comparison.svg"}


def bindings():
    body = BINDINGS.read_bytes()
    check(sha256(body).hexdigest() == BINDINGS_SHA256)
    return json.loads(body)


def outputs(out):
    bound = bindings()
    check(r.prediction.replication.fingerprint(out / "source") == bound["files_sha256"])
    result = audit.inspect(out / "source")
    rows = result.pop("slot_rows")
    old = diagnosis.inspect()
    check(old["previous_result_sha256"] == r.PLAN["previous_result_sha256"])
    old_rows = old.pop("rows")
    root = Path(__file__).resolve().parents[2]
    result.update(
        source_bindings_sha256=BINDINGS_SHA256,
        publication_methods={
            str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), Path(audit.__file__), Path(diagnosis.__file__), BINDINGS)
        },
        frozen_capture_commit="2406c6e",
        thresholds_swept=0,
        previous_trial_pooled=False,
        previous_prediction_status="DESCRIPTIVE_SUPPORT",
        forecast_assessments_written_live=True,
        prior_diagnosis_result_sha256=sha256(encoded(old)).hexdigest(),
    )
    score = result["policy_screen"]
    result["decision"] = (
        "Guarded passes the frozen descriptive engineering screen; retain research status pending independent replication."
        if score["passes"]
        else "Guarded does not pass the frozen engineering screen; do not promote or claim a safer policy."
        if score["status"] == "NOT_SUPPORTED"
        else "The strict safety comparison is inconclusive because a recorded cutover frame is noncommon across arms; do not promote. Deadline non-worsening also fails in the observed complete budget."
    )
    handshakes = [x for s in result["sessions"] for x in s["handshakes"]]
    result["transport_summary"] = dict(
        handshake_attempts=len(handshakes),
        retry_attempts=sum(x["attempt"] > 0 for x in handshakes),
        failed_handshakes=sum(x["status"] == "FAILED" for x in handshakes),
        upgrade_recoveries_attempted=sum(
            x["reason"] == "UPGRADE_64008" for s in result["sessions"] for x in s["lifecycle"]
        ),
    )
    data = dict(batches=score["batches"], plan_sha256=sha256(r.native.encoded(r.PLAN)).hexdigest())
    text = [
        "# Deadline diagnosis and causal guarded recalibration",
        "",
        result["decision"],
        "",
        "## Why batch 0 worsened in the previous trial",
        "",
        "This retrospective diagnosis uses the immutable two-arm transport publication, not fresh outcomes. All 43,200 old decision rows are retained in `diagnosis-slots.jsonl.gz`; source worker journals are checked against the pinned old result. The new policy was committed before fresh collection (`2406c6e`). This is a local protocol freeze, not independently timestamped preregistration.",
        "",
        "Batch 0 had **40 frozen vs 44 unconditional post misses**. Every one started more than 5 ms late; service-only overruns were **0 vs 0**. There were **22 shared, 18 frozen-only and 22 unconditional-only** miss buckets. None fell within one bucket of activation. Session miss differences were **0, -5, +4, 0, -1, +6**, so sessions 2 and 5 account for the excess, offset by sessions 1 and 4. This does not establish that phase changes caused those differences.",
        "",
        "Measured operations are clipped to each missed slot's scheduled-to-start interval. Wire processing exposure totals **110.653385 vs 139.852115 ms**; phase-validation exposure **95.341122 vs 89.106877 ms**; residual exposure **944.038747 vs 738.724466 ms**. A long operation can overlap multiple slots: these sums are repeated slot exposure, not CPU utilization or total elapsed wall time. For every row, operation overlap + residual wait + decision service equals finish lateness.",
        "",
        "Residual wait is not identified as pure OS scheduling. It includes unmeasured loop, queue, journal, preceding-decision and scheduler time. Both arms perform the same original proposal validation, whose long control intervals overlap common misses. There is no transition-local evidence of a deterministic scheduling bug. A positive-forecast gate and future rollback are testable conservative heuristics, not a proven cure for unexplained stalls.",
        "",
        "## Fresh frozen comparison",
        "",
        "Three contemporaneous arms share each stream: original frozen phase, unconditional recalibration, and guarded recalibration. Eighteen once-only 60-second sessions use three fixed six-session batches, a planned +30-second reconnect, all six launch/dispatch permutations, and no outcome inspection during collection, replacement or extension. Three-worker load differs from the previous two-worker experiment: old and fresh observations are not pooled or treated as an isolated implementation comparison.",
        "",
        "Every worker validates the identical original two-second prefix and computes the same receipt-only forecast inside its measured control interval. Guarded applies only if that available forecast is strictly positive and the original causal activation checks pass. After its first actual post-activation MISSED_SLOT, it schedules exactly one rollback to the original phase in a bucket beginning at least 250 ms after feedback completion, no earlier than the next unconsumed slot. It never changes a past/current bucket, rearms, refits or reads another arm's outcomes. A terminal breach without a future bucket is recorded without a rollback.",
        "",
        "**Unchanged limits:** 50 ms original grid, 5 ms actual start and finish deadline, 20 ms receipt-age gate, 30 s metadata expiry, original last-16/minimum-8 medoid +10 ms fit, and >=250 ms activation lead. Activation and rollback can each cause one spacing strictly between 0 and 100 ms; other spacings remain 50 ms. All gap, control, lead, stale, missed, fallback, rollback and unobserved slots remain. Bounded upgrade/handshake recovery is inherited unchanged.",
        "",
        "The audit replays every worker event with recorded clocks and verifies mandatory immediate feedback after the triggering observation, the exact future rollback, native book admission, proposal prefix, feature identity and source lifecycle. Missing feedback, changed status, removed gap or changed timing fails verification. Live forecasts were assessed in all three workers; per-arm timing differences remain measured.",
        "",
        f"Completed sessions: **{result['completed_sessions']}/18**. Declared budget: **21,600 buckets / 64,800 decisions**, including **10,800 post slots per arm**. Common computed frames / exact matches / noncommon: **{result['matched_computed_frames']} / {result['exact_feature_matches']} / {result['noncommon_computed_frames']}**.",
        "",
        "## Predeclared safety screen",
        "",
        "All eighteen sessions must complete with equivalent features. Each batch needs at least one timely guarded activation, strictly more guarded READY than frozen, and guarded post misses no greater than **both** frozen and unconditional, separately. No activation in a batch is inconclusive, not success. READY gains never compensate for extra misses. No weighted score, p-value, available-case score or production selection is used.",
        "",
        f"Screen: **{score['status']}**.",
        "",
        "| Batch | Frozen READY | Unconditional READY | Guarded READY | Frozen misses | Unconditional misses | Guarded misses | Guarded activations / rollbacks | Pass |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for b in score["batches"]:
        ready, misses = b["post_ready"], b["post_misses"]
        text.append(
            f"| {b['batch']} | {ready['frozen']} | {ready['recalibrated']} | {ready['guarded']} | {misses['frozen']} | {misses['recalibrated']} | {misses['guarded']} | {b['guarded_activations']} / {b['guarded_rollbacks']} | {b['passes']} |"
        )
    text += [
        "",
        "## All session outcomes",
        "",
        "| Session | Outcome | Receipt forecast | Frozen READY / miss | Unconditional READY / miss | Guarded READY / miss | Guarded control / rollback |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for s in result["sessions"]:
        counts = s["half_counts"]
        fields = [
            f"{counts[p]['post'].get('READY', 0)} / {counts[p]['post'].get('MISSED_SLOT', 0)}"
            for p in r.POLICIES
        ]
        phase = s["phase_controls"].get("guarded", [])
        feedback = s["deadline_feedback"].get("guarded", [])
        state = phase[0]["reason"] if phase else "UNAVAILABLE"
        rollback = feedback[0]["rollback_bucket"] if feedback else None
        text.append(
            f"| {s['session']} | {s['outcome']} | {s['forecast'].get('predicted_full_post_ready_difference')} | "
            + " | ".join(fields)
            + f" | {state} / {rollback} |"
        )
    text += [
        "",
        "## Full post budget",
        "",
        "| Status | Frozen | Unconditional | Guarded |",
        "|---|---:|---:|---:|",
    ]
    post = result["half_counts"]["post"]
    for status in sorted(set.union(*(set(x) for x in post.values()))):
        text.append(
            f"| {status} | " + " | ".join(str(post[p].get(status, 0)) for p in r.POLICIES) + " |"
        )
    text += [
        "",
        "![Fixed batch READY and miss counts](figures/policy-comparison.svg)",
        "",
        "## Scope and decision",
        "",
        f"Transport observations: `{result['transport_summary']}`. Absence of a notice/failure is not live validation of that recovery path. Clock samples: {result['clock_samples']}; periodic: {result['periodic_clock_samples']}; NTP available: {result['ntp_available_samples']}. These software diagnostics do not qualify the host or clocks.",
        "",
        "The old descriptive prediction support, earlier incomplete prediction endpoint, failed replication and blind engineering abort remain unchanged. Consecutive same-host development sessions are dependent. Session 1 frame 321 straddles the planned cutover: frozen processing starts after invalidation and skips the retired-generation update; unconditional and guarded processing start before cutover and compute it before their cutover invalidation. All 10,933 common computations match exactly, but that one noncommon computation blocks the strict equivalence gate. It is retained rather than dropped or replaced. Even setting that issue aside descriptively, the frozen per-batch deadline requirement fails in every batch. This engineering experiment establishes neither financial alpha nor economic P&L and uses no financial holdout. No order, account action or deployment is authorized by the screen.",
        "",
        result["decision"],
        "",
        "```bash",
        "uv run --frozen python -m research.marketdata.phase_deadline_report verify --out reports/phase_deadline_v1",
        "uv run --frozen python -m unittest discover -s tests -p 'test_phase_deadline*.py' -v",
        "```",
        "",
    ]
    return (
        {
            "result.json": encoded(result),
            "README.md": "\n".join(text).encode(),
            "sessions.jsonl": jsonl(result["sessions"]),
            "diagnosis.json": encoded(old),
            "plot-data.json": encoded(data),
        },
        rows,
        old_rows,
    )


def render(data):
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    with plt.rc_context({"svg.hashsalt": "phase-deadline-v1", "font.family": "DejaVu Sans"}):
        fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
        for index, p in enumerate(r.POLICIES):
            x = [b["batch"] + (index - 1) * 0.24 for b in data["batches"]]
            for ax, field in zip(axes, ("post_ready", "post_misses")):
                ax.bar(x, [b[field][p] for b in data["batches"]], width=0.23, label=p)
                ax.set_xticks([0, 1, 2], ["Batch 0", "Batch 1", "Batch 2"])
        axes[0].set_title("READY / 3,600 post slots per batch")
        axes[1].set_title("MISSED_SLOT / 3,600 post slots per batch")
        axes[0].legend(fontsize=8)
        fig.tight_layout()
        buffer = io.BytesIO()
        fig.savefig(
            buffer,
            format="svg",
            metadata=dict(
                Date=None,
                Creator="crypto-exec-lab",
                Description="plot_data_sha256=" + sha256(encoded(data)).hexdigest(),
            ),
        )
        plt.close(fig)
    return b"\n".join(line.rstrip() for line in buffer.getvalue().splitlines()) + b"\n"


def write(out):
    out = Path(out)
    expected, rows, old_rows = outputs(out)
    for name, body in expected.items():
        (out / name).write_bytes(body)
    (out / "figures").mkdir(exist_ok=True)
    (out / "figures/policy-comparison.svg").write_bytes(
        render(json.loads(expected["plot-data.json"]))
    )
    for name, data in (("slot-audit.jsonl.gz", rows), ("diagnosis-slots.jsonl.gz", old_rows)):
        (out / name).write_bytes(artifacts.compressed(jsonl(data)))
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file() and p.name != "checksums.json"
    }
    (out / "checksums.json").write_bytes(encoded(checks))


def verify(out):
    out = Path(out)
    check(out.is_dir() and not out.is_symlink())
    check(
        {x.name for x in out.iterdir()}
        == GENERATED
        | {"source", "figures", "slot-audit.jsonl.gz", "diagnosis-slots.jsonl.gz", "checksums.json"}
    )
    paths = list(out.rglob("*"))
    check(len(paths) <= 1000 and all(not p.is_symlink() for p in paths))
    check(sum(p.stat().st_size for p in paths if p.is_file()) <= 1200000000)
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in paths
        if p.is_file() and p != out / "checksums.json"
    }
    strict_equal(json.loads((out / "checksums.json").read_bytes()), checks)
    expected, rows, old_rows = outputs(out)
    check(all((out / name).read_bytes() == body for name, body in expected.items()))
    for name, values, limit in (
        ("slot-audit.jsonl.gz", rows, 21600),
        ("diagnosis-slots.jsonl.gz", old_rows, 43200),
    ):
        strict_equal(artifacts.read_compressed(out / name, limit), values)
    check({p.name for p in (out / "figures").iterdir()} == {"policy-comparison.svg"})
    bound = bindings()
    check(set(bound["artifacts_sha256"]) == ARTIFACTS)
    for name in ARTIFACTS:
        check(checks[name] == bound["artifacts_sha256"][name])
    check(
        ("plot_data_sha256=" + sha256(expected["plot-data.json"]).hexdigest()).encode()
        in (out / "figures/policy-comparison.svg").read_bytes()
    )
    return json.loads(expected["result.json"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["write", "verify"])
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        write(args.out) if args.mode == "write" else verify(args.out)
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
            "BLOCKED_PHASE_DEADLINE: source, causal feedback, replay or complete budget did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

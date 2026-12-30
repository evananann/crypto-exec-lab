"""Reproduce the diagnosis and frozen three-arm safety trial without network access."""

import argparse
from hashlib import sha256
import io
import json
from pathlib import Path

from research.marketdata import phase_cutover_capture as r, phase_cutover_audit as audit
from research.marketdata import phase_deadline_report as previous
from research.marketdata import phase_concentration_report as artifacts

PUBLICATION = r.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "phase-cutover-bindings.json"
BINDINGS_SHA256 = "c68e2e372559cd519bcc3d5350ce80ef272f3961ffcb994c1432851763d5f288"
MARKER = "VERIFIED_PHASE_CUTOVER: FIFO boundary reconstruction; 18 fresh attempts; all 21600 buckets / 64800 decisions; unchanged timing limits; future-only rollback; no promotion."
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
    prior_raw = (previous.PUBLICATION / "result.json").read_bytes()
    check(sha256(prior_raw).hexdigest() == r.PLAN["previous_result_sha256"])
    prior = json.loads(prior_raw)
    prior_slots = previous.PUBLICATION / "slot-audit.jsonl.gz"
    check(
        sha256(prior_slots.read_bytes()).hexdigest()
        == previous.bindings()["artifacts_sha256"]["slot-audit.jsonl.gz"]
    )
    old_rows = artifacts.read_compressed(prior_slots, 21600)
    old = dict(
        previous_result_sha256=r.PLAN["previous_result_sha256"],
        previous_policy_screen=prior["policy_screen"],
        noncommon_details=prior["sessions"][1]["noncommon_details"],
        original_buckets_retained=len(old_rows),
        previous_trial_pooled=False,
    )
    root = Path(__file__).resolve().parents[2]
    result.update(
        source_bindings_sha256=BINDINGS_SHA256,
        publication_methods={
            str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), Path(audit.__file__), Path(previous.__file__), BINDINGS)
        },
        frozen_capture_commit="66490d8",
        thresholds_swept=0,
        previous_trial_pooled=False,
        previous_policy_status=prior["policy_screen"]["status"],
        forecast_assessments_written_live=True,
        prior_diagnosis_result_sha256=sha256(encoded(old)).hexdigest(),
    )
    score = result["policy_screen"]
    reasons = []
    for b in score["batches"]:
        if not b["complete"]:
            reasons.append(f"batch {b['batch']} is incomplete")
        if not b["equivalent"]:
            reasons.append(f"batch {b['batch']} is not feature-equivalent")
        if b["guarded_activations"] == 0:
            reasons.append(f"guarded never activated in batch {b['batch']}")
    result["decision"] = (
        "Guarded passes the frozen descriptive engineering screen; retain research status pending independent replication."
        if score["passes"]
        else "Guarded does not pass the frozen engineering screen; do not promote or claim a safer policy."
        if score["status"] == "NOT_SUPPORTED"
        else "INCONCLUSIVE: "
        + "; ".join(reasons)
        + ". Do not promote, change the gate or add replacement sessions."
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
        "# FIFO cutover and guarded recalibration retest",
        "",
        result["decision"],
        "",
        "## Boundary diagnosis and implementation",
        "",
        "The previous trial's session-1 frame 321 was received before the fixed cutover, but processed afterwards by frozen polling and earlier by the other workers. Scheduled invalidation erased one decoder prefix, creating one noncommon computation. The old INCONCLUSIVE endpoint and all its 21,600 paired buckets remain unchanged and are retained in `diagnosis-slots.jsonl.gz`; prior clocks and screen are pinned in `diagnosis.json`.",
        "",
        "The new engine separates stream reconstruction from decision eligibility. The scheduled cutover immediately clears the decision cache but preserves the stream decoder. Identical FIFO DISCONNECT/CONNECTED controls retire physical generations for all workers. An old queued frame can compute after the boundary, and that actual computation remains in the parity audit; it cannot populate the decision cache. Post-cutover READY requires a connected post-era generation and a new snapshot. Initial recovery controls are classified by source availability time rather than worker processing time. Retired frames cannot overwrite a new cache. This changes operational semantics prospectively; it does not relabel the previous computation set or drop frames from the new comparison.",
        "",
        "## Frozen fresh protocol",
        "",
        "Capture, boundary engine and regressions were committed before collection (`66490d8`); root plan and method hashes were written before session one. This is local freeze evidence, not independently timestamped registration. Eighteen once-only fresh 60-second sessions use three fixed six-session batches, frozen/unconditional/guarded workers sharing each stream, all six launch and dispatch permutations, and a planned +30s reconnect. No outcome inspection during collection, replacements, additional sessions, retuning or pooling with earlier trials.",
        "",
        "Guarded remains unchanged: apply only for an available positive receipt-prefix forecast and timely activation; after the first actual post-activation miss, schedule one future-only rollback at least 250 ms after recorded feedback completion, with no rearm or extra fit. All workers validate and assess the same prefix in the measured control interval. Same 2s last-16/minimum-8 medoid +10ms fit, 50ms bucket grid, 5ms actual start/finish deadline, 20ms receipt-age gate, 30s metadata expiry and >=250ms activation lead. Every original gap, lead, rollback, stale, missed, fallback and unobserved slot remains.",
        "",
        "The unchanged descriptive policy screen requires eighteen complete/equivalent sessions, an eligible guarded activation in every batch, strictly higher guarded READY than frozen in every batch, and guarded misses no greater than both controls separately in every batch. Missing activation or equivalence is inconclusive; a completed failing conjunction is not supported. READY gains never compensate for misses. No p-value, significance, production or economic-alpha conclusion.",
        "",
        f"Sessions completed: **{result['completed_sessions']}/18**. Budget: **21,600 buckets / 64,800 decisions**, **10,800 post slots per arm**. Common computed frames / exact matches / noncommon: **{result['matched_computed_frames']} / {result['exact_feature_matches']} / {result['noncommon_computed_frames']}**.",
        "",
        f"Computed frames deliberately barred from decision eligibility by arm: **{ {p: sum(x['ineligible_computations'][p] for x in result['sessions']) for p in r.POLICIES} }**. Their presence is measured drain work, not a valid quote or READY observation. Source-order repair and policy safety are reported separately.",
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
        "Earlier descriptive support, incomplete endpoints, failed replication and engineering abort remain unchanged. This experiment changes boundary handling identically in all arms, not an isolated speed comparison against the old runtime. Consecutive same-host sessions are dependent, software clocks and host remain unqualified, and no financial holdout, economic P&L or capital decision is evaluated. No account action, order or production policy is enabled.",
        "",
        result["decision"],
        "",
        "```bash",
        "uv run --frozen python -m research.marketdata.phase_cutover_report verify --out reports/phase_cutover_v1",
        "uv run --frozen python -m unittest discover -s tests -p 'test_phase_cutover*.py' -v",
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
            "BLOCKED_PHASE_CUTOVER: source, causal feedback, replay or complete budget did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Source-bound offline publication of causal reconnect phase recalibration."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import zlib

from research.marketdata import phase_recalibration as trial, phase_recalibration_audit as audit

PUBLICATION = trial.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "phase-recalibration-bindings.json"
BINDINGS_SHA256 = "eb929f4cee1df27c7b84f02af3f3d8804b83f60a9eb89463e77ea044f8685c53"
MARKER = "VERIFIED_PHASE_RECALIBRATION: 6 fresh paired sessions; 7200 buckets; 14400 decisions; all gap/calibration/lead slots retained; fixed 50ms buckets, 5/20ms gates; no promotion."


def outputs(out):
    trial.check(sha256(BINDINGS.read_bytes()).hexdigest() == BINDINGS_SHA256)
    bindings = trial.l2.decode(BINDINGS.read_bytes())
    trial.check(trial.fingerprint(out / "source") == bindings["files_sha256"])
    prior = trial.prior.PUBLICATION / "result.json"
    trial.check(sha256(prior.read_bytes()).hexdigest() == trial.PLAN["development_result_sha256"])
    result = audit.inspect(out / "source")
    admissions, segments, controls, recovery = [], [], [], []
    for leg in result["legs"]:
        index = leg["leg"]
        admissions.extend(dict(leg=index, **row) for row in leg["admission"])
        segments.extend(
            dict(
                leg=index,
                segment=i,
                start_seconds=i * 10,
                end_seconds=(i + 1) * 10,
                status_counts=row,
            )
            for i, row in enumerate(leg["segment_counts"])
        )
        controls.extend(
            dict(leg=index, policy=policy, proposal=leg["proposal"], control=control)
            for policy, control in leg["controls"].items()
        )
        recovery.extend(
            dict(leg=index, policy=policy, **row) for policy, row in leg["recovery"].items()
        )
    base = Path(__file__).resolve().parents[2]
    result.update(
        evidence_kind="fresh_paired_sessions_with_causal_future_bucket_recalibration",
        source_bindings_sha256=BINDINGS_SHA256,
        development_result_sha256=trial.PLAN["development_result_sha256"],
        publication_methods={
            str(p.relative_to(base)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), BINDINGS)
        },
        clock_samples=sum(leg["clock_diagnostics"]["samples"] for leg in result["legs"]),
        periodic_clock_samples=sum(
            leg["clock_diagnostics"]["periodic_samples"] for leg in result["legs"]
        ),
        ntp_available_samples=sum(
            leg["clock_diagnostics"].get("ntp_available_samples", 0) for leg in result["legs"]
        ),
        capture_cli=bindings["capture_cli"],
        plan_inheritance_caveat={
            "inherited_prose_fields": ["calibration", "fairness", "reconnect_policy"],
            "current_design_fields": [
                "kind",
                "policy",
                "post_calibration",
                "cadence",
                "launch_orders",
                "stopping_rule",
            ],
            "original_plan_preserved": True,
            "description": "Three inherited narrative fields still describe the previous frozen three-worker experiment. The explicitly overriding new design fields and pre-capture executable code specify the implemented two-worker future-only recalibration. Retained and disclosed without post-capture plan/code edits or outcome retries; this is not a pristine standalone preregistration.",
        },
        decision="The predeclared READY screen "
        + ("passes" if result["descriptive_post_reconnect_screen"] else "fails")
        + "; the separate deadline non-worsening screen "
        + ("passes" if result["descriptive_deadline_non_worsening_screen"] else "fails")
        + ". Retain both variants. This conditional same-host engineering comparison does not authorize production adaptation or demonstrate economic value.",
    )
    text = [
        "# Causal phase recalibration after reconnects",
        "",
        "**Six once-only fresh sessions; frozen phase versus one causal post-reconnect update. Every bucket retained.**",
        "",
        "## Question and predeclared design",
        "",
        "Does one bounded phase recalibration improve immediate-polling READY coverage after a reconnect, relative to retaining the initial phase? Both workers start from the same two-second warm-up calibration, native admission, last-sixteen/minimum-eight receipt phases, circular medoid and fixed 10 ms headroom. They share one public OKX books stream and metadata. ABBAAB worker launch order and alternating fanout order are fixed before capture. They use the same decoder, cached feature calculation, planned +30 s cutover, stale checks and deadline accounting.",
        "",
        "The new calibration uses only the reconnected socket, receipts in [subscription-send, subscription-send + 2 s), and genuine metadata available before its first receipt. Both workers independently validate the identical proposal from their already processed input prefix. Only the candidate applies it. The parent freezes after the fixed window; activation is the first original bucket whose beginning is at least 250 ms later. Validation must finish before that beginning, and no past bucket may change. Missing, unsuccessful or late controls leave the old phase; no retries or fit-window extensions occur. Calibration never refreshes source, quote, metadata, feature-completion or decision clocks.",
        "",
        "All **1,200 original 50 ms buckets per session per worker** remain. The full post half is all 600 buckets starting at +30 s, including socket outage, snapshot recovery, calibration, activation lead, transition, misses and any fallback. The worker continues polling on the frozen phase while learning. There is exactly one poll per original bucket. At the one allowed phase transition, scheduled inter-poll spacing becomes 50 ms + new offset − old offset, strictly between 0 and 100 ms. Every other spacing is 50 ms. This is disclosed treatment behavior, not perfectly periodic 50 ms spacing at that boundary. **Actual start/finish lateness stays 5 ms; source receipt age stays 20 ms; metadata expires after 30 s** with identical-term asynchronous renewals every 20 s.",
        "",
        "## Full post-reconnect endpoint",
        "",
        "Each row includes all 600 post slots per policy. Corresponding buckets can have different scheduled timestamps after activation; they are not identical-time financial opportunities.",
        "",
        "| Session | Frozen READY / missed | Recalibrated READY / missed | Candidate applied | Transition spacing (ms) |",
        "|---|---:|---:|---|---:|",
    ]
    for leg in result["legs"]:
        c = leg["controls"].get("recalibrated", {})
        cells = [
            f"{leg['half_counts'][p]['post'].get('READY', 0)} / {leg['half_counts'][p]['post'].get('MISSED_SLOT', 0)}"
            for p in trial.POLICIES
        ]
        text.append(
            f"| {leg['leg']} | "
            + " | ".join(cells)
            + f" | {c.get('applied', False)} | {c.get('transition_spacing_ns', trial.INTERVAL) / 1000000:.6f} |"
        )
    text += [
        "",
        "| Half / policy | READY | NO_VALID_FEATURE | MISSED_SLOT | STALE_FEATURE | Other / unobserved |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    keys = ["READY", "NO_VALID_FEATURE", "MISSED_SLOT", "STALE_FEATURE"]
    for half in ("pre", "post"):
        for policy in trial.POLICIES:
            counts = result["half_counts"][half][policy]
            text.append(
                f"| {half} / {policy} | "
                + " | ".join(str(counts.get(k, 0)) for k in keys)
                + f" | {sum(v for k, v in counts.items() if k not in keys)} |"
            )
    text += [
        "",
        "| Seconds since evaluation | Frozen READY | Recalibrated READY |",
        "|---|---:|---:|",
    ]
    for i, row in enumerate(result["segments"]):
        text.append(
            f"| {i * 10}–{(i + 1) * 10} | "
            + " | ".join(str(row[p].get("READY", 0)) for p in trial.POLICIES)
            + " |"
        )
    text += [
        "",
        f"READY screen: **{result['descriptive_post_reconnect_screen']}**. It requires complete/equivalent sessions, six timely candidate activations, a pooled full-post READY gain and gains in at least four sessions. Observed gains: **{result['post_ready_winning_sessions']}/6**; timely activations: **{result['timely_candidate_activations']}/6**. Separate deadline non-worsening screen (candidate full-post misses ≤ frozen): **{result['descriptive_deadline_non_worsening_screen']}**. These are prespecified descriptive screens, not significance, non-inferiority or utility tests; neither screen overrides the other.",
        "",
        "## Causal proposal and control receipts",
        "",
        "All times below are relative to the announced cutover. Control work and its wall-clock cost apply to both arms. Full per-worker start/finish, next slot, reason and activation records are in controls.jsonl; the source journal reproduces every decision and feature.",
        "",
        "| Session | Subscription (ms) | Fit cutoff (ms) | Parent freeze (ms) | Activation bucket start (ms) | Frozen validation (ms) | Candidate validation (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]

    def ms(value):
        return "—" if value is None else f"{value / 1000000:.6f}"

    for leg in result["legs"]:
        p = leg["proposal"]
        if p is None:
            text.append(f"| {leg['leg']} | — | — | — | — | — | — |")
            continue
        cut = leg["schedule"]["window_start_ns"] + trial.PLAN["reconnect_offset_ns"]
        times = [
            p["result"]["earliest_ns"] - cut,
            p["result"]["cutoff_ns"] - cut,
            p["frozen_at_ns"] - cut,
            None if p["activation_ns"] is None else p["activation_ns"] - cut,
        ]
        times += [
            None
            if policy not in leg["controls"]
            else leg["controls"][policy]["finished_ns"] - leg["controls"][policy]["started_ns"]
            for policy in trial.POLICIES
        ]
        text.append(f"| {leg['leg']} | " + " | ".join(ms(t) for t in times) + " |")
    text += [
        "",
        "## Integrity, limits and engineering decision",
        "",
        "Plan inheritance caveat: the original plan retains earlier prose in calibration, fairness and reconnect_policy describing a frozen three-worker experiment. The new kind, policy, post_calibration, cadence, launch_orders and stopping_rule fields, plus the executable code hashed before capture, specify the actual two-worker future-only adaptation. The captured plan/code are preserved without post-capture correction or repeated sessions. This inconsistency is disclosed; the manifest is not presented as a pristine standalone preregistration. Fixed-shift configuration remains an unused inherited reference; both active arms start at the calibrated phase.",
        "",
        f"Every source binding and pre-capture runtime/replay hash verifies. **{result['matched_computed_frames']} common computed frames / {result['exact_feature_matches']} exact feature matches**; **{result['noncommon_computed_frames']} noncommon computed frames**, all exposed in admissions.jsonl. Conditional feature equality does not conceal missing computations or imply identical decision timestamps. All old-connection messages after cutover remain DISCONNECTED_SKIP; a new full snapshot is required before recovery. Calibrating from a receipt phase is admission-only work, never a counterfactual feature-completion clock.",
        "",
        f"Retained clock rows: **{result['clock_samples']}**, including **{result['periodic_clock_samples']}** periodic; NTP available: **{result['ntp_available_samples']}**. Metadata renewals used: **{result['metadata_used']}**. No claim of a qualified host or synchronized UTC. Pre-capture plan/code hashes precede the once-only sessions; input bindings were created after inspection. The capture CLI exit status is recorded rather than presumed from desired outcomes.",
        "",
        result["decision"],
        "",
        "The reconnect is a preannounced controlled intervention, not unannounced failure detection. There is no concurrent no-reconnect arm, multi-host/session-independence proof, financial holdout, P&L, hypothesis conclusion or order submission. Frozen-phase historical studies remain unchanged; their totals are not causal before/after estimates for this new comparison. Any further activation or window policy requires a separate development experiment.",
        "",
        "```bash",
        "uv run --frozen python -m research.marketdata.phase_recalibration_report verify --out reports/phase_recalibration_v1",
        "```",
        "",
    ]

    def encode(rows):
        return b"".join(trial.native.encoded(row) + b"\n" for row in rows)

    return {
        "result.json": trial.shadow.source.encoded(result),
        "README.md": "\n".join(text).encode(),
        "segments.jsonl": encode(segments),
        "admissions.jsonl": encode(admissions),
        "controls.jsonl": encode(controls),
        "recovery.jsonl": encode(recovery),
    }


def write(out):
    out = Path(out)
    trial.check(
        out.is_dir() and not out.is_symlink() and {p.name for p in out.iterdir()} == {"source"}
    )
    for name, body in outputs(out).items():
        with (out / name).open("xb") as stream:
            stream.write(body)
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }
    (out / "checksums.json").write_bytes(trial.native.encoded(checks))


def verify(out):
    out = Path(out)
    trial.check(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()}
        == {
            "source",
            "result.json",
            "README.md",
            "segments.jsonl",
            "admissions.jsonl",
            "controls.jsonl",
            "recovery.jsonl",
            "checksums.json",
        }
    )
    paths = list(out.rglob("*"))
    trial.check(len(paths) <= 200 and all(not p.is_symlink() for p in paths))
    trial.check(sum(p.stat().st_size for p in paths if p.is_file()) <= 280000000)
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in paths
        if p.is_file() and p.name != "checksums.json"
    }
    trial.check(checks == trial.l2.decode((out / "checksums.json").read_bytes()))
    expected = outputs(out)
    trial.check(all((out / name).read_bytes() == body for name, body in expected.items()))
    return json.loads(expected["result.json"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["write", "verify"])
    parser.add_argument("--out", type=Path, required=True)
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
            "BLOCKED_PHASE_RECALIBRATION_REPORT: original sessions, cutovers, snapshot lineage or timing gates did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Offline source-bound report of the once-only three-batch phase replication."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import zlib

from research.marketdata import phase_replication as trial

PUBLICATION = trial.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "phase-replication-bindings.json"
BINDINGS_SHA256 = "48c3c796e0c07b0089d0f51d4c2e56dcdacd0005b791a9829b1793169ae52d64"
MARKER = "VERIFIED_PHASE_REPLICATION: 18 new sessions; 3 fixed batches; 21600 buckets; 43200 decisions; every gap retained; unchanged 50ms buckets and 5/20ms gates; no promotion."
FILES = {
    "source",
    "result.json",
    "README.md",
    "sessions.jsonl",
    "batches.jsonl",
    "admissions.jsonl",
    "controls.jsonl",
    "segments.jsonl",
    "checksums.json",
}


def outputs(out):
    trial.check(sha256(BINDINGS.read_bytes()).hexdigest() == BINDINGS_SHA256)
    bindings = trial.trial.l2.decode(BINDINGS.read_bytes())
    trial.check(trial.fingerprint(out / "source") == bindings["files_sha256"])
    result = trial.inspect(out / "source")
    receipt = bindings["capture_cli"]
    trial.check(
        receipt["module"] == "research.marketdata.phase_replication"
        and receipt["mode"] == "capture"
        and receipt["exit_code"] == 0
    )
    canonical_output = (
        json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode()
    trial.check(sha256(canonical_output).hexdigest() == receipt["combined_output_sha256"])
    old = trial.development()
    reference = {
        key: old[key]
        for key in (
            "half_counts",
            "descriptive_post_reconnect_screen",
            "descriptive_deadline_non_worsening_screen",
            "post_ready_winning_sessions",
        )
    }
    reference.update(
        sessions=6,
        development_result_sha256=trial.PLAN["development_result_sha256"],
        included_in_new_endpoint=False,
    )
    base = Path(__file__).resolve().parents[2]
    result.update(
        evidence_kind="three_sequential_fresh_same_host_batches",
        source_bindings_sha256=BINDINGS_SHA256,
        publication_methods={
            str(p.relative_to(base)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), BINDINGS)
        },
        capture_cli=bindings["capture_cli"],
        capture_output_matches_replay=True,
        development_reference=reference,
        decision=(
            "The unchanged READY screen passes in all three new batches. "
            + (
                "The separate deadline screen also passes in all three. "
                if result["consistent_deadline_non_worsening"]
                else "The separate deadline screen fails in at least one batch. "
            )
            + "These conditional engineering counts support further development, with both variants retained; they do not qualify production adaptation or financial value."
            if result["descriptive_replication_screen"]
            else "The READY advantage does not satisfy the predeclared all-three-batches replication rule. A positive pooled difference, if present, does not override failed batches or incomplete sessions. Retain both variants and do not claim a generally replicated advantage or promote production adaptation."
        ),
    )
    text = [
        "# Does causal phase recalibration replicate across fresh sessions?",
        "",
        "**Eighteen new once-only sessions in three fixed batches. Original six sessions remain a separate development reference.**",
        "",
        "## Question and fixed comparison",
        "",
        "The earlier six-session experiment gained 222 post-reconnect READY decisions, with 180 of that net gain coming from one session. This replication asks whether the same unchanged policy retains an advantage across three new six-session batches, without selecting a favorable batch or extending an unfavorable one.",
        "",
        "Every new session reuses the immutable capture, workers and complete causal replay from phase_recalibration_v1. Both policies start at the same initial phase and validate the same proposal. One fixed planned reconnect occurs at +30 s. Only native-admitted new-connection receipts in the fixed two-second post-subscription window enter the minimum-eight/last-sixteen circular medoid plus 10 ms headroom. Real unexpired metadata, validation before future activation and the 250 ms activation lead are unchanged. Failed/late controls keep the old phase; source, quote and feature clocks are never refreshed by calibration.",
        "",
        "ABBAAB launch order, alternating dispatch order and all six original baseline dithers repeat in each batch. Batches run in the predeclared order 0, 1, 2, without inspecting outcomes between them, changing durations, tuning parameters or retrying a session. They are consecutive same-host batches, not statistically independent market regimes or multi-day evidence.",
        "",
        "There is exactly one decision in every original **50 ms bucket**. Actual start/finish lateness remains **5 ms**, receipt age **20 ms**, and metadata expiry **30 s** with renewals every twenty seconds. A single phase change has the explicitly recorded inter-poll spacing `50 ms + new_offset - old_offset`, in (0,100 ms); every other spacing stays 50 ms. Thus the fixed bucket grid is preserved, with one disclosed nonperiodic transition. Corresponding post-activation buckets are not identical-time economic opportunities.",
        "",
        "## New-only primary endpoint and batch consistency",
        "",
        "All **10,800 post-reconnect slots per policy** remain: every socket outage, snapshot recovery, calibration, activation lead, transition, deadline miss, fallback and unobserved slot. All **43,200 decisions / 21,600 common buckets** are retained. Earlier results are shown only as a reference and do not enter these denominators.",
        "",
        "The replication screen requires the unchanged original READY rule to pass in **every batch**: complete equivalent sessions, six timely activations, pooled post READY above frozen, and gains in at least four of six sessions. A positive new pooled total cannot replace a failed batch. Deadline non-worsening is evaluated separately, both pooled and per batch; no weighted score trades misses against READY gains. These are descriptive engineering screens, not significance or non-inferiority tests.",
        "",
        "| Batch | Frozen post READY / 3,600 | Candidate post READY / 3,600 | Gain | Frozen / candidate post misses | Winning sessions | Timely activations | READY screen | Deadline screen |",
        "|---|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for b in result["batches"]:
        post = b["half_counts"]["post"]
        f, c = post["frozen"], post["recalibrated"]
        text.append(
            f"| {b['batch']} | {f.get('READY', 0)} | {c.get('READY', 0)} | {c.get('READY', 0) - f.get('READY', 0):+d} | {f.get('MISSED_SLOT', 0)} / {c.get('MISSED_SLOT', 0)} | {b['post_ready_winning_sessions']}/6 | {b['timely_candidate_activations']}/6 | {b['descriptive_post_reconnect_screen']} | {b['descriptive_deadline_non_worsening_screen']} |"
        )
    text += ["", "| New full post half / 10,800 | Frozen | Recalibrated |", "|---|---:|---:|"]
    post = result["half_counts"]["post"]
    for status in sorted(set(post["frozen"]) | set(post["recalibrated"])):
        text.append(
            f"| {status} | {post['frozen'].get(status, 0)} | {post['recalibrated'].get(status, 0)} |"
        )
    text += [
        "",
        f"Net new post READY difference: **{result['post_ready_difference']:+d} / 10,800**. Winning / losing / tied sessions: **{result['post_ready_winning_sessions']} / {result['post_ready_losing_sessions']} / {result['post_ready_tied_sessions']}**. Passing READY batches: **{result['ready_screen_passing_batches']}/3**. Three-batch READY replication screen: **{result['descriptive_replication_screen']}**. Pooled deadline non-worsening: **{result['pooled_deadline_non_worsening']}**; consistent deadline non-worsening in all batches: **{result['consistent_deadline_non_worsening']}**.",
        "",
        "## All eighteen sessions and concentration",
        "",
        "| Session (batch / local) | Frozen post READY | Candidate post READY | Gain | Frozen / candidate post misses | Candidate applied | Transition spacing (ms) |",
        "|---|---:|---:|---:|---:|---|---:|",
    ]
    for s in result["sessions"]:
        f, c = [s["half_counts"][p]["post"] for p in trial.POLICIES]
        control = s["candidate_control"] or {}
        spacing = control.get("transition_spacing_ns")
        ms = "—" if spacing is None else f"{spacing / 1000000:.6f}"
        text.append(
            f"| {s['session']} ({s['batch']} / {s['leg']}) | {f.get('READY', 0)} | {c.get('READY', 0)} | {s['post_ready_difference']:+d} | {f.get('MISSED_SLOT', 0)} / {c.get('MISSED_SLOT', 0)} | {control.get('applied', False)} | {ms} |"
        )
    fraction = result["largest_positive_session_fraction_of_net_gain"]
    concentration = (
        "undefined because pooled gain is nonpositive"
        if fraction is None
        else f"{100 * fraction:.2f}% of the net gain"
    )
    text += [
        "",
        f"Largest positive single-session contribution: **{result['largest_positive_session_gain']} READY**, {concentration}. The fraction is not clipped at 100% if losses offset a large positive session. It is a concentration diagnostic, not an excluded-session comparison: all sessions and all gap slots stay in the primary endpoint. No session is removed to improve or reverse the result.",
        "",
        "The original reference remains **1,342 → 1,564 READY / 3,600**, with **56 → 28 post misses**, and is never pooled into the new result. Pre/post and per-segment counts for every new session remain in the machine-readable outputs; control journals retain exact cutoff, freeze, validation, activation, lateness and fallback clocks.",
        "",
        "## Audit, chronology and manifest",
        "",
        f"Completed sessions / planned: **{result['completed_sessions']}/18**; completed reconnects: **{result['completed_reconnects']}/18**; timely candidate activations: **{result['timely_candidate_activations']}/18**. Common computed frames / exact matches: **{result['matched_computed_frames']} / {result['exact_feature_matches']}**. Noncommon computations: **{result['noncommon_computed_frames']}**; all native admissions and disconnected skips are exposed in admissions.jsonl. Conditional feature parity is not identical decision timing and does not hide dropped computations.",
        "",
        f"All **{result['metadata_used']}** used renewals preserve the original 30 s metadata expiry. All **{result['clock_samples']}** clock records remain, including **{result['periodic_clock_samples']}** periodic records; NTP availability: **{result['ntp_available_samples']}**. Fresh batch envelopes enclose all receipts/clock rows, occur in order without overlap, and use new connection identities disjoint from the original study and other batches. No host or UTC qualification is inferred.",
        "",
        "A standalone explicit parent plan and runtime/source hashes are saved before the first new capture. The nested original leaf plans/code stay byte-identical, including the three already disclosed inherited narrative fields describing an earlier three-worker design. Their explicit two-worker policy fields and executable code define the reused implementation. The new parent plan documents the actual replication without rewriting earlier artifacts. This records a local pre-capture protocol, not independently timestamped registration. Input bindings and readable outputs are added after all batches, without outcome-driven edits to capture or evaluation.",
        "",
        "An unhandled capture exception is retained as a full unknown budget, blocks the consistency screens and does not trigger a retry. A returned source with a mechanical replay error blocks publication rather than being silently reclassified as missing data. The original leaf replay checks every old connection retirement, snapshot, causal proposal, future-only activation and decision with the original bounds.",
        "",
        "## Engineering decision",
        "",
        result["decision"],
        "",
        "This tests preannounced planned reconnects on one host in one collection window. It does not establish unannounced-failure detection, repeated adaptation inside one session, cross-host portability, independent sessions, market alpha, financial significance or a deployable strategy. All old publications and variants remain unchanged, and no account credentials, orders or financial holdout are used.",
        "",
        "```bash",
        "uv run --frozen python -m research.marketdata.phase_replication_report verify --out reports/phase_replication_v1",
        "```",
        "",
    ]
    admissions = result.pop("admissions")

    def encode(rows):
        return b"".join(trial.trial.native.encoded(row) + b"\n" for row in rows)

    return {
        "result.json": trial.trial.shadow.source.encoded(result),
        "README.md": "\n".join(text).encode(),
        "sessions.jsonl": encode(result["sessions"]),
        "batches.jsonl": encode(result["batches"]),
        "controls.jsonl": encode(result["controls"]),
        "segments.jsonl": encode(result["segments"]),
        "admissions.jsonl": encode(admissions),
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
    (out / "checksums.json").write_bytes(trial.trial.native.encoded(checks))


def verify(out):
    out = Path(out)
    trial.check(out.is_dir() and not out.is_symlink() and {p.name for p in out.iterdir()} == FILES)
    paths = list(out.rglob("*"))
    trial.check(len(paths) <= 620 and all(not p.is_symlink() for p in paths))
    trial.check(sum(p.stat().st_size for p in paths if p.is_file()) <= 900000000)
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in paths
        if p.is_file() and p.name != "checksums.json"
    }
    trial.check(checks == trial.trial.l2.decode((out / "checksums.json").read_bytes()))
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
            "BLOCKED_PHASE_REPLICATION_REPORT: fixed batches, source bindings, chronology, complete budgets or original causal timing gates did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

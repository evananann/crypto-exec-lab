"""Prospective execution-availability study specification; collection disabled."""

import argparse
from hashlib import sha256
import itertools
import json
from pathlib import Path

from research.marketdata import execution_eligibility as model
from research.marketdata import phase_cutover_capture as baseline
from research.marketdata.phase_concentration_report import encoded

ROOT = Path(__file__).resolve().parents[2]
PUBLICATION = ROOT / "reports/execution_eligibility_protocol_v1"
BASELINE_BINDING = ROOT / "reports/phase_cutover_v1/source/methods.json"
BASELINE_SHA256 = "2b99ad7200c6d62ca90b98e81c3c583a8fb97a594ece6e73aef8cb7af2e71adc"
MOTIVATION = ROOT / "reports/phase_eligibility_v1/result.json"
MOTIVATION_SHA256 = "eedacc1616e30be31ccb621ef3fc879384ab602d1bade5096618561147dbd98d"
ARMS = ("frozen", "recalibrated", "guarded", "execution_guarded")
check, strict_equal = baseline.check, baseline.strict_equal


def launch_orders():
    # Six cyclic Latin blocks: all 24 permutations once, balanced within each
    # four-session block and therefore each fixed eight-session batch.
    rows = []
    for tail in itertools.permutations(ARMS[1:]):
        seed = (ARMS[0], *tail)
        rows.extend([list(seed[i:] + seed[:i]) for i in range(4)])
    return rows


PLAN = dict(
    schema_version="execution-eligibility-study-v1",
    kind="PROSPECTIVE_EXECUTION_AVAILABILITY_ELIGIBILITY",
    status="SPECIFIED_NOT_STARTED_NOT_CAPTURE_READY",
    question="Does a pre-activation completion/decision-cost proxy select useful post-reconnect poll-phase changes versus the repaired frozen observer, under unchanged actual execution-availability gates?",
    scope="Engineering READY availability, not actual exchange fills, investment returns or trading alpha. The proxy is a prediction, never an observed counterfactual.",
    arms=list(ARMS),
    attempts=24,
    batches=3,
    sessions_per_batch=8,
    evaluation_ns=60000000000,
    slots_per_session=1200,
    post_slots_per_session=600,
    declared_buckets=28800,
    observer_decisions=115200,
    post_slots_per_arm=14400,
    timing_limits=dict(
        interval_ns=50000000, maximum_lateness_ns=5000000, maximum_feature_age_ns=20000000
    ),
    metadata_age_limit_ns=30000000000,
    initial_fit_ns=2000000000,
    post_subscription_fit_ns=2000000000,
    selected_last_maximum=16,
    selected_minimum=8,
    medoid_headroom_ns=10000000,
    minimum_future_lead_ns=250000000,
    planned_cutover_offset_ns=30000000000,
    baseline="Use the repaired FIFO engine and original initial two-second medoid-plus-10ms phase. Hold that phase for every bucket, including after reconnect. Same actual 5ms start/finish and 20ms receipt-age gates; no retiming, extra waiting, cache refresh or skipped slot.",
    controls="Retain unconditional original phase recalibration and the unchanged positive receipt-forecast guard with its one first-post-activation-miss future-only rollback. Their model, activation, rollback and source-admission behavior remain frozen. All four arms use the same repaired FIFO engine and genuine independent clocks.",
    candidate="execution_guarded replaces only the activation proxy. It uses its own causally available original post-subscription-prefix feature and poll timing packet, a strictly positive exact execution-aware score, the unchanged nominal proposal phase/activation, and the same single deadline-triggered rollback. No rearm, refit, additional fit window, waiting for a favorable prefix or rescheduled activation.",
    packet="For the original selected native-admitted last-16/minimum-8 receipts in [subscription,subscription+2s), preserve exact source IDs and receipt times. For each, require own-worker processing start and feature completion <= cutoff plus decision eligibility on the connected planned post generation. Also carry the known depth-sufficiency bit computed from all required imbalance levels; False is a known non-ready scenario kept in the denominator. Include every original frozen-phase poll scheduled inside that two-second interval (exactly 40). Require its own recorded start/finish <= cutoff. Any unobserved/ineligible component makes the score UNAVAILABLE. Unknown is not zero, a miss, or an available-case denominator. An event completed after cutoff must be exported with all timing/eligibility fields None, even if known at packet assembly.",
    availability="Packet assembly occurs at/after cutoff in the ordinary phase-control path. Only inputs observable by cutoff enter timing features. Each arm computes the receipt and execution scores on its own packet with the same code/work type inside a measured control interval. No other worker's outcomes, later receipt, post-activation READY, deadline result or historical future label enters a gate. Raw journals and an independent source replay must reconstruct packets; caller-provided clock fields alone are not authenticity evidence.",
    estimator="Uniformly cross every selected feature lag L=C-R with every prefix poll's start/finish lateness (s,f). At phase q let a=(q-R) mod 50ms. Modeled readiness is 1 exactly when a>0, s<=5ms, f<=5ms, L<a+s, and a+f<=20ms, with sufficient required book depth. Completion equal to start is excluded, matching the frozen observer. With N frames and K=40 polls, delta=min(1,50ms*(N-1)/prefix_span)*(count_new-count_old)/(N*K). Forecast zero before nominal activation and delta afterwards on all 600 post buckets. Use exact rational arithmetic, no coefficient fit, hyperparameter choice or alternative phase search.",
    assumptions="The fixed empirical cross-product assumes observed prefix feature lags and poll costs are representative and phase-invariant, and combines them independently. It loses their original joint burst dependence and cannot observe how a shifted poll changes queueing, compute contention, cache selection or READY service cost. Future depth, metadata and sequence validity can change; only actual engine outcomes establish their availability. Abstention-path service may underestimate READY work. The proxy is neither a lower bound nor a causal estimate of an unobserved execution. Test these assumptions only against subsequent genuine outcomes; no assumption grants promotion.",
    activation="Packet assembled, scoring interval completed and validated source packet available before the original nominal activation, with next unconsumed slot <= activation bucket. The proposal still has >=250ms lead from its original freeze. Actual scoring finish must be recorded after computation, not inferred from assembly. Late/unknown/invalid controls leave the original frozen phase and retain all lead/gap slots. No extra time to qualify and no phase offset change after observing future outcomes.",
    fairness="One ordered public stream, metadata and transport controls fan out to four independent workers. All perform both score computations and journal the measured work, even when the score is not used by that arm. Actual timing packets may differ across workers; this is declared local latency evidence, not identical realized inputs. Balanced launch/dispatch, common raw IDs, complete output-set/value parity and source replay are required. Four-worker contention differs from earlier three-worker trials; never pool or claim isolated old/new speed gains.",
    window_selection="Before any market connection, an execution manifest must commit a future UTC cohort start T0 chosen for host/operator availability, not forecasts or READY. Attempt s has absolute slot T0+s*150s for s=0..23, a startup admission budget ending at slot+15s and an overall attempt hard stop at slot+120s. Keep original bounded setup/handshake/worker deadlines inside that envelope. Late wake, failed setup or stop retains the full unknown/unobserved budget; never shift the UTC slot, catch up, replace or extend. Failure to stop a prior worker safely cancels remaining attempts into explicit unavailable rows; no overlapping cohorts. Record wall-to-monotonic mapping and actual startup lateness. The original 60s evaluation calendar begins from the normal causal initial-fit schedule and never moves after it is frozen.",
    dispatch="Cycle the same 24 launch-order permutations for fanout with a session-index rotation. Accepted partial dispatch and queue-full failures remain logged. Do not drop events or slots to improve balance. Launch positions balance twice per arm/position in each fixed eight-session batch.",
    transport="Inherited fixed planned +30s decision cutover, shared FIFO decoder retirement, snapshot requirements, 32-frame queue, bounded original startup and handshake policy, at most two unplanned recoveries. Recovery cannot add calibration, widen timing, restart a session, switch hosts after denial or omit an outage slot.",
    primary="All 600 original post buckets per arm/attempt, all 14400 per arm. Support requires all 24 attempts complete and equivalent, at least one timely execution_guarded activation in each fixed batch, execution_guarded READY strictly above frozen in every batch, and execution_guarded misses <= EACH of frozen, unconditional and receipt-guarded separately in every batch. No weighted trade-off, available-case substitute, pooled override, p-value or production decision. Missing completion/equivalence/excitation is INCONCLUSIVE; an otherwise complete failed conjunction is NOT_SUPPORTED; a pass is descriptive engineering support requiring independent replication.",
    secondary="Report every prefix availability reason, receipt versus execution score, actual activation/rollback, complete pre/post status counts and per-session/batch READY/miss differences. Compare forecasts descriptively with the parallel unconditional-minus-frozen outcome across the full cohort, including inactive candidate sessions; mark unknown forecasts/outcomes unavailable. That parallel-worker outcome is a measured surrogate, not the candidate worker's unobserved counterfactual. No successful-subset forecast score or secondary result can rescue the primary screen.",
    stopping="Exactly 24 precommitted attempts once. No interim outcome inspection, significance stopping, new sessions after unexcited batches, replacements, gate lowering, proxy tuning or promotion. Integrity errors halt inference, preserve original source and all declared budget, and require a separately versioned prospective protocol before another experiment.",
    readiness_blockers=[
        "Versioned four-arm capture adapter and exact packet builder/replay do not exist yet.",
        "Synthetic scorer tests do not validate live timing, launch balance, cutoff export, watchdog or recovery.",
        "A host, future UTC start and immutable execution manifest must be supplied and frozen before collection.",
        "Commit all runtime methods plus this bundle digest before the first network request; verify old-source disjointness and startup/restart behavior.",
    ],
    new_sessions=0,
    empirical_results=None,
    capture_entrypoint=None,
    financial_holdout_used=False,
    orders_enabled=False,
    production_policy_selected=False,
)


def bundle():
    raw = BASELINE_BINDING.read_bytes()
    check(sha256(raw).hexdigest() == BASELINE_SHA256)
    methods = json.loads(raw)
    strict_equal(methods, baseline.methods())
    check(sha256(MOTIVATION.read_bytes()).hexdigest() == MOTIVATION_SHA256)
    motivation = json.loads(MOTIVATION.read_bytes())
    wrapper = Path(model.receipt.__file__)
    wrapper_name = str(wrapper.relative_to(ROOT))
    check(sha256(wrapper.read_bytes()).hexdigest() == motivation["methods"][wrapper_name])

    plan = dict(
        PLAN,
        launch_orders=launch_orders(),
        baseline_methods_sha256=methods,
        frozen_dependency_methods_sha256={wrapper_name: motivation["methods"][wrapper_name]},
        motivation_result_sha256=MOTIVATION_SHA256,
        specification_methods={
            str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), Path(model.__file__), wrapper)
        },
    )
    text = [
        "# Prospective execution-aware eligibility study",
        "",
        "**SPECIFIED — NOT STARTED — NOT CAPTURE READY.** No new collection, empirical result or production permission is created by this definition.",
        "",
        "The question is whether causal completion/latency evidence improves a poll-phase decision against the repaired frozen observer. This targets engineering execution availability, not exchange fills or trading profitability.",
        "",
        "The machine-readable protocol is `protocol.json`; its exact current digest is **"
        + sha256(encoded(plan)).hexdigest()
        + "**. Runtime source methods, host and a future start manifest must be frozen separately before a future collector is allowed to start. The historical diagnosis motivates the study and is inspected development material, never a holdout.",
        "",
    ]
    for key in (
        "baseline",
        "controls",
        "candidate",
        "packet",
        "availability",
        "estimator",
        "assumptions",
        "activation",
        "fairness",
        "window_selection",
        "dispatch",
        "transport",
        "primary",
        "secondary",
        "stopping",
    ):
        text.extend(["## " + key.replace("_", " ").title(), "", PLAN[key], ""])
    text += [
        "## Fixed design and readiness",
        "",
        "24 attempts × 60 seconds × 1,200 original buckets; four arms, three fixed batches of eight. All **28,800 buckets / 115,200 decisions** and **14,400 post slots per arm** remain. The study expands the cohort to cover all 24 four-arm launch permutations once, with position balance in every batch. Source selection is precommitted and independent of observed gate excitation.",
        "",
        "The fixed timing limits remain **50ms buckets, 5ms actual start/finish deadline, 20ms receipt age, 30s metadata expiry**, original two-second fits, last-16/minimum-8 medoid +10ms and >=250ms activation lead. The 150s attempt spacing / 120s watchdog are new operational envelopes, not relaxed decision timing or permission to extend evaluation windows.",
        "",
        *["- " + x for x in PLAN["readiness_blockers"]],
        "",
        "The pure scorer and activation predicate are contract implementations exercised with synthetic packets only. They do not attest real journal provenance, validate an unobserved future phase, mutate an existing Calendar, start capture or authorize orders. The current receipt guard and every previous endpoint remain unchanged.",
        "",
        "```bash",
        "uv run --frozen python -m research.marketdata.execution_eligibility_protocol verify --out reports/execution_eligibility_protocol_v1",
        "```",
        "",
    ]
    return {"protocol.json": encoded(plan), "README.md": "\n".join(text).encode()}


def write(out):
    out = Path(out)
    out.mkdir(exist_ok=True)
    expected = bundle()
    for n, b in expected.items():
        (out / n).write_bytes(b)
    (out / "checksums.json").write_bytes(
        encoded({n: sha256(b).hexdigest() for n, b in expected.items()})
    )


def verify(out):
    out = Path(out)
    check(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()} == {"protocol.json", "README.md", "checksums.json"}
    )
    check(
        all(p.is_file() and not p.is_symlink() and p.stat().st_size < 100000 for p in out.iterdir())
    )
    expected = bundle()
    check(all((out / n).read_bytes() == b for n, b in expected.items()))
    strict_equal(
        json.loads((out / "checksums.json").read_bytes()),
        {n: sha256(b).hexdigest() for n, b in expected.items()},
    )
    return json.loads(expected["protocol.json"])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["write", "verify"])
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)
    try:
        write(args.out) if args.mode == "write" else verify(args.out)
        print(
            "VERIFIED_EXECUTION_ELIGIBILITY_PROTOCOL: specified only; no capture, empirical support or promotion."
        )
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ArithmeticError):
        print("BLOCKED_EXECUTION_ELIGIBILITY_PROTOCOL: specification or source binding failed.")
        return 2


def screen(attempts):
    """Future verified-summary contract; synthetic until an adapter exists.

    Callers must supply independent replay receipts. This function validates
    budgets and the predeclared conjunction, not truth of caller attestations.
    """
    check(type(attempts) is list and len(attempts) == 24)
    statuses = {
        "READY",
        "MISSED_SLOT",
        "NO_VALID_FEATURE",
        "FEATURE_NOT_READY",
        "STALE_FEATURE",
        "INSUFFICIENT_DEPTH",
        "NOT_OBSERVED",
    }
    for sid, row in enumerate(attempts):
        check(type(row["attempt"]) is int and row["attempt"] == sid)
        check(type(row["batch"]) is int and row["batch"] == sid // 8)
        check(row["outcome"] in ("COMPLETED", "INCOMPLETE"))
        check(
            all(
                type(row[k]) is bool
                for k in ("audit_passed", "feature_equivalent", "execution_activated")
            )
        )
        check(set(row["halves"]) == set(ARMS))
        for halves in row["halves"].values():
            check(set(halves) == {"pre", "post"})
            for counts in halves.values():
                check(type(counts) is dict and set(counts) <= statuses)
                check(all(type(n) is int and n >= 0 for n in counts.values()))
                check(sum(counts.values()) == 600)
                if row["outcome"] == "COMPLETED":
                    check(counts.get("NOT_OBSERVED", 0) == 0)
    failed = [r["attempt"] for r in attempts if not r["audit_passed"]]
    base = dict(
        declared_buckets=28800,
        observer_decisions=115200,
        post_slots_per_arm=14400,
        policy_promoted=False,
        formal_inference=False,
    )
    if failed:
        return dict(
            **base, status="BLOCKED_AUDIT", failed_attempts=failed, batches=[], passes=False
        )
    batches = []
    for b in range(3):
        group = attempts[b * 8 : (b + 1) * 8]
        complete = all(r["outcome"] == "COMPLETED" for r in group)
        equivalent = all(r["feature_equivalent"] for r in group)
        activations = sum(r["execution_activated"] for r in group)
        ready = {p: sum(r["halves"][p]["post"].get("READY", 0) for r in group) for p in ARMS}
        misses = {p: sum(r["halves"][p]["post"].get("MISSED_SLOT", 0) for r in group) for p in ARMS}
        safe = {p: misses["execution_guarded"] <= misses[p] for p in ARMS[:-1]}
        gain = ready["execution_guarded"] > ready["frozen"]
        batches.append(
            dict(
                batch=b,
                complete=complete,
                equivalent=equivalent,
                execution_activations=activations,
                post_ready=ready,
                post_misses=misses,
                deadline_non_worsening=safe,
                ready_improves_frozen=gain,
                passes=complete and equivalent and activations > 0 and gain and all(safe.values()),
            )
        )
    eligible = all(
        b["complete"] and b["equivalent"] and b["execution_activations"] > 0 for b in batches
    )
    passes = eligible and all(b["passes"] for b in batches)
    return dict(
        **base,
        status="INCONCLUSIVE"
        if not eligible
        else "DESCRIPTIVE_ENGINEERING_SUPPORT"
        if passes
        else "NOT_SUPPORTED",
        failed_attempts=[],
        batches=batches,
        passes=passes,
    )


if __name__ == "__main__":
    raise SystemExit(main())

"""Measure current replay computation; never backfill historical delivery clocks."""

import argparse
from html import escape
import os
from pathlib import Path
import platform
import sys
import time

from research.bot import core, design_restore, source_model_features as features

models = features.models
PUBLICATION = core.ROOT / "reports/compute_timing_20261210"
BUDGET_NS = 1000000
ZERO = "0" * 64
STAGES = ("feature_ns", "prediction_ns", "journal_commit_ns", "other_ns", "cycle_ns")
LIMITS = [
    "Observed local offline replay timing only: retained source-derived quote witnesses and the previously published synthetic ridge model. This is not live market processing, a new alpha test or a production latency distribution.",
    "Current replay monotonic timestamps are a separate clock domain from all historical writer timestamps. Original feature-completion and forecast-delivery times remain unknown and are never filled from replay measurements.",
    "The measured cycle includes feature arithmetic on already-selected witnesses, both model predictions, payload hashing/serialization and an intent-log flush/fsync. Original acquisition, quote selection, normalization, consumer delivery, orders and exchange transport are not measured.",
    "Source loading/verification and the frozen synthetic model's integrity refit occur separately in setup. Per-cycle percentiles do not include that setup; recorded-session elapsed time is also retained. Final report construction and verification occur after that interval.",
    "The one-millisecond budget is illustrative, not a trading deadline or an enrollment/host qualification criterion. Every cycle, including overruns and missing-feature skips, remains. No fastest-run, favorable-window or model selection is performed.",
    "Journal commit acknowledgement is sampled after the intent file's flush/fsync returns. Receipt logging is sealed at session end. OS fsync completion is not remote preservation, WORM storage or verified power-loss recovery.",
    "All percentiles are descriptive nearest-rank statistics from one workload/run. Warm caches, Python/runtime behavior, filesystem and host contention matter; this does not establish unseen-load p99, market-stress performance or network round trips.",
    "Verification checks source/model arithmetic, stage ordering, intent-chain integrity and timing summaries. It cannot authenticate clock observations or prove that operator-controlled logs describe a real execution. Independent timing/host qualification remains absent.",
    "No historical packet is changed, no new models are trained or promoted, no strategy is scored and no account actions occur. Future live instrumentation needs a qualified source adapter, common witnessed clocks, original model publication and consumer-delivery records.",
]


def require(ok):
    if not ok:
        raise ValueError("Computation timing receipt did not verify")


def integer(v):
    require(type(v) is int and 0 <= v < 2**63)
    return v


class Clock:
    """Nondecreasing observed process clock; injection is for deterministic tests."""

    def __init__(self, reader=time.monotonic_ns):
        self.reader, self.last = reader, 0

    def tick(self):
        value = integer(self.reader())
        require(value >= self.last)
        self.last = value
        return value


class IntentSink:
    def __init__(self, stream):
        self.stream = stream

    def commit(self, raw):
        require(self.stream.write(raw) == len(raw))
        self.stream.flush()
        os.fsync(self.stream.fileno())


def line(value):
    return core.encoded(value).replace(b"\n", b"") + b"\n"


def measure_cycle(sequence, case_key, previous, feature_fn, predict_fn, sink, clock):
    fstart = clock.tick()
    row = feature_fn()
    fend = clock.tick()
    pstart = clock.tick()
    performed = row["decision_status"] == "AVAILABLE"
    prediction = predict_fn(row) if performed else None
    pend = clock.tick()
    intent = dict(
        sequence=sequence,
        source_case=case_key,
        previous_intent_sha256=previous,
        feature_sha256=features.models.trial.digest(core.encoded(row)),
        prediction_performed=performed,
        prediction_sha256=features.models.trial.digest(core.encoded(prediction))
        if performed
        else None,
        feature_started_replay_ns=fstart,
        feature_completed_replay_ns=fend,
        prediction_started_replay_ns=pstart,
        prediction_completed_replay_ns=pend,
    )
    raw = line(intent)
    cstart = clock.tick()
    sink.commit(raw)
    cend = clock.tick()
    receipt = dict(
        sequence=sequence,
        intent_sha256=models.trial.digest(raw),
        commit_started_replay_ns=cstart,
        commit_ack_replay_ns=cend,
    )
    return intent, receipt


def bindings():
    return {
        **features.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
        str((features.PUBLICATION / "checksums.json").relative_to(core.ROOT)): core.sha(
            features.PUBLICATION / "checksums.json"
        ),
        str((models.PUBLICATION / "origin/model.json").relative_to(core.ROOT)): core.sha(
            models.PUBLICATION / "origin/model.json"
        ),
    }


def cases():
    features.verify(features.PUBLICATION)
    return [
        (day + "/" + record["row"]["opportunity_id"], record)
        for day in features.source.DAYS
        for record in (
            core.strict_json(raw)
            for raw in (features.PUBLICATION / (day + "-witness.jsonl")).read_bytes().splitlines()
        )
    ]


def model():
    summary = core.strict_json((models.PUBLICATION / "demonstration.json").read_bytes())
    frozen = models.verify_model(
        models.trial.execution.read(
            models.PUBLICATION / "origin/model.json", models.trial.MAX_BYTES
        ),
        summary["model_id"],
    )
    require(frozen["payload"]["request"]["evidence_kind"] == "synthetic")
    return frozen


def predict(row, frozen):
    x = models.inputs(row)
    return {
        name: models.forecast(frozen["payload"]["coefficients"][name], x[:d])
        for name, d in (("baseline", 3), ("candidate", 4))
    }


def clock_description():
    info = time.get_clock_info("monotonic")
    return dict(
        domain="CURRENT_PROCESS_REPLAY_MONOTONIC_NS",
        implementation=info.implementation,
        monotonic=info.monotonic,
        adjustable=info.adjustable,
        nominal_resolution_ns=max(1, int(round(info.resolution * 1e9))),
        historical_writer_clock_alignment_established=False,
        independently_authenticated=False,
    )


def runtime():
    return dict(
        python_implementation=platform.python_implementation(),
        python_version=list(sys.version_info[:3]),
        os_name=os.name,
    )


def metrics(intent, receipt):
    points = [
        intent[k]
        for k in (
            "feature_started_replay_ns",
            "feature_completed_replay_ns",
            "prediction_started_replay_ns",
            "prediction_completed_replay_ns",
        )
    ] + [receipt[k] for k in ("commit_started_replay_ns", "commit_ack_replay_ns")]
    require(all(integer(a) <= integer(b) for a, b in zip(points, points[1:])))
    a, b, c, d, e, f = points
    return dict(
        feature_ns=b - a,
        prediction_ns=d - c,
        journal_commit_ns=f - e,
        other_ns=(c - b) + (e - d),
        cycle_ns=f - a,
        compute_budget_exceeded=f - a > BUDGET_NS,
    )


def distribution(values):
    ordered = sorted(values)
    require(bool(ordered) and all(type(x) is int and x >= 0 for x in ordered))

    def rank(p):
        return ordered[(p * len(ordered) + 99) // 100 - 1]

    return dict(
        count=len(ordered),
        minimum_ns=ordered[0],
        p50_ns=rank(50),
        p95_ns=rank(95),
        p99_ns=rank(99),
        maximum_ns=ordered[-1],
        total_ns=sum(ordered),
    )


def summary(protocol, observations, intents, receipts):
    require(len(intents) == len(receipts) == 390)
    values = [metrics(a, b) for a, b in zip(intents, receipts, strict=True)]
    return dict(
        kind="OBSERVED_OFFLINE_COMPUTE_TIMING_V1",
        status="ENGINEERING_TIMING_ONLY",
        workload="retained feature arithmetic + both synthetic-model forecasts + local intent fsync",
        model_id=protocol["model_id"],
        clock=observations["clock"],
        reported_runtime=observations["runtime"],
        cycles=len(values),
        skipped_predictions=sum(not r["prediction_performed"] for r in intents),
        illustrative_budget_ns=BUDGET_NS,
        cycles_exceeding_budget=sum(v["compute_budget_exceeded"] for v in values),
        stages={s: distribution([v[s] for v in values]) for s in STAGES},
        setup_source_verification_ns=observations["source_ready_replay_ns"]
        - observations["source_started_replay_ns"],
        setup_model_integrity_refit_ns=observations["model_ready_replay_ns"]
        - observations["model_started_replay_ns"],
        session_elapsed_ns=observations["session_ended_replay_ns"]
        - observations["session_started_replay_ns"],
        source_and_methods=protocol["bindings"],
        historical_delivery_times_filled=False,
        live_feature_delivery_observed=False,
        live_forecast_delivery_observed=False,
        host_qualified=False,
        independent_clock_authentication=False,
        new_models_trained=False,
        frozen_synthetic_model_refit_for_integrity=True,
        strategies_scored=False,
        new_market_observations=0,
        account_actions_performed=0,
        research_advancement_authorized=False,
        deployment_authorized=False,
        limitations=list(LIMITS),
    )


def render(r):
    headers = ["Measured stage", "p50 ms", "p95 ms", "p99 ms", "Maximum ms"]
    rows = [
        [s, *[f"{v[k] / 1e6:.3f}" for k in ("p50_ns", "p95_ns", "p99_ns", "maximum_ns")]]
        for s, v in r["stages"].items()
    ]
    intro = f"{r['cycles']} offline cycles; {r['cycles_exceeding_budget']} exceed the illustrative {BUDGET_NS / 1e6:.0f} ms compute budget. Every cycle is retained. This is not a trading deadline or a host qualification screen."
    setup = f"Source verification: {r['setup_source_verification_ns'] / 1e6:.3f} ms; synthetic model integrity refit: {r['setup_model_integrity_refit_ns'] / 1e6:.3f} ms; whole session: {r['session_elapsed_ns'] / 1e6:.3f} ms. Setup is outside per-cycle percentiles."
    md = (
        "# Observed offline computation timing\n\n**Engineering timing only. Historical delivery times remain unknown.**\n\n"
        + intro
        + "\n\n"
        + setup
        + "\n\n"
    )
    md += (
        "| "
        + " | ".join(headers)
        + " |\n|"
        + "---|" * len(headers)
        + "\n"
        + "".join("| " + " | ".join(row) + " |\n" for row in rows)
    )
    md += (
        "\nNearest-rank descriptive percentiles; current replay monotonic clock, not the original writer timeline. No live processing or network latency is measured.\n\n"
        + "\n".join("- " + v for v in LIMITS)
        + "\n"
    )
    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Observed offline compute timing</title><style>'
        + models.trial.STYLE
        + "</style><h1>Observed offline computation timing</h1><p><strong>Engineering timing only. Historical delivery times remain unknown.</strong></p><p>"
        + escape(intro)
        + "</p><p>"
        + escape(setup)
        + '</p><div class="scroll" tabindex="0"><table><thead><tr>'
        + "".join("<th>" + escape(v) + "</th>" for v in headers)
        + "</tr></thead><tbody>"
    )
    page += (
        "".join(
            "<tr>" + "".join("<td>" + escape(v) + "</td>" for v in row) + "</tr>" for row in rows
        )
        + "</tbody></table></div><p>Nearest-rank descriptive percentiles. Current replay time is not historical delivery time, live latency or a clock qualification.</p><ul>"
        + "".join("<li>" + escape(v) + "</li>" for v in LIMITS)
        + "</ul></html>"
    )
    return md, page


def record(out):
    out = Path(out)
    require(not out.exists())
    out.mkdir(parents=True, mode=0o700)
    clock = Clock()
    began = clock.tick()
    source_started = clock.tick()
    workload = cases()
    source_ready = clock.tick()
    model_started = clock.tick()
    frozen = model()
    model_ready = clock.tick()
    protocol = dict(
        kind="FIXED_OFFLINE_TIMING_WORKLOAD_V1",
        model_id=frozen["model_id"],
        bindings=bindings(),
        illustrative_budget_ns=BUDGET_NS,
        source_clock_alignment_authorized=False,
        host_qualification_authorized=False,
    )
    core.save(out / "protocol.json", protocol)
    intents, receipts = [], []
    previous = ZERO
    with (
        (out / "intents.jsonl").open("xb") as stream,
        (out / "receipts.jsonl").open("xb") as acknowledgements,
    ):
        sink = IntentSink(stream)
        for index, (key, witness) in enumerate(workload):

            def feature_fn(w=witness):
                return features.feature_row(int(w["row"]["decision_time_ms"]), w["source_quotes"])

            intent, receipt = measure_cycle(
                index, key, previous, feature_fn, lambda row: predict(row, frozen), sink, clock
            )
            acknowledgements.write(line(receipt))
            intents.append(intent)
            receipts.append(receipt)
            previous = receipt["intent_sha256"]
        acknowledgements.flush()
        os.fsync(acknowledgements.fileno())
    ended = clock.tick()
    require(protocol["bindings"] == bindings())
    observations = dict(
        kind="LOCAL_REPLAY_CLOCK_OBSERVATIONS_V1",
        clock=clock_description(),
        runtime=runtime(),
        session_started_replay_ns=began,
        source_started_replay_ns=source_started,
        source_ready_replay_ns=source_ready,
        model_started_replay_ns=model_started,
        model_ready_replay_ns=model_ready,
        session_ended_replay_ns=ended,
    )
    core.save(out / "observations.json", observations)
    r = summary(protocol, observations, intents, receipts)
    core.save(out / "result.json", r)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    # Completion marker is written only after both logs and the recorded receipt exist.
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    require(design_restore.equivalent(verify(out), r))
    return r


def verify(out):
    out = Path(out)
    names = {
        "protocol.json",
        "observations.json",
        "intents.jsonl",
        "receipts.jsonl",
        "result.json",
        "README.md",
        "report.html",
    }
    require(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()} == names | {"checksums.json"}
    )
    raw = {
        name: models.trial.execution.read(out / name, 8000000)
        for name in names | {"checksums.json"}
    }
    require(
        core.strict_json(raw["checksums.json"])
        == {name: models.trial.digest(raw[name]) for name in names}
    )
    p = core.strict_json(raw["protocol.json"])
    frozen = model()
    require(
        design_restore.equivalent(
            p,
            dict(
                kind="FIXED_OFFLINE_TIMING_WORKLOAD_V1",
                model_id=frozen["model_id"],
                bindings=bindings(),
                illustrative_budget_ns=BUDGET_NS,
                source_clock_alignment_authorized=False,
                host_qualification_authorized=False,
            ),
        )
    )
    require(type(p["illustrative_budget_ns"]) is int)
    o = core.strict_json(raw["observations.json"])
    time_keys = (
        "session_started_replay_ns",
        "source_started_replay_ns",
        "source_ready_replay_ns",
        "model_started_replay_ns",
        "model_ready_replay_ns",
        "session_ended_replay_ns",
    )
    require(
        set(o) == set(time_keys) | {"kind", "clock", "runtime"}
        and o["kind"] == "LOCAL_REPLAY_CLOCK_OBSERVATIONS_V1"
    )
    require(all(integer(o[a]) <= integer(o[b]) for a, b in zip(time_keys, time_keys[1:])))
    c = o["clock"]
    require(
        type(c) is dict
        and set(c)
        == {
            "domain",
            "implementation",
            "monotonic",
            "adjustable",
            "nominal_resolution_ns",
            "historical_writer_clock_alignment_established",
            "independently_authenticated",
        }
    )
    require(
        c["domain"] == "CURRENT_PROCESS_REPLAY_MONOTONIC_NS"
        and c["monotonic"] is True
        and c["adjustable"] is False
        and c["historical_writer_clock_alignment_established"] is False
        and c["independently_authenticated"] is False
    )
    require(
        type(c["implementation"]) is str
        and 0 < len(c["implementation"]) <= 200
        and integer(c["nominal_resolution_ns"]) > 0
    )
    env = o["runtime"]
    require(
        type(env) is dict and set(env) == {"python_implementation", "python_version", "os_name"}
    )
    require(
        all(
            type(env[k]) is str and 0 < len(env[k]) <= 100
            for k in ("python_implementation", "os_name")
        )
        and type(env["python_version"]) is list
        and len(env["python_version"]) == 3
        and all(type(v) is int and 0 <= v <= 1000 for v in env["python_version"])
    )
    inputs = cases()
    ilines = raw["intents.jsonl"].splitlines(keepends=True)
    alines = raw["receipts.jsonl"].splitlines(keepends=True)
    require(len(ilines) == len(alines) == len(inputs) == 390)
    intents, receipts = [], []
    previous = ZERO
    last = o["model_ready_replay_ns"]
    for i, ((key, w), ir, ar) in enumerate(zip(inputs, ilines, alines, strict=True)):
        intent, ack = core.strict_json(ir), core.strict_json(ar)
        require(line(intent) == ir and line(ack) == ar)
        require(
            set(intent)
            == {
                "sequence",
                "source_case",
                "previous_intent_sha256",
                "feature_sha256",
                "prediction_performed",
                "prediction_sha256",
                "feature_started_replay_ns",
                "feature_completed_replay_ns",
                "prediction_started_replay_ns",
                "prediction_completed_replay_ns",
            }
        )
        require(
            set(ack)
            == {"sequence", "intent_sha256", "commit_started_replay_ns", "commit_ack_replay_ns"}
        )
        require(
            type(intent["sequence"]) is int
            and type(ack["sequence"]) is int
            and intent["sequence"] == ack["sequence"] == i
        )
        require(
            intent["source_case"] == key
            and intent["previous_intent_sha256"] == previous
            and ack["intent_sha256"] == models.trial.digest(ir)
        )
        row = features.feature_row(int(w["row"]["decision_time_ms"]), w["source_quotes"])
        performed = row["decision_status"] == "AVAILABLE"
        require(
            intent["feature_sha256"] == models.trial.digest(core.encoded(row))
            and intent["prediction_performed"] is performed
        )
        require(
            intent["prediction_sha256"]
            == (models.trial.digest(core.encoded(predict(row, frozen))) if performed else None)
        )
        metrics(intent, ack)
        require(
            last
            <= intent["feature_started_replay_ns"]
            <= ack["commit_ack_replay_ns"]
            <= o["session_ended_replay_ns"]
        )
        last = ack["commit_ack_replay_ns"]
        previous = ack["intent_sha256"]
        intents.append(intent)
        receipts.append(ack)
    r = summary(p, o, intents, receipts)
    require(design_restore.equivalent(core.strict_json(raw["result.json"]), r))
    md, page = render(r)
    require(raw["README.md"].decode() == md and raw["report.html"].decode() == page)
    return r


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("record", "verify"))
    parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        (record if a.mode == "record" else verify)(a.out)
        print(
            "OFFLINE_COMPUTE_TIMING_RECEIPT_VERIFIED; local engineering observations, not historical delivery or live qualification."
        )
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        RecursionError,
        UnicodeError,
    ):
        print(
            "BLOCKED_COMPUTE_TIMING: complete source-bound logs, ordered observations and commit acknowledgements required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

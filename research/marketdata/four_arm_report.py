"""Offline exact replay of a four-worker synthetic engineering qualification."""

from collections import Counter
from hashlib import sha256
from pathlib import Path

from research.marketdata import four_arm_capture as capture, four_arm_audit as audit

PUBLICATION = capture.PUBLICATION
STATUS = "SYNTHETIC_REPLAY_VERIFIED_NOT_LIVE_QUALIFIED"


def methods():
    root = Path(__file__).resolve().parents[2]
    return {
        **capture.methods(),
        **{
            str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), Path(audit.__file__))
        },
    }


def evaluate(source):
    inputs = audit.load(source / "inputs.json")
    inputs["renewals"] = {int(k): v for k, v in inputs["renewals"].items()}
    outputs, counts, phases, feedback = {}, {}, {}, {}
    for arm in capture.POLICIES:
        events, values, controls, state, phase, rollback, _ = audit.worker(source, arm, **inputs)
        capture.check(state["outcome"] == "COMPLETED" and len(controls) == 2 and len(phase) == 1)
        outputs[arm] = values
        counts[arm] = dict(sorted(Counter(e["status"] for e in events).items()))
        phases[arm] = phase
        feedback[arm] = rollback
    capture.check(all(v == outputs["frozen"] for v in outputs.values()))
    return dict(
        status=STATUS,
        qualification="Recorded native book bytes with synthetic clocks, source controls and dispatch; actual worker loop then independent event replay. Parent network/process orchestration not live-qualified.",
        slots_per_arm=1200,
        observer_decisions=4800,
        post_slots_per_arm=600,
        native_frames_per_arm=len(outputs["frozen"]),
        exact_feature_parity=True,
        status_counts=counts,
        phase_controls=phases,
        deadline_feedback=feedback,
        new_market_sessions=0,
        prospective_sessions=0,
        study_started=False,
        capture_ready=False,
        orders_enabled=False,
        empirical_results=None,
        methods=methods(),
    )


def verify(path=PUBLICATION):
    path = Path(path)
    checksums = audit.load(path / "checksums.json")
    actual = {
        str(p.relative_to(path)): sha256(p.read_bytes()).hexdigest()
        for p in path.rglob("*")
        if p.is_file() and p.name != "checksums.json"
    }
    capture.strict_equal(actual, checksums)
    result = evaluate(path / "source")
    capture.strict_equal(result, audit.load(path / "result.json"))
    return result

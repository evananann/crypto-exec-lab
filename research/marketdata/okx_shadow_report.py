"""Recompute the retained local L2 delivery diagnostic without network access."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from research.marketdata import l2, l2_features, okx_shadow as shadow, okx_source as source

PUBLICATION = shadow.PUBLICATION
BINDINGS = Path(__file__).with_name("examples") / "okx-shadow-bindings.json"
BINDINGS_SHA256 = "04a8fc4a93e186abe4ef188894d1ee34118953090d11a7c90ffbb48a164db0df"


def inputs(root):
    shadow.check(root.is_dir() and not root.is_symlink())
    paths = list(root.rglob("*"))
    shadow.check(len(paths) <= 30 and all(not p.is_symlink() for p in paths))
    files = sorted(p for p in paths if p.is_file())
    shadow.check(sum(p.stat().st_size for p in files) <= 10000000)
    return {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in files}


def outputs(out):
    shadow.check(sha256(BINDINGS.read_bytes()).hexdigest() == BINDINGS_SHA256)
    shadow.check(inputs(out / "source") == l2.decode(BINDINGS.read_bytes())["files_sha256"])
    result = shadow.inspect(out / "source/probe")
    base = Path(__file__).resolve().parents[2]
    result.update(
        evidence_kind="observed_engineering_probe",
        source_bindings_sha256=BINDINGS_SHA256,
        methods={
            **source.methods(),
            **{
                str(p.relative_to(base)): sha256(p.read_bytes()).hexdigest()
                for p in (
                    Path(__file__),
                    Path(shadow.__file__),
                    Path(l2_features.__file__),
                    BINDINGS,
                )
            },
        },
        earlier_preflight_attempts=[
            dict(
                attempt=1,
                outcome="BLOCKED_BEFORE_CALENDAR",
                original_console_retained=True,
                error_cause_independently_established=False,
            ),
            dict(
                attempt=2,
                outcome="HTTP_403_BEFORE_CALENDAR",
                original_response_retained=False,
                diagnostic_note_retrospectively_transcribed=True,
            ),
        ],
        interpretation="Six of 200 scheduled slots were READY in one inspected ten-second local engineering probe. No timing limit was retuned after observing the result. This is not a fill rate, win rate, session qualification or economic conclusion.",
    )
    lines = [
        "# Measured local L2 feature delivery",
        "",
        "**Engineering evidence only; no orders or financial outcomes.**",
        "",
        "The probe retained every one of 200 scheduled slots, 91 public frames and 90 feature computations. It used a 50 ms calendar, a 5 ms lateness limit and a 20 ms receipt-to-decision freshness limit fixed before this capture.",
        "",
        "| Decision status | Slots |",
        "|---|---:|",
    ]
    lines += [
        f"| {status} | {count} |" for status, count in result["decision_status_counts"].items()
    ]
    lines += [
        "",
        "Only 6/200 slots were READY. Stale, late and initially unavailable inputs remain in the denominator. This fraction describes this software observer and schedule, not an exchange fill or win rate.",
        "",
        "L1/L5/L10 imbalance and microprice use exact BTC-normalized book arithmetic. Each feature completion and selection start/finish is recorded on one local monotonic clock. Selection never uses a feature completed at or after its start; late completion and stale-at-finish both invalidate selection. Heartbeats never refresh feature age.",
        "",
        "Two earlier preflight failures remain under source/preflight. The first has its original generic blocked console; the second has a clearly marked retrospective HTTP 403 diagnostic transcription, not a retained response. Neither started a decision calendar. The completed probe reused the existing collector's explicit public User-Agent.",
        "",
        "NTP diagnostics were available in zero of two samples. No UTC accuracy, NIC timestamp, one-way latency, cross-venue delivery, persistent host, maker fill, independent holdout or alpha is established. The source and code hashes were bound after inspection, not as a preregistered financial trial.",
        "",
        "The consumer runs sequentially alongside capture and journal writes; those costs affect observed freshness and missed slots. Computation completion excludes later journal serialization. All decisions are NO_ORDER. No live/deployment permission follows from READY.",
        "",
    ]
    return {"result.json": source.encoded(result), "README.md": "\n".join(lines).encode()}


def write(out):
    out = Path(out)
    shadow.check(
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
    (out / "checksums.json").write_bytes(source.encoded(checks))


def verify(out):
    out = Path(out)
    shadow.check(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()}
        == {"source", "result.json", "README.md", "checksums.json"}
    )
    shadow.check(all(not p.is_symlink() for p in out.rglob("*")))
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file() and p.name != "checksums.json"
    }
    shadow.check(checks == l2.decode((out / "checksums.json").read_bytes()))
    expected = outputs(out)
    shadow.check(all((out / name).read_bytes() == body for name, body in expected.items()))
    return json.loads(expected["result.json"])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("write", "verify"))
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)
    try:
        if args.mode == "write":
            write(args.out)
        else:
            verify(args.out)
        print(
            "VERIFIED_OKX_FEATURE_DELIVERY: all 200 slots retained; 6 READY; timing and arithmetic reproduced; no orders or qualification."
        )
        return 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        ArithmeticError,
        RecursionError,
        UnicodeError,
        StopIteration,
    ):
        print(
            "BLOCKED_OKX_FEATURE_DELIVERY_REPORT: original inputs, timing or output did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

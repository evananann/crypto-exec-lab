"""Exact-state REST/WebSocket book checks; unknown alignment is never a pass."""

import argparse
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path
import re
import threading
import time
from urllib.request import Request, urlopen

from research.marketdata import l2, okx_books as native, okx_source as source

PLAN = Path(__file__).with_name("examples") / "okx-reference-plan.json"
PLAN_SHA256 = "2d9b34bae17a526b1dcbfccd446e6e2a68feecddd1947e09ab01ccef35de113f"
BINDINGS = Path(__file__).with_name("examples") / "okx-reference-bindings.json"
BINDINGS_SHA256 = "d22652f51556f4ad56cf9ad930b3bb76a02a10e35ecd38cd92c74ea506b36d9d"
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/okx_reference_validation_v1"
MAX_BYTES = 12000000
MAX_FILES = 40
MAX_INDEXED_LEVELS = 400000
ROOT_NAMES = {
    "candidate",
    "references",
    "plan.json",
    "reference-runtime.json",
    "reference-requests.json",
}


def check(ok):
    if not ok:
        raise ValueError("Exact-state OKX reference validation did not verify")


def plan():
    check(sha256(PLAN.read_bytes()).hexdigest() == PLAN_SHA256)
    return l2.decode(PLAN.read_bytes())


def fingerprint(root):
    root = Path(root)
    check(
        root.is_dir() and not root.is_symlink() and {p.name for p in root.iterdir()} == ROOT_NAMES
    )
    paths = list(root.rglob("*"))
    check(all(not p.is_symlink() for p in paths))
    files = sorted(p for p in paths if p.is_file())
    check(0 < len(files) <= MAX_FILES and sum(p.stat().st_size for p in files) <= MAX_BYTES)
    result = {}
    total = 0
    for p in files:
        with p.open("rb") as stream:
            body = stream.read(MAX_BYTES + 1)
        total += len(body)
        check(total <= MAX_BYTES)
        result[str(p.relative_to(root))] = sha256(body).hexdigest()
    return result


def number(value, positive=False):
    check(
        type(value) is str
        and 0 < len(value) <= 48
        and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value) is not None
    )
    value = F(value)
    check(value >= 0 and (not positive or value > 0))
    return value


def snapshot(body, ctval):
    value = source.capture.strict_json(body)
    check(
        type(value) is dict
        and set(value) == {"code", "msg", "data"}
        and value["code"] == "0"
        and len(value["data"]) == 1
    )
    row = value["data"][0]
    check(type(row) is dict and set(row) == {"asks", "bids", "ts", "seqId"})
    seq = l2.integer(row["seqId"])
    native.unsigned_text(row["ts"])
    sides = {}
    for role in ["bids", "asks"]:
        check(type(row[role]) is list and 0 < len(row[role]) <= 400)
        values = []
        for level in row[role]:
            check(type(level) is list and len(level) == 4 and level[2] == "0")
            native.unsigned_text(level[3])
            values.append((number(level[0], True), number(level[1], True) * ctval))
        check(len({p for p, q in values}) == len(values))
        sides[role] = tuple(sorted(values, reverse=role == "bids"))
    check(sides["bids"][0][0] < sides["asks"][0][0])
    return dict(sequence=seq, publisher_ts_ms=row["ts"], **sides)


def candidate_index(candidate):
    rows = candidate["native_replay"]["records"]
    if candidate["native_replay"]["counts"]["REJECTED"]:
        return None
    first = next(r["normalized_event"] for r in rows if r["normalized_event"] is not None)
    book = l2.L2Book("okx", "BTC-USDT-SWAP", first["clock_id"])
    epoch = -1
    index = {}
    budget = 0
    for row in rows:
        event = row["normalized_event"]
        if row["status"] in ("APPLIED", "SEQUENCE_ONLY") and row["sequence_reset"]:
            epoch += 1
        if event is not None:
            if event["kind"] == "snapshot":
                epoch += 1
            check(book.apply(event).status == "APPLIED")
        view = book.view(cutoff_ns=2**63 - 1, max_age_ns=2**63 - 1)
        check(view is not None and type(row["native_sequence"]) is int)
        bids = tuple((F(p), F(q)) for p, q in view.bids[:400])
        asks = tuple((F(p), F(q)) for p, q in view.asks[:400])
        group = index.setdefault(row["native_sequence"], [])
        found = next(
            (v for v in group if (v["epoch"], v["bids"], v["asks"]) == (epoch, bids, asks)), None
        )
        if found is None:
            budget += len(bids) + len(asks)
            check(budget <= MAX_INDEXED_LEVELS)
            group.append(
                dict(
                    epoch=epoch,
                    bids=bids,
                    asks=asks,
                    source_event_ids=[row["event_id"]],
                    publisher_ts_ms=row["exchange_ts_ms"],
                )
            )
        else:
            found["source_event_ids"].append(row["event_id"])
    return index


def paired_state(reference, index):
    if index is None:
        return dict(status="CANDIDATE_PROTOCOL_REJECTED", depths={})
    group = index.get(reference["sequence"], [])
    if not group:
        return dict(status="UNMATCHED_SEQUENCE", depths={})
    if len(group) != 1:
        return dict(status="AMBIGUOUS_SEQUENCE", depths={})
    candidate = group[0]
    depths = {}
    for depth in plan()["depths"]:
        if any(len(v[side]) < depth for v in (candidate, reference) for side in ("bids", "asks")):
            depths[str(depth)] = dict(
                status="INSUFFICIENT_DEPTH", different_levels=None, examples=[]
            )
            continue
        differences = []
        for side in ("bids", "asks"):
            for i, (left, right) in enumerate(
                zip(candidate[side][:depth], reference[side][:depth], strict=True)
            ):
                if left != right:
                    differences.append(
                        dict(
                            side=side,
                            level_1based=i + 1,
                            candidate=[str(x) for x in left],
                            reference=[str(x) for x in right],
                        )
                    )
        depths[str(depth)] = dict(
            status="MISMATCH" if differences else "EXACT_AGREEMENT",
            different_levels=len(differences),
            examples=differences[:8],
        )
    status = (
        "STATE_MISMATCH"
        if any(v["status"] == "MISMATCH" for v in depths.values())
        else "DEPTH_INCOMPLETE"
        if any(v["status"] == "INSUFFICIENT_DEPTH" for v in depths.values())
        else "EXACT_AGREEMENT"
    )
    return dict(
        status=status,
        depths=depths,
        candidate_epoch=candidate["epoch"],
        candidate_source_event_ids=candidate["source_event_ids"],
        candidate_publisher_ts_ms=candidate["publisher_ts_ms"],
    )


def inspect(root):
    recipe = plan()
    root = Path(root)
    before = fingerprint(root)
    check((root / "plan.json").read_bytes() == PLAN.read_bytes())
    candidate = source.inspect(root / "candidate")
    runtime = l2.decode((root / "reference-runtime.json").read_bytes())
    check(
        set(runtime)
        == {"anchor_monotonic_ns", "clock_id", "candidate_status", "reference_worker_stopped"}
    )
    check(
        runtime["candidate_status"] == "COMPLETED" and runtime["reference_worker_stopped"] is True
    )
    anchor = l2.integer(runtime["anchor_monotonic_ns"])
    env = l2.decode((root / "candidate/metadata-envelope.json").read_bytes())
    check(runtime["clock_id"] == env["clock_id"] and env["available_monotonic_ns"] <= anchor)
    meta = l2.decode((root / "candidate/metadata-response.json").read_bytes())
    ctval = number(meta["data"][0]["ctVal"], True)
    attempts = l2.decode((root / "reference-requests.json").read_bytes())
    check(type(attempts) is list and len(attempts) == len(recipe["request_offsets_ns"]))
    index = candidate_index(candidate)
    rows = []
    body_paths = set()
    required = {
        "slot",
        "scheduled_ns",
        "request_started_ns",
        "response_received_ns",
        "available_ns",
        "http_status",
        "status",
        "body_file",
        "body_sha256",
    }
    for i, row in enumerate(attempts):
        check(type(row) is dict and set(row) in (required, required | {"error_class"}))
        check(
            type(row["slot"]) is int
            and row["slot"] == i
            and l2.integer(row["scheduled_ns"]) == anchor + recipe["request_offsets_ns"][i]
        )
        result = dict(
            slot=i,
            request_status=row["status"],
            reference_sequence=None,
            publisher_ts_ms=None,
            depths={},
        )
        if row["status"] in ("HTTP_OK", "OVERSIZE_RESPONSE", "REQUEST_FAILED"):
            started = l2.integer(row["request_started_ns"])
            received = l2.integer(row["response_received_ns"])
            check(
                row["scheduled_ns"]
                <= started
                <= row["scheduled_ns"] + recipe["maximum_lateness_ns"]
                and started <= received
            )
            check(
                env["available_monotonic_ns"] <= started
                and received - env["available_monotonic_ns"] <= source.MAX_METADATA_AGE_NS
            )
            if row["status"] == "REQUEST_FAILED":
                check(
                    row["body_file"] is None
                    and row["body_sha256"] is None
                    and row["available_ns"] is None
                )
                check(
                    type(row.get("error_class")) is str
                    and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", row["error_class"]) is not None
                )
                result["status"] = "REQUEST_FAILED"
            else:
                check(
                    type(row["http_status"]) is int
                    and row["http_status"] == 200
                    and l2.integer(row["available_ns"]) >= received
                )
                name = f"references/slot-{i:02d}.json"
                check(row["body_file"] == name)
                path = root / name
                check(path.is_file() and not path.is_symlink())
                with path.open("rb") as stream:
                    body = stream.read(recipe["maximum_response_bytes"] + 2)
                check(
                    len(body) <= recipe["maximum_response_bytes"] + 1
                    and sha256(body).hexdigest() == row["body_sha256"]
                )
                body_paths.add(path.name)
                if row["status"] == "OVERSIZE_RESPONSE":
                    check(len(body) > recipe["maximum_response_bytes"])
                    result["status"] = "OVERSIZE_RESPONSE"
                else:
                    check(len(body) <= recipe["maximum_response_bytes"])
                    try:
                        reference = snapshot(body, ctval)
                        result.update(
                            reference_sequence=reference["sequence"],
                            publisher_ts_ms=reference["publisher_ts_ms"],
                            **paired_state(reference, index),
                        )
                    except (
                        ValueError,
                        TypeError,
                        KeyError,
                        ArithmeticError,
                        RecursionError,
                        UnicodeError,
                    ):
                        result["status"] = "REFERENCE_RESPONSE_REJECTED"
        else:
            check(row["status"] in ("CAPTURE_UNAVAILABLE", "CAPTURE_ENDED", "LATE_NOT_REQUESTED"))
            check(
                all(
                    row[k] is None
                    for k in (
                        "request_started_ns",
                        "response_received_ns",
                        "available_ns",
                        "http_status",
                        "body_file",
                        "body_sha256",
                    )
                )
            )
            result["status"] = row["status"]
        rows.append(result)
    check({p.name for p in (root / "references").iterdir()} == body_paths)
    depth_summary = {
        str(depth): dict(
            assessed=sum(
                r["depths"].get(str(depth), {}).get("status") in ("EXACT_AGREEMENT", "MISMATCH")
                for r in rows
            ),
            equal=sum(
                r["depths"].get(str(depth), {}).get("status") == "EXACT_AGREEMENT" for r in rows
            ),
            different=sum(
                r["depths"].get(str(depth), {}).get("status") == "MISMATCH" for r in rows
            ),
        )
        for depth in recipe["depths"]
    }
    for values in depth_summary.values():
        values["unavailable"] = len(rows) - values["assessed"]
    exact = sum(r["status"] == "EXACT_AGREEMENT" for r in rows)
    mismatch = sum(r["status"] == "STATE_MISMATCH" for r in rows)
    check(before == fingerprint(root))
    return dict(
        kind="OKX_EXACT_STATE_REFERENCE_DIAGNOSTIC_V1",
        evidence_kind="supplied",
        plan_sha256=PLAN_SHA256,
        source_files_sha256=before,
        candidate_native_frames=candidate["native_book_frames"],
        candidate_native_counts=candidate["native_replay"]["counts"],
        clock_diagnostics=candidate["clock_diagnostics"],
        scheduled_reference_requests=len(rows),
        http_ok=sum(r["request_status"] == "HTTP_OK" for r in rows),
        all_depths_equal_requests=exact,
        mismatched_requests=mismatch,
        unmatched_requests=sum(r["status"] == "UNMATCHED_SEQUENCE" for r in rows),
        ambiguous_requests=sum(r["status"] == "AMBIGUOUS_SEQUENCE" for r in rows),
        distinct_compared_states=len(
            {(r["reference_sequence"], r.get("candidate_epoch")) for r in rows if r["depths"]}
        ),
        depth_summary=depth_summary,
        requests=rows,
        finding="CANDIDATE_PROTOCOL_REJECTED"
        if index is None
        else "SNAPSHOT_DISAGREEMENT_REQUIRES_REVIEW"
        if mismatch
        else "PARTIAL_REFERENCE_AGREEMENT_UNQUALIFIED"
        if exact
        else "NO_COMPLETE_EXACT_STATE_COMPARISON",
        source_authenticity_independently_verified=False,
        clocks_qualified=False,
        unattended_host_qualified=False,
        feature_delivery_observed=False,
        independent_holdout=False,
        statistical_inference_performed=False,
        registered_study_sessions_added=0,
        economic_outcomes_computed=0,
        deployment_authorized=False,
        limitations=[
            "Only exact reported native sequence IDs are eligible. Unmatched requests are unknown comparisons, not automatic proof of packet loss or successful validation.",
            "A sequence ID reused across candidate epochs or distinct states is ambiguous; no nearby timestamp or most favorable state is selected.",
            "REST snapshots are independently requested from the same venue. Both interfaces share captured instrument terms; this is not independent venue authentication or statistical replication.",
            "All scheduled requests and all declared depths remain. Partial agreement cannot validate every candidate state or the unmatched reference states.",
            "Receiver and publisher timestamps are retained but never used to invent exchange-to-client latency. Reference prices never become predecision features.",
            "The probe was an engineering check, not a registered economic experiment. Clock/host qualification, execution calibration and deployment remain withheld.",
        ],
    )


def _references(root, stop, rows, runtime):
    recipe = plan()
    deadline = time.monotonic() + 16
    env = None
    while not stop.is_set() and time.monotonic() < deadline:
        try:
            env = l2.decode((root / "candidate/metadata-envelope.json").read_bytes())
            break
        except (OSError, ValueError):
            stop.wait(0.01)
    anchor = time.monotonic_ns()
    runtime.update(anchor_monotonic_ns=anchor, clock_id=None if env is None else env["clock_id"])
    for i, offset in enumerate(recipe["request_offsets_ns"]):
        scheduled = anchor + offset
        row = dict(
            slot=i,
            scheduled_ns=scheduled,
            request_started_ns=None,
            response_received_ns=None,
            available_ns=None,
            http_status=None,
            status="NOT_REQUESTED",
            body_file=None,
            body_sha256=None,
        )
        if env is None or stop.is_set():
            row["status"] = "CAPTURE_UNAVAILABLE"
        else:
            stop.wait(max(0, (scheduled - time.monotonic_ns()) / 1e9))
            now = time.monotonic_ns()
            if stop.is_set():
                row["status"] = "CAPTURE_ENDED"
            elif now - scheduled > recipe["maximum_lateness_ns"]:
                row["status"] = "LATE_NOT_REQUESTED"
            else:
                row["request_started_ns"] = now
                try:
                    request = Request(
                        recipe["reference_url"],
                        headers={
                            "Accept": "application/json",
                            "User-Agent": "crypto-exec-lab/0.1 (public book reference)",
                        },
                    )
                    with urlopen(request, timeout=recipe["request_timeout_seconds"]) as response:
                        body = response.read(recipe["maximum_response_bytes"] + 1)
                        row["http_status"] = response.status
                    row["response_received_ns"] = time.monotonic_ns()
                    name = f"references/slot-{i:02d}.json"
                    with (root / name).open("xb") as stream:
                        stream.write(body)
                    row.update(
                        body_file=name,
                        body_sha256=sha256(body).hexdigest(),
                        available_ns=time.monotonic_ns(),
                        status="HTTP_OK"
                        if len(body) <= recipe["maximum_response_bytes"]
                        else "OVERSIZE_RESPONSE",
                    )
                except Exception as error:
                    row.update(
                        status="REQUEST_FAILED",
                        error_class=type(error).__name__,
                        response_received_ns=time.monotonic_ns(),
                    )
        rows.append(row)


def capture_probe(root):
    recipe = plan()
    root = Path(root)
    check(not root.exists())
    root.mkdir(parents=True)
    (root / "references").mkdir()
    (root / "plan.json").write_bytes(PLAN.read_bytes())
    stop = threading.Event()
    rows = []
    runtime = {}
    worker = threading.Thread(target=_references, args=(root, stop, rows, runtime), daemon=True)
    worker.start()
    try:
        source.capture_probe(root / "candidate", recipe["candidate_seconds"])
        runtime["candidate_status"] = "COMPLETED"
    except (OSError, RuntimeError, ValueError):
        runtime["candidate_status"] = "STOPPED_WITH_RETAINED_FAULTS"
    finally:
        stop.set()
        worker.join(timeout=2.5)
        runtime["reference_worker_stopped"] = not worker.is_alive()
    (root / "reference-runtime.json").write_bytes(source.encoded(runtime))
    (root / "reference-requests.json").write_bytes(source.encoded(rows))


def methods():
    base = Path(__file__).resolve().parents[2]
    return {
        **source.methods(),
        str(Path(__file__).relative_to(base)): sha256(Path(__file__).read_bytes()).hexdigest(),
        str(PLAN.relative_to(base)): sha256(PLAN.read_bytes()).hexdigest(),
        str(BINDINGS.relative_to(base)): sha256(BINDINGS.read_bytes()).hexdigest(),
    }


def publication(out):
    out = Path(out)
    check(sha256(BINDINGS.read_bytes()).hexdigest() == BINDINGS_SHA256)
    check(fingerprint(out / "source") == l2.decode(BINDINGS.read_bytes())["files_sha256"])
    result = inspect(out / "source")
    result.update(
        evidence_kind="observed_engineering_probe",
        methods=methods(),
        source_bindings_sha256=BINDINGS_SHA256,
    )
    text = "# Exact-state OKX reference snapshot check\n\n**" + result["finding"] + "**\n\n"
    text += f"{result['candidate_native_frames']} WebSocket book frames; {result['scheduled_reference_requests']} scheduled REST requests. {result['all_depths_equal_requests']} requests agreed at every declared depth; {result['unmatched_requests']} had unmatched sequence IDs; {result['mismatched_requests']} disagreed. Unmatched states are not a pass.\n\n"
    text += "| Depth per side | Assessed requests | Exact agreement | Different | Unavailable / unassessed |\n|---|---:|---:|---:|---:|\n"
    for depth, counts in result["depth_summary"].items():
        text += (
            "| "
            + " | ".join(
                [
                    depth,
                    *[str(counts[k]) for k in ("assessed", "equal", "different", "unavailable")],
                ]
            )
            + " |\n"
        )
    text += f"\nNTP diagnostics available: {result['clock_diagnostics']['ntp_available_samples']}/{result['clock_diagnostics']['samples']}. No registered economic session, independent holdout, inference or deployment is authorized.\n\n"
    text += "\n".join("- " + v for v in result["limitations"]) + "\n"
    return {"result.json": source.encoded(result), "README.md": text.encode()}


def write(out):
    out = Path(out)
    check(out.is_dir() and not out.is_symlink() and {p.name for p in out.iterdir()} == {"source"})
    data = publication(out)
    for name, body in data.items():
        with (out / name).open("xb") as stream:
            stream.write(body)
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }
    with (out / "checksums.json").open("xb") as stream:
        stream.write(source.encoded(checks))


def verify(out):
    out = Path(out)
    check(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()}
        == {"source", "result.json", "README.md", "checksums.json"}
    )
    check(all(not p.is_symlink() for p in out.rglob("*")))
    actual = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file() and p != out / "checksums.json"
    }
    check(actual == l2.decode((out / "checksums.json").read_bytes()))
    expected = publication(out)
    check(all((out / name).read_bytes() == body for name, body in expected.items()))
    return json.loads(expected["result.json"])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("capture", "inspect", "write", "verify"))
    p.add_argument("--source", type=Path)
    p.add_argument("--out", type=Path)
    a = p.parse_args(argv)
    try:
        if a.mode in ("capture", "inspect"):
            check(a.source is not None and a.out is None)
            if a.mode == "capture":
                capture_probe(a.source)
            print(json.dumps(inspect(a.source), sort_keys=True, indent=2, allow_nan=False))
        else:
            check(a.out is not None and a.source is None)
            if a.mode == "write":
                write(a.out)
            else:
                verify(a.out)
            print(
                "VERIFIED_OKX_EXACT_REFERENCE: matched native IDs only; every request and depth retained; qualification withheld."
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
        EOFError,
        KeyboardInterrupt,
    ):
        print(
            "BLOCKED_OKX_REFERENCE: source, request calendar, identity or exact-state comparison did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

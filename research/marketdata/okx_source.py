"""Bounded public OKX books capture and original-spool interoperability checks.

This is an engineering probe, not campaign enrollment or host qualification.
"""

import argparse
import base64
import gzip
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import signal
import threading
import time
import zlib
from urllib.request import Request, urlopen
from uuid import uuid4

from cel.ingest.instruments import OKX_INSTRUMENT_URL
from research import continuous_capture as capture
from research.marketdata import l2, okx_books as native

PROFILE = dict(
    feeds=[
        dict(
            name="okx-books",
            url="wss://ws.okx.com:443/ws/v5/public",
            subscribe=[dict(op="subscribe", args=[dict(channel="books", instId="BTC-USDT-SWAP")])],
        )
    ],
    segment_seconds=30,
    maximum_spool_bytes=8000000,
    reserve_free_bytes=100000000,
    maximum_frame_bytes=262144,
    maximum_silence_seconds=15,
    maximum_queue_bytes=2000000,
)
SOURCE_BINDINGS = Path(__file__).with_name("examples") / "okx-source-bindings.json"
SOURCE_BINDINGS_SHA256 = "4eb4ca078569138f587679849f16dc8d65a269b765b0bfe365554ff60149d43a"
SOURCE_LABELS = ("legacy-port8443", "current-port443", "finite-cli-port443")
MAX_FILES = 16
MAX_BYTES = 8000000
MAX_RECORDS = 1000
MAX_METADATA_AGE_NS = 30000000000
ROOT_FILES = {"metadata-response.json", "metadata-envelope.json", "config.json", "spool"}
PUBLICATION = Path(__file__).resolve().parents[2] / "reports/okx_books_interoperability_v1"


def check(ok):
    if not ok:
        raise ValueError("OKX original-spool interoperability did not verify")


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def fingerprint(root):
    root = Path(root)
    check(
        root.is_dir() and not root.is_symlink() and {p.name for p in root.iterdir()} == ROOT_FILES
    )
    paths = []
    for name in sorted(ROOT_FILES - {"spool"}):
        p = root / name
        check(p.is_file() and not p.is_symlink())
        paths.append(p)
    spool = root / "spool"
    check(spool.is_dir() and not spool.is_symlink())
    files = list(spool.iterdir())
    check(0 < len(files) <= MAX_FILES)
    for p in files:
        check(p.is_file() and not p.is_symlink())
        check(
            p.name == ".capture.lock"
            or p.name.endswith((".jsonl.gz", ".manifest.json", ".status.json", ".clock.jsonl"))
        )
        paths.append(p)
    check(sum(p.stat().st_size for p in paths) <= MAX_BYTES)
    return {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}


def bounded_inflation(root):
    total = 0
    try:
        for path in sorted((Path(root) / "spool").glob("*.jsonl.gz")):
            with gzip.open(path, "rb") as stream:
                while True:
                    chunk = stream.read(min(65536, MAX_BYTES + 1 - total))
                    if not chunk:
                        break
                    total += len(chunk)
                    check(total <= MAX_BYTES)
    except (OSError, EOFError, zlib.error):
        raise ValueError("Invalid bounded source compression") from None


def inspect(root):
    root = Path(root)
    before = fingerprint(root)
    check(all((root / n).stat().st_size <= l2.MAX_LINE_BYTES for n in ROOT_FILES - {"spool"}))
    config = l2.decode((root / "config.json").read_bytes())
    expected = json.loads(json.dumps(PROFILE))
    url = config["feeds"][0]["url"]
    check(url in (PROFILE["feeds"][0]["url"], "wss://ws.okx.com:8443/ws/v5/public"))
    expected["feeds"][0]["url"] = url
    check(config == expected)
    bounded_inflation(root)
    integrity = capture.verify_spool(root / "spool")
    check(
        integrity["integrity_state"] == "verified"
        and not integrity["reported_capture_faults"]
        and not integrity["pending_session_status"]
    )
    check(len({s["session_id"] for s in integrity["verified_segments"]}) == 1)
    session = integrity["verified_segments"][0]["session_id"]
    env = l2.decode((root / "metadata-envelope.json").read_bytes())
    check(
        set(env)
        == {
            "clock_id",
            "request_started_monotonic_ns",
            "response_received_monotonic_ns",
            "available_monotonic_ns",
            "url",
            "clock_qualified",
        }
    )
    native.identifier(env["clock_id"])
    stamps = [
        l2.integer(env[k])
        for k in (
            "request_started_monotonic_ns",
            "response_received_monotonic_ns",
            "available_monotonic_ns",
        )
    ]
    check(
        stamps[0] <= stamps[1] <= stamps[2]
        and env["url"] == OKX_INSTRUMENT_URL
        and env["clock_qualified"] is False
    )
    metadata_response = l2.decode((root / "metadata-response.json").read_bytes())
    native.metadata(metadata_response)
    records, controls, openings = [], [], []
    previous_receive = previous_writer = -1
    total = decompressed = 0
    base_fields = {
        "kind",
        "feed",
        "connection_id",
        "receive_monotonic_ns",
        "local_utc_ns",
        "enqueue_monotonic_ns",
        "capture_session_id",
        "writer_start_monotonic_ns",
    }
    for segment in integrity["verified_segments"]:
        with gzip.open(root / "spool" / segment["file"], "rb") as stream:
            while True:
                line = stream.readline(l2.MAX_LINE_BYTES + 1)
                if not line:
                    break
                decompressed += len(line)
                total += 1
                check(decompressed <= MAX_BYTES and total <= MAX_RECORDS)
                row = l2.decode(line)
                check(row["capture_session_id"] == session and row["feed"] == "okx-books")
                native.identifier(row["connection_id"])
                receive, enqueue, writer = [
                    l2.integer(row[k])
                    for k in (
                        "receive_monotonic_ns",
                        "enqueue_monotonic_ns",
                        "writer_start_monotonic_ns",
                    )
                ]
                check(
                    previous_receive <= receive <= enqueue <= writer and writer >= previous_writer
                )
                previous_receive, previous_writer = receive, writer
                source_id = f"{session}:{total}"
                if row["kind"] == "connection_open":
                    check(set(row) == base_fields and not openings)
                    openings.append(row["connection_id"])
                    continue
                check(
                    row["kind"] == "wire"
                    and set(row) == base_fields | {"encoding", "payload"}
                    and row["encoding"] == "base64"
                )
                check(openings == [row["connection_id"]])
                raw = base64.b64decode(row["payload"], validate=True)
                check(len(raw) <= config["maximum_frame_bytes"])
                value = l2.decode(raw)
                check(type(value) is dict)
                if "event" in value:
                    if value["event"] == "subscribe":
                        check(
                            set(value) == {"event", "arg", "connId"}
                            and value["arg"] == {"channel": "books", "instId": "BTC-USDT-SWAP"}
                        )
                        kind = "SUBSCRIPTION_ACKNOWLEDGED"
                    else:
                        check(
                            set(value) == {"event", "code", "msg", "connId"}
                            and value["event"] == "notice"
                            and value["code"] == "64010"
                            and url.endswith(":8443/ws/v5/public")
                        )
                        check(type(value["msg"]) is str and len(value["msg"]) <= 1000)
                        kind = "PORT_8443_RETIREMENT_NOTICE"
                    native.identifier(value["connId"])
                    controls.append(
                        dict(source_event_id=source_id, classification=kind, payload=value)
                    )
                    continue
                check(any(c["classification"] == "SUBSCRIPTION_ACKNOWLEDGED" for c in controls))
                records.append(
                    dict(
                        raw_json=raw.decode(),
                        event_id=source_id,
                        connection_id=row["connection_id"],
                        received_ns=receive,
                        available_ns=writer,
                    )
                )
    check(total == integrity["records"] and len(openings) == 1 and records)
    clock_paths = list((root / "spool").glob("*.clock.jsonl"))
    check(len(clock_paths) == 1 and clock_paths[0].name == f"session-{session}.clock.jsonl")
    clock_rows = [capture.strict_json(line) for line in clock_paths[0].read_bytes().splitlines()]
    check(
        len(clock_rows) >= 2
        and clock_rows[0]["phase"] == "before_session"
        and clock_rows[-1]["phase"] == "after_session"
    )
    check(all(type(r["ntp"]["available"]) is bool for r in clock_rows))
    bundle = dict(
        schema_version="okx-books-replay-v1",
        evidence_kind="supplied",
        clock_id=env["clock_id"],
        metadata_response=metadata_response,
        metadata_available_ns=env["available_monotonic_ns"],
        max_metadata_age_ns=MAX_METADATA_AGE_NS,
        records=records,
    )
    replay = native.replay(bundle)
    check(before == fingerprint(root))
    return dict(
        kind="OKX_ORIGINAL_SPOOL_INTEROPERABILITY_V1",
        status="PROTOCOL_MATCH_SOURCE_UNQUALIFIED"
        if replay["counts"]["REJECTED"] == 0
        else "NATIVE_PROTOCOL_REJECTIONS_RETAINED",
        endpoint=url,
        source_files_sha256=before,
        integrity=integrity,
        raw_records=total,
        connection_events=len(openings),
        control_frames=len(controls),
        native_book_frames=len(records),
        controls=controls,
        observed_receive_span_ns=records[-1]["received_ns"] - records[0]["received_ns"],
        port_retirement_notices=sum(
            c["classification"] == "PORT_8443_RETIREMENT_NOTICE" for c in controls
        ),
        clock_diagnostics=dict(
            samples=len(clock_rows),
            ntp_available_samples=sum(r["ntp"]["available"] for r in clock_rows),
        ),
        native_replay=replay,
        metadata_age_budget_ns=MAX_METADATA_AGE_NS,
        admitted_time_semantics="Original collector writer-start monotonic admission; not observed feature-computation completion or a strategy decision.",
        source_authenticity_independently_verified=False,
        clocks_qualified=False,
        unattended_host_qualified=False,
        independent_holdout=False,
        registered_study_sessions_added=0,
        economic_outcomes_computed=0,
        deployment_authorized=False,
    )


def capture_probe(root, seconds=10):
    check(type(seconds) in (int, float) and math.isfinite(seconds) and 1 <= seconds <= 20)
    root = Path(root)
    check(not root.exists())
    root.mkdir(parents=True)
    request = Request(
        OKX_INSTRUMENT_URL,
        headers={
            "Accept": "application/json",
            "User-Agent": "crypto-exec-lab/0.1 (public instrument research)",
        },
    )
    started = time.monotonic_ns()
    with urlopen(request, timeout=15) as response:
        raw = response.read(1000001)
    received = time.monotonic_ns()
    with (root / "metadata-response.json").open("xb") as stream:
        stream.write(raw)
    envelope = dict(
        clock_id="native-smoke-" + uuid4().hex,
        request_started_monotonic_ns=started,
        response_received_monotonic_ns=received,
        available_monotonic_ns=time.monotonic_ns(),
        url=OKX_INSTRUMENT_URL,
        clock_qualified=False,
    )
    for name, value in [("metadata-envelope.json", envelope), ("config.json", PROFILE)]:
        with (root / name).open("xb") as stream:
            stream.write(encoded(value))
    check(0 < len(raw) <= 1000000)
    native.metadata(l2.decode(raw))
    timer = threading.Timer(seconds, lambda: os.kill(os.getpid(), signal.SIGINT))
    try:
        timer.start()
        capture.run(PROFILE, root / "spool", queue_size=128)
    finally:
        timer.cancel()


def methods():
    paths = [
        Path(__file__),
        SOURCE_BINDINGS,
        Path(native.__file__),
        Path(l2.__file__),
        Path(capture.__file__),
        Path(capture.__file__).with_name("clock_telemetry.py"),
    ]
    base = Path(__file__).resolve().parents[2]
    return {str(p.relative_to(base)): sha256(p.read_bytes()).hexdigest() for p in paths}


def comparison(sources):
    rows = {label: inspect(path) for label, path in sources.items()}
    return dict(
        kind="OKX_BOOKS_OBSERVED_INTEROPERABILITY_COMPARISON_V1",
        sources=rows,
        methods=methods(),
        native_book_frames=sum(r["native_book_frames"] for r in rows.values()),
        raw_records=sum(r["raw_records"] for r in rows.values()),
        clock_samples=sum(r["clock_diagnostics"]["samples"] for r in rows.values()),
        ntp_available_samples=sum(
            r["clock_diagnostics"]["ntp_available_samples"] for r in rows.values()
        ),
        finding="PROTOCOL_MATCH_WITH_CLOCK_QUALIFICATION_WITHHELD"
        if all(r["status"] == "PROTOCOL_MATCH_SOURCE_UNQUALIFIED" for r in rows.values())
        else "NATIVE_SOURCE_MISMATCH_RETAINED",
        clocks_qualified=False,
        unattended_host_qualified=False,
        independent_holdout=False,
        registered_study_sessions_added=0,
        economic_outcomes_computed=0,
        deployment_authorized=False,
        limitations=[
            "Three short inspected engineering probes do not supply independent hypothesis evaluation, paired Binance evidence, execution calibration or adequate sample support.",
            "All raw source, control messages, native rejections and clock diagnostics remain. File hashes show local replay consistency, not authenticated venue history or immutable remote storage.",
            "Receiver/writer timestamps are captured local monotonic observations. NTP availability and relative clock diagnostics do not independently establish UTC accuracy, exchange-time alignment or one-way latency.",
            "The port-8443 retirement notice motivates the explicit 443 capture profile; it does not replace or erase the legacy-port attempt.",
        ],
    )


def render(r):
    text = (
        "# Observed OKX native-book interoperability\n\n**"
        + r["finding"]
        + "**\n\nRetrospective engineering probes only; no registered research session or trading conclusion is added.\n\n| Source | Port | Raw rows | Book frames | Applied | Rejected | Retirement notices | NTP available / samples |\n|---|---:|---:|---:|---:|---:|---:|---:|\n"
    )
    for label, s in sorted(r["sources"].items()):
        port = 8443 if ":8443/" in s["endpoint"] else 443
        c = s["native_replay"]["counts"]
        text += f"| {label} | {port} | {s['raw_records']} | {s['native_book_frames']} | {c['APPLIED']} | {c['REJECTED']} | {s['port_retirement_notices']} | {s['clock_diagnostics']['ntp_available_samples']} / {s['clock_diagnostics']['samples']} |\n"
    text += "\nThe current port-443 profile retains the existing collector's raw-byte spool, queue bounds and clock telemetry. The legacy-port notice remains in its source audit. Native `books` uses the reviewed zero-checksum sequence contract; no CRC, fill or profit result is claimed.\n\n"
    text += "Clock/host qualification, independent holdout, economic inference and deployment remain withheld. Full normalized events, metadata conversion and original source-line IDs are in result.json; original inputs are under sources/.\n\n"
    text += "\n".join("- " + s for s in r["limitations"]) + "\n"
    return text


def publication(out):
    out = Path(out)
    check(sha256(SOURCE_BINDINGS.read_bytes()).hexdigest() == SOURCE_BINDINGS_SHA256)
    bindings = l2.decode(SOURCE_BINDINGS.read_bytes())["sources"]
    sources = {label: out / "sources" / label for label in SOURCE_LABELS}
    check(all(fingerprint(path) == bindings[label] for label, path in sources.items()))
    data = comparison(sources)
    data.update(
        evidence_kind="observed_engineering_probes", source_bindings_sha256=SOURCE_BINDINGS_SHA256
    )
    if data["finding"] == "PROTOCOL_MATCH_WITH_CLOCK_QUALIFICATION_WITHHELD":
        data["finding"] = "OBSERVED_PROTOCOL_MATCH_WITH_CLOCK_QUALIFICATION_WITHHELD"
    return {"result.json": encoded(data), "README.md": render(data).encode()}


def write(out):
    out = Path(out)
    check(out.is_dir() and not out.is_symlink() and {p.name for p in out.iterdir()} == {"sources"})
    data = publication(out)
    for name, body in data.items():
        with (out / name).open("xb") as stream:
            stream.write(body)
    checksums = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }
    with (out / "checksums.json").open("xb") as stream:
        stream.write(encoded(checksums))


def verify(out):
    out = Path(out)
    check(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()}
        == {"sources", "result.json", "README.md", "checksums.json"}
    )
    check(
        (out / "sources").is_dir()
        and not (out / "sources").is_symlink()
        and {p.name for p in (out / "sources").iterdir()} == set(SOURCE_LABELS)
    )
    check(all(not p.is_symlink() for p in out.rglob("*")))
    checksums = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file() and p != out / "checksums.json"
    }
    check(l2.decode((out / "checksums.json").read_bytes()) == checksums)
    expected = publication(out)
    check(all((out / n).read_bytes() == body for n, body in expected.items()))
    return json.loads(expected["result.json"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("capture", "inspect", "write", "verify"))
    parser.add_argument("--source", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--seconds", type=float, default=10)
    args = parser.parse_args(argv)
    try:
        if args.mode in ("capture", "inspect"):
            check(args.source is not None and args.out is None)
            if args.mode == "capture":
                capture_probe(args.source, args.seconds)
            print(json.dumps(inspect(args.source), sort_keys=True, indent=2, allow_nan=False))
        else:
            check(args.out is not None and args.source is None)
            if args.mode == "write":
                write(args.out)
            else:
                verify(args.out)
            print(
                "VERIFIED_OKX_ORIGINAL_SPOOL: source bytes and native replay agree; clocks and research qualification withheld."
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
            "BLOCKED_OKX_SOURCE: source integrity, captured clocks, controls or native contract did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

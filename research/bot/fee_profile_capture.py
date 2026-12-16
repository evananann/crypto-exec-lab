"""Bounded GET-only demo fee-profile capture; parsed client responses, not wire logs."""

import argparse
import json
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import time

from research.bot import core
from research.decision_study import okx_demo

LOOKUPS = (
    ("account", "/api/v5/account/config", {}, True),
    (
        "spot_instrument",
        "/api/v5/public/instruments",
        {"instType": "SPOT", "instId": "BTC-USDT"},
        False,
    ),
    (
        "swap_instrument",
        "/api/v5/public/instruments",
        {"instType": "SWAP", "instId": "BTC-USDT-SWAP"},
        False,
    ),
    ("spot_fee", "/api/v5/account/trade-fee", {"instType": "SPOT", "instId": "BTC-USDT"}, True),
    ("swap_fee", "/api/v5/account/trade-fee", {"instType": "SWAP", "instFamily": "BTC-USDT"}, True),
)


class FeeClient(okx_demo.Client):
    allowed_paths = frozenset(okx_demo.ALLOWED | {"/api/v5/account/trade-fee"})


def require(ok):
    if not ok:
        raise ValueError("Fee capture did not verify.")


def methods():
    paths = (Path(__file__), Path(okx_demo.__file__), Path(core.__file__))
    return {str(p.relative_to(core.ROOT)): core.sha(p) for p in paths}


def private_json(path, value):
    raw = core.encoded(value)
    require(len(raw) <= 1_000_000)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def stamp():
    return dict(monotonic_ns=time.monotonic_ns(), wall_time_ns=time.time_ns())


def capture(out, region="eea", client_factory=FeeClient):
    out = Path(out)
    require(region in okx_demo.ORIGINS and not out.is_symlink())
    out = out.resolve()
    require(not out.is_relative_to(core.ROOT) and not out.exists())
    client = client_factory(region)
    require(client.origin == okx_demo.ORIGINS[region])
    out.mkdir(parents=True, mode=0o700)
    source = methods()
    header = dict(
        schema_version=1,
        kind="DEMO_PARSED_FEE_CAPTURE_V1",
        created_at_utc=datetime.now(timezone.utc).isoformat(),
        origin=client.origin,
        region=region,
        lookups=[dict(lookup=k, path=p, params=q, authenticated=a) for k, p, q, a in LOOKUPS],
        methods=source,
        mode="demo",
        transport_request_count=None,
        orders_submitted=0,
        scope="Parsed successful data arrays or sanitized client errors. Authentication headers and full HTTP bodies are not recorded; local hashes and clocks do not authenticate the venue independently.",
    )
    private_json(out / "header.json", header)
    for name in source:
        path = out / "sources" / name
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write((core.ROOT / name).read_bytes())
    records = []
    fault = False
    fd = os.open(out / "events.jsonl", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)

    def append(record):
        record = dict(sequence=len(records), **record)
        raw = (
            json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        ).encode()
        require(len(raw) <= 1_000_000)
        remaining = raw
        while remaining:
            written = os.write(fd, remaining)
            require(written > 0)
            remaining = remaining[written:]
        os.fsync(fd)
        records.append(record)

    try:
        for name, path, params, authenticated in LOOKUPS:
            append(
                dict(
                    record_kind="request",
                    lookup=name,
                    path=path,
                    params=params,
                    authenticated=authenticated,
                    **stamp(),
                )
            )
            try:
                rows = client.get(path, dict(params), private=authenticated)
                require(type(rows) is list and len(rows) <= 100)
                result = dict(status="SUCCESS", rows=rows, api_error_codes=[])
            except okx_demo.DemoError as exc:
                result = dict(
                    status="CLIENT_ERROR",
                    rows=None,
                    api_error_codes=re.findall(r"\b[0-9]{3,6}\b", str(exc)),
                )
            append(dict(record_kind="result", lookup=name, **result, **stamp()))
        require(source == methods())
    except BaseException:
        fault = True
        raise
    finally:
        os.close(fd)
        files = {str(p.relative_to(out)): core.sha(p) for p in out.rglob("*") if p.is_file()}
        private_json(
            out / "manifest.json",
            dict(
                schema_version=1,
                complete=not fault and len(records) == 10,
                capture_fault=fault,
                requests_logged=sum(r["record_kind"] == "request" for r in records),
                results_logged=sum(r["record_kind"] == "result" for r in records),
                files=files,
                orders_submitted=0,
            ),
        )
    return verify(out)


def verify(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    files = {str(p.relative_to(out)): p for p in out.rglob("*") if p.is_file()}
    expected = {"header.json", "events.jsonl", "manifest.json"} | {
        "sources/" + n for n in methods()
    }
    require(
        set(files) == expected
        and all(not p.is_symlink() and p.stat().st_size <= 1_000_000 for p in files.values())
    )
    header = core.strict_json(files["header.json"].read_bytes())
    manifest = core.strict_json(files["manifest.json"].read_bytes())
    require(manifest["files"] == {n: core.sha(p) for n, p in files.items() if n != "manifest.json"})
    require(
        header["methods"] == methods()
        and all(core.sha(out / "sources" / n) == sha for n, sha in header["methods"].items())
    )
    require(
        type(header["schema_version"]) is int
        and header["schema_version"] == 1
        and header["kind"] == "DEMO_PARSED_FEE_CAPTURE_V1"
        and header["mode"] == "demo"
    )
    require(type(manifest["schema_version"]) is int and manifest["schema_version"] == 1)
    require(header["transport_request_count"] is None)
    require(
        header["region"] in okx_demo.ORIGINS
        and header["origin"] == okx_demo.ORIGINS[header["region"]]
    )
    require(
        header["lookups"]
        == [dict(lookup=k, path=p, params=q, authenticated=a) for k, p, q, a in LOOKUPS]
    )
    rows = [core.strict_json(line) for line in files["events.jsonl"].read_bytes().splitlines()]
    require(
        len(rows) == 10
        and manifest["complete"] is True
        and manifest["capture_fault"] is False
        and manifest["requests_logged"] == manifest["results_logged"] == 5
        and header["orders_submitted"] == manifest["orders_submitted"] == 0
    )
    require(
        all(
            type(manifest[k]) is int
            for k in ("requests_logged", "results_logged", "orders_submitted")
        )
        and type(header["orders_submitted"]) is int
    )
    require(all(type(r["sequence"]) is int for r in rows))
    require([r["sequence"] for r in rows] == list(range(10)))
    require(
        all(
            type(r["monotonic_ns"]) is int
            and type(r["wall_time_ns"]) is int
            and r["monotonic_ns"] > 0
            and r["wall_time_ns"] > 0
            for r in rows
        )
    )
    require(all(a["monotonic_ns"] <= b["monotonic_ns"] for a, b in zip(rows, rows[1:])))
    for i, (name, path, params, authenticated) in enumerate(LOOKUPS):
        request, result = rows[2 * i : 2 * i + 2]
        require(
            {k: request[k] for k in ("record_kind", "lookup", "path", "params", "authenticated")}
            == dict(
                record_kind="request",
                lookup=name,
                path=path,
                params=params,
                authenticated=authenticated,
            )
        )
        require(
            result["record_kind"] == "result"
            and result["lookup"] == name
            and result["status"] in ("SUCCESS", "CLIENT_ERROR")
        )
        require(
            type(result["api_error_codes"]) is list
            and all(
                type(c) is str and re.fullmatch("[0-9]{3,6}", c) for c in result["api_error_codes"]
            )
        )
        require(
            type(result["rows"]) is list
            and len(result["rows"]) <= 100
            and not result["api_error_codes"]
            if result["status"] == "SUCCESS"
            else result["rows"] is None
        )
    return dict(header=header, records=rows, manifest=manifest)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("capture", "verify"))
    p.add_argument("--private-out", type=Path, required=True)
    p.add_argument("--region", choices=("eea", "global"), default="eea")
    a = p.parse_args(argv)
    try:
        r = capture(a.private_out, a.region) if a.mode == "capture" else verify(a.private_out)
        print(
            core.encoded(
                dict(
                    status="COMPLETE_GET_ONLY_CAPTURE",
                    lookups={
                        x["lookup"]: x["status"]
                        for x in r["records"]
                        if x["record_kind"] == "result"
                    },
                    orders_submitted=0,
                )
            ).decode()
        )
        return 0
    except Exception:
        print(
            "BLOCKED_FEE_CAPTURE: source or read-only capture did not verify; private details suppressed."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

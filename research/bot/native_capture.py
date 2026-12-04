"""Durable bounded demo HTTP observation; no scheduler or autonomous order logic."""

import base64
from decimal import localcontext
import io
import json
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
import uuid

from research.bot import core, maker_lifecycle as lifecycle, okx_maker_adapter as adapter

LIMIT = 16_000_000
GET_PATHS = {
    "/api/v5/public/time",
    "/api/v5/public/instruments",
    "/api/v5/account/config",
    "/api/v5/trade/order",
    "/api/v5/trade/fills",
    "/api/v5/trade/fills-history",
}
PARAMETERS = {"instId", "instType", "ordId", "clOrdId", "limit", "after", "before", "begin", "end"}
require = lifecycle.require


def body_json(raw):
    try:
        return core.strict_json(raw)
    except (ValueError, RecursionError):
        return None


def private_file(path, body):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())


class BufferedResponse(io.BytesIO):
    def __init__(self, body, original):
        super().__init__(body)
        self.status = original.status
        self.headers = original.headers
        self.url = original.geturl()

    def getcode(self):
        return self.status

    def geturl(self):
        return self.url


class Recorder:
    def __init__(
        self,
        directory,
        backend,
        *,
        origin="https://eea.okx.com",
        clients=(),
        evidence_kind="user_supplied",
        allow_demo_mutations=False,
        max_requests=32,
        clock=time.monotonic_ns,
    ):
        self.directory = Path(directory)
        require(origin in ("https://eea.okx.com", "https://www.okx.com"))
        require(evidence_kind in ("synthetic", "user_supplied"))
        require(
            type(allow_demo_mutations) is bool
            and type(max_requests) is int
            and 0 < max_requests <= 100
        )
        require(len(clients) <= lifecycle.MAX_ORDERS and len(clients) == len(set(clients)))
        require(all(isinstance(c, str) and re.fullmatch(r"[A-Za-z0-9]{1,32}", c) for c in clients))
        if evidence_kind == "user_supplied":
            require(not self.directory.resolve().is_relative_to(core.ROOT))
        self.directory.mkdir(parents=True, mode=0o700, exist_ok=False)
        self.header = dict(
            schema_version=1,
            origin=origin,
            declared_client_ids=list(clients),
            session_id=uuid.uuid4().hex,
            evidence_kind=evidence_kind,
            allow_demo_mutations=allow_demo_mutations,
            max_requests=max_requests,
        )
        private_file(self.directory / "header.json", core.encoded(self.header))
        self.fd = os.open(
            self.directory / "events.jsonl",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND,
            0o600,
        )
        self.backend, self.clock = backend, clock
        self.rows, self.size, self.previous, self.requests, self.mutations = [], 0, -1, 0, 0
        self.failed = self.closed = False
        self.sent_clients, self.gross_requested = set(), lifecycle.number("0")
        self.instrument = None

    def append(self, kind, **fields):
        try:
            now = lifecycle.stamp(self.clock())
            require(now >= self.previous)
            row = dict(record_kind=kind, sequence=len(self.rows) + 1, local_ns=now, **fields)
            raw = json.dumps(row, separators=(",", ":"), allow_nan=False).encode() + b"\n"
            require(self.size + len(raw) <= LIMIT)
            view = memoryview(raw)
            while view:
                written = os.write(self.fd, view)
                require(written > 0)
                view = view[written:]
            os.fsync(self.fd)
            self.rows.append(row)
            self.size += len(raw)
            self.previous = now
            return row
        except (OSError, ValueError):
            self.failed = True
            raise

    def open(self, request, timeout=20):
        require(not self.closed and not self.failed and self.requests < self.header["max_requests"])
        url = urlsplit(request.full_url)
        require(
            url.scheme == "https" and not url.username and not url.password and not url.fragment
        )
        require(url.port in (None, 443) and "https://" + url.hostname == self.header["origin"])
        require(request.get_header("X-simulated-trading") == "1")
        query = parse_qs(url.query, keep_blank_values=True)
        require(set(query) <= PARAMETERS and all(len(v) == 1 for v in query.values()))
        method, path, raw = request.get_method(), url.path, request.data or b""
        require(isinstance(raw, bytes) and len(raw) <= lifecycle.MAX_BYTES)
        if method == "GET":
            require(path in GET_PATHS and not raw)
            if path == "/api/v5/public/instruments":
                require(query == {"instType": ["SWAP"], "instId": ["BTC-USDT-SWAP"]})
        else:
            require(method == "POST" and self.header["allow_demo_mutations"])
            require(path in ("/api/v5/trade/order", "/api/v5/trade/cancel-order") and not query)
            data = body_json(raw)
            require(isinstance(data, dict) and data.get("instId") == "BTC-USDT-SWAP")
            client = data.get("clOrdId")
            require(client in self.header["declared_client_ids"])
            if path == "/api/v5/trade/order":
                require(set(data) <= {"instId", "tdMode", "side", "ordType", "sz", "px", "clOrdId"})
                require(data.get("ordType") == "post_only" and data.get("side") in ("buy", "sell"))
                require(
                    data.get("tdMode") in ("cross", "isolated")
                    and client not in self.sent_clients
                    and self.instrument is not None
                )
                q, p = lifecycle.number(data["sz"], True), lifecycle.number(data["px"], True)
                meta = self.instrument
                require(
                    q % lifecycle.number(meta["lotSz"], True) == 0
                    and p % lifecycle.number(meta["tickSz"], True) == 0
                )
                with localcontext() as context:
                    context.prec = 128
                    notional = (
                        q
                        * p
                        * lifecycle.number(meta["ctVal"], True)
                        * lifecycle.number(meta["ctMult"], True)
                    )
                    require(self.gross_requested + notional <= 25)
                    self.gross_requested += notional
                self.sent_clients.add(client)  # No second dispatch after any ambiguous result.
            else:
                require(set(data) <= {"instId", "clOrdId"} and client in self.sent_clients)
        rid = f"request{self.requests + 1}"
        self.append(
            "request",
            request_id=rid,
            method=method,
            path=path,
            query=query,
            body_base64=base64.b64encode(raw).decode(),
        )
        self.requests += 1
        if method == "POST":
            self.mutations += 1
        try:
            response = self.backend.open(request, timeout=timeout)
        except HTTPError as error:
            try:
                raw_error = error.read(lifecycle.MAX_BYTES + 1)
                require(len(raw_error) <= lifecycle.MAX_BYTES)
                self.append(
                    "response",
                    request_id=rid,
                    http_status=error.code,
                    body_base64=base64.b64encode(raw_error).decode(),
                )
            except (OSError, ValueError):
                self.failed = True
                raise
            raise HTTPError(
                request.full_url, error.code, error.msg, error.hdrs, io.BytesIO(raw_error)
            ) from None
        except (URLError, TimeoutError):
            self.append("transport_fault", request_id=rid, reason="TRANSPORT_UNAVAILABLE")
            raise
        recorded = False
        try:
            raw_response = response.read(lifecycle.MAX_BYTES + 1)
            require(len(raw_response) <= lifecycle.MAX_BYTES)
            self.append(
                "response",
                request_id=rid,
                http_status=response.status,
                body_base64=base64.b64encode(raw_response).decode(),
            )
            recorded = True
            if path == "/api/v5/public/instruments" and response.status == 200:
                payload = body_json(raw_response)
                if (
                    isinstance(payload, dict)
                    and payload.get("code") == "0"
                    and len(payload.get("data", [])) == 1
                ):
                    meta = payload["data"][0]
                    if (
                        meta.get("instId") == "BTC-USDT-SWAP"
                        and meta.get("ctType") == "linear"
                        and meta.get("ctValCcy") == "BTC"
                        and meta.get("settleCcy") == "USDT"
                    ):
                        for name in ("ctVal", "ctMult", "lotSz", "tickSz"):
                            lifecycle.number(meta[name], True)
                        require(self.instrument is None or self.instrument == meta)
                        self.instrument = meta
            return BufferedResponse(raw_response, response)
        except OSError:
            if not recorded and not self.failed:
                self.append("transport_fault", request_id=rid, reason="RESPONSE_BODY_UNAVAILABLE")
            raise
        except (ValueError, KeyError, TypeError):
            self.failed = True
            raise
        finally:
            response.close()

    def close(self):
        require(not self.closed)
        self.closed = True
        os.fsync(self.fd)
        os.close(self.fd)
        source = fold(self.header, self.rows)
        available = source is not None and not self.failed
        if available:
            private_file(self.directory / "capture.json", core.encoded(source))
        inventory = {p.name: core.sha(p) for p in self.directory.iterdir() if p.is_file()}
        manifest = dict(
            schema_version=1,
            files_sha256=inventory,
            recorder_sha256=core.sha(Path(__file__)),
            adapter_sha256=core.sha(Path(adapter.__file__)),
            capture_fault=self.failed,
            native_capture_available=available,
            requests_forwarded=self.requests,
            mutating_transport_calls=self.mutations,
            transport_faults=sum(r["record_kind"] == "transport_fault" for r in self.rows),
        )
        private_file(self.directory / "manifest.json", core.encoded(manifest))
        return manifest


def fold(header, rows):
    requests, events = {}, []
    instrument = None
    received_ns = 0
    for row in rows:
        kind = row["record_kind"]
        if kind == "request":
            requests[row["request_id"]] = row
            if row["method"] == "POST":
                name = "order_send" if row["path"].endswith("/order") else "cancel_send"
                events.append(
                    dict(
                        kind=name,
                        local_ns=row["local_ns"],
                        path=row["path"],
                        request_id=row["request_id"],
                        data=core.strict_json(base64.b64decode(row["body_base64"], validate=True)),
                    )
                )
        elif kind == "response":
            request = requests[row["request_id"]]
            payload = body_json(base64.b64decode(row["body_base64"], validate=True))
            path = request["path"]
            if path == "/api/v5/public/instruments" and row["http_status"] == 200:
                if instrument is None:
                    instrument, received_ns = payload, row["local_ns"]
            elif request["method"] == "POST":
                name = "order_receive" if path.endswith("/order") else "cancel_receive"
                events.append(
                    dict(
                        kind=name,
                        local_ns=row["local_ns"],
                        path=path,
                        request_id=row["request_id"],
                        http_status=row["http_status"],
                        response=payload,
                    )
                )
            elif path in (
                "/api/v5/trade/order",
                "/api/v5/trade/fills",
                "/api/v5/trade/fills-history",
            ):
                events.append(
                    dict(
                        kind="order_snapshot" if path.endswith("/order") else "fills_snapshot",
                        local_ns=row["local_ns"],
                        path=path,
                        http_status=row["http_status"],
                        response=payload,
                    )
                )
    if instrument is None or not header["declared_client_ids"] or not events:
        return None
    return dict(
        schema_version=1,
        evidence_kind=header["evidence_kind"],
        environment="demo",
        api_origin=header["origin"],
        session_id=header["session_id"],
        clock="local_monotonic_ns",
        declared_client_ids=header["declared_client_ids"],
        instrument_received_ns=received_ns,
        instrument_response=instrument,
        events=events,
    )


def verify(directory):
    directory = Path(directory)
    require(not directory.is_symlink() and directory.is_dir())
    require(
        all(
            not p.is_symlink() and p.is_file() and p.stat().st_size <= LIMIT
            for p in directory.iterdir()
        )
    )
    manifest = core.strict_json((directory / "manifest.json").read_bytes())
    inventory = manifest["files_sha256"]
    require(
        set(inventory)
        in ({"header.json", "events.jsonl"}, {"header.json", "events.jsonl", "capture.json"})
    )
    require({p.name for p in directory.iterdir()} == set(inventory) | {"manifest.json"})
    require(all(core.sha(directory / name) == digest for name, digest in inventory.items()))
    require(
        manifest["recorder_sha256"] == core.sha(Path(__file__))
        and manifest["adapter_sha256"] == core.sha(Path(adapter.__file__))
    )
    header = core.strict_json((directory / "header.json").read_bytes())
    require(
        set(header)
        == {
            "schema_version",
            "origin",
            "declared_client_ids",
            "session_id",
            "evidence_kind",
            "allow_demo_mutations",
            "max_requests",
        }
    )
    require(type(header["schema_version"]) is int and header["schema_version"] == 1)
    require(header["origin"] in ("https://eea.okx.com", "https://www.okx.com"))
    require(
        header["evidence_kind"] in ("synthetic", "user_supplied")
        and type(header["allow_demo_mutations"]) is bool
    )
    require(type(header["max_requests"]) is int and 0 < header["max_requests"] <= 100)
    clients = header["declared_client_ids"]
    require(isinstance(clients, list) and len(clients) <= lifecycle.MAX_ORDERS)
    require(
        all(isinstance(c, str) and re.fullmatch(r"[A-Za-z0-9]{1,32}", c) for c in clients)
        and len(set(clients)) == len(clients)
    )
    rows = [
        core.strict_json(line) for line in (directory / "events.jsonl").read_bytes().splitlines()
    ]
    previous, seen, answered = -1, {}, set()
    for index, row in enumerate(rows, 1):
        require(row["sequence"] == index and lifecycle.stamp(row["local_ns"]) >= previous)
        previous = row["local_ns"]
        rid = row["request_id"]
        if row["record_kind"] == "request":
            require(rid not in seen)
            require(
                row["method"] in ("GET", "POST")
                and isinstance(row["query"], dict)
                and set(row["query"]) <= PARAMETERS
            )
            raw = base64.b64decode(row["body_base64"], validate=True)
            if row["method"] == "GET":
                require(row["path"] in GET_PATHS and not raw)
            else:
                require(
                    header["allow_demo_mutations"]
                    and row["path"] in ("/api/v5/trade/order", "/api/v5/trade/cancel-order")
                )
            seen[rid] = row
        else:
            require(
                row["record_kind"] in ("response", "transport_fault")
                and rid in seen
                and rid not in answered
            )
            answered.add(rid)
    require(manifest["requests_forwarded"] == len(seen))
    require(len(seen) <= header["max_requests"])
    require(
        manifest["mutating_transport_calls"] == sum(r["method"] == "POST" for r in seen.values())
    )
    require(
        manifest["transport_faults"] == sum(r["record_kind"] == "transport_fault" for r in rows)
    )
    source = fold(header, rows)
    expected = source is not None and not manifest["capture_fault"]
    require(manifest["native_capture_available"] is expected)
    if expected:
        require(source == core.strict_json((directory / "capture.json").read_bytes()))
    else:
        require("capture.json" not in inventory)
    return header, rows, manifest

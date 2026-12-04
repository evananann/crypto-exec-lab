"""Transport observation, write-before-dispatch, bounded demo guards and preflight."""

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

from research.bot import (
    core,
    native_capture as capture,
    okx_maker_adapter as adapter,
    target_preflight as preflight,
)


META = dict(
    instId="BTC-USDT-SWAP",
    instType="SWAP",
    ctType="linear",
    ctVal="0.01",
    ctMult="1",
    ctValCcy="BTC",
    settleCcy="USDT",
    lotSz="0.01",
    minSz="0.01",
    tickSz="0.1",
    state="live",
)


class Response(io.BytesIO):
    def __init__(self, body, url):
        super().__init__(core.encoded(body))
        self.status, self.headers, self.url = 200, {}, url

    def geturl(self):
        return self.url


class Backend:
    def __init__(self):
        self.calls = []
        self.fail = None

    def open(self, request, timeout=20):
        self.calls.append(request)
        if self.fail:
            raise self.fail
        url = request.full_url
        if "public/instruments" in url:
            data = [META]
        elif "account/config" in url:
            data = [
                dict(
                    uid="PRIVATEACCOUNTIDENTIFIER",
                    acctLv="1",
                    posMode="net_mode",
                    perm="read_only,trade",
                )
            ]
        elif "public/time" in url:
            data = [dict(ts="1700000000000")]
        elif request.get_method() == "POST":
            data = [dict(ordId="11", clOrdId="makerClientA", sCode="0")]
        else:
            data = []
        return Response(dict(code="0", data=data, msg=""), url)


def request(path, body=None, origin="https://eea.okx.com"):
    return Request(
        origin + path,
        data=None if body is None else core.encoded(body),
        headers={
            "x-simulated-trading": "1",
            "OK-ACCESS-KEY": "SECRETKEYNOTRECORDED",
            "OK-ACCESS-SIGN": "SECRETSIGNATURENOTRECORDED",
        },
        method="GET" if body is None else "POST",
    )


def quote(size="0.02"):
    return dict(
        instId="BTC-USDT-SWAP",
        tdMode="cross",
        side="buy",
        ordType="post_only",
        sz=size,
        px="60000",
        clOrdId="makerClientA",
    )


class NativeCaptureTests(unittest.TestCase):
    def test_published_preflight_reproduces_current_observed_blocker_offline(self):
        with patch("socket.socket.connect", side_effect=AssertionError("network")):
            result = preflight.published()
        self.assertEqual(result["status"], "BLOCKED_SPOT_ONLY_MODE")
        self.assertTrue(result["recorded_authenticated_get_succeeded"])
        self.assertTrue(result["target_public_unit_metadata_compatible"])
        self.assertEqual(result["requests_forwarded"], 3)
        self.assertEqual(result["orders_submitted"], 0)
        self.assertFalse(result["account_mode_changed"])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def recorder(self, **kw):
        backend = Backend()
        recorder = capture.Recorder(self.root / "capture", backend, evidence_kind="synthetic", **kw)
        self.addCleanup(lambda: recorder.close() if not recorder.closed else None)
        return recorder, backend

    def metadata(self, recorder):
        with recorder.open(
            request("/api/v5/public/instruments?instType=SWAP&instId=BTC-USDT-SWAP")
        ) as response:
            self.assertEqual(json.load(response)["data"][0], META)

    def test_read_only_native_bodies_persist_without_auth_headers(self):
        recorder, backend = self.recorder()
        self.metadata(recorder)
        with recorder.open(request("/api/v5/account/config")) as response:
            self.assertEqual(json.load(response)["data"][0]["acctLv"], "1")
        manifest = recorder.close()
        header, rows, _ = capture.verify(recorder.directory)
        self.assertFalse(manifest["native_capture_available"])
        self.assertEqual(manifest["requests_forwarded"], 2)
        self.assertEqual(manifest["mutating_transport_calls"], 0)
        self.assertEqual(len(rows), 4)
        all_bytes = b"".join(p.read_bytes() for p in recorder.directory.iterdir())
        self.assertNotIn(b"SECRETKEYNOTRECORDED", all_bytes)
        self.assertNotIn(b"SECRETSIGNATURENOTRECORDED", all_bytes)
        packet = preflight.packet(recorder.directory)
        self.assertNotIn("PRIVATEACCOUNTIDENTIFIER", json.dumps(packet))
        self.assertEqual(preflight.derive(packet)["status"], "BLOCKED_SPOT_ONLY_MODE")

    def test_default_post_and_wrong_routes_never_reach_transport(self):
        recorder, backend = self.recorder()
        for req in (
            request("/api/v5/trade/order", quote()),
            request("/api/v5/asset/withdrawal", quote()),
            request("/api/v5/account/config", origin="https://example.com"),
            request("/api/v5/account/config?apiKey=secret"),
        ):
            with self.assertRaises(ValueError):
                recorder.open(req)
        req = request("/api/v5/account/config")
        req.remove_header("X-simulated-trading")
        with self.assertRaises(ValueError):
            recorder.open(req)
        self.assertEqual(backend.calls, [])

    def test_explicit_demo_mode_commits_intent_and_never_resubmits_client_id(self):
        recorder, backend = self.recorder(clients=["makerClientA"], allow_demo_mutations=True)
        self.metadata(recorder)
        with recorder.open(request("/api/v5/trade/order", quote())) as response:
            self.assertEqual(json.load(response)["code"], "0")
        with self.assertRaises(ValueError):
            recorder.open(request("/api/v5/trade/order", quote()))
        manifest = recorder.close()
        self.assertEqual(manifest["mutating_transport_calls"], 1)
        source = json.loads((recorder.directory / "capture.json").read_text())
        normalized, _, result = adapter.convert(source)
        self.assertEqual(result["status"], "NORMALIZED_INCOMPLETE_LIFECYCLE")
        self.assertEqual(len(normalized["events"]), 2)

    def test_budget_and_attach_algo_orders_are_blocked_before_dispatch(self):
        recorder, backend = self.recorder(clients=["makerClientA"], allow_demo_mutations=True)
        self.metadata(recorder)
        for data in (quote("1"), dict(quote(), attachAlgoOrds=[{}])):
            with self.assertRaises(ValueError):
                recorder.open(request("/api/v5/trade/order", data))
        self.assertEqual(len(backend.calls), 1)

    def test_transport_timeout_preserves_send_without_inventing_http_response(self):
        recorder, backend = self.recorder(clients=["makerClientA"], allow_demo_mutations=True)
        self.metadata(recorder)
        backend.fail = TimeoutError()
        with self.assertRaises(TimeoutError):
            recorder.open(request("/api/v5/trade/order", quote()))
        with self.assertRaises(ValueError):
            recorder.open(request("/api/v5/trade/order", quote()))
        manifest = recorder.close()
        _, rows, _ = capture.verify(recorder.directory)
        self.assertEqual(manifest["transport_faults"], 1)
        self.assertEqual(rows[-1]["record_kind"], "transport_fault")
        raw = json.loads((recorder.directory / "capture.json").read_text())
        self.assertEqual([r["kind"] for r in raw["events"]], ["order_send"])

    def test_http_error_is_captured_and_rethrown_with_original_body(self):
        recorder, backend = self.recorder()
        raw = b'{"code":"50004","msg":"timeout","data":[]}'
        backend.fail = HTTPError(
            "https://eea.okx.com/api/v5/account/config", 400, "error", {}, io.BytesIO(raw)
        )
        with self.assertRaises(HTTPError) as error:
            recorder.open(request("/api/v5/account/config"))
        self.assertEqual(error.exception.read(), raw)
        recorder.close()
        data = preflight.packet(recorder.directory)
        self.assertEqual(preflight.derive(data)["status"], "DEMO_AUTHENTICATION_UNAVAILABLE")

    def test_complete_synthetic_transport_hands_off_to_native_adapter(self):
        recorder, backend = self.recorder(clients=["makerClientA"], allow_demo_mutations=True)
        original = backend.open

        def execute(req, timeout=20):
            if req.get_method() == "GET" and "/api/v5/trade/order?" in req.full_url:
                return Response(
                    dict(
                        code="0",
                        data=[
                            dict(
                                ordId="11",
                                clOrdId="makerClientA",
                                instId="BTC-USDT-SWAP",
                                side="buy",
                                ordType="post_only",
                                sz="0.02",
                                px="60000",
                                state="canceled",
                                accFillSz="0.01",
                            )
                        ],
                    ),
                    req.full_url,
                )
            if "/api/v5/trade/fills?" in req.full_url:
                return Response(
                    dict(
                        code="0",
                        data=[
                            dict(
                                ordId="11",
                                clOrdId="makerClientA",
                                tradeId="22",
                                instId="BTC-USDT-SWAP",
                                side="buy",
                                fillSz="0.01",
                                fillPx="60000",
                                fee="-0.0005",
                                feeCcy="USDT",
                                execType="M",
                                fillTime="1700000000000",
                                ts="1700000000001",
                            )
                        ],
                    ),
                    req.full_url,
                )
            return original(req, timeout)

        backend.open = execute
        self.metadata(recorder)
        recorder.open(request("/api/v5/trade/order", quote())).close()
        recorder.open(
            request(
                "/api/v5/trade/cancel-order", dict(instId="BTC-USDT-SWAP", clOrdId="makerClientA")
            )
        ).close()
        recorder.open(request("/api/v5/trade/fills?instId=BTC-USDT-SWAP&ordId=11")).close()
        recorder.open(
            request("/api/v5/trade/order?instId=BTC-USDT-SWAP&clOrdId=makerClientA")
        ).close()
        recorder.close()
        capture.verify(recorder.directory)
        native = json.loads((recorder.directory / "capture.json").read_text())
        normalized, _, report = adapter.convert(native)
        self.assertEqual(report["status"], "NATIVE_FIELDS_NORMALIZED")
        result = capture.lifecycle.evaluate(normalized)
        self.assertEqual(result["unique_fills"], 1)
        self.assertEqual(result["aggregates"]["filled_btc"], "0.0001")
        self.assertFalse(result["economic_value_established"])

    def test_fsync_failure_prevents_post_dispatch_and_latches_capture(self):
        recorder, backend = self.recorder(clients=["makerClientA"], allow_demo_mutations=True)
        self.metadata(recorder)
        with patch("os.fsync", side_effect=OSError("write failed")):
            with self.assertRaises(OSError):
                recorder.open(request("/api/v5/trade/order", quote()))
        self.assertTrue(recorder.failed)
        self.assertEqual(len(backend.calls), 1)
        with self.assertRaises(ValueError):
            recorder.open(request("/api/v5/account/config"))

    def test_request_bound_private_paths_and_clock_regression(self):
        recorder, backend = self.recorder(max_requests=1)
        self.metadata(recorder)
        with self.assertRaises(ValueError):
            recorder.open(request("/api/v5/account/config"))
        recorder.close()
        with self.assertRaises(FileExistsError):
            capture.Recorder(recorder.directory, backend)
        with patch.object(core, "ROOT", self.root):
            with self.assertRaises(ValueError):
                capture.Recorder(self.root / "observed", backend)

    def test_reindexed_journal_regression_cannot_verify(self):
        recorder, _ = self.recorder()
        self.metadata(recorder)
        recorder.close()
        path = recorder.directory / "events.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        rows[-1]["local_ns"] = rows[0]["local_ns"] - 1
        path.write_bytes(b"".join(core.encoded(r).replace(b"\n", b"") + b"\n" for r in rows))
        manifest_path = recorder.directory / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["files_sha256"]["events.jsonl"] = core.sha(path)
        manifest_path.write_bytes(core.encoded(manifest))
        with self.assertRaises(ValueError):
            capture.verify(recorder.directory)

    def test_compatible_flags_never_authorize_orders_or_qualify_execution(self):
        recorder, _ = self.recorder()
        self.metadata(recorder)
        recorder.open(request("/api/v5/account/config")).close()
        recorder.close()
        data = preflight.packet(recorder.directory)
        data["config"]["acctLv"] = "2"
        result = preflight.derive(data)
        self.assertEqual(result["status"], "REQUIRES_BOUNDED_PLAN_AND_POSITION_CHECKS")
        self.assertFalse(result["deployment_authorized"])
        self.assertFalse(result["target_execution_validated"])
        self.assertEqual(result["orders_submitted"], 0)
        data["unreviewed_extra"] = "PRIVATE"
        with self.assertRaises(ValueError):
            preflight.write(data, self.root / "export")


if __name__ == "__main__":
    unittest.main()

"""Observed-publication replay and synthetic private-source corruption tests."""

from contextlib import redirect_stdout
from decimal import Decimal
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, execution, spot_repeat as s


def published_bundle():
    return execution.read(s.PUBLICATION / "observations.json")


def save_json(path, value):
    path.write_bytes(core.encoded(value))


def save_rows(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def synthetic_private(root):
    """Invent identities and balances around public units; never create venue evidence."""
    bundle = published_bundle()
    private, summary = root / "private", root / "summary"
    private.mkdir()
    summary.mkdir()
    source_hashes = {k: core.sha(p) for k, p in s.source_paths().items()}
    protocol = bundle["reference_protocol"]
    freeze = bundle["provenance"]["freeze_monotonic_ns"]

    def row(kind, data, t):
        return dict(kind=kind, data=data, monotonic_ns=t, wall_time_ns=t)

    save_rows(
        private / "enrollment/events.jsonl",
        [
            row(
                "frozen_before_capture",
                dict(protocol=protocol, sources_sha256=source_hashes),
                freeze,
            )
        ],
    )
    for name, path in s.source_paths().items():
        (private / "enrollment" / name).write_bytes(path.read_bytes())
    tape = [row("quote_receive", q["data"], q["monotonic_ns"]) for q in bundle["quotes"]]
    save_rows(private / "quotes/events.jsonl", tape)
    report = dict(
        status="BATCH_COMPLETED",
        quote_capture_fault=False,
        created_at_utc=bundle["provenance"]["created_at_utc"],
        source_sha256=source_hashes,
        received_quote_count=len(tape),
        private_quote_tape_sha256=core.sha(private / "quotes/events.jsonl"),
        attempts=[],
    )
    balances = {"BTC": Decimal("1234.5678"), "USDT": Decimal("987654321.9876")}
    for item in bundle["attempts"]:
        i = item["attempt"]
        orders = item["orders"]
        start = orders[0]["send_ns"]
        rows = [
            row(
                "protocol",
                dict(
                    mode="demo_cash_spot",
                    instrument="BTC-USDT",
                    api_origin="https://eea.okx.com",
                    opening_notional_cap_usdt="25",
                ),
                start - 3,
            ),
            row("initial_available_balances", {k: str(v) for k, v in balances.items()}, start - 2),
        ]
        for j, order in enumerate(orders):
            cid, oid = f"PRIVATE_CLIENT_{i}_{j}", f"PRIVATE_ORDER_{i}_{j}"
            intent = {**order["intent"], "clOrdId": cid, "private_extra": "PRIVATE_CREDENTIAL"}
            t, u = order["send_ns"], order["receive_ns"]
            state = dict(
                clOrdId=cid,
                ordId=oid,
                instId="BTC-USDT",
                side=intent["side"],
                state=order["state"],
                accFillSz=order["accumulated_qty_btc"],
            )
            fills = [
                {
                    **fill,
                    "ordId": oid,
                    "billId": f"PRIVATE_BILL_{i}_{j}_{k}",
                    "tradeId": f"PRIVATE_TRADE_{i}_{j}_{k}",
                    "instId": "BTC-USDT",
                    "side": intent["side"],
                    "private_extra": "PRIVATE_CREDENTIAL",
                }
                for k, fill in enumerate(order["fills"])
            ]
            rows += [
                row("order_intent", intent, t - 1),
                row("http_send", dict(clOrdId=cid), t),
                row("http_receive", dict(clOrdId=cid), u),
                row("order_status", [state], u + 1),
                row("entry_fills" if j == 0 else "exit_fills", fills, u + 2),
            ]
        balances = {k: balances[k] + Decimal(item["net_balance_changes"][k]) for k in balances}
        end = orders[-1]["receive_ns"] + 3
        rows += [
            row("terminal_available_balances", {k: str(v) for k, v in balances.items()}, end),
            row("terminal_pending_orders", [], end + 1),
            row(
                "summary",
                dict(
                    status="DEMO_SPOT_ROUND_TRIP",
                    residual_btc=item["net_balance_changes"]["BTC"],
                    available_usdt_change=item["net_balance_changes"]["USDT"],
                    bought_btc=orders[0]["accumulated_qty_btc"],
                    sold_btc=orders[1]["accumulated_qty_btc"],
                ),
                end + 2,
            ),
        ]
        path = private / f"attempt-{i}/events.jsonl"
        save_rows(path, rows)
        report["attempts"].append(
            dict(
                attempt=i,
                status="DEMO_SPOT_ROUND_TRIP",
                private_journal_sha256=core.sha(path),
                accounting_audit=s.audit(path),
                legs=s.validation.compare(path, tape, protocol),
            )
        )
    save_json(summary / "protocol.json", protocol)
    save_json(summary / "validation.json", report)
    return private, summary


def alter_attempt(private, summary, index, mutation):
    report = execution.read(summary / "validation.json")
    path = private / f"attempt-{index}/events.jsonl"
    rows = s.validation.load(path)
    mutation(rows)
    save_rows(path, rows)
    item = report["attempts"][index - 1]
    item.update(
        private_journal_sha256=core.sha(path),
        accounting_audit=s.audit(path),
        legs=s.validation.compare(
            path,
            s.validation.load(private / "quotes/events.jsonl"),
            execution.read(summary / "protocol.json"),
        ),
    )
    save_json(summary / "validation.json", report)


class SpotRepeatTests(unittest.TestCase):
    def test_private_redaction_rechecks_accounting_and_excludes_secrets_and_ids(self):
        with tempfile.TemporaryDirectory() as temp:
            private, summary = synthetic_private(Path(temp))
            bundle = s.extract(private, summary)
            public = core.encoded(bundle).decode()
            self.assertNotIn("PRIVATE_", public)
            self.assertNotIn("987654321.9876", public)
            self.assertNotIn("initial_available_balances", public)
            self.assertEqual(execution.evaluate(bundle)["completed_round_trips"], 3)
            # Consistency of invented files must not manufacture this fixed observed publication.
            self.assertNotEqual(s.digest(bundle), s.OBSERVATIONS_SHA256)
            with self.assertRaises(ValueError):
                s.write(bundle, Path(temp) / "forbidden-observation")

    def test_reused_execution_identity_cannot_hide_behind_anonymization(self):
        with tempfile.TemporaryDirectory() as temp:
            private, summary = synthetic_private(Path(temp))

            def duplicate(rows):
                fills = next(r["data"] for r in rows if r["kind"] == "entry_fills")
                fills[0]["billId"] = "PRIVATE_BILL_1_0_0"

            alter_attempt(private, summary, 2, duplicate)
            with self.assertRaises(ValueError):
                s.extract(private, summary)

    def test_balance_discontinuity_blocks_even_when_each_attempt_reconciles(self):
        with tempfile.TemporaryDirectory() as temp:
            private, summary = synthetic_private(Path(temp))

            def shift(rows):
                for r in rows:
                    if r["kind"] in ("initial_available_balances", "terminal_available_balances"):
                        r["data"]["BTC"] = str(Decimal(r["data"]["BTC"]) + 1)

            alter_attempt(private, summary, 2, shift)
            with self.assertRaises(ValueError):
                s.extract(private, summary)

    def test_late_freeze_and_changed_source_copy_block(self):
        for mode in ("clock", "source"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                private, summary = synthetic_private(Path(temp))
                if mode == "clock":
                    path = private / "enrollment/events.jsonl"
                    rows = s.validation.load(path)
                    rows[0]["monotonic_ns"] = published_bundle()["quotes"][0]["monotonic_ns"] + 1
                    save_rows(path, rows)
                else:
                    (private / "enrollment/okx_demo.py").write_text("changed source")
                with self.assertRaises(ValueError):
                    s.extract(private, summary)

    def test_stopped_or_missing_attempt_cannot_be_published_as_success(self):
        for mode in ("stopped", "missing"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                private, summary = synthetic_private(Path(temp))
                report = execution.read(summary / "validation.json")
                if mode == "stopped":
                    report["status"] = "BATCH_STOPPED"
                else:
                    report["attempts"].pop()
                save_json(summary / "validation.json", report)
                with self.assertRaises(ValueError):
                    s.extract(private, summary)

    def test_publication_reproduces_all_attempts_delays_and_limits(self):
        r = s.verify(s.PUBLICATION)
        self.assertEqual(r["later_observed_orders"], 6)
        self.assertEqual(r["orders_submitted_by_verifier"], 0)
        for name in ("previous_batch", "later_batch"):
            self.assertEqual(r[name]["observed_orders"], 6)
            self.assertEqual(
                [x["assumed_delay_ms"] for x in r[name]["assumed_delay_sensitivity"]],
                execution.DELAYS,
            )
            self.assertTrue(r[name]["accounting_reconciled"])
        ref = next(
            c for c in r["later_batch"]["assumed_delay_sensitivity"] if c["assumed_delay_ms"] == 50
        )
        self.assertEqual(ref["evaluable_price_errors"], 6)
        self.assertGreater(Decimal(ref["maximum_absolute_error_bps"]), 0)
        self.assertEqual(ref["quantity_mismatch_orders"], 0)
        self.assertEqual(ref["fee_mismatch_orders"], 0)
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        for key in (
            "independent_enrollment_authenticated",
            "target_perpetual_execution_validated",
            "latency_calibrated",
            "formal_conclusion_authorized",
            "research_advancement_authorized",
            "deployment_authorized",
            "private_account_authentication_repeated_by_public_verifier",
        ):
            self.assertIs(r[key], False)

    def test_reindexed_publication_tampering_is_not_replay(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "copy"
            s.write(published_bundle(), out)
            r = execution.read(out / "result.json")
            r["target_perpetual_execution_validated"] = True
            save_json(out / "result.json", r)
            save_json(
                out / "checksums.json",
                {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"},
            )
            with self.assertRaises(ValueError):
                s.verify(out)
            bundle = published_bundle()
            bundle["provenance"]["created_at_utc"] = "2026-12-16T00:00:00+00:00"
            with self.assertRaises(ValueError):
                s.calculate(bundle)

    def test_cli_suppresses_private_paths_and_exception_details(self):
        output = io.StringIO()
        with (
            redirect_stdout(output),
            patch.object(s, "verify", side_effect=OSError("PRIVATE_CREDENTIAL")),
        ):
            self.assertEqual(s.main(["verify", "--out", "private-path"]), 2)
        self.assertNotIn("PRIVATE_CREDENTIAL", output.getvalue())
        self.assertNotIn("private-path", output.getvalue())
        with redirect_stdout(io.StringIO()):
            self.assertEqual(s.main(["export", "--out", "private-path"]), 2)


class SpotRepeatHTTPTests(unittest.TestCase):
    from tests.test_model_case import ModelCaseHTTPTests as Helpers

    setUp = Helpers.setUp
    get = Helpers.get
    post = Helpers.post

    def test_verified_readonly_routes_and_origin_gate(self):
        from urllib.error import HTTPError
        from urllib.request import Request

        result = s.calculate(published_bundle())
        with patch.object(s, "verify", return_value=result) as verify:
            self.assertEqual(self.get("/spot-repeat.json")["later_observed_orders"], 6)
            with self.opener.open(self.base + "/spot-repeat.html", timeout=20) as response:
                self.assertIn(b"cash-spot", response.read())
                self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(verify.call_count, 2)
            with self.assertRaises(HTTPError) as cm:
                self.opener.open(
                    Request(
                        self.base + "/spot-repeat.json", headers={"Origin": "https://example.com"}
                    ),
                    timeout=20,
                )
            self.assertEqual(cm.exception.code, 403)
            cm.exception.close()
        with self.assertRaises(HTTPError) as cm:
            self.post("/spot-repeat.json", {})
        self.assertEqual(cm.exception.code, 404)
        cm.exception.close()

    def test_invalid_publication_returns_sanitized_block(self):
        from urllib.error import HTTPError

        with patch.object(s, "verify", side_effect=OSError("PRIVATE_CREDENTIAL")):
            with self.assertRaises(HTTPError) as cm:
                self.get("/spot-repeat.json")
            self.assertEqual(cm.exception.code, 409)
            self.assertNotIn(b"PRIVATE_CREDENTIAL", cm.exception.read())
            cm.exception.close()


if __name__ == "__main__":
    unittest.main()

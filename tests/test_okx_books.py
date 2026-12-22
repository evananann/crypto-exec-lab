"""OKX books protocol, units and independent reference checks; no live receiver."""

from contextlib import redirect_stdout
from copy import deepcopy
from decimal import Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
import io
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from research.marketdata import l2, okx_books as native


def bundle():
    return l2.decode(native.DEMO.read_bytes())


def frame(seq=10, prev=-1, action="snapshot", bids=None, asks=None, **fields):
    row = dict(
        seqId=seq,
        prevSeqId=prev,
        ts="1700000000000",
        checksum=0,
        bids=[["100.0", "2", "0", "1"]] if bids is None else bids,
        asks=[["100.1", "4", "0", "1"]] if asks is None else asks,
    )
    row.update(fields)
    return dict(arg=dict(channel="books", instId="BTC-USDT-SWAP"), action=action, data=[row])


def raw(value):
    return json.dumps(value, sort_keys=True).encode()


class NativeBooksTests(unittest.TestCase):
    def adapter(self, **values):
        args = dict(metadata_available_ns=10, max_metadata_age_ns=1000000, clock_id="fixture-clock")
        args.update(values)
        return native.OKXBooks(bundle()["metadata_response"], **args)

    def apply(self, adapter, value=None, *, id="s1", connection="c1", received=100, available=110):
        return adapter.apply(
            raw(frame() if value is None else value),
            event_id=id,
            connection_id=connection,
            received_ns=received,
            available_ns=available,
        )

    def ready(self):
        adapter = self.adapter()
        self.assertEqual(self.apply(adapter)["status"], "APPLIED")
        return adapter

    def view(self, adapter, cutoff=1000, age=1000000):
        return adapter.view(cutoff_ns=cutoff, max_age_ns=age)

    def test_contract_units_and_native_ids_remain_explicit(self):
        adapter = self.adapter()
        result = self.apply(adapter)
        view = self.view(adapter)
        self.assertEqual(view.bids, ((Decimal("100.0"), Decimal("0.02")),))
        self.assertEqual(view.asks[0][1], Decimal("0.04"))
        self.assertEqual(view.imbalance(1), Fraction(-1, 3))
        self.assertEqual(result["native_sequence"], 10)
        self.assertEqual(result["native_previous_sequence"], -1)
        self.assertEqual(result["normalized_sequence"], 0)
        self.assertEqual(result["normalized_event"]["quantity_unit"], "BTC")
        self.assertEqual(result["raw_payload_sha256"], sha256(raw(frame())).hexdigest())
        self.assertEqual(result["exchange_ts_ms"], "1700000000000")

    def test_documented_snapshot_update_heartbeat_reset_and_following_update(self):
        adapter = self.ready()
        events = [
            frame(15, 10, "update", bids=[["100.0", "3", "0", "1"]], asks=[]),
            frame(15, 15, "update", bids=[], asks=[]),
            frame(3, 15, "update", bids=[["100.0", "4", "0", "1"]], asks=[]),
            frame(5, 3, "update", bids=[], asks=[["100.1", "2", "0", "1"]]),
        ]
        results = [
            self.apply(adapter, f, id=f"e{i}", received=200 + i * 100, available=210 + i * 100)
            for i, f in enumerate(events)
        ]
        self.assertEqual(
            [r["status"] for r in results], ["APPLIED", "HEARTBEAT", "APPLIED", "APPLIED"]
        )
        self.assertEqual([r["normalized_sequence"] for r in results], [1, 1, 2, 3])
        self.assertEqual([r["native_sequence"] for r in results], [15, 15, 3, 5])
        self.assertTrue(results[2]["sequence_reset"])
        self.assertEqual(results[2]["reason"], "DOCUMENTED_SEQUENCE_RESET")
        self.assertEqual(self.view(adapter).bids[0][1], Decimal("0.04"))

    def test_heartbeat_never_refreshes_book_freshness(self):
        adapter = self.ready()
        result = self.apply(
            adapter,
            frame(10, 10, "update", bids=[], asks=[]),
            id="h",
            received=10000,
            available=10010,
        )
        self.assertEqual(result["status"], "HEARTBEAT")
        self.assertIsNone(self.view(adapter, cutoff=10011, age=100))
        self.assertEqual(self.view(adapter, cutoff=10011).available_ns, 110)
        self.assertIsNone(result["normalized_event"])

    def test_empty_sequence_reset_and_advance_update_native_link_without_refresh(self):
        adapter = self.ready()
        for seq, prev, id, t in [(3, 10, "reset", 200), (5, 3, "advance", 300)]:
            result = self.apply(
                adapter,
                frame(seq, prev, "update", bids=[], asks=[]),
                id=id,
                received=t,
                available=t + 10,
            )
            self.assertEqual(result["status"], "SEQUENCE_ONLY")
            self.assertEqual(result["normalized_sequence"], 0)
            self.assertEqual(self.view(adapter).available_ns, 110)
        self.assertEqual(
            self.apply(adapter, frame(6, 5, "update"), id="later", received=400, available=410)[
                "status"
            ],
            "APPLIED",
        )
        self.assertEqual(self.view(adapter).sequence, 1)

    def test_unchanged_sequence_with_nonempty_data_is_rejected(self):
        adapter = self.ready()
        r = self.apply(adapter, frame(10, 10, "update"), id="bad", received=200, available=210)
        self.assertEqual(r["reason"], "NONEMPTY_UNCHANGED_SEQUENCE")
        self.assertIsNone(self.view(adapter))

    def test_current_contract_does_not_mistake_zero_checksum_for_crc_verification(self):
        for checksum in [1, -2147483648, False, "0", None]:
            adapter = self.ready()
            r = self.apply(
                adapter,
                frame(15, 10, "update", checksum=checksum),
                id="bad",
                received=200,
                available=210,
            )
            self.assertEqual(r["reason"], "UNSUPPORTED_CHECKSUM_CONTRACT")
            self.assertIsNone(self.view(adapter))
        r = native.replay(bundle())
        self.assertFalse(r["checksum_verified"])
        self.assertIn("seqId/prevSeqId", r["continuity_basis"])

    def test_gap_requires_fresh_snapshot_and_reconstruction_tokens_do_not_repeat(self):
        adapter = self.ready()
        r = self.apply(adapter, frame(20, 19, "update"), id="gap", received=200, available=210)
        self.assertEqual(r["reason"], "NATIVE_SEQUENCE_GAP")
        self.assertIsNone(self.view(adapter))
        r = self.apply(adapter, frame(21, 20, "update"), id="waiting", received=300, available=310)
        self.assertEqual(r["reason"], "SNAPSHOT_REQUIRED")
        r = self.apply(adapter, frame(25), id="fresh", received=400, available=410)
        self.assertEqual(r["status"], "APPLIED")
        self.assertEqual(r["normalized_sequence"], 1)

    def test_reconnect_requires_snapshot_and_retired_connection_cannot_resume(self):
        adapter = self.ready()
        r = self.apply(
            adapter, frame(15, 10, "update"), id="c2u", connection="c2", received=200, available=210
        )
        self.assertEqual(r["reason"], "SNAPSHOT_REQUIRED")
        self.assertEqual(
            self.apply(adapter, id="c2s", connection="c2", received=300, available=310)["status"],
            "APPLIED",
        )
        r = self.apply(adapter, id="old", connection="c1", received=400, available=410)
        self.assertEqual(r["reason"], "RETIRED_CONNECTION")
        self.assertIsNone(self.view(adapter))

    def test_duplicate_native_frame_and_capture_never_refresh_or_change_book(self):
        adapter = self.ready()
        old = self.view(adapter)
        duplicate = self.apply(adapter, id="new-capture", received=200, available=210)
        self.assertEqual(duplicate["status"], "DUPLICATE")
        self.assertEqual(duplicate["reason"], "REPEATED_NATIVE_FRAME")
        self.assertEqual(self.view(adapter), old)
        repeat = self.apply(adapter, id="new-capture", received=200, available=210)
        self.assertEqual(repeat["reason"], "EXACT_CAPTURE_REPLAY")
        self.assertEqual(repeat["native_previous_sequence"], -1)
        self.assertEqual(repeat["exchange_ts_ms"], "1700000000000")
        self.assertEqual(self.view(adapter), old)

    def test_changed_or_nonadjacent_capture_id_reuse_is_rejected(self):
        adapter = self.ready()
        r = self.apply(adapter, frame(15, 10, "update"), id="s1", received=200, available=210)
        self.assertEqual(r["reason"], "REUSED_CAPTURE_ID")
        self.assertIsNone(self.view(adapter))

    def test_metadata_must_be_available_before_packet_and_within_explicit_budget(self):
        adapter = self.adapter(metadata_available_ns=101)
        self.assertEqual(self.apply(adapter)["reason"], "METADATA_NOT_YET_AVAILABLE")
        adapter = self.adapter(metadata_available_ns=10, max_metadata_age_ns=89)
        self.assertEqual(self.apply(adapter)["reason"], "STALE_METADATA")
        self.assertIsNone(self.view(adapter))
        adapter = self.adapter(metadata_available_ns=10, max_metadata_age_ns=90)
        self.assertEqual(self.apply(adapter)["status"], "APPLIED")

    def test_metadata_units_and_identity_cannot_be_inferred(self):
        for field, value in [
            ("instType", "SPOT"),
            ("ctType", "inverse"),
            ("ctValCcy", "USD"),
            ("settleCcy", "BTC"),
            ("state", "suspend"),
            ("instId", "BTC-USD-SWAP"),
            ("ctMult", "2"),
            ("ctVal", "NaN"),
            ("tickSz", "0"),
            ("lotSz", 0.01),
            ("upcChg", [{"param": "ctVal", "newValue": "0.1", "effTime": "1700000000000"}]),
        ]:
            data = deepcopy(bundle()["metadata_response"])
            data["data"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                native.OKXBooks(
                    data, metadata_available_ns=10, max_metadata_age_ns=1000, clock_id="c"
                )
        for field in ["ctMult", "ctVal", "tickSz", "lotSz"]:
            data = deepcopy(bundle()["metadata_response"])
            del data["data"][0][field]
            with self.assertRaises(ValueError):
                native.metadata(data)

    def test_tick_and_lot_filters_use_contract_units_before_btc_conversion(self):
        for bids, reason in [
            ([["100.05", "1", "0", "1"]], "OFF_TICK_PRICE"),
            ([["100.0", "0.001", "0", "1"]], "OFF_LOT_CONTRACT_QUANTITY"),
        ]:
            r = self.apply(self.adapter(), frame(bids=bids))
            self.assertEqual(r["reason"], reason)
        r = self.apply(self.adapter(), frame(bids=[["100.0", "0.03", "0", "1"]]))
        self.assertEqual(r["normalized_event"]["bids"][0][1], "0.0003")

    def test_conversion_does_not_depend_on_ambient_decimal_precision(self):
        adapter = self.adapter()
        with localcontext() as ctx:
            ctx.prec = 2
            r = self.apply(adapter, frame(bids=[["100.0", "12345.67", "0", "2"]]))
        self.assertEqual(r["status"], "APPLIED")
        self.assertEqual(Fraction(self.view(adapter).bids[0][1]), Fraction(1234567, 10000))

    def test_small_fixed_point_metadata_never_becomes_unsupported_exponent_syntax(self):
        source = deepcopy(bundle()["metadata_response"])
        source["data"][0].update(tickSz="0.00000001", lotSz="0.00000001")
        adapter = native.OKXBooks(
            source, metadata_available_ns=10, max_metadata_age_ns=10000, clock_id="c"
        )
        self.assertEqual(adapter.metadata_summary()["lotSz"], "0.00000001")
        result = self.apply(
            adapter,
            frame(
                bids=[["100.00000000", "0.00000003", "0", "1"]],
                asks=[["100.00000001", "0.00000004", "0", "1"]],
            ),
        )
        self.assertEqual(result["status"], "APPLIED")
        self.assertEqual(self.view(adapter).bids[0][1], Decimal("0.0000000003"))

    def test_mutating_supplied_metadata_or_returned_normalized_event_cannot_change_state(self):
        source = deepcopy(bundle()["metadata_response"])
        adapter = native.OKXBooks(
            source, metadata_available_ns=10, max_metadata_age_ns=10000, clock_id="c"
        )
        source["data"][0]["ctVal"] = "99"
        r = self.apply(adapter)
        r["normalized_event"]["bids"][0][1] = "99"
        summary = adapter.metadata_summary()
        summary["ctVal"] = "99"
        self.assertEqual(self.view(adapter).bids[0][1], Decimal("0.02"))
        self.assertEqual(adapter.metadata_summary()["ctVal"], "0.01")

    def test_channel_instrument_batch_schema_and_rpi_format_are_not_guessed(self):
        values = []
        for channel in ["books-rpi", "books5", "books-l2-tbt"]:
            f = frame()
            f["arg"]["channel"] = channel
            values.append(f)
        f = frame()
        f["arg"]["instId"] = "BTC-USDT"
        values.append(f)
        f = frame()
        f["data"].append(deepcopy(f["data"][0]))
        values.append(f)
        f = frame()
        f["data"][0]["bids"][0][2] = "1"
        values.append(f)
        f = frame()
        f["data"][0]["extra"] = 1
        values.append(f)
        for f in values:
            adapter = self.ready()
            self.assertEqual(
                self.apply(adapter, f, id="bad", received=200, available=210)["status"], "REJECTED"
            )
            self.assertIsNone(self.view(adapter))

    def test_malformed_json_duplicate_keys_native_numbers_and_crossed_book_invalidate(self):
        adapter = self.ready()
        r = adapter.apply(
            b'{"arg":{},"arg":{}}',
            event_id="bad",
            connection_id="c1",
            received_ns=200,
            available_ns=210,
        )
        self.assertEqual(r["status"], "REJECTED")
        for changes in [
            dict(seqId=True),
            dict(prevSeqId="-1"),
            dict(ts=1700000000000),
            dict(ts="NaN"),
            dict(bids=[["101.0", "1", "0", "1"]]),
            dict(bids=[["100.0", "1", "0", "1"], ["100.00", "2", "0", "1"]]),
            dict(bids=[["100.0", 0.1, "0", "1"]]),
        ]:
            self.assertEqual(self.apply(self.adapter(), frame(**changes))["status"], "REJECTED")

    def test_capture_clock_regressions_and_future_receipt_invalidate(self):
        for received, available in [(99, 210), (200, 109), (211, 210)]:
            adapter = self.ready()
            self.assertEqual(
                self.apply(
                    adapter,
                    frame(15, 10, "update"),
                    id="bad",
                    received=received,
                    available=available,
                )["status"],
                "REJECTED",
            )
            self.assertIsNone(self.view(adapter))

    def test_strict_before_view_and_receipt_age_are_preserved(self):
        adapter = self.ready()
        self.assertIsNone(self.view(adapter, cutoff=110))
        self.assertIsNotNone(self.view(adapter, cutoff=111))
        self.assertIsNone(self.view(adapter, cutoff=500, age=100))

    def test_native_publisher_clock_is_preserved_without_assuming_alignment_or_latency(self):
        adapter = self.ready()
        r = self.apply(
            adapter,
            frame(15, 10, "update", ts="1"),
            id="earlier-publisher-time",
            received=200,
            available=210,
        )
        self.assertEqual(r["status"], "APPLIED")
        self.assertEqual(r["exchange_ts_ms"], "1")
        self.assertEqual(r["normalized_event"]["available_ns"], 210)
        self.assertEqual(r["normalized_event"]["received_ns"], 200)

    def test_snapshot_requires_minus_one_and_healthy_resnapshot_requires_invalidation(self):
        self.assertEqual(
            self.apply(self.adapter(), frame(prev=0))["reason"], "INVALID_SNAPSHOT_SEQUENCE"
        )
        adapter = self.ready()
        self.assertEqual(
            self.apply(adapter, frame(seq=20), id="fresh", received=200, available=210)["reason"],
            "UNEXPECTED_NATIVE_SNAPSHOT",
        )
        self.assertEqual(
            self.apply(adapter, frame(seq=25), id="recovery", received=300, available=310)[
                "status"
            ],
            "APPLIED",
        )

    def test_capture_and_level_budgets_fail_closed(self):
        adapter = self.ready()
        with patch.object(native, "MAX_RECORDS", 1):
            r = self.apply(
                adapter, frame(15, 10, "update"), id="later", received=200, available=210
            )
        self.assertEqual(r["reason"], "CAPTURE_BUDGET_EXHAUSTED")
        self.assertIsNone(self.view(adapter))
        with patch.object(l2, "MAX_CHANGES", 0):
            self.assertEqual(self.apply(self.adapter())["status"], "REJECTED")

    def test_three_hundred_native_updates_match_independent_contract_book(self):
        adapter = self.ready()
        reference = {
            "bids": {Fraction(100): Fraction(2)},
            "asks": {Fraction(1001, 10): Fraction(4)},
        }
        rng = random.Random(819)
        sequence = 10
        for i in range(300):
            side = rng.choice(["bids", "asks"])
            price = Fraction(
                rng.randint(995, 1000) if side == "bids" else rng.randint(1001, 1006), 10
            )
            contracts = Fraction(rng.randint(1, 1000), 100)
            reference[side][price] = contracts
            new_seq = (
                max(0, sequence - 13)
                if i % 31 == 0 and sequence >= 2
                else sequence + rng.randint(1, 8)
            )
            f = frame(new_seq, sequence, "update", bids=[], asks=[])
            f["data"][0][side] = [[f"{float(price):.1f}", f"{float(contracts):.2f}", "0", "1"]]
            r = self.apply(
                adapter, f, id=f"native-{i}", received=200 + i * 10, available=201 + i * 10
            )
            self.assertEqual(r["status"], "APPLIED")
            self.assertEqual(r["sequence_reset"], new_seq < sequence)
            view = self.view(adapter, cutoff=202 + i * 10)
            for role in ["bids", "asks"]:
                expected = sorted(
                    [(p, q / 100) for p, q in reference[role].items()], reverse=role == "bids"
                )
                observed = [(Fraction(p), Fraction(q)) for p, q in getattr(view, role)]
                self.assertEqual(observed, expected)
            sequence = new_seq


class NativeReplayTests(unittest.TestCase):
    def test_demo_retains_resets_heartbeats_duplicates_and_all_four_failures(self):
        r = native.replay(bundle())
        self.assertEqual(
            r["counts"], dict(APPLIED=6, HEARTBEAT=1, DUPLICATE=1, SEQUENCE_ONLY=0, REJECTED=4)
        )
        self.assertEqual(len(r["records"]), 12)
        self.assertTrue(r["records"][3]["sequence_reset"])
        self.assertEqual(r["records"][3]["native_sequence"], 3)
        self.assertEqual(r["records"][2]["book_at_capture"]["last_book_available_ns"], 210)
        self.assertEqual(r["records"][5]["book_at_capture"]["last_book_available_ns"], 510)
        self.assertTrue(
            all(
                row["book_at_capture"] is None
                for row in r["records"]
                if row["status"] == "REJECTED"
            )
        )
        for key in [
            "checksum_verified",
            "source_authenticity_verified",
            "clocks_qualified",
            "live_capture_qualified",
            "feature_delivery_observed",
            "execution_validated",
            "deployment_authorized",
        ]:
            self.assertIs(r[key], False)
        self.assertEqual(r["economic_outcomes_computed"], 0)
        self.assertEqual(r["account_actions"], 0)

    def test_invalid_capture_clock_is_retained_without_constructing_a_view(self):
        data = bundle()
        data["records"][0]["available_ns"] = "bad"
        r = native.replay(data)
        self.assertEqual(r["records"][0]["status"], "REJECTED")
        self.assertIsNone(r["records"][0]["book_at_capture"])

    def test_replay_budget_and_schema_fail_closed(self):
        data = bundle()
        data["records"] = []
        with self.assertRaises(ValueError):
            native.replay(data)
        data = bundle()
        data["records"] *= 100
        with self.assertRaises(ValueError):
            native.replay(data)
        data = bundle()
        data["unknown"] = True
        with self.assertRaises(ValueError):
            native.replay(data)

    def test_cli_is_reproducible_and_masks_private_paths(self):
        logs = []
        for _ in range(2):
            log = io.StringIO()
            with redirect_stdout(log):
                self.assertEqual(native.main(["--demo"]), 0)
            logs.append(log.getvalue())
        self.assertEqual(*logs)
        self.assertEqual(json.loads(logs[0])["evidence_kind"], "synthetic")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "private-file"
            log = io.StringIO()
            with redirect_stdout(log):
                self.assertEqual(native.main(["--input", str(path)]), 2)
            self.assertNotIn(temp, log.getvalue())
            path.symlink_to(native.DEMO)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(native.main(["--input", str(path)]), 2)

    def test_review_receipt_identifies_current_zero_checksum_contract(self):
        r = json.loads(native.SPEC_REVIEW.read_bytes())
        self.assertEqual(r["channel"], "books")
        self.assertEqual(len(r["html_sha256"]), 64)
        self.assertTrue(r["url"].startswith("https://www.okx.com/docs-v5/en/"))
        self.assertTrue(any("fixed to integer zero" in s for s in r["findings"]))


if __name__ == "__main__":
    unittest.main()

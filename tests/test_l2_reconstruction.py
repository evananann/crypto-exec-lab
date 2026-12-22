"""Known-truth and fault-injection tests for the normalized offline L2 contract."""

from contextlib import redirect_stdout
from copy import deepcopy
from dataclasses import FrozenInstanceError
from decimal import Decimal
from fractions import Fraction
import io
import json
import random
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from research.marketdata import l2, replay


def snapshot(**changes):
    return dict(
        schema_version="normalized-l2-v1",
        event_id="s1",
        venue="synthetic-okx",
        instrument="BTC-USDT-SWAP",
        quantity_unit="BTC",
        clock_id="fixture-clock",
        connection_id="c1",
        kind="snapshot",
        sequence=100,
        previous_sequence=None,
        received_ns=100,
        available_ns=110,
        bids=[[str(100 - i), str(i + 1)] for i in range(5)],
        asks=[[str(101 + i), str(5 - i)] for i in range(5)],
        **changes,
    )


def delta(**changes):
    result = snapshot()
    result.update(
        event_id="d1",
        kind="delta",
        sequence=101,
        previous_sequence=100,
        received_ns=200,
        available_ns=210,
        bids=[],
        asks=[],
    )
    result.update(changes)
    return result


class ReconstructionTests(unittest.TestCase):
    def book(self, **changes):
        return l2.L2Book("synthetic-okx", "BTC-USDT-SWAP", "fixture-clock", **changes)

    def view(self, book, cutoff=211, age=1000):
        return book.view(cutoff_ns=cutoff, max_age_ns=age)

    def ready(self):
        book = self.book()
        self.assertEqual(book.apply(snapshot()).status, "APPLIED")
        return book

    def test_initial_snapshot_has_exact_ordering_and_imbalance(self):
        book = self.ready()
        view = self.view(book)
        self.assertEqual(view.bids[0], (Decimal("100"), Decimal("1")))
        self.assertEqual(view.asks[0], (Decimal("101"), Decimal("5")))
        self.assertEqual(view.imbalance(1), Fraction(-2, 3))
        self.assertEqual(view.imbalance(5), 0)
        self.assertIsNone(view.imbalance(10))
        self.assertEqual(view.quantity_unit, "BTC")

    def test_absolute_updates_deletions_and_insertions(self):
        book = self.ready()
        change = delta(bids=[["100", "2"], ["95", "1"]], asks=[["101", "0"], ["106", "1"]])
        self.assertEqual(book.apply(change).reason, "CONTIGUOUS_DELTA")
        view = self.view(book)
        self.assertEqual(view.bids[0][1], 2)  # Replaces 1; does not add 2.
        self.assertEqual(view.asks[0][0], 102)
        self.assertEqual(view.imbalance(1), Fraction(-1, 3))
        self.assertEqual(view.imbalance(5), Fraction(5, 27))
        self.assertEqual(len(view.bids), 6)

    def test_zero_delete_for_absent_price_is_noop(self):
        book = self.ready()
        self.assertEqual(book.apply(delta(bids=[["80", "0"]])).status, "APPLIED")
        self.assertEqual(len(self.view(book).bids), 5)

    def test_gap_clears_all_prices_and_cannot_be_filled_by_later_delta(self):
        book = self.ready()
        receipt = book.apply(delta(sequence=103, previous_sequence=102))
        self.assertEqual(receipt.reason, "SEQUENCE_GAP_OR_REGRESSION")
        self.assertTrue(receipt.snapshot_required)
        self.assertIsNone(self.view(book))
        receipt = book.apply(
            delta(
                event_id="later",
                sequence=104,
                previous_sequence=103,
                received_ns=300,
                available_ns=310,
            )
        )
        self.assertEqual(receipt.reason, "SNAPSHOT_REQUIRED")
        self.assertIsNone(self.view(book, cutoff=311))

    def test_recovery_snapshot_replaces_entire_state(self):
        book = self.ready()
        book.invalidate()
        fresh = snapshot()
        fresh.update(
            event_id="s2",
            sequence=1,
            received_ns=300,
            available_ns=310,
            bids=[["90", "2"]],
            asks=[["110", "3"]],
        )
        self.assertEqual(book.apply(fresh).reason, "VALID_SNAPSHOT")
        self.assertEqual(self.view(book, cutoff=311).bids, ((Decimal("90"), Decimal("2")),))
        self.assertIsNone(self.view(book, cutoff=311).imbalance(5))

    def test_reconnect_requires_snapshot_and_old_connection_cannot_resume(self):
        book = self.ready()
        self.assertEqual(book.apply(delta(connection_id="c2")).reason, "SNAPSHOT_REQUIRED")
        fresh = snapshot()
        fresh.update(
            event_id="s2", connection_id="c2", sequence=1, received_ns=300, available_ns=310
        )
        self.assertEqual(book.apply(fresh).status, "APPLIED")
        old = snapshot()
        old.update(event_id="old", received_ns=400, available_ns=410)
        self.assertEqual(book.apply(old).status, "REJECTED")
        self.assertIsNone(self.view(book, cutoff=411))

    def test_regression_or_reset_never_silently_replaces_current_book(self):
        for change in [
            delta(sequence=100),
            delta(previous_sequence=99),
            delta(sequence=99, previous_sequence=98),
            snapshot(),
        ]:
            book = self.ready()
            if change["kind"] == "snapshot":
                change.update(event_id="s2", received_ns=200, available_ns=210)
            self.assertEqual(book.apply(change).status, "REJECTED")
            self.assertIsNone(self.view(book))

    def test_exact_adjacent_duplicate_is_idempotent_and_not_fresher(self):
        book = self.ready()
        before = self.view(book)
        copy = deepcopy(snapshot())
        receipt = book.apply(copy)
        self.assertEqual(receipt.status, "DUPLICATE")
        self.assertEqual(self.view(book), before)
        self.assertIsNone(self.view(book, cutoff=1000, age=100))

    def test_changed_duplicate_id_or_nonadjacent_reuse_invalidates(self):
        book = self.ready()
        changed = snapshot()
        changed["bids"][0][1] = "2"
        self.assertEqual(book.apply(changed).status, "REJECTED")
        self.assertIsNone(self.view(book))
        book = self.ready()
        book.apply(delta())
        self.assertEqual(
            book.apply(
                delta(
                    event_id="s1",
                    sequence=102,
                    previous_sequence=101,
                    received_ns=300,
                    available_ns=310,
                )
            ).status,
            "REJECTED",
        )

    def test_strict_availability_boundary_and_no_historical_backfill(self):
        book = self.ready()
        self.assertIsNone(self.view(book, cutoff=110))
        old = self.view(book, cutoff=111)
        self.assertIsNotNone(old)
        book.apply(delta(bids=[["100", "2"]]))
        self.assertIsNone(self.view(book, cutoff=200))
        self.assertEqual(old.bids[0][1], 1)
        self.assertEqual(self.view(book).bids[0][1], 2)

    def test_staleness_uses_receipt_not_delayed_processing(self):
        book = self.ready()
        book.apply(delta(available_ns=900))
        self.assertIsNone(self.view(book, cutoff=901, age=100))
        self.assertIsNotNone(self.view(book, cutoff=901, age=701))

    def test_source_or_admission_clock_regressions_and_future_receipt_fail_closed(self):
        for changes in [
            dict(received_ns=99),
            dict(available_ns=109, received_ns=109),
            dict(received_ns=211, available_ns=210),
        ]:
            book = self.ready()
            self.assertEqual(book.apply(delta(**changes)).status, "REJECTED")
            self.assertIsNone(self.view(book))

    def test_crossed_or_empty_side_never_exposes_partial_update(self):
        for changes in [
            dict(bids=[["102", "1"]]),
            dict(asks=[[str(101 + i), "0"] for i in range(5)]),
        ]:
            book = self.ready()
            old = self.view(book)
            self.assertEqual(book.apply(delta(**changes)).status, "REJECTED")
            self.assertIsNone(self.view(book))
            self.assertEqual(old.bids[0][0], 100)

    def test_contract_units_venue_instrument_and_clock_cannot_be_guessed(self):
        for field, value in [
            ("quantity_unit", "contracts"),
            ("venue", "binance"),
            ("instrument", "BTC-USDC-SWAP"),
            ("clock_id", "different-clock"),
        ]:
            book = self.ready()
            self.assertEqual(book.apply(delta(**{field: value})).status, "REJECTED")
            self.assertIsNone(self.view(book))

    def test_invalid_numeric_types_and_levels(self):
        bad = ["NaN", "Infinity", "1e2", "-0", "-1", "", ".", 1.0, True, "9" * 49]
        for value in bad:
            book = self.ready()
            with self.subTest(value=value):
                self.assertEqual(book.apply(delta(bids=[["100", value]])).status, "REJECTED")
                self.assertIsNone(self.view(book))
        for changes in [
            dict(sequence=True),
            dict(sequence=2**63),
            dict(previous_sequence=None),
            dict(bids=[["0", "1"]]),
            dict(bids=[["100", "1"], ["100.0", "2"]]),
            dict(asks=[["101", "1", "0"]]),
        ]:
            self.assertEqual(self.ready().apply(delta(**changes)).status, "REJECTED")

    def test_snapshot_zero_quantity_and_missing_fields_rejected(self):
        bad = snapshot()
        bad["bids"][0][1] = "0"
        self.assertEqual(self.book().apply(bad).status, "REJECTED")
        for field in l2.FIELDS:
            bad = snapshot()
            del bad[field]
            self.assertEqual(self.book().apply(bad).status, "REJECTED")
        bad = snapshot()
        bad["target_bps"] = "1"
        self.assertEqual(self.book().apply(bad).status, "REJECTED")

    def test_level_and_event_budgets_stop_instead_of_truncating(self):
        book = self.book(max_levels=5)
        book.apply(snapshot())
        self.assertEqual(book.apply(delta(bids=[["95", "1"]])).status, "REJECTED")
        self.assertIsNone(self.view(book))
        with patch.object(l2, "MAX_EVENTS", 1):
            book = self.ready()
            self.assertEqual(book.apply(delta()).status, "REJECTED")
        with patch.object(l2, "MAX_CHANGES", 1):
            self.assertEqual(self.book().apply(snapshot()).status, "REJECTED")

    def test_views_and_receipts_are_immutable_and_input_objects_are_not_retained(self):
        event = snapshot()
        book = self.book()
        receipt = book.apply(event)
        view = self.view(book)
        event["bids"][0][1] = "999"
        self.assertEqual(self.view(book), view)
        with self.assertRaises(FrozenInstanceError):
            view.sequence = 999
        with self.assertRaises(FrozenInstanceError):
            receipt.status = "INVALID"

    def test_reference_reconstruction_across_five_hundred_seeded_updates(self):
        book = self.ready()
        reference = {
            "bids": {int(p): int(q) for p, q in snapshot()["bids"]},
            "asks": {int(p): int(q) for p, q in snapshot()["asks"]},
        }
        rng = random.Random(713)
        for i in range(500):
            side = rng.choice(["bids", "asks"])
            price = rng.randint(96, 100) if side == "bids" else rng.randint(101, 105)
            qty = rng.randint(0, 8)
            if len(reference[side]) == 1:
                qty = max(qty, 1)
            if qty:
                reference[side][price] = qty
            else:
                reference[side].pop(price, None)
            event = delta(
                event_id=f"update-{i}",
                sequence=101 + i,
                previous_sequence=100 + i,
                received_ns=1000 + i * 10,
                available_ns=1001 + i * 10,
                **{side: [[str(price), str(qty)]]},
            )
            self.assertEqual(book.apply(event).status, "APPLIED")
            view = self.view(book, cutoff=1002 + i * 10)
            for name in ["bids", "asks"]:
                expected = sorted(reference[name].items(), reverse=name == "bids")
                self.assertEqual(list(getattr(view, name)), expected)
            for n in [1, 3, 5, 10]:
                if min(len(reference["bids"]), len(reference["asks"])) < n:
                    self.assertIsNone(view.imbalance(n))
                else:
                    b = sum(q for _, q in sorted(reference["bids"].items(), reverse=True)[:n])
                    a = sum(q for _, q in sorted(reference["asks"].items())[:n])
                    self.assertEqual(view.imbalance(n), Fraction(b - a, b + a))

    def test_decimal_precision_is_not_rounded_by_ambient_context(self):
        book = self.book()
        event = snapshot()
        event.update(
            bids=[["100.00000000000000000000000000001", "0.00000000000000000000000000001"]],
            asks=[["100.00000000000000000000000000002", "0.00000000000000000000000000002"]],
        )
        self.assertEqual(book.apply(event).status, "APPLIED")
        self.assertEqual(self.view(book).imbalance(1), Fraction(-1, 3))

    def test_invalid_queries_and_configuration(self):
        for values in [("", "x", "c"), ("v", "i", "")]:
            with self.assertRaises(ValueError):
                l2.L2Book(*values)
        for value in [0, True, 5001]:
            with self.assertRaises(ValueError):
                self.book(max_levels=value)
            with self.assertRaises(ValueError):
                self.view(self.ready()).imbalance(value)
        for cutoff, age in [(-1, 100), (111, True), (111, -1)]:
            with self.assertRaises(ValueError):
                self.view(self.ready(), cutoff, age)


class ReplayTests(unittest.TestCase):
    def test_known_demo_retains_gap_waiting_and_reconnect_failures(self):
        with replay.DEMO.open("rb") as stream:
            value = replay.replay(
                stream, venue="synthetic-okx", instrument="BTC-USDT-SWAP", clock_id="fixture-clock"
            )
        self.assertEqual(value["counts"], {"APPLIED": 4, "DUPLICATE": 1, "REJECTED": 3})
        self.assertEqual(len(value["events"]), 8)
        self.assertEqual(value["events"][1]["book"]["exact_top_n_imbalance"]["5"], ["5", "27"])
        self.assertTrue(
            all(r["book"] is None for r in value["events"] if r["status"] == "REJECTED")
        )
        for key in [
            "native_feed_decoder_implemented",
            "units_independently_verified",
            "clocks_qualified",
            "execution_calibrated",
            "deployment_authorized",
        ]:
            self.assertIs(value[key], False)
        self.assertEqual(value["new_market_observations"], 0)

    def test_json_duplicate_keys_nonfinite_and_oversized_input_rejected(self):
        for raw in [b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b"{", b""]:
            with self.assertRaises(ValueError):
                l2.decode(raw)
        with patch.object(l2, "MAX_LINE_BYTES", 3), self.assertRaises(ValueError):
            l2.decode(b"{}  ")

    def test_replay_budget_and_empty_input_fail(self):
        with self.assertRaises(ValueError):
            replay.replay(io.BytesIO(), venue="v", instrument="i", clock_id="c")
        with (
            replay.DEMO.open("rb") as stream,
            patch.object(replay, "MAX_REPLAY_EVENTS", 1),
            self.assertRaises(ValueError),
        ):
            replay.replay(
                stream, venue="synthetic-okx", instrument="BTC-USDT-SWAP", clock_id="fixture-clock"
            )

    def test_cli_repeats_exactly_and_does_not_leak_private_paths(self):
        first, second = io.StringIO(), io.StringIO()
        with redirect_stdout(first):
            self.assertEqual(replay.main(["--demo"]), 0)
        with redirect_stdout(second):
            self.assertEqual(replay.main(["--demo"]), 0)
        self.assertEqual(first.getvalue(), second.getvalue())
        self.assertTrue(json.loads(first.getvalue())["synthetic_demo"])
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "private-missing"
            log = io.StringIO()
            with redirect_stdout(log):
                self.assertEqual(
                    replay.main(
                        [
                            "--input",
                            str(path),
                            "--venue",
                            "v",
                            "--instrument",
                            "i",
                            "--clock-id",
                            "c",
                        ]
                    ),
                    2,
                )
            self.assertNotIn(temp, log.getvalue())
            log = io.StringIO()
            with redirect_stdout(log):
                self.assertEqual(replay.main(["--demo", "--venue", "v"]), 2)


if __name__ == "__main__":
    unittest.main()

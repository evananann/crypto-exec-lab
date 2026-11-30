"""Native-clock price reconstruction controls, independent of trading protocols."""

import io
import json
import unittest
import numpy as np
from research.autolab.native_grid import Book, Sampler, sample_okx, query_grids, design


def row(stamp, bids, asks, action="update"):
    return dict(
        instId="BTC-USDT-SWAP",
        ts=stamp,
        action=action,
        bids=[[str(p), str(q), "1"] for p, q in bids],
        asks=[[str(p), str(q), "1"] for p, q in asks],
    )


class NativeGridTests(unittest.TestCase):
    def test_strict_before_same_timestamp_and_no_end_extension(self):
        rows = [
            row(10, [(99, 1)], [(101, 1)], "snapshot"),
            row(20, [(100, 1)], []),
            row(20, [(100.5, 1)], []),
            row(30, [], []),
        ]
        data, _ = sample_okx(
            io.BytesIO(b"".join((json.dumps(r) + "\n").encode() for r in rows)),
            [10, 20, 21, 30, 31],
        )
        np.testing.assert_array_equal(data["state"], [0, 1, 1, 1, 0])
        np.testing.assert_array_equal(data["bid"], [0, 99, 100.5, 100.5, 0])
        np.testing.assert_array_equal(data["line"], [0, 1, 3, 3, 0])

    def test_deletion_and_fresh_snapshot(self):
        book = Book()
        book.apply(row(1, [(99, 1), (98, 1)], [(101, 1)], "snapshot"))
        book.apply(row(2, [(99, 0)], []))
        self.assertEqual(book.top(), [98, 101])
        book.apply(row(3, [(102, 1)], []))
        self.assertFalse(book.valid)
        book.apply(row(4, [(102, 0)], []))
        self.assertFalse(book.valid)
        book.apply(row(5, [(99, 1)], [(101, 1)], "snapshot"))
        self.assertTrue(book.valid)

    def test_overflow_is_unavailable_without_cropping(self):
        book = Book()
        book.apply(row(1, [(1000 - i, 1) for i in range(400)], [(1001, 1)], "snapshot"))
        book.apply(row(2, [(600, 1)], []))
        self.assertFalse(book.valid)
        self.assertEqual(len(book.levels["bids"]), 401)

    def test_empty_side_and_regression(self):
        book = Book()
        book.apply(row(1, [(99, 1)], [(101, 1)], "snapshot"))
        book.apply(row(2, [(99, 0)], []))
        self.assertFalse(book.valid)
        sampler = Sampler([10, 20])
        sampler.update(15, 1, 99, 101, 1)
        with self.assertRaisesRegex(ValueError, "regressed"):
            sampler.update(14, 2, 99, 101, 1)
        with self.assertRaises(ValueError):
            Sampler([1, 1])

    def test_exact_precommitted_grids(self):
        times, grids = query_grids(design())
        self.assertEqual(len(times), 86400)
        self.assertTrue(np.all(np.diff(grids["binance"]) > 0))
        self.assertIn(times[100] - 100 - 5000, grids["binance"])

    def test_heap_repeated_delete_reinsert_matches_dictionary(self):
        book = Book()
        book.apply(row(1, [(99, 1), (98, 1)], [(101, 1)], "snapshot"))
        for i in range(1200):
            book.apply(row(i + 2, [(99, 0)], []))
            self.assertEqual(book.top()[0], 98)
            book.apply(row(i + 2, [(99, 1)], []))
            self.assertEqual(book.top()[0], max(book.levels["bids"]))

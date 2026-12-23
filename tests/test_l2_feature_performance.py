"""Exact differential features and retained, non-thresholded component timings."""

from contextlib import redirect_stdout
from dataclasses import replace
from decimal import Decimal as D
from fractions import Fraction as F
import io
import json
from pathlib import Path
import random
import shutil
import tempfile
import unittest

from research.marketdata import l2, l2_features as baseline, l2_features_fast as fast
from research.marketdata import l2_feature_benchmark as bench, l2_feature_performance as report


def view(depth=10):
    return l2.View(
        "okx",
        "BTC-USDT-SWAP",
        "BTC",
        "clock",
        "connection",
        1,
        10,
        tuple((D(10000) - D(".1") * i, D(i + 1) / 100) for i in range(depth)),
        tuple((D("10000.1") + D(".1") * i, D(i + 2) / 100) for i in range(depth)),
    )


class ArithmeticTests(unittest.TestCase):
    def test_known_truth_and_missing_depths(self):
        for depth in [1, 2, 4, 5, 9, 10, 11, 400, 5000]:
            with self.subTest(depth=depth):
                self.assertEqual(fast.compute(view(depth)), baseline.compute(view(depth)))

    def test_random_decimal_books_exactly_match_reference(self):
        rng = random.Random(2026)
        for _ in range(120):
            depth = rng.choice([1, 5, 9, 10, 20, 400])
            v = view(depth)
            v = replace(
                v,
                bids=tuple((p, D(rng.randrange(1, 100000)) / 1000000) for p, q in v.bids),
                asks=tuple((p, D(rng.randrange(1, 100000)) / 1000000) for p, q in v.asks),
            )
            self.assertEqual(fast.compute(v), baseline.compute(v))

    def test_malformed_tail_beyond_feature_depth_is_still_rejected(self):
        v = view(400)
        bad = [
            replace(v, bids=v.bids[:-1] + ((v.bids[-1][0], D(0)),)),
            replace(v, bids=v.bids[:-1] + (v.bids[0],)),
            replace(v, asks=v.asks[:-2] + (v.asks[-1], v.asks[-2])),
            replace(v, asks=v.asks[:-1] + ((D("Infinity"), D(1)),)),
            replace(v, asks=v.asks[:-1] + ((v.asks[-1][0], D("NaN")),)),
        ]
        for candidate in bad:
            for compute in [baseline.compute, fast.compute]:
                with self.assertRaises((ValueError, ArithmeticError)):
                    compute(candidate)

    def test_crossed_empty_oversized_or_wrong_unit_rejected(self):
        v = view()
        for bad in [
            replace(v, quantity_unit="contracts"),
            replace(v, bids=()),
            replace(v, asks=((D(1), D(1)),)),
            view(5001),
        ]:
            with self.assertRaises(ValueError):
                fast.compute(bad)

    def test_non_native_values_keep_reference_semantics(self):
        v = view()
        for convert in [F, str, float, int]:
            mixed = replace(v, bids=tuple((convert(p), q) for p, q in v.bids[:1]), asks=v.asks[:1])
            self.assertEqual(fast.compute(mixed), baseline.compute(mixed))

    def test_custom_view_uses_its_reference_contract(self):
        class Custom(l2.View):
            def imbalance(self, depth):
                return F(1, 7)

        v = view()
        custom = Custom(**v.__dict__)
        self.assertEqual(fast.compute(custom), baseline.compute(custom))
        self.assertEqual(fast.compute(custom)["imbalance"]["10"], ["1", "7"])

    def test_all_retained_original_views_match(self):
        values = bench.views()
        self.assertEqual(len(values), 90)
        self.assertEqual(bench.digest(values, baseline.compute), bench.digest(values, fast.compute))


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def copy(self):
        out = self.root / "report"
        shutil.copytree(report.PUBLICATION, out)
        return out

    def test_recorded_rounds_and_limits_are_retained(self):
        r = report.verify(report.PUBLICATION)
        self.assertEqual(r["view_count"], 90)
        self.assertEqual(r["paired_rounds"], 7)
        self.assertEqual(len(r["paired_batch_speedup_ratios"]), 7)
        self.assertEqual(r["reference_batch_ns"]["count"], 7)
        self.assertEqual(r["candidate_batch_ns"]["count"], 7)
        self.assertEqual(r["prior_ready_slots"], 6)
        self.assertEqual(r["prior_scheduled_slots"], 200)
        for key in [
            "live_delivery_remeasured",
            "optimized_path_selected_for_live_use",
            "independent_holdout",
            "statistical_inference_performed",
            "clocks_qualified",
            "deployment_authorized",
        ]:
            self.assertIs(r[key], False)
        self.assertEqual(r["fresh_financial_observations"], 0)

    def test_altered_timing_cannot_be_reindexed_as_original(self):
        out = self.copy()
        p = out / "source/measurements.json"
        r = json.loads(p.read_bytes())
        r["rounds"][0]["batch_ns"]["candidate"] = 1
        p.write_text(json.dumps(r))
        with self.assertRaises(ValueError):
            report.verify(out)

    def test_dropped_round_and_changed_output_claim_block(self):
        out = self.copy()
        p = out / "result.json"
        r = json.loads(p.read_bytes())
        r["paired_rounds"] = 6
        p.write_text(json.dumps(r))
        with self.assertRaises(ValueError):
            report.verify(out)

    def test_source_code_bindings_precede_measurements(self):
        out = self.copy()
        r = json.loads((out / "source/methods.json").read_bytes())
        self.assertEqual(r, bench.methods())
        self.assertEqual(json.loads((out / "source/plan.json").read_bytes()), bench.PLAN)

    def test_symlinks_and_existing_output_block(self):
        out = self.copy()
        (out / "source/surprise").symlink_to(out / "result.json")
        with self.assertRaises(ValueError):
            report.verify(out)
        with self.assertRaises(ValueError):
            bench.run(out)

    def test_cli_sanitizes_private_path(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = report.main(["verify", "--out", str(self.root / "private-token")])
        self.assertEqual(code, 2)
        self.assertNotIn("private-token", output.getvalue())


if __name__ == "__main__":
    unittest.main()

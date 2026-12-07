"""Conditional paired resampling must preserve weights and refuse false precision."""

import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from research.bot import core, maker_fill_uncertainty as u


class FillUncertaintyTests(unittest.TestCase):
    def setUp(self):
        self.plan = core.strict_json(u.PLAN.read_bytes())
        self.split = core.strict_json(u.baseline.PLAN.read_bytes())
        self.pred = core.strict_json(u.baseline.PREDICTIONS.read_bytes())
        self.source = core.strict_json(u.baseline.LIFECYCLE.read_bytes())

    def evaluate(self):
        return u.evaluate(self.plan, self.split, self.pred, self.source)

    def expand(self, n=24, constant=False):
        """Repeat synthetic lifecycle templates with distinct IDs, never real observations."""
        templates = copy.deepcopy(self.source)
        self.source["declared_order_ids"] = templates["declared_order_ids"][:3]
        self.source["events"] = [
            e for e in templates["events"] if not e["order_id"].startswith("evaluation-")
        ]
        self.pred["predictions"] = []
        for i in range(n):
            template = templates["declared_order_ids"][3 + (0 if constant else i % 3)]
            identifier = f"unit-only-{i}"
            rows = [e for e in templates["events"] if e["order_id"] == template]
            origin = min(e["local_ns"] for e in rows)
            offset = 2000000000 + i * 100000000 - origin
            self.source["declared_order_ids"].append(identifier)
            for e in rows:
                self.source["events"].append(
                    dict(e, order_id=identifier, local_ns=e["local_ns"] + offset)
                )
            self.pred["predictions"].append(
                dict(
                    order_id=identifier,
                    local_prediction_ns=1990000000 + i * 100000000,
                    probability_any_fill="0.7" if constant else ("0.7", "0.6", "0.4")[i % 3],
                    expected_fill_fraction="0.5",
                )
            )
        self.source["events"].sort(key=lambda e: e["local_ns"])
        self.plan["calendar_end_ns"] = 1950000000 + n * 100000000
        self.plan["replications"] = 100

    def test_tiny_example_does_not_resample_or_invent_interval(self):
        with patch.object(u, "resample", side_effect=AssertionError("must not resample")):
            r = self.evaluate()
        self.assertEqual(r["status"], "POINT_ESTIMATE_ONLY_INSUFFICIENT_BLOCKS")
        self.assertEqual((r["occupied_blocks"], r["empty_blocks"], r["scored_orders"]), (3, 0, 3))
        self.assertEqual(r["maximum_observed_record_span_ns"], 70000000)
        self.assertIsNone(r["uncertainty"])
        self.assertFalse(r["statistical_resampling_performed"])
        parent = u.baseline.evaluate(self.split, self.pred, self.source)
        self.assertAlmostEqual(
            r["point_error_reduction"],
            float(parent["primary_error_reduction_vs_development_prior"]),
        )
        self.assertIn("No interval or standard error is estimated", u.render(r)[0])

    def test_complete_pipeline_resamples_pairs_reproducibly_without_promotion(self):
        self.expand()
        before = copy.deepcopy((self.plan, self.split, self.pred, self.source))
        r = self.evaluate()
        self.assertEqual(r, self.evaluate())
        self.assertEqual(r["status"], "CONDITIONAL_EXPLORATORY_UNCERTAINTY")
        self.assertEqual(r["occupied_blocks"], 24)
        self.assertGreater(r["uncertainty"]["standard_error"], 0)
        for flag in (
            "formal_conclusion_authorized",
            "population_significance_established",
            "out_of_time_validation_established",
            "execution_model_validated",
            "candidate_selected",
            "deployment_authorized",
        ):
            self.assertFalse(r[flag])
        self.assertEqual(before, (self.plan, self.split, self.pred, self.source))
        for private in self.source["declared_order_ids"] + [self.source["session_id"]]:
            self.assertNotIn(private, core.encoded(r).decode())

    def test_weighted_point_and_draws_match_hand_reproduction(self):
        counts = [1, 9] * 10
        totals = [0.8, -0.9] * 10
        r = u.resample(totals, counts, 100, 17)
        self.assertAlmostEqual(r["point_estimate"], -0.01)
        self.assertNotAlmostEqual(r["point_estimate"], np.mean(np.array(totals) / counts))
        rng = np.random.default_rng(17)
        draws = []
        for _ in range(100):
            idx = rng.integers(0, 20, size=20)
            draws.append(np.array(totals)[idx].sum() / np.array(counts)[idx].sum())
        np.testing.assert_allclose(r["interval_95"], np.percentile(draws, [2.5, 97.5]))
        self.assertAlmostEqual(r["standard_error"], np.std(draws, ddof=1))

    def test_orders_in_same_clock_block_are_resampled_together(self):
        self.expand(48)
        self.plan["block_ns"] = 200000000
        r = self.evaluate()
        prior = 2 / 3
        gains = [
            (prior - (0 if i % 3 == 2 else 1)) ** 2
            - (float(p["probability_any_fill"]) - (0 if i % 3 == 2 else 1)) ** 2
            for i, p in enumerate(self.pred["predictions"])
        ]
        expected = u.resample([sum(gains[i : i + 2]) for i in range(0, 48, 2)], [2] * 24, 100, 42)
        self.assertEqual(r["occupied_blocks"], 24)
        np.testing.assert_allclose(r["uncertainty"]["interval_95"], expected["interval_95"])
        self.assertAlmostEqual(r["uncertainty"]["standard_error"], expected["standard_error"])

    def test_empty_clock_blocks_visible_but_do_not_change_conditional_resampling(self):
        self.expand()
        before = self.evaluate()
        self.plan["calendar_end_ns"] += 1000000000
        after = self.evaluate()
        self.assertEqual(after["empty_blocks"], 10)
        self.assertEqual(before["uncertainty"], after["uncertainty"])
        self.assertIn("conditional on observed order arrivals", after["scope"])

    def test_degenerate_blocks_do_not_create_zero_width_interval(self):
        self.expand(constant=True)
        r = self.evaluate()
        self.assertEqual(r["status"], "POINT_ESTIMATE_ONLY_DEGENERATE_BLOCKS")
        self.assertIsNone(r["uncertainty"])
        self.assertFalse(r["statistical_resampling_performed"])

    def test_full_prediction_coverage_required(self):
        self.plan["calendar_end_ns"] -= self.plan["block_ns"]
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_block_cannot_be_shorter_than_observed_receipt_span(self):
        self.plan["block_ns"] = 50000000
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_duplicate_receipt_span_is_not_ignored(self):
        rows = [
            e
            for e in self.source["events"]
            if e["order_id"] == "evaluation-maker-partial" and e["kind"] == "fill"
        ]
        rows[-1]["local_ns"] += 100000000
        self.source["events"].sort(key=lambda e: e["local_ns"])
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_incomplete_parent_never_gets_point_or_interval(self):
        self.source["events"] = [
            e
            for e in self.source["events"]
            if not (e["order_id"] == "evaluation-maker-filled" and e["kind"] == "ack")
        ]
        r = self.evaluate()
        self.assertEqual(r["status"], "NOT_SCORABLE_PARENT_BENCHMARK")
        self.assertIsNone(r["point_error_reduction"])
        self.assertIsNone(r["uncertainty"])

    def test_plan_types_identity_and_resource_limits(self):
        for key, value in [
            ("schema_version", True),
            ("family", "other"),
            ("session_id", None),
            ("clock", "venue_time_ms"),
            ("block_ns", 0),
            ("block_ns", True),
            ("replications", 99),
            ("replications", 20001),
            ("seed", -1),
            ("calendar_start_ns", self.split["split_local_ns"]),
            ("calendar_end_ns", 2250000001),
        ]:
            plan = dict(self.plan, **{key: value})
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                u.evaluate(plan, self.split, self.pred, self.source)
        self.expand(101)
        self.plan["replications"] = 20000
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_resampling_rejects_nonfinite_invalid_counts_and_budgets(self):
        for totals, counts, reps, seed in [
            ([float("nan")] * 20, [1] * 20, 100, 0),
            ([2] * 20, [1] * 20, 100, 0),
            ([0] * 20, [True] * 20, 100, 0),
            ([0] * 19, [1] * 19, 100, 0),
            ([0] * 101, [1] * 101, 20000, 0),
            ([0] * 20, [1] * 20, 100, True),
        ]:
            with self.assertRaises(ValueError):
                u.resample(totals, counts, reps, seed)

    def test_positive_interval_is_still_not_economic_or_population_evidence(self):
        self.expand()
        for i, p in enumerate(self.pred["predictions"]):
            p["probability_any_fill"] = "0.01" if i % 3 == 2 else "0.99"
        r = self.evaluate()
        self.assertGreater(r["uncertainty"]["interval_95"][0], 0)
        self.assertFalse(r["deployment_authorized"])
        self.assertFalse(r["population_significance_established"])


class ArtifactTests(unittest.TestCase):
    def args(self):
        return u.PLAN, u.baseline.PLAN, u.baseline.PREDICTIONS, u.baseline.LIFECYCLE

    def test_roundtrip_reindexed_tampering_and_extra_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            r = u.run(*self.args(), out)
            self.assertEqual(r, u.verify(*self.args(), out))
            r["formal_conclusion_authorized"] = True
            (out / "result.json").write_bytes(core.encoded(r))
            (out / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                )
            )
            with self.assertRaises(ValueError):
                u.verify(*self.args(), out)
            (out / "extra").write_text("unknown")
            with self.assertRaises(ValueError):
                u.verify(*self.args(), out)

    def test_changed_plan_report_and_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / "plan.json"
            plan.write_bytes(u.PLAN.read_bytes())
            args = (plan, *self.args()[1:])
            out = Path(tmp) / "run"
            u.run(*args, out)
            p = core.strict_json(plan.read_bytes())
            p["seed"] += 1
            plan.write_bytes(core.encoded(p))
            with self.assertRaises(ValueError):
                u.verify(*args, out)
            plan.write_bytes(u.PLAN.read_bytes())
            (out / "report.md").write_text("edited")
            (out / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                )
            )
            with self.assertRaises(ValueError):
                u.verify(*args, out)
            link = Path(tmp) / "link"
            link.symlink_to(plan)
            with self.assertRaises(ValueError):
                u.calculate(link, *args[1:])

    def test_supplied_evidence_cannot_write_into_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            pred = core.strict_json(u.baseline.PREDICTIONS.read_bytes())
            src = core.strict_json(u.baseline.LIFECYCLE.read_bytes())
            pred["evidence_kind"] = src["evidence_kind"] = "user_supplied"
            pp, sp = Path(tmp) / "pred.json", Path(tmp) / "source.json"
            core.save(pp, pred)
            core.save(sp, src)
            with self.assertRaises(ValueError):
                u.run(
                    u.PLAN, u.baseline.PLAN, pp, sp, core.ROOT / "reports/not-created-uncertainty"
                )
            r = u.run(u.PLAN, u.baseline.PLAN, pp, sp, Path(tmp) / "run")
            self.assertFalse(r["out_of_time_validation_established"])

    def test_sealed_input_cannot_be_changed_by_nested_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            pp = Path(tmp) / "plan.json"
            pp.write_bytes(u.PLAN.read_bytes())
            (Path(tmp) / "checksums.json").write_text("{}")
            with self.assertRaises(ValueError):
                u.run(pp, *self.args()[1:], Path(tmp) / "nested")


class HTTPTests(unittest.TestCase):
    def test_readonly_routes_origin_guard_and_sanitized_failure(self):
        from http.server import ThreadingHTTPServer
        from threading import Thread
        from urllib.error import HTTPError
        from urllib.request import Request, build_opener, ProxyHandler
        import json
        from research.bot.server import handler

        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "store"
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(store))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            url = f"http://127.0.0.1:{server.server_port}"
            try:
                with opener.open(url + "/maker-fill-uncertainty", timeout=20) as response:
                    r = json.load(response)
                self.assertIsNone(r["uncertainty"])
                with opener.open(url + "/maker-fill-uncertainty.html", timeout=20) as response:
                    self.assertIn(b"No interval or standard error is estimated", response.read())
                self.assertEqual(list(store.iterdir()), [])
                with self.assertRaises(HTTPError) as error:
                    opener.open(
                        Request(
                            url + "/maker-fill-uncertainty",
                            headers={"Origin": "https://example.com"},
                        )
                    )
                self.assertEqual(error.exception.code, 403)
                error.exception.close()
                with (
                    patch.object(u, "example", side_effect=ValueError("private detail")),
                    self.assertRaises(HTTPError) as error,
                ):
                    opener.open(url + "/maker-fill-uncertainty")
                self.assertEqual(error.exception.code, 400)
                self.assertNotIn(b"private detail", error.exception.read())
                error.exception.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

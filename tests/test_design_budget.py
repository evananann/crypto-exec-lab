"""Planning arithmetic must never become observed inference or campaign enrollment."""

from copy import deepcopy
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from statistics import NormalDist
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from research.bot import core, design_budget as design, server


def request():
    return core.strict_json(design.EXAMPLE.read_bytes())


class DesignMathTests(unittest.TestCase):
    def test_family_error_and_all_comparison_power_allocations(self):
        r = design.evaluate(request())
        m = 4
        self.assertEqual(r["comparison_family_size"], m)
        self.assertAlmostEqual(
            r["critical_normal_quantile"], NormalDist().inv_cdf(1 - 0.05 / (2 * m))
        )
        self.assertAlmostEqual(r["marginal_power_required"], 1 - 0.2 / m)
        self.assertEqual(r["scenarios"][0]["analytic_blocks_required"], 430)
        for s in r["scenarios"]:
            self.assertGreaterEqual(
                s["at_required_blocks"]["all_comparison_power_lower_bound"], 0.8 - 1e-12
            )
            n = s["analytic_blocks_required"] - 1
            bound = design.power_bound(
                n, 0.1, s["assumed_block_sd"], r["critical_normal_quantile"], m
            )
            self.assertLess(bound["all_comparison_power_lower_bound"], 0.8)

    def test_noise_scales_required_sample_quadratically(self):
        r = design.evaluate(request())
        first = r["scenarios"][0]["analytic_blocks_required"]
        for s in r["scenarios"]:
            self.assertLessEqual(
                abs(s["analytic_blocks_required"] - first * s["sd_multiplier"] ** 2), 4
            )
        self.assertEqual([s["sd_multiplier"] for s in r["scenarios"]], [1.0, 1.5, 2.0])

    def test_larger_candidate_family_requires_more_blocks(self):
        values = []
        for count in (1, 2, 5, 20):
            p = request()
            p["candidate_count"] = count
            values.append(design.evaluate(p)["scenarios"][0]["analytic_blocks_required"])
        self.assertEqual(values, sorted(set(values)))

    def test_hurdle_is_subtracted_from_anticipated_effect(self):
        p = request()
        original = design.evaluate(p)
        p["minimum_reduction"] += 0.01
        p["anticipated_reduction"] += 0.01
        shifted = design.evaluate(p)
        self.assertAlmostEqual(
            original["improvement_above_hurdle"], shifted["improvement_above_hurdle"]
        )
        self.assertEqual(
            original["scenarios"][0]["analytic_blocks_required"],
            shifted["scenarios"][0]["analytic_blocks_required"],
        )
        p["minimum_reduction"] += 0.05
        self.assertGreater(
            design.evaluate(p)["scenarios"][0]["analytic_blocks_required"],
            original["scenarios"][0]["analytic_blocks_required"],
        )

    def test_budget_counts_complete_blocks_only_and_tiny_budget_has_no_mde(self):
        p = request()
        p["evaluation_budget_ms"] = 59999
        r = design.evaluate(p)
        for s in r["scenarios"]:
            self.assertEqual(s["complete_blocks_in_budget"], 0)
            self.assertIsNone(s["minimum_anticipated_reduction_for_budget"])
            self.assertEqual(s["at_budget"]["all_comparison_power_lower_bound"], 0)
            self.assertFalse(s["meets_conditional_design"])
        p["evaluation_budget_ms"] = 120001
        self.assertEqual(design.evaluate(p)["scenarios"][0]["complete_blocks_in_budget"], 2)

    def test_reporting_floor_is_distinct_from_analytic_sample(self):
        p = request()
        p["anticipated_reduction"] = 100
        r = design.evaluate(p)["scenarios"][0]
        self.assertEqual(r["analytic_blocks_required"], 1)
        self.assertEqual(r["blocks_required_with_reporting_floor"], 20)

    def test_minimum_detectable_reduction_hits_power_bound(self):
        r = design.evaluate(request())
        for s in r["scenarios"]:
            gap = s["minimum_anticipated_reduction_for_budget"] - request()["minimum_reduction"]
            b = design.power_bound(
                s["complete_blocks_in_budget"],
                gap,
                s["assumed_block_sd"],
                r["critical_normal_quantile"],
                4,
            )
            self.assertAlmostEqual(b["all_comparison_power_lower_bound"], 0.8)

    def test_metric_units_never_become_trading_returns(self):
        p = request()
        mae = design.evaluate(p)
        p["metric"] = "mse"
        mse = design.evaluate(p)
        self.assertEqual(mae["unit"], "bps_mae_reduction")
        self.assertEqual(mse["unit"], "bps_squared_mse_reduction")
        self.assertEqual(mae["scenarios"], mse["scenarios"])
        self.assertTrue(any("not net returns" in s for s in mse["limitations"]))

    def test_input_types_domains_and_unknown_fields_fail_closed(self):
        cases = [
            ("schema_version", True),
            ("metric", "sharpe"),
            ("evidence_kind", "verified"),
            ("candidate_count", 0),
            ("candidate_count", True),
            ("candidate_count", 21),
            ("block_ms", 1000),
            ("block_ms", 5000.0),
            ("evaluation_budget_ms", 0),
            ("development_block_sd", 0),
            ("development_block_sd", float("nan")),
            ("anticipated_reduction", float("inf")),
            ("anticipated_reduction", 0.05),
            ("minimum_reduction", -1),
            ("family_alpha", 0),
            ("family_power", 1),
            ("label_horizon_ms", True),
        ]
        for k, v in cases:
            p = request()
            p[k] = v
            with self.subTest(field=k, value=v), self.assertRaises(core.StudyError):
                design.evaluate(p)
        for p in [None, [], {}, dict(request(), unknown=1)]:
            with self.assertRaises(core.StudyError):
                design.evaluate(p)

    def test_no_outcome_access_selection_or_mutable_limit_poisoning(self):
        with patch.object(core, "ledger", side_effect=AssertionError("outcomes read")):
            r = design.evaluate(request())
        for key in [
            "outcomes_read",
            "observations_acquired",
            "candidate_selection_performed",
            "formal_power_established",
            "block_independence_verified",
            "development_variance_authenticated",
            "holdout_enrolled",
            "experiment_executed",
            "research_advancement_authorized",
            "deployment_authorized",
        ]:
            self.assertFalse(r[key])
        r["limitations"].clear()
        self.assertGreater(len(design.evaluate(request())["limitations"]), 0)


class DesignExportTests(unittest.TestCase):
    def test_example_export_recompute_and_reindexed_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "design"
            r = design.write(request(), out)
            self.assertEqual(design.verify(out), r)
            with self.assertRaises(FileExistsError):
                design.write(request(), out)
            altered = deepcopy(r)
            altered["formal_power_established"] = True
            (out / "result.json").write_bytes(core.encoded(altered))
            hashes = core.strict_json((out / "checksums.json").read_bytes())
            hashes["result.json"] = core.sha(out / "result.json")
            (out / "checksums.json").write_bytes(core.encoded(hashes))
            with self.assertRaises(core.StudyError):
                design.verify(out)

    def test_extra_files_and_symlink_outputs_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "design"
            design.write(request(), out)
            link = Path(d) / "link"
            link.symlink_to(out, target_is_directory=True)
            with self.assertRaises(core.StudyError):
                design.verify(link)
            (out / "extra").write_text("x")
            with self.assertRaises(core.StudyError):
                design.verify(out)

    def test_user_assumptions_not_persisted_in_repository(self):
        p = request()
        p["evidence_kind"] = "user_supplied_assumptions"
        out = core.ROOT / "data/raw/design-private-must-not-exist"
        self.assertFalse(out.exists())
        with self.assertRaises(core.StudyError):
            design.write(p, out)
        self.assertFalse(out.exists())
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "private"
            design.write(p, out)
            self.assertEqual(out.stat().st_mode & 0o777, 0o700)
            self.assertEqual(design.verify(out)["request"], p)

    def test_invalid_request_does_not_create_partial_directory(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "blocked"
            p = request()
            p["minimum_reduction"] = 9
            with self.assertRaises(core.StudyError):
                design.write(p, out)
            self.assertFalse(out.exists())

    def test_published_example_is_explicitly_synthetic(self):
        r = design.verify(design.PUBLICATION)
        self.assertEqual(r["request"]["evidence_kind"], "synthetic")
        self.assertFalse(r["all_scenarios_meet_conditional_design"])
        md, html = design.render(r)
        self.assertIn("Conditional planning only", md)
        self.assertIn("<title>Conditional experiment design</title>", html)

    def test_http_planning_origin_budget_validation_and_no_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            host = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(Path(d)))
            thread = Thread(target=host.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            base = f"http://127.0.0.1:{host.server_port}"

            def send(p, origin=None):
                h = {"Content-Type": "application/json"}
                if origin:
                    h["Origin"] = origin
                return opener.open(Request(base + "/design-budget", core.encoded(p), h))

            try:
                with send(request()) as response:
                    r = json.load(response)
                    self.assertEqual(r["comparison_family_size"], 4)
                    self.assertFalse(r["holdout_enrolled"])
                for p, origin, code in [
                    (request(), "https://example.com", 403),
                    ({}, None, 400),
                    (dict(request(), padding="x" * 5000), None, 400),
                ]:
                    with self.assertRaises(HTTPError) as error:
                        send(p, origin)
                    self.assertEqual(error.exception.code, code)
                with send(request()) as response:
                    self.assertEqual(response.status, 200)
                self.assertFalse(list(Path(d).rglob("*")))
            finally:
                host.shutdown()
                host.server_close()
                thread.join()

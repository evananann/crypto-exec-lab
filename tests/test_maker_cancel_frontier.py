"""Economic slopes, strict inequality intersections and immutable source-case replay."""

import copy
import hashlib
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler

from research.bot import (
    core,
    maker_case as case,
    maker_cancel_frontier as frontier,
    maker_economics as bridge,
)
from research.bot.server import handler


def constraint(a, b, h=0, identifier="test"):
    return dict(id=identifier, intercept_bps=a, slope=b, hurdle_bps=h)


class FrontierMathTests(unittest.TestCase):
    def test_upper_and_lower_constraints_intersect(self):
        r = frontier.feasible([constraint(10, -2), constraint(-1, 1)])
        self.assertEqual(r["status"], "CONDITIONAL_FEASIBLE_INTERVAL")
        self.assertAlmostEqual(r["lower_bps"], 1 + frontier.EPSILON)
        self.assertAlmostEqual(r["upper_bps"], 5 - frontier.EPSILON / 2)
        self.assertTrue(r["lower_open"] and r["upper_open"])

    def test_cost_independent_success_and_failure(self):
        r = frontier.feasible([constraint(1, 0)])
        self.assertEqual((r["lower_bps"], r["upper_bps"]), (0, 1000))
        self.assertFalse(r["lower_open"] or r["upper_open"])
        for a in (0, -1, frontier.EPSILON):
            self.assertEqual(
                frontier.feasible([constraint(a, 0)])["status"], "NO_FEASIBLE_COST_IN_DOMAIN"
            )

    def test_domain_and_conflicting_constraints(self):
        for constraints in (
            [constraint(-1, -1)],
            [constraint(-2000, 1)],
            [constraint(1, -1), constraint(-2, 1)],
        ):
            self.assertEqual(frontier.feasible(constraints)["status"], "NO_FEASIBLE_COST_IN_DOMAIN")

    def test_strict_boundary_at_domain_edge_stays_open(self):
        r = frontier.feasible([constraint(frontier.EPSILON, 1)])
        self.assertEqual(r["lower_bps"], 0)
        self.assertTrue(r["lower_open"])
        self.assertEqual(r["upper_bps"], 1000)
        self.assertFalse(r["upper_open"])

    def test_invalid_or_vacuous_constraints_rejected(self):
        for constraints in (
            [],
            [constraint(True, 1)],
            [constraint(float("nan"), 1)],
            [constraint(1, float("inf"))],
        ):
            with self.assertRaises(ValueError):
                frontier.feasible(constraints)


class FrontierEconomicTests(unittest.TestCase):
    def setUp(self):
        self.bundle = core.strict_json(bridge.EXAMPLE.read_bytes())
        self.source = bridge.evaluate(self.bundle)
        self.result = frontier.derive(self.bundle, self.source)

    def test_request_counts_define_economic_slopes(self):
        self.assertEqual(self.result["cancel_intents"], dict(candidate=4, local=3, always_keep=0))
        for w in self.result["scenarios"]:
            self.assertEqual(w["candidate_slope"], -0.8)
            self.assertEqual(w["incremental_slopes"], dict(local=-0.2, always_keep=-0.8))

    def test_affine_prediction_matches_full_replay_for_every_control(self):
        before = copy.deepcopy(self.bundle)
        for cost in (0, 0.1, 0.5, 0.95, 20, 1000):
            changed = copy.deepcopy(self.bundle)
            for s in changed["economics"]["scenarios"]:
                s["cancel_request_cost_bps"] = str(cost)
            full = bridge.evaluate(changed)["economics"]["scenarios"]
            calculated = frontier.at_cost(self.result, cost)["scenarios"]
            for expected, actual in zip(full, calculated):
                self.assertAlmostEqual(
                    expected["policy_mean_marked_utility_bps"]["candidate"],
                    actual["candidate_utility_bps"],
                    places=8,
                )
                for c in frontier.CONTROLS:
                    self.assertAlmostEqual(
                        expected["comparisons"][c]["mean_incremental_bps"],
                        actual["incremental_bps"][c],
                        places=8,
                    )
        self.assertEqual(self.bundle, before)

    def test_zero_cancel_charge_cannot_rescue_late_world(self):
        r = self.result
        self.assertEqual(r["relative_cost_interval"]["status"], "NO_FEASIBLE_COST_IN_DOMAIN")
        self.assertEqual(r["absolute_cost_interval"]["status"], "NO_FEASIBLE_COST_IN_DOMAIN")
        late = next(w for w in r["at_zero_cost"]["scenarios"] if w["id"] == "late")
        self.assertAlmostEqual(late["incremental_bps"]["local"], 0)
        self.assertEqual(late["relative_screen"], "FAIL")
        self.assertEqual(r["at_zero_cost"]["absolute_screen"], "ALL_SUPPLIED_SCENARIOS_FAIL")

    def test_relative_and_absolute_intervals_are_separate(self):
        self.bundle["economics"]["scenarios"] = self.bundle["economics"]["scenarios"][:1]
        r = frontier.derive(self.bundle, bridge.evaluate(self.bundle))
        self.assertEqual(r["relative_cost_interval"]["status"], "CONDITIONAL_FEASIBLE_INTERVAL")
        self.assertAlmostEqual(r["relative_cost_interval"]["upper_bps"], 0.95, places=7)
        self.assertTrue(r["relative_cost_interval"]["upper_open"])
        self.assertEqual(r["absolute_cost_interval"]["status"], "NO_FEASIBLE_COST_IN_DOMAIN")
        self.assertFalse(r["deployment_authorized"])

    def test_missing_outcomes_never_become_free_cost_edge(self):
        self.bundle["economics"]["opportunities"][0]["endpoint_mid_usdt"] = None
        r = frontier.derive(self.bundle, bridge.evaluate(self.bundle))
        self.assertEqual(r["status"], "NOT_ESTIMABLE")
        self.assertIsNone(r["relative_cost_interval"])
        self.assertIsNone(r["absolute_cost_interval"])
        self.assertEqual(r["at_zero_cost"]["relative_screen"], "NOT_ESTIMABLE")

    def test_altered_parent_economics_cannot_reconcile(self):
        self.source["economics"]["scenarios"][0]["comparisons"]["local"][
            "mean_incremental_bps"
        ] += 1
        with self.assertRaises(ValueError):
            frontier.derive(self.bundle, self.source)

    def test_user_cost_requires_finite_nonnegative_declared_domain(self):
        for cost in (True, -1, 1001, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                frontier.at_cost(self.result, cost)


class FrontierCaseTests(unittest.TestCase):
    def make_case(self, root):
        case.run(case.EXAMPLE, bridge.EXAMPLE, root)

    def test_roundtrip_without_modifying_case_and_reindexed_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "case"
            self.make_case(root)
            before = case.inventory(root)
            out = Path(tmp) / "frontier"
            r = frontier.run(root, out)
            self.assertEqual(frontier.verify(root, out), r)
            self.assertEqual(case.inventory(root), before)
            r["relative_cost_interval"]["status"] = "CONDITIONAL_FEASIBLE_INTERVAL"
            (out / "result.json").write_bytes(core.encoded(r))
            (out / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                )
            )
            with self.assertRaises(ValueError):
                frontier.verify(root, out)

    def test_source_integrity_is_required_before_creating_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "case"
            self.make_case(root)
            (root / "report.html").write_text("edited")
            out = Path(tmp) / "frontier"
            with self.assertRaises(ValueError):
                frontier.run(root, out)
            self.assertFalse(out.exists())

    def test_fresh_output_cannot_pollute_source_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "case"
            self.make_case(root)
            with self.assertRaises(ValueError):
                frontier.run(root, root / "frontier")
            with self.assertRaises(FileExistsError):
                frontier.run(root, Path(tmp))

    def test_private_counterfactual_frontier_stays_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = core.strict_json(bridge.EXAMPLE.read_bytes())
            bundle["economics"]["evidence_kind"] = "user_supplied_counterfactual"
            data = core.encoded(bundle)
            request = core.strict_json(case.EXAMPLE.read_bytes())
            request["evidence_sha256"] = hashlib.sha256(data).hexdigest()
            root = Path(tmp) / "case"
            case.run_bytes(core.encoded(request), data, root)
            with self.assertRaises(ValueError):
                frontier.run(root, core.ROOT / "reports/not-created-cancel-frontier")
            out = Path(tmp) / "frontier"
            r = frontier.run(root, out)
            self.assertEqual(r["evidence_kind"], "user_supplied_counterfactual")
            self.assertEqual(frontier.verify(root, out), r)

    def test_http_frontier_rejects_bad_origin_and_case_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "store"
            root = store / "maker-cases" / ("a" * 32)
            root.parent.mkdir(parents=True)
            self.make_case(root)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(store))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            url = (
                f"http://127.0.0.1:{server.server_port}/maker-cases/"
                + ("a" * 32)
                + "/cancel-frontier"
            )
            try:
                with opener.open(url, timeout=20) as response:
                    self.assertEqual(
                        json.load(response)["relative_cost_interval"]["status"],
                        "NO_FEASIBLE_COST_IN_DOMAIN",
                    )
                from urllib.request import Request

                with self.assertRaises(HTTPError) as error:
                    opener.open(Request(url, headers={"Origin": "https://example.com"}))
                self.assertEqual(error.exception.code, 403)
                error.exception.close()
                (root / "decision/report.html").write_text("edited")
                with self.assertRaises(HTTPError) as error:
                    opener.open(url)
                self.assertEqual(error.exception.code, 400)
                error.exception.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

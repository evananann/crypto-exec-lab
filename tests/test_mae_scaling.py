"""Observed-sample convexity certificates must be exact and never become model selection."""

from fractions import Fraction
from copy import deepcopy
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler
from unittest.mock import patch
import random
import unittest

from research.bot import core, mae_scaling as scaling


def exact(value):
    return Fraction(int(value["numerator"]), int(value["denominator"]))


class ConvexityMathTests(unittest.TestCase):
    def test_positive_derivative_rules_out_every_positive_scale_on_sample(self):
        r = scaling.analyze([("2", "3", "-1"), ("2", "3", "-2")])["comparisons"][
            "zero_to_candidate"
        ]
        self.assertEqual(exact(r["right_derivative_exact"]), 3)
        self.assertEqual(r["certificate"], "ALL_POSITIVE_WEIGHTS_STRICTLY_WORSE_ON_OBSERVED_SAMPLE")
        self.assertTrue(r["strict_improvement_ruled_out_for_all_alpha_nonnegative"])

    def test_negative_initial_derivative_does_not_imply_full_weight_improves(self):
        r = scaling.analyze([("2", "10", "1")])["comparisons"]["zero_to_candidate"]
        self.assertEqual(exact(r["right_derivative_exact"]), -10)
        self.assertGreater(r["alternative_mae_bps"], r["reference_mae_bps"])
        self.assertEqual(r["certificate"], "LOCAL_IMPROVEMENT_EXISTS_ON_OBSERVED_SAMPLE")

    def test_zero_derivative_excludes_strict_improvement_but_not_ties(self):
        r = scaling.analyze([("1", "1", "1"), ("1", "1", "-1")])["comparisons"]["zero_to_candidate"]
        self.assertEqual(exact(r["right_derivative_exact"]), 0)
        self.assertEqual(
            r["certificate"], "NO_NONNEGATIVE_WEIGHT_CAN_STRICTLY_IMPROVE_ON_OBSERVED_SAMPLE"
        )
        self.assertEqual(r["alternative_mae_bps"], r["reference_mae_bps"])

    def test_tied_reference_error_uses_absolute_delta_not_zero_subgradient(self):
        r = scaling.analyze([("2", "-1", "2")])["comparisons"]["baseline_to_candidate"]
        self.assertEqual(exact(r["right_derivative_exact"]), 3)
        self.assertEqual(r["components"]["reference_equals_target"]["points"], 1)
        self.assertEqual(exact(r["components"]["reference_equals_target"]["contribution_exact"]), 3)

    def test_exact_sign_survives_near_cancellation_of_float_magnitudes(self):
        r = scaling.analyze([("0", "1", "1"), ("0", "1.000000000000000001", "-1")])["comparisons"][
            "zero_to_candidate"
        ]
        self.assertEqual(exact(r["right_derivative_exact"]), Fraction(1, 2 * 10**18))
        self.assertEqual(r["derivative_sign"], 1)
        self.assertTrue(r["strict_improvement_ruled_out_for_all_alpha_nonnegative"])

    def test_supporting_line_and_components_match_independent_pairwise_oracle(self):
        rng = random.Random(712)
        for _ in range(60):
            rows = [
                tuple(str(rng.randint(-10, 10)) for _ in range(3))
                for _ in range(rng.randint(1, 20))
            ]
            parsed = [tuple(Fraction(v) for v in row) for row in rows]
            result = scaling.analyze(rows)
            for name, (left, right) in scaling.COMPARISONS.items():
                c = result["comparisons"][name]
                slope = exact(c["right_derivative_exact"])
                l0 = exact(c["reference_mae_exact"])
                self.assertEqual(
                    sum(exact(p["contribution_exact"]) for p in c["components"].values()), slope
                )
                self.assertEqual(sum(p["points"] for p in c["components"].values()), len(rows))
                for alpha in [
                    Fraction(0),
                    Fraction(1, 100),
                    Fraction(1, 2),
                    Fraction(1),
                    Fraction(2),
                    Fraction(10),
                ]:
                    loss = sum(
                        abs(
                            (0 if left is None else row[left])
                            + alpha * (row[right] - (0 if left is None else row[left]))
                            - row[2]
                        )
                        for row in parsed
                    ) / len(rows)
                    self.assertGreaterEqual(loss, l0 + alpha * slope)
                    if slope >= 0:
                        self.assertGreaterEqual(loss, l0)
                self.assertGreaterEqual(exact(c["alpha_one_support_slack_exact"]), 0)

    def test_empty_set_is_unscorable_and_invalid_inputs_fail(self):
        self.assertEqual(
            scaling.analyze([]), dict(status="NO_ELIGIBLE_POINTS", points=0, comparisons={})
        )
        for rows in [
            None,
            [("1", "2")],
            [("1", "2", "NaN")],
            [("1", True, "2")],
            [("1", "2", "1e-100000")],
        ]:
            with self.assertRaises((ValueError, core.StudyError)):
                scaling.analyze(rows)


class PublishedScalingTests(unittest.TestCase):
    def test_all_original_dates_controls_and_exact_candidate_certificates_retained(self):
        with (
            patch("research.autolab.native_forecast.fit", side_effect=AssertionError("no fitting")),
            patch("research.bot.uncertainty.evaluate", side_effect=AssertionError("no inference")),
        ):
            r = scaling.build()
        self.assertEqual(
            [s["day"] for s in r["sessions"]], ["2026-12-02", "2026-12-03", "2026-12-04"]
        )
        self.assertEqual(
            r["candidate_scaling_summary"]["every_positive_weight_strictly_worse_dates"],
            ["2026-12-02", "2026-12-03", "2026-12-04"],
        )
        for session in r["sessions"]:
            self.assertEqual(session["points"], 130)
            self.assertEqual(set(session["comparisons"]), set(scaling.COMPARISONS))
            self.assertEqual(session["original_conclusion"], "OBSERVED_BENCHMARK_FAILURE")
            c = session["comparisons"]["zero_to_candidate"]
            self.assertGreater(exact(c["right_derivative_exact"]), 0)
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        self.assertEqual(r["new_observations"], 0)
        for field in [
            "models_fitted",
            "scale_selected",
            "parameters_searched",
            "statistical_inference_performed",
            "formal_conclusion_authorized",
            "deployment_authorized",
        ]:
            self.assertIs(r[field], False)

    def test_beneficial_local_blends_do_not_override_zero_control_failure(self):
        r = scaling.build()
        self.assertLess(
            r["sessions"][1]["comparisons"]["baseline_to_candidate"]["derivative_sign"], 0
        )
        self.assertLess(
            r["sessions"][2]["comparisons"]["baseline_to_candidate"]["derivative_sign"], 0
        )
        self.assertGreater(
            r["sessions"][1]["comparisons"]["zero_to_candidate"]["derivative_sign"], 0
        )
        self.assertEqual(r["closed_campaign_verdict"], "OBSERVED_BENCHMARK_FAILURE")

    def test_missing_date_or_changed_recipe_fails_instead_of_selecting_subset(self):
        original = scaling.parent.published()
        partial = deepcopy(original)
        partial["sessions"] = partial["sessions"][:-1]
        with (
            patch.object(scaling.parent, "published", return_value=partial),
            self.assertRaises(ValueError),
        ):
            scaling.build()
        old = core.sha
        with (
            patch.object(
                core, "sha", side_effect=lambda p: "0" * 64 if Path(p) == scaling.PLAN else old(p)
            ),
            self.assertRaises(ValueError),
        ):
            scaling.build()

    def test_report_round_trip_and_reindexed_certificate_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report"
            r = scaling.write(out)
            self.assertEqual(scaling.verify(out), r)
            bad = deepcopy(r)
            bad["sessions"][0]["comparisons"]["zero_to_candidate"]["derivative_sign"] = -1
            (out / "result.json").write_bytes(core.encoded(bad))
            index = scaling.legacy.read(out / "checksums.json")
            index["result.json"] = core.sha(out / "result.json")
            (out / "checksums.json").write_bytes(core.encoded(index))
            with self.assertRaises(ValueError):
                scaling.verify(out)
            with self.assertRaises(FileExistsError):
                scaling.write(out)

    def test_zero_with_extreme_exponent_is_bounded_and_never_expands_a_denominator(self):
        r = scaling.analyze([("0e-999999999", "0", "0")])
        self.assertEqual(exact(r["comparisons"]["zero_to_candidate"]["right_derivative_exact"]), 0)


class ScalingHTTPTests(unittest.TestCase):
    def setUp(self):
        from research.bot.server import handler

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Path(self.tmp.name) / "store"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store))
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.opener = build_opener(ProxyHandler({}))

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_fixed_readonly_view_does_not_fit_or_write_jobs(self):
        with patch(
            "research.autolab.native_forecast.fit", side_effect=AssertionError("no fitting")
        ):
            with self.opener.open(self.base + "/mae-scaling", timeout=10) as response:
                r = json.load(response)
            self.assertEqual(len(r["sessions"]), 3)
            with self.opener.open(self.base + "/mae-scaling.html", timeout=10) as response:
                self.assertIn(b"Sample MAE scaling diagnosis", response.read())
        self.assertEqual(list(self.store.iterdir()), [])

    def test_origin_and_path_guards_and_sanitized_source_failure(self):
        for path, headers, status in [
            ("/mae-scaling", {"Origin": "https://example.com"}, 403),
            ("/mae-scaling?data=/tmp", {}, 404),
        ]:
            with self.assertRaises(HTTPError) as error:
                self.opener.open(Request(self.base + path, headers=headers), timeout=10)
            self.assertEqual(error.exception.code, status)
            error.exception.close()
        with (
            patch.object(scaling, "build", side_effect=ValueError("private path secret")),
            self.assertRaises(HTTPError) as error,
        ):
            self.opener.open(self.base + "/mae-scaling", timeout=10)
        self.assertEqual(error.exception.code, 400)
        self.assertNotIn(b"private path", error.exception.read())
        error.exception.close()


if __name__ == "__main__":
    unittest.main()

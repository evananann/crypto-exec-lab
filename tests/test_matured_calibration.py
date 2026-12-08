"""Nominal-maturity learning must never consume current or future targets in predictions."""

from copy import deepcopy
from fractions import Fraction
import random
import csv
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import tempfile
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler
from unittest.mock import patch
import unittest

from research.bot import core, matured_calibration as calibration


def rows(count=16, step=1000):
    return [
        dict(
            zip(
                core.FORECAST_FIELDS,
                [
                    f"point-{i}",
                    str(1000000 + i * step),
                    "1",
                    "",
                    str(999999 + i * step),
                    "10",
                    "20",
                    "3",
                ],
            )
        )
        for i in range(count)
    ]


def median(values):
    if not values:
        return Fraction(0)
    ordered = sorted(values)
    n = len(values)
    return ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2


class CalibrationMathTests(unittest.TestCase):
    def test_expanding_median_matches_independent_sorted_oracle(self):
        rng = random.Random(73)
        state = calibration.Median()
        seen = []
        self.assertEqual(state.value(), 0)
        for _ in range(200):
            value = Fraction(rng.randint(-100, 100), rng.randint(1, 20))
            seen.append(value)
            state.add(value)
            self.assertEqual(state.value(), median(seen))
        with self.assertRaises(ValueError):
            state.add(1.0)

    def test_horizon_endpoint_is_not_early_admission_and_startup_is_retained(self):
        r = calibration.replay(rows(10), 5000)
        self.assertEqual(r["startup_opportunities"], 6)
        self.assertEqual(r["adaptive_opportunities"], 4)
        self.assertEqual(r["eligible_opportunities"], 10)
        self.assertEqual(r["matured_labels_at_last_decision"], 4)
        self.assertEqual(r["trace"][5]["matured_prior_labels"], 0)
        self.assertEqual(r["trace"][6]["matured_prior_labels"], 1)
        self.assertEqual(r["trace"][6]["latest_admitted_label_available_ms"], 1005001)
        self.assertEqual(r["trace"][5]["candidate_residual_median_bps_exact"], "20")
        self.assertEqual(r["trace"][6]["candidate_residual_median_bps_exact"], "3")
        self.assertEqual(
            calibration.unpack(r["metrics"]["candidate_residual_median"]["mae_exact"]),
            Fraction(102, 10),
        )

    def test_current_and_future_targets_do_not_change_earlier_predictions(self):
        data = rows()
        original = calibration.replay(data, 5000)
        for position in (0, 7, 15):
            altered = deepcopy(data)
            altered[position]["target_bps"] = "999"
            changed = calibration.replay(altered, 5000)
            available = int(data[position]["decision_time_ms"]) + 5001
            for left, right in zip(original["trace"], changed["trace"]):
                if left["decision_time_ms"] < available:
                    for policy in calibration.POLICIES:
                        self.assertEqual(left[policy + "_bps_exact"], right[policy + "_bps_exact"])
        changed = deepcopy(data)
        changed[0]["target_bps"] = "999"
        changed = calibration.replay(changed, 5000)
        self.assertNotEqual(
            original["trace"][6]["candidate_residual_median_bps_exact"],
            changed["trace"][6]["candidate_residual_median_bps_exact"],
        )

    def test_future_base_forecasts_do_not_change_past_calibrated_predictions(self):
        data = rows()
        original = calibration.replay(data, 5000)
        altered = deepcopy(data)
        altered[8]["candidate_prediction_bps"] = "-200"
        changed = calibration.replay(altered, 5000)
        for i in range(8):
            for policy in calibration.POLICIES:
                self.assertEqual(
                    original["trace"][i][policy + "_bps_exact"],
                    changed["trace"][i][policy + "_bps_exact"],
                )

    def test_corrections_use_original_not_already_corrected_residuals(self):
        r = calibration.replay(rows(20), 5000)
        for record in r["trace"][6:]:
            self.assertEqual(record["candidate_correction_bps_exact"], "-17")
            self.assertEqual(record["candidate_residual_median_bps_exact"], "3")

    def test_full_replay_matches_prefix_only_oracle_with_exclusions(self):
        rng = random.Random(732)
        data = rows(50)
        for row in data:
            row["baseline_prediction_bps"] = str(rng.randint(-10, 10))
            row["candidate_prediction_bps"] = str(rng.randint(-10, 10))
            row["target_bps"] = str(rng.randint(-10, 10))
            if rng.random() < 0.2:
                row.update(eligible="0", exclusion_reason="missing")
                for k in core.FORECAST_FIELDS[4:]:
                    row[k] = ""
        result = calibration.replay(data, 5000)
        for i, (row, trace) in enumerate(zip(data, result["trace"])):
            admitted = [
                old
                for old in data[:i]
                if old["eligible"] == "1"
                and int(old["decision_time_ms"]) + 5001 <= int(row["decision_time_ms"])
            ]
            self.assertEqual(trace["matured_prior_labels"], len(admitted))
            if row["eligible"] == "0":
                self.assertEqual(trace["candidate_residual_median_bps_exact"], "")
                continue
            for base, corrected in [
                ("baseline", "baseline_residual_median"),
                ("candidate", "candidate_residual_median"),
            ]:
                correction = median(
                    [
                        Fraction(old["target_bps"]) - Fraction(old[base + "_prediction_bps"])
                        for old in admitted
                    ]
                )
                expected = Fraction(row[base + "_prediction_bps"]) + correction
                self.assertEqual(Fraction(trace[corrected + "_bps_exact"]), expected)
            self.assertEqual(
                Fraction(trace["matured_target_median_bps_exact"]),
                median([Fraction(old["target_bps"]) for old in admitted]),
            )
        self.assertEqual(result, calibration.replay(data, 5000))

    def test_invalid_order_future_features_nonfinite_labels_and_horizons_fail(self):
        cases = []
        a = rows()
        a[1]["decision_time_ms"] = a[0]["decision_time_ms"]
        cases.append(a)
        a = rows()
        a[0]["feature_cutoff_ms"] = "999999999"
        cases.append(a)
        a = rows()
        a[0]["target_bps"] = "NaN"
        cases.append(a)
        a = rows()
        a[0]["opportunity_id"] = ""
        cases.append(a)
        for data in cases:
            with self.assertRaises((ValueError, core.StudyError)):
                calibration.replay(data, 5000)
        for h in (True, 0, -1):
            with self.assertRaises(ValueError):
                calibration.replay(rows(), h)

    def test_empty_or_excluded_history_never_passes_an_empty_control_screen(self):
        empty = calibration.replay([], 5000)
        self.assertEqual(empty["status"], "NO_ELIGIBLE_POINTS")
        self.assertFalse(empty["observed_control_screen_passed"])
        a = rows(1)
        a[0].update(eligible="0", exclusion_reason="missing")
        for k in core.FORECAST_FIELDS[4:]:
            a[0][k] = ""
        r = calibration.replay(a, 5000)
        self.assertFalse(r["observed_control_screen_passed"])
        self.assertTrue(all(m is None for m in r["metrics"].values()))


class RetainedCalibrationTests(unittest.TestCase):
    def test_all_dates_policies_startup_and_learning_scope_are_explicit(self):
        with (
            patch(
                "research.autolab.native_forecast.fit",
                side_effect=AssertionError("no base-model refit"),
            ),
            patch("research.bot.uncertainty.evaluate", side_effect=AssertionError("no inference")),
        ):
            r = calibration.build()
        self.assertEqual(len(r["sessions"]), 3)
        self.assertEqual(r["observed_control_pass_dates"], [])
        self.assertEqual(
            r["observed_control_fail_dates"], ["2026-12-02", "2026-12-03", "2026-12-04"]
        )
        for s in r["sessions"]:
            self.assertEqual(set(s["metrics"]), set(calibration.POLICIES))
            self.assertEqual(s["eligible_opportunities"], 130)
            self.assertEqual(
                (
                    s["startup_opportunities"],
                    s["adaptive_opportunities"],
                    s["matured_labels_at_last_decision"],
                ),
                (6, 124, 124),
            )
            self.assertTrue(all(m["points"] == 130 for m in s["metrics"].values()))
            self.assertEqual(s["original_conclusion"], "OBSERVED_BENCHMARK_FAILURE")
        self.assertTrue(r["online_calibration_estimated"])
        self.assertTrue(r["calibration_uses_matured_evaluation_stream"])
        self.assertTrue(r["current_eligibility_is_retrospective"])
        for key in [
            "base_models_refitted",
            "fixed_holdout",
            "production_online_learning_enabled",
            "label_delivery_authenticated",
            "hyperparameter_search",
            "model_selected",
            "statistical_inference_performed",
            "formal_conclusion_authorized",
            "deployment_authorized",
        ]:
            self.assertIs(r[key], False)
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        self.assertEqual(r["new_observations"], 0)

    def test_large_improvement_over_original_does_not_ignore_matched_controls(self):
        r = calibration.build()
        last = r["sessions"][-1]
        self.assertLess(
            last["metrics"]["candidate_residual_median"]["mae_bps"],
            last["metrics"]["candidate"]["mae_bps"],
        )
        for session in r["sessions"]:
            self.assertLess(session["primary_comparisons"]["zero"]["mae_reduction_bps"], 0)
            self.assertLess(
                session["primary_comparisons"]["matured_target_median"]["mae_reduction_bps"], 0
            )
            self.assertFalse(session["observed_control_screen_passed"])

    def test_exact_audit_csv_reconstructs_full_loss_and_nominal_admissions(self):
        r, ledgers = calibration.calculate()
        for session in r["sessions"]:
            trace = list(csv.DictReader(io.StringIO(ledgers[session["trace_file"]])))
            self.assertEqual(len(trace), session["total_opportunities"])
            for policy in calibration.POLICIES:
                errors = [
                    abs(Fraction(row[policy + "_bps_exact"]) - Fraction(row["target_bps_exact"]))
                    for row in trace
                    if row["eligible"] == "1"
                ]
                self.assertEqual(
                    sum(errors) / len(errors),
                    calibration.unpack(session["metrics"][policy]["mae_exact"]),
                )
            for row in trace:
                if row["latest_admitted_label_available_ms"]:
                    self.assertLessEqual(
                        int(row["latest_admitted_label_available_ms"]), int(row["decision_time_ms"])
                    )
                    self.assertGreater(
                        int(row["current_label_available_ms"]), int(row["decision_time_ms"])
                    )

    def test_changed_trace_with_reindexed_checksum_cannot_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report"
            r = calibration.write(out)
            self.assertEqual(calibration.verify(out), r)
            p = out / r["sessions"][0]["trace_file"]
            p.write_text(p.read_text().replace("matured_prior_labels", "changed_count", 1))
            index = calibration.source.legacy.read(out / "checksums.json")
            index[p.name] = core.sha(p)
            (out / "checksums.json").write_bytes(core.encoded(index))
            with self.assertRaises(ValueError):
                calibration.verify(out)
            with self.assertRaises(FileExistsError):
                calibration.write(out)

    def test_changed_recipe_or_missing_source_date_blocks_calculation(self):
        original = calibration.source.build()
        altered = deepcopy(original)
        altered["sessions"] = altered["sessions"][:-1]
        with (
            patch.object(calibration.source, "build", return_value=altered),
            self.assertRaises(ValueError),
        ):
            calibration.build()
        old = core.sha
        with (
            patch.object(
                core,
                "sha",
                side_effect=lambda p: "0" * 64 if Path(p) == calibration.PLAN else old(p),
            ),
            self.assertRaises(ValueError),
        ):
            calibration.build()


class CalibrationHTTPTests(unittest.TestCase):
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

    def test_get_replays_fixed_sources_without_writing_jobs_or_refitting_base(self):
        with patch(
            "research.autolab.native_forecast.fit", side_effect=AssertionError("no base refit")
        ):
            with self.opener.open(self.base + "/matured-calibration", timeout=10) as response:
                r = json.load(response)
            self.assertEqual(sum(len(s["metrics"]) for s in r["sessions"]), 18)
            self.assertFalse(r["fixed_holdout"])
            with self.opener.open(self.base + "/matured-calibration.html", timeout=10) as response:
                self.assertIn(b"Matured-label calibration replay", response.read())
        self.assertEqual(list(self.store.iterdir()), [])

    def test_origin_path_and_sanitized_source_failure_guards(self):
        for path, headers, status in [
            ("/matured-calibration", {"Origin": "https://example.com"}, 403),
            ("/matured-calibration?labels=/tmp", {}, 404),
        ]:
            with self.assertRaises(HTTPError) as error:
                self.opener.open(Request(self.base + path, headers=headers), timeout=10)
            self.assertEqual(error.exception.code, status)
            error.exception.close()
        with (
            patch.object(calibration, "build", side_effect=ValueError("private-source secret")),
            self.assertRaises(HTTPError) as error,
        ):
            self.opener.open(self.base + "/matured-calibration", timeout=10)
        self.assertEqual(error.exception.code, 400)
        self.assertNotIn(b"private-source", error.exception.read())
        error.exception.close()


if __name__ == "__main__":
    unittest.main()

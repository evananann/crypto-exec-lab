"""Delay stress preserves target horizons, complete calendars and causal admission."""

from fractions import Fraction
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from statistics import median
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.request import build_opener, ProxyHandler
from urllib.error import HTTPError

from research.bot import core, label_delay as stress, matured_calibration as original, server


def rows(n=45):
    return [
        dict(
            zip(
                core.FORECAST_FIELDS,
                [
                    f"p-{i}",
                    str(1000000 + i * 1000),
                    "1",
                    "",
                    str(1000000 + i * 1000),
                    str(i - 3),
                    str(2 * i + 1),
                    str((i % 7) - 2),
                ],
            )
        )
        for i in range(n)
    ]


class AdmissionTests(unittest.TestCase):
    def test_every_delay_matches_independent_prefix_oracle(self):
        data = rows()
        for delay in stress.DELAYS_MS:
            r = stress.replay(data, 5000, delay)
            for i, trace in enumerate(r["trace"]):
                now = int(data[i]["decision_time_ms"])
                prior = [p for p in data[:i] if int(p["decision_time_ms"]) + 5000 + delay <= now]
                self.assertEqual(trace["matured_prior_labels"], len(prior))
                for name, col in [
                    ("baseline", "baseline_prediction_bps"),
                    ("candidate", "candidate_prediction_bps"),
                ]:
                    errors = [Fraction(p["target_bps"]) - Fraction(p[col]) for p in prior]
                    correction = median(errors) if errors else Fraction(0)
                    actual = Fraction(trace[name + "_residual_median_bps_exact"])
                    self.assertEqual(actual, Fraction(data[i][col]) + correction)
                self.assertEqual(
                    Fraction(trace["target_bps_exact"]), Fraction(data[i]["target_bps"])
                )
                self.assertEqual(trace["current_label_available_ms"], now + 5000 + delay)

    def test_one_ms_reproduces_original_unchanged(self):
        expected = original.replay(rows(), 5000)
        actual = stress.replay(rows(), 5000, 1)
        actual.pop("target_horizon_ms")
        actual.pop("label_delay_ms")
        self.assertEqual(actual, expected)

    def test_exact_admission_boundary_and_startup_denominator(self):
        for delay, startup in [(1, 6), (1000, 6), (5000, 10), (30000, 35)]:
            r = stress.replay(rows(), 5000, delay)
            self.assertEqual(r["startup_opportunities"], startup)
            self.assertEqual(r["eligible_opportunities"], 45)
            self.assertEqual(r["trace"][startup - 1]["matured_prior_labels"], 0)
            self.assertEqual(r["trace"][startup]["matured_prior_labels"], 1)

    def test_not_yet_delivered_target_cannot_change_predictions(self):
        for delay in stress.DELAYS_MS:
            data = rows()
            before = stress.replay(data, 5000, delay)
            data[8]["target_bps"] = "999"
            after = stress.replay(data, 5000, delay)
            bound = int(data[8]["decision_time_ms"]) + 5000 + delay
            for a, b in zip(before["trace"], after["trace"]):
                if a["decision_time_ms"] < bound:
                    for p in original.POLICIES:
                        self.assertEqual(a[p + "_bps_exact"], b[p + "_bps_exact"])

    def test_longer_delay_cannot_increase_admitted_count(self):
        traces = [stress.replay(rows(), 5000, d)["trace"] for d in stress.DELAYS_MS]
        for left, right in zip(traces, traces[1:]):
            self.assertTrue(
                all(
                    a["matured_prior_labels"] >= b["matured_prior_labels"]
                    for a, b in zip(left, right)
                )
            )

    def test_exclusions_remain_and_never_supply_labels(self):
        data = rows()
        for i in (0, 6, 18):
            data[i].update(eligible="0", exclusion_reason="missing")
            for key in core.FORECAST_FIELDS[4:]:
                data[i][key] = ""
        r = stress.replay(data, 5000, 1)
        self.assertEqual(r["total_opportunities"], 45)
        self.assertEqual(r["eligible_opportunities"], 42)
        self.assertEqual(r["excluded_opportunities"], 3)
        self.assertEqual(r["trace"][6]["matured_prior_labels"], 0)
        self.assertEqual(r["trace"][7]["matured_prior_labels"], 1)

    def test_invalid_and_unplanned_parameters_are_rejected(self):
        for h, d in [(True, 1), (5000, True), (0, 1), (5000, 2), (5000, -1), (86400000, 30000)]:
            with self.assertRaises(ValueError):
                stress.replay(rows(), h, d)
        broken = rows()
        broken[2]["decision_time_ms"] = broken[1]["decision_time_ms"]
        with self.assertRaises(ValueError):
            stress.replay(broken, 5000, 1)


class PublicationTests(unittest.TestCase):
    def test_all_scenarios_policies_and_original_targets_retained(self):
        r, ledgers = stress.calculate()
        self.assertEqual(len(r["cells"]), 18)
        self.assertEqual(len(ledgers), 18)
        self.assertEqual(r["passed_scenario_dates"], 0)
        self.assertEqual(r["delays_ms"], list(stress.DELAYS_MS))
        for cell in r["cells"]:
            self.assertEqual(cell["target_horizon_ms"], 5000)
            self.assertEqual(cell["eligible_opportunities"], 130)
            self.assertEqual(set(cell["metrics"]), set(original.POLICIES))
        for name in [
            "new_observations",
            "account_actions",
            "model_selected",
            "fixed_holdout",
            "formal_conclusion_authorized",
            "deployment_authorized",
            "label_delivery_authenticated",
        ]:
            self.assertFalse(r[name])
        self.assertEqual(stress.verify(stress.PUBLICATION), r)

    def test_export_recompute_and_reindexed_tampering_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "export"
            stress.write(out)
            stress.verify(out)
            with self.assertRaises(FileExistsError):
                stress.write(out)
            r = core.strict_json((out / "result.json").read_bytes())
            r["passed_scenario_dates"] = 18
            (out / "result.json").write_bytes(core.encoded(r))
            checks = core.strict_json((out / "checksums.json").read_bytes())
            checks["result.json"] = core.sha(out / "result.json")
            (out / "checksums.json").write_bytes(core.encoded(checks))
            with self.assertRaises(ValueError):
                stress.verify(out)

    def test_source_failure_does_not_write_partial_export(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "blocked"
            with patch.object(original, "verify", side_effect=ValueError("bad source")):
                with self.assertRaises(ValueError):
                    stress.write(out)
            self.assertFalse(out.exists())

    def test_edited_trace_and_extra_members_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "export"
            stress.write(out)
            extra = out / "unexpected.json"
            extra.write_text("{}")
            with self.assertRaises(ValueError):
                stress.verify(out)
            extra.unlink()
            trace = next(out.glob("*.csv"))
            trace.write_text(trace.read_text() + "\n")
            checks = core.strict_json((out / "checksums.json").read_bytes())
            checks[trace.name] = core.sha(trace)
            (out / "checksums.json").write_bytes(core.encoded(checks))
            with self.assertRaises(ValueError):
                stress.verify(out)

    def test_http_readonly_report_and_sanitized_failure(self):
        with tempfile.TemporaryDirectory() as d:
            host = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(Path(d)))
            thread = Thread(target=host.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            url = f"http://127.0.0.1:{host.server_port}"
            try:
                with opener.open(url + "/label-delay") as r:
                    self.assertEqual(json.load(r)["total_scenario_dates"], 18)
                with opener.open(url + "/label-delay.html") as r:
                    self.assertIn(b"<title>Label delivery stress</title>", r.read())
                with patch.object(stress, "verify", side_effect=ValueError("secret-location")):
                    with self.assertRaises(HTTPError) as error:
                        opener.open(url + "/label-delay")
                    body = error.exception.read().decode()
                    self.assertIn("BLOCKED_LABEL_DELAY_STRESS", body)
                    self.assertNotIn("secret-location", body)
                self.assertFalse(list(Path(d).rglob("*")))
            finally:
                host.shutdown()
                host.server_close()
                thread.join()

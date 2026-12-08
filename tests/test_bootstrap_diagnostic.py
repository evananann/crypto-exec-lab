"""Known synthetic truths test source screen behavior without turning simulations into market evidence."""

from copy import deepcopy
import csv
from fractions import Fraction
from http.server import ThreadingHTTPServer
import io
from pathlib import Path
import tempfile
from threading import Thread, Event
import unittest
from unittest.mock import patch
from urllib.request import build_opener, ProxyHandler
from urllib.error import HTTPError

from research.bot import core, bootstrap_diagnostic as diagnostic, server


def publication():
    return core.strict_json((diagnostic.PUBLICATION / "result.json").read_bytes())


class SyntheticMathTests(unittest.TestCase):
    def test_exact_known_mae_gains_match_independent_loss_enumeration(self):
        for p in (Fraction(1, 2), Fraction(13, 20)):
            expected = {}
            for name, forecast in [("baseline", Fraction(-1, 2)), ("zero", Fraction(0))]:
                expected[name] = float(
                    sum(
                        weight * (abs(forecast - target) - abs(Fraction(1, 2) - target))
                        for weight, target in [(p, Fraction(1)), (1 - p, Fraction(-1))]
                    )
                )
            self.assertEqual(diagnostic.true_gains(float(p)), expected)
        self.assertEqual(diagnostic.true_gains(0.5), dict(baseline=0.0, zero=0.0))
        self.assertEqual(diagnostic.true_gains(0.65), dict(baseline=0.3, zero=0.15))

    def test_generator_is_reproducible_stationary_initialized_and_prefix_causal(self):
        self.assertEqual(diagnostic.targets(0, 0.8, 20, 3), [-1] * 20)
        self.assertEqual(diagnostic.targets(1, 0.8, 20, 3), [1] * 20)
        frozen = diagnostic.targets(0.65, 1, 20, 3)
        self.assertEqual(len(set(frozen)), 1)
        a = diagnostic.targets(0.5, 0.8, 120, 3)
        self.assertEqual(a, diagnostic.targets(0.5, 0.8, 120, 3))
        self.assertEqual(a[:20], diagnostic.targets(0.5, 0.8, 20, 3))
        self.assertNotEqual(a, diagnostic.targets(0.5, 0, 120, 3))
        seeds = {
            diagnostic.seed(20261208, i, kind)
            for i in range(100)
            for kind in ("target", "bootstrap")
        }
        self.assertEqual(len(seeds), 200)

    def test_wilson_intervals_keep_zero_counts_uncertain_and_no_denominator_missing(self):
        zero = diagnostic.wilson(0, 100)
        one = diagnostic.wilson(100, 100)
        self.assertEqual(zero["rate"], 0)
        self.assertGreater(zero["mc_ci_95"][1], 0.03)
        self.assertLess(one["mc_ci_95"][0], 0.97)
        self.assertAlmostEqual(
            diagnostic.wilson(50, 100)["mc_ci_95"][0], 1 - diagnostic.wilson(50, 100)["mc_ci_95"][1]
        )
        self.assertIsNone(diagnostic.wilson(0, 0)["rate"])
        for k, n in [(-1, 2), (3, 2), (True, 2), (0, -1)]:
            with self.assertRaises(ValueError):
                diagnostic.wilson(k, n)

    def test_actual_engine_retains_a_degenerate_trial_without_zero_width_interval(self):
        results, _ = diagnostic.trial([1] * 120, [1000, 3000, 6000], 42)
        for result in results:
            r = diagnostic.record(result, diagnostic.true_gains(0.5))
            self.assertEqual(r["interval_status"], "DEGENERATE_BENCHMARK_BLOCKS")
            self.assertIsNone(r["issued_and_covered"])
            self.assertIsNone(r["baseline_lower"])
            self.assertFalse(r["all_control_screen_passed"])
            self.assertFalse(r["any_false_claim"])

    def test_false_benchmark_claim_requires_observed_and_interval_gates(self):
        r = dict(
            simultaneous_uncertainty=dict(
                performed=True,
                status="EXPLORATORY_SIMULTANEOUS_INTERVALS",
                intervals={name: dict(lower=0.1, upper=0.2) for name in ("baseline", "zero")},
            ),
            benchmarks={
                name: dict(loss_reduction=-0.1, observed_clear=False)
                for name in ("baseline", "zero")
            },
            verdict="OBSERVED_BENCHMARK_FAILURE",
        )
        self.assertFalse(diagnostic.record(r, dict(baseline=0.0, zero=0.0))["any_false_claim"])
        r["benchmarks"]["baseline"]["observed_clear"] = True
        value = diagnostic.record(r, dict(baseline=0.0, zero=0.0))
        self.assertTrue(value["any_false_claim"])
        self.assertFalse(value["all_control_screen_passed"])

    def test_all_cells_retain_missing_intervals_in_screen_denominators(self):
        with patch.object(diagnostic, "targets", return_value=[1] * 120):
            cells, rows = diagnostic.simulate(1)
        self.assertEqual(len(cells), 12)
        self.assertEqual(len(rows), 12)
        for cell in cells:
            self.assertEqual(cell["no_interval_trials"], 1)
            self.assertEqual(cell["all_control_screen_rate"]["trials"], 1)
            self.assertEqual(cell["issued_and_covered_frequency"]["trials"], 1)
            self.assertIsNone(cell["conditional_coverage_when_issued"]["rate"])
            self.assertEqual(cell["conditional_coverage_when_issued"]["trials"], 0)

    def test_small_simulation_replays_identically_and_preserves_every_configuration(self):
        first = diagnostic.simulate(2)
        second = diagnostic.simulate(2)
        self.assertEqual(first, second)
        cells, rows = first
        self.assertEqual(len(cells), 12)
        self.assertEqual(len(rows), 24)
        self.assertEqual({c["block_ms"] for c in cells}, {1000, 3000, 6000})
        self.assertEqual({c["persistence"] for c in cells}, {0.0, 0.8})
        self.assertEqual({c["positive_probability"] for c in cells}, {0.5, 0.65})
        for c in cells:
            self.assertEqual(c["trials"], 2)

    def test_invalid_generators_and_unbounded_trial_counts_are_rejected(self):
        for args in [(0.5, 0.8, 0, 3), (0.5, 2, 120, 3), (True, 0.8, 120, 3), (0.5, 0.8, True, 3)]:
            with self.assertRaises(ValueError):
                diagnostic.targets(*args)
        for n in (0, 101, True):
            with self.assertRaises(ValueError):
                diagnostic.simulate(n)


class RetentionTests(unittest.TestCase):
    def test_committed_trace_and_cell_counts_retain_the_complete_fixed_recipe(self):
        r = publication()
        self.assertEqual(core.sha(diagnostic.PLAN), diagnostic.PLAN_SHA256)
        self.assertEqual(len(r["cells"]), 12)
        rows = list(
            csv.DictReader(io.StringIO((diagnostic.PUBLICATION / "trials.csv").read_text()))
        )
        self.assertEqual(len(rows), 1200)
        for c in r["cells"]:
            matched = [
                x
                for x in rows
                if float(x["positive_probability"]) == c["positive_probability"]
                and float(x["persistence"]) == c["persistence"]
                and int(x["block_ms"]) == c["block_ms"]
            ]
            self.assertEqual(len(matched), 100)
            self.assertEqual({int(x["trial"]) for x in matched}, set(range(100)))
            self.assertEqual(
                sum(x["all_control_screen_passed"] == "True" for x in matched),
                c["all_control_screen_rate"]["successes"],
            )
        for name in [
            "market_observations",
            "market_campaign_enrolled",
            "block_length_selected",
            "formal_power_established",
            "market_interval_coverage_validated",
            "research_advancement_authorized",
            "deployment_authorized",
        ]:
            self.assertFalse(r[name])
        self.assertEqual(r["methods"], diagnostic.methods())

    def test_svg_is_deterministic_and_keeps_the_known_null_scope(self):
        r = publication()
        first = diagnostic.chart_svg(r)
        self.assertEqual(first, diagnostic.chart_svg(r))
        self.assertIn("Known-null diagnostic", first)
        self.assertIn("5% family error budget", first)
        self.assertNotIn("<script", first)
        md, html = diagnostic.render(r)
        self.assertIn("operating-characteristics.svg", md)
        self.assertIn('<svg style="max-width:100%;height:auto"', html)

    def test_vector_chart_is_independent_of_other_plot_styles(self):
        from matplotlib import rc_context

        r = publication()
        expected = diagnostic.chart_svg(r)
        with rc_context({"axes.facecolor": "red", "axes.labelsize": 22, "xtick.labelsize": 19}):
            self.assertEqual(diagnostic.chart_svg(r), expected)

    def test_export_and_reindexed_tampering_rejected_without_changing_source_methods(self):
        r = publication()
        trace = (diagnostic.PUBLICATION / "trials.csv").read_text()
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(diagnostic, "calculate", return_value=(r, trace)),
        ):
            out = Path(directory) / "result"
            diagnostic.write(out)
            self.assertEqual(diagnostic.verify(out), r)
            with self.assertRaises(FileExistsError):
                diagnostic.write(out)
            forged = deepcopy(r)
            forged["market_interval_coverage_validated"] = 0
            (out / "result.json").write_bytes(core.encoded(forged))
            hashes = core.strict_json((out / "checksums.json").read_bytes())
            hashes["result.json"] = core.sha(out / "result.json")
            (out / "checksums.json").write_bytes(core.encoded(hashes))
            with self.assertRaises(ValueError):
                diagnostic.verify(out)

    def test_reindexed_chart_change_and_source_failure_are_blocked(self):
        r = publication()
        trace = (diagnostic.PUBLICATION / "trials.csv").read_text()
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(diagnostic, "calculate", return_value=(r, trace)),
        ):
            out = Path(directory) / "result"
            diagnostic.write(out)
            (out / "operating-characteristics.svg").write_text("<svg/>")
            hashes = core.strict_json((out / "checksums.json").read_bytes())
            hashes["operating-characteristics.svg"] = core.sha(
                out / "operating-characteristics.svg"
            )
            (out / "checksums.json").write_bytes(core.encoded(hashes))
            with self.assertRaises(ValueError):
                diagnostic.verify(out)
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(diagnostic, "calculate", side_effect=ValueError("source failure")),
        ):
            out = Path(directory) / "blocked"
            with self.assertRaises(ValueError):
                diagnostic.write(out)
            self.assertFalse(out.exists())


class HttpTests(unittest.TestCase):
    def test_readonly_replay_rejects_concurrency_sanitizes_failure_and_releases_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            host = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(Path(directory)))
            thread = Thread(target=host.serve_forever, daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{host.server_port}"

            def get(path):
                return build_opener(ProxyHandler({})).open(url + path, timeout=10)

            entered, release = Event(), Event()
            result = publication()
            replies = []

            def delayed(_):
                entered.set()
                if not release.wait(5):
                    raise ValueError("test timeout")
                return result

            def first():
                with get("/bootstrap-diagnostic") as response:
                    replies.append(response.status)

            try:
                with patch.object(diagnostic, "verify", side_effect=delayed):
                    reader = Thread(target=first)
                    reader.start()
                    self.assertTrue(entered.wait(5))
                    try:
                        with self.assertRaises(HTTPError) as error:
                            get("/bootstrap-diagnostic.html")
                        self.assertEqual(error.exception.code, 409)
                    finally:
                        release.set()
                        reader.join(5)
                    self.assertEqual(replies, [200])
                with patch.object(diagnostic, "verify", side_effect=ValueError("private-path")):
                    with self.assertRaises(HTTPError) as error:
                        get("/bootstrap-diagnostic")
                    self.assertEqual(error.exception.code, 400)
                    body = error.exception.read().decode()
                    self.assertIn("BLOCKED_BOOTSTRAP_DIAGNOSTIC", body)
                    self.assertNotIn("private-path", body)
                with patch.object(diagnostic, "verify", return_value=result):
                    with get("/bootstrap-diagnostic.html") as response:
                        self.assertIn(
                            b"<title>Synthetic bootstrap diagnostic</title>", response.read()
                        )
                self.assertFalse(list(Path(directory).rglob("*")))
            finally:
                release.set()
                host.shutdown()
                host.server_close()
                thread.join()

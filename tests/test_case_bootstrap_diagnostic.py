"""Known truths measure the unchanged five-comparison engine without claiming market coverage."""

from collections import Counter
from contextlib import redirect_stdout
import csv
import io
from itertools import product
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

from research.bot import core, case_bootstrap_diagnostic as d
from tests import test_model_case as case_tests


def publication():
    return core.strict_json((d.PUBLICATION / "result.json").read_bytes())


class GeneratorTests(unittest.TestCase):
    def test_known_truths_match_full_stationary_noise_enumeration(self):
        for scenario, means in d.MEANS.items():
            values = []
            for state in product((-1, 1), repeat=5):
                utilities = [mu + (state[0] + state[i + 1]) / 2 for i, mu in enumerate(means)]
                cs = d.contrasts(utilities)
                self.assertEqual(cs[4], cs[2] + cs[3])
                values.append(cs)
            self.assertEqual(
                [math.fsum(r[i] for r in values) / 32 for i in range(5)],
                d.contrasts(means),
                scenario,
            )
        self.assertEqual(d.contrasts(d.MEANS["global_null"]), [0] * 5)
        self.assertEqual(d.contrasts(d.MEANS["partial_null"]), [0, 0.25, 0.25, 0.25, 0.5])
        self.assertTrue(all(v > 0 for v in d.contrasts(d.MEANS["positive"])))

    def test_generator_is_seeded_prefix_causal_and_stationary_initialized(self):
        a = d.noise(120, 0.8, 17)
        self.assertEqual(a, d.noise(120, 0.8, 17))
        self.assertEqual(a[:20], d.noise(20, 0.8, 17))
        frozen = d.noise(120, 1, 17)
        self.assertTrue(all(r == frozen[0] for r in frozen))
        self.assertNotEqual(a, d.noise(120, 0, 17))
        self.assertTrue(all(v in (-1, 0, 1) for row in a for v in row))
        for args in (
            (0, 0.8, 1),
            (True, 0.8, 1),
            (1001, 0.8, 1),
            (2, float("nan"), 1),
            (2, True, 1),
        ):
            with self.assertRaises(ValueError):
                d.noise(*args)

    def test_small_simulation_retains_all_paired_conditions(self):
        cells, rows = d.simulate(2)
        self.assertEqual((len(cells), len(rows)), (18, 36))
        self.assertEqual((cells, rows), d.simulate(2))
        for trial in (0, 1):
            selected = [r for r in rows if r["trial"] == trial]
            self.assertEqual(len({r["source_seed"] for r in selected}), 1)
            self.assertEqual(len({r["bootstrap_seed"] for r in selected}), 1)
        for scenario in d.MEANS:
            for rho in (0, 0.8):
                selected = [
                    r
                    for r in rows
                    if (r["scenario"], r["persistence"], r["trial"]) == (scenario, rho, 0)
                ]
                self.assertEqual(len({r["matrix_sha256"] for r in selected}), 1)
                self.assertEqual(len(selected), 3)
        for n in (0, True, 101):
            with self.assertRaises(ValueError):
                d.simulate(n)

    def test_missing_intervals_stay_in_all_trial_denominators(self):
        with patch.object(d, "noise", return_value=[[0.0, 0.0, 0.0, 0.0]] * 120):
            cells, rows = d.simulate(1)
        self.assertEqual(len(rows), 18)
        for c in cells:
            self.assertEqual(c["trials_without_full_family_intervals"], 1)
            self.assertEqual(c["conditional_joint_coverage"]["trials"], 0)
            self.assertIsNone(c["conditional_joint_coverage"]["rate"])
            self.assertEqual(c["issued_and_covered_frequency"]["trials"], 1)
            self.assertEqual(c["full_family_screen_rate"]["successes"], 0)

    def test_false_claims_require_true_null_observed_gain_and_issued_bound(self):
        a = dict(
            contrasts=[dict(mean_difference_bps=0.1, interval=[0.01, 0.2]) for _ in range(5)],
            full_family_lower_bounds_clear_hurdle=True,
        )
        r = d.record(a, [0] * 5)
        self.assertTrue(r["any_false_positive"])
        self.assertTrue(r["full_family_screen_cleared"])
        self.assertIsNone(d.record(a, [0.1] * 5)["any_false_positive"])
        for c in a["contrasts"]:
            c["mean_difference_bps"] = -0.1
        self.assertFalse(d.record(a, [0] * 5)["any_false_positive"])
        self.assertFalse(d.record(a, [0] * 5)["full_family_screen_cleared"])
        a["contrasts"][0].update(mean_difference_bps=0.1, interval=None)
        self.assertFalse(d.record(a, [0] * 5)["full_family_intervals_issued"])
        self.assertFalse(d.record(a, [0] * 5)["issued_and_covered"])

    def test_partial_interval_claims_do_not_disappear_from_false_claim_rate(self):
        a = dict(
            contrasts=[dict(mean_difference_bps=0.1, interval=[0.01, 0.2]) for _ in range(5)],
            full_family_lower_bounds_clear_hurdle=None,
        )
        a["contrasts"][4]["interval"] = None
        r = d.record(a, [0, 0.1, 0.1, 0.1, 0.1])
        self.assertTrue(r["any_false_positive"])
        self.assertFalse(r["full_family_intervals_issued"])
        self.assertFalse(r["full_family_screen_cleared"])


class PublicationTests(unittest.TestCase):
    def test_published_recipe_trace_and_rates_retain_every_trial(self):
        r = publication()
        self.assertEqual(core.sha(d.PLAN), d.PLAN_SHA256)
        self.assertEqual(r["methods"], d.methods())
        self.assertEqual(len(r["cells"]), 18)
        rows = list(csv.DictReader(io.StringIO((d.PUBLICATION / "trials.csv").read_text())))
        self.assertEqual(len(rows), 1800)
        for c in r["cells"]:
            selected = [
                x
                for x in rows
                if (x["scenario"], float(x["persistence"]), int(x["block_ms"]))
                == (c["scenario"], c["persistence"], c["block_ms"])
            ]
            self.assertEqual(len(selected), 100)
            self.assertEqual({int(x["trial"]) for x in selected}, set(range(100)))
            self.assertEqual(Counter(x["status"] for x in selected), c["status_counts"])
            for trace_key, metric in (
                ("any_false_positive", "false_positive_rate"),
                ("full_family_screen_cleared", "full_family_screen_rate"),
                ("issued_and_covered", "issued_and_covered_frequency"),
            ):
                self.assertEqual(
                    sum(x[trace_key] == "True" for x in selected), c[metric]["successes"]
                )
            issued = sum(x["full_family_intervals_issued"] == "True" for x in selected)
            self.assertEqual(c["conditional_joint_coverage"]["trials"], issued)
            self.assertEqual(c["trials_without_full_family_intervals"], 100 - issued)
            self.assertEqual(
                c["false_positive_rate"]["trials"], 0 if c["scenario"] == "positive" else 100
            )
        for name in (
            "market_observations",
            "case_or_plan_mutations",
            "market_coverage_validated",
            "formal_power_established",
            "block_length_selected",
            "formal_conclusion_authorized",
            "research_advancement_authorized",
            "deployment_authorized",
        ):
            self.assertFalse(r[name])

    def test_publication_replays_actual_engine_or_blocks_different_runtime(self):
        r = publication()
        if r["numpy_version"] == d.np.__version__:
            self.assertEqual(d.verify(d.PUBLICATION), r)
        else:
            with self.assertRaises(ValueError):
                d.verify(d.PUBLICATION)

    def test_chart_is_deterministic_and_isolated_from_application_styles(self):
        import matplotlib as mpl

        r = publication()
        first = d.chart(r)
        with mpl.rc_context({"axes.facecolor": "pink", "font.size": 23, "figure.dpi": 231}):
            self.assertEqual(d.chart(r), first)
        self.assertIn("synthetic only", first)
        self.assertIn("persistence", first)
        self.assertNotIn("<script", first)
        self.assertTrue(all(line == line.rstrip() for line in first.splitlines()))
        md, page = d.render(r)
        self.assertIn("operating-characteristics.svg", md)
        self.assertIn('<svg style="max-width:100%;height:auto"', page)
        self.assertIn("N/A", md)

    def test_roundtrip_recomputes_and_reindexed_tampering_does_not_pass(self):
        r = publication()
        trace = (d.PUBLICATION / "trials.csv").read_text()
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "diagnostic"
            with patch.object(d, "calculate", return_value=(r, trace)) as calculate:
                self.assertEqual(d.write(out), r)
                self.assertEqual(d.verify(out), r)
                self.assertEqual(calculate.call_count, 2)
                r = {**r, "market_coverage_validated": True}
                (out / "result.json").write_bytes(core.encoded(r))
                (out / "checksums.json").write_bytes(
                    core.encoded(
                        {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                    )
                )
                with self.assertRaises(ValueError):
                    d.verify(out)
        with tempfile.TemporaryDirectory(dir=core.ROOT) as temp:
            with self.assertRaises(ValueError):
                d.write(Path(temp) / "forbidden")

    def test_zero_false_claims_keep_monte_carlo_uncertainty(self):
        rate = d.legacy.wilson(0, 100)
        self.assertGreater(rate["mc_ci_95"][1], 0.03)
        self.assertIsNone(d.legacy.wilson(0, 0)["rate"])

    def test_cli_has_no_selectable_trial_grid_and_sanitizes_failure(self):
        output = io.StringIO()
        with (
            patch.object(d, "verify", side_effect=OSError("private failure")),
            redirect_stdout(output),
        ):
            self.assertEqual(d.main(["verify", "--out", "missing"]), 2)
        self.assertNotIn("private failure", output.getvalue())
        with redirect_stdout(io.StringIO()), patch("sys.stderr", new=io.StringIO()):
            with self.assertRaises(SystemExit):
                d.main(["export", "--out", "x", "--trials", "1"])


class DiagnosticHTTPTests(unittest.TestCase):
    setUp = case_tests.ModelCaseHTTPTests.setUp
    get = case_tests.ModelCaseHTTPTests.get
    post = case_tests.ModelCaseHTTPTests.post

    def test_read_only_routes_require_verification_and_retain_scope(self):
        with patch.object(d, "verify", return_value=publication()) as verify:
            r = self.get("/case-bootstrap-diagnostic.json")
            self.assertEqual(r["trace_rows"], 1800)
            for suffix, expected in [("html", b"<svg"), ("svg", b"<svg")]:
                with self.opener.open(
                    self.base + "/case-bootstrap-diagnostic." + suffix, timeout=20
                ) as response:
                    self.assertIn(expected, response.read())
                    self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(verify.call_count, 3)
            with self.assertRaises(HTTPError) as cm:
                self.opener.open(
                    Request(
                        self.base + "/case-bootstrap-diagnostic.json",
                        headers={"Origin": "https://example.com"},
                    ),
                    timeout=20,
                )
            self.assertEqual(cm.exception.code, 403)
            cm.exception.close()
        with self.assertRaises(HTTPError) as cm:
            self.post("/case-bootstrap-diagnostic.json", {})
        self.assertEqual(cm.exception.code, 404)
        cm.exception.close()

    def test_failed_source_blocks_report_without_exposing_exception(self):
        with patch.object(d, "verify", side_effect=OSError("sensitive source")):
            with self.assertRaises(HTTPError) as cm:
                self.get("/case-bootstrap-diagnostic.json")
            self.assertEqual(cm.exception.code, 409)
            self.assertNotIn(b"sensitive source", cm.exception.read())
            cm.exception.close()


if __name__ == "__main__":
    unittest.main()

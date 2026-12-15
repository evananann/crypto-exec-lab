"""Trace reconciliation and source-bound replay for the fixed conditional experiment."""

from contextlib import redirect_stdout
import csv
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, covariance_bound_experiment as d


def publication():
    return core.strict_json((d.PUBLICATION / "result.json").read_bytes())


class ExperimentTests(unittest.TestCase):
    def test_seeded_prefixes_match_separate_generation_and_frozen_chain(self):
        a = d.prefix_statistics((10, 120), 0.8, 17)
        self.assertEqual(a, d.prefix_statistics((10, 120), 0.8, 17))
        self.assertEqual(a[10], d.prefix_statistics((10,), 0.8, 17)[10])
        frozen = d.prefix_statistics((1, 120), 1, 17)
        self.assertEqual(frozen[120]["sums"], [120 * x for x in frozen[1]["sums"]])
        self.assertNotEqual(a[120]["sha256"], d.prefix_statistics((120,), 0, 17)[120]["sha256"])
        for counts, rho in (
            ((), 0.8),
            ((0,), 0.8),
            ((True,), 0.8),
            ((1000001,), 0.8),
            ((2,), float("nan")),
            ((2,), True),
        ):
            with self.assertRaises(ValueError):
                d.prefix_statistics(counts, rho, 17)

    def test_all_fixed_conditions_and_coupled_streams_are_retained(self):
        cells, rows = d.simulate(2)
        self.assertEqual((len(cells), len(rows)), (12, 24))
        self.assertEqual((cells, rows), d.simulate(2))
        for trial in (0, 1):
            selected = [r for r in rows if r["trial"] == trial]
            self.assertEqual(len({r["source_seed"] for r in selected}), 1)
            for rho in (0, 0.8):
                for n in (120, 16200):
                    group = [
                        r for r in selected if (r["actual_persistence"], r["points"]) == (rho, n)
                    ]
                    self.assertEqual(len(group), 3)
                    self.assertEqual(len({r["sign_stream_sha256"] for r in group}), 1)
        for count in (0, True, 101):
            with self.assertRaises(ValueError):
                d.simulate(count)

    def test_publication_trace_reconciles_every_rate_and_denominator(self):
        r = publication()
        self.assertEqual(core.sha(d.PLAN), d.PLAN_SHA256)
        self.assertEqual(r["methods"], d.methods())
        self.assertEqual((len(r["cells"]), r["trace_rows"]), (12, 1200))
        rows = list(csv.DictReader(io.StringIO((d.PUBLICATION / "trials.csv").read_text())))
        self.assertEqual(len(rows), 1200)
        for c in r["cells"]:
            selected = [
                x
                for x in rows
                if (x["scenario"], float(x["actual_persistence"]), int(x["points"]))
                == (c["scenario"], c["actual_persistence"], c["points"])
            ]
            self.assertEqual({int(x["trial"]) for x in selected}, set(range(100)))
            self.assertEqual(len(selected), 100)
            for key, metric in (
                ("any_false_positive", "any_false_claim_rate"),
                ("jointly_covered", "joint_coverage"),
                ("all_lower_bounds_positive", "all_lower_bounds_positive_rate"),
            ):
                self.assertEqual(sum(x[key] == "True" for x in selected), c[metric]["successes"])
                expected = 0 if key == "any_false_positive" and c["scenario"] == "positive" else 100
                self.assertEqual(c[metric]["trials"], expected)
            self.assertGreater(
                c["joint_coverage"]["mc_ci_95"][1] - c["joint_coverage"]["mc_ci_95"][0], 0
            )
        for key in (
            "market_observations",
            "market_covariance_assumptions_validated",
            "formal_conclusion_authorized",
            "research_advancement_authorized",
            "deployment_authorized",
        ):
            self.assertFalse(r[key])

    def test_full_publication_replays_or_blocks_changed_numerical_runtime(self):
        r = publication()
        if r["numpy_version"] == d.np.__version__:
            self.assertEqual(d.verify(d.PUBLICATION), r)
        else:
            with self.assertRaises(ValueError):
                d.verify(d.PUBLICATION)

    def test_roundtrip_recomputes_and_reindexed_tampering_stays_blocked(self):
        r = publication()
        trace = (d.PUBLICATION / "trials.csv").read_text()
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "experiment"
            with patch.object(d, "calculate", return_value=(r, trace)) as calculate:
                self.assertEqual(d.write(out), r)
                self.assertEqual(d.verify(out), r)
                self.assertEqual(calculate.call_count, 2)
                altered = {**r, "market_observations": 1}
                (out / "result.json").write_bytes(core.encoded(altered))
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

    def test_cli_and_report_keep_assumptions_explicit(self):
        output = io.StringIO()
        with (
            redirect_stdout(output),
            patch.object(d, "verify", side_effect=OSError("private secret")),
        ):
            self.assertEqual(d.main(["verify", "--out", "absent"]), 2)
        self.assertNotIn("private secret", output.getvalue())
        with redirect_stdout(io.StringIO()), patch("sys.stderr", new=io.StringIO()):
            with self.assertRaises(SystemExit):
                d.main(["export", "--out", "absent", "--trials", "1"])
        md, page = d.render(publication())
        self.assertIn("N/A", md)
        self.assertIn("Existing private-case protocol caps are not changed", md)
        self.assertIn("unvalidated", page)


if __name__ == "__main__":
    unittest.main()

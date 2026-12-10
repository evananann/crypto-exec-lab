"""Paired cancellation is conditional; missing absolute outcomes stay missing."""

from contextlib import redirect_stdout
import csv
from http.server import ThreadingHTTPServer
import io
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.request import ProxyHandler, build_opener

from research.bot import core, cost_gate_trial as trial, paired_missingness as audit, server


def encoded_csv(rows, fields):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode()


def reindex(out):
    (out / "checksums.json").write_bytes(
        core.encoded(
            {
                str(p.relative_to(out)): core.sha(p)
                for p in out.rglob("*")
                if p.is_file() and p != out / "checksums.json"
            }
        )
    )


class MissingnessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.pin = core.strict_json((trial.PUBLICATION / "demonstration.json").read_bytes())[
            "journal_id"
        ]

    def analyze(self, name="missing"):
        return audit.analyze(trial.PUBLICATION / name, self.pin)

    def custom_source(
        self, missing_decision=False, missing_label_index=1, insufficient_depth=False
    ):
        request = core.strict_json((trial.EXAMPLE / "request.json").read_bytes())
        c = trial.contract(request)
        raw = (trial.EXAMPLE / "decisions.csv").read_bytes()
        if missing_decision:
            rows = trial.parsed(raw, trial.DECISIONS, c)
            rows[0].update({k: "" for k in trial.DECISIONS[4:]})
            rows[0].update(decision_status="MISSING", missing_reason="forecast unavailable")
            raw = encoded_csv(rows, trial.DECISIONS)
        journal = self.root / "journal"
        pin = trial.record(c, raw, journal)["journal_id"]
        labels = trial.parsed((trial.EXAMPLE / "labels-complete.csv").read_bytes(), trial.LABELS, c)
        if insufficient_depth:
            labels[0]["entry_ask_size"] = "0"
        elif missing_label_index is not None:
            labels[missing_label_index].update({k: "" for k in trial.LABELS[4:]})
            labels[missing_label_index].update(
                label_status="MISSING", missing_reason="measurement unavailable"
            )
        path = self.root / "measurements.csv"
        path.write_bytes(encoded_csv(labels, trial.LABELS))
        source = self.root / "source"
        trial.score(journal, path, pin, source)
        return source, pin

    def test_complete_pairs_match_every_original_mean(self):
        r = self.analyze("complete")
        self.assertEqual(len(r["contrasts"]), 5)
        self.assertEqual(len(r["paired_rows"]), 40)
        for p in r["contrasts"]:
            self.assertEqual(p["opportunities"], 8)
            self.assertEqual(p["status"], "FULLY_MEASURED_PAIRED_DIFFERENCES")
            self.assertAlmostEqual(
                p["conditional_mean_difference_bps"], p["original_strict_mean_difference_bps"]
            )
            self.assertIsNone(p["unresolved_average_to_reach_zero_bps"])

    def test_three_relative_comparisons_cancel_but_absolute_means_remain_unknown(self):
        missing, complete = self.analyze(), self.analyze("complete")
        for p, observed in zip(missing["contrasts"][:3], complete["contrasts"][:3], strict=True):
            self.assertEqual(p["status"], "CONDITIONAL_ON_SHARED_UTILITY")
            self.assertTrue(p["cancellation_assumption_required"])
            self.assertEqual(p["conditional_canceled_unknown_pairs"], 1)
            self.assertEqual(p["unresolved_pairs"], 0)
            self.assertIsNone(p["original_strict_mean_difference_bps"])
            self.assertAlmostEqual(
                p["conditional_mean_difference_bps"], observed["conditional_mean_difference_bps"]
            )
        for p in missing["contrasts"][3:]:
            self.assertEqual(p["status"], "UNRESOLVED")
            self.assertIsNone(p["conditional_mean_difference_bps"])
        for name in trial.POLICIES[:-1]:
            self.assertIsNone(missing["original_policies"][name]["mean_net_bps"])
        self.assertFalse(missing["original_complete_measurement_coverage"])
        self.assertFalse(missing["missing_utilities_imputed"])

    def test_unknown_intents_do_not_cancel_even_when_both_are_none(self):
        source, pin = self.custom_source(missing_decision=True, missing_label_index=None)
        r = audit.analyze(source, pin)
        for p in r["contrasts"]:
            self.assertGreaterEqual(p["unresolved_pairs"], 1)
            self.assertEqual(p["conditional_canceled_unknown_pairs"], 0)
            self.assertIsNone(p["conditional_mean_difference_bps"])

    def test_different_actions_with_missing_measurements_remain_unresolved(self):
        source, pin = self.custom_source()
        r = audit.analyze(source, pin)
        p = r["contrasts"][1]
        self.assertEqual(p["unresolved_pairs"], 1)
        row = next(
            v
            for v in r["paired_rows"]
            if v["candidate"] == p["candidate"]
            and v["control"] == p["control"]
            and v["pair_status"] == "UNRESOLVED_PAIRED_DIFFERENCE"
        )
        self.assertEqual((row["candidate_action"], row["control_action"]), (0, 1))
        self.assertEqual(row["candidate_net_bps"], 0)
        self.assertIsNone(row["control_net_bps"])
        self.assertIsNone(row["conditional_difference_bps"])

    def test_known_contribution_uses_full_calendar_not_survivor_average(self):
        r = self.analyze()
        for p in r["contrasts"]:
            rows = [
                v
                for v in r["paired_rows"]
                if (v["candidate"], v["control"]) == (p["candidate"], p["control"])
            ]
            known_sum = sum(
                v["conditional_difference_bps"]
                for v in rows
                if v["conditional_difference_bps"] is not None
            )
            self.assertAlmostEqual(p["known_contribution_to_full_calendar_bps"], known_sum / 8)

    def test_tipping_value_is_algebraic_equality_not_imputed_pnl(self):
        for p in self.analyze()["contrasts"][3:]:
            known = p["known_contribution_to_full_calendar_bps"] * 8
            count = p["unresolved_pairs"]
            threshold = p["unresolved_average_to_reach_zero_bps"]
            self.assertAlmostEqual(known + count * threshold, 0)
            self.assertGreater(known + count * (threshold + 1), 0)
            self.assertLess(known + count * (threshold - 1), 0)
            self.assertIsNone(p["conditional_mean_difference_bps"])

    def test_insufficient_depth_cancellation_remains_explicitly_conditional(self):
        source, pin = self.custom_source(missing_label_index=None, insufficient_depth=True)
        r = audit.analyze(source, pin)
        self.assertEqual(r["contrasts"][0]["status"], "CONDITIONAL_ON_SHARED_UTILITY")
        self.assertIsNone(r["original_policies"]["local_cost_gate"]["mean_net_bps"])
        self.assertIn("infeasible", " ".join(r["limitations"]))

    def test_cancellation_does_not_mask_contradictory_shared_action_records(self):
        source = trial.verify_result(trial.PUBLICATION / "missing", self.pin)
        source["opportunities"][0]["policies"]["local_nominal"]["status"] = (
            "different_execution_rule"
        )
        with self.assertRaises(ValueError):
            audit.comparisons(source)

    def test_source_bytes_and_original_means_are_unchanged(self):
        source = trial.PUBLICATION / "missing"
        before = {p.name: p.read_bytes() for p in source.iterdir()}
        r = audit.analyze(source, self.pin)
        original = core.strict_json((source / "result.json").read_bytes())
        self.assertEqual(r["original_policies"], original["policies"])
        self.assertEqual(before, {p.name: p.read_bytes() for p in source.iterdir()})

    def test_all_promotion_and_real_observation_flags_stay_false(self):
        r = self.analyze("complete")
        for name in (
            "statistical_inference_performed",
            "missing_utilities_imputed",
            "research_advancement_authorized",
            "deployment_authorized",
        ):
            self.assertIs(r[name], False)
        self.assertEqual(r["observations_collected_by_this_command"], 0)
        self.assertEqual(r["account_actions_performed"], 0)

    def test_relocated_bundle_replays_without_original_source_paths(self):
        source = self.root / "input"
        shutil.copytree(trial.PUBLICATION / "missing", source)
        out = self.root / "audit"
        expected = audit.write(source, self.pin, out)
        shutil.rmtree(source)
        moved = self.root / "relocated"
        shutil.move(out, moved)
        self.assertEqual(audit.verify(moved, self.pin), expected)

    def test_reindexed_arithmetic_and_readable_reports_are_recomputed(self):
        out = self.root / "audit"
        audit.write(trial.PUBLICATION / "missing", self.pin, out)
        original = (out / "audit.json").read_bytes()
        r = core.strict_json(original)
        r["contrasts"][0]["conditional_mean_difference_bps"] = 200
        (out / "audit.json").write_bytes(core.encoded(r))
        reindex(out)
        with self.assertRaises(ValueError):
            audit.verify(out, self.pin)
        (out / "audit.json").write_bytes(original)
        (out / "README.md").write_text("Unsupported profitability claim")
        reindex(out)
        with self.assertRaises(ValueError):
            audit.verify(out, self.pin)

    def test_original_pin_is_checked_before_source_measurements_are_opened(self):
        with patch.object(trial.execution, "read", wraps=trial.execution.read) as reader:
            with self.assertRaises(ValueError):
                audit.analyze(trial.PUBLICATION / "missing", "0" * 64)
        self.assertFalse(any(Path(c.args[0]).name == "labels.csv" for c in reader.call_args_list))

    def test_cli_writes_and_verifies_without_leaking_private_paths_on_failure(self):
        out = self.root / "cli"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(
                audit.main(
                    [
                        "audit",
                        "--source",
                        str(trial.PUBLICATION / "missing"),
                        "--expected-journal-id",
                        self.pin,
                        "--out",
                        str(out),
                    ]
                ),
                0,
            )
            self.assertEqual(
                audit.main(["verify", "--out", str(out), "--expected-journal-id", self.pin]), 0
            )
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(
                audit.main(["verify", "--out", str(out), "--expected-journal-id", "0" * 64]), 2
            )
        self.assertIn("BLOCKED_MISSINGNESS_AUDIT", log.getvalue())
        self.assertNotIn(str(self.root), log.getvalue())

    def test_public_demo_replays_and_exposes_every_comparison(self):
        r = audit.verify_demonstration(audit.PUBLICATION)
        self.assertEqual(set(r), {"complete", "missing"})
        page = (audit.PUBLICATION / "report.html").read_text()
        self.assertEqual(page.count("<table>"), 2)
        self.assertIn("WITHHELD", page)
        self.assertIn("Conditional cancellation", page)

    def test_fixed_workbench_report_is_read_only(self):
        store = self.root / "store"
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        response = build_opener(ProxyHandler({})).open(
            f"http://127.0.0.1:{http.server_port}/paired-missingness.html"
        )
        self.assertEqual(response.status, 200)
        self.assertIn(b"Invented method demonstration only", response.read())
        self.assertEqual(list(store.iterdir()), [])


if __name__ == "__main__":
    unittest.main()

"""Separate decision commitments from measurement admission and retain unknowns."""

from contextlib import redirect_stdout
from copy import deepcopy
import csv
from decimal import Decimal
from http.server import ThreadingHTTPServer
import io
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.request import ProxyHandler, build_opener

from research.bot import core, cost_gate_trial as trial, server


def csv_bytes(rows, fields):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def reindex(path):
    (path / "checksums.json").write_bytes(
        core.encoded({p.name: core.sha(p) for p in path.iterdir() if p.name != "checksums.json"})
    )


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.request = core.strict_json((trial.EXAMPLE / "request.json").read_bytes())
        self.c = trial.contract(self.request)
        self.raw = (trial.EXAMPLE / "decisions.csv").read_bytes()
        self.decisions = trial.parsed(self.raw, trial.DECISIONS, self.c)
        self.labels = trial.parsed(
            (trial.EXAMPLE / "labels-complete.csv").read_bytes(), trial.LABELS, self.c
        )
        self.journal = self.root / "journal"
        self.id = trial.record(self.c, self.raw, self.journal)["journal_id"]

    def evaluate(self, rows=None):
        labels = self.root / "labels.csv"
        labels.write_bytes(csv_bytes(self.labels if rows is None else rows, trial.LABELS))
        return trial.evaluate(self.journal, labels, self.id)

    def test_contract_fixes_entire_comparison_family_without_enrollment(self):
        self.assertEqual(self.c["policies"], list(trial.POLICIES))
        self.assertEqual(self.c["contrasts"], [list(p) for p in trial.CONTRASTS])
        self.assertEqual(len(self.c["unmet_enrollment_requirements"]), 5)
        for key in ("registration_authenticated", "enrollment_authorized", "deployment_authorized"):
            self.assertIs(self.c[key], False)
        for change in ({"extra": 1}, {"clock": "UTC"}, {"instrument": "BTC-USDT"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                trial.contract(dict(self.request, **change))

    def test_contract_rejects_invalid_or_unbounded_calendars(self):
        for calendar in (
            dict(start_ms=0, end_ms=10, grid_ms=0),
            dict(start_ms=0, end_ms=1001, grid_ms=1),
            dict(start_ms=10, end_ms=0, grid_ms=1),
            dict(start_ms=True, end_ms=100, grid_ms=10),
            dict(start_ms=9000000001, end_ms=9000000011, grid_ms=10),
        ):
            with self.subTest(calendar=calendar), self.assertRaises(ValueError):
                trial.contract(dict(self.request, calendar=calendar))

    def test_decision_schema_cannot_admit_outcomes(self):
        for field in ("target_bps", "entry_bid", "exit_ask", "net_pnl"):
            rows = [dict(r, **{field: "0"}) for r in self.decisions]
            with self.subTest(field=field), self.assertRaises(ValueError):
                trial.actions(self.c, csv_bytes(rows, (*trial.DECISIONS, field)))

    def test_full_calendar_order_and_unique_ids_are_required(self):
        duplicate = deepcopy(self.decisions)
        duplicate[1]["opportunity_id"] = duplicate[0]["opportunity_id"]
        for rows in (self.decisions[:-1], self.decisions[::-1], duplicate):
            with self.subTest(rows=rows[0]["opportunity_id"]), self.assertRaises(ValueError):
                trial.actions(self.c, csv_bytes(rows, trial.DECISIONS))

    def test_forecast_delivery_must_follow_cutoff_and_precede_decision(self):
        t = int(self.decisions[0]["decision_time_ms"]) * trial.NS
        for delivered in (str(t), str(t + 1), str(t - 101)):
            rows = deepcopy(self.decisions)
            rows[0]["forecast_available_ns"] = delivered
            with self.subTest(delivered=delivered), self.assertRaises(ValueError):
                trial.actions(self.c, csv_bytes(rows, trial.DECISIONS))

    def test_missing_and_stale_decisions_are_unknown_not_abstentions(self):
        for missing in (True, False):
            rows = deepcopy(self.decisions)
            if missing:
                rows[0].update({k: "" for k in trial.DECISIONS[4:]})
                rows[0].update(decision_status="MISSING", missing_reason="forecast not delivered")
            else:
                rows[0]["quote_available_ns"] = str(
                    int(rows[0]["decision_time_ms"]) * trial.NS - 2000 * trial.NS - 1
                )
            action = trial.actions(self.c, csv_bytes(rows, trial.DECISIONS))[0]["actions"]
            self.assertEqual(action["do_nothing"], 0)
            self.assertTrue(all(action[p] is None for p in trial.POLICIES[:-1]))

    def test_same_journal_keeps_actions_when_measurements_disappear(self):
        before = (self.journal / "actions.json").read_bytes()
        complete = self.evaluate()
        missing = trial.evaluate(self.journal, trial.EXAMPLE / "labels-missing.csv", self.id)
        self.assertEqual(complete["journal_id"], missing["journal_id"])
        self.assertEqual(before, (self.journal / "actions.json").read_bytes())
        self.assertEqual(missing["total_opportunities"], 8)
        self.assertEqual(missing["missing_label_rows"], 1)
        self.assertFalse(missing["complete_measurement_coverage"])
        self.assertEqual(missing["policies"]["do_nothing"]["mean_net_bps"], 0)
        for p in trial.POLICIES[:-1]:
            self.assertEqual(missing["policies"][p]["unknown_utilities"], 1)
            self.assertIsNone(missing["policies"][p]["mean_net_bps"])
        self.assertTrue(all(c["mean_difference_bps"] is None for c in missing["contrasts"]))

    def test_bad_expected_pin_stops_before_measurement_file_is_opened(self):
        with patch.object(trial.execution, "read", wraps=trial.execution.read) as reader:
            with self.assertRaises(ValueError):
                trial.evaluate(self.journal, self.root / "never-open.csv", "0" * 64)
            self.assertNotIn(
                self.root / "never-open.csv", [c.args[0] for c in reader.call_args_list]
            )

    def test_reindexed_altered_decisions_cannot_replace_original_commitment(self):
        rows = deepcopy(self.decisions)
        rows[0]["baseline_prediction_bps"] = "0"
        raw = csv_bytes(rows, trial.DECISIONS)
        planned = trial.actions(self.c, raw)
        (self.journal / "decisions.csv").write_bytes(raw)
        (self.journal / "actions.json").write_bytes(core.encoded(planned))
        (self.journal / "commitment.json").write_bytes(
            core.encoded(trial.commitment(self.c, raw, planned))
        )
        reindex(self.journal)
        with self.assertRaises(ValueError):
            trial.verify_journal(self.journal, self.id)

    def test_actions_are_recomputed_even_when_checksums_are_updated(self):
        actions = core.strict_json((self.journal / "actions.json").read_bytes())
        actions[0]["actions"]["cross_nominal"] = 0
        (self.journal / "actions.json").write_bytes(core.encoded(actions))
        reindex(self.journal)
        with self.assertRaises(ValueError):
            trial.verify_journal(self.journal, self.id)

    def test_future_measurement_quotes_are_rejected_at_nanosecond_boundary(self):
        for role, delay in (("entry", 50), ("exit", 5000)):
            rows = deepcopy(self.labels)
            rows[0][role + "_quote_available_ns"] = str(
                (int(rows[0]["decision_time_ms"]) + delay) * trial.NS
            )
            with self.subTest(role=role), self.assertRaises(ValueError):
                self.evaluate(rows)

    def test_stale_quotes_and_insufficient_depth_withhold_whole_calendar_means(self):
        for field, value, status in (
            ("entry_ask_size", "0.0009", "UNKNOWN_INSUFFICIENT_DEPTH"),
            ("exit_bid_size", "0", "UNKNOWN_INSUFFICIENT_DEPTH"),
            (
                "entry_quote_available_ns",
                str((1000000 + 50 - 2001) * trial.NS),
                "UNKNOWN_STALE_MEASUREMENT",
            ),
        ):
            rows = deepcopy(self.labels)
            rows[0][field] = value
            r = self.evaluate(rows)
            self.assertEqual(r["opportunities"][0]["policies"]["cross_cost_gate"]["status"], status)
            self.assertIsNone(r["policies"]["cross_cost_gate"]["mean_net_bps"])

    def test_conflicting_same_timestamp_book_cannot_be_an_independent_snapshot(self):
        rows = deepcopy(self.labels)
        rows[0]["entry_quote_available_ns"] = self.decisions[0]["quote_available_ns"]
        rows[0]["entry_bid"] = "99900"
        with self.assertRaises(ValueError):
            self.evaluate(rows)

    def test_labels_require_full_matching_opportunity_identity(self):
        wrong = deepcopy(self.labels)
        wrong[0]["opportunity_id"] = "another-opportunity"
        for rows in (self.labels[:-1], self.labels[::-1], wrong):
            with self.assertRaises(ValueError):
                self.evaluate(rows)

    def test_signed_cash_and_both_own_notional_fees_match_independent_calculation(self):
        r = self.evaluate()
        for index in (0, 2):
            label, decision = self.labels[index], self.decisions[index]
            utility = r["opportunities"][index]["policies"]["local_nominal"]
            side = utility["action"]
            entry = Decimal(label["entry_ask" if side == 1 else "entry_bid"])
            exit_price = Decimal(label["exit_bid" if side == 1 else "exit_ask"])
            fees = Decimal(".001") * (entry + exit_price) * Decimal(".0005")
            net = Decimal(".001") * side * (exit_price - entry) - fees
            reference = Decimal(".001") * (Decimal(decision["bid"]) + Decimal(decision["ask"])) / 2
            self.assertAlmostEqual(utility["fees_quote"], float(fees))
            self.assertAlmostEqual(utility["net_quote"], float(net))
            self.assertAlmostEqual(utility["net_bps"], float(net / reference * 10000))

    def test_self_contained_result_replays_after_original_journal_is_removed(self):
        result = self.root / "result"
        trial.score(self.journal, trial.EXAMPLE / "labels-complete.csv", self.id, result)
        shutil.rmtree(self.journal)
        relocated = self.root / "relocated"
        shutil.move(result, relocated)
        r = trial.verify_result(relocated, self.id)
        self.assertEqual(r["total_opportunities"], 8)
        for flag in (
            "deployment_authorized",
            "research_advancement_authorized",
            "campaign_enrolled",
            "statistical_inference_performed",
            "actual_fills_validated",
        ):
            self.assertIs(r[flag], False)

    def test_reindexed_report_tampering_is_recomputed_not_trusted(self):
        out = self.root / "result"
        trial.score(self.journal, trial.EXAMPLE / "labels-complete.csv", self.id, out)
        r = core.strict_json((out / "result.json").read_bytes())
        r["policies"]["cross_cost_gate"]["mean_net_bps"] = 100
        (out / "result.json").write_bytes(core.encoded(r))
        reindex(out)
        with self.assertRaises(ValueError):
            trial.verify_result(out, self.id)

    def test_user_supplied_ledgers_remain_private_and_unauthenticated(self):
        request = dict(self.request, evidence_kind="user_supplied", clock="declared_writer_time_ms")
        c = trial.contract(request)
        journal = self.root / "private-journal"
        receipt = trial.record(c, self.raw, journal)
        r = trial.evaluate(journal, trial.EXAMPLE / "labels-complete.csv", receipt["journal_id"])
        self.assertEqual(r["status"], "DESCRIPTIVE_ONLY_UNAUTHENTICATED_SUPPLIED_EVIDENCE")
        self.assertFalse(r["unseen_data_authenticated"])
        with self.assertRaises(ValueError):
            trial.record(c, self.raw, core.ROOT / "data/raw/forbidden-private-trial")

    def test_cli_prepare_record_score_verify_and_sanitized_failure(self):
        c, journal, result = (self.root / n for n in ("contract.json", "cli-journal", "cli-result"))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(
                trial.main(
                    ["prepare", "--request", str(trial.EXAMPLE / "request.json"), "--out", str(c)]
                ),
                0,
            )
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(
                trial.main(
                    [
                        "record",
                        "--contract",
                        str(c),
                        "--decisions",
                        str(trial.EXAMPLE / "decisions.csv"),
                        "--out",
                        str(journal),
                    ]
                ),
                0,
            )
        pin = output.getvalue().strip()
        self.assertEqual(pin, self.id)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(
                trial.main(
                    [
                        "score",
                        "--journal",
                        str(journal),
                        "--labels",
                        str(trial.EXAMPLE / "labels-complete.csv"),
                        "--expected-journal-id",
                        pin,
                        "--out",
                        str(result),
                    ]
                ),
                0,
            )
            self.assertEqual(
                trial.main(["verify", "--out", str(result), "--expected-journal-id", pin]), 0
            )
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(
                trial.main(["verify", "--out", str(result), "--expected-journal-id", "0" * 64]), 2
            )
        self.assertIn("BLOCKED_COST_GATE_TRIAL", output.getvalue())
        self.assertNotIn(str(self.root), output.getvalue())

    def test_public_synthetic_demonstration_is_reproducible_and_has_all_tables(self):
        summary = trial.verify_demonstration(trial.PUBLICATION)
        self.assertEqual(len(summary["contrasts"]), 5)
        self.assertFalse(summary["real_market_evidence"])
        page = (trial.PUBLICATION / "report.html").read_text()
        self.assertEqual(page.count("<table>"), 4)
        self.assertIn("WITHHELD", page)

    def test_fixed_workbench_report_neither_enrolls_nor_creates_studies(self):
        store = self.root / "store"
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
        worker = Thread(target=http.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        opener = build_opener(ProxyHandler({}))
        response = opener.open(f"http://127.0.0.1:{http.server_port}/cost-gate-trial.html")
        self.assertEqual(response.status, 200)
        self.assertIn(b"Invented method demonstration only", response.read())
        self.assertEqual(list(store.iterdir()), [])


if __name__ == "__main__":
    unittest.main()

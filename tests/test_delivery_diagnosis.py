"""Timing bounds are diagnostic only; no new READY slots or hidden latency claims."""

from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from research.marketdata import delivery_diagnosis as d, delivery_diagnosis_report as report
from research.marketdata import paired_delivery as paired

MS = 1000000


def receipt(fid, at):
    return dict(frame_id=fid, received_ns=at)


class BoundTests(unittest.TestCase):
    def test_complete_window_includes_late_receipt_but_not_ready_claim(self):
        s = 100 * MS
        r = d.receipt_window([receipt(1, s + 4 * MS)], s, 200 * MS)
        self.assertEqual(r["kind"], "RECEIPT_WINDOW_POSSIBLE")
        row = dict(status="NO_VALID_FEATURE", started_ns=s, finished_ns=s + 10)
        self.assertEqual(
            d.reason(row, r, [receipt(1, s + 4 * MS)], {}, {}),
            "FRESH_RECEIPT_AFTER_SELECTION_START",
        )
        self.assertNotEqual(row["status"], "READY")

    def test_receipt_exactly_at_latest_finish_is_ineligible(self):
        s = 100 * MS
        r = d.receipt_window([receipt(1, s + 5 * MS)], s, 200 * MS)
        self.assertEqual(r["kind"], "NO_BOOK_RECEIPT_BY_WINDOW_END")
        self.assertEqual(r["fresh_frame_ids_in_deadline_window"], [])

    def test_exact_age_boundary_possible_but_older_receipt_not_padded(self):
        s = 100 * MS
        self.assertEqual(
            d.receipt_window([receipt(1, s - 20 * MS)], s, 200 * MS)["kind"],
            "RECEIPT_WINDOW_POSSIBLE",
        )
        self.assertEqual(
            d.receipt_window([receipt(1, s - 20 * MS - 1)], s, 200 * MS)["kind"],
            "NO_FRESH_RECEIPT_IN_WINDOW",
        )

    def test_right_censoring_does_not_prove_missing_source(self):
        s = 100 * MS
        r = d.receipt_window([receipt(1, 1)], s, s)
        self.assertEqual(r["kind"], "RIGHT_CENSORED_SOURCE_WINDOW")
        self.assertEqual(
            d.receipt_window([receipt(1, s - 1)], s, s)["kind"], "RECEIPT_WINDOW_POSSIBLE"
        )

    def test_no_interpolation_between_old_and_future_quotes(self):
        r = d.receipt_window([receipt(1, 10 * MS), receipt(2, 200 * MS)], 100 * MS, 300 * MS)
        self.assertEqual(r["kind"], "NO_FRESH_RECEIPT_IN_WINDOW")

    def test_bad_numeric_types_duplicates_and_regressions_block(self):
        for receipts in [
            [receipt(1, True)],
            [receipt(1, 1.0)],
            [receipt(1, 2), receipt(1, 3)],
            [receipt(1, 3), receipt(2, 2)],
        ]:
            with self.assertRaises(ValueError):
                d.receipt_window(receipts, 100, 1000)
        with self.assertRaises(ValueError):
            d.receipt_window([], False, 1000)

    def test_overlap_is_half_open_and_never_double_counts(self):
        self.assertEqual(d.overlap_ns(5, 15, [(0, 10), (10, 20)]), 10)
        self.assertEqual(d.overlap_ns(10, 10, [(0, 10), (10, 20)]), 0)
        for ops in [[(0, 11), (10, 20)], [(10, 20), (0, 5)]]:
            with self.assertRaises(ValueError):
                d.overlap_ns(0, 20, ops)

    def test_stage_parts_and_unknown_wait_conserve_exactly(self):
        event = dict(processing_started_ns=125, book_read_ns=145, completed_ns=150)
        r = d.packet_stages(receipt(1, 100), 110, event, [(90, 105), (110, 120)])
        self.assertEqual([r[k] for k in d.AGE_PARTS[:4]], [10, 15, 20, 5])
        self.assertEqual(r["receive_to_feature_complete_ns"], 50)
        self.assertEqual(r["dispatch_wait_overlap_with_observed_operations_ns"], 10)
        self.assertEqual(r["dispatch_wait_unattributed_ns"], 5)
        with self.assertRaises(ValueError):
            d.packet_stages(receipt(1, 100), 130, event, [])

    def test_cached_age_identity_and_wrong_age_rejection(self):
        rows = [receipt(1, 100)]
        event = dict(processing_started_ns=125, book_read_ns=145, completed_ns=150)
        window = d.receipt_window(rows, 180, 10 * MS)
        row = dict(
            slot=0,
            status="READY",
            scheduled_ns=180,
            started_ns=180,
            finished_ns=185,
            candidate_event_id="wire-1",
            selected_feature_event_id="wire-1",
            feature_age_at_finish_ns=85,
            action="NO_ORDER",
        )
        result = d.decision_diagnosis(row, window, rows, {1: event}, {1: 110}, [(125, 150)])
        self.assertEqual(sum(result["cached_feature_age_parts_ns"].values()), 85)
        self.assertEqual(
            list(result["cached_feature_age_parts_ns"].values()), [10, 15, 20, 5, 30, 5]
        )
        row["feature_age_at_finish_ns"] = 84
        with self.assertRaises(ValueError):
            d.decision_diagnosis(row, window, rows, {1: event}, {1: 110}, [(125, 150)])
        row["feature_age_at_finish_ns"] = 85
        with self.assertRaises(ValueError):
            d.decision_diagnosis(
                row, window, rows, {1: dict(event, completed_ns=180)}, {1: 110}, [(125, 150)]
            )
        row["finished_ns"] = window["latest_finish_ns"] + 1
        row["feature_age_at_finish_ns"] = row["finished_ns"] - 100
        with self.assertRaises(ValueError):
            d.decision_diagnosis(row, window, rows, {1: event}, {1: 110}, [(125, 150)])

    def test_pending_stages_and_strict_completion_equality(self):
        rows = [receipt(1, 100)]
        window = d.receipt_window(rows, 200, 10 * MS)
        row = dict(status="STALE_FEATURE", started_ns=200, finished_ns=201)
        for a, p, b, c, expected in [
            (210, 220, 230, 240, "PRODUCER_DISPATCH_PENDING"),
            (150, 210, 220, 230, "DISPATCH_TO_WORKER_PENDING"),
            (150, 170, 210, 220, "DECODE_RECONSTRUCTION_PENDING"),
            (150, 170, 190, 210, "FEATURE_COMPLETION_PENDING_OR_EQUAL"),
            (150, 170, 190, 200, "FEATURE_COMPLETION_PENDING_OR_EQUAL"),
        ]:
            event = dict(processing_started_ns=p, book_read_ns=b, completed_ns=c)
            self.assertEqual(d.reason(row, window, rows, {1: event}, {1: a}), expected)

    def test_source_gate_and_late_gate_can_overlap_without_double_counting(self):
        rows = [receipt(1, 1)]
        s = 100 * MS
        window = d.receipt_window(rows, s, 200 * MS)
        row = dict(status="MISSED_SLOT", started_ns=s + 6 * MS, finished_ns=s + 6 * MS + 1)
        self.assertEqual(d.reason(row, window, rows, {}, {}), "NO_FRESH_RECEIPT_IN_WINDOW")
        row["status"] = "READY"
        with self.assertRaises(ValueError):
            d.reason(row, window, rows, {}, {})


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = report.verify(report.PUBLICATION)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_full_calendar_source_bound_and_original_readiness_remain(self):
        r = self.result
        self.assertEqual(r["paired_opportunities"], 400)
        self.assertEqual(r["observer_decisions"], 800)
        self.assertEqual(r["packet_records"], 364)
        self.assertEqual(
            r["source_window_counts"],
            dict(
                NO_BOOK_RECEIPT_BY_WINDOW_END=42,
                NO_FRESH_RECEIPT_IN_WINDOW=185,
                RECEIPT_WINDOW_POSSIBLE=171,
                RIGHT_CENSORED_SOURCE_WINDOW=2,
            ),
        )
        self.assertEqual(r["actual_ready_counts"], dict(reference=0, candidate=2))
        self.assertEqual(r["publisher_book_timestamp_gap_ms"]["minimum"], 100)
        self.assertEqual(r["publisher_book_timestamp_gap_ms"]["maximum"], 100)
        self.assertEqual(r["observed_book_receipt_gap_ns"]["count"], 180)
        self.assertEqual(r["fixed_observer_limits"]["maximum_feature_age_ns"], 20 * MS)
        self.assertEqual(r["fixed_observer_limits"]["maximum_lateness_ns"], 5 * MS)

    def test_partition_and_independent_lateness_flags_are_preserved(self):
        for variant, late, future in [("reference", 4, 169), ("candidate", 3, 162)]:
            r = self.result["variants"][variant]
            self.assertEqual(sum(r["diagnostic_partition_counts"].values()), 400)
            self.assertEqual(
                r["diagnostic_partition_counts"]["FRESH_RECEIPT_AFTER_SELECTION_START"], future
            )
            self.assertEqual(r["selection_finished_late"], late)
            self.assertEqual(
                r["diagnostic_partition_counts"]["SELECTION_LATE_WITH_RECEIPT_WINDOW"], 2
            )
            self.assertEqual(r["cached_age_records"], 358)
            self.assertEqual(sum(r["cached_age_parts_total_ns"].values()), r["cached_age_total_ns"])
            self.assertTrue(r["age_conservation_verified"])
        c = self.result["variants"]["candidate"]["diagnostic_partition_counts"]
        self.assertEqual(c["PRODUCER_DISPATCH_PENDING"], 3)
        self.assertEqual(c["DISPATCH_TO_WORKER_PENDING"], 2)

    def test_unidentified_delays_and_nonpromotion_remain_explicit(self):
        for key in [
            "actual_statuses_modified",
            "timing_limits_modified",
            "hypothetical_timestamps_substituted",
            "retrospective_receipt_bound_is_policy_result",
            "pure_ipc_queue_vs_os_delay_identified",
            "exchange_to_receiver_latency_identified",
            "clocks_qualified",
            "statistical_inference_performed",
            "optimized_path_selected_for_production",
            "deployment_authorized",
        ]:
            self.assertIs(self.result[key], False)
        self.assertEqual(self.result["account_actions"], 0)

    def test_every_witness_is_retained_and_points_to_original_ids(self):
        rows = [
            json.loads(x)
            for x in (report.PUBLICATION / "decisions.jsonl").read_bytes().splitlines()
        ]
        self.assertEqual(len(rows), 800)
        self.assertEqual(len({(x["leg"], x["variant"], x["slot"]) for x in rows}), 800)
        self.assertTrue(all(x["action"] == "NO_ORDER" for x in rows))
        windows = [
            json.loads(x)
            for x in (report.PUBLICATION / "source-windows.jsonl").read_bytes().splitlines()
        ]
        self.assertEqual(len(windows), 400)
        self.assertEqual(sum(x["kind"] == "RIGHT_CENSORED_SOURCE_WINDOW" for x in windows), 2)
        packets = [
            json.loads(x) for x in (report.PUBLICATION / "packets.jsonl").read_bytes().splitlines()
        ]
        self.assertEqual(len(packets), 364)
        for p in packets:
            self.assertEqual(
                sum(p[k] for k in d.AGE_PARTS[:4]), p["receive_to_feature_complete_ns"]
            )

    def test_reindexed_tampered_witness_and_recommendation_block(self):
        for name in ["decisions.jsonl", "result.json"]:
            out = self.root / name
            shutil.copytree(report.PUBLICATION, out)
            path = out / name
            if name == "result.json":
                value = json.loads(path.read_bytes())
                value["actual_ready_counts"]["candidate"] = 171
                path.write_text(json.dumps(value))
            else:
                rows = path.read_bytes().splitlines()
                r = json.loads(rows[0])
                r["actual_status"] = "READY"
                rows[0] = paired.native.encoded(r)
                path.write_bytes(b"\n".join(rows) + b"\n")
            checks = json.loads((out / "checksums.json").read_bytes())
            checks[name] = sha256(path.read_bytes()).hexdigest()
            (out / "checksums.json").write_text(json.dumps(checks))
            with self.assertRaises(ValueError):
                report.verify(out)

    def test_missing_file_symlink_and_existing_output_block(self):
        out = self.root / "report"
        shutil.copytree(report.PUBLICATION, out)
        (out / "packets.jsonl").unlink()
        with self.assertRaises(ValueError):
            report.verify(out)
        (out / "packets.jsonl").symlink_to(out / "decisions.jsonl")
        with self.assertRaises(ValueError):
            report.verify(out)
        with self.assertRaises(ValueError):
            report.write(out)

    def test_cli_sanitizes_private_path(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = report.main(["verify", "--out", str(self.root / "private-token")])
        self.assertEqual(code, 2)
        self.assertNotIn("private-token", output.getvalue())


if __name__ == "__main__":
    unittest.main()

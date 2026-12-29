"""Known-clock accounting tests; no new observations or alternative policy fitting."""

from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from research.marketdata import phase_concentration as d
import test_phase_reconnect as fixture

MS = 1000000
CONNECTIONS = dict(initial="old", reconnected="new")


def packet(received=1000 * MS, completed=1001 * MS, *, fid=1, depth=True, connection="old"):
    gap = max(0, (completed - received) // 4)
    return dict(
        frame_id=fid,
        event_id=f"wire-{fid}",
        received_ns=received,
        dispatch_ns=received + gap,
        processing_started_ns=received + 2 * gap,
        book_read_ns=received + 3 * gap,
        completed_ns=completed,
        connection_id=connection,
        depth_ok=depth,
        source_kind="update",
    )


def decision(scheduled, started, finished, candidate):
    native = (
        None
        if candidate is None
        else dict(
            event_id=candidate["event_id"],
            received_ns=candidate["received_ns"],
            completed_ns=candidate["completed_ns"],
            values=dict(imbalance={"1": [1, 2] if candidate["depth_ok"] else None}),
        )
    )
    engine = SimpleNamespace(packet=native, last_finished=0, now=iter([started, finished]).__next__)
    return d.trial.shadow.Engine.decision(engine, 0, scheduled)


def diagnose(event, packets, receipts=None, ops=None, cutover=2000 * MS):
    if receipts is None:
        receipts = [
            dict(
                frame_id=p["frame_id"],
                received_ns=p["received_ns"],
                connection_id=p["connection_id"],
            )
            for p in packets
        ]
    return d.decision_trace(
        event,
        d.TimeIndex(receipts, "received_ns"),
        d.TimeIndex(packets, "completed_ns"),
        d.Operations([] if ops is None else ops),
        CONNECTIONS,
        cutover,
    )


class ClockAccountingTests(unittest.TestCase):
    def test_original_age_boundary_is_inclusive(self):
        p = packet()
        e = decision(1020 * MS, 1020 * MS, 1020 * MS, p)
        out = diagnose(e, [p])
        self.assertEqual(out["status"], "READY")
        self.assertTrue(all(out["stages"].values()))
        self.assertEqual(sum(out["candidate_age_parts_ns"].values()), 20 * MS)

    def test_receipt_is_not_computational_availability(self):
        p = packet(completed=1010 * MS)
        e = decision(1005 * MS, 1005 * MS, 1005 * MS, None)
        out = diagnose(e, [p])
        self.assertEqual(out["stages"]["receipt_scheduled"], 1)
        self.assertEqual(out["stages"]["cache_scheduled"], 0)
        self.assertEqual(out["stages"]["ready"], 0)
        self.assertIsNone(out["candidate_age_parts_ns"])

    def test_feature_completed_exactly_at_start_is_not_ready(self):
        p = packet(completed=1005 * MS)
        e = decision(1005 * MS, 1005 * MS, 1005 * MS, p)
        out = diagnose(e, [p])
        self.assertEqual(out["status"], "FEATURE_NOT_READY")
        self.assertEqual(out["actual_candidate_frame"], 1)
        self.assertEqual(out["stages"]["cache_started"], 0)

    def test_start_delay_can_recover_a_recorded_completion(self):
        p = packet(completed=1008 * MS)
        e = decision(1005 * MS, 1009 * MS, 1009 * MS + 1, p)
        out = diagnose(e, [p], ops=[(1000 * MS, 1008 * MS, "wire")])
        self.assertEqual(list(out["stages"].values()), [1, 0, 1, 1, 1, 1])
        self.assertEqual(sum(out["lateness_parts_ns"].values()), 4 * MS + 1)

    def test_late_eligible_candidate_still_fails_original_deadline(self):
        p = packet(completed=1008 * MS)
        e = decision(1001 * MS, 1009 * MS, 1009 * MS + 1, p)
        out = diagnose(e, [p])
        self.assertEqual(out["status"], "MISSED_SLOT")
        self.assertEqual(list(out["stages"].values()), [1, 0, 1, 1, 1, 0])

    def test_finish_can_erode_quote_freshness(self):
        p = packet()
        e = decision(1019 * MS, 1019900000, 1020100000, p)
        out = diagnose(e, [p])
        self.assertEqual(out["status"], "STALE_FEATURE")
        self.assertEqual(list(out["stages"].values()), [1, 1, 1, 0, 0, 0])

    def test_depth_is_separate_from_timing_eligibility(self):
        p = packet(depth=False)
        out = diagnose(decision(1005 * MS, 1005 * MS + 1, 1005 * MS + 2, p), [p])
        self.assertEqual(out["status"], "INSUFFICIENT_DEPTH")
        self.assertEqual(list(out["stages"].values()), [1, 1, 1, 1, 0, 0])

    def test_exact_receipt_time_is_not_a_ready_feature(self):
        p = packet(completed=1000 * MS)
        out = diagnose(decision(1000 * MS, 1000 * MS, 1000 * MS, p), [p])
        self.assertEqual(list(out["stages"].values()), [0, 0, 0, 0, 0, 0])

    def test_cutover_during_decision_does_not_swap_start_candidate(self):
        p = packet(received=1003 * MS, completed=1004 * MS)
        out = diagnose(decision(1005 * MS, 1005500000, 1006100000, p), [p], cutover=1006 * MS)
        self.assertEqual(out["status"], "READY")
        self.assertEqual(out["actual_candidate_frame"], 1)

    def test_post_cutover_gap_is_zero_and_retired_cache_is_rejected(self):
        p = packet()
        e = decision(1006 * MS, 1006 * MS + 1, 1006 * MS + 2, None)
        out = diagnose(e, [p], cutover=1006 * MS)
        self.assertEqual(out["status"], "NO_VALID_FEATURE")
        self.assertEqual(list(out["stages"].values()), [0, 0, 0, 0, 0, 0])
        forged = decision(1006 * MS, 1006 * MS + 1, 1006 * MS + 2, p)
        with self.assertRaises(ValueError):
            diagnose(forged, [p], cutover=1006 * MS)

    def test_future_completion_cannot_be_backdated(self):
        p = packet(completed=1010 * MS)
        forged = decision(1005 * MS, 1005 * MS + 1, 1005 * MS + 2, p)
        with self.assertRaises(ValueError):
            diagnose(forged, [p])

    def test_all_age_and_delay_components_telescope(self):
        p = packet()
        out = diagnose(
            decision(1005 * MS, 1008 * MS, 1010 * MS, p),
            [p],
            ops=[(1006 * MS, 1007 * MS, "metadata")],
        )
        self.assertEqual(sum(out["candidate_age_parts_ns"].values()), 10 * MS)
        self.assertEqual(sum(out["lateness_parts_ns"].values()), 5 * MS)
        self.assertEqual(out["lateness_parts_ns"]["metadata_ns"], MS)
        self.assertEqual(out["lateness_parts_ns"]["unattributed_start_wait_ns"], 2 * MS)

    def test_overlapping_or_future_operations_are_not_fabricated(self):
        with self.assertRaises(ValueError):
            d.Operations([(1, 5, "wire"), (4, 8, "metadata")])
        ops = d.Operations(
            [(1000 * MS, 1008 * MS, "calibration"), (1010 * MS, 1011 * MS, "metadata")]
        )
        first = ops.delay(1001 * MS, 1009 * MS, 1009 * MS)
        second = ops.delay(1002 * MS, 1009 * MS, 1009 * MS)
        self.assertEqual(first["calibration_ns"], 7 * MS)
        self.assertEqual(second["calibration_ns"], 6 * MS)
        self.assertEqual(first["metadata_ns"], 0)

    def test_missing_or_unobserved_decisions_block_diagnosis(self):
        with self.assertRaises(ValueError):
            d.worker_trace([], [], {}, "frozen")
        with self.assertRaises(ValueError):
            d.worker_trace([dict(kind="unobserved", event={})], [], {}, "frozen")

    def test_component_order_is_explicit_and_sum_matches_ready_difference(self):
        f = dict(zip(d.STAGES, [10, 8, 8, 7, 7, 6]))
        c = dict(zip(d.STAGES, [15, 12, 13, 11, 10, 9]))
        parts = d.components(dict(frozen=f, recalibrated=c))
        self.assertEqual(list(parts.values()), [5, -1, 1, -1, -1, 0])
        self.assertEqual(sum(parts.values()), 3)


class ReceiptBoundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.EngineTests.setUpClass()
        cls.meta = deepcopy(fixture.EngineTests.meta)
        cls.env = deepcopy(fixture.EngineTests.env)
        cls.conns = dict(initial=cls.env["clock_id"], reconnected="synthetic-new-connection")
        cls.frames = [
            dict(**f, connection_id=cls.conns["initial"]) for f in fixture.EngineTests.frames[:12]
        ]
        cls.cutover = cls.frames[-1]["received_ns"] + 1000 * MS

    def test_receipt_bound_never_reads_view_or_computes_features(self):
        with patch.object(
            d.RenewableBooks,
            "view",
            side_effect=AssertionError("No feature availability is imputed"),
        ):
            receipts, admission = d.receipt_stream(
                self.frames, self.meta, self.env, [], self.conns, self.cutover
            )
        self.assertEqual(len(admission), len(self.frames))
        self.assertEqual(len(receipts), sum(row["status"] == "APPLIED" for row in admission))
        self.assertTrue(receipts)

    def shifted(self):
        frames = deepcopy(self.frames)
        for row in frames:
            row["received_ns"] += 31000 * MS
        return frames

    def test_stale_and_future_only_metadata_cannot_be_used(self):
        frames = self.shifted()
        for renewals in (
            [],
            [dict(metadata=self.meta, available_ns=frames[-1]["received_ns"] + MS)],
        ):
            with self.subTest(renewals=bool(renewals)), self.assertRaises(ValueError):
                d.receipt_stream(
                    frames, self.meta, self.env, renewals, self.conns, self.cutover + 32000 * MS
                )

    def test_real_available_renewal_preserves_original_thirty_second_gate(self):
        frames = self.shifted()
        renewal = dict(metadata=self.meta, available_ns=self.env["available_ns"] + 20000 * MS)
        receipts, _ = d.receipt_stream(
            frames, self.meta, self.env, [renewal], self.conns, self.cutover + 32000 * MS
        )
        self.assertTrue(receipts)
        self.assertEqual(d.AGE, 20 * MS)
        self.assertEqual(d.DEADLINE, 5 * MS)
        self.assertEqual(d.INTERVAL, 50 * MS)

    def test_rejected_native_message_blocks_instead_of_becoming_a_gap(self):
        frames = deepcopy(self.frames)
        frames[1]["payload_base64"] = "bm90LWpzb24="
        with self.assertRaises(ValueError):
            d.receipt_stream(frames, self.meta, self.env, [], self.conns, self.cutover)

    def test_regressing_receipts_or_reused_ids_are_rejected(self):
        frames = deepcopy(self.frames)
        frames[1]["frame_id"] = 1
        with self.assertRaises(ValueError):
            d.receipt_stream(frames, self.meta, self.env, [], self.conns, self.cutover)

    def test_retired_raw_receipt_cannot_refresh_bound_or_old_book(self):
        frames = deepcopy(self.frames)
        skipped = dict(frames[0], frame_id=len(frames) + 1, received_ns=self.cutover + MS)
        snapshot = dict(
            frames[1],
            frame_id=len(frames) + 2,
            received_ns=self.cutover + 2 * MS,
            connection_id=self.conns["reconnected"],
        )
        frames.extend([skipped, snapshot])
        receipts, admission = d.receipt_stream(
            frames, self.meta, self.env, [], self.conns, self.cutover
        )
        self.assertEqual(admission[-2]["status"], "DISCONNECTED_SKIP")
        self.assertEqual(admission[-1]["status"], "APPLIED")
        self.assertEqual(receipts[-1]["connection_id"], self.conns["reconnected"])
        index = d.TimeIndex(receipts, "received_ns")
        self.assertIsNone(index.latest(self.cutover + MS, self.conns, self.cutover))
        self.assertIsNotNone(index.latest(self.cutover + 2 * MS + 1, self.conns, self.cutover))


class GapBudgetTests(unittest.TestCase):
    def test_paired_accounting_keeps_gap_and_missed_slots(self):
        p = packet()
        source = [dict(frame_id=1, received_ns=p["received_ns"], connection_id="old")]
        frozen = diagnose(
            decision(1005 * MS, 1005 * MS + 1, 1005 * MS + 2, None), [], receipts=source
        )
        candidate = diagnose(decision(1005 * MS, 1005 * MS + 1, 1005 * MS + 2, p), [p])
        gap = diagnose(decision(1005 * MS, 1005 * MS, 1005 * MS, None), [])
        missed = diagnose(decision(1005 * MS, 1011 * MS, 1011 * MS + 1, None), [])
        rows = [
            dict(policies=dict(frozen=frozen, recalibrated=candidate)),
            dict(policies=dict(frozen=gap, recalibrated=gap)),
            dict(policies=dict(frozen=missed, recalibrated=missed)),
        ]
        result = d.region_summary(rows)
        self.assertEqual(result["buckets"], 3)
        self.assertEqual(sum(result["status_counts"]["frozen"].values()), 3)
        self.assertEqual(result["status_counts"]["frozen"], dict(MISSED_SLOT=1, NO_VALID_FEATURE=2))
        self.assertEqual(result["ready_difference"], 1)
        self.assertEqual(sum(result["components"].values()), 1)


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from research.marketdata import phase_concentration_report as report

        cls.report = report
        with patch.object(
            report,
            "render_figures",
            side_effect=AssertionError("Verification must not depend on renderer output"),
        ):
            cls.result = report.verify(report.PUBLICATION)
        cls.rows = report.read_compressed(report.PUBLICATION / "slot-audit.jsonl.gz", 21600)

    @classmethod
    def tearDownClass(cls):
        del cls.rows
        del cls.result

    def test_every_original_bucket_and_gap_remains(self):
        from collections import Counter

        result = self.result
        self.assertEqual(len(self.rows), 21600)
        self.assertEqual(result["observer_decisions"], 43200)
        self.assertEqual(result["post_slots_per_policy"], 10800)
        self.assertEqual({row["session"] for row in self.rows}, set(range(18)))
        for session in range(18):
            rows = [row for row in self.rows if row["session"] == session]
            self.assertEqual([row["slot"] for row in rows], list(range(1200)))
            self.assertEqual(sum(row["slot"] >= 600 for row in rows), 600)
        post = [row for row in self.rows if row["slot"] >= 600]
        for policy in d.POLICIES:
            actual = dict(
                sorted(Counter(row["policies"][policy]["status"] for row in post).items())
            )
            self.assertEqual(actual, result["regions"]["post"]["status_counts"][policy])
        self.assertEqual(result["regions"]["gap_calibration_lead"]["buckets"], 1141)
        self.assertEqual(result["regions"]["post_activation"]["buckets"], 9659)

    def test_all_stage_and_latency_identities_reconcile_per_slot(self):
        for row in self.rows:
            for observation in row["policies"].values():
                stages = observation["stages"]
                self.assertEqual(set(stages), set(d.STAGES))
                self.assertTrue(all(type(v) is int and v in (0, 1) for v in stages.values()))
                self.assertEqual(stages["ready"], int(observation["status"] == "READY"))
                self.assertEqual(
                    sum(observation["lateness_parts_ns"].values()),
                    observation["finished_ns"] - observation["scheduled_ns"],
                )
                age = observation["candidate_age_parts_ns"]
                if age is None:
                    self.assertIsNone(observation["actual_candidate_age_at_finish_ns"])
                else:
                    self.assertTrue(all(v >= 0 for v in age.values()))
                    self.assertEqual(
                        sum(age.values()), observation["actual_candidate_age_at_finish_ns"]
                    )

    def test_exact_pooled_account_is_not_a_faster_feature_claim(self):
        post = self.result["regions"]["post"]
        self.assertEqual(
            [post["components"][name] for name in d.COMPONENTS], [264, 228, -213, 1, 0, 24]
        )
        self.assertEqual(post["ready_difference"], 304)
        self.assertEqual(post["stage_counts"]["frozen"]["ready"], 4565)
        self.assertEqual(post["stage_counts"]["recalibrated"]["ready"], 4869)
        self.assertEqual(post["stage_counts"]["frozen"]["receipt_scheduled"], 4686)
        self.assertEqual(post["stage_counts"]["recalibrated"]["receipt_scheduled"], 4950)
        leading = [self.result["sessions"][i] for i in [15, 16]]
        self.assertEqual(
            sum(
                s["regions"]["post"]["components"]["scheduled_receipt_opportunity"] for s in leading
            ),
            248,
        )
        self.assertEqual(sum(s["regions"]["post"]["ready_difference"] for s in leading), 259)
        case = self.result["sessions"][15]
        self.assertGreater(
            case["packet_latencies_ns"]["recalibrated"]["update"]["receipt_to_feature_ns"]["p95"],
            case["packet_latencies_ns"]["frozen"]["update"]["receipt_to_feature_ns"]["p95"],
        )
        self.assertEqual(
            self.result["sessions"][7]["regions"]["post"]["components"][
                "scheduled_receipt_opportunity"
            ],
            0,
        )

    def test_regions_sum_to_full_post_without_replacing_it(self):
        for session in self.result["sessions"]:
            regions = session["regions"]
            self.assertEqual(
                regions["gap_calibration_lead"]["buckets"] + regions["post_activation"]["buckets"],
                600,
            )
            for name in d.COMPONENTS:
                self.assertEqual(
                    regions["gap_calibration_lead"]["components"][name]
                    + regions["post_activation"]["components"][name],
                    regions["post"]["components"][name],
                )
            for policy in d.POLICIES:
                for key in ("scheduled_source_age_ns", "candidate_finish_age_ns"):
                    dist = session["decision_timing_ns"][policy][key]
                    self.assertEqual(dist["count"] + dist["missing"], 600)

    def test_original_evidence_and_research_decision_are_unchanged(self):
        from hashlib import sha256

        self.assertEqual(
            sha256((d.upstream.PUBLICATION / "result.json").read_bytes()).hexdigest(),
            d.INPUT_SHA256,
        )
        self.assertFalse(self.result["original_replication_screen"])
        self.assertEqual(self.result["original_ready_screen_passing_batches"], 2)
        self.assertTrue(self.result["original_pooled_deadline_non_worsening"])
        self.assertTrue(self.result["retrospective"])
        for key in (
            "new_statistical_inference",
            "financial_holdout_used",
            "host_qualified",
            "clocks_qualified",
            "production_policy_selected",
            "deployment_authorized",
        ):
            self.assertIs(self.result[key], False)
        self.assertEqual(self.result["new_market_observations"], 0)
        self.assertEqual(self.result["thresholds_swept"], 0)
        self.assertEqual(self.result["account_actions"], 0)

    def test_plots_and_compressed_artifacts_are_bound_to_recomputed_data(self):
        from hashlib import sha256
        import json

        bound = self.report.bindings()
        data = json.loads((self.report.PUBLICATION / "plot-data.json").read_bytes())
        self.assertEqual(sha256(self.report.encoded(data)).hexdigest(), bound["plot_data_sha256"])
        self.report.check_artifacts(self.report.PUBLICATION, bound)
        self.assertEqual(data["top_two_gain_sessions"], [15, 16])
        self.assertEqual(len(data["sessions"]), 18)

    def test_changed_report_is_rejected(self):
        from pathlib import Path
        import shutil
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "publication"
            shutil.copytree(self.report.PUBLICATION, out)
            path = out / "README.md"
            path.write_bytes(path.read_bytes() + b"altered")
            with self.assertRaises(ValueError):
                self.report.verify(out)

    def test_resealing_outer_checksums_cannot_change_pinned_audit(self):
        from hashlib import sha256
        import json
        import shutil
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "publication"
            shutil.copytree(self.report.PUBLICATION, out)
            path = out / "slot-audit.jsonl.gz"
            path.write_bytes(path.read_bytes() + b"altered")
            checks = json.loads((out / "checksums.json").read_bytes())
            checks[path.name] = sha256(path.read_bytes()).hexdigest()
            (out / "checksums.json").write_bytes(self.report.encoded(checks))
            with self.assertRaises(ValueError):
                self.report.verify(out)

"""Operational receipts cannot promote a workspace or expose private recorder payloads."""

import copy
from pathlib import Path
import tempfile
import unittest

from research.bot import core, operational_readiness as op, target_preflight


def fixture():
    # Synthetic measurement dictionaries exercise receipt logic; no live requests.
    config = op.read(core.ROOT / "deploy/continuous-capture/feeds.example.json")
    config.update(
        segment_seconds=30,
        maximum_spool_bytes=1000000000,
        reserve_free_bytes=1000000000,
        maximum_silence_seconds=15,
    )
    protocol = dict(
        scope="Independent cloud acquisition qualification only; zero strategy outcomes",
        planned_seconds=600,
        restart_seconds=15,
        minimum_main_span_seconds=590,
        maximum_main_receive_gap_ms=2000,
        maximum_queue_p99_ms=100,
        requires_both_recognized_feeds=True,
        requires_no_capture_or_integrity_faults=True,
        requires_clock_daemon_sync_diagnostics=True,
        production_qualification=False,
        source_sha256={
            n: core.sha(core.ROOT / n)
            for n in (
                "research/continuous_capture.py",
                "research/clock_telemetry.py",
                "research/roadmap/qualification_soak.py",
            )
        },
        frozen_at_utc="2026-12-07T00:00:00+00:00",
        config=config,
    )
    metrics = dict(
        wire_counts={"binance-bbo": 1000, "okx-bbo": 500},
        recognized_bbo_counts={"binance-bbo": 1000, "okx-bbo": 499},
        parse_or_subscription_errors={},
        maximum_receive_gap_ms={"binance-bbo": 100, "okx-bbo": 200},
        receive_span_seconds={"binance-bbo": 599, "okx-bbo": 599},
        enqueue_to_writer=dict(n=1500, maximum_ms=2, p99_ms=1),
        clock_samples=10,
        all_daemon_sync_estimates_available=False,
    )
    checks = {
        k: True
        for k in (
            "main_duration",
            "main_exit_clean",
            "both_feeds",
            "minimum_receive_span",
            "receive_gaps",
            "queue_p99",
            "no_source_errors",
            "integrity",
            "restart_clean",
            "old_files_retained",
        )
    }
    checks["daemon_clock_diagnostics"] = False
    rehearsal = dict(
        protocol=protocol,
        main_process=dict(exit_code=0, forced_kill=False, elapsed_seconds=600.5),
        restart_process=dict(exit_code=0, forced_kill=False, elapsed_seconds=15.5),
        main_metrics=metrics,
        final_metrics=copy.deepcopy(metrics),
        final_integrity=dict(
            integrity_state="verified",
            reported_capture_fault_count=0,
            pending_session_count=0,
            verified_segments=2,
        ),
        original_files_retained=True,
        main_measurements_reproduced=True,
        final_measurements_reproduced=True,
        recorded_checks=checks,
        recorded_status="QUALIFICATION_INCOMPLETE",
        clock_diagnostic_counts=dict(total_samples=10, available_samples=0, synchronized_samples=0),
    )
    return dict(
        schema_version=1,
        evidence_kind="allowlisted_operational_receipt",
        exported_at_utc="2026-12-07T00:11:00+00:00",
        metadata_probe=dict(
            observed_at_utc="2026-12-07T00:00:00+00:00",
            status="PUBLIC_METADATA_REACHABLE",
            sources={"binance": {"available": True}, "okx": {"available": True}},
            outcomes_computed=0,
            models_fitted=False,
            scope="Connectivity only; no WebSocket, data-quality, host-uptime or scientific qualification guarantee.",
        ),
        target_preflight=op.read(target_preflight.PUBLICATION / "observations.json"),
        rehearsal=rehearsal,
        private_source_sha256=dict(
            rehearsal_report="a" * 64, rehearsal_protocol="b" * 64, retained_original_map="c" * 64
        ),
        methods=op.fixed_sources(),
    )


class OperationalReceiptTests(unittest.TestCase):
    def test_dated_receipt_retains_both_independent_blockers(self):
        r = op.derive(fixture())
        self.assertEqual(r["target_status"], "BLOCKED_SPOT_ONLY_MODE")
        self.assertEqual(sum(r["rehearsal_checks"].values()), 10)
        self.assertEqual(r["rehearsal_status"], "QUALIFICATION_INCOMPLETE")
        self.assertFalse(r["production_host_qualified"])
        self.assertFalse(r["target_execution_validated"])
        self.assertFalse(r["study_enrolled"])
        self.assertEqual(r["strategy_outcomes_evaluated"], 0)
        self.assertEqual(r["orders_submitted"], 0)
        self.assertFalse(r["target_mode_changed"])

    def test_even_all_rehearsal_checks_do_not_qualify_production(self):
        data = fixture()
        for key in ("main_metrics", "final_metrics"):
            data["rehearsal"][key]["all_daemon_sync_estimates_available"] = True
        data["rehearsal"]["recorded_checks"]["daemon_clock_diagnostics"] = True
        data["rehearsal"]["recorded_status"] = "BOUNDED_REHEARSAL_PASSED"
        data["rehearsal"]["clock_diagnostic_counts"].update(
            available_samples=10, synchronized_samples=10
        )
        r = op.derive(data)
        self.assertTrue(all(r["rehearsal_checks"].values()))
        for flag in (
            "production_host_qualified",
            "absolute_utc_accuracy_verified",
            "remote_retention_verified",
            "study_enrolled",
            "target_execution_validated",
            "deployment_authorized",
            "formal_conclusion_authorized",
            "candidate_selected",
        ):
            self.assertFalse(r[flag])

    def test_unknown_private_fields_are_rejected_before_persistence(self):
        for branch in ("root", "probe", "protocol", "metrics", "account"):
            data = fixture()
            target = (
                data
                if branch == "root"
                else data["metadata_probe"]
                if branch == "probe"
                else data["rehearsal"]["protocol"]
                if branch == "protocol"
                else data["rehearsal"]["final_metrics"]
                if branch == "metrics"
                else data["target_preflight"]["config"]
            )
            target["private_account_uid"] = "private value"
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "never-created"
                with self.subTest(branch=branch), self.assertRaises(ValueError):
                    op.write(data, out)
                self.assertFalse(out.exists())

    def test_recorded_passes_cannot_override_failed_measurements(self):
        for key in ("main_duration", "both_feeds", "daemon_clock_diagnostics"):
            data = fixture()
            data["rehearsal"]["recorded_checks"][key] = not data["rehearsal"]["recorded_checks"][
                key
            ]
            with self.subTest(key=key), self.assertRaises(ValueError):
                op.derive(data)

    def test_clock_sample_and_queue_count_consistency(self):
        for key in ("count", "latency", "clock", "nan"):
            data = fixture()
            m = data["rehearsal"]["main_metrics"]
            if key == "count":
                m["enqueue_to_writer"]["n"] = 10
            elif key == "latency":
                m["enqueue_to_writer"]["p99_ms"] = 10
            elif key == "clock":
                m.update(clock_samples=0, all_daemon_sync_estimates_available=True)
            else:
                m["maximum_receive_gap_ms"]["binance-bbo"] = float("nan")
            with self.subTest(key=key), self.assertRaises(ValueError):
                op.derive(data)

    def test_thresholds_and_methods_cannot_be_relaxed(self):
        data = fixture()
        data["rehearsal"]["protocol"]["requires_clock_daemon_sync_diagnostics"] = False
        with self.assertRaises(ValueError):
            op.derive(data)
        data = fixture()
        data["rehearsal"]["protocol"]["maximum_main_receive_gap_ms"] = 99999
        with self.assertRaises(ValueError):
            op.derive(data)
        data = fixture()
        data["methods"]["invented"] = "0" * 64
        with self.assertRaises(ValueError):
            op.derive(data)

    def test_export_verify_and_reindexed_host_promotion_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            r = op.write(fixture(), out)
            self.assertEqual(r, op.verify(out))
            r["production_host_qualified"] = True
            (out / "result.json").write_bytes(core.encoded(r))
            (out / "checksums.json").write_bytes(
                core.encoded({k: core.sha(out / k) for k in op.CONTENT})
            )
            with self.assertRaises(ValueError):
                op.verify(out)

    def test_report_tampering_symlinks_and_original_source_outputs_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            op.write(fixture(), out)
            (out / "README.md").write_text("edited")
            (out / "checksums.json").write_bytes(
                core.encoded({k: core.sha(out / k) for k in op.CONTENT})
            )
            with self.assertRaises(ValueError):
                op.verify(out)
            link = Path(tmp) / "link"
            link.symlink_to(out, target_is_directory=True)
            with self.assertRaises(ValueError):
                op.verify(link)
        with self.assertRaises(ValueError):
            op.write(fixture(), target_preflight.PUBLICATION / "not-created")

    def test_observation_headers_are_not_authentication_or_live_state(self):
        data = fixture()
        before = copy.deepcopy(data)
        r = op.derive(data)
        self.assertEqual(data, before)
        self.assertIn("not an atomic live status query", r["scope"])
        self.assertIn("do not independently authenticate", r["scope"])
        self.assertNotIn("clock_samples_data", core.encoded(data).decode())
        self.assertNotIn("body_base64", core.encoded(data).decode())

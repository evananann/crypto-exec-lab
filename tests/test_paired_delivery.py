"""Fixed-limit same-source observers retain queues, failures and paired slots."""

import base64
import json
from pathlib import Path
import tempfile
import unittest

from research.marketdata import paired_delivery as paired, okx_shadow as baseline
from research.marketdata import okx_shadow_report as original, okx_books as native


class EngineTests(unittest.TestCase):
    def source(self):
        root = original.PUBLICATION / "source/probe"
        return (
            root,
            json.loads((root / "metadata-response.json").read_bytes()),
            json.loads((root / "metadata-envelope.json").read_bytes()),
        )

    def test_original_observer_records_match_exactly_for_both_feature_paths(self):
        root, meta, env = self.source()
        for variant in paired.VARIANTS:
            engine = paired.QueuedEngine(meta, env, variant)
            for raw in (root / "journal.jsonl").read_bytes().splitlines():
                row = json.loads(raw)
                if row["kind"] == "wire":
                    engine.now = iter(
                        row[k] for k in ["processing_started_ns", "book_read_ns", "completed_ns"]
                    ).__next__
                    expected = engine.wire(
                        base64.b64decode(row["payload_base64"]),
                        received_ns=row["received_ns"],
                        connection_id=row["connection_id"],
                    )
                else:
                    engine.now = iter(row[k] for k in ["started_ns", "finished_ns"]).__next__
                    expected = engine.decision(row["slot"], row["scheduled_ns"])
                self.assertEqual(native.encoded(expected), native.encoded(row))

    def test_all_timing_limits_match_the_frozen_observer(self):
        for name in ["slots", "interval_ns", "maximum_lateness_ns", "maximum_feature_age_ns"]:
            self.assertEqual(paired.PLAN["observer_limits"][name], baseline.PLAN[name])
        self.assertEqual(
            paired.PLAN["worker_launch_orders"],
            [["reference", "candidate"], ["candidate", "reference"]],
        )

    def test_source_receipt_is_not_replaced_by_queue_admission(self):
        root, meta, env = self.source()
        first = next(
            json.loads(raw)
            for raw in (root / "journal.jsonl").read_bytes().splitlines()
            if json.loads(raw).get("feature_packet")
        )
        for variant in paired.VARIANTS:
            engine = paired.QueuedEngine(meta, env, variant)
            r = first["received_ns"]
            delay = 30000000
            engine.now = iter([r + delay, r + delay + 1, r + delay + 2]).__next__
            row = engine.wire(
                base64.b64decode(first["payload_base64"]), received_ns=r, connection_id="c1"
            )
            self.assertEqual(row["feature_packet"]["received_ns"], r)
            start = r + delay + 3
            engine.now = iter([start, start + 1]).__next__
            decision = engine.decision(0, start)
            self.assertEqual(decision["status"], "STALE_FEATURE")
            self.assertIsNone(decision["values"])

    def test_queued_source_may_predate_prior_decision_but_processing_cannot(self):
        root, meta, env = self.source()
        engine = paired.QueuedEngine(meta, env, "reference")
        wire = next(
            json.loads(x)
            for x in (root / "journal.jsonl").read_bytes().splitlines()
            if json.loads(x).get("feature_packet")
        )
        receive = wire["received_ns"]
        start = receive + 100
        engine.now = iter([start, start + 1]).__next__
        engine.decision(0, start)
        engine.now = iter([start + 2, start + 3, start + 4]).__next__
        r = engine.wire(
            base64.b64decode(wire["payload_base64"]), received_ns=receive, connection_id="c1"
        )
        self.assertEqual(r["receipt"]["status"], "APPLIED")
        engine.now = iter([start - 1, start, start + 1]).__next__
        with self.assertRaises(ValueError):
            engine.wire(b"{}", received_ns=receive + 1, connection_id="c1")

    def test_worker_journal_rejects_existing_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "trace"
            journal = paired.Journal(p)
            journal.write({"ok": True})
            journal.close()
            with self.assertRaises(FileExistsError):
                paired.Journal(p)


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def source(self):
        from research.marketdata import paired_delivery_report as report

        out = self.root / "source"
        import shutil

        shutil.copytree(report.PUBLICATION / "source", out)
        return out

    def rows(self, path):
        return [json.loads(x) for x in path.read_bytes().splitlines()]

    def save(self, path, rows):
        path.write_bytes(b"".join(native.encoded(r) + b"\n" for r in rows))

    def test_observed_full_pairing_and_limits(self):
        from research.marketdata import paired_delivery_report as report

        r = report.verify(report.PUBLICATION)
        self.assertEqual(r["declared_paired_opportunities"], 400)
        self.assertEqual(
            r["status_counts"]["reference"],
            dict(MISSED_SLOT=4, NO_VALID_FEATURE=42, STALE_FEATURE=354),
        )
        self.assertEqual(
            r["status_counts"]["candidate"],
            dict(MISSED_SLOT=3, NO_VALID_FEATURE=42, READY=2, STALE_FEATURE=353),
        )
        self.assertEqual(
            r["paired_ready_counts"],
            dict(both_ready=0, reference_only=0, candidate_only=2, neither_ready=398),
        )
        self.assertEqual(r["matched_computed_frames"], 182)
        self.assertEqual(r["exact_feature_matches"], 182)
        self.assertEqual(r["candidate_minus_reference_ready"], 2)
        for leg in r["legs"]:
            self.assertEqual(leg["outcome"], "COMPLETED")
            self.assertTrue(leg["feature_parity_passed"])
            self.assertEqual(leg["common_source_frames"], 92)
            self.assertEqual(leg["clock_diagnostics"], dict(samples=2, ntp_available_samples=0))
        for key in [
            "clocks_qualified",
            "independent_holdout",
            "statistical_inference_performed",
            "deployment_authorized",
            "optimized_path_selected_for_production",
        ]:
            self.assertIs(r[key], False)
        self.assertEqual(r["account_actions"], 0)
        self.assertEqual(r["economic_outcomes_computed"], 0)

    def test_deleted_slot_cannot_leave_the_pairing(self):
        root = self.source()
        path = root / "leg-00/candidate.jsonl"
        rows = self.rows(path)
        rows.pop(next(i for i, r in enumerate(rows) if r["kind"] == "decision"))
        self.save(path, rows)
        with self.assertRaises(ValueError):
            paired.inspect(root)

    def test_fabricated_ready_status_is_recomputed(self):
        root = self.source()
        path = root / "leg-00/reference.jsonl"
        rows = self.rows(path)
        r = next(r for r in rows if r["kind"] == "decision")
        r["status"] = "READY"
        self.save(path, rows)
        with self.assertRaises(ValueError):
            paired.inspect(root)

    def test_feature_value_mutation_is_recomputed_from_common_payload(self):
        root = self.source()
        path = root / "leg-00/candidate.jsonl"
        rows = self.rows(path)
        r = next(r for r in rows if r["kind"] == "processed" and r["event"]["feature_packet"])
        r["event"]["feature_packet"]["values"]["imbalance"]["10"] = ["0", "1"]
        self.save(path, rows)
        with self.assertRaises(ValueError):
            paired.inspect(root)

    def test_future_dispatch_cannot_be_available_to_worker(self):
        root = self.source()
        path = root / "leg-00/dispatch.jsonl"
        rows = self.rows(path)
        worker = self.rows(root / "leg-00/reference.jsonl")
        event = next(r for r in worker if r["kind"] == "processed")
        rows[0]["dispatch_started_ns"]["reference"] = event["event"]["processing_started_ns"] + 1
        self.save(path, rows)
        with self.assertRaises(ValueError):
            paired.inspect(root)

    def test_different_payload_or_omitted_frame_cannot_be_paired(self):
        root = self.source()
        path = root / "leg-00/raw.jsonl"
        rows = self.rows(path)
        rows.pop(1)
        self.save(path, rows)
        with self.assertRaises(ValueError):
            paired.inspect(root)

    def test_changed_timing_limit_is_not_retuned(self):
        root = self.source()
        path = root / "plan.json"
        plan = json.loads(path.read_bytes())
        plan["observer_limits"]["maximum_feature_age_ns"] = 40000000
        path.write_bytes(native.encoded(plan))
        with self.assertRaises(ValueError):
            paired.inspect(root)

    def test_different_worker_clock_is_not_assumed_aligned(self):
        root = self.source()
        path = root / "leg-00/candidate-status.json"
        state = json.loads(path.read_bytes())
        state["clock_implementation"] = "unrelated clock"
        path.write_bytes(native.encoded(state))
        with self.assertRaises(ValueError):
            paired.inspect(root)

    def test_unequal_calendar_anchor_is_not_aligned_by_position(self):
        root = self.source()
        path = root / "leg-00/candidate-status.json"
        state = json.loads(path.read_bytes())
        state["anchor_ns"] += 1
        path.write_bytes(native.encoded(state))
        with self.assertRaises(ValueError):
            paired.inspect(root)

    def test_failed_worker_keeps_every_unobserved_slot(self):
        import queue
        import time

        root = self.root / "failed"
        root.mkdir()
        source = original.PUBLICATION / "source/probe"
        meta = json.loads((source / "metadata-response.json").read_bytes())
        env = dict(clock_id="failure-clock", available_ns=time.monotonic_ns())
        inbox, ready = queue.Queue(), queue.Queue()
        anchor = time.monotonic_ns() + 100000000
        inbox.put(("start", anchor))
        inbox.put(("end", False))
        paired.worker(root, "reference", meta, env, inbox, ready)
        rows = self.rows(root / "reference.jsonl")
        self.assertEqual(len(rows), 200)
        self.assertTrue(
            all(r["status"] == "NOT_OBSERVED" and r["action"] == "NO_ORDER" for r in rows)
        )
        state = json.loads((root / "reference-status.json").read_bytes())
        self.assertEqual(state["outcome"], "RETAINED_FAILURE")

    def test_preflight_failure_does_not_disappear_from_declared_budget(self):
        root = self.root / "failure"
        root.mkdir()
        (root / "plan.json").write_bytes(paired.shadow.source.encoded(paired.PLAN))
        (root / "methods.json").write_bytes(paired.shadow.source.encoded(paired.methods()))
        for leg in ["leg-00", "leg-01"]:
            path = root / leg
            path.mkdir()
            (path / "preflight.json").write_bytes(
                native.encoded(dict(status="FAILED", error_class="HTTPError"))
            )
        r = paired.inspect(root)
        self.assertEqual(r["declared_paired_opportunities"], 400)
        self.assertEqual(r["paired_ready_counts"]["neither_ready"], 400)
        self.assertEqual(r["status_counts"]["reference"], dict(NOT_OBSERVED=400))

    def test_missing_journal_and_symlink_block(self):
        root = self.source()
        (root / "leg-00/reference.jsonl").unlink()
        with self.assertRaises((ValueError, OSError)):
            paired.inspect(root)
        (root / "leg-00/reference.jsonl").symlink_to(root / "leg-00/candidate.jsonl")
        with self.assertRaises(ValueError):
            paired.inspect(root)

    def test_tampered_qualification_claim_blocks_publication(self):
        from research.marketdata import paired_delivery_report as report
        import shutil

        root = self.root / "report"
        shutil.copytree(report.PUBLICATION, root)
        path = root / "result.json"
        r = json.loads(path.read_bytes())
        r["deployment_authorized"] = True
        path.write_bytes(native.encoded(r))
        with self.assertRaises(ValueError):
            report.verify(root)

    def test_cli_sanitizes_private_paths(self):
        from research.marketdata import paired_delivery_report as report
        from contextlib import redirect_stdout
        import io

        text = io.StringIO()
        with redirect_stdout(text):
            code = report.main(["verify", "--out", str(self.root / "private-token")])
        self.assertEqual(code, 2)
        self.assertNotIn("private-token", text.getvalue())

    def test_queue_overflow_retains_raw_frame_before_dispatch_failure(self):
        import queue
        from unittest.mock import MagicMock, patch

        root = self.root / "overflow"
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = 200
        response.read.return_value = (
            original.PUBLICATION / "source/probe/metadata-response.json"
        ).read_bytes()
        qref, qcand, ready = MagicMock(), MagicMock(), MagicMock()
        impl = paired.time.get_clock_info("monotonic").implementation
        ready.get.side_effect = [
            dict(variant=v, clock_implementation=impl) for v in paired.VARIANTS
        ]

        def put(event, **kwargs):
            if event[0] == "wire":
                raise queue.Full()

        qref.put.side_effect = put
        workers = [MagicMock(), MagicMock()]
        for process in workers:
            process.is_alive.side_effect = [True, False]
        context = MagicMock()
        context.Queue.side_effect = [qref, qcand, ready]
        context.Process.side_effect = workers
        ws = MagicMock()
        ws.recv.return_value = b"{}"
        with (
            patch.object(paired, "urlopen", return_value=response),
            patch.object(paired.mp, "get_context", return_value=context),
            patch.object(paired, "ClockTelemetry"),
            patch("websocket.create_connection", return_value=ws),
        ):
            paired.capture_leg(root, list(paired.VARIANTS))
        rows = self.rows(root / "raw.jsonl")
        self.assertEqual(len(rows), 1)
        self.assertEqual(base64.b64decode(rows[0]["payload_base64"]), b"{}")
        dispatch = self.rows(root / "dispatch.jsonl")
        self.assertEqual(dispatch[0]["accepted"], [])
        state = json.loads((root / "status.json").read_bytes())
        self.assertEqual(state["outcome"], "RETAINED_FAILURE")
        self.assertEqual(state["failure_class"], "Full")
        ws.send.assert_called_once_with(
            json.dumps(baseline.source.PROFILE["feeds"][0]["subscribe"][0])
        )


if __name__ == "__main__":
    unittest.main()

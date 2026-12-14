"""Interrupted journals preserve uncertainty without producer or clock repair."""

from contextlib import redirect_stdout
from http.server import ThreadingHTTPServer
import io
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener

from research.bot import core, compute_recovery as recovery, compute_timing as timing, server


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def prefix(self, intents=1, acks=0):
        out = self.root / "journal"
        out.mkdir()
        for name in ("protocol.json", "intents.jsonl", "receipts.jsonl"):
            raw = (timing.PUBLICATION / name).read_bytes()
            if name.endswith("jsonl"):
                raw = b"".join(
                    raw.splitlines(keepends=True)[: intents if name == "intents.jsonl" else acks]
                )
            (out / name).write_bytes(raw)
        return out

    def test_empty_started_attempt_does_not_claim_computation_never_happened(self):
        r = recovery.audit_prefix(self.prefix(0, 0))
        self.assertEqual(r["status"], "EMPTY_STARTED_ATTEMPT")
        self.assertEqual(r["opportunities_without_complete_intent"], 390)
        self.assertFalse(r["automatic_resume_authorized"])

    def test_committed_bytes_do_not_invent_missing_acknowledgement(self):
        out = self.prefix()
        before = recovery.inventory(recovery.snapshot(out))
        r = recovery.audit_prefix(out)
        self.assertEqual(r["status"], "UNACKNOWLEDGED_INTENT")
        self.assertEqual(r["unacknowledged_intents"], 1)
        self.assertIsNone(r["last_recorded_ack_sequence"])
        self.assertFalse(r["new_acknowledgements_created"])
        self.assertEqual(before, recovery.inventory(recovery.snapshot(out)))

    def test_acknowledged_prefix_remains_incomplete(self):
        r = recovery.audit_prefix(self.prefix(2, 2))
        self.assertEqual(r["status"], "ACKNOWLEDGED_PREFIX_ONLY")
        self.assertEqual(r["last_recorded_ack_sequence"], 1)
        self.assertFalse(r["normal_receipt_verified"])

    def test_full_logs_without_final_receipt_remain_unsealed(self):
        r = recovery.audit_prefix(self.prefix(390, 390))
        self.assertEqual(r["status"], "COMPLETE_LOGS_UNSEALED")
        self.assertIn("observations.json", r["missing_profile_files"])
        self.assertFalse(r["missing_timestamps_backfilled"])

    def test_clean_profile_uses_original_full_verifier(self):
        self.assertEqual(recovery.audit_prefix(timing.PUBLICATION)["status"], "NORMAL_COMPLETE")

    def test_torn_intent_is_fingerprinted_without_truncation(self):
        out = self.prefix()
        path = out / "intents.jsonl"
        raw = path.read_bytes()[:101]
        path.write_bytes(raw)
        r = recovery.audit_prefix(out)
        self.assertEqual(r["status"], "TORN_LOG_TAIL")
        self.assertEqual(r["intent_tail"], dict(bytes=101, sha256=timing.models.trial.digest(raw)))
        self.assertEqual(path.read_bytes(), raw)

    def test_torn_ack_does_not_confirm_intent(self):
        out = self.prefix(1, 1)
        path = out / "receipts.jsonl"
        path.write_bytes(path.read_bytes()[:-9])
        r = recovery.audit_prefix(out)
        self.assertEqual(r["status"], "TORN_LOG_TAIL")
        self.assertEqual(r["unacknowledged_intents"], 1)

    def test_corrupt_complete_record_cannot_be_skipped_as_a_tail(self):
        out = self.prefix()
        (out / "intents.jsonl").write_bytes(b'{"corrupt":true}\n')
        with self.assertRaises(ValueError):
            recovery.audit_prefix(out)

    def test_noncanonical_complete_record_blocks(self):
        out = self.prefix()
        path = out / "intents.jsonl"
        path.write_bytes(b" " + path.read_bytes())
        with self.assertRaises(ValueError):
            recovery.audit_prefix(out)

    def test_source_feature_prediction_chain_and_clock_corruption_block(self):
        out = self.prefix()
        path = out / "intents.jsonl"
        original = core.strict_json(path.read_bytes())
        for key, value in (
            ("sequence", True),
            ("source_case", "other"),
            ("feature_sha256", "0" * 64),
            ("prediction_sha256", "0" * 64),
            ("previous_intent_sha256", "1" * 64),
            ("feature_started_replay_ns", -1),
            ("prediction_performed", 1),
        ):
            with self.subTest(key=key):
                obj = dict(original, **{key: value})
                path.write_bytes(timing.line(obj))
                with self.assertRaises(ValueError):
                    recovery.audit_prefix(out)

    def test_orphan_duplicate_and_wrong_hash_acknowledgements_block(self):
        out = self.prefix(1, 1)
        path = out / "receipts.jsonl"
        original = path.read_bytes()
        row = core.strict_json(original)
        for raw in (
            original + original,
            timing.line(dict(row, sequence=1)),
            timing.line(dict(row, intent_sha256="0" * 64)),
            timing.line(dict(row, commit_ack_replay_ns=0)),
        ):
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                recovery.audit_prefix(out)

    def test_invalid_protocol_cannot_authorize_host_by_numeric_boolean(self):
        out = self.prefix()
        path = out / "protocol.json"
        obj = core.strict_json(path.read_bytes())
        obj["host_qualification_authorized"] = 0
        path.write_bytes(core.encoded(obj))
        with self.assertRaises(ValueError):
            recovery.audit_prefix(out)

    def test_invalid_final_seal_stays_blocked(self):
        out = self.prefix(390, 390)
        (out / "checksums.json").write_bytes(core.encoded({}))
        self.assertEqual(recovery.audit_prefix(out)["status"], "INVALID_FINAL_RECEIPT")

    def test_audit_never_calls_producer_or_samples_a_new_clock(self):
        with (
            patch.object(timing, "record", side_effect=AssertionError("producer")),
            patch.object(timing.Clock, "tick", side_effect=AssertionError("new clock")),
        ):
            self.assertEqual(
                recovery.audit_prefix(self.prefix())["status"], "UNACKNOWLEDGED_INTENT"
            )

    def test_symlinks_and_unknown_journal_files_block(self):
        out = self.prefix()
        link = out / "result.json"
        link.symlink_to(timing.PUBLICATION / "result.json")
        with self.assertRaises(ValueError):
            recovery.audit_prefix(out)
        link.unlink()
        (out / "unknown").write_text("unexpected")
        with self.assertRaises(ValueError):
            recovery.audit_prefix(out)

    def test_cli_refuses_output_inside_journal_and_sanitizes_errors(self):
        out = self.prefix()
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(
                recovery.main(["audit", "--journal", str(out), "--out", str(out / "result.json")]),
                2,
            )
        self.assertFalse((out / "result.json").exists())
        self.assertNotIn(str(out), log.getvalue())

    def test_cli_audit_writes_only_external_report(self):
        out = self.prefix()
        before = recovery.inventory(recovery.snapshot(out))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(
                recovery.main(
                    ["audit", "--journal", str(out), "--out", str(self.root / "audit.json")]
                ),
                0,
            )
        self.assertEqual(before, recovery.inventory(recovery.snapshot(out)))

    def test_actual_process_death_fresh_reader_and_portable_receipt(self):
        out = self.root / "actual"
        r = recovery.rehearse(out)
        self.assertEqual({k: v["audit"]["status"] for k, v in r["cases"].items()}, recovery.CASES)
        self.assertEqual(r["faulted_writer_processes"], 4)
        self.assertFalse(r["power_loss_recovery_validated"])
        moved = self.root / "relocated"
        shutil.move(out, moved)
        self.assertEqual(recovery.verify(moved), r)
        control = moved / "cases/after_intent_fsync/control.json"
        obj = core.strict_json(control.read_bytes())
        obj["writer_returncode"] = 0
        control.write_bytes(core.encoded(obj))
        (moved / "checksums.json").write_bytes(
            core.encoded(
                {
                    str(p.relative_to(moved)): core.sha(p)
                    for p in moved.rglob("*")
                    if p.is_file() and p != moved / "checksums.json"
                }
            )
        )
        with self.assertRaises(ValueError):
            recovery.verify(moved)

    def test_observed_publication_and_reports_verify(self):
        r = recovery.verify(recovery.PUBLICATION)
        self.assertEqual(r["fixed_cases"], 5)
        self.assertEqual(r["new_market_observations"], 0)
        self.assertFalse(r["deployment_authorized"])

    def test_workbench_never_starts_rehearsal_and_blocks_invalid_receipt(self):
        store = self.root / "store"
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
        Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        url = f"http://127.0.0.1:{http.server_port}/compute-recovery.html"
        opener = build_opener(ProxyHandler({}))
        with (
            patch.object(recovery, "rehearse", side_effect=AssertionError("read only")),
            patch.object(
                recovery, "terminate_writer", side_effect=AssertionError("no process termination")
            ),
        ):
            with opener.open(url) as response:
                self.assertEqual(response.status, 200)
                self.assertIn(b"UNACKNOWLEDGED_INTENT", response.read())
        with patch.object(recovery, "verify", side_effect=ValueError("private location")):
            with self.assertRaises(HTTPError) as cm:
                opener.open(url)
            self.assertEqual(cm.exception.code, 409)
            self.assertNotIn(b"private location", cm.exception.read())
        self.assertEqual(list(store.iterdir()), [])


if __name__ == "__main__":
    unittest.main()

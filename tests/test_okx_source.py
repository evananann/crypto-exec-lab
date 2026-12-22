"""Original-spool intake, observed probe replay and bounded-capture safeguards."""

from contextlib import redirect_stdout
import base64
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from research.marketdata import l2, okx_books, okx_source as source


class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = source.verify(source.PUBLICATION)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def copied_source(self, label="legacy-port8443"):
        target = self.root / label
        shutil.copytree(source.PUBLICATION / "sources" / label, target)
        return target

    def change_rows(self, root, mutate):
        segment = next((root / "spool").glob("*.jsonl.gz"))
        with gzip.open(segment, "rb") as f:
            rows = [json.loads(line) for line in f]
        mutate(rows)
        body = b"".join(source.encoded(r).replace(b"\n", b" ") + b"\n" for r in rows)
        segment.write_bytes(gzip.compress(body, mtime=0))
        path = next((root / "spool").glob("*.manifest.json"))
        manifest = json.loads(path.read_bytes())
        manifest.update(sha256=sha256(segment.read_bytes()).hexdigest(), records=len(rows))
        path.write_bytes(source.encoded(manifest))

    def change_wire(self, root, predicate, mutate):
        def change(rows):
            for row in rows:
                if row["kind"] != "wire":
                    continue
                value = json.loads(base64.b64decode(row["payload"]))
                if predicate(value):
                    mutate(value)
                    row["payload"] = base64.b64encode(source.encoded(value)).decode()
                    return
            raise AssertionError("fixture message not found")

        self.change_rows(root, change)

    def test_observed_originals_reproduce_all_counts_and_no_qualification(self):
        r = self.report
        self.assertEqual(r["raw_records"], 230)
        self.assertEqual(r["native_book_frames"], 223)
        self.assertEqual((r["ntp_available_samples"], r["clock_samples"]), (0, 6))
        self.assertEqual(r["evidence_kind"], "observed_engineering_probes")
        self.assertEqual(r["finding"], "OBSERVED_PROTOCOL_MATCH_WITH_CLOCK_QUALIFICATION_WITHHELD")
        for label, rows, books, notices in [
            ("legacy-port8443", 94, 91, 1),
            ("current-port443", 93, 91, 0),
            ("finite-cli-port443", 43, 41, 0),
        ]:
            s = r["sources"][label]
            self.assertEqual((s["raw_records"], s["native_book_frames"]), (rows, books))
            self.assertEqual(s["port_retirement_notices"], notices)
            self.assertEqual(s["native_replay"]["counts"]["APPLIED"], books)
            self.assertEqual(s["native_replay"]["counts"]["REJECTED"], 0)
            self.assertEqual(
                s["raw_records"],
                s["connection_events"] + s["control_frames"] + s["native_book_frames"],
            )
            self.assertIn("SOURCE_UNQUALIFIED", s["status"])
            self.assertFalse(s["clocks_qualified"])
            self.assertFalse(s["source_authenticity_independently_verified"])
        for k in [
            "clocks_qualified",
            "unattended_host_qualified",
            "independent_holdout",
            "deployment_authorized",
        ]:
            self.assertIs(r[k], False)
        self.assertEqual(r["registered_study_sessions_added"], 0)
        self.assertEqual(r["economic_outcomes_computed"], 0)

    def test_relocation_preserves_source_and_report_bytes_without_network(self):
        out = self.root / "publication"
        shutil.copytree(source.PUBLICATION, out)
        with patch.object(source, "urlopen") as network:
            self.assertEqual(source.verify(out), self.report)
        network.assert_not_called()
        self.assertNotIn(str(self.root), json.dumps(self.report))

    def test_generically_supplied_spool_is_not_automatically_labeled_observed(self):
        r = source.inspect(self.copied_source())
        self.assertEqual(r["status"], "PROTOCOL_MATCH_SOURCE_UNQUALIFIED")
        self.assertFalse(r["source_authenticity_independently_verified"])

    def test_endpoint_443_profile_and_legacy_notice_are_both_retained(self):
        self.assertEqual(source.PROFILE["feeds"][0]["url"], "wss://ws.okx.com:443/ws/v5/public")
        controls = self.report["sources"]["legacy-port8443"]["controls"]
        notice = next(r for r in controls if r["classification"] == "PORT_8443_RETIREMENT_NOTICE")
        self.assertEqual(notice["payload"]["code"], "64010")
        self.assertIn("443", notice["payload"]["msg"])
        self.assertEqual(len(self.report["sources"]["current-port443"]["controls"]), 1)

    def test_reindexed_native_mismatch_is_retained_in_generic_intake(self):
        root = self.copied_source()
        self.change_wire(
            root,
            lambda p: p.get("action") == "snapshot",
            lambda p: p["data"][0].update(checksum=123),
        )
        r = source.inspect(root)
        self.assertEqual(r["status"], "NATIVE_PROTOCOL_REJECTIONS_RETAINED")
        self.assertEqual(r["native_replay"]["counts"]["REJECTED"], 91)
        self.assertFalse(r["deployment_authorized"])
        self.assertEqual(r["native_book_frames"], 91)

    def test_future_metadata_cannot_repair_earlier_source(self):
        root = self.copied_source()
        p = root / "metadata-envelope.json"
        v = json.loads(p.read_bytes())
        v["available_monotonic_ns"] += 60000000000
        p.write_bytes(source.encoded(v))
        r = source.inspect(root)
        self.assertEqual(r["native_replay"]["counts"]["REJECTED"], 91)
        self.assertTrue(
            all(
                row["reason"] == "METADATA_NOT_YET_AVAILABLE"
                for row in r["native_replay"]["records"]
            )
        )

    def test_capture_faults_and_interrupted_files_block_before_native_replay(self):
        root = self.copied_source()
        path = next((root / "spool").glob("*.status.json"))
        v = json.loads(path.read_bytes())
        v["faults"] = ["queue_overflow; capture incomplete"]
        path.write_bytes(source.encoded(v))
        with patch.object(source.native, "replay") as replay, self.assertRaises(ValueError):
            source.inspect(root)
        replay.assert_not_called()
        path.write_bytes(source.encoded({**v, "faults": []}))
        (root / "spool" / "unfinished.partial").write_bytes(b"partial")
        with self.assertRaises(ValueError):
            source.inspect(root)

    def test_unsupported_control_does_not_become_silent_data_coverage(self):
        root = self.copied_source()
        self.change_wire(
            root,
            lambda p: p.get("event") == "notice",
            lambda p: p.update(event="error", code="60012"),
        )
        with self.assertRaises(ValueError):
            source.inspect(root)

    def test_data_without_subscription_acknowledgment_is_blocked(self):
        root = self.copied_source()

        def remove(rows):
            rows[:] = [
                r
                for r in rows
                if r["kind"] != "wire"
                or json.loads(base64.b64decode(r["payload"])).get("event") != "subscribe"
            ]

        self.change_rows(root, remove)
        with self.assertRaises(ValueError):
            source.inspect(root)

    def test_altered_transport_session_and_timestamp_envelopes_are_rejected(self):
        for name, value in [
            ("connection_id", "different-connection"),
            ("capture_session_id", "0" * 32),
            ("writer_start_monotonic_ns", 0),
        ]:
            root = self.root / name
            shutil.copytree(source.PUBLICATION / "sources/legacy-port8443", root)
            self.change_rows(root, lambda rows: rows[3].update({name: value}))
            with self.subTest(name=name), self.assertRaises(ValueError):
                source.inspect(root)

    def test_missing_clock_diagnostics_cannot_disappear_from_denominator(self):
        root = self.copied_source()
        clock = next((root / "spool").glob("*.clock.jsonl"))
        clock.unlink()
        with self.assertRaises(ValueError):
            source.inspect(root)

    def test_available_ntp_estimate_is_not_host_qualification(self):
        root = self.copied_source()
        clock = next((root / "spool").glob("*.clock.jsonl"))
        rows = [json.loads(line) for line in clock.read_bytes().splitlines()]
        rows[0]["ntp"] = {"available": True, "daemon_reports_synchronised": True}
        clock.write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in rows))
        r = source.inspect(root)
        self.assertEqual(r["clock_diagnostics"]["ntp_available_samples"], 1)
        self.assertIs(r["clocks_qualified"], False)
        self.assertIs(r["unattended_host_qualified"], False)

    def test_profile_and_metadata_identity_mismatches_fail_closed(self):
        root = self.copied_source()
        p = root / "config.json"
        v = json.loads(p.read_bytes())
        v["feeds"][0]["url"] = "wss://unreviewed.example/ws"
        p.write_bytes(source.encoded(v))
        with self.assertRaises(ValueError):
            source.inspect(root)
        root = self.copied_source("current-port443")
        p = root / "metadata-response.json"
        v = json.loads(p.read_bytes())
        v["data"][0]["ctValCcy"] = "USD"
        p.write_bytes(source.encoded(v))
        with self.assertRaises(ValueError):
            source.inspect(root)

    def test_missing_input_extra_files_and_symlinks_are_rejected(self):
        root = self.copied_source()
        (root / "extra").write_text("untracked")
        with self.assertRaises(ValueError):
            source.inspect(root)
        (root / "extra").unlink()
        p = root / "metadata-response.json"
        p.unlink()
        p.symlink_to(self.root / "private-missing")
        with self.assertRaises(ValueError):
            source.inspect(root)

    def test_decompression_budget_precedes_unbounded_integrity_work(self):
        root = self.root / "bomb"
        (root / "spool").mkdir(parents=True)
        (root / "spool/a.jsonl.gz").write_bytes(gzip.compress(b"x" * 10000))
        with patch.object(source, "MAX_BYTES", 1024), self.assertRaises(ValueError):
            source.bounded_inflation(root)
        (root / "spool/a.jsonl.gz").write_bytes(b"not-gzip")
        with self.assertRaises(ValueError):
            source.bounded_inflation(root)

    def test_source_mutation_during_replay_is_rejected(self):
        root = self.copied_source()
        before = source.fingerprint(root)
        with (
            patch.object(
                source, "fingerprint", side_effect=[before, {**before, "changed": "0" * 64}]
            ),
            self.assertRaises(ValueError),
        ):
            source.inspect(root)

    def test_published_source_bindings_cannot_be_replaced_by_reindexing(self):
        out = self.root / "publication"
        shutil.copytree(source.PUBLICATION, out)
        p = out / "sources/current-port443/metadata-envelope.json"
        v = json.loads(p.read_bytes())
        v["clock_id"] = "changed-clock"
        p.write_bytes(source.encoded(v))
        hashes = {
            str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
            for p in out.rglob("*")
            if p.is_file() and p.name != "checksums.json"
        }
        (out / "checksums.json").write_bytes(source.encoded(hashes))
        with self.assertRaises(ValueError):
            source.verify(out)
        with (
            patch.object(source, "SOURCE_BINDINGS_SHA256", "0" * 64),
            self.assertRaises(ValueError),
        ):
            source.publication(source.PUBLICATION)

    def test_changed_report_cannot_be_made_valid_by_its_new_checksum(self):
        out = self.root / "publication"
        shutil.copytree(source.PUBLICATION, out)
        p = out / "result.json"
        v = json.loads(p.read_bytes())
        v["clocks_qualified"] = True
        p.write_bytes(source.encoded(v))
        hashes = json.loads((out / "checksums.json").read_bytes())
        hashes["result.json"] = sha256(p.read_bytes()).hexdigest()
        (out / "checksums.json").write_bytes(source.encoded(hashes))
        with self.assertRaises(ValueError):
            source.verify(out)

    def test_write_recomputes_all_original_source_and_never_overwrites(self):
        out = self.root / "publication"
        (out / "sources").mkdir(parents=True)
        for label in source.SOURCE_LABELS:
            shutil.copytree(source.PUBLICATION / "sources" / label, out / "sources" / label)
        source.write(out)
        self.assertEqual(source.verify(out), self.report)
        with self.assertRaises(ValueError):
            source.write(out)

    def test_cli_verification_is_offline_and_does_not_print_private_paths(self):
        log = io.StringIO()
        with redirect_stdout(log), patch.object(source, "urlopen") as network:
            self.assertEqual(source.main(["verify", "--out", str(source.PUBLICATION)]), 0)
        network.assert_not_called()
        self.assertIn("VERIFIED_OKX_ORIGINAL_SPOOL", log.getvalue())
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(
                source.main(["inspect", "--source", str(self.root / "private-missing")]), 2
            )
        self.assertNotIn(str(self.root), log.getvalue())

    def test_publication_requires_exact_expected_tree(self):
        out = self.root / "publication"
        shutil.copytree(source.PUBLICATION, out)
        (out / "extra.txt").write_text("extra")
        with self.assertRaises(ValueError):
            source.verify(out)


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "capture"
        self.metadata = l2.decode(okx_books.DEMO.read_bytes())["metadata_response"]

    def test_capture_reuses_collector_on_443_and_cancels_own_deadline(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = source.encoded(self.metadata)
        timer = MagicMock()
        with (
            patch.object(source, "urlopen", return_value=response) as fetch,
            patch.object(source.threading, "Timer", return_value=timer),
            patch.object(source.capture, "run") as run,
        ):
            source.capture_probe(self.root, 5)
        timer.start.assert_called_once()
        timer.cancel.assert_called_once()
        run.assert_called_once_with(source.PROFILE, self.root / "spool", queue_size=128)
        request = fetch.call_args.args[0]
        self.assertEqual(request.full_url, source.OKX_INSTRUMENT_URL)
        self.assertFalse(
            any(k.lower() in ["authorization", "ok-access-key"] for k, v in request.header_items())
        )
        response.__enter__.return_value.read.assert_called_once_with(1000001)
        envelope = json.loads((self.root / "metadata-envelope.json").read_bytes())
        self.assertLessEqual(
            envelope["request_started_monotonic_ns"], envelope["response_received_monotonic_ns"]
        )
        self.assertLessEqual(
            envelope["response_received_monotonic_ns"], envelope["available_monotonic_ns"]
        )
        self.assertIs(envelope["clock_qualified"], False)

    def test_runtime_capture_failure_is_retained_without_retry_or_leaked_error(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = source.encoded(self.metadata)
        timer = MagicMock()
        log = io.StringIO()
        with (
            patch.object(source, "urlopen", return_value=response),
            patch.object(source.threading, "Timer", return_value=timer),
            patch.object(
                source.capture, "run", side_effect=RuntimeError("private-secret-path")
            ) as run,
            redirect_stdout(log),
        ):
            self.assertEqual(
                source.main(["capture", "--source", str(self.root), "--seconds", "5"]), 2
            )
        self.assertEqual(run.call_count, 1)
        timer.cancel.assert_called_once()
        self.assertTrue((self.root / "metadata-response.json").exists())
        self.assertNotIn("private-secret", log.getvalue())

    def test_bad_bounds_and_existing_source_do_not_start_network(self):
        for seconds in [0, -1, 21, float("nan"), float("inf"), True]:
            with patch.object(source, "urlopen") as fetch, self.assertRaises(ValueError):
                source.capture_probe(self.root, seconds)
            fetch.assert_not_called()
        self.root.mkdir()
        with patch.object(source, "urlopen") as fetch, self.assertRaises(ValueError):
            source.capture_probe(self.root, 5)
        fetch.assert_not_called()

    def test_invalid_metadata_body_is_preserved_and_capture_never_starts(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"code":"1","data":[]}'
        with (
            patch.object(source, "urlopen", return_value=response),
            patch.object(source.capture, "run") as run,
            self.assertRaises(ValueError),
        ):
            source.capture_probe(self.root, 5)
        self.assertEqual(
            (self.root / "metadata-response.json").read_bytes(), b'{"code":"1","data":[]}'
        )
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()

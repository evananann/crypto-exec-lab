"""Exact-state diagnostics must retain unmatched, ambiguous and failed requests."""

from contextlib import redirect_stdout
from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from research.marketdata import okx_reference as ref, okx_source as source


class ReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = ref.verify(ref.PUBLICATION)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def copy_source(self):
        out = self.root / "input"
        shutil.copytree(ref.PUBLICATION / "source", out)
        return out

    def mutate_body(self, root, slot, change):
        requests = json.loads((root / "reference-requests.json").read_bytes())
        row = requests[slot]
        path = root / row["body_file"]
        value = json.loads(path.read_bytes())
        change(value)
        path.write_bytes(source.encoded(value))
        row["body_sha256"] = sha256(path.read_bytes()).hexdigest()
        (root / "reference-requests.json").write_bytes(source.encoded(requests))

    def test_observed_six_matches_four_unknown_requests_all_depths_retained(self):
        r = self.report
        self.assertEqual(r["candidate_native_frames"], 89)
        self.assertEqual(r["scheduled_reference_requests"], 10)
        self.assertEqual(r["http_ok"], 10)
        self.assertEqual(r["all_depths_equal_requests"], 6)
        self.assertEqual(r["distinct_compared_states"], 6)
        self.assertEqual(r["unmatched_requests"], 4)
        self.assertEqual(r["mismatched_requests"], 0)
        self.assertEqual(r["clock_diagnostics"], dict(samples=2, ntp_available_samples=0))
        for depth in ["1", "5", "10", "400"]:
            self.assertEqual(
                r["depth_summary"][depth], dict(assessed=6, equal=6, different=0, unavailable=4)
            )
        self.assertEqual([r["slot"] for r in r["requests"]], list(range(10)))
        self.assertEqual(r["finding"], "PARTIAL_REFERENCE_AGREEMENT_UNQUALIFIED")
        for key in [
            "source_authenticity_independently_verified",
            "clocks_qualified",
            "unattended_host_qualified",
            "feature_delivery_observed",
            "independent_holdout",
            "statistical_inference_performed",
            "deployment_authorized",
        ]:
            self.assertIs(r[key], False)
        self.assertEqual(r["registered_study_sessions_added"], 0)
        self.assertEqual(r["economic_outcomes_computed"], 0)

    def test_independent_oracle_uses_exact_contract_conversion(self):
        value = dict(
            code="0",
            msg="",
            data=[
                dict(
                    bids=[["100.0", "0.03", "0", "1"]],
                    asks=[["100.1", "0.06", "0", "1"]],
                    seqId=42,
                    ts="1700000000000",
                )
            ],
        )
        r = ref.snapshot(source.encoded(value), F(1, 100))
        self.assertEqual(r["bids"], ((F(100), F(3, 10000)),))
        self.assertEqual(r["asks"], ((F(1001, 10), F(6, 10000)),))

    def test_unmatched_sequence_never_uses_nearby_prices_or_timestamp(self):
        state = dict(
            epoch=0,
            bids=((F(100), F(1)),),
            asks=((F(101), F(1)),),
            source_event_ids=["ws1"],
            publisher_ts_ms="100",
        )
        reference = dict(sequence=43, bids=state["bids"], asks=state["asks"], publisher_ts_ms="100")
        r = ref.paired_state(reference, {42: [state]})
        self.assertEqual(r, dict(status="UNMATCHED_SEQUENCE", depths={}))

    def test_reused_id_across_epochs_is_ambiguous_even_when_prices_agree(self):
        state = dict(
            epoch=0,
            bids=((F(100), F(1)),),
            asks=((F(101), F(1)),),
            source_event_ids=["ws1"],
            publisher_ts_ms="100",
        )
        later = {**state, "epoch": 1, "source_event_ids": ["ws2"]}
        reference = dict(sequence=42, bids=state["bids"], asks=state["asks"])
        self.assertEqual(
            ref.paired_state(reference, {42: [state, later]})["status"], "AMBIGUOUS_SEQUENCE"
        )

    def test_insufficient_depth_is_unavailable_not_padded_or_smaller_book(self):
        state = dict(
            epoch=0,
            bids=((F(100), F(1)),),
            asks=((F(101), F(1)),),
            source_event_ids=["ws1"],
            publisher_ts_ms="100",
        )
        r = ref.paired_state(
            dict(sequence=42, bids=state["bids"], asks=state["asks"]), {42: [state]}
        )
        self.assertEqual(r["status"], "DEPTH_INCOMPLETE")
        self.assertEqual(r["depths"]["1"]["status"], "EXACT_AGREEMENT")
        self.assertEqual(r["depths"]["5"]["status"], "INSUFFICIENT_DEPTH")
        self.assertIsNone(r["depths"]["400"]["different_levels"])

    def test_exact_price_or_quantity_difference_is_a_mismatch(self):
        state = dict(
            epoch=0,
            bids=((F(100), F(1)),),
            asks=((F(101), F(1)),),
            source_event_ids=["ws1"],
            publisher_ts_ms="100",
        )
        r = ref.paired_state(
            dict(sequence=42, bids=((F(100), F(2)),), asks=state["asks"]), {42: [state]}
        )
        self.assertEqual(r["status"], "STATE_MISMATCH")
        self.assertEqual(r["depths"]["1"]["different_levels"], 1)
        self.assertEqual(r["depths"]["1"]["examples"][0]["side"], "bids")

    def test_reindexed_real_reference_difference_cannot_become_agreement(self):
        root = self.copy_source()

        def change(value):
            q = F(value["data"][0]["bids"][0][1]) + 1
            value["data"][0]["bids"][0][1] = (
                str(q.numerator) if q.denominator == 1 else f"{float(q):.2f}"
            )

        self.mutate_body(root, 0, change)
        r = ref.inspect(root)
        self.assertEqual(r["mismatched_requests"], 1)
        self.assertEqual(r["finding"], "SNAPSHOT_DISAGREEMENT_REQUIRES_REVIEW")
        self.assertEqual(r["all_depths_equal_requests"], 5)
        self.assertEqual(r["unmatched_requests"], 4)
        self.assertEqual(r["depth_summary"]["400"]["different"], 1)

    def test_all_unmatched_data_does_not_produce_a_pass(self):
        root = self.copy_source()
        for slot in range(10):
            self.mutate_body(root, slot, lambda v: v["data"][0].update(seqId=0))
        r = ref.inspect(root)
        self.assertEqual(r["finding"], "NO_COMPLETE_EXACT_STATE_COMPARISON")
        self.assertEqual(r["all_depths_equal_requests"], 0)
        self.assertEqual(r["unmatched_requests"], 10)
        self.assertEqual(r["depth_summary"]["1"]["unavailable"], 10)

    def test_failed_request_stays_in_full_calendar_and_denominators(self):
        root = self.copy_source()
        p = root / "reference-requests.json"
        rows = json.loads(p.read_bytes())
        r = rows[0]
        (root / r["body_file"]).unlink()
        r.update(
            status="REQUEST_FAILED",
            http_status=None,
            available_ns=None,
            body_file=None,
            body_sha256=None,
            error_class="TimeoutError",
        )
        p.write_bytes(source.encoded(rows))
        out = ref.inspect(root)
        self.assertEqual(out["scheduled_reference_requests"], 10)
        self.assertEqual(out["requests"][0]["status"], "REQUEST_FAILED")
        self.assertEqual(out["http_ok"], 9)
        self.assertEqual(out["depth_summary"]["400"]["unavailable"], 5)

    def test_bad_api_response_retains_slot_without_fabricated_sequence(self):
        root = self.copy_source()
        self.mutate_body(root, 0, lambda value: value.update(code="1"))
        r = ref.inspect(root)
        self.assertEqual(r["requests"][0]["status"], "REFERENCE_RESPONSE_REJECTED")
        self.assertIsNone(r["requests"][0]["reference_sequence"])
        self.assertEqual(r["scheduled_reference_requests"], 10)

    def test_missing_duplicate_or_floating_calendar_entries_are_rejected(self):
        for kind in ["missing", "duplicate", "float"]:
            root = self.root / kind
            shutil.copytree(ref.PUBLICATION / "source", root)
            p = root / "reference-requests.json"
            rows = json.loads(p.read_bytes())
            if kind == "missing":
                rows.pop()
            elif kind == "duplicate":
                rows[1]["slot"] = 0
            else:
                rows[0]["scheduled_ns"] = float(rows[0]["scheduled_ns"])
            p.write_bytes(source.encoded(rows))
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                ref.inspect(root)

    def test_bad_body_hash_path_or_unreferenced_file_is_blocked(self):
        root = self.copy_source()
        p = root / "reference-requests.json"
        rows = json.loads(p.read_bytes())
        rows[0]["body_file"] = "../private"
        p.write_bytes(source.encoded(rows))
        with self.assertRaises(ValueError):
            ref.inspect(root)
        root = self.root / "hash"
        shutil.copytree(ref.PUBLICATION / "source", root)
        p = root / "references/slot-00.json"
        p.write_bytes(p.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            ref.inspect(root)

    def test_reference_and_candidate_must_share_declared_clock(self):
        root = self.copy_source()
        p = root / "reference-runtime.json"
        r = json.loads(p.read_bytes())
        r["clock_id"] = "foreign-clock"
        p.write_bytes(source.encoded(r))
        with self.assertRaises(ValueError):
            ref.inspect(root)

    def test_unfinished_worker_and_changed_recipe_block_inspection(self):
        root = self.copy_source()
        p = root / "reference-runtime.json"
        r = json.loads(p.read_bytes())
        r["reference_worker_stopped"] = False
        p.write_bytes(source.encoded(r))
        with self.assertRaises(ValueError):
            ref.inspect(root)
        with patch.object(ref, "PLAN_SHA256", "0" * 64), self.assertRaises(ValueError):
            ref.inspect(ref.PUBLICATION / "source")

    def test_reference_numbers_duplicates_and_crossed_books_are_not_guessed(self):
        value = json.loads((ref.PUBLICATION / "source/references/slot-00.json").read_bytes())
        for bad in [float("nan"), "NaN", "1e2", 100.1, True, "-1"]:
            v = deepcopy(value)
            v["data"][0]["bids"][0][0] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ref.snapshot(json.dumps(v).encode(), F(1, 100))
        v = deepcopy(value)
        v["data"][0]["bids"].append(v["data"][0]["bids"][0])
        with self.assertRaises(ValueError):
            ref.snapshot(source.encoded(v), F(1, 100))

    def test_candidate_protocol_failure_cannot_be_overridden_by_rest(self):
        with patch.object(source, "inspect", wraps=source.inspect) as called:
            real = source.inspect(ref.PUBLICATION / "source/candidate")
        real["native_replay"]["counts"]["REJECTED"] = 1
        with patch.object(source, "inspect", return_value=real):
            r = ref.inspect(ref.PUBLICATION / "source")
        self.assertEqual(r["finding"], "CANDIDATE_PROTOCOL_REJECTED")
        self.assertTrue(
            all(row["status"] == "CANDIDATE_PROTOCOL_REJECTED" for row in r["requests"])
        )
        self.assertEqual(r["depth_summary"]["1"]["unavailable"], 10)
        self.assertGreater(called.call_count, 0)

    def test_complete_readback_is_portable_and_offline(self):
        out = self.root / "copy"
        shutil.copytree(ref.PUBLICATION, out)
        with patch.object(ref, "urlopen") as network:
            self.assertEqual(ref.verify(out), self.report)
        network.assert_not_called()
        self.assertNotIn(str(self.root), json.dumps(self.report))

    def test_reindexed_source_or_claimed_qualification_fails_publication_verification(self):
        out = self.root / "copy"
        shutil.copytree(ref.PUBLICATION, out)
        p = out / "result.json"
        value = json.loads(p.read_bytes())
        value["clocks_qualified"] = True
        p.write_bytes(source.encoded(value))
        hashes = json.loads((out / "checksums.json").read_bytes())
        hashes["result.json"] = sha256(p.read_bytes()).hexdigest()
        (out / "checksums.json").write_bytes(source.encoded(hashes))
        with self.assertRaises(ValueError):
            ref.verify(out)
        p = out / "source/reference-runtime.json"
        value = json.loads(p.read_bytes())
        value["clock_id"] = "changed"
        p.write_bytes(source.encoded(value))
        with self.assertRaises(ValueError):
            ref.publication(out)

    def test_unknown_files_symlinks_and_existing_outputs_fail_closed(self):
        root = self.copy_source()
        (root / "references/extra.json").write_text("{}")
        with self.assertRaises(ValueError):
            ref.inspect(root)
        (root / "references/extra.json").unlink()
        p = root / "references/slot-00.json"
        p.unlink()
        p.symlink_to(self.root / "private-missing")
        with self.assertRaises(ValueError):
            ref.inspect(root)
        with self.assertRaises(ValueError):
            ref.write(ref.PUBLICATION)

    def test_cli_verifies_and_masks_private_error_paths(self):
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(ref.main(["verify", "--out", str(ref.PUBLICATION)]), 0)
        self.assertIn("VERIFIED_OKX_EXACT_REFERENCE", log.getvalue())
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(
                ref.main(["inspect", "--source", str(self.root / "private-missing")]), 2
            )
        self.assertNotIn(str(self.root), log.getvalue())


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "candidate").mkdir()
        (self.root / "references").mkdir()
        (self.root / "candidate/metadata-envelope.json").write_bytes(
            source.encoded({"clock_id": "test-clock"})
        )
        self.now = 1000000000

    def ns(self):
        self.now += 100
        return self.now

    def wait(self, seconds):
        self.now += max(0, int(seconds * 1e9))
        return False

    def test_worker_has_fixed_request_budget_and_no_order_headers(self):
        stop = MagicMock()
        stop.is_set.return_value = False
        stop.wait.side_effect = self.wait
        response = MagicMock()
        response.__enter__.return_value.status = 200
        response.__enter__.return_value.read.return_value = b"{}"
        rows = []
        runtime = {}
        with (
            patch.object(ref.time, "monotonic_ns", side_effect=self.ns),
            patch.object(ref, "urlopen", return_value=response) as fetch,
        ):
            ref._references(self.root, stop, rows, runtime)
        self.assertEqual(len(rows), 10)
        self.assertEqual(fetch.call_count, 10)
        self.assertTrue(all(r["status"] == "HTTP_OK" for r in rows))
        self.assertTrue(
            all(
                call.args[0].full_url == ref.plan()["reference_url"]
                for call in fetch.call_args_list
            )
        )
        self.assertFalse(
            any(k.lower() == "authorization" for k, v in fetch.call_args.args[0].header_items())
        )
        response.__enter__.return_value.read.assert_called_with(
            ref.plan()["maximum_response_bytes"] + 1
        )

    def test_request_failures_are_not_retried_or_leaked(self):
        stop = MagicMock()
        stop.is_set.return_value = False
        stop.wait.side_effect = self.wait
        rows = []
        runtime = {}
        with (
            patch.object(ref.time, "monotonic_ns", side_effect=self.ns),
            patch.object(ref, "urlopen", side_effect=OSError("private-token-value")) as fetch,
        ):
            ref._references(self.root, stop, rows, runtime)
        self.assertEqual(fetch.call_count, 10)
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(r["status"] == "REQUEST_FAILED" for r in rows))
        self.assertNotIn("private-token", json.dumps(rows))

    def test_capture_delegates_to_finite_collector_and_joins_own_worker(self):
        root = self.root / "new"
        worker = MagicMock()
        worker.is_alive.return_value = False
        with (
            patch.object(ref.threading, "Thread", return_value=worker),
            patch.object(source, "capture_probe") as capture,
        ):
            ref.capture_probe(root)
        capture.assert_called_once_with(root / "candidate", 10)
        worker.join.assert_called_once_with(timeout=2.5)
        self.assertTrue(
            json.loads((root / "reference-runtime.json").read_bytes())["reference_worker_stopped"]
        )
        with self.assertRaises(ValueError):
            ref.capture_probe(root)


if __name__ == "__main__":
    unittest.main()

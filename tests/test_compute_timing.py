"""Observed replay clocks remain separate from historical market delivery."""

from contextlib import redirect_stdout
from copy import deepcopy
from http.server import ThreadingHTTPServer
import io
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from unittest.mock import Mock, patch
from urllib.request import ProxyHandler, build_opener

from research.bot import core, compute_timing as timing, server


def reindex(out):
    (out / "checksums.json").write_bytes(
        core.encoded({p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"})
    )


def objects(path):
    return [core.strict_json(line) for line in path.read_bytes().splitlines()]


def save_objects(path, rows):
    path.write_bytes(b"".join(timing.line(row) for row in rows))


class CycleTests(unittest.TestCase):
    def test_stage_boundaries_and_commit_ack_follow_actual_callback_order(self):
        values = iter([10, 20, 30, 40, 50, 70])
        clock = timing.Clock(lambda: next(values))
        events = []

        def features():
            events.append(("feature", clock.last))
            return {"decision_status": "AVAILABLE", "x": 1}

        def predict(_):
            events.append(("prediction", clock.last))
            return {"baseline": "1", "candidate": "2"}

        def commit(raw):
            events.append(("commit", clock.last))
            self.assertEqual(core.strict_json(raw)["prediction_completed_replay_ns"], 40)

        intent, ack = timing.measure_cycle(
            0, "case", timing.ZERO, features, predict, Mock(commit=commit), clock
        )
        self.assertEqual(events, [("feature", 10), ("prediction", 30), ("commit", 50)])
        self.assertEqual(ack["commit_ack_replay_ns"], 70)
        self.assertEqual(
            timing.metrics(intent, ack),
            dict(
                feature_ns=10,
                prediction_ns=10,
                journal_commit_ns=20,
                other_ns=20,
                cycle_ns=60,
                compute_budget_exceeded=False,
            ),
        )
        self.assertEqual(ack["intent_sha256"], timing.models.trial.digest(timing.line(intent)))

    def test_missing_features_skip_prediction_instead_of_imputing_zero(self):
        reader = iter(range(6))
        predictor = Mock(side_effect=AssertionError("prediction must not run"))
        intent, ack = timing.measure_cycle(
            0,
            "missing",
            timing.ZERO,
            lambda: {"decision_status": "MISSING"},
            predictor,
            Mock(),
            timing.Clock(lambda: next(reader)),
        )
        predictor.assert_not_called()
        self.assertIsNone(intent["prediction_sha256"])
        self.assertIs(intent["prediction_performed"], False)
        self.assertEqual(ack["sequence"], 0)

    def test_clock_rejects_regressions_nonintegers_and_booleans(self):
        values = iter([10, 10, 9])
        clock = timing.Clock(lambda: next(values))
        self.assertEqual(clock.tick(), 10)
        self.assertEqual(clock.tick(), 10)
        with self.assertRaises(ValueError):
            clock.tick()
        for value in (True, 1.5, float("nan"), -1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                timing.Clock(lambda v=value: v).tick()

    def test_budget_overrun_is_retained_and_is_not_an_exception(self):
        values = iter([0, 1, 2, 3, 4, timing.BUDGET_NS + 1])
        intent, ack = timing.measure_cycle(
            0,
            "slow",
            timing.ZERO,
            lambda: {"decision_status": "AVAILABLE"},
            lambda _: 0,
            Mock(),
            timing.Clock(lambda: next(values)),
        )
        self.assertTrue(timing.metrics(intent, ack)["compute_budget_exceeded"])
        ack["commit_ack_replay_ns"] = timing.BUDGET_NS
        self.assertFalse(timing.metrics(intent, ack)["compute_budget_exceeded"])

    def test_sink_flushes_and_fsyncs_before_returning(self):
        stream = Mock()
        stream.write.return_value = 3
        stream.fileno.return_value = 99
        seen = []
        stream.flush.side_effect = lambda: seen.append("flush")
        with patch.object(timing.os, "fsync", side_effect=lambda fd: seen.append(("fsync", fd))):
            timing.IntentSink(stream).commit(b"abc")
        self.assertEqual(seen, ["flush", ("fsync", 99)])
        stream.write.return_value = 2
        with self.assertRaises(ValueError):
            timing.IntentSink(stream).commit(b"abc")

    def test_failed_commit_has_no_acknowledgement_or_retry(self):
        values = iter(range(6))
        sink = Mock()
        sink.commit.side_effect = OSError("disk failed")
        with self.assertRaises(OSError):
            timing.measure_cycle(
                0,
                "case",
                timing.ZERO,
                lambda: {"decision_status": "AVAILABLE"},
                lambda _: 0,
                sink,
                timing.Clock(lambda: next(values)),
            )
        sink.commit.assert_called_once()
        self.assertEqual(next(values), 5)

    def test_nearest_rank_percentiles_include_every_tail_observation(self):
        r = timing.distribution(list(range(1, 101)))
        self.assertEqual(
            (r["count"], r["p50_ns"], r["p95_ns"], r["p99_ns"], r["maximum_ns"]),
            (100, 50, 95, 99, 100),
        )
        self.assertEqual(r["total_ns"], 5050)
        self.assertEqual(timing.distribution([7])["p99_ns"], 7)

    def test_synthetic_model_is_enforced_for_the_fixed_workload(self):
        with patch.object(
            timing.models,
            "verify_model",
            return_value={"payload": {"request": {"evidence_kind": "user_supplied"}}},
        ):
            with self.assertRaises(ValueError):
                timing.model()


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def copy(self):
        out = self.root / "copy"
        shutil.copytree(timing.PUBLICATION, out)
        return out

    def test_observed_publication_keeps_the_whole_workload_without_qualification(self):
        r = timing.verify(timing.PUBLICATION)
        self.assertEqual(r["cycles"], 390)
        for stage in timing.STAGES:
            self.assertEqual(r["stages"][stage]["count"], 390)
        self.assertEqual(r["clock"]["domain"], "CURRENT_PROCESS_REPLAY_MONOTONIC_NS")
        for name in (
            "historical_delivery_times_filled",
            "live_feature_delivery_observed",
            "live_forecast_delivery_observed",
            "host_qualified",
            "independent_clock_authentication",
            "new_models_trained",
            "strategies_scored",
            "research_advancement_authorized",
            "deployment_authorized",
        ):
            self.assertIs(r[name], False)
        self.assertEqual(r["new_market_observations"], 0)
        self.assertEqual(r["account_actions_performed"], 0)

    def test_verification_does_not_remeasure_or_require_the_readers_runtime(self):
        with (
            patch.object(timing.Clock, "tick", side_effect=AssertionError("do not remeasure")),
            patch.object(
                timing,
                "runtime",
                side_effect=AssertionError("recorded runtime is not current runtime"),
            ),
        ):
            r = timing.verify(timing.PUBLICATION)
        self.assertEqual(r["cycles"], 390)

    def test_source_historical_null_delivery_times_are_not_modified(self):
        before = {p.name: core.sha(p) for p in timing.features.PUBLICATION.iterdir()}
        timing.verify(timing.PUBLICATION)
        self.assertEqual(
            before, {p.name: core.sha(p) for p in timing.features.PUBLICATION.iterdir()}
        )
        first = core.strict_json(
            (timing.features.PUBLICATION / "2026-12-02-witness.jsonl").read_bytes().splitlines()[0]
        )
        self.assertIsNone(first["feature_available_ns"])
        self.assertIsNone(first["forecast_available_ns"])

    def test_missing_ack_or_duplicate_receipt_does_not_become_a_complete_run(self):
        out = self.copy()
        path = out / "receipts.jsonl"
        original = objects(path)
        for rows in (original[:-1], [original[0], *original[:-1]]):
            save_objects(path, rows)
            reindex(out)
            with self.assertRaises(ValueError):
                timing.verify(out)

    def test_reindexed_prediction_or_clock_regression_is_rejected(self):
        out = self.copy()
        ipath, apath = out / "intents.jsonl", out / "receipts.jsonl"
        originals, acks = objects(ipath), objects(apath)
        for change in (
            {"prediction_sha256": "0" * 64},
            {"feature_completed_replay_ns": originals[0]["feature_started_replay_ns"] - 1},
        ):
            intents, receipts = deepcopy(originals), deepcopy(acks)
            intents[0].update(change)
            receipts[0]["intent_sha256"] = timing.models.trial.digest(timing.line(intents[0]))
            save_objects(ipath, intents)
            save_objects(apath, receipts)
            reindex(out)
            with self.assertRaises(ValueError):
                timing.verify(out)

    def test_reindexed_summaries_cannot_hide_overruns_or_change_percentiles(self):
        out = self.copy()
        path = out / "result.json"
        original = core.strict_json(path.read_bytes())
        for field in ("cycles_exceeding_budget", "stages"):
            r = deepcopy(original)
            if field == "stages":
                r["stages"]["cycle_ns"]["p99_ns"] += 1
            else:
                r[field] = (r[field] + 1) % 391
            path.write_bytes(core.encoded(r))
            reindex(out)
            with self.assertRaises(ValueError):
                timing.verify(out)

    def test_original_and_replay_clock_domains_cannot_be_silently_aligned(self):
        out = self.copy()
        path = out / "observations.json"
        r = core.strict_json(path.read_bytes())
        r["clock"]["historical_writer_clock_alignment_established"] = True
        path.write_bytes(core.encoded(r))
        reindex(out)
        with self.assertRaises(ValueError):
            timing.verify(out)

    def test_protocol_boolean_cannot_be_replaced_by_numeric_zero(self):
        out = self.copy()
        path = out / "protocol.json"
        p = core.strict_json(path.read_bytes())
        p["host_qualification_authorized"] = 0
        path.write_bytes(core.encoded(p))
        reindex(out)
        with self.assertRaises(ValueError):
            timing.verify(out)

    def test_fsync_failure_leaves_a_blocked_incomplete_artifact(self):
        out = self.root / "failed"
        log = io.StringIO()
        with (
            patch.object(timing.IntentSink, "commit", side_effect=OSError("private-location")),
            redirect_stdout(log),
        ):
            self.assertEqual(timing.main(["record", "--out", str(out)]), 2)
        self.assertFalse((out / "checksums.json").exists())
        self.assertNotIn("private-location", log.getvalue())
        with self.assertRaises(ValueError):
            timing.verify(out)

    def test_actual_cli_run_and_relocated_verification(self):
        out = self.root / "actual"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(timing.main(["record", "--out", str(out)]), 0)
        moved = self.root / "relocated"
        shutil.move(out, moved)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(timing.main(["verify", "--out", str(moved)]), 0)
            self.assertEqual(timing.main(["record", "--out", str(moved)]), 2)

    def test_workbench_reads_recorded_receipt_without_starting_a_benchmark(self):
        store = self.root / "store"
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
        Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        with patch.object(timing, "record", side_effect=AssertionError("read only")):
            response = build_opener(ProxyHandler({})).open(
                f"http://127.0.0.1:{http.server_port}/compute-timing.html"
            )
            self.assertEqual(response.status, 200)
            self.assertIn(b"Historical delivery times remain unknown", response.read())
        self.assertEqual(list(store.iterdir()), [])


if __name__ == "__main__":
    unittest.main()

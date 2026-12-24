"""Bounded waiting cannot use future features or relax the original finish gate."""

from copy import deepcopy
import unittest

from research.marketdata import bounded_waiting as waiting, paired_delivery as paired

MS = 1000000


def packet(received, completed, depth=True):
    return dict(
        event_id="wire-1",
        received_ns=received,
        completed_ns=completed,
        values=dict(imbalance={str(n): ["0", "1"] if depth else None for n in [1, 5, 10]}),
    )


class PolicyTests(unittest.TestCase):
    def test_timing_limits_unchanged_and_feature_path_identical(self):
        self.assertEqual(waiting.PLAN["observer_limits"], paired.PLAN["observer_limits"])
        self.assertEqual(waiting.MAX_WAIT_NS, 4 * MS)
        self.assertLess(waiting.MAX_WAIT_NS, waiting.LIMITS["maximum_lateness_ns"])
        self.assertEqual(waiting.PLAN["legs"], 4)
        self.assertEqual(
            [x[0] for x in waiting.PLAN["worker_launch_orders"]],
            ["immediate", "bounded_wait", "bounded_wait", "immediate"],
        )

    def test_immediate_does_not_wait_for_missing_or_fresh_quotes(self):
        s = 100 * MS
        for value in [None, packet(s - 1 * MS, s - 1)]:
            self.assertEqual(
                waiting.policy_check("immediate", s, s, 0, value)["release"], "IMMEDIATE"
            )

    def test_wait_releases_on_completed_fresh_feature_before_cap(self):
        s = 100 * MS
        p = packet(s + MS, s + 2 * MS)
        before = deepcopy(p)
        check = waiting.policy_check("bounded_wait", s, s + 2 * MS + 1, 1, p)
        self.assertTrue(check["eligible"])
        self.assertEqual(check["release"], "FRESH_FEATURE")
        self.assertEqual(p, before)

    def test_future_and_equal_completions_cannot_release_fresh(self):
        s = 100 * MS
        t = s + MS
        for p in [packet(s, t), packet(s, t + 1), packet(t + 1, t - 1)]:
            check = waiting.policy_check("bounded_wait", s, t, 1, p)
            self.assertFalse(check["eligible"])
            self.assertEqual(check["release"], "WAIT")

    def test_stale_or_missing_depth_does_not_release(self):
        s = 100 * MS
        t = s + MS
        for p in [None, packet(t - 20 * MS - 1, t - 1), packet(t - 1, t - 1, False)]:
            self.assertEqual(waiting.policy_check("bounded_wait", s, t, 1, p)["release"], "WAIT")
        self.assertTrue(
            waiting.policy_check("bounded_wait", s, t, 1, packet(t - 20 * MS, t - 1))["eligible"]
        )

    def test_cap_releases_without_extending_original_deadline(self):
        s = 100 * MS
        for at in [s + 4 * MS, s + 5 * MS, s + 10 * MS]:
            check = waiting.policy_check("bounded_wait", s, at, 0, None)
            self.assertEqual(check["release"], "WAIT_BOUND_REACHED")
            self.assertFalse(check["eligible"])

    def valid_checks(self):
        s = 100 * MS
        p = packet(s + MS, s + 2 * MS)
        probes = [
            waiting.policy_check("bounded_wait", s, s, 0, None),
            waiting.policy_check("bounded_wait", s, s + 2 * MS + 1, 1, p),
        ]
        history = {0: (None, 0), 1: (p, s + 2 * MS)}
        timings = {1: dict(processing_started_ns=s + MS)}
        decision = dict(started_ns=s + 2 * MS + 2)
        return s, probes, history, timings, decision

    def test_causal_check_history_replays(self):
        s, probes, history, timings, decision = self.valid_checks()
        waiting.verify_checks(probes, "bounded_wait", s, history, timings, 0, 0, 1, decision)

    def test_forged_eligibility_and_early_view_block(self):
        s, probes, history, timings, decision = self.valid_checks()
        bad = deepcopy(probes)
        bad[0]["eligible"] = True
        with self.assertRaises(ValueError):
            waiting.verify_checks(bad, "bounded_wait", s, history, timings, 0, 0, 1, decision)
        bad = deepcopy(probes)
        bad[1]["at_ns"] = s + MS
        with self.assertRaises(ValueError):
            waiting.verify_checks(bad, "bounded_wait", s, history, timings, 0, 0, 1, decision)

    def test_immediate_has_exactly_one_release_check(self):
        s = 100 * MS
        p = waiting.policy_check("immediate", s, s, 0, None)
        waiting.verify_checks(
            [p], "immediate", s, {0: (None, 0)}, {}, 0, 0, 0, dict(started_ns=s + 1)
        )
        with self.assertRaises(ValueError):
            waiting.verify_checks(
                [p, p], "immediate", s, {0: (None, 0)}, {}, 0, 0, 0, dict(started_ns=s + 1)
            )

    def test_malformed_check_inputs_block(self):
        for policy, at, count in [
            ("wrong", 100 * MS, 0),
            ("bounded_wait", 99 * MS, 0),
            ("bounded_wait", 100 * MS, True),
        ]:
            with self.assertRaises(ValueError):
                waiting.policy_check(policy, 100 * MS, at, count, None)


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from research.marketdata import bounded_waiting_report as report

        cls.report = report
        cls.result = report.verify(report.PUBLICATION)

    def setUp(self):
        import tempfile
        from pathlib import Path

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def copy_source(self):
        import shutil

        out = self.root / "source"
        shutil.copytree(self.report.PUBLICATION / "source", out)
        return out

    def rows(self, path):
        import json

        return [json.loads(row) for row in path.read_bytes().splitlines()]

    def save(self, path, rows):
        path.write_bytes(b"".join(waiting.native.encoded(row) + b"\n" for row in rows))

    def test_all_fresh_legs_and_paired_outcomes_remain(self):
        r = self.result
        self.assertEqual(r["declared_paired_opportunities"], 800)
        self.assertEqual(
            r["status_counts"]["immediate"],
            dict(MISSED_SLOT=4, NO_VALID_FEATURE=97, READY=123, STALE_FEATURE=576),
        )
        self.assertEqual(
            r["status_counts"]["bounded_wait"],
            dict(MISSED_SLOT=150, NO_VALID_FEATURE=75, READY=144, STALE_FEATURE=431),
        )
        self.assertEqual(
            r["paired_ready_counts"],
            dict(both_ready=122, immediate_only=1, wait_only=22, neither_ready=655),
        )
        self.assertEqual(r["bounded_minus_immediate_ready"], 21)
        self.assertEqual(r["matched_computed_frames"], 359)
        self.assertEqual(r["exact_feature_matches"], 359)
        self.assertEqual(
            [
                leg["status_counts"]["bounded_wait"].get("READY", 0)
                - leg["status_counts"]["immediate"].get("READY", 0)
                for leg in r["legs"]
            ],
            [0, 0, -1, 22],
        )
        self.assertTrue(all(leg["outcome"] == "COMPLETED" for leg in r["legs"]))

    def test_every_real_ready_obeys_original_gates(self):
        count = 0
        for i in range(4):
            for policy in waiting.POLICIES:
                rows = self.rows(
                    self.report.PUBLICATION / "source" / f"leg-{i:02d}" / f"{policy}.jsonl"
                )
                observed = [row for row in rows if row["kind"] == "decision"]
                self.assertEqual(len(observed), 200)
                for wrapper in observed:
                    event = wrapper["event"]
                    self.assertEqual(event["action"], "NO_ORDER")
                    if event["status"] == "READY":
                        count += 1
                        self.assertLess(event["candidate_completed_ns"], event["started_ns"])
                        self.assertLessEqual(event["finished_ns"] - event["scheduled_ns"], 5 * MS)
                        self.assertLessEqual(
                            event["finished_ns"] - event["candidate_received_ns"], 20 * MS
                        )
        self.assertEqual(count, 267)

    def test_overruns_are_missed_not_relabelled_ready(self):
        rows = self.rows(self.report.PUBLICATION / "source/leg-00/bounded_wait.jsonl")
        late = [
            row
            for row in rows
            if row["kind"] == "decision"
            and row["event"]["finished_ns"] - row["event"]["scheduled_ns"] > 5 * MS
        ]
        self.assertTrue(late)
        self.assertTrue(all(row["event"]["status"] == "MISSED_SLOT" for row in late))
        self.assertTrue(
            any(
                row["event"]["started_ns"] - row["policy_checks"][0]["at_ns"] > 4 * MS
                for row in late
            )
        )

    def test_final_source_window_is_observed_for_both_policies(self):
        import json

        for i in range(4):
            root = self.report.PUBLICATION / "source" / f"leg-{i:02d}"
            state = json.loads((root / "status.json").read_bytes())
            clock = self.rows(root / "clock.jsonl")
            self.assertGreaterEqual(
                clock[-1]["monotonic_ns"], waiting.source_deadline(state["anchor_ns"])
            )
            self.assertEqual(
                waiting.source_deadline(state["anchor_ns"]) - state["anchor_ns"], 10005 * MS
            )

    def test_forged_probe_and_future_view_are_recomputed(self):
        root = self.copy_source()
        path = root / "leg-00/bounded_wait.jsonl"
        rows = self.rows(path)
        row = next(r for r in rows if r["kind"] == "decision")
        row["policy_checks"][0]["eligible"] = not row["policy_checks"][0]["eligible"]
        self.save(path, rows)
        with self.assertRaises(ValueError):
            waiting.inspect(root)

    def test_missing_final_release_cannot_pass(self):
        root = self.copy_source()
        path = root / "leg-00/bounded_wait.jsonl"
        rows = self.rows(path)
        row = next(r for r in rows if r["kind"] == "decision" and len(r["policy_checks"]) > 1)
        row["policy_checks"].pop()
        self.save(path, rows)
        with self.assertRaises(ValueError):
            waiting.inspect(root)

    def test_missed_rows_cannot_disappear(self):
        root = self.copy_source()
        path = root / "leg-00/bounded_wait.jsonl"
        rows = self.rows(path)
        rows.pop(
            next(
                i
                for i, r in enumerate(rows)
                if r["kind"] == "decision" and r["event"]["status"] == "MISSED_SLOT"
            )
        )
        self.save(path, rows)
        with self.assertRaises(ValueError):
            waiting.inspect(root)

    def test_wait_cap_and_feature_methods_cannot_be_retuned(self):
        import json

        root = self.copy_source()
        p = root / "plan.json"
        r = json.loads(p.read_bytes())
        r["maximum_wait_ns"] = 3 * MS
        p.write_bytes(waiting.native.encoded(r))
        with self.assertRaises(ValueError):
            waiting.inspect(root)

    def test_publication_claims_cannot_be_reindexed(self):
        import shutil
        import json
        from hashlib import sha256

        root = self.root / "report"
        shutil.copytree(self.report.PUBLICATION, root)
        path = root / "result.json"
        r = json.loads(path.read_bytes())
        r["production_policy_selected"] = True
        path.write_bytes(waiting.native.encoded(r))
        checks = json.loads((root / "checksums.json").read_bytes())
        checks["result.json"] = sha256(path.read_bytes()).hexdigest()
        (root / "checksums.json").write_text(json.dumps(checks))
        with self.assertRaises(ValueError):
            self.report.verify(root)

    def test_failed_wait_retains_aborted_checks_and_full_suffix(self):
        import queue
        import json
        from unittest.mock import patch

        root = self.root / "failed"
        root.mkdir()
        meta = json.loads(
            (self.report.PUBLICATION / "source/leg-00/metadata-response.json").read_bytes()
        )
        inbox, ready = queue.Queue(), queue.Queue()
        inbox.put(("start", 100 * MS))
        inbox.put(("end", False))
        with patch.object(waiting.time, "monotonic_ns", return_value=151 * MS):
            waiting.worker(
                root, "bounded_wait", meta, dict(clock_id="fixture", available_ns=1), inbox, ready
            )
        rows = self.rows(root / "bounded_wait.jsonl")
        self.assertEqual(rows[0]["kind"], "aborted_wait")
        self.assertEqual(rows[0]["policy_checks"][0]["release"], "WAIT")
        self.assertEqual(sum(r["kind"] == "unobserved" for r in rows), 200)
        self.assertFalse(any(r["kind"] == "decision" for r in rows))

    def test_preflight_failures_keep_the_whole_declared_budget(self):
        root = self.root / "source"
        root.mkdir()
        (root / "plan.json").write_bytes(waiting.shadow.source.encoded(waiting.PLAN))
        (root / "methods.json").write_bytes(waiting.shadow.source.encoded(waiting.methods()))
        for i in range(4):
            p = root / f"leg-{i:02d}"
            p.mkdir()
            (p / "preflight.json").write_bytes(
                waiting.native.encoded(dict(status="FAILED", error_class="HTTPError"))
            )
        r = waiting.inspect(root)
        self.assertEqual(r["declared_paired_opportunities"], 800)
        self.assertEqual(r["paired_ready_counts"]["neither_ready"], 800)
        self.assertEqual(r["status_counts"]["bounded_wait"], dict(NOT_OBSERVED=800))

    def test_limits_and_nonpromotion_remain_explicit(self):
        r = self.result
        self.assertEqual(r["maximum_await_ns"], 4 * MS)
        self.assertEqual(
            r["fixed_timing_limits"],
            dict(
                slots=200,
                interval_ns=50 * MS,
                maximum_lateness_ns=5 * MS,
                maximum_feature_age_ns=20 * MS,
            ),
        )
        self.assertTrue(r["feature_implementation_identical"])
        for key in [
            "new_financial_holdout",
            "statistical_inference_performed",
            "clocks_qualified",
            "production_policy_selected",
            "deployment_authorized",
        ]:
            self.assertIs(r[key], False)
        self.assertEqual(r["account_actions"], 0)
        self.assertEqual(r["economic_outcomes_computed"], 0)
        self.assertEqual(
            sum(leg["clock_diagnostics"]["ntp_available_samples"] for leg in r["legs"]), 0
        )

    def test_symlinks_and_existing_outputs_block(self):
        root = self.copy_source()
        (root / "extra").symlink_to(root / "plan.json")
        with self.assertRaises(ValueError):
            waiting.inspect(root)
        with self.assertRaises(ValueError):
            waiting.capture(root)

    def test_cli_sanitizes_private_path(self):
        from contextlib import redirect_stdout
        import io

        output = io.StringIO()
        with redirect_stdout(output):
            code = self.report.main(["verify", "--out", str(self.root / "private-token")])
        self.assertEqual(code, 2)
        self.assertNotIn("private-token", output.getvalue())


if __name__ == "__main__":
    unittest.main()

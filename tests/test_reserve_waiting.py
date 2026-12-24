"""Headroom is a tested policy parameter, never a relaxed timing requirement."""

from copy import deepcopy
import unittest
from research.marketdata import (
    reserve_waiting as r,
    bounded_waiting as old,
    bounded_waiting_report as original,
)

MS = 1000000


def packet(received, completed):
    return dict(
        event_id="wire-1",
        received_ns=received,
        completed_ns=completed,
        values=dict(imbalance={str(n): ["0", "1"] for n in [1, 5, 10]}),
    )


class PolicyTests(unittest.TestCase):
    def test_original_limits_and_one_parameter_treatment(self):
        self.assertEqual(r.LIMITS, old.LIMITS)
        self.assertEqual(r.WAIT_CAPS, dict(immediate=0, bounded_wait=4 * MS, reserve_wait=2 * MS))
        self.assertEqual(r.PLAN["legs"], 6)
        self.assertEqual(len({tuple(order) for order in r.PLAN["worker_launch_orders"]}), 6)
        for p in r.POLICIES:
            self.assertEqual([order[0] for order in r.PLAN["worker_launch_orders"]].count(p), 2)

    def test_reserve_releases_earlier_without_claiming_feature_ready(self):
        s = 100 * MS
        t = s + 2 * MS
        self.assertEqual(
            r.policy_check("reserve_wait", s, t, 0, None)["release"], "WAIT_BOUND_REACHED"
        )
        self.assertEqual(r.policy_check("bounded_wait", s, t, 0, None)["release"], "WAIT")
        self.assertFalse(r.policy_check("reserve_wait", s, t, 0, None)["eligible"])

    def test_both_wait_policies_release_on_actual_fresh_completion(self):
        s = 100 * MS
        t = s + MS
        p = packet(s, t - 1)
        for policy in ["bounded_wait", "reserve_wait"]:
            self.assertEqual(r.policy_check(policy, s, t, 1, p)["release"], "FRESH_FEATURE")
            self.assertEqual(r.policy_check(policy, s, t, 1, packet(s, t))["release"], "WAIT")

    def test_prior_policy_checks_keep_their_semantics(self):
        for leg in range(4):
            root = original.PUBLICATION / "source" / f"leg-{leg:02d}"
            for policy in old.POLICIES:
                for row in old.read_rows(root / f"{policy}.jsonl"):
                    if row["kind"] != "decision":
                        continue
                    for probe in row["policy_checks"]:
                        p = probe["packet"]
                        value = (
                            None
                            if p is None
                            else dict(
                                event_id=p["event_id"],
                                received_ns=p["received_ns"],
                                completed_ns=p["completed_ns"],
                                values=dict(
                                    imbalance={
                                        str(n): ["0", "1"] if p["depth_complete"] else None
                                        for n in [1, 5, 10]
                                    }
                                ),
                            )
                        )
                        got = r.policy_check(
                            policy,
                            row["event"]["scheduled_ns"],
                            probe["at_ns"],
                            probe["processed_count"],
                            value,
                        )
                        got.pop("await_until_ns")
                        self.assertEqual(got, probe)

    def test_timeout_return_and_post_return_are_measured_not_an_os_cause(self):
        s = 100 * MS
        first = r.policy_check("reserve_wait", s, s, 0, None)
        last = r.policy_check("reserve_wait", s, s + 3 * MS, 0, None)
        op = dict(
            called_ns=s + 1,
            returned_ns=s + 3 * MS,
            requested_timeout_ns=2 * MS - 1,
            result="timeout",
            frame_id=None,
        )
        r.verify_awaits([op], [first, last], "reserve_wait", s, {}, [], [])
        self.assertEqual(op["returned_ns"] - op["called_ns"] - op["requested_timeout_ns"], MS)
        bad = deepcopy(op)
        bad["requested_timeout_ns"] = 4 * MS
        with self.assertRaises(ValueError):
            r.verify_awaits([bad], [first, last], "reserve_wait", s, {}, [], [])

    def test_wire_return_cannot_precede_source_or_processing(self):
        s = 100 * MS
        p = packet(s + 500000, s + 1000000)
        probes = [
            r.policy_check("reserve_wait", s, s, 0, None),
            r.policy_check("reserve_wait", s, s + 1000001, 1, p),
        ]
        op = dict(
            called_ns=s,
            returned_ns=s + 700000,
            requested_timeout_ns=2 * MS,
            result="wire",
            frame_id=1,
        )
        frames = [dict(received_ns=s + 500000)]
        dispatch = [dict(dispatch_started_ns={"reserve_wait": s + 600000})]
        timings = {1: dict(processing_started_ns=s + 800000)}
        r.verify_awaits([op], probes, "reserve_wait", s, timings, frames, dispatch)
        bad = deepcopy(op)
        bad["returned_ns"] = s + 400000
        with self.assertRaises(ValueError):
            r.verify_awaits([bad], probes, "reserve_wait", s, timings, frames, dispatch)

    def test_no_hidden_inbox_operation_for_immediate(self):
        s = 100 * MS
        probe = r.policy_check("immediate", s, s, 0, None)
        r.verify_awaits([], [probe], "immediate", s, {}, [], [])
        with self.assertRaises(ValueError):
            r.verify_awaits([{}], [probe], "immediate", s, {}, [], [])


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from research.marketdata import reserve_waiting_report as report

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

    def save(self, path, rows):
        path.write_bytes(b"".join(r.native.encoded(row) + b"\n" for row in rows))

    def test_prior_misses_partition_without_inventing_an_os_cause(self):
        prior = self.result["prior_diagnosis"]
        self.assertEqual(prior["observer_decisions"], 1600)
        self.assertEqual(
            prior["interval_categories"]["bounded_wait"],
            dict(
                NOT_MISSED=650,
                NO_NEW_FRAME_RESUME_AFTER_DEADLINE=91,
                IN_FLIGHT_WORK_CROSSES_DEADLINE=34,
                LATE_AT_FIRST_CHECK=9,
                AFTER_FINAL_CHECK_CROSSES_DEADLINE=12,
                POST_WORK_OR_RESUME_GAP=4,
            ),
        )
        self.assertEqual(
            prior["interval_categories"]["immediate"], dict(NOT_MISSED=796, LATE_AT_FIRST_CHECK=4)
        )
        self.assertFalse(prior["pure_os_queue_cause_identified"])
        self.assertFalse(prior["timing_limits_modified"])
        self.assertEqual(
            len(
                [
                    r.l2.decode(line)
                    for line in (self.report.PUBLICATION / "prior-decisions.jsonl")
                    .read_bytes()
                    .splitlines()
                ]
            ),
            1600,
        )

    def test_all_fresh_controls_and_unfavorable_legs_remain(self):
        result = self.result
        self.assertEqual(result["declared_paired_triplets"], 1200)
        self.assertEqual(result["observer_decisions"], 3600)
        expected = [(13, 146, 98, 943), (197, 123, 98, 782), (16, 148, 98, 938)]
        for policy, values in zip(r.POLICIES, expected, strict=True):
            self.assertEqual(
                result["status_counts"][policy],
                dict(
                    zip(
                        ["MISSED_SLOT", "NO_VALID_FEATURE", "READY", "STALE_FEATURE"],
                        values,
                        strict=True,
                    )
                ),
            )
        self.assertEqual(result["matched_computed_frames"], 536)
        self.assertEqual(result["exact_feature_matches"], 536)
        self.assertTrue(all(leg["outcome"] == "COMPLETED" for leg in result["legs"]))
        self.assertTrue(result["descriptive_deadline_safety_screen"])
        self.assertEqual(
            [leg["status_counts"]["reserve_wait"].get("MISSED_SLOT", 0) for leg in result["legs"]],
            [0, 1, 2, 8, 4, 1],
        )

    def test_equal_ready_totals_do_not_claim_identical_opportunities(self):
        self.assertEqual(
            self.result["ready_pairs"]["immediate__reserve_wait"],
            dict(both=95, left_only=3, right_only=3, neither=1099),
        )
        self.assertEqual(
            self.result["ready_pairs"]["bounded_wait__reserve_wait"],
            dict(both=96, left_only=2, right_only=2, neither=1100),
        )
        self.assertEqual(
            self.result["missed_pairs"]["immediate__reserve_wait"],
            dict(both=6, left_only=7, right_only=10, neither=1177),
        )

    def test_every_ready_and_overrun_obeys_original_actual_finish_gates(self):
        ready = missed = total = 0
        for i in range(6):
            for policy in r.POLICIES:
                rows = r.read_rows(
                    self.report.PUBLICATION / "source" / f"leg-{i:02d}" / f"{policy}.jsonl"
                )
                events = [row["event"] for row in rows if row["kind"] == "decision"]
                self.assertEqual(len(events), 200)
                for e in events:
                    total += 1
                    self.assertEqual(e["action"], "NO_ORDER")
                    if e["status"] == "READY":
                        ready += 1
                        self.assertLess(e["candidate_completed_ns"], e["started_ns"])
                        self.assertLessEqual(e["finished_ns"] - e["scheduled_ns"], 5 * MS)
                        self.assertLessEqual(e["finished_ns"] - e["candidate_received_ns"], 20 * MS)
                    if e["finished_ns"] > e["scheduled_ns"] + 5 * MS:
                        missed += 1
                        self.assertEqual(e["status"], "MISSED_SLOT")
        self.assertEqual((total, ready, missed), (3600, 294, 226))

    def test_source_runs_through_last_unchanged_deadline(self):
        for i in range(6):
            root = self.report.PUBLICATION / "source" / f"leg-{i:02d}"
            state = r.l2.decode((root / "status.json").read_bytes())
            clock = r.read_rows(root / "clock.jsonl")
            self.assertGreaterEqual(
                clock[-1]["monotonic_ns"], r.source_deadline(state["anchor_ns"])
            )
            self.assertEqual(r.source_deadline(state["anchor_ns"]) - state["anchor_ns"], 10005 * MS)

    def test_new_timing_does_not_identify_pure_kernel_delay(self):
        timing = self.result["await_timing"]
        self.assertEqual(timing["immediate"]["observed_operations"], 0)
        self.assertEqual(timing["bounded_wait"]["timeout_return_after_deadline"], 155)
        self.assertEqual(timing["reserve_wait"]["timeout_return_after_deadline"], 1)
        ops = [
            r.l2.decode(line)
            for line in (self.report.PUBLICATION / "await-operations.jsonl")
            .read_bytes()
            .splitlines()
        ]
        for op in ops:
            if op["result"] == "timeout":
                self.assertEqual(
                    op["timeout_return_offset_ns"],
                    op["returned_ns"] - op["called_ns"] - op["requested_timeout_ns"],
                )
            else:
                self.assertIsNone(op["timeout_return_offset_ns"])
            self.assertGreaterEqual(op["next_check_gap_ns"], 0)
        self.assertFalse(self.result["pure_os_queue_cause_identified"])

    def test_forged_inbox_return_cannot_precede_its_call(self):
        root = self.copy_source()
        path = root / "leg-00/reserve_wait.jsonl"
        rows = r.read_rows(path)
        op = next(
            row["await_operations"][0]
            for row in rows
            if row["kind"] == "decision" and row["await_operations"]
        )
        op["returned_ns"] = op["called_ns"] - 1
        self.save(path, rows)
        with self.assertRaises(ValueError):
            r.inspect(root)

    def test_missing_deadline_miss_is_not_dropped(self):
        root = self.copy_source()
        path = root / "leg-00/bounded_wait.jsonl"
        rows = r.read_rows(path)
        rows.pop(
            next(
                i
                for i, row in enumerate(rows)
                if row["kind"] == "decision" and row["event"]["status"] == "MISSED_SLOT"
            )
        )
        self.save(path, rows)
        with self.assertRaises(ValueError):
            r.inspect(root)

    def test_wait_cap_and_method_changes_fail_closed(self):
        root = self.copy_source()
        for name in ["plan.json", "methods.json"]:
            path = root / name
            original_bytes = path.read_bytes()
            changed = r.l2.decode(original_bytes)
            changed["altered_after_capture"] = True
            path.write_bytes(r.native.encoded(changed))
            with self.assertRaises(ValueError):
                r.inspect(root)
            path.write_bytes(original_bytes)

    def test_forged_eligibility_is_recomputed_from_cache_history(self):
        root = self.copy_source()
        path = root / "leg-00/reserve_wait.jsonl"
        rows = r.read_rows(path)
        row = next(row for row in rows if row["kind"] == "decision")
        row["policy_checks"][0]["eligible"] = not row["policy_checks"][0]["eligible"]
        self.save(path, rows)
        with self.assertRaises(ValueError):
            r.inspect(root)

    def test_publication_claim_cannot_be_reindexed_into_truth(self):
        import shutil
        from hashlib import sha256

        root = self.root / "report"
        shutil.copytree(self.report.PUBLICATION, root)
        path = root / "result.json"
        result = r.l2.decode(path.read_bytes())
        result["production_policy_selected"] = True
        path.write_bytes(r.native.encoded(result))
        checks_path = root / "checksums.json"
        checks = r.l2.decode(checks_path.read_bytes())
        checks["result.json"] = sha256(path.read_bytes()).hexdigest()
        checks_path.write_bytes(r.native.encoded(checks))
        with self.assertRaises(ValueError):
            self.report.verify(root)

    def test_failed_wait_retains_pending_call_and_entire_unobserved_suffix(self):
        import queue
        from unittest.mock import patch

        root = self.root / "failed"
        root.mkdir()
        meta = r.l2.decode(
            (self.report.PUBLICATION / "source/leg-00/metadata-response.json").read_bytes()
        )
        inbox, ready = queue.Queue(), queue.Queue()
        inbox.put(("start", 100 * MS))
        inbox.put(("end", False))
        with patch.object(r.time, "monotonic_ns", return_value=151 * MS):
            r.worker(
                root, "reserve_wait", meta, dict(clock_id="fixture", available_ns=1), inbox, ready
            )
        rows = r.read_rows(root / "reserve_wait.jsonl")
        self.assertEqual(rows[0]["kind"], "aborted_wait")
        self.assertEqual(rows[0]["policy_checks"][0]["release"], "WAIT")
        self.assertEqual(rows[0]["await_operations"][0]["result"], "end")
        self.assertEqual(sum(row["kind"] == "unobserved" for row in rows), 200)
        self.assertFalse(any(row["kind"] == "decision" for row in rows))

    def test_preflight_failure_keeps_all_three_full_denominators(self):
        root = self.root / "source"
        root.mkdir()
        (root / "plan.json").write_bytes(r.native.encoded(r.PLAN))
        (root / "methods.json").write_bytes(r.native.encoded(r.methods()))
        for i in range(6):
            leg = root / f"leg-{i:02d}"
            leg.mkdir()
            (leg / "preflight.json").write_bytes(
                r.native.encoded(dict(status="FAILED", error_class="HTTPError"))
            )
        result = r.inspect(root)
        for policy in r.POLICIES:
            self.assertEqual(result["status_counts"][policy], dict(NOT_OBSERVED=1200))
        self.assertFalse(result["descriptive_deadline_safety_screen"])
        self.assertEqual(result["ready_pairs"]["immediate__reserve_wait"]["neither"], 1200)

    def test_fixed_gates_and_scope_do_not_promote_a_timing_screen(self):
        result = self.result
        self.assertEqual(
            result["fixed_timing_limits"],
            dict(
                slots=200,
                interval_ns=50 * MS,
                maximum_lateness_ns=5 * MS,
                maximum_feature_age_ns=20 * MS,
            ),
        )
        for key in [
            "new_financial_holdout",
            "statistical_inference_performed",
            "clocks_qualified",
            "production_policy_selected",
            "deployment_authorized",
        ]:
            self.assertIs(result[key], False)
        self.assertEqual(result["account_actions"], 0)
        self.assertEqual(result["economic_outcomes_computed"], 0)
        self.assertEqual(
            sum(leg["clock_diagnostics"]["ntp_available_samples"] for leg in result["legs"]), 0
        )

    def test_symlink_and_existing_output_rejected(self):
        root = self.copy_source()
        (root / "unexpected-link").symlink_to(root / "plan.json")
        with self.assertRaises(ValueError):
            r.inspect(root)
        with self.assertRaises(ValueError):
            self.report.write(self.report.PUBLICATION)

    def test_cli_failure_does_not_disclose_private_path(self):
        from contextlib import redirect_stdout
        from io import StringIO

        output = StringIO()
        with redirect_stdout(output):
            status = self.report.main(["verify", "--out", str(self.root / "private")])
        self.assertEqual(status, 2)
        self.assertNotIn(str(self.root), output.getvalue())
        self.assertIn("BLOCKED_RESERVE_WAIT_REPORT", output.getvalue())


if __name__ == "__main__":
    unittest.main()

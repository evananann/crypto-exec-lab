"""Batch replication retains unknown/gap budgets and cannot select favorable batches."""

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.marketdata import phase_replication as r


def legs(deltas=None):
    deltas = [50] * 6 if deltas is None else deltas
    result = []
    for i, delta in enumerate(deltas):
        leg = r.audit.empty_leg(i, "COMPLETED")
        leg.update(matched_computed_frames=10, exact_feature_matches=10)
        leg["controls"] = {
            "frozen": dict(applied=False, timely=True),
            "recalibrated": dict(applied=True, timely=True),
        }
        for policy in r.POLICIES:
            ready = 200 if policy == "frozen" else 200 + delta
            missed = 10 if policy == "frozen" else 5
            pre = dict(READY=200, MISSED_SLOT=10, STALE_FEATURE=390)
            post = dict(
                READY=ready,
                MISSED_SLOT=missed,
                NO_VALID_FEATURE=10,
                STALE_FEATURE=590 - ready - missed,
            )
            leg["half_counts"][policy] = dict(pre=pre, post=post)
            leg["status_counts"][policy] = dict(r.Counter(pre) + r.Counter(post))
        result.append(leg)
    return result


def batches(source=None):
    return [
        dict(batch=b, **r.summarize(deepcopy(legs() if source is None else source)))
        for b in range(3)
    ]


class SummaryTests(unittest.TestCase):
    def test_three_batches_keep_all_original_slots(self):
        value = r.aggregate(batches())
        self.assertEqual(value["declared_buckets"], 21600)
        self.assertEqual(value["observer_decisions"], 43200)
        self.assertEqual(value["post_slots_per_policy"], 10800)
        self.assertEqual(value["post_ready_difference"], 900)
        self.assertEqual(value["post_ready_winning_sessions"], 18)
        self.assertTrue(value["descriptive_replication_screen"])
        for policy in r.POLICIES:
            self.assertEqual(sum(value["status_counts"][policy].values()), 21600)
            self.assertEqual(sum(value["half_counts"]["post"][policy].values()), 10800)

    def test_positive_pooled_gain_cannot_override_a_failed_batch(self):
        values = batches()
        values[0] = dict(batch=0, **r.summarize(legs([-10] * 6)))
        result = r.aggregate(values)
        self.assertGreater(result["post_ready_difference"], 0)
        self.assertEqual(result["ready_screen_passing_batches"], 2)
        self.assertFalse(result["descriptive_replication_screen"])

    def test_single_session_gain_is_exposed_without_replacement_denominator(self):
        result = r.aggregate(batches(legs([300, 0, 0, 0, 0, 0])))
        self.assertFalse(result["descriptive_replication_screen"])
        self.assertEqual(result["post_ready_winning_sessions"], 3)
        self.assertEqual(result["post_ready_tied_sessions"], 15)
        self.assertEqual(result["largest_positive_session_gain"], 300)
        self.assertEqual(result["post_slots_per_policy"], 10800)

    def test_nonpositive_net_has_no_misleading_concentration_fraction(self):
        result = r.aggregate(batches(legs([10, -10, 0, 0, 0, 0])))
        self.assertEqual(result["post_ready_difference"], 0)
        self.assertIsNone(result["largest_positive_session_fraction_of_net_gain"])
        result = r.aggregate(batches(legs([100, -99, 0, 0, 0, 0])))
        self.assertGreater(result["largest_positive_session_fraction_of_net_gain"], 1)

    def test_deadline_tradeoff_does_not_disappear_inside_ready_screen(self):
        source = legs()
        for leg in source:
            post = leg["half_counts"]["recalibrated"]["post"]
            post["MISSED_SLOT"] += 10
            post["STALE_FEATURE"] -= 10
            leg["status_counts"]["recalibrated"] = dict(
                r.Counter(leg["half_counts"]["recalibrated"]["pre"]) + r.Counter(post)
            )
        result = r.aggregate(batches(source))
        self.assertTrue(result["descriptive_replication_screen"])
        self.assertFalse(result["pooled_deadline_non_worsening"])
        self.assertFalse(result["consistent_deadline_non_worsening"])

    def test_missing_or_noncausal_activation_cannot_pass(self):
        source = legs()
        source[0]["controls"]["recalibrated"].update(applied=False, timely=False)
        self.assertFalse(r.summarize(source)["descriptive_post_reconnect_screen"])
        source[0]["controls"]["recalibrated"]["applied"] = True
        with self.assertRaises(ValueError):
            r.summarize(source)

    def test_feature_mismatch_blocks_both_screens(self):
        source = legs()
        source[0]["exact_feature_matches"] = 9
        value = r.summarize(source)
        self.assertFalse(value["descriptive_post_reconnect_screen"])
        self.assertFalse(value["descriptive_deadline_non_worsening_screen"])

    def test_missing_gap_or_unknown_status_fails(self):
        for edit in (
            lambda p: p.update(NO_VALID_FEATURE=9),
            lambda p: p.update(INVENTED_STATUS=0),
            lambda p: p.update(NO_VALID_FEATURE=True),
        ):
            source = legs()
            edit(source[0]["half_counts"]["frozen"]["post"])
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                r.summarize(source)

    def test_duplicate_or_missing_session_and_batch_is_rejected(self):
        source = legs()
        source[1]["leg"] = 0
        with self.assertRaises(ValueError):
            r.summarize(source)
        with self.assertRaises(ValueError):
            r.summarize(legs()[:5])
        values = batches()
        values[2]["batch"] = 1
        with self.assertRaises(ValueError):
            r.aggregate(values)

    def test_frozen_cannot_silently_apply_treatment(self):
        source = legs()
        source[0]["controls"]["frozen"]["applied"] = True
        with self.assertRaises(ValueError):
            r.summarize(source)

    def test_unknown_batches_keep_full_budget_and_fail_closed(self):
        source = [r.audit.empty_leg(i, "CAPTURE_RAISED") for i in range(6)]
        result = r.aggregate(batches(source))
        self.assertEqual(result["completed_sessions"], 0)
        self.assertFalse(result["descriptive_replication_screen"])
        self.assertFalse(result["pooled_deadline_non_worsening"])
        self.assertFalse(result["consistent_deadline_non_worsening"])
        for policy in r.POLICIES:
            self.assertEqual(result["status_counts"][policy], dict(NOT_OBSERVED=21600))

    def test_original_summary_is_recomputed_without_relabeling_old_data(self):
        old = r.development()
        result = r.summarize(old["legs"])
        for key in (
            "status_counts",
            "half_counts",
            "timely_candidate_activations",
            "post_ready_winning_sessions",
            "descriptive_post_reconnect_screen",
            "descriptive_deadline_non_worsening_screen",
        ):
            r.strict_equal(result[key], old[key])

    def test_plan_is_explicit_and_matches_unchanged_capture_limits(self):
        self.assertEqual(r.PLAN["sessions"], 18)
        self.assertEqual(r.PLAN["batches"] * r.PLAN["sessions_per_batch"], 18)
        for key in ("interval_ns", "maximum_lateness_ns", "maximum_feature_age_ns"):
            self.assertEqual(r.PLAN[key], r.trial.LIMITS[key])
        self.assertEqual(r.PLAN["post_calibration_ns"], r.trial.PLAN["post_calibration_window_ns"])
        self.assertEqual(r.PLAN["activation_lead_ns"], r.trial.PLAN["phase_activation_lead_ns"])
        self.assertEqual(r.PLAN["launch_orders_each_batch"], r.trial.PLAN["launch_orders"])
        self.assertNotIn("fairness", r.PLAN)
        self.assertNotIn("reconnect_policy", r.PLAN)


class CaptureTests(unittest.TestCase):
    def root(self, tmp):
        return Path(tmp) / "source"

    def failed_capture(self, root):
        calls = []

        def fail(path):
            calls.append(path)
            self.assertTrue((root / "plan.json").exists())
            self.assertTrue((root / "methods.json").exists())
            raise RuntimeError("synthetic capture failure")

        with patch.object(r.trial, "capture", side_effect=fail):
            r.capture(root)
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(set(calls)), 3)

    def test_failures_do_not_trigger_retries_or_discard_later_budgets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.root(tmp)
            self.failed_capture(root)
            result = r.inspect(root)
            self.assertEqual(result["completed_sessions"], 0)
            self.assertEqual(result["observer_decisions"], 43200)
            self.assertFalse(result["descriptive_replication_screen"])
            self.assertEqual(result["account_actions"], 0)
            with self.assertRaises(ValueError):
                r.capture(root)

    def test_returned_but_unreplayable_source_is_not_counted_as_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.root(tmp)
            self.failed_capture(root)
            path = root / "batch-00/status.json"
            state = json.loads(path.read_bytes())
            state.update(outcome="RETURNED", error_class=None)
            path.write_bytes(r.trial.native.encoded(state))
            with self.assertRaises((OSError, ValueError)):
                r.inspect(root)

    def test_overlapping_batch_chronology_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.root(tmp)
            self.failed_capture(root)
            path = root / "batch-01/status.json"
            state = json.loads(path.read_bytes())
            first = json.loads((root / "batch-00/status.json").read_bytes())
            state["started_ns"] = first["started_ns"]
            path.write_bytes(r.trial.native.encoded(state))
            with self.assertRaises(ValueError):
                r.inspect(root)

    def test_old_connection_ids_cannot_be_reused_as_fresh_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.root(tmp)
            self.failed_capture(root)
            path = root / "batch-00/status.json"
            state = json.loads(path.read_bytes())
            state.update(outcome="RETURNED", error_class=None)
            path.write_bytes(r.trial.native.encoded(state))
            old = r.development()
            with patch.object(r.audit, "inspect", return_value=old):
                with self.assertRaises(ValueError):
                    r.inspect(root)

    def test_changed_timing_manifest_and_symlink_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.root(tmp)
            self.failed_capture(root)
            path = root / "plan.json"
            plan = json.loads(path.read_bytes())
            plan["maximum_feature_age_ns"] += 1
            path.write_bytes(r.trial.native.encoded(plan))
            with self.assertRaises(ValueError):
                r.inspect(root)
            (root / "alias").symlink_to(path)
            with self.assertRaises(ValueError):
                r.fingerprint(root)


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from research.marketdata import phase_replication_report as report

        cls.report = report
        cls.result = report.verify(report.PUBLICATION)

    def test_new_only_complete_budgets_and_all_batches_remain(self):
        value = self.result
        self.assertIs(value["capture_output_matches_replay"], True)
        self.assertEqual(value["declared_buckets"], 21600)
        self.assertEqual(value["observer_decisions"], 43200)
        self.assertEqual(value["post_slots_per_policy"], 10800)
        self.assertEqual(len(value["sessions"]), 18)
        self.assertEqual([b["batch"] for b in value["batches"]], [0, 1, 2])
        self.assertIs(value["original_result_in_new_endpoint"], False)
        self.assertIs(value["development_reference"]["included_in_new_endpoint"], False)
        for policy in r.POLICIES:
            self.assertEqual(sum(value["status_counts"][policy].values()), 21600)
            for half in ("pre", "post"):
                self.assertEqual(sum(value["half_counts"][half][policy].values()), 10800)
            for s in value["sessions"]:
                self.assertEqual(sum(s["half_counts"][policy]["post"].values()), 600)

    def test_consistency_screen_cannot_hide_failed_batches(self):
        value = self.result
        self.assertEqual(
            value["descriptive_replication_screen"],
            all(b["descriptive_post_reconnect_screen"] for b in value["batches"]),
        )
        self.assertEqual(
            value["ready_screen_passing_batches"],
            sum(b["descriptive_post_reconnect_screen"] for b in value["batches"]),
        )
        self.assertEqual(
            value["consistent_deadline_non_worsening"],
            all(b["descriptive_deadline_non_worsening_screen"] for b in value["batches"]),
        )
        deltas = [s["post_ready_difference"] for s in value["sessions"]]
        self.assertEqual(sum(deltas), value["post_ready_difference"])
        self.assertEqual(sum(d > 0 for d in deltas), value["post_ready_winning_sessions"])
        self.assertEqual(sum(d < 0 for d in deltas), value["post_ready_losing_sessions"])
        self.assertEqual(max([0, *deltas]), value["largest_positive_session_gain"])

    def test_new_connection_identities_and_nonoverlapping_envelopes(self):
        seen = {i for leg in r.development()["legs"] for i in leg["connections"].values()}
        root = self.report.PUBLICATION / "source"
        previous = 0
        for b in self.result["batches"]:
            state = b["capture"]
            self.assertLessEqual(previous, state["started_ns"])
            self.assertLessEqual(state["started_ns"], state["finished_ns"])
            previous = state["finished_ns"]
            for path in sorted(
                (root / f"batch-{b['batch']:02d}/source").glob("leg-*/connections.json")
            ):
                ids = set(json.loads(path.read_bytes()).values())
                self.assertEqual(len(ids), 2)
                self.assertFalse(seen & ids)
                seen.update(ids)

    def test_all_clock_rows_and_metadata_attempts_are_retained(self):
        root = self.report.PUBLICATION / "source"
        clock_rows = []
        used = attempts = 0
        for path in sorted(root.glob("batch-*/source/leg-*/clock.jsonl")):
            clock_rows.extend(r.trial.prior.short.read_rows(path))
        for path in sorted(root.glob("batch-*/source/leg-*/metadata.jsonl.gz")):
            rows = r.trial.read_rows(path)
            attempts += len(rows)
            used += sum(row["used"] for row in rows)
        self.assertEqual(len(clock_rows), self.result["clock_samples"])
        self.assertEqual(
            sum(row["phase"] == "periodic" for row in clock_rows),
            self.result["periodic_clock_samples"],
        )
        self.assertEqual(attempts, self.result["metadata_attempts"])
        self.assertEqual(used, self.result["metadata_used"])

    def test_unchanged_timing_causality_and_research_status(self):
        result = self.result
        self.assertEqual(
            result["timing_limits"],
            dict(
                interval_ns=50000000, maximum_lateness_ns=5000000, maximum_feature_age_ns=20000000
            ),
        )
        self.assertEqual(result["metadata_age_limit_ns"], 30000000000)
        for row in result["controls"]:
            p, c = row["proposal"], row["control"]
            self.assertLessEqual(p["result"]["cutoff_ns"], p["calculation_started_ns"])
            self.assertLessEqual(p["calculation_started_ns"], p["frozen_at_ns"])
            self.assertLessEqual(p["frozen_at_ns"], c["started_ns"])
            self.assertLessEqual(c["started_ns"], c["finished_ns"])
            if row["policy"] == "frozen":
                self.assertFalse(c["applied"])
            elif c["applied"]:
                self.assertLess(c["finished_ns"], p["activation_ns"])
                self.assertGreaterEqual(p["activation_ns"], p["frozen_at_ns"] + 250000000)
                self.assertTrue(0 < c["transition_spacing_ns"] < 100000000)
        for key in (
            "statistical_inference_performed",
            "host_qualified",
            "clocks_qualified",
            "new_financial_holdout",
            "production_policy_selected",
            "deployment_authorized",
        ):
            self.assertIs(result[key], False)
        self.assertEqual(result["account_actions"], 0)
        self.assertEqual(result["economic_outcomes_computed"], 0)

    def test_every_wire_admission_is_exposed_without_dropped_computations(self):
        rows = [
            json.loads(line)
            for line in (self.report.PUBLICATION / "admissions.jsonl").read_text().splitlines()
        ]
        self.assertEqual(len({(row["session"], row["frame_id"]) for row in rows}), len(rows))
        total = sum(
            len(r.trial.read_rows(path))
            for path in (self.report.PUBLICATION / "source").glob(
                "batch-*/source/leg-*/raw.jsonl.gz"
            )
        )
        self.assertEqual(len(rows), total)
        matched = noncommon = 0
        for row in rows:
            values = [row["policies"].get(p, {}).get("computed", False) for p in r.POLICIES]
            matched += all(values)
            noncommon += any(values) and not all(values)
        self.assertEqual(matched, self.result["matched_computed_frames"])
        self.assertEqual(noncommon, self.result["noncommon_computed_frames"])

    def test_modified_report_or_source_cannot_verify(self):
        import shutil

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "publication"
            shutil.copytree(self.report.PUBLICATION, out)
            path = out / "README.md"
            path.write_bytes(path.read_bytes() + b"altered")
            with self.assertRaises(ValueError):
                self.report.verify(out)

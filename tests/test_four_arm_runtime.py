"""Frozen engineering budgets, host binding, stop safety and unarmed start gate."""

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from research.marketdata import four_arm_runtime as r


def plan():
    return dict(start_utc_ns=1000000000000, start_monotonic_ns=2000000000000)


class AdmissionTests(unittest.TestCase):
    def test_fixed_four_slots_and_balanced_orders(self):
        orders = r.PLAN["launch_orders"]
        for arm in r.capture.POLICIES:
            for position in range(4):
                self.assertEqual(sum(order[position] == arm for order in orders), 1)
        for i in range(4):
            p = plan()
            w = p["start_utc_ns"] + i * r.SPACING
            m = p["start_monotonic_ns"] + i * r.SPACING
            row = r.admission(p, i, w, m)
            self.assertEqual(row["status"], "ADMIT")
            self.assertEqual(row["original_slots_per_arm"], 1200)

    def test_early_and_late_never_shift_a_slot(self):
        p = plan()
        w, m = p.values()
        self.assertEqual(r.admission(p, 0, w - 1, m)["status"], "WAIT")
        self.assertEqual(r.admission(p, 0, w, m - 1)["status"], "WAIT")
        self.assertEqual(r.admission(p, 0, w + r.ADMISSION, m + r.ADMISSION)["status"], "ADMIT")
        for a, b in (
            (w + r.ADMISSION + 1, m),
            (w, m + r.ADMISSION + 1),
            (w - 1, m + r.ADMISSION + 1),
        ):
            row = r.admission(p, 0, a, b)
            self.assertEqual(row["status"], "MISSED_START")
            self.assertEqual(row["due_utc_ns"], w)

    def test_unsafe_stop_cancels_even_an_early_remaining_slot(self):
        p = plan()
        for i in range(4):
            self.assertEqual(r.admission(p, i, 0, 0, False)["status"], "CANCELED_UNSAFE_STOP")

    def test_original_decision_and_attempt_limits_stay_fixed(self):
        self.assertEqual(r.capture.LIMITS, r.capture.previous.LIMITS)
        self.assertEqual(
            (r.WATCHDOG, r.ADMISSION, r.SPACING), (120000000000, 15000000000, 150000000000)
        )
        self.assertEqual(r.PLAN["observer_decisions"], 4 * 4 * 1200)
        self.assertEqual(r.PLAN["post_slots_per_arm"], 4 * 600)


class SafetyTests(unittest.TestCase):
    def test_network_disabled_before_any_capture_or_files(self):
        with patch.object(r, "run_attempt", side_effect=AssertionError("network")):
            with self.assertRaises(ValueError):
                r.run("missing")

    def test_restart_refuses_to_repeat_requests(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "qualification-plan.json").write_bytes(r.encoded({}))
            (root / "admissions.jsonl").write_text("")
            with (
                patch.object(r, "check_plan"),
                patch.object(r, "run_attempt", side_effect=AssertionError("duplicate")),
            ):
                with self.assertRaises(FileExistsError):
                    r.run(root, allow_public_network=True)

    def test_exclusive_manifest_never_overwrites(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "manifest.json"
            r.save_new(p, dict(value=1))
            with self.assertRaises(FileExistsError):
                r.save_new(p, dict(value=2))
            self.assertEqual(r.load(p), dict(value=1))

    def test_process_creation_is_inside_absolute_watchdog(self):
        process = Mock(pid=4567, exitcode=0)
        process.is_alive.return_value = False
        ctx = Mock()
        ctx.Process.return_value = process
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(r.mp, "get_context", return_value=ctx),
            patch.object(r, "group_absent", return_value=True),
            patch.object(r.time, "monotonic_ns", side_effect=[100, 150, 250, 300]),
            patch.object(r.time, "time_ns", side_effect=[100, 150]),
        ):
            result = r.run_attempt(Path(d) / "attempt", 0, 1000, 1000)
        process.join.assert_called_once_with(timeout=850 / 1e9)
        self.assertTrue(result["stopped"])
        self.assertFalse(result["timed_out"])

    def test_unknown_process_group_cancels_following_attempts(self):
        process = Mock(pid=4567, exitcode=0)
        process.is_alive.return_value = False
        ctx = Mock()
        ctx.Process.return_value = process
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(r.mp, "get_context", return_value=ctx),
            patch.object(r, "group_absent", return_value=False),
            patch.object(r.time, "monotonic_ns", return_value=100),
            patch.object(r.time, "time_ns", return_value=100),
        ):
            result = r.run_attempt(Path(d) / "attempt", 0, 1000, 1000)
        self.assertFalse(result["stopped"])

    def test_manifest_binding_detects_code_and_host_change(self):
        with tempfile.TemporaryDirectory() as d:
            p = r.make_plan(Path(d) / "plan", r.time.time_ns() + 60000000000)
            r.check_plan(p)
            bad = deepcopy(p)
            bad["methods"]["research/marketdata/four_arm_runtime.py"] = "0" * 64
            with self.assertRaises(ValueError):
                r.check_plan(bad)
            bad = deepcopy(p)
            bad["runtime"]["boot_sha256"] = "0" * 64
            with self.assertRaises(ValueError):
                r.check_plan(bad)
            bad = deepcopy(p)
            bad["start_monotonic_ns"] += 1
            with self.assertRaises(ValueError):
                r.check_plan(bad)


class StartFreezeTests(unittest.TestCase):
    def test_prepared_template_never_authorizes_capture(self):
        identity = r.runtime_identity()
        p = r.freeze_template("a" * 64, identity, True)
        self.assertIsNone(p["future_start_utc_ns"])
        self.assertEqual(p["utc_attempt_slots"], [])
        self.assertFalse(p["capture_ready"])
        with self.assertRaises(ValueError):
            r.validate_start(p, r.time.time_ns(), identity)

    def test_even_valid_structure_does_not_attest_source_or_authorize_launch(self):
        identity = r.runtime_identity()
        p = r.freeze_template("a" * 64, identity, True)
        now = r.time.time_ns()
        p.update(
            status="ARMED_FOR_PROSPECTIVE_CAPTURE",
            capture_ready=True,
            blockers=[],
            runtime_commit="a" * 40,
            future_start_utc_ns=now + 60000000000,
        )
        p["utc_attempt_slots"] = [p["future_start_utc_ns"] + i * r.SPACING for i in range(24)]
        result = r.validate_start(p, now, identity)
        self.assertFalse(result["launch_authorized"])
        self.assertFalse(result["source_authenticity_verified"])
        for mutate in (
            lambda q: q["utc_attempt_slots"].pop(),
            lambda q: q.update(qualification_passed=False),
            lambda q: q.update(future_start_utc_ns=now),
            lambda q: q.update(watchdog_ns=r.WATCHDOG + 1),
        ):
            bad = deepcopy(p)
            mutate(bad)
            with self.assertRaises(ValueError):
                r.validate_start(bad, now, identity)

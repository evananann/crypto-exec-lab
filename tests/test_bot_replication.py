"""Finite replication retains missing/failed dates and never promotes to deployment."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, replication


class ReplicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plan_path = self.root / "plan.json"
        self.days = ["2099-01-01", "2099-01-02", "2099-01-03"]
        self.recipe = Path(replication.__file__).parent / "examples/recording-recipe.json"
        self.plan = replication.freeze(self.recipe, self.days, self.plan_path)

    def test_replay_session_selector_is_explicit_and_archive_bound(self):
        from research.bot import replication_replay

        archive = self.root / "wrong-session.tar.gz"
        archive.write_bytes(b"not an original archive")
        for day in (*replication_replay.SUPPORTED_DAYS, "../../outside"):
            with (
                self.subTest(day=day),
                patch.object(
                    replication_replay,
                    "checked_archive",
                    side_effect=AssertionError("parsed wrong session"),
                ),
            ):
                with self.assertRaises(ValueError):
                    replication_replay.reproduce(archive, self.root / "replay", day)
        self.assertFalse((self.root / "replay").exists())

    def test_replay_rejects_changed_archive_before_decompression_or_output(self):
        from research.bot import replication_replay

        archive = self.root / "changed.tar.gz"
        archive.write_bytes(b"not the published archive")
        with patch.object(
            replication_replay,
            "checked_archive",
            side_effect=AssertionError("parsed unverified data"),
        ):
            with self.assertRaises(ValueError):
                replication_replay.reproduce(archive, self.root / "replay")
        self.assertFalse((self.root / "replay").exists())

    def test_published_archive_size_and_upper_bound_precede_decompression(self):
        from research.bot import replication_replay

        publication = self.root / "publication"
        publication.mkdir()
        archive = self.root / "archive.tar.gz"
        for size, declared in ((10, 11), (replication_replay.MAX_ARCHIVE_BYTES + 1,) * 2):
            with self.subTest(size=size):
                with archive.open("wb") as stream:
                    stream.truncate(size)
                (publication / "archive.json").write_bytes(
                    core.encoded(dict(bytes=declared, sha256="not-used-before-size-check"))
                )
                with (
                    patch.object(replication_replay, "PUBLICATION", publication),
                    patch.object(
                        replication_replay,
                        "checked_archive",
                        side_effect=AssertionError("decompressed rejected size"),
                    ),
                    self.assertRaises(ValueError),
                ):
                    replication_replay.reproduce(archive, self.root / "replay")
                self.assertFalse((self.root / "replay").exists())

    def test_plan_binds_unchanged_recipe_and_six_comparisons(self):
        self.assertEqual(replication.load(self.plan_path), self.plan)
        self.assertEqual(self.plan["policy"]["family_size"], 6)
        self.assertEqual(self.plan["attempts_per_day"], 1)
        self.assertFalse(self.plan["deployment_authorized"])
        with self.assertRaises(FileExistsError):
            replication.freeze(self.recipe, self.days, self.plan_path)
        with patch.object(replication, "methods", return_value={}):
            with self.assertRaises(ValueError):
                replication.load(self.plan_path)

    def test_missing_and_failed_days_block_selected_positive_results(self):
        for status in ("FAILED", "PENDING", "MISSED", "INTERRUPTED_OR_RUNNING"):
            slots = [
                dict(day=d, status="COMPLETED", conclusion="FURTHER_RESEARCH_ONLY")
                for d in self.days
            ]
            slots[-1] = dict(day=self.days[-1], status=status)
            result = replication.combine(self.plan, slots)
            self.assertEqual(result["conclusion"], "INCONCLUSIVE_INCOMPLETE_REPLICATION")
            self.assertEqual(result["completed_sessions"], 2)
            self.assertFalse(result["deployment_authorized"])

    def test_complete_decision_table_does_not_pool_or_deploy(self):
        slots = [
            dict(day=d, status="COMPLETED", conclusion="FURTHER_RESEARCH_ONLY") for d in self.days
        ]
        self.assertEqual(
            replication.combine(self.plan, slots)["conclusion"], "CONSISTENT_FURTHER_RESEARCH_ONLY"
        )
        slots[-1]["conclusion"] = "INCONCLUSIVE_UNCERTAINTY"
        self.assertEqual(
            replication.combine(self.plan, slots)["conclusion"], "INCONCLUSIVE_UNCERTAINTY"
        )
        slots[-1]["conclusion"] = "OBSERVED_BENCHMARK_FAILURE"
        self.assertEqual(
            replication.combine(self.plan, slots)["conclusion"], "OBSERVED_BENCHMARK_FAILURE"
        )

    def test_missing_dates_are_explicit_and_no_zero_outcomes_manufactured(self):
        with patch.object(replication, "today", return_value="2099-01-02"):
            result = replication.summarize(
                self.plan_path, self.root / "captures", self.root / "summary"
            )
        self.assertEqual([s["status"] for s in result["slots"]], ["MISSED", "PENDING", "PENDING"])
        self.assertEqual(result["completed_sessions"], 0)
        self.assertNotIn("mean_pnl", result)

    def test_capture_failure_is_durable_and_same_day_cannot_retry(self):
        with (
            patch.object(replication, "today", return_value=self.days[0]),
            patch(
                "research.roadmap.public_instruments.fetch", side_effect=RuntimeError("unavailable")
            ),
        ):
            result = replication.capture(self.plan_path, self.root / "captures")
            self.assertEqual(result["status"], "FAILED")
            with self.assertRaises(FileExistsError):
                replication.capture(self.plan_path, self.root / "captures")
        self.assertTrue((self.root / "captures" / self.days[0] / "attempt.json").exists())

    def test_historical_duplicate_unsorted_or_changed_recipe_rejected(self):
        for days in (
            ["2000-01-01", "2000-01-02"],
            self.days[::-1],
            self.days[:1],
            [self.days[0]] * 2,
        ):
            with self.assertRaises(ValueError):
                replication.freeze(self.recipe, days, self.root / "invalid.json")
        changed = core.strict_json(self.recipe.read_bytes())
        changed["horizon_ms"] = 1000
        core.save(self.root / "changed.json", changed)
        with self.assertRaises(ValueError):
            replication.freeze(self.root / "changed.json", self.days, self.root / "invalid.json")

    def test_cannot_backfill_a_different_declared_day(self):
        with patch.object(replication, "today", return_value=self.days[0]):
            with self.assertRaises(ValueError):
                replication.capture(self.plan_path, self.root / "captures", day=self.days[1])

    def test_mismatched_receipt_stops_aggregation(self):
        folder = self.root / "captures" / self.days[0]
        folder.mkdir(parents=True)
        receipt = dict(day=self.days[1], plan_sha256=core.sha(self.plan_path), status="FAILED")
        core.save(folder / "attempt.json", receipt)
        core.save(folder / "completion.json", receipt)
        with self.assertRaises(ValueError):
            replication.summarize(self.plan_path, self.root / "captures", self.root / "summary")


if __name__ == "__main__":
    unittest.main()

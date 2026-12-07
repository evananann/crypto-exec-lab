"""Question templates and the offline tour must preserve evidence classes and recovery."""

from http.server import ThreadingHTTPServer
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

from research.bot import core, decisions, study_library as library, walkthrough as tour


class StudyLibraryTests(unittest.TestCase):
    def test_catalog_matches_both_engine_contracts_without_scoring(self):
        with patch.object(core, "evaluate", side_effect=AssertionError("no outcome scoring")):
            c = library.catalog()
            protocols = library.example_protocols()
        self.assertEqual([t["id"] for t in c["templates"]], list(core.FAMILIES))
        self.assertEqual(set(protocols), set(core.FAMILIES))
        self.assertEqual(c["templates"][0]["csv_fields"], list(core.FORECAST_FIELDS))
        self.assertEqual(c["templates"][1]["csv_fields"], list(core.COST_FIELDS))
        self.assertEqual(c["templates"][0]["controls"], ["Local-only forecast", "Predict zero"])
        self.assertEqual(c["templates"][1]["defaults"]["fee_bps_per_fill"], 5)
        self.assertFalse(c["outcomes_evaluated"])
        self.assertFalse(c["deployment_authorized"])

    def test_catalog_returns_fresh_objects_and_rejects_engine_drift(self):
        c = library.catalog()
        c["templates"][0]["defaults"]["horizon_ms"] = 1
        self.assertEqual(library.catalog()["templates"][0]["defaults"]["horizon_ms"], 5000)
        with patch.object(core, "FAMILIES", ("unexpected",)), self.assertRaises(ValueError):
            library.catalog()

    def test_catalog_rejects_changed_benchmark_contract(self):
        with patch.object(decisions, "BENCHMARKS", ("baseline",)), self.assertRaises(ValueError):
            library.catalog()

    def test_explicit_family_cannot_override_an_unsupported_hypothesis(self):
        with self.assertRaises(core.StudyError):
            core.identify("Optimize my portfolio for guaranteed profit.", library.IDS[0])
        with self.assertRaises(core.StudyError):
            core.identify("Does the forecast make profitable trades?", library.IDS[0])


class WalkthroughTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.out = self.root / "tour"

    def snapshot(self):
        return {
            p: (p.read_bytes(), p.stat().st_mtime_ns) if p.is_file() else None
            for p in self.out.rglob("*")
        }

    def reindex(self):
        (self.out / "checksums.json").write_bytes(
            core.encoded(
                {
                    k: v
                    for k, v in tour.tree(self.out).items()
                    if v is not None and k != "checksums.json"
                }
            )
        )

    def test_complete_run_separates_synthetic_examples_and_public_campaign(self):
        r = tour.run(self.out)
        self.assertEqual(r["status"], "VERIFIED_OFFLINE_WALKTHROUGH")
        self.assertEqual(
            [s["evidence_kind"] for s in r["workflow_demonstrations"]], ["synthetic", "synthetic"]
        )
        self.assertEqual(r["published_evidence"]["decision"], "DO_NOT_DEPLOY")
        self.assertEqual(
            r["published_evidence"]["campaign_conclusion"], "OBSERVED_BENCHMARK_FAILURE"
        )
        self.assertEqual(r["published_evidence"]["completed_sessions"], 3)
        self.assertEqual(r["new_observations"], 0)
        self.assertFalse(r["host_qualified"])
        self.assertFalse(r["deployment_authorized"])
        self.assertFalse(r["formal_conclusion_authorized"])
        self.assertEqual(r, tour.verify(self.out))
        html = (self.out / "index.html").read_text()
        self.assertIn("Synthetic workflow demonstration", html)
        self.assertIn("public-brief/index.html", html)
        self.assertIn("No pooled returns or Sharpe ratio", html)

    def test_all_protocols_and_manifest_exist_before_first_evaluation(self):
        original = decisions.run
        called = []

        def inspect(protocol, target):
            self.assertTrue((self.out / "manifest.json").is_file())
            self.assertTrue(
                all((self.out / (id + "-protocol.json")).is_file() for id in tour.TASKS)
            )
            called.append(Path(target).name)
            return original(protocol, target)

        with patch.object(decisions, "run", side_effect=inspect):
            tour.run(self.out)
        self.assertIn("forecast-example", called)
        self.assertIn("cost-example", called)

    def test_completed_resume_replays_for_verification_without_overwriting_artifacts(self):
        before_result = tour.run(self.out)
        before = self.snapshot()
        self.assertEqual(before_result, tour.run(self.out, resume=True))
        self.assertEqual(before, self.snapshot())

    def test_boundary_interruption_resumes_only_missing_final_branches(self):
        original = decisions.run

        def interrupt(protocol, target):
            if Path(target) == self.out / "cost-example":
                raise RuntimeError("simulated interruption before next branch")
            return original(protocol, target)

        with patch.object(decisions, "run", side_effect=interrupt), self.assertRaises(RuntimeError):
            tour.run(self.out)
        self.assertTrue((self.out / "forecast-example/checksums.json").is_file())
        self.assertFalse((self.out / "cost-example").exists())
        before = {
            p: (p.read_bytes(), p.stat().st_mtime_ns)
            for p in (self.out / "forecast-example").rglob("*")
            if p.is_file()
        }
        r = tour.run(self.out, resume=True)
        self.assertEqual(r["status"], "VERIFIED_OFFLINE_WALKTHROUGH")
        self.assertEqual(
            before,
            {
                p: (p.read_bytes(), p.stat().st_mtime_ns)
                for p in (self.out / "forecast-example").rglob("*")
                if p.is_file()
            },
        )

    def test_partial_branch_is_preserved_and_blocks_automatic_retry(self):
        manifest = tour.plan()
        self.out.mkdir()
        for id, p in manifest["protocols"].items():
            core.save(self.out / (id + "-protocol.json"), p)
        core.save(self.out / "manifest.json", manifest)
        branch = self.out / "forecast-example"
        branch.mkdir()
        (branch / "started.json").write_text("{}")
        before = self.snapshot()
        with self.assertRaises((ValueError, OSError)):
            tour.run(self.out, resume=True)
        self.assertEqual(before, self.snapshot())

    def test_partial_summary_does_not_get_silently_rebuilt(self):
        tour.run(self.out)
        (self.out / "checksums.json").unlink()
        before = self.snapshot()
        with self.assertRaises((ValueError, OSError)):
            tour.run(self.out, resume=True)
        self.assertEqual(before, self.snapshot())

    def test_reindexed_summary_or_example_result_cannot_invent_an_economic_finding(self):
        tour.run(self.out)
        p = self.out / "summary.json"
        r = core.strict_json(p.read_bytes())
        r["published_evidence"]["decision"] = "DEPLOY"
        p.write_bytes(core.encoded(r))
        self.reindex()
        with self.assertRaises(ValueError):
            tour.verify(self.out)

    def test_reindexed_nested_result_requires_deterministic_replay(self):
        tour.run(self.out)
        folder = self.out / "cost-example"
        p = folder / "result.json"
        r = core.strict_json(p.read_bytes())
        r["mean_net_bps"] = 9999
        p.write_bytes(core.encoded(r))
        inventory = core.strict_json((folder / "checksums.json").read_bytes())
        inventory["result.json"] = core.sha(p)
        (folder / "checksums.json").write_bytes(core.encoded(inventory))
        self.reindex()
        with self.assertRaises(ValueError):
            tour.verify(self.out)

    def test_changed_protocol_and_method_manifest_are_not_resumed(self):
        tour.run(self.out)
        p = self.out / "manifest.json"
        m = core.strict_json(p.read_bytes())
        m["methods"]["invented"] = "0" * 64
        p.write_bytes(core.encoded(m))
        with self.assertRaises(ValueError):
            tour.run(self.out, resume=True)

    def test_symlinks_extra_empty_directories_and_source_outputs_are_rejected(self):
        tour.run(self.out)
        (self.out / "cost-example/extra").mkdir()
        self.reindex()
        with self.assertRaises(ValueError):
            tour.verify(self.out)
        link = self.root / "link"
        link.symlink_to(self.out, target_is_directory=True)
        with self.assertRaises(ValueError):
            tour.verify(link)
        with self.assertRaises(ValueError):
            tour.run(core.ROOT / "reports/not-created-walkthrough")
        self.assertFalse((core.ROOT / "reports/not-created-walkthrough").exists())

    def test_user_supplied_fixture_label_is_rejected_before_writing(self):
        protocols = library.example_protocols()
        protocols[library.IDS[0]]["evaluation"]["metadata"]["evidence_kind"] = "user_supplied"
        with (
            patch.object(library, "example_protocols", return_value=protocols),
            self.assertRaises(ValueError),
        ):
            tour.run(self.out)
        self.assertFalse(self.out.exists())

    def test_changed_example_source_during_execution_blocks_assembly(self):
        inputs = self.root / "inputs"
        inputs.mkdir()
        for name in (
            "synthetic_forecasts.csv",
            "synthetic_forecasts.json",
            "synthetic_quotes.csv",
            "synthetic_quotes.json",
        ):
            (inputs / name).write_bytes((library.BASE / name).read_bytes())
        original = decisions.run

        def change(protocol, target):
            r = original(protocol, target)
            if Path(target) == self.out / "forecast-example":
                csv = inputs / "synthetic_forecasts.csv"
                csv.write_bytes(csv.read_bytes() + b"\n")
            return r

        with (
            patch.object(library, "BASE", inputs),
            patch.object(decisions, "run", side_effect=change),
            self.assertRaises(ValueError),
        ):
            tour.run(self.out)
        self.assertFalse((self.out / "summary.json").exists())
        self.assertTrue((self.out / "forecast-example/checksums.json").exists())

    def test_artifact_budget_is_bounded(self):
        self.out.mkdir()
        (self.out / "large").write_bytes(b"0" * 4000001)
        with self.assertRaises(ValueError):
            tour.tree(self.out)


class LibraryHTTPTests(unittest.TestCase):
    def test_library_is_readonly_origin_checked_and_errors_sanitized(self):
        from urllib.request import Request, build_opener, ProxyHandler
        from urllib.error import HTTPError
        import json
        from research.bot.server import handler

        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "store"
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(store))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            url = f"http://127.0.0.1:{server.server_port}/study-library"
            try:
                with (
                    patch.object(decisions, "run", side_effect=AssertionError("no evaluation")),
                    opener.open(url, timeout=20) as response,
                ):
                    r = json.load(response)
                self.assertEqual(len(r["templates"]), 2)
                self.assertEqual(list(store.iterdir()), [])
                with self.assertRaises(HTTPError) as error:
                    opener.open(Request(url, headers={"Origin": "https://example.com"}))
                self.assertEqual(error.exception.code, 403)
                error.exception.close()
                with (
                    patch.object(library, "catalog", side_effect=ValueError("private detail")),
                    self.assertRaises(HTTPError) as error,
                ):
                    opener.open(url)
                self.assertEqual(error.exception.code, 400)
                self.assertNotIn(b"private detail", error.exception.read())
                error.exception.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

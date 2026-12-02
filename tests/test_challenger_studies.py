"""Frozen candidate sets, paired opportunities, all-model retention and checked recovery."""

import csv
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from research.bot import core, challengers
from research.bot.server import handler


def bundle(duplicate=False):
    candidates = []
    for name in ("candidate-a", "candidate-b"):
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=core.FORECAST_FIELDS, lineterminator="\n")
        writer.writeheader()
        for i in range(200):
            y = 1 + (i // 5) % 5 / 10
            c = y * 0.5 if name == "candidate-a" or duplicate else y * 3
            writer.writerow(
                dict(
                    zip(
                        core.FORECAST_FIELDS,
                        [f"opp-{i}", 1000000 + i * 1000, 1, "", 999999 + i * 1000, 0, c, y],
                    )
                )
            )
        candidates.append(
            dict(
                id=name,
                csv=stream.getvalue(),
                metadata=dict(
                    schema_version=1,
                    family=core.FAMILIES[0],
                    evidence_kind="synthetic",
                    clock="synthetic_time_ms",
                    instrument="SYNTHETIC",
                    calendar=dict(start_ms=1000000, end_ms=1200000, grid_ms=1000),
                    data_end_ms=1205000,
                    model_training_end_ms=999000,
                    horizon_ms=5000,
                    limitations=["Invented mechanical test."],
                ),
            )
        )
    return dict(
        schema_version=1,
        question="Does the candidate improve a forecast?",
        parameters=dict(metric="mae", horizon_ms=5000),
        inference=dict(block_ms=5000, replications=500, seed=42, minimum_effect=0),
        candidates=candidates,
        scope="SYNTHETIC; no empirical result or unseen-data claim.",
    )


def edit_csv(b, field, value):
    rows = list(csv.DictReader(io.StringIO(b["candidates"][1]["csv"])))
    rows[0][field] = value
    if field == "eligible" and value == "0":
        rows[0].update({k: "" for k in core.FORECAST_FIELDS[4:]})
        rows[0]["exclusion_reason"] = "Unavailable"
    stream = io.StringIO()
    w = csv.DictWriter(stream, fieldnames=core.FORECAST_FIELDS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    b["candidates"][1]["csv"] = stream.getvalue()


class ChallengerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def prepare(self, b=None):
        folder = self.root / "study"
        folder.mkdir()
        challengers.prepare(bundle() if b is None else b, folder)
        return folder

    def test_freeze_never_reads_outcomes_and_expands_declared_family(self):
        with patch.object(core, "ledger", side_effect=AssertionError("outcome read")):
            folder = self.prepare()
        p = core.strict_json((folder / "protocol.json").read_bytes())
        self.assertEqual(p["comparison_family_size"], 4)
        self.assertTrue((folder / "prepared.json").exists())
        self.assertTrue(all(c["protocol"]["policy"]["family_size"] == 4 for c in p["candidates"]))

    def test_complete_family_retains_loser_and_never_ranks_or_deploys(self):
        folder = self.prepare()
        r = challengers.run(folder / "protocol.json", folder / "run")
        self.assertEqual(r["conclusion"], "CANDIDATES_FOR_FURTHER_RESEARCH")
        self.assertEqual(
            [c["conclusion"] for c in r["candidates"]],
            ["FURTHER_RESEARCH_ONLY", "OBSERVED_BENCHMARK_FAILURE"],
        )
        self.assertEqual(r["research_candidates"], ["candidate-a"])
        self.assertFalse(r["deployment_authorized"])
        self.assertFalse(r["formal_conclusion_authorized"])
        self.assertNotIn("winner", r)
        uncertainty = r["candidates"][0]["benchmark_decision"]["simultaneous_uncertainty"]
        self.assertEqual(uncertainty["family_size"], 4)
        self.assertAlmostEqual(uncertainty["per_comparison_confidence"], 0.9875)
        self.assertEqual(challengers.verify(folder / "run"), r)

    def test_shared_targets_baseline_and_eligibility_cannot_be_changed(self):
        for index, (field, value) in enumerate(
            (("target_bps", "9"), ("baseline_prediction_bps", "9"), ("opportunity_id", "other"))
        ):
            b = bundle()
            edit_csv(b, field, value)
            folder = self.root / str(index)
            folder.mkdir()
            challengers.prepare(b, folder)
            with patch.object(
                challengers.decisions, "run", side_effect=AssertionError("scored unpaired ledgers")
            ):
                r = challengers.run(folder / "protocol.json", folder / "run")
            self.assertEqual(r["conclusion"], "BLOCKED_UNPAIRED_EXPERIMENT")
            self.assertEqual(r["candidates"], [])

    def test_changed_training_cutoff_is_not_an_equal_experiment(self):
        b = bundle()
        b["candidates"][1]["metadata"]["model_training_end_ms"] -= 1000
        with self.assertRaises(core.StudyError):
            self.prepare(b)

    def test_duplicate_predictions_remain_in_family_without_extra_observations(self):
        folder = self.prepare(bundle(duplicate=True))
        r = challengers.run(folder / "protocol.json", folder / "run")
        self.assertEqual(r["equivalent_prediction_groups"], [["candidate-a", "candidate-b"]])
        self.assertEqual(r["total_opportunities"], 200)
        self.assertEqual(r["comparison_family_size"], 4)
        self.assertEqual(r["research_candidates"], ["candidate-a", "candidate-b"])

    def test_prepared_set_changes_and_changed_source_are_blocked(self):
        for kind in ("set", "source", "reorder"):
            folder = self.root / kind
            folder.mkdir()
            p = challengers.prepare(bundle(), folder)
            if kind == "set":
                p["candidates"].pop()
                (folder / "protocol.json").write_bytes(core.encoded(p))
            elif kind == "reorder":
                p["candidates"].reverse()
                (folder / "protocol.json").write_bytes(core.encoded(p))
            else:
                (folder / "inputs/candidate-b/predictions.csv").write_text("bad")
            r = challengers.run(folder / "protocol.json", folder / "run")
            self.assertEqual(r["conclusion"], "BLOCKED_INTEGRITY")
            self.assertEqual(r["research_candidates"], [])

    def test_one_failed_candidate_blocks_promotion_without_hiding_other_results(self):
        b = bundle()
        edit_csv(b, "feature_cutoff_ms", "1000001")
        folder = self.prepare(b)
        r = challengers.run(folder / "protocol.json", folder / "run")
        self.assertEqual(r["conclusion"], "BLOCKED_EXPERIMENT")
        self.assertEqual(len(r["candidates"]), 2)
        self.assertEqual(r["research_candidates"], [])

    def test_no_intervals_cannot_produce_further_research_eligibility(self):
        b = bundle(duplicate=True)
        b["inference"] = None
        folder = self.prepare(b)
        r = challengers.run(folder / "protocol.json", folder / "run")
        self.assertEqual(r["conclusion"], "INCONCLUSIVE_EVIDENCE")
        self.assertEqual(r["research_candidates"], [])

    def test_cached_result_changes_are_not_accepted(self):
        folder = self.prepare()
        challengers.run(folder / "protocol.json", folder / "run")
        (folder / "run/result.json").write_text("{}")
        with self.assertRaises(core.StudyError):
            challengers.verify(folder / "run")

    def test_http_prepare_run_review_and_restart_reuse(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.root / "jobs"))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def request(path, payload=None, origin=None):
            headers = {"Content-Type": "application/json"}
            if origin:
                headers["Origin"] = origin
            req = Request(
                "http://127.0.0.1:" + str(server.server_port) + path,
                data=None if payload is None else core.encoded(payload),
                headers=headers,
            )
            with urlopen(req, timeout=30) as response:
                return json.loads(response.read())

        try:
            p = request("/challengers/prepare", dict(bundle=bundle()))
            job = p["job_id"]
            self.assertEqual(request("/jobs/" + job)["protocol"], p["protocol"])
            first = request("/run", dict(job_id=job))
            self.assertFalse(first["reused"])
            server.RequestHandlerClass = handler(self.root / "jobs")
            second = request("/run", dict(job_id=job))
            self.assertTrue(second["reused"])
            self.assertEqual(first["result"], second["result"])
            with self.assertRaises(HTTPError) as error:
                request("/challengers/prepare", dict(bundle=bundle()), origin="https://example.com")
            self.assertEqual(error.exception.code, 403)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()

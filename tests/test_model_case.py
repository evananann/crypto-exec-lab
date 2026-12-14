"""Private staged model cases preserve caller pins and never infer live chronology."""

from contextlib import redirect_stdout
from copy import deepcopy
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from research.bot import core, model_case as case, server


class ModelCaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "case"
        self.e = case.example("training")

    def prepare(self, supplied=False, context=None):
        e = deepcopy(self.e)
        if supplied:
            for k in ("training_request", "trial_request"):
                e[k].update(evidence_kind="user_supplied", clock="declared_writer_time_ms")
        return case.prepare(
            self.root,
            context or e["hypothesis_context"],
            core.encoded(e["training_request"]),
            core.encoded(e["trial_request"]),
            e["training_csv"].encode(),
        )

    def decided(self, supplied=False):
        a = self.prepare(supplied)
        return case.decide(
            self.root, a["trained_stage_id"], case.example("features")["csv"].encode()
        )

    def complete(self):
        a = self.decided()
        return case.score(
            self.root, a["decision_stage_id"], case.example("measurements")["csv"].encode()
        )

    def test_full_case_has_three_pinned_states_and_no_empirical_permission(self):
        a = self.prepare()
        self.assertEqual(a["state"], "TRAINED_AWAITING_FEATURES")
        self.assertIsNone(a["origin_id"])
        self.assertIsNone(a["analysis"])
        b = case.decide(self.root, a["trained_stage_id"], case.example("features")["csv"].encode())
        self.assertEqual(b["state"], "DECISIONS_PINNED_AWAITING_MEASUREMENTS")
        self.assertEqual(a["model_id"], b["model_id"])
        r = case.score(
            self.root, b["decision_stage_id"], case.example("measurements")["csv"].encode()
        )
        self.assertEqual(r["state"], "COMPLETED_DESCRIPTIVE")
        self.assertEqual(r["finding"], "SYNTHETIC_METHOD_CHECK_ONLY")
        self.assertEqual(len(r["analysis"]["policies"]), 5)
        self.assertEqual(len(r["analysis"]["contrasts"]), 5)
        for key in (
            "creation_time_authenticated",
            "historical_delivery_authenticated",
            "external_pin_authentication",
            "formal_conclusion_authorized",
            "deployment_authorized",
            "research_advancement_authorized",
        ):
            self.assertIs(r[key], False)
        self.assertEqual(r["new_observations"], 0)
        self.assertEqual(r["account_actions_performed"], 0)

    def test_supplied_cases_remain_descriptive_and_private(self):
        a = self.decided(True)
        r = case.score(
            self.root, a["decision_stage_id"], case.example("measurements")["csv"].encode()
        )
        self.assertEqual(r["evidence_kind"], "user_supplied")
        self.assertEqual(
            r["analysis"]["status"], "DESCRIPTIVE_ONLY_UNAUTHENTICATED_SUPPLIED_EVIDENCE"
        )
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        self.assertFalse(r["source_origin_authenticated"])
        self.assertNotIn("training_csv", r)

    def test_wrong_training_pin_precedes_feature_file_admission(self):
        self.prepare()
        missing = self.root.parent / "unread-feature.csv"
        with self.assertRaises(core.StudyError):
            case.decide(self.root, "0" * 64, missing)
        self.assertFalse((self.root / "feature-intake.csv").exists())
        self.assertEqual(case.verify(self.root)["state"], "TRAINED_AWAITING_FEATURES")

    def test_wrong_decision_pin_precedes_measurement_file_admission(self):
        self.decided()
        missing = self.root.parent / "unread-measurements.csv"
        with self.assertRaises(core.StudyError):
            case.score(self.root, "0" * 64, missing)
        self.assertFalse((self.root / "measurement-intake.csv").exists())

    def test_measurements_cannot_enter_a_training_only_case(self):
        a = self.prepare()
        with self.assertRaises(core.StudyError):
            case.score(self.root, a["trained_stage_id"], self.root.parent / "never-open.csv")
        self.assertFalse((self.root / "measurement-intake.csv").exists())

    def test_evaluation_target_column_in_features_blocks_and_preserves_attempt(self):
        a = self.prepare()
        raw = case.example("features")["csv"]
        lines = raw.splitlines()
        lines[0] += ",target_bps"
        lines[1:] = [line + ",1" for line in lines[1:]]
        bad = ("\n".join(lines) + "\n").encode()
        with self.assertRaises(ValueError):
            case.decide(self.root, a["trained_stage_id"], bad)
        self.assertEqual((self.root / "feature-intake.csv").read_bytes(), bad)
        with self.assertRaises(ValueError):
            case.verify(self.root)
        with self.assertRaises(ValueError):
            case.decide(self.root, a["trained_stage_id"], raw.encode())

    def test_failed_decision_transition_is_not_resumed_or_overwritten(self):
        a = self.prepare()
        with patch.object(case.models, "predict", side_effect=OSError("private failure")):
            with self.assertRaises(OSError):
                case.decide(
                    self.root, a["trained_stage_id"], case.example("features")["csv"].encode()
                )
        self.assertTrue((self.root / "feature-intake.csv").exists())
        self.assertFalse((self.root / "decided.json").exists())
        with self.assertRaises(ValueError):
            case.verify(self.root)

    def test_complete_child_result_without_case_marker_stays_blocked(self):
        a = self.decided()
        original = core.save

        def save(path, value):
            if Path(path) == self.root / "completed.json":
                raise OSError("interrupt before case seal")
            return original(path, value)

        with patch.object(core, "save", side_effect=save):
            with self.assertRaises(OSError):
                case.score(
                    self.root, a["decision_stage_id"], case.example("measurements")["csv"].encode()
                )
        self.assertTrue((self.root / "result/checksums.json").is_file())
        with self.assertRaises(ValueError):
            case.verify(self.root)
        self.assertFalse((self.root / "completed.json").exists())

    def test_missing_measurements_preserve_unknown_active_utility(self):
        a = self.decided()
        raw = (case.models.trial.EXAMPLE / "labels-missing.csv").read_bytes()
        r = case.score(self.root, a["decision_stage_id"], raw)
        self.assertEqual(r["state"], "COMPLETED_WITH_UNKNOWNS")
        self.assertEqual(r["descriptive_screen"], "INCOMPLETE_MEASUREMENTS")
        self.assertTrue(any(c["mean_difference_bps"] is None for c in r["analysis"]["contrasts"]))
        self.assertEqual(r["analysis"]["policies"]["do_nothing"]["mean_net_bps"], 0)

    def test_changed_trial_contract_cannot_reuse_original_training_pin(self):
        a = self.prepare()
        p = self.root / "trial-request.json"
        value = core.strict_json(p.read_bytes())
        value["calendar"]["end_ms"] += 10000
        p.write_bytes(core.encoded(value))
        model = core.strict_json((self.root / "model.json").read_bytes())
        changed = case.marker(case.trained_payload(self.root, a["hypothesis_context"], model))
        (self.root / "trained.json").write_bytes(core.encoded(changed))
        self.assertNotEqual(changed["stage_id"], a["trained_stage_id"])
        with self.assertRaises(ValueError):
            case.decide(self.root, a["trained_stage_id"], self.root.parent / "not-opened.csv")
        self.assertFalse((self.root / "feature-intake.csv").exists())

    def test_reindexed_model_coefficients_do_not_become_a_valid_fit(self):
        a = self.prepare()
        p = self.root / "model.json"
        model = core.strict_json(p.read_bytes())
        n, d = model["payload"]["coefficients"]["baseline"][0]
        model["payload"]["coefficients"]["baseline"][0] = [str(int(n) + int(d)), d]
        model["model_id"] = case.digest(model["payload"])
        p.write_bytes(core.encoded(model))
        stage = case.trained_payload(self.root, a["hypothesis_context"], model)
        (self.root / "trained.json").write_bytes(core.encoded(case.marker(stage)))
        with self.assertRaises(ValueError):
            case.verify(self.root)

    def test_result_math_tampering_fails_even_after_outer_reindexing(self):
        self.complete()
        p = self.root / "result/result.json"
        r = core.strict_json(p.read_bytes())
        r["policies"]["cross_cost_gate"]["mean_net_bps"] = 999
        p.write_bytes(core.encoded(r))
        (self.root / "result/checksums.json").write_bytes(
            core.encoded(
                {
                    f.name: core.sha(f)
                    for f in (self.root / "result").iterdir()
                    if f.name != "checksums.json"
                }
            )
        )
        seal = case.load_marker(self.root / "completed.json")
        seal["payload"]["result_sha256"] = core.sha(p)
        seal["payload"]["files_sha256"] = {
            n: h for n, h in case.snapshot(self.root).items() if n != "completed.json"
        }
        (self.root / "completed.json").write_bytes(core.encoded(case.marker(seal["payload"])))
        with self.assertRaises(ValueError):
            case.verify(self.root)

    def test_case_relocates_and_completed_inputs_cannot_be_replaced(self):
        r = self.complete()
        moved = self.root.with_name("moved")
        shutil.move(self.root, moved)
        self.assertEqual(case.verify(moved), r)
        with self.assertRaises(ValueError):
            case.score(moved, r["decision_stage_id"], case.example("measurements")["csv"].encode())
        with self.assertRaises(ValueError):
            case.prepare(moved, "x", b"{}", b"{}", b"x")

    def test_all_repository_cases_are_rejected_before_input_reads(self):
        out = core.ROOT / "data/raw/model-case-forbidden-test"
        with self.assertRaises(core.StudyError) as cm:
            case.prepare(out, "x", Path("missing"), Path("missing"), Path("missing"))
        self.assertEqual(cm.exception.code, "PRIVATE_STORE_REQUIRED")
        self.assertFalse(out.exists())

    def test_symlink_extra_file_and_changed_declared_model_clock_block(self):
        self.prepare()
        p = self.root / "extra"
        p.write_text("unexpected")
        with self.assertRaises(ValueError):
            case.verify(self.root)
        p.unlink()
        p.symlink_to(self.root / "model.json")
        with self.assertRaises(ValueError):
            case.verify(self.root)
        p.unlink()
        p = self.root / "training-request.json"
        r = core.strict_json(p.read_bytes())
        r["model_available_ms"] += 1
        p.write_bytes(core.encoded(r))
        with self.assertRaises(ValueError):
            case.verify(self.root)

    def test_report_escapes_hypothesis_and_shows_all_fixed_controls(self):
        a = self.prepare(context='<script>alert("x")</script>\n# Fake clearance')
        _, page = case.render(a)
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("DO_NOT_DEPLOY", page)
        self.assertEqual(len(a["fixed_policies"]), 5)

    def test_example_phases_and_case_inventory_do_not_score_or_resume(self):
        e = case.example("training")
        self.assertEqual(
            set(e), {"hypothesis_context", "training_request", "trial_request", "training_csv"}
        )
        self.assertNotIn("target_bps", case.example("features")["csv"].splitlines()[0])
        root = self.root.parent / "cases"
        folder = case.case_path(root, "a" * 32)
        folder.mkdir(parents=True)
        with patch.object(
            case, "verify", side_effect=AssertionError("listing is not verification")
        ):
            r = case.inventory(root)
            self.assertEqual(r["cases"], [dict(case_id="a" * 32, status="NOT_VERIFIED")])
        for identifier in ("../outside", "x" * 32, None):
            with self.assertRaises(ValueError):
                case.case_path(root, identifier)

    def test_cli_demo_and_sanitized_failure(self):
        out = self.root.parent / "demo"
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(case.main(["demo", "--case", str(out)]), 0)
        self.assertEqual(case.verify(out)["finding"], "SYNTHETIC_METHOD_CHECK_ONLY")
        with (
            patch.object(case, "verify", side_effect=OSError("private path")),
            redirect_stdout(log),
        ):
            self.assertEqual(case.main(["verify", "--case", str(out)]), 2)
        self.assertNotIn("private path", log.getvalue())


class ModelCaseHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Path(self.temp.name) / "store"
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(self.store))
        Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.base = f"http://127.0.0.1:{self.http.server_port}"
        self.opener = build_opener(ProxyHandler({}))

    def post(self, path, value, origin=None):
        headers = {"Content-Type": "application/json"}
        if origin:
            headers["Origin"] = origin
        with self.opener.open(
            Request(self.base + path, data=core.encoded(value), headers=headers), timeout=20
        ) as response:
            return json.load(response)

    def get(self, path):
        with self.opener.open(self.base + path, timeout=20) as response:
            return json.load(response)

    def test_three_phase_api_and_restart_reopening(self):
        e = self.get("/model-cases/example/training")
        a = self.post("/model-cases/prepare", e)
        identifier = a["case_id"]
        f = self.get("/model-cases/example/features")
        b = self.post(
            "/model-cases/decide",
            dict(case_id=identifier, expected_stage=a["result"]["trained_stage_id"], csv=f["csv"]),
        )
        m = self.get("/model-cases/example/measurements")
        r = self.post(
            "/model-cases/score",
            dict(case_id=identifier, expected_stage=b["result"]["decision_stage_id"], csv=m["csv"]),
        )
        self.assertEqual(r["result"]["state"], "COMPLETED_DESCRIPTIVE")
        self.assertEqual(self.get("/model-cases/" + identifier), r)
        self.assertEqual(self.get("/model-cases")["cases"][0]["case_id"], identifier)
        with self.opener.open(
            self.base + "/model-cases/" + identifier + "/report.html", timeout=20
        ) as response:
            self.assertIn(b"SYNTHETIC_METHOD_CHECK_ONLY", response.read())
        self.assertEqual(case.verify(self.store / "model-cases" / identifier), r["result"])

    def test_no_cross_origin_path_traversal_or_mixed_phase_inputs(self):
        e = case.example("training")
        with self.assertRaises(HTTPError) as cm:
            self.post("/model-cases/prepare", e, "https://example.com")
        self.assertEqual(cm.exception.code, 403)
        cm.exception.close()
        with self.assertRaises(HTTPError) as cm:
            self.post("/model-cases/prepare", {**e, "labels_csv": "not allowed"})
        self.assertEqual(cm.exception.code, 400)
        cm.exception.close()
        self.assertFalse((self.store / "model-cases").exists())
        for path in ("/model-cases/../../etc", "/model-cases/example/unknown"):
            with self.assertRaises(HTTPError) as cm:
                self.get(path)
            self.assertEqual(cm.exception.code, 404)
            cm.exception.close()

    def test_failed_transition_keeps_attempt_and_releases_http_gate(self):
        a = self.post("/model-cases/prepare", case.example("training"))
        identifier = a["case_id"]
        with patch.object(case.models, "predict", side_effect=OSError("secret private path")):
            with self.assertRaises(HTTPError) as cm:
                self.post(
                    "/model-cases/decide",
                    dict(
                        case_id=identifier,
                        expected_stage=a["result"]["trained_stage_id"],
                        csv=case.example("features")["csv"],
                    ),
                )
            self.assertEqual(cm.exception.code, 400)
            self.assertNotIn(b"secret private path", cm.exception.read())
            cm.exception.close()
        with self.assertRaises(HTTPError) as cm:
            self.get("/model-cases/" + identifier)
        self.assertEqual(cm.exception.code, 409)
        cm.exception.close()
        b = self.post("/model-cases/prepare", case.example("training"))
        self.assertNotEqual(b["case_id"], identifier)
        self.assertEqual(len(self.get("/model-cases")["cases"]), 2)

    def test_repository_store_rejection_writes_no_model_inputs(self):
        with tempfile.TemporaryDirectory(dir=core.ROOT / "data/raw") as inside:
            http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(Path(inside)))
            Thread(target=http.serve_forever, daemon=True).start()
            try:
                url = f"http://127.0.0.1:{http.server_port}/model-cases/prepare"
                with self.assertRaises(HTTPError) as cm:
                    self.opener.open(
                        Request(
                            url,
                            data=core.encoded(case.example("training")),
                            headers={"Content-Type": "application/json"},
                        ),
                        timeout=20,
                    )
                self.assertEqual(cm.exception.code, 400)
                self.assertIn(b"PRIVATE_STORE_REQUIRED", cm.exception.read())
                cm.exception.close()
                self.assertEqual(list(Path(inside).iterdir()), [])
            finally:
                http.shutdown()
                http.server_close()


if __name__ == "__main__":
    unittest.main()

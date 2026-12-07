"""Development baselines must never fit to later fill outcomes or hide orders."""

import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, maker_development_baseline as baseline


class DevelopmentBaselineTests(unittest.TestCase):
    def setUp(self):
        self.plan = core.strict_json(baseline.PLAN.read_bytes())
        self.pred = core.strict_json(baseline.PREDICTIONS.read_bytes())
        self.source = core.strict_json(baseline.LIFECYCLE.read_bytes())

    def evaluate(self):
        return baseline.evaluate(self.plan, self.pred, self.source)

    def turn_rejection_into_fill(self, identifier):
        for e in self.source["events"]:
            if e["order_id"] != identifier:
                continue
            if e["kind"] == "ack":
                e["accepted"] = True
            if e["kind"] == "terminal":
                e["state"] = "filled"
                e["accFillSz"] = "1"
                time = e["local_ns"] - 5000000
        self.source["events"].append(
            dict(
                kind="fill",
                order_id=identifier,
                local_ns=time,
                trade_id="changed-outcome",
                instId="BTC-USDT-SWAP",
                side="buy",
                fillSz="1",
                fillPx="59999.9",
                fee="-0.01",
                feeCcy="USDT",
                liquidity="M",
                venue_time_ms=1700000000002,
            )
        )
        self.source["events"].sort(key=lambda e: e["local_ns"])

    def test_known_development_prior_and_evaluation_scores(self):
        r = self.evaluate()
        self.assertEqual(r["declared_orders"], 6)
        self.assertEqual(
            (r["development_orders"], r["evaluation_orders"], r["scored_evaluation_orders"]),
            (3, 3, 3),
        )
        self.assertAlmostEqual(float(r["development_prior"]["probability_any_fill"]), 2 / 3)
        self.assertEqual(r["development_prior"]["expected_fill_fraction"], "0.5")
        self.assertAlmostEqual(float(r["scores"]["candidate"]["brier_any_fill"]), 0.41 / 3)
        self.assertAlmostEqual(float(r["scores"]["development_prior"]["brier_any_fill"]), 2 / 9)
        self.assertAlmostEqual(float(r["scores"]["candidate"]["mae_fill_fraction"]), 1.15 / 3)
        self.assertAlmostEqual(
            float(r["scores"]["development_prior"]["mae_fill_fraction"]), 1.25 / 3
        )

    def test_evaluation_label_changes_do_not_change_fitted_prior(self):
        before = self.evaluate()
        self.turn_rejection_into_fill("evaluation-maker-rejected")
        after = self.evaluate()
        self.assertEqual(before["development_prior"], after["development_prior"])
        self.assertNotEqual(before["scores"]["candidate"], after["scores"]["candidate"])
        self.assertLess(float(after["primary_error_reduction_vs_development_prior"]), 0)

    def test_development_labels_are_the_only_training_labels(self):
        self.turn_rejection_into_fill("maker-rejected")
        r = self.evaluate()
        self.assertEqual(float(r["development_prior"]["probability_any_fill"]), 1)
        self.assertAlmostEqual(float(r["development_prior"]["expected_fill_fraction"]), 2.5 / 3)

    def test_fit_function_only_receives_reconciled_prefix(self):
        original = baseline.fit
        seen = []

        def inspect(prefix):
            self.assertTrue(
                all(e["local_ns"] < self.plan["split_local_ns"] for e in prefix["events"])
            )
            self.assertTrue(
                all(not i.startswith("evaluation-") for i in prefix["declared_order_ids"])
            )
            seen.append(len(prefix["declared_order_ids"]))
            return original(prefix)

        with patch.object(baseline, "fit", side_effect=inspect):
            self.evaluate()
        self.assertEqual(seen, [3])

    def test_unique_development_fill_received_late_cannot_train_prior(self):
        for e in self.source["events"]:
            if e["order_id"] == "maker-partial" and e["kind"] == "fill":
                e["local_ns"] += 500000000
        self.source["events"].sort(key=lambda e: e["local_ns"])
        r = self.evaluate()
        self.assertEqual(r["status"], "NOT_SCORABLE_DEVELOPMENT_NOT_CLOSED")
        self.assertIsNone(r["development_prior"])
        self.assertIsNone(r["scores"])
        self.assertEqual(r["scored_evaluation_orders"], 0)

    def test_late_duplicate_adds_no_new_development_information(self):
        before = self.evaluate()
        seen = 0
        for e in self.source["events"]:
            if e["order_id"] == "maker-partial" and e["kind"] == "fill":
                seen += 1
                if seen == 2:
                    e["local_ns"] += 500000000
        self.source["events"].sort(key=lambda e: e["local_ns"])
        after = self.evaluate()
        self.assertEqual(before["development_prior"], after["development_prior"])
        self.assertEqual(before["scores"], after["scores"])

    def test_missing_development_response_at_split_blocks_training(self):
        for e in self.source["events"]:
            if e["order_id"] == "maker-partial" and e["kind"] == "cancel_response":
                e["local_ns"] = 1500000000
        self.source["events"].sort(key=lambda e: e["local_ns"])
        r = self.evaluate()
        self.assertEqual(r["status"], "NOT_SCORABLE_DEVELOPMENT_NOT_CLOSED")
        self.assertIsNone(r["scores"])

    def test_evaluation_prediction_must_be_after_split_not_a_tie(self):
        for timestamp in (self.plan["split_local_ns"] - 1, self.plan["split_local_ns"]):
            p = copy.deepcopy(self.pred)
            p["predictions"][0]["local_prediction_ns"] = timestamp
            with self.assertRaises(ValueError):
                baseline.evaluate(self.plan, p, self.source)

    def test_intent_boundary_tie_is_not_arbitrarily_assigned(self):
        self.plan["split_local_ns"] = 1100000000
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_empty_split_does_not_invent_zero_prior_or_scores(self):
        for split in (0, 3000000000):
            self.plan["split_local_ns"] = split
            r = self.evaluate()
            self.assertEqual(r["status"], "NOT_SCORABLE_EMPTY_SPLIT")
            self.assertIsNone(r["scores"])
            self.assertIsNone(r["development_prior"])

    def test_only_evaluation_forecasts_are_required_and_coverage_is_exact(self):
        self.assertEqual(len(self.pred["predictions"]), 3)
        self.assertEqual(self.evaluate()["scored_evaluation_orders"], 3)
        for rows in (
            self.pred["predictions"][:2],
            self.pred["predictions"]
            + [dict(self.pred["predictions"][0], order_id="maker-partial")],
        ):
            pred = copy.deepcopy(self.pred)
            pred["predictions"] = rows
            with self.assertRaises(ValueError):
                baseline.evaluate(self.plan, pred, self.source)

    def test_missing_lifecycle_evidence_blocks_all_evaluation_scoring(self):
        self.source["events"] = [
            e
            for e in self.source["events"]
            if not (e["order_id"] == "evaluation-maker-filled" and e["kind"] == "ack")
        ]
        r = self.evaluate()
        self.assertEqual(r["status"], "NOT_SCORABLE_INCOMPLETE_LIFECYCLE")
        self.assertIsNone(r["scores"])
        self.assertEqual(r["declared_orders"], 6)

    def test_plan_identity_metric_and_schema_are_fixed(self):
        for key, value in [
            ("schema_version", True),
            ("session_id", "other"),
            ("clock", "venue_time_ms"),
            ("baseline", "best_model"),
            ("primary_metric", "mae_fill_fraction"),
        ]:
            plan = dict(self.plan)
            plan[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                baseline.evaluate(plan, self.pred, self.source)

    def test_rejections_and_every_later_order_remain_in_evaluation(self):
        r = self.evaluate()
        self.assertEqual(len(r["evaluation_diagnostics"]), 3)
        self.assertEqual([row["order_index"] for row in r["evaluation_diagnostics"]], [4, 5, 6])
        self.assertEqual(r["evaluation_diagnostics"][2]["terminal_state"], "rejected")

    def test_declared_split_does_not_authorize_holdout_or_model_claims(self):
        r = self.evaluate()
        for key in (
            "out_of_time_validation_established",
            "split_frozen_before_outcomes_verified",
            "candidate_selected",
            "execution_model_validated",
            "formal_conclusion_authorized",
            "deployment_authorized",
        ):
            self.assertFalse(r[key])
        self.assertEqual(r["new_observations_acquired"], 0)
        encoded = core.encoded(r).decode()
        for private in self.source["declared_order_ids"] + [self.source["session_id"]]:
            self.assertNotIn(private, encoded)

    def test_inputs_not_mutated(self):
        plan, pred, source = (
            copy.deepcopy(self.plan),
            copy.deepcopy(self.pred),
            copy.deepcopy(self.source),
        )
        self.evaluate()
        self.assertEqual((self.plan, self.pred, self.source), (plan, pred, source))


class DevelopmentBaselineArtifactTests(unittest.TestCase):
    def test_roundtrip_and_reindexed_promotion_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            r = baseline.run(baseline.PLAN, baseline.PREDICTIONS, baseline.LIFECYCLE, out)
            self.assertEqual(
                r, baseline.verify(baseline.PLAN, baseline.PREDICTIONS, baseline.LIFECYCLE, out)
            )
            r["out_of_time_validation_established"] = True
            (out / "result.json").write_bytes(core.encoded(r))
            (out / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                )
            )
            with self.assertRaises(ValueError):
                baseline.verify(baseline.PLAN, baseline.PREDICTIONS, baseline.LIFECYCLE, out)

    def test_changed_source_plan_and_rendered_output_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / "plan.json"
            plan.write_bytes(baseline.PLAN.read_bytes())
            out = Path(tmp) / "run"
            baseline.run(plan, baseline.PREDICTIONS, baseline.LIFECYCLE, out)
            p = core.strict_json(plan.read_bytes())
            p["split_local_ns"] += 1
            plan.write_bytes(core.encoded(p))
            with self.assertRaises(ValueError):
                baseline.verify(plan, baseline.PREDICTIONS, baseline.LIFECYCLE, out)
            plan.write_bytes(baseline.PLAN.read_bytes())
            (out / "report.md").write_text("edited")
            with self.assertRaises(ValueError):
                baseline.verify(plan, baseline.PREDICTIONS, baseline.LIFECYCLE, out)

    def test_user_supplied_remains_private_and_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            pred = core.strict_json(baseline.PREDICTIONS.read_bytes())
            source = core.strict_json(baseline.LIFECYCLE.read_bytes())
            pred["evidence_kind"] = source["evidence_kind"] = "user_supplied"
            pp = Path(tmp) / "pred.json"
            sp = Path(tmp) / "source.json"
            pp.write_bytes(core.encoded(pred))
            sp.write_bytes(core.encoded(source))
            with self.assertRaises(ValueError):
                baseline.run(
                    baseline.PLAN, pp, sp, core.ROOT / "reports/not-created-development-prior"
                )
            r = baseline.run(baseline.PLAN, pp, sp, Path(tmp) / "run")
            self.assertEqual(r["status"], "UNVERIFIED_DEVELOPMENT_BASELINE_DIAGNOSTICS")

    def test_sealed_source_and_extra_artifact_files_protected(self):
        with tempfile.TemporaryDirectory() as tmp:
            pp = Path(tmp) / "pred.json"
            pp.write_bytes(baseline.PREDICTIONS.read_bytes())
            (Path(tmp) / "checksums.json").write_text("{}")
            with self.assertRaises(ValueError):
                baseline.run(baseline.PLAN, pp, baseline.LIFECYCLE, Path(tmp) / "nested")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            baseline.run(baseline.PLAN, baseline.PREDICTIONS, baseline.LIFECYCLE, out)
            (out / "extra").write_text("unknown")
            with self.assertRaises(ValueError):
                baseline.verify(baseline.PLAN, baseline.PREDICTIONS, baseline.LIFECYCLE, out)


class DevelopmentBaselineHTTPTests(unittest.TestCase):
    def test_read_only_example_origin_and_bad_source(self):
        from http.server import ThreadingHTTPServer
        from threading import Thread
        from urllib.error import HTTPError
        from urllib.request import Request, build_opener, ProxyHandler
        import json
        from research.bot.server import handler

        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "store"
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(store))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            url = f"http://127.0.0.1:{server.server_port}"
            try:
                with opener.open(url + "/maker-development-baseline", timeout=20) as response:
                    r = json.load(response)
                self.assertEqual(r["scored_evaluation_orders"], 3)
                self.assertFalse(r["out_of_time_validation_established"])
                with opener.open(url + "/maker-development-baseline.html", timeout=20) as response:
                    self.assertIn(b"Development-only fill benchmark", response.read())
                self.assertEqual(list(store.iterdir()), [])
                with self.assertRaises(HTTPError) as error:
                    opener.open(
                        Request(
                            url + "/maker-development-baseline",
                            headers={"Origin": "https://example.com"},
                        )
                    )
                self.assertEqual(error.exception.code, 403)
                error.exception.close()
                with (
                    patch.object(baseline, "example", side_effect=ValueError("private detail")),
                    self.assertRaises(HTTPError) as error,
                ):
                    opener.open(url + "/maker-development-baseline")
                self.assertEqual(error.exception.code, 400)
                self.assertNotIn(b"private detail", error.exception.read())
                error.exception.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

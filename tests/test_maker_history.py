"""Maker reuse diagnostics must preserve failures and never invent independent data."""

import copy
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from research.bot import (
    core,
    maker_case as case,
    maker_economics as bridge,
    maker_history as history,
    maker_intake as intake,
)


class MakerHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Path(self.tmp.name) / "store"
        self.store.mkdir()
        self.bundle = core.strict_json(bridge.EXAMPLE.read_bytes())

    def make(
        self,
        number,
        bundle=None,
        context="Supported maker information hypothesis.",
        prepared=False,
        run=True,
        data=None,
    ):
        identifier = f"{number:032x}"
        b = copy.deepcopy(self.bundle if bundle is None else bundle)
        data = core.encoded(b) if data is None else data
        root = self.store / "maker-intakes" / identifier
        intake.prepare(context, data, root)
        if run:
            intake.execute(root, self.store / "maker-cases" / identifier)
        if not prepared:
            import shutil

            shutil.rmtree(root)
        return identifier

    def audit(self):
        return history.assess(self.store)

    def test_empty_history_is_not_evidence(self):
        r = self.audit()
        self.assertEqual(r["verified_cases"], 0)
        self.assertIsNone(r["independent_replication_count"])
        self.assertFalse(r["statistical_inference_performed"])

    def test_exact_input_reruns_with_changed_context_are_reuse(self):
        a = self.make(1)
        b = self.make(2, context="Another explanation of the same supported hypothesis.")
        r = self.audit()
        self.assertEqual(r["verified_cases"], 2)
        self.assertEqual(r["exact_bundle_reuse_groups"][0]["case_ids"], [a, b])
        self.assertEqual(r["shared_observation_groups"][0]["hypothesis_contexts"], 2)
        self.assertEqual(r["coordinate_overlap"][0]["matching_execution_observation_points"], 5)
        self.assertIsNone(r["independent_replication_count"])

    def test_changed_fees_hurdle_and_sizing_do_not_make_new_outcomes(self):
        self.make(1)
        changed = copy.deepcopy(self.bundle)
        changed["economics"]["scenarios"][0]["maker_fee_bps_charge"] = "2"
        changed["economics"]["minimum_incremental_bps"] = "0.02"
        changed["economics"]["opportunities"][0]["requested_qty_btc"] = "0.5"
        self.make(2, changed)
        r = self.audit()
        self.assertEqual(r["exact_bundle_reuse_groups"], [])
        group = r["shared_observation_groups"][0]
        for key in ("scenario_families", "sizing_intent_sets", "incremental_hurdles"):
            self.assertEqual(group[key], 2)

    def test_quote_features_are_compared_separately_from_reused_execution_data(self):
        self.make(1)
        changed = copy.deepcopy(self.bundle)
        for q in changed["quote_streams"]["leader"]["quotes"]:
            q["bid_usdt"] = str(history.Decimal(q["bid_usdt"]) + history.Decimal("0.01"))
            q["ask_usdt"] = str(history.Decimal(q["ask_usdt"]) + history.Decimal("0.01"))
        self.make(2, changed)
        group = self.audit()["shared_observation_groups"][0]
        self.assertEqual(group["quote_histories"], 2)

    def test_cosmetic_ids_and_numeric_formatting_do_not_hide_execution_reuse(self):
        self.make(1)
        changed = copy.deepcopy(self.bundle)
        for row in changed["economics"]["opportunities"]:
            row["opportunity_id"] = "renamed-" + row["opportunity_id"]
            for event in row["events"]:
                for key in ("price", "quantity_btc"):
                    event[key] = format(history.Decimal(str(event[key])), ".8f")
            row["endpoint_mid_usdt"] = format(history.Decimal(str(row["endpoint_mid_usdt"])), ".8f")
        for stream in changed["quote_streams"].values():
            for q in stream["quotes"]:
                q["quote_id"] = "renamed-" + q["quote_id"]
                q["segment_id"] = "renamed-" + q["segment_id"]
                for key in ("bid_usdt", "ask_usdt"):
                    q[key] = format(history.Decimal(str(q[key])), ".8f")
        self.make(2, changed)
        r = self.audit()
        self.assertEqual(r["exact_bundle_reuse_groups"], [])
        self.assertEqual(len(r["shared_observation_groups"]), 1)
        self.assertEqual(r["shared_observation_groups"][0]["quote_histories"], 1)

    def test_cropped_calendar_is_not_independent_of_shared_points(self):
        self.make(1)
        changed = copy.deepcopy(self.bundle)
        e = changed["economics"]
        e["opportunities"] = e["opportunities"][1:4]
        e["calendar"]["start_ms"] += 1000
        e["calendar"]["end_ms"] -= 1000
        self.make(2, changed)
        r = self.audit()
        self.assertEqual(r["shared_observation_groups"], [])
        self.assertEqual(r["coordinate_overlap"][0]["shared_declared_coordinates"], 3)
        self.assertEqual(r["coordinate_overlap"][0]["matching_declared_endpoint_marks"], 3)

    def test_changed_mark_values_remain_visible_at_shared_coordinates(self):
        self.make(1)
        changed = copy.deepcopy(self.bundle)
        changed["economics"]["opportunities"][0]["endpoint_mid_usdt"] = "110"
        self.make(2, changed)
        pair = self.audit()["coordinate_overlap"][0]
        self.assertEqual(pair["shared_declared_coordinates"], 5)
        self.assertEqual(pair["matching_declared_endpoint_marks"], 4)
        self.assertEqual(pair["differing_declared_endpoint_marks"], 1)
        self.assertEqual(pair["matching_execution_observation_points"], 4)

    def test_missing_marks_are_not_matching_observed_outcomes(self):
        changed = copy.deepcopy(self.bundle)
        for row in changed["economics"]["opportunities"]:
            row["endpoint_mid_usdt"] = None
        self.make(1, changed)
        self.make(2, changed)
        pair = self.audit()["coordinate_overlap"][0]
        self.assertEqual(pair["matching_execution_observation_points"], 5)
        self.assertEqual(pair["jointly_declared_endpoint_marks"], 0)
        self.assertEqual(pair["matching_declared_endpoint_marks"], 0)

    def test_changed_clock_id_is_not_treated_as_proof_of_independence(self):
        self.make(1)
        changed = copy.deepcopy(self.bundle)
        changed["clock_id"] = "other-declared-clock"
        for stream in changed["quote_streams"].values():
            stream["clock_id"] = changed["clock_id"]
        self.make(2, changed)
        r = self.audit()
        self.assertEqual(r["shared_observation_groups"], [])
        self.assertEqual(r["coordinate_overlap"], [])
        self.assertIsNone(r["independent_replication_count"])

    def test_relabeling_evidence_does_not_create_fresh_declared_observations(self):
        self.make(1)
        changed = copy.deepcopy(self.bundle)
        changed["economics"]["evidence_kind"] = "user_supplied_counterfactual"
        self.make(2, changed)
        result = self.audit()
        self.assertEqual(len(result["shared_observation_groups"]), 1)
        self.assertEqual(result["shared_observation_groups"][0]["evidence_classes"], 2)
        self.assertIsNone(result["independent_replication_count"])

    def test_prepared_only_does_not_inspect_outcomes(self):
        self.make(1, prepared=True, run=False)
        with patch.object(history, "fingerprints", side_effect=AssertionError("no outcome access")):
            r = self.audit()
        self.assertEqual(r["prepared_only"], 1)
        self.assertEqual(r["verified_cases"], 0)
        self.assertNotIn("observation_fingerprint", r["attempts"][0])

    def test_matching_intake_and_case_are_one_attempt(self):
        self.make(1, prepared=True)
        r = self.audit()
        self.assertEqual(r["retained_attempt_ids"], 1)
        self.assertEqual(r["verified_cases"], 1)
        self.assertEqual(r["attempts"][0]["intake_state"], "VERIFIED_HEADER_REVIEW")

    def test_partial_case_is_retained_without_fingerprint(self):
        identifier = self.make(1, prepared=True, run=False)
        (self.store / "maker-cases" / identifier).mkdir(parents=True)
        r = self.audit()
        self.assertEqual(r["needs_inspection"], 1)
        self.assertEqual(r["attempts"][0]["case_state"], "INCOMPLETE_RETAINED")
        self.assertNotIn("observation_fingerprint", r["attempts"][0])

    def test_changed_case_report_is_visible_but_not_a_verified_result(self):
        identifier = self.make(1)
        (self.store / "maker-cases" / identifier / "report.html").write_text("edited")
        r = self.audit()
        self.assertEqual(r["verified_cases"], 0)
        self.assertEqual(r["attempts"][0]["case_state"], "INTEGRITY_FAILED")

    def test_case_with_inconsistent_intake_link_is_not_silently_counted(self):
        identifier = self.make(1, prepared=True)
        root = self.store / "maker-intakes" / identifier
        r = core.strict_json((root / "review.json").read_bytes())
        r["minimum_incremental_bps"] = "1"
        (root / "review.json").write_bytes(core.encoded(r))
        (root / "checksums.json").write_bytes(
            core.encoded({n: core.sha(root / n) for n in intake.NAMES})
        )
        result = self.audit()
        self.assertEqual(result["verified_cases"], 0)
        self.assertEqual(result["attempts"][0]["case_state"], "VERIFIED_CASE_INTAKE_LINK_FAILED")

    def test_symlink_attempt_is_visible_and_root_alias_rejected(self):
        identifier = self.make(1)
        (self.store / "maker-cases" / ("b" * 32)).symlink_to(
            self.store / "maker-cases" / identifier, target_is_directory=True
        )
        r = self.audit()
        self.assertEqual(r["needs_inspection"], 1)
        self.assertEqual(r["verified_cases"], 1)
        alias = Path(self.tmp.name) / "alias"
        alias.symlink_to(self.store, target_is_directory=True)
        with self.assertRaises(ValueError):
            history.assess(alias)

    def test_limits_block_instead_of_truncating(self):
        self.make(1)
        self.make(2)
        for name in ("MAX_ATTEMPTS", "MAX_CASES", "MAX_POINTS", "MAX_COMPARISONS"):
            with (
                self.subTest(name=name),
                patch.object(history, name, 0),
                self.assertRaises(ValueError),
            ):
                self.audit()

    def test_new_attempt_during_snapshot_blocks_an_incomplete_inventory(self):
        self.make(1)
        original = history.overlap

        def change(series):
            r = original(series)
            (self.store / "maker-cases" / ("c" * 32)).mkdir()
            return r

        with patch.object(history, "overlap", side_effect=change), self.assertRaises(ValueError):
            self.audit()

    def test_audit_does_not_modify_sources_or_export_per_point_values(self):
        identifier = self.make(1, prepared=True)
        root = self.store / "maker-cases" / identifier
        before = case.inventory(root)
        r = self.audit()
        self.assertEqual(case.inventory(root), before)
        encoded = core.encoded(r).decode()
        for private in ('"events":', '"endpoint_mid_usdt":', '"_points":'):
            self.assertNotIn(private, encoded)
        self.assertFalse(r["deployment_authorized"])
        self.assertEqual(r["new_observations_acquired"], 0)
        md, html = history.render(r)
        self.assertIn("not independent replications", md)
        self.assertIn("Local maker research history", html)

    def test_http_audit_and_origin_boundary(self):
        from research.bot.server import handler

        self.make(1)
        self.make(2)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        opener = build_opener(ProxyHandler({}))
        url = f"http://127.0.0.1:{server.server_port}"
        try:
            with opener.open(url + "/maker-history", timeout=20) as response:
                r = json.load(response)
            self.assertEqual(len(r["shared_observation_groups"]), 1)
            with opener.open(url + "/maker-history.html", timeout=20) as response:
                self.assertIn(b"Local maker research history", response.read())
            with self.assertRaises(HTTPError) as error:
                opener.open(
                    Request(url + "/maker-history", headers={"Origin": "https://example.com"})
                )
            self.assertEqual(error.exception.code, 403)
            error.exception.close()
            with patch.object(history, "MAX_ATTEMPTS", 0), self.assertRaises(HTTPError) as error:
                opener.open(url + "/maker-history")
            self.assertEqual(error.exception.code, 400)
            error.exception.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

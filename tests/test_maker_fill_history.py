"""Retained fill labels do not become independent observations under new case IDs."""

import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, maker_fill_case as case, maker_fill_history as history


class FillHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Path(self.tmp.name)
        self.inputs = self.store / history.PARENTS[0]
        self.results = self.store / history.PARENTS[1]
        self.inputs.mkdir()
        self.results.mkdir()
        self.bodies = case.example_inputs()

    def create(self, n, bodies=None, run=True, context="Fill prediction comparison."):
        id = f"{n:032x}"
        case.prepare(context, bodies or self.bodies, self.inputs / id)
        if run:
            case.execute(self.inputs / id, self.results / id)
        return id

    def changed(self, bodies, key, change):
        value = core.strict_json(bodies[key])
        change(value)
        bodies[key] = core.encoded(value)

    def reindex(self, folder):
        (folder / "checksums.json").write_bytes(
            core.encoded(
                {p.name: core.sha(p) for p in folder.iterdir() if p.name != "checksums.json"}
            )
        )

    def test_empty_store_has_no_invented_replication_count(self):
        r = history.assess(self.store)
        self.assertEqual(r["retained_attempts"], 0)
        self.assertIsNone(r["independent_replication_count"])
        self.assertFalse(r["pooled_inference_performed"])

    def test_repeated_evidence_changed_forecasts_and_context_remain_reuse(self):
        a = self.create(1)
        bodies = copy.deepcopy(self.bodies)
        self.changed(
            bodies, "predictions", lambda p: p["predictions"][0].update(probability_any_fill="0.8")
        )
        b = self.create(2, bodies, context="Different candidate and context.")
        r = history.assess(self.store)
        self.assertEqual(r["verified_results"], 2)
        self.assertEqual(r["exact_lifecycle_groups"][0]["case_ids"], [a, b])
        self.assertEqual(r["normalized_content_groups"][0]["case_ids"], [a, b])
        self.assertEqual(r["overlap_pairs"][0]["matching_declared_outcome_records"], 6)
        self.assertEqual(r["cross_role_pair_count"], 0)
        self.assertFalse(r["cross_study_selection_corrected"])

    def test_changed_split_exposes_cross_role_reuse_without_chronology_claim(self):
        a = self.create(1)
        bodies = copy.deepcopy(self.bodies)
        self.changed(bodies, "split", lambda p: p.update(split_local_ns=2080000000))
        self.changed(
            bodies,
            "plan",
            lambda p: p.update(calendar_start_ns=2085000000, calendar_end_ns=2285000000),
        )
        self.changed(bodies, "predictions", lambda p: p.update(predictions=p["predictions"][1:]))
        b = self.create(2, bodies)
        r = history.assess(self.store)
        pair = r["overlap_pairs"][0]
        self.assertEqual(pair["case_ids"], [a, b])
        self.assertEqual(pair["cross_role_matching_records"], 1)
        self.assertEqual(pair["matching_records_by_declared_role"]["evaluation_vs_development"], 1)
        self.assertEqual(r["cross_role_pair_count"], 1)
        self.assertEqual(len(r["normalized_content_groups"]), 1)
        self.assertFalse(r["formal_conclusion_authorized"])

    def test_cropped_source_still_exposes_shared_declared_observations(self):
        self.create(1)
        bodies = copy.deepcopy(self.bodies)
        kept = {"maker-filled", "evaluation-maker-filled"}
        self.changed(
            bodies,
            "lifecycle",
            lambda s: s.update(
                declared_order_ids=[i for i in s["declared_order_ids"] if i in kept],
                events=[e for e in s["events"] if e["order_id"] in kept],
            ),
        )
        self.changed(bodies, "predictions", lambda p: p.update(predictions=[p["predictions"][1]]))
        self.create(2, bodies)
        r = history.assess(self.store)
        self.assertEqual(r["normalized_content_groups"], [])
        self.assertEqual(r["overlap_pairs"][0]["shared_declared_coordinates"], 2)
        self.assertEqual(r["overlap_pairs"][0]["matching_declared_outcome_records"], 2)

    def renamed(self, change_session=False):
        bodies = copy.deepcopy(self.bodies)
        source = core.strict_json(bodies["lifecycle"])
        names = {id: f"renamed-{i}" for i, id in enumerate(source["declared_order_ids"])}
        source["declared_order_ids"] = [names[id] for id in source["declared_order_ids"]]
        for e in source["events"]:
            e["order_id"] = names[e["order_id"]]
            for key in ("trade_id", "request_id"):
                if key in e:
                    e[key] = "new-" + e[key]
            for key in ("sz", "px", "accFillSz", "fillSz", "fillPx", "fee"):
                if key in e:
                    e[key] += "0" if "." in e[key] else ".0"
        for key in ("ctVal", "ctMult", "lotSz", "tickSz"):
            source["instrument_metadata"][key] += (
                "0" if "." in source["instrument_metadata"][key] else ".0"
            )
        bodies["lifecycle"] = core.encoded(source)
        self.changed(
            bodies,
            "predictions",
            lambda p: [v.update(order_id=names[v["order_id"]]) for v in p["predictions"]],
        )
        if change_session:
            for key in case.KEYS:
                self.changed(bodies, key, lambda p: p.update(session_id="renamed-session"))
        return bodies

    def test_renamed_ids_and_numeric_formatting_do_not_create_fresh_labels(self):
        self.create(1)
        self.create(2, self.renamed())
        r = history.assess(self.store)
        self.assertEqual(r["exact_lifecycle_groups"], [])
        self.assertEqual(len(r["normalized_content_groups"]), 1)
        self.assertEqual(r["overlap_pairs"][0]["matching_declared_outcome_records"], 6)

    def test_renamed_session_can_match_whole_content_but_not_coordinates(self):
        self.create(1)
        self.create(2, self.renamed(change_session=True))
        r = history.assess(self.store)
        self.assertEqual(len(r["normalized_content_groups"]), 1)
        self.assertEqual(r["overlap_pairs"], [])
        self.assertIsNone(r["independent_replication_count"])

    def test_duplicate_notifications_and_changed_intent_quantity_are_not_new_outcomes(self):
        self.create(1)
        bodies = copy.deepcopy(self.bodies)

        def change(source):
            seen = set()
            rows = []
            for e in source["events"]:
                if e["kind"] == "fill":
                    key = (e["order_id"], e["trade_id"])
                    if key in seen:
                        continue
                    seen.add(key)
                if e["kind"] == "intent" and e["order_id"] == "evaluation-maker-partial":
                    e["sz"] = "4"
                rows.append(e)
            source["events"] = rows

        self.changed(bodies, "lifecycle", change)
        self.create(2, bodies)
        r = history.assess(self.store)
        self.assertEqual(len(r["normalized_content_groups"]), 1)
        self.assertEqual(r["overlap_pairs"][0]["matching_declared_outcome_records"], 6)

    def test_changed_fill_payload_is_visible_as_a_different_declared_outcome(self):
        self.create(1)
        bodies = copy.deepcopy(self.bodies)
        self.changed(
            bodies,
            "lifecycle",
            lambda s: [
                e.update(fillPx="60001.3")
                for e in s["events"]
                if e["kind"] == "fill" and e["order_id"] == "evaluation-maker-filled"
            ],
        )
        self.create(2, bodies)
        r = history.assess(self.store)
        pair = r["overlap_pairs"][0]
        self.assertEqual(pair["differing_outcome_multiset_coordinates"], 1)
        self.assertEqual(pair["matching_declared_outcome_records"], 5)
        self.assertEqual(r["normalized_content_groups"], [])

    def test_multiple_identical_fills_preserve_multiplicity(self):
        self.create(1)
        bodies = copy.deepcopy(self.bodies)

        def change(s):
            first = None
            for e in s["events"]:
                if e["kind"] == "fill" and e["order_id"] == "maker-partial":
                    e.update(fillSz="0.5", fee="-0.005")
                    first = e
            s["events"].append(
                dict(first, trade_id="another-real-fill", local_ns=first["local_ns"] + 1)
            )
            s["events"].sort(key=lambda e: e["local_ns"])

        self.changed(bodies, "lifecycle", change)
        self.create(2, bodies)
        r = history.assess(self.store)
        self.assertEqual(r["normalized_content_groups"], [])
        self.assertEqual(r["overlap_pairs"][0]["matching_declared_outcome_records"], 5)

    def test_same_coordinate_orders_are_not_overwritten_or_overcounted(self):
        self.create(1)
        bodies = copy.deepcopy(self.bodies)
        source = core.strict_json(bodies["lifecycle"])
        source["declared_order_ids"].append("another-partial")
        source["events"].extend(
            dict(e, order_id="another-partial")
            for e in list(source["events"])
            if e["order_id"] == "evaluation-maker-partial"
        )
        source["events"].sort(key=lambda e: e["local_ns"])
        bodies["lifecycle"] = core.encoded(source)
        self.changed(
            bodies,
            "predictions",
            lambda p: p["predictions"].append(
                dict(p["predictions"][0], order_id="another-partial")
            ),
        )
        self.create(2, bodies)
        r = history.assess(self.store)
        pair = r["overlap_pairs"][0]
        self.assertEqual(pair["shared_declared_coordinates"], 6)
        self.assertEqual(pair["matching_declared_outcome_records"], 6)
        self.assertEqual(pair["differing_outcome_multiset_coordinates"], 1)

    def test_changed_evidence_label_does_not_become_new_observations(self):
        self.create(1)
        bodies = copy.deepcopy(self.bodies)
        for key in ("lifecycle", "predictions"):
            self.changed(bodies, key, lambda v: v.update(evidence_kind="user_supplied"))
        self.create(2, bodies)
        r = history.assess(self.store)
        self.assertEqual(r["exact_lifecycle_groups"], [])
        self.assertEqual(len(r["normalized_content_groups"]), 1)
        self.assertEqual(r["overlap_pairs"][0]["matching_declared_outcome_records"], 6)

    def test_declared_role_warning_is_not_proof_that_a_prior_was_trained(self):
        self.create(1)
        bodies = copy.deepcopy(self.bodies)
        self.changed(bodies, "split", lambda v: v.update(split_local_ns=500000000))
        self.create(2, bodies)
        r = history.assess(self.store)
        row = r["attempts"][1]
        self.assertEqual(row["disposition"], "NOT_SCORABLE")
        self.assertFalse(row["development_prior_fitted"])
        self.assertEqual(row["scored_evaluation_orders"], 0)
        self.assertEqual(r["overlap_pairs"][0]["cross_role_matching_records"], 3)

    def test_prepared_and_failed_cases_do_not_supply_observation_fingerprints(self):
        self.create(1, run=False)
        id = self.create(2, run=False)
        (self.results / id).mkdir()
        (self.results / id / "request.json").write_text("{}")
        with patch.object(
            history, "fingerprints", side_effect=AssertionError("no outcome fingerprints")
        ):
            r = history.assess(self.store)
        self.assertEqual(r["prepared_only"], 1)
        self.assertEqual(r["needs_inspection"], 1)
        self.assertEqual(r["fingerprinted_cases"], 0)
        self.assertEqual(r["normalized_content_groups"], [])

    def test_unreconciled_result_stays_visible_without_fingerprints(self):
        bodies = copy.deepcopy(self.bodies)
        self.changed(
            bodies,
            "lifecycle",
            lambda s: s.update(
                events=[
                    e
                    for e in s["events"]
                    if not (e["order_id"] == "evaluation-maker-filled" and e["kind"] == "ack")
                ]
            ),
        )
        self.create(1, bodies)
        r = history.assess(self.store)
        self.assertEqual(r["verified_results"], 1)
        self.assertEqual(r["fingerprinted_cases"], 0)
        self.assertEqual(r["attempts"][0]["state"], "VERIFIED_UNRECONCILED_NO_FINGERPRINTS")

    def test_tampered_reindexed_result_cannot_supply_reuse_evidence(self):
        id = self.create(1)
        root = self.results / id
        r = core.strict_json((root / "result.json").read_bytes())
        r["deployment_authorized"] = True
        (root / "result.json").write_bytes(core.encoded(r))
        self.reindex(root)
        r = history.assess(self.store)
        self.assertEqual(r["needs_inspection"], 1)
        self.assertEqual(r["fingerprinted_cases"], 0)

    def test_symlink_attempts_not_followed_and_parent_symlinks_block(self):
        (self.inputs / f"{1:032x}").symlink_to(self.store, target_is_directory=True)
        with patch.object(case, "read", side_effect=AssertionError("must not read symlink")):
            r = history.assess(self.store)
        self.assertEqual(r["needs_inspection"], 1)
        self.results.rmdir()
        self.results.symlink_to(self.inputs, target_is_directory=True)
        with self.assertRaises(ValueError):
            history.assess(self.store)

    def test_audit_budgets_fail_instead_of_silently_dropping_cases(self):
        self.create(1)
        self.create(2)
        for setting in ("MAX_BYTES", "MAX_ATTEMPTS", "MAX_CASES", "MAX_POINTS", "MAX_MATCHES"):
            with (
                self.subTest(setting=setting),
                patch.object(history, setting, 0),
                self.assertRaises(ValueError),
            ):
                history.assess(self.store)

    def test_changing_inputs_during_audit_blocks_the_whole_snapshot(self):
        id = self.create(1)
        original = history.fingerprints

        def change(*args):
            result = original(*args)
            path = self.inputs / id / "lifecycle.json"
            path.write_bytes(path.read_bytes() + b" ")
            return result

        with (
            patch.object(history, "fingerprints", side_effect=change),
            self.assertRaises(ValueError),
        ):
            history.assess(self.store)

    def test_no_mutation_no_private_identifiers_and_no_advancement(self):
        self.create(1, context="<script>private hypothesis</script>")
        before = {
            p: (p.read_bytes(), p.stat().st_mtime_ns) if p.is_file() else None
            for p in self.store.rglob("*")
        }
        r = history.assess(self.store)
        self.assertEqual(
            before,
            {
                p: (p.read_bytes(), p.stat().st_mtime_ns) if p.is_file() else None
                for p in self.store.rglob("*")
            },
        )
        encoded = core.encoded(r).decode()
        source = core.strict_json(self.bodies["lifecycle"])
        for private in source["declared_order_ids"] + [source["session_id"], "private hypothesis"]:
            self.assertNotIn(private, encoded)
        for flag in (
            "pooled_inference_performed",
            "cross_study_selection_corrected",
            "formal_conclusion_authorized",
            "candidate_selected",
            "deployment_authorized",
        ):
            self.assertFalse(r[flag])
        self.assertEqual(r["orders_submitted"], 0)
        self.assertIn("Independent replication: unknown", history.render(r)[0])


class FillHistoryHTTPTests(unittest.TestCase):
    def setUp(self):
        from http.server import ThreadingHTTPServer
        from threading import Thread
        from urllib.request import build_opener, ProxyHandler
        from research.bot.server import handler

        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name) / "store"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.store))
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.cleanup)
        self.opener = build_opener(ProxyHandler({}))
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        for name in history.PARENTS:
            (self.store / name).mkdir()
        for n in (1, 2):
            intake = self.store / history.PARENTS[0] / f"{n:032x}"
            result = self.store / history.PARENTS[1] / f"{n:032x}"
            case.prepare("Repeated synthetic inputs.", case.example_inputs(), intake)
            case.execute(intake, result)

    def cleanup(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.tmp.cleanup()

    def get(self, path, headers=None):
        from urllib.request import Request

        return self.opener.open(Request(self.url + path, headers=headers or {}), timeout=20)

    def test_readonly_history_and_html_leave_inputs_unchanged(self):
        import json

        before = {p: p.read_bytes() if p.is_file() else None for p in self.store.rglob("*")}
        with self.get("/fill-validation-history") as response:
            r = json.load(response)
        self.assertEqual(r["verified_results"], 2)
        self.assertEqual(len(r["normalized_content_groups"]), 1)
        with self.get("/fill-validation-history.html") as response:
            self.assertIn(b"Independent replication: unknown", response.read())
        self.assertEqual(
            before, {p: p.read_bytes() if p.is_file() else None for p in self.store.rglob("*")}
        )

    def test_origin_guard_and_no_arbitrary_paths(self):
        from urllib.error import HTTPError

        for path, headers, code in [
            ("/fill-validation-history", {"Origin": "https://example.com"}, 403),
            ("/fill-validation-history?path=/tmp", {}, 404),
        ]:
            with self.assertRaises(HTTPError) as error:
                self.get(path, headers)
            self.assertEqual(error.exception.code, code)
            error.exception.close()

    def test_corrupt_or_over_budget_audit_error_is_sanitized(self):
        from urllib.error import HTTPError

        with (
            patch.object(history, "assess", side_effect=ValueError("private file value")),
            self.assertRaises(HTTPError) as error,
        ):
            self.get("/fill-validation-history")
        self.assertEqual(error.exception.code, 400)
        self.assertNotIn(b"private file value", error.exception.read())
        error.exception.close()

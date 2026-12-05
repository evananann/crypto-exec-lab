"""Explicit missing-state actions, unchanged information coverage and draft lineage."""

import copy
from decimal import Decimal, localcontext
from http.server import ThreadingHTTPServer
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import json

from research.bot import (
    core,
    maker_development as development,
    maker_proposal as proposal,
    maker_shadow as shadow,
)
from research.bot.server import handler

RULE = development.reference_rule()


def fresh(value="0"):
    return proposal.Feature(True, Decimal(value))


def missing(role="local"):
    return proposal.Feature(False, None, (role + ":end:STALE_QUOTE",))


def reindex(folder):
    (folder / "checksums.json").write_bytes(
        core.encoded({p.name: core.sha(p) for p in folder.iterdir() if p.name != "checksums.json"})
    )


class FallbackRuleTests(unittest.TestCase):
    def test_both_available_use_original_cross_venue_rule(self):
        result = proposal.decide(fresh("-.5"), fresh("-2.5"), "bid", RULE)
        self.assertEqual(result["mode"], "CROSS_VENUE_AVAILABLE")
        self.assertEqual(result["local_action"], "KEEP")
        self.assertEqual(result["candidate_action"], "CANCEL")
        self.assertEqual(Decimal(result["candidate_score_bps"]), Decimal("1.5"))

    def test_local_missing_requests_same_cancellation_for_both(self):
        for leader in (missing("leader"), fresh("-50"), fresh("50")):
            r = proposal.decide(missing(), leader, "bid", RULE)
            self.assertEqual(r["mode"], "LOCAL_RISK_CANCEL")
            self.assertEqual(r["local_action"], "CANCEL")
            self.assertEqual(r["candidate_action"], "CANCEL")
            self.assertIsNone(r["local_score_bps"])
            self.assertIsNone(r["candidate_score_bps"])

    def test_leader_missing_copies_local_without_imputing_zero(self):
        for value in ("-2", "0", "2"):
            r = proposal.decide(fresh(value), missing("leader"), "bid", RULE)
            self.assertEqual(r["mode"], "LEADER_FALLBACK_TO_LOCAL")
            self.assertEqual(r["candidate_action"], r["local_action"])
            self.assertEqual(r["candidate_score_bps"], r["local_score_bps"])
        self.assertIsNone(missing("leader").record()["return_bps"])

    def test_baseline_is_invariant_to_leader_data(self):
        actions = [
            proposal.decide(fresh("-.5"), leader, "bid", RULE)["local_action"]
            for leader in (missing("leader"), fresh("-100"), fresh("100"))
        ]
        self.assertEqual(actions, ["KEEP"] * 3)

    def test_actual_zero_remains_distinct_from_unavailable(self):
        r = proposal.decide(fresh(), fresh(), "bid", RULE)
        self.assertEqual(r["local_action"], "KEEP")
        self.assertEqual(r["mode"], "CROSS_VENUE_AVAILABLE")
        self.assertEqual(fresh().record()["return_bps"], "0")
        with self.assertRaises(ValueError):
            proposal.Feature(False, Decimal(0), ("stale",))

    def test_ask_direction_is_opposite_bid(self):
        self.assertEqual(
            proposal.decide(fresh("2"), fresh("2"), "ask", RULE)["local_action"], "CANCEL"
        )
        self.assertEqual(
            proposal.decide(fresh("2"), fresh("2"), "bid", RULE)["local_action"], "KEEP"
        )

    def test_threshold_equality_cancels(self):
        self.assertEqual(
            proposal.decide(fresh("-1"), fresh("-1"), "bid", RULE)["local_action"], "CANCEL"
        )

    def test_invalid_state_does_not_turn_into_a_risk_cancellation(self):
        for args in [
            (1, Decimal(0), ()),
            (True, None, ()),
            (False, None, ()),
            (True, Decimal("NaN"), ()),
            (True, Decimal("Infinity"), ()),
            (True, Decimal(0), ("stale",)),
            (False, None, []),
            (False, None, (None,)),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                proposal.Feature(*args)
        with self.assertRaises(ValueError):
            proposal.decide(fresh(), fresh(), "unknown", RULE)

    def test_decimal_context_does_not_change_decisions(self):
        a, b = fresh("-.12345678901234567890123456789"), fresh("-2.345678901234567890123456789")
        expected = proposal.decide(a, b, "bid", RULE)
        with localcontext() as ctx:
            ctx.prec = 3
            self.assertEqual(proposal.decide(a, b, "bid", RULE), expected)

    def test_always_keep_control_never_uses_feature_availability(self):
        for a, b in (
            (fresh(), fresh()),
            (missing(), fresh()),
            (fresh(), missing("leader")),
            (missing(), missing("leader")),
        ):
            self.assertEqual(proposal.decide(a, b, "bid", RULE)["always_keep_action"], "KEEP")


class ProposalManifestTests(unittest.TestCase):
    def test_exact_parent_and_no_parameters_changed(self):
        spec, rule = proposal.specification()
        self.assertEqual(rule, RULE)
        self.assertEqual(spec["parameter_changes"], {})
        self.assertEqual(spec["status"], "DRAFT_NOT_REGISTERED")
        self.assertFalse(spec["orders_authorized"])

    def test_edited_parent_controls_parameters_and_permissions_are_rejected(self):
        original = core.strict_json(proposal.SPEC.read_bytes())
        changes = [
            ("parent_recipe_sha256", "0" * 64),
            ("parent_failure_sha256", "0" * 64),
            ("controls", ["ALWAYS_KEEP"]),
            ("parameter_changes", {"max_quote_age_ms": 235}),
            ("orders_authorized", True),
            ("collection_authorized", True),
            ("version", True),
            ("status", "REGISTERED"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "proposal.json"
            for key, value in changes:
                b = copy.deepcopy(original)
                b[key] = value
                path.write_bytes(core.encoded(b))
                with (
                    self.subTest(key=key),
                    patch.object(proposal, "SPEC", path),
                    self.assertRaises(ValueError),
                ):
                    proposal.specification()

    def test_unknown_behavior_is_rejected(self):
        b = core.strict_json(proposal.SPEC.read_bytes())
        b["behavior"]["leader_unavailable"] = "KEEP"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "proposal.json"
            path.write_bytes(core.encoded(b))
            with patch.object(proposal, "SPEC", path), self.assertRaises(ValueError):
                proposal.specification()


class ProposalAuditTests(unittest.TestCase):
    def test_source_action_completeness_does_not_change_feature_coverage(self):
        r = proposal.published()
        self.assertEqual(r["total_opportunities"], 780)
        self.assertEqual(r["jointly_available_features"], 150)
        self.assertEqual(sum(s["modes"]["LOCAL_RISK_CANCEL"] for s in r["sessions"].values()), 544)
        self.assertEqual(
            sum(s["modes"]["LEADER_FALLBACK_TO_LOCAL"] for s in r["sessions"].values()), 86
        )
        for s in r["sessions"].values():
            self.assertEqual(sum(s["modes"].values()), s["total_opportunities"])
            self.assertEqual(s["defined_action_pairs"], s["total_opportunities"])
            self.assertEqual(s["modes"]["CROSS_VENUE_AVAILABLE"], s["jointly_available_features"])

    def test_complete_actions_never_authorize_advancement(self):
        r = proposal.published()
        self.assertEqual(r["registration_status"], "DRAFT_NOT_REGISTERED")
        self.assertEqual(r["parent_readiness_decision"], "BLOCKED_FEATURE_COVERAGE")
        self.assertIsNone(r["economic_result"])
        for key in (
            "economic_value_established",
            "information_quality_improved",
            "candidate_selected_for_forward_evaluation",
            "formal_conclusion_authorized",
            "deployment_authorized",
            "models_fitted",
        ):
            self.assertIs(r[key], False)
        self.assertEqual(r["orders_submitted"], 0)
        self.assertEqual(r["independent_replication_increment"], 0)

    def test_available_branches_preserve_parent_formula_on_every_source_row(self):
        _, rows = proposal.calculate(shadow.PUBLICATION / "run")
        n = 0
        for day in shadow.DAYS:
            parent = [
                core.strict_json(line)
                for line in (shadow.PUBLICATION / "run" / (day + ".jsonl"))
                .read_bytes()
                .splitlines()
            ]
            for before, after in zip(parent, rows[day]):
                if before["status"] == "AVAILABLE":
                    n += 1
                    self.assertEqual(after["local_action"], before["local_action"])
                    self.assertEqual(after["candidate_action"], before["candidate_action"])
                if after["mode"] == "LEADER_FALLBACK_TO_LOCAL":
                    self.assertEqual(after["local_action"], after["candidate_action"])
        self.assertEqual(n, 150)

    def test_relocated_exact_parent_has_identical_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "parent"
            shutil.copytree(shadow.PUBLICATION / "run", source)
            a, b = Path(tmp) / "one", Path(tmp) / "two"
            proposal.run(a)
            proposal.run(b, source)
            self.assertEqual(
                (a / "checksums.json").read_bytes(), (b / "checksums.json").read_bytes()
            )
            self.assertEqual(proposal.published(a), proposal.published(b))

    def test_parent_must_be_byte_equivalent_even_if_inventory_is_semantically_equal(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "parent"
            shutil.copytree(shadow.PUBLICATION / "run", source)
            path = source / "checksums.json"
            path.write_bytes(path.read_bytes() + b" ")
            shadow.published(source)
            with self.assertRaises(ValueError):
                proposal.calculate(source)

    def test_reindexed_child_actions_and_summary_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            proposal.run(out)
            path = out / (shadow.DAYS[0] + ".jsonl")
            original = path.read_bytes()
            rows = [json.loads(line) for line in original.splitlines()]
            rows[0]["candidate_action"] = "INVALID"
            path.write_bytes(b"".join(json.dumps(row).encode() + b"\n" for row in rows))
            reindex(out)
            with self.assertRaises(ValueError):
                proposal.published(out)
            path.write_bytes(original)
            path = out / "result.json"
            value = core.strict_json(path.read_bytes())
            value["information_quality_improved"] = True
            path.write_bytes(core.encoded(value))
            reindex(out)
            with self.assertRaises(ValueError):
                proposal.published(out)

    def test_corrupt_parent_is_blocked_instead_of_generating_default_actions(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "parent"
            shutil.copytree(shadow.PUBLICATION / "run", source)
            path = source / (shadow.DAYS[0] + ".jsonl")
            path.write_text("{}\n")
            reindex(source)
            out = Path(tmp) / "run"
            with self.assertRaises((ValueError, KeyError)):
                proposal.run(out, source)
            self.assertTrue((out / "started.json").exists())
            self.assertFalse((out / "result.json").exists())

    def test_local_endpoint_is_read_only_and_rejects_failed_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(Path(tmp) / "store"))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/maker-proposal"
                with urlopen(url, timeout=10) as response:
                    self.assertEqual(
                        json.load(response)["registration_status"], "DRAFT_NOT_REGISTERED"
                    )
                with patch.object(proposal, "published", side_effect=ValueError("altered")):
                    with self.assertRaises(HTTPError) as error:
                        urlopen(url, timeout=10)
                    self.assertEqual(error.exception.code, 400)
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(url, headers={"Origin": "https://example.com"}), timeout=10)
                self.assertEqual(error.exception.code, 403)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()


if __name__ == "__main__":
    unittest.main()

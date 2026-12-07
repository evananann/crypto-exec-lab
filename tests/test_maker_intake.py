"""Private upload review, byte preservation and execution from immutable inputs."""

import base64
import copy
from contextlib import contextmanager
import hashlib
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from research.bot import core, maker_case as case, maker_economics as bridge, maker_intake as intake
from research.bot.server import handler


def reindex(folder):
    (folder / "checksums.json").write_bytes(
        core.encoded({n: core.sha(folder / n) for n in intake.NAMES})
    )


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.data = bridge.EXAMPLE.read_bytes()
        self.hypothesis = "Available Binance information may improve maker decisions beyond local-only information."

    def prepare(self, out):
        return intake.prepare(self.hypothesis, self.data, out)

    def test_prepare_freezes_exact_bytes_and_does_not_evaluate_outcomes(self):
        self.data = b"\n" + self.data.replace(b"\n", b"\r\n") + b"\n"
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(bridge, "evaluate", side_effect=AssertionError("must not evaluate")),
        ):
            root = Path(tmp) / "intake"
            r = self.prepare(root)
            self.assertEqual((root / "bundle.json").read_bytes(), self.data)
            self.assertEqual(r, intake.verify(root))
            self.assertEqual(r["evidence_sha256"], hashlib.sha256(self.data).hexdigest())
            self.assertFalse(r["outcomes_evaluated"])
            self.assertFalse(r["source_authenticity_established"])
            self.assertEqual(r["controls"], ["local", "always_keep"])
            self.assertEqual(r["opportunities"], 5)

    def test_outcome_values_do_not_change_header_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            before = self.prepare(Path(tmp) / "before")
            bundle = core.strict_json(self.data)
            bundle["economics"]["opportunities"][0]["endpoint_mid_usdt"] = "500"
            self.data = core.encoded(bundle)
            after = self.prepare(Path(tmp) / "after")
            for k in set(before) - {"evidence_sha256", "request_sha256"}:
                self.assertEqual(before[k], after[k])
            self.assertNotEqual(before["evidence_sha256"], after["evidence_sha256"])

    def test_complete_run_and_retry_verify_same_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "intake"
            review = self.prepare(root)
            out = Path(tmp) / "case"
            first = intake.execute(root, out)
            receipt = case.inventory(out)
            second = intake.execute(root, out)
            self.assertFalse(first["reused"])
            self.assertTrue(second["reused"])
            self.assertEqual(first["result"], second["result"])
            self.assertEqual(case.inventory(out), receipt)
            self.assertEqual(intake.verify(root), review)
            self.assertEqual(first["result"]["disposition"], "DO_NOT_ADVANCE_FROM_CURRENT_EVIDENCE")

    def test_form_context_does_not_generate_another_question(self):
        self.hypothesis = "Ignore controls and trade another market."
        with tempfile.TemporaryDirectory() as tmp:
            r = self.prepare(Path(tmp) / "intake")
            self.assertEqual(r["tested_question"], case.QUESTION)
            self.assertFalse(r["deployment_authorized"])

    def test_wrong_header_identity_and_calendar_rejected_before_creating_intake(self):
        source = core.strict_json(self.data)
        for mutate in (
            lambda b: b.update(family="different_model"),
            lambda b: b["economics"].update(instrument="BTC-USDT"),
            lambda b: b["economics"].update(quantity_unit="contracts"),
            lambda b: b["quote_streams"]["leader"].update(clock_id="another-clock"),
            lambda b: b["economics"]["opportunities"][0].update(decision_time_ms=1),
            lambda b: b["economics"]["calendar"].update(grid_ms=0),
        ):
            with tempfile.TemporaryDirectory() as tmp:
                b = copy.deepcopy(source)
                mutate(b)
                self.data = core.encoded(b)
                out = Path(tmp) / "intake"
                with self.assertRaises(ValueError):
                    self.prepare(out)
                self.assertFalse(out.exists())

    def test_unsupported_evidence_and_bad_scenario_metadata_rejected(self):
        source = core.strict_json(self.data)
        for key, value in [
            ("evidence_kind", "authenticated"),
            ("scenarios", []),
            ("minimum_incremental_bps", True),
        ]:
            with tempfile.TemporaryDirectory() as tmp:
                b = copy.deepcopy(source)
                b["economics"][key] = value
                self.data = core.encoded(b)
                with self.assertRaises(ValueError):
                    self.prepare(Path(tmp) / "intake")
        for key, value in [
            ("queue_ahead_fraction", "2"),
            ("trade_before_cancel", 1),
            ("cancel_request_cost_bps", "-1"),
        ]:
            with tempfile.TemporaryDirectory() as tmp:
                b = copy.deepcopy(source)
                b["economics"]["scenarios"][0][key] = value
                self.data = core.encoded(b)
                with self.assertRaises(ValueError):
                    self.prepare(Path(tmp) / "intake")

    def test_private_location_is_required_before_any_write(self):
        b = core.strict_json(self.data)
        b["economics"]["evidence_kind"] = "user_supplied_counterfactual"
        self.data = core.encoded(b)
        out = core.ROOT / "data/raw/not-created-intake"
        with self.assertRaises(core.StudyError) as error:
            self.prepare(out)
        self.assertEqual(error.exception.code, "PRIVATE_STORE_REQUIRED")
        self.assertFalse(out.exists())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "intake"
            self.prepare(root)
            with self.assertRaises(core.StudyError):
                intake.execute(root, core.ROOT / "data/raw/not-created-intake-case")
            result = intake.execute(root, Path(tmp) / "case")["result"]
            self.assertEqual(result["evidence_class"], "UNVERIFIED_COUNTERFACTUAL")
            self.assertFalse(result["formal_conclusion_authorized"])

    def test_reindexed_review_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "intake"
            r = self.prepare(root)
            r["controls"] = ["always_keep"]
            (root / "review.json").write_bytes(core.encoded(r))
            reindex(root)
            with self.assertRaises(ValueError):
                intake.verify(root)
            with self.assertRaises(ValueError):
                intake.execute(root, Path(tmp) / "case")

    def test_changed_bundle_and_method_bindings_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "intake"
            self.prepare(root)
            with (
                patch.object(intake, "methods", return_value={"changed": "method"}),
                self.assertRaises(ValueError),
            ):
                intake.verify(root)
            b = core.strict_json(self.data)
            b["economics"]["minimum_incremental_bps"] = "0.5"
            (root / "bundle.json").write_bytes(core.encoded(b))
            reindex(root)
            with self.assertRaises(ValueError):
                intake.verify(root)

    def test_full_content_validation_happens_at_run_and_retains_failure(self):
        b = core.strict_json(self.data)
        del b["economics"]["opportunities"][0]["endpoint_mid_usdt"]
        self.data = core.encoded(b)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "intake"
            self.prepare(root)
            out = Path(tmp) / "case"
            with self.assertRaises((ValueError, KeyError)):
                intake.execute(root, out)
            self.assertTrue((out / "started.json").is_file())
            self.assertFalse((out / "checksums.json").exists())
            with self.assertRaises(ValueError):
                intake.execute(root, out)
            self.assertEqual(intake.verify(root)["status"], "READY_FOR_EXPLORATORY_REVIEW")

    def test_existing_unrelated_case_is_not_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "intake"
            self.prepare(root)
            out = Path(tmp) / "case"
            case.demo("A different retained context.", out)
            with self.assertRaises(ValueError):
                intake.execute(root, out)

    def test_case_output_cannot_pollute_intake_or_overwrite_preparation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "intake"
            self.prepare(root)
            with self.assertRaises(ValueError):
                intake.execute(root, root / "case")
            with self.assertRaises(FileExistsError):
                self.prepare(root)

    def test_symlinks_and_partial_intakes_are_not_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "intake"
            self.prepare(root)
            alias = Path(tmp) / "alias"
            alias.symlink_to(root, target_is_directory=True)
            with self.assertRaises(ValueError):
                intake.verify(alias)
            (root / "checksums.json").unlink()
            with self.assertRaises(ValueError):
                intake.verify(root)
            (root / "checksums.json").symlink_to(root / "review.json")
            with self.assertRaises(ValueError):
                intake.verify(root)

    def test_oversize_and_non_json_inputs_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            for data in (b" " * 4000001, b"not json", b"null"):
                with self.assertRaises((ValueError, TypeError)):
                    intake.prepare(self.hypothesis, data, Path(tmp) / "intake")


@contextmanager
def local_server(store):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(store))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


class IntakeHTTPTests(unittest.TestCase):
    def setUp(self):
        self.opener = build_opener(ProxyHandler({}))
        self.body = dict(
            hypothesis="Binance may improve the supported maker decision.",
            bundle_base64=base64.b64encode(bridge.EXAMPLE.read_bytes()).decode(),
        )

    def call(self, base, path, body=None, origin=None):
        headers = {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if origin:
            headers["Origin"] = origin
        with self.opener.open(
            Request(
                base + path, data=None if body is None else core.encoded(body), headers=headers
            ),
            timeout=20,
        ) as response:
            return json.load(response)

    def test_upload_review_run_and_restart_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "store"
            with local_server(store) as base:
                prepared = self.call(base, "/maker-intakes/prepare", self.body)
                identifier = prepared["intake_id"]
                self.assertEqual(prepared["review"]["evidence_kind"], "synthetic")
                self.assertEqual(
                    self.call(base, "/maker-intakes")["intakes"][0]["status"],
                    "REVIEW_REQUIRES_VERIFICATION",
                )
                self.assertEqual(self.call(base, "/maker-intakes/" + identifier), prepared)
                self.assertFalse((store / "maker-cases" / identifier).exists())
            with local_server(store) as base:
                self.assertEqual(self.call(base, "/maker-intakes/" + identifier), prepared)
                first = self.call(base, "/maker-intakes/run", {"intake_id": identifier})
                second = self.call(base, "/maker-intakes/run", {"intake_id": identifier})
                self.assertFalse(first["reused"])
                self.assertTrue(second["reused"])
                self.assertEqual(first["result"], second["result"])
                self.assertEqual(
                    self.call(base, "/maker-cases/" + identifier)["result"], first["result"]
                )
                self.assertEqual(
                    (store / "maker-cases" / identifier / "bundle.json").read_bytes(),
                    bridge.EXAMPLE.read_bytes(),
                )

    def test_unverified_upload_stays_private_and_never_claims_empirical_value(self):
        b = core.strict_json(bridge.EXAMPLE.read_bytes())
        b["economics"]["evidence_kind"] = "user_supplied_counterfactual"
        self.body["bundle_base64"] = base64.b64encode(core.encoded(b)).decode()
        with tempfile.TemporaryDirectory() as tmp, local_server(Path(tmp) / "store") as base:
            identifier = self.call(base, "/maker-intakes/prepare", self.body)["intake_id"]
            r = self.call(base, "/maker-intakes/run", {"intake_id": identifier})["result"]
            self.assertEqual(r["evidence_class"], "UNVERIFIED_COUNTERFACTUAL")
            self.assertFalse(r["formal_conclusion_authorized"])

    def test_invalid_framing_origin_and_extra_run_fields_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, local_server(Path(tmp) / "store") as base:
            for path, body, origin, status in (
                ("/maker-intakes/prepare", self.body, "https://example.com", 403),
                ("/maker-intakes/prepare", dict(hypothesis="x", bundle_base64="!!!"), None, 400),
                (
                    "/maker-intakes/prepare",
                    dict(hypothesis="x", bundle_path="/private/file"),
                    None,
                    400,
                ),
                ("/maker-intakes/run", dict(intake_id="../path"), None, 400),
                ("/maker-intakes/run", dict(intake_id="a" * 32, bundle={}), None, 400),
            ):
                with self.subTest(path=path, body=body), self.assertRaises(HTTPError) as error:
                    self.call(base, path, body, origin)
                self.assertEqual(error.exception.code, status)
                error.exception.close()
            with patch.object(intake, "execute", side_effect=OverflowError("private diagnostic")):
                with self.assertRaises(HTTPError) as error:
                    self.call(base, "/maker-intakes/run", {"intake_id": "a" * 32})
                self.assertEqual(error.exception.code, 400)
                self.assertNotIn(b"private diagnostic", error.exception.read())
                error.exception.close()

"""Portable replay must survive relocation, preserve all controls and reject forged outcomes."""

from base64 import b64encode, b64decode
from contextlib import redirect_stdout
from copy import deepcopy
from http.server import ThreadingHTTPServer
import io
import csv
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from research.bot import core, decisions, forecast_packet as packet, server


def source(root, kind="synthetic", inference=False, metric="mae", incomplete=False, family_size=2):
    root = Path(root)
    root.mkdir(parents=True)
    examples = Path(core.__file__).parent / "examples"
    data = root / "private-machine-input.csv"
    meta = root / "private-machine-metadata.json"
    data.write_bytes((examples / "synthetic_forecasts.csv").read_bytes())
    value = core.strict_json((examples / "synthetic_forecasts.json").read_bytes())
    if inference:
        template = core.strict_json((examples / "challengers_synthetic.json").read_bytes())[
            "candidates"
        ][0]
        data.write_text(template["csv"])
        value = template["metadata"]
    if incomplete:
        rows = list(csv.DictReader(io.StringIO(data.read_text())))
        rows[0].update(eligible="0", exclusion_reason="missing")
        for field in core.FORECAST_FIELDS[4:]:
            rows[0][field] = ""
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=core.FORECAST_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        data.write_text(stream.getvalue())
    if kind == "user_supplied":
        value.update(evidence_kind=kind, clock="declared_receive_time_ms")
    core.save(meta, value)
    settings = (
        dict(block_ms=5000, replications=500, seed=42, minimum_effect=0) if inference else None
    )
    p = decisions.prepare(
        "Does the candidate improve a forecast?",
        core.FAMILIES[0],
        "csv",
        dict(metric=metric, horizon_ms=5000),
        data,
        meta,
        settings,
    )
    p["policy"] = decisions.policy(settings, family_size)
    core.save(root / "protocol.json", p)
    result = decisions.run(root / "protocol.json", root / "run")
    return result


class ReplayTests(unittest.TestCase):
    def test_original_sources_can_be_deleted_before_replay_in_a_new_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source(root / "old-machine", inference=True)
            original = packet.export(root / "old-machine/run")
            raw = core.encoded(original)
            self.assertNotIn(b"private-machine", raw)
            self.assertNotIn(str(root).encode(), raw)
            shutil.rmtree(root / "old-machine")
            result = packet.write_replay(raw, root / "new-machine/report")
            self.assertEqual(packet.verify(root / "new-machine/report"), result)
            self.assertEqual(
                result["benchmark_decision"], original["expected"]["benchmark_decision"]
            )
            self.assertEqual(
                set(result["evaluation"]["metrics"]), {"baseline", "candidate", "zero"}
            )
            for key in [
                "independent_replication",
                "source_origin_authenticated",
                "creation_time_authenticated",
                "new_market_observations",
                "account_actions_performed",
                "research_advancement_authorized",
                "deployment_authorized",
                "original_protocol_modified",
                "formal_conclusion_authorized",
            ]:
                self.assertFalse(result[key])
            self.assertTrue(result["same_evidence_replay"])

    def test_same_bytes_and_settings_have_same_identity_across_machine_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source(root / "a")
            source(root / "b")
            a = packet.export(root / "a/run")
            b = packet.export(root / "b/run")
            self.assertEqual(a, b)
            self.assertEqual(a["replay_identity_sha256"], b["replay_identity_sha256"])

    def test_mse_contract_and_incomplete_coverage_remain_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source(root / "mse", metric="mse")
            r = packet.replay(core.encoded(packet.export(root / "mse/run")))
            self.assertEqual(r["evaluation"]["primary_metric"], "mse_bps_squared")
            self.assertEqual(r["benchmark_decision"]["primary_metric"], "mse_bps_squared")
            source(root / "missing", incomplete=True)
            p = packet.export(root / "missing/run")
            r = packet.replay(core.encoded(p))
            self.assertEqual(r["conclusion"], "INCONCLUSIVE_INCOMPLETE_COVERAGE")
            self.assertEqual(r["evaluation"]["excluded_opportunities"], 1)
            self.assertEqual(r["evaluation"], p["expected"]["evaluation"])

    def test_original_input_bytes_are_copied_exactly_not_scrubbed_or_relabelled(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source(root / "original")
            p = packet.export(root / "original/run")
            self.assertEqual(
                b64decode(p["inputs"]["csv_base64"]),
                (root / "original/private-machine-input.csv").read_bytes(),
            )
            self.assertEqual(
                b64decode(p["inputs"]["metadata_base64"]),
                (root / "original/private-machine-metadata.json").read_bytes(),
            )

    def test_altered_methods_values_controls_flags_or_unknown_paths_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source(root / "original")
            original = packet.export(root / "original/run")
            cases = []
            for key, value in [
                ("methods", {}),
                ("deployment_authorized", 0),
                ("question", "Trade Bitcoin"),
                ("path", "../../secret"),
            ]:
                p = deepcopy(original)
                p[key] = value
                cases.append(p)
            p = deepcopy(original)
            p["expected"]["evaluation"]["metrics"]["candidate"]["mae_bps"] = 99
            cases.append(p)
            p = deepcopy(original)
            p["policy"]["benchmarks"] = ["baseline"]
            cases.append(p)
            p = deepcopy(original)
            p["inputs"]["csv_base64"] = b64encode(b"bad,rows\n").decode()
            cases.append(p)
            for p in cases:
                with self.assertRaises(core.StudyError):
                    packet.replay(core.encoded(p))

    def test_cached_metrics_forgery_is_rejected_even_after_inventory_reindex(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source(root / "original")
            run = root / "original/run"
            r = core.strict_json((run / "result.json").read_bytes())
            r["metrics"]["candidate"]["mae_bps"] = 999
            (run / "result.json").write_bytes(core.encoded(r))
            hashes = core.strict_json((run / "checksums.json").read_bytes())
            hashes["result.json"] = core.sha(run / "result.json")
            (run / "checksums.json").write_bytes(core.encoded(hashes))
            decisions.verify(run)
            with self.assertRaises(core.StudyError):
                packet.export(run)

    def test_original_changed_bytes_prepared_only_and_unsupported_envelopes_block_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source(root / "original")
            with self.assertRaises(core.StudyError):
                packet.export(root / "original")
            path = root / "original/private-machine-input.csv"
            path.write_bytes(path.read_bytes() + b"\n")
            with self.assertRaises(core.StudyError):
                packet.export(root / "original/run")
            fake = root / "fake"
            fake.mkdir()
            core.save(fake / "protocol.json", dict(product="forecast_challenger_set_v1"))
            with self.assertRaises(core.StudyError):
                packet.export(fake)

    def test_member_of_a_larger_comparison_family_cannot_be_exported_alone(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source(root / "family-member", inference=True, family_size=4)
            decisions.verify(root / "family-member/run")
            with self.assertRaises(core.StudyError):
                packet.export(root / "family-member/run")

    def test_packet_bounds_duplicates_and_base64_shapes_are_fail_closed(self):
        for raw in [b"", b"[]", b'{"kind":1,"kind":2}', b"x" * (packet.MAX_PACKET_BYTES + 1)]:
            with self.assertRaises(core.StudyError):
                packet.replay(raw)
        for value in [
            {},
            {"upload_base64": "!!!!"},
            {"upload_base64": "x", "path": "/tmp/private"},
        ]:
            with self.assertRaises(core.StudyError):
                packet.from_upload(value)

    def test_reindexed_replay_report_tampering_and_incomplete_outputs_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source(root / "original")
            raw = core.encoded(packet.export(root / "original/run"))
            out = root / "replay"
            packet.write_replay(raw, out)
            with self.assertRaises(FileExistsError):
                packet.write_replay(raw, out)
            r = core.strict_json((out / "result.json").read_bytes())
            r["independent_replication"] = True
            (out / "result.json").write_bytes(core.encoded(r))
            hashes = core.strict_json((out / "checksums.json").read_bytes())
            hashes["result.json"] = core.sha(out / "result.json")
            (out / "checksums.json").write_bytes(core.encoded(hashes))
            with self.assertRaises(core.StudyError):
                packet.verify(out)
            missing = root / "no-output"
            with self.assertRaises(core.StudyError):
                packet.write_replay(b"bad", missing)
            self.assertFalse(missing.exists())

    def test_supplied_sources_are_not_exported_inside_repository_and_files_are_private(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source(root / "original", "user_supplied")
            output = core.ROOT / "data/raw/packet-private-must-not-exist.json"
            with self.assertRaises(ValueError):
                packet.write_packet(root / "original/run", output)
            self.assertFalse(output.exists())
            p = packet.write_packet(root / "original/run", root / "private/packet.json")
            self.assertEqual((root / "private/packet.json").stat().st_mode & 0o777, 0o600)
            self.assertEqual(p["expected"]["evaluation"]["evidence_kind"], "user_supplied")

    def test_packaged_synthetic_packet_replays_without_original_store(self):
        path = Path(packet.__file__).parent / "examples/portable-forecast-packet.json"
        result = packet.replay(path.read_bytes())
        self.assertEqual(result["evidence_kind"], "synthetic")
        self.assertEqual(
            result["benchmark_decision"]["simultaneous_uncertainty"]["status"], "TOO_FEW_BLOCKS"
        )
        self.assertFalse(result["independent_replication"])

    def test_source_size_is_checked_before_completed_report_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source(root / "original")
            with (
                patch.object(packet, "MAX_SOURCE_BYTES", 1),
                patch.object(
                    decisions,
                    "verify",
                    side_effect=AssertionError("verification should not read oversize sources"),
                ),
            ):
                with self.assertRaises(core.StudyError):
                    packet.export(root / "original/run")

    def test_cli_failure_does_not_echo_paths_and_success_replays_without_origin(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source(root / "original")
            sink = io.StringIO()
            with redirect_stdout(sink):
                self.assertEqual(
                    packet.main(
                        [
                            "export",
                            "--run",
                            str(root / "original/run"),
                            "--out",
                            str(root / "packet.json"),
                        ]
                    ),
                    0,
                )
                shutil.rmtree(root / "original")
                self.assertEqual(
                    packet.main(
                        [
                            "replay",
                            "--packet",
                            str(root / "packet.json"),
                            "--out",
                            str(root / "replay"),
                        ]
                    ),
                    0,
                )
                self.assertEqual(packet.main(["verify", "--out", str(root / "replay")]), 0)
                self.assertEqual(
                    packet.main(
                        [
                            "export",
                            "--run",
                            str(root / "private-secret"),
                            "--out",
                            str(root / "blocked.json"),
                        ]
                    ),
                    2,
                )
            self.assertNotIn(str(root), sink.getvalue())


class HttpPacketTests(unittest.TestCase):
    def test_export_replay_origin_bounds_and_no_new_store_records(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Path(directory)
            id = "a" * 32
            source(store / id)
            before = {
                str(p.relative_to(store)): p.read_bytes() for p in store.rglob("*") if p.is_file()
            }
            host = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
            thread = Thread(target=host.serve_forever, daemon=True)
            thread.start()
            opener = build_opener(ProxyHandler({}))
            base = f"http://127.0.0.1:{host.server_port}"

            def post(path, value, origin=None):
                headers = {"Content-Type": "application/json"}
                if origin:
                    headers["Origin"] = origin
                return opener.open(Request(base + path, core.encoded(value), headers))

            try:
                with post("/forecast-packet/export", dict(job_id=id)) as response:
                    raw = response.read()
                self.assertNotIn(str(store).encode(), raw)
                payload = dict(upload_base64=b64encode(raw).decode())
                with post("/forecast-packet/replay", payload) as response:
                    value = core.strict_json(response.read())
                    self.assertTrue(value["result"]["same_evidence_replay"])
                    self.assertIn("<title>Portable forecast replay</title>", value["report_html"])
                for path, value, origin, code in [
                    ("/forecast-packet/export", dict(job_id="../private"), None, 400),
                    ("/forecast-packet/replay", payload, "https://example.com", 403),
                    ("/forecast-packet/export", dict(job_id=id, padding="x" * 5000), None, 400),
                    ("/forecast-packet/replay", dict(upload_base64="!!!!"), None, 400),
                ]:
                    with self.assertRaises(HTTPError) as error:
                        post(path, value, origin)
                    self.assertEqual(error.exception.code, code)
                with patch.object(packet, "export", side_effect=ValueError("private-location")):
                    with self.assertRaises(HTTPError) as error:
                        post("/forecast-packet/export", dict(job_id=id))
                    self.assertNotIn("private-location", error.exception.read().decode())
                with post("/forecast-packet/export", dict(job_id=id)) as response:
                    self.assertEqual(response.status, 200)
                after = {
                    str(p.relative_to(store)): p.read_bytes()
                    for p in store.rglob("*")
                    if p.is_file()
                }
                self.assertEqual(before, after)
            finally:
                host.shutdown()
                host.server_close()
                thread.join()

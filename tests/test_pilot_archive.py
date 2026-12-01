"""Public-only upload delegation and immutable remote readback."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from research.bot import pilot_archive as transfer


class PilotArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "supervised-public-capture-20261201.zip"
        payload = b"public fixture"
        self.inventory = {"source/public.json": hashlib.sha256(payload).hexdigest()}
        with zipfile.ZipFile(self.path, "w") as saved:
            saved.writestr("source/public.json", payload)
            saved.writestr("INVENTORY.json", json.dumps(self.inventory))
        self.metadata = dict(
            name=self.path.name,
            sha256=hashlib.sha256(self.path.read_bytes()).hexdigest(),
            release_tag="supervised-forecast-20261201-v1",
        )
        self.blobs = {}

        def put(data):
            name = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            self.blobs[name] = data
            return name

        self.put = put
        self.binding = patch.object(transfer, "spec", return_value=(self.metadata, self.inventory))
        self.binding.start()
        self.addCleanup(self.binding.stop)

    def stage(self):
        with patch.object(transfer, "put_blob", side_effect=self.put):
            return transfer.stage(self.path, self.root / "stage.json")

    def test_wrong_local_archive_never_stages_public_blobs(self):
        self.path.write_bytes(b"changed")
        with patch.object(transfer, "put_blob", side_effect=AssertionError("staged")):
            with self.assertRaises(ValueError):
                transfer.stage(self.path, self.root / "stage.json")

    def test_manifest_hash_fails_before_remote_release_operations(self):
        with (
            patch.object(transfer, "get_blob", return_value=b"{}"),
            patch.object(transfer, "gh", side_effect=AssertionError("release")),
        ):
            with self.assertRaises(ValueError):
                transfer.receive("0" * 40, "0" * 64, self.root / "receive")

    def test_changed_chunk_cannot_reach_release_upload(self):
        receipt = self.stage()
        manifest = json.loads(self.blobs[receipt["manifest_blob"]])
        self.blobs[manifest["parts"][0]["blob"]] = b"changed"
        with (
            patch.object(transfer, "get_blob", side_effect=lambda k: self.blobs[k]),
            patch.object(transfer, "gh", side_effect=AssertionError("upload")),
        ):
            with self.assertRaises(ValueError):
                transfer.receive(
                    receipt["manifest_blob"], receipt["manifest_sha256"], self.root / "receive"
                )

    def test_matching_asset_upload_and_readback_with_no_replacement(self):
        receipt = self.stage()
        calls = []

        def gh(*args):
            calls.append(args)
            if args[:2] == ("release", "view"):
                return json.dumps({"assets": []})
            if args[:2] == ("release", "download"):
                directory = Path(args[args.index("--dir") + 1])
                (directory / self.path.name).write_bytes(self.path.read_bytes())
            return ""

        with (
            patch.object(transfer, "get_blob", side_effect=lambda k: self.blobs[k]),
            patch.object(transfer, "gh", side_effect=gh),
        ):
            result = transfer.receive(
                receipt["manifest_blob"], receipt["manifest_sha256"], self.root / "receive"
            )
        self.assertEqual(result["status"], "REMOTE_READBACK_VERIFIED")
        self.assertTrue(any(c[:2] == ("release", "upload") for c in calls))
        self.assertFalse(any("--clobber" in c for c in calls))

    def test_existing_different_remote_asset_is_never_overwritten(self):
        receipt = self.stage()
        calls = []

        def gh(*args):
            calls.append(args)
            if args[:2] == ("release", "view"):
                return json.dumps({"assets": [{"name": self.path.name}]})
            if args[:2] == ("release", "download"):
                directory = Path(args[args.index("--dir") + 1])
                (directory / self.path.name).write_bytes(b"other")
            return ""

        with (
            patch.object(transfer, "get_blob", side_effect=lambda k: self.blobs[k]),
            patch.object(transfer, "gh", side_effect=gh),
        ):
            with self.assertRaises(ValueError):
                transfer.receive(
                    receipt["manifest_blob"], receipt["manifest_sha256"], self.root / "receive"
                )
        self.assertFalse(any(c[:2] == ("release", "upload") for c in calls))

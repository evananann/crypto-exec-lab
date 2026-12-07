"""Pinned public rehearsal verification rejects changed assets and receipt promotion."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, rehearsal_archive as archive


class RehearsalArchiveTests(unittest.TestCase):
    def test_retained_remote_readback_does_not_qualify_host_or_storage(self):
        result = archive.receipt()
        self.assertEqual(result["members_verified"], 53)
        self.assertEqual({a["name"]: a["sha256"] for a in result["assets"]}, archive.ASSETS)
        for key in ["production_host_qualified", "scientific_enrollment", "worm_or_object_lock"]:
            self.assertIs(result[key], False)

    def test_changed_asset_and_symlink_rejected_before_archive_parsing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            asset, index = root / "qualification.tar.gz", root / "checksums.json"
            asset.write_bytes(b"changed")
            index.write_text("{}")
            with patch.object(archive.archive_transfer, "checked_archive") as parse:
                with self.assertRaises(ValueError):
                    archive.verify(asset, index)
                link = root / "linked.tar.gz"
                link.symlink_to(asset)
                with self.assertRaises(ValueError):
                    archive.verify(link, index)
                parse.assert_not_called()

    def test_reindexed_receipt_cannot_promote_host_or_change_workflow(self):
        for file, key, value in [
            ("preservation.json", "production_host_qualified", True),
            ("workflow.json", "head_sha", "a" * 40),
        ]:
            with self.subTest(file=file), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "receipt"
                shutil.copytree(archive.PUBLICATION, root)
                data = json.loads((root / file).read_bytes())
                data[key] = value
                (root / file).write_bytes(core.encoded(data))
                checksums = json.loads((root / "checksums.json").read_bytes())
                checksums[file] = core.sha(root / file)
                (root / "checksums.json").write_bytes(core.encoded(checksums))
                with patch.object(archive, "PUBLICATION", root), self.assertRaises(ValueError):
                    archive.receipt()

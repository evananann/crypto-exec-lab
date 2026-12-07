"""Replay the exact public December 7 rehearsal archive without executing archived code."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
import tempfile

from research.bot import core, operational_readiness
from research.roadmap import archive_transfer, qualification_soak as soak

TAG = "qualification-cloud-workspace-rehearsal-20261207"
RELEASE = f"https://github.com/{archive_transfer.REPO}/releases/tag/{TAG}"
ASSETS = {
    "qualification.tar.gz": "09ec8a9e0e42f2d70e13804ca671a1530e6902038437715acd2683a18cba02a0",
    "checksums.json": "ae265410b867a63d5c8e9899718bcd0cf7589b52d2a2ac801d284395c2c834d4",
}
PUBLICATION = core.ROOT / "reports/acquisition_preservation_20261207"
require = operational_readiness.require


def verify(archive_path, checksums_path):
    """Require pinned bytes, validate safe inventory, then recompute both source measurements."""
    for name, path in [("qualification.tar.gz", archive_path), ("checksums.json", checksums_path)]:
        path = Path(path)
        require(
            path.is_file()
            and not path.is_symlink()
            and path.stat().st_size <= archive_transfer.LIMIT
        )
        require(core.sha(path) == ASSETS[name])
    archive_path, checksums_path = Path(archive_path), Path(checksums_path)
    archive_transfer.checked_archive(archive_path)
    index = core.strict_json(checksums_path.read_bytes())
    require(isinstance(index, dict) and len(index) == 53)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with tarfile.open(archive_path, "r:gz") as archive:
            members = archive.getmembers()
            require({m.name for m in members} == set(index))
            for member in members:
                target = root / member.name
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(member) as source, target.open("xb") as dest:
                    shutil.copyfileobj(source, dest)
                require(core.sha(target) == index[member.name])
        protocol = core.strict_json((root / "qualification-protocol.json").read_bytes())
        operational_readiness.protocol_check(protocol)
        for relative, digest in protocol["source_sha256"].items():
            require(core.sha(core.ROOT / relative) == digest)
            require(core.sha(root / "source" / Path(relative).name) == digest)
        report = core.strict_json((root / "qualification-report.json").read_bytes())
        public = operational_readiness.verify(operational_readiness.PUBLICATION)
        commitments = operational_readiness.read(
            operational_readiness.PUBLICATION / "observations.json"
        )["private_source_sha256"]
        require(core.sha(root / "qualification-report.json") == commitments["rehearsal_report"])
        require(core.sha(root / "qualification-protocol.json") == commitments["rehearsal_protocol"])
        require(
            hashlib.sha256(core.encoded(report["original_file_sha256"])).hexdigest()
            == commitments["retained_original_map"]
        )
        final = soak.inspect(root / "spool")
        require(final == report["final_measurements"])
        require(final["recognized_bbo_counts"] == public["final_metrics"]["recognized_bbo_counts"])
        original = root / "original"
        original.mkdir()
        for name, digest in report["original_file_sha256"].items():
            require(Path(name).name == name and core.sha(root / "spool" / name) == digest)
            shutil.copyfile(root / "spool" / name, original / name)
        require(soak.inspect(original) == report["main_measurements"])
        require(report["status"] == "QUALIFICATION_INCOMPLETE")
        require(
            sum(report["checks"].values()) == 10
            and report["checks"]["daemon_clock_diagnostics"] is False
        )
        require(
            report["production_host_qualified"] is False and report["study_enrollment"] is False
        )
    return {
        "status": "PINNED_ARCHIVE_REPLAY_VERIFIED",
        "release_url": RELEASE,
        "assets": ASSETS,
        "members_verified": len(index),
        "public_receipt_source_commitments_matched": True,
        "main_measurements_reproduced": True,
        "final_measurements_reproduced": True,
        "recognized_bbo_counts": final["recognized_bbo_counts"],
        "original_status": report["status"],
        "production_host_qualified": False,
        "scientific_enrollment": False,
        "strategy_outcomes_evaluated": 0,
        "scope": "Exact public archive integrity and source measurement replay only; no archived code executed. "
        "This does not authenticate venue provenance, establish UTC accuracy, qualify a host or evaluate alpha.",
    }


def receipt():
    """Verify the dated remote-readback receipt without network calls or fetching raw tapes."""
    paths = {"preservation.json", "workflow.json", "README.md"}
    require({p.name for p in PUBLICATION.iterdir()} == paths | {"checksums.json"})
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in PUBLICATION.iterdir()
        )
    )
    require(
        core.strict_json((PUBLICATION / "checksums.json").read_bytes())
        == {n: core.sha(PUBLICATION / n) for n in paths}
    )
    r = core.strict_json((PUBLICATION / "preservation.json").read_bytes())
    require(r["status"] == "REMOTE_READBACK_VERIFIED" and r["release_url"] == RELEASE)
    require({a["name"]: a["sha256"] for a in r["assets"]} == ASSETS and len(r["assets"]) == 2)
    require(r["members_verified"] == 53)
    require(
        all(
            r[k] is False
            for k in ["worm_or_object_lock", "scientific_enrollment", "production_host_qualified"]
        )
    )
    w = core.strict_json((PUBLICATION / "workflow.json").read_bytes())
    require(w["id"] == 47854682132 and w["conclusion"] == "success" and w["status"] == "completed")
    require(w["event"] == "workflow_dispatch" and w["head_branch"] == "main")
    require(w["head_sha"] == "f33f5cd73a6b91cb7d88c5eaf4a6eeef7f1f755d")
    require(w["path"] == ".github/workflows/public-rehearsal-preservation.yml")
    require(
        w["html_url"] == "https://github.com/evananann/crypto-exec-lab/actions/runs/47854682132"
    )
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path)
    p.add_argument("--checksums", type=Path)
    a = p.parse_args()
    if a.archive is None and a.checksums is None:
        result = receipt()
    elif a.archive is not None and a.checksums is not None:
        result = verify(a.archive, a.checksums)
    else:
        p.error("Both asset paths are required together")
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()

"""Preserve only the published public pilot ZIP via an authorized repository worker.

Uses the existing API-blob transfer path when cloud credentials cannot authenticate
release uploads. No credential is copied from the worker back to the cloud.
"""

import argparse
import hashlib
import json
from pathlib import Path
import zipfile

from research.roadmap.archive_transfer import put_blob, get_blob, gh, REPO

ROOT = Path(__file__).resolve().parents[2]
CHUNK = 500_000
LIMIT = 16_000_000


def spec():
    folder = ROOT / "reports/supervised_forecast_20261201"
    decision = json.loads((folder / "decision.json").read_text())
    inventory = json.loads((folder / "source-inventory.json").read_text())
    archive = decision["archive"]
    if (
        archive["sha256"] != inventory["archive_sha256"]
        or archive["name"] != "supervised-public-capture-20261201.zip"
        or archive["release_tag"] != "supervised-forecast-20261201-v1"
    ):
        raise ValueError("published pilot archive binding differs")
    return archive, inventory["files"]


def checked(path):
    archive, inventory = spec()
    if path.is_symlink() or path.name != archive["name"] or not 0 < path.stat().st_size <= LIMIT:
        raise ValueError("only the published bounded pilot asset may be staged")
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != archive["sha256"]:
        raise ValueError("pilot asset hash differs from the published decision")
    with zipfile.ZipFile(path) as saved:
        infos = saved.infolist()
        if (
            len(infos) > 1024
            or len({i.filename for i in infos}) != len(infos)
            or sum(i.file_size for i in infos) > 64_000_000
        ):
            raise ValueError("bounded unique archive members required")
        if {i.filename for i in infos} != set(inventory) | {"INVENTORY.json"} or json.loads(
            saved.read("INVENTORY.json")
        ) != inventory:
            raise ValueError("archive inventory differs from publication")
        for name, expected in inventory.items():
            with saved.open(name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError("original public member hash differs")
    return archive


def stage(path, receipt):
    if receipt.exists():
        raise FileExistsError("preserve prior transfer receipts")
    archive = checked(path)
    body = path.read_bytes()
    parts = []
    for start in range(0, len(body), CHUNK):
        chunk = body[start : start + CHUNK]
        parts.append(
            dict(blob=put_blob(chunk), sha256=hashlib.sha256(chunk).hexdigest(), bytes=len(chunk))
        )
    manifest = dict(
        schema_version=1,
        asset_name=archive["name"],
        asset_sha256=archive["sha256"],
        release_tag=archive["release_tag"],
        bytes=len(body),
        parts=parts,
    )
    raw = json.dumps(manifest, sort_keys=True).encode()
    result = dict(
        manifest_blob=put_blob(raw),
        manifest_sha256=hashlib.sha256(raw).hexdigest(),
        asset_sha256=archive["sha256"],
        bytes=len(body),
    )
    with receipt.open("x") as stream:
        json.dump(result, stream, indent=2)
    return result


def receive(blob, expected, out):
    archive, _ = spec()
    raw = get_blob(blob)
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("manifest hash differs")
    manifest = json.loads(raw)
    if (
        set(manifest)
        != {"schema_version", "asset_name", "asset_sha256", "release_tag", "bytes", "parts"}
        or type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != 1
        or manifest["asset_name"] != archive["name"]
        or manifest["asset_sha256"] != archive["sha256"]
        or manifest["release_tag"] != archive["release_tag"]
        or type(manifest["bytes"]) is not int
        or not 0 < manifest["bytes"] <= LIMIT
        or not isinstance(manifest["parts"], list)
        or not 1 <= len(manifest["parts"]) <= 32
    ):
        raise ValueError("only the exact published public pilot may be received")
    out.mkdir(parents=True, exist_ok=False)
    path = out / archive["name"]
    count = 0
    with path.open("xb") as stream:
        for part in manifest["parts"]:
            if (
                set(part) != {"blob", "sha256", "bytes"}
                or type(part["bytes"]) is not int
                or not 0 < part["bytes"] <= CHUNK
            ):
                raise ValueError("invalid public transfer part")
            data = get_blob(part["blob"])
            count += len(data)
            if (
                len(data) != part["bytes"]
                or hashlib.sha256(data).hexdigest() != part["sha256"]
                or count > LIMIT
            ):
                raise ValueError("public transfer part differs")
            stream.write(data)
    if count != manifest["bytes"]:
        raise ValueError("assembled public asset size differs")
    checked(path)
    tag = archive["release_tag"]
    assets = json.loads(gh("release", "view", tag, "--repo", REPO, "--json", "assets"))["assets"]
    if archive["name"] not in {a["name"] for a in assets}:
        gh("release", "upload", tag, str(path), "--repo", REPO)
    readback = out / "readback"
    readback.mkdir()
    gh(
        "release",
        "download",
        tag,
        "--pattern",
        archive["name"],
        "--dir",
        str(readback),
        "--repo",
        REPO,
    )
    checked(readback / archive["name"])  # A conflicting remote asset is never replaced.
    result = dict(
        status="REMOTE_READBACK_VERIFIED",
        release_tag=tag,
        asset_name=archive["name"],
        asset_sha256=archive["sha256"],
        manifest_blob=blob,
        manifest_sha256=expected,
        deployment_authorized=False,
        formal_conclusion_authorized=False,
        scope="Exact public-data asset preserved and read back; no immutable-storage, enrollment or host-qualification claim.",
    )
    (out / "preservation.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("stage", "receive"))
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--manifest-blob")
    parser.add_argument("--manifest-sha256")
    args = parser.parse_args()
    result = (
        stage(args.archive, args.out)
        if args.mode == "stage"
        else receive(args.manifest_blob, args.manifest_sha256, args.out)
    )
    print(json.dumps(result))

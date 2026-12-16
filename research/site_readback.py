"""Check the public Pages bytes against the exact manifest pinned by its build."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import time
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE = "https://evananann.github.io/crypto-exec-lab/"
MAX_FILES = 200
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024
REQUIRED = {
    "index.html",
    "site.json",
    "public-lab.js",
    "public-lab.css",
    "current/research-memo.pdf",
    "current/result.json",
    "v1/index.html",
    "final-memo.pdf",
    "cost-lab.html",
}


class ReadbackError(ValueError):
    pass


def require(ok):
    if not ok:
        raise ReadbackError("Public site bytes or identities did not verify.")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pairs(values):
    result = {}
    for key, value in values:
        require(key not in result)
        result[key] = value
    return result


def strict_json(raw):
    def invalid(_):
        raise ReadbackError("Nonfinite JSON is not supported.")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(path):
    # Paths have already been checked against the pinned manifest. No credentials
    # or arbitrary origins are accepted, and redirects are never followed.
    require(valid_path(path))
    request = Request(
        BASE + path,
        headers={
            "User-Agent": "crypto-exec-lab-publication-readback/1",
            "Cache-Control": "no-cache",
        },
    )
    with build_opener(NoRedirect()).open(request, timeout=10) as response:
        require(response.status == 200 and response.geturl() == BASE + path)
        raw = response.read(MAX_FILE_BYTES + 1)
    require(len(raw) <= MAX_FILE_BYTES)
    return raw


def valid_path(path):
    return (
        type(path) is str
        and 0 < len(path) <= 180
        and re.fullmatch(r"[A-Za-z0-9_./-]+", path) is not None
        and not path.startswith("/")
        and "//" not in path
        and all(part not in (".", "..") for part in path.split("/"))
        and PurePosixPath(path).as_posix() == path
    )


def snapshot(expected_sha256, get=fetch, deadline=None, clock=time.monotonic):
    require(
        type(expected_sha256) is str and re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is not None
    )
    require(deadline is None or clock() < deadline)
    raw = get("site-checksums.json")
    require(type(raw) is bytes and len(raw) <= 100000 and sha(raw) == expected_sha256)
    manifest = strict_json(raw)
    require(type(manifest) is dict and len(REQUIRED) <= len(manifest) <= MAX_FILES)
    require(REQUIRED <= set(manifest) and "site-checksums.json" not in manifest)
    require(
        all(
            valid_path(name) and type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value)
            for name, value in manifest.items()
        )
    )

    def check(name):
        require(deadline is None or clock() < deadline)
        raw = get(name)
        require(type(raw) is bytes and len(raw) <= MAX_FILE_BYTES and sha(raw) == manifest[name])
        require(deadline is None or clock() < deadline)
        # Keep only metadata plus hashes/sizes; the full site is not retained in
        # memory or copied into the health artifact.
        return name, dict(sha256=sha(raw), bytes=len(raw)), raw if name == "site.json" else None

    with ThreadPoolExecutor(max_workers=8) as pool:
        checked = list(pool.map(check, sorted(manifest)))
    require(sum(value["bytes"] for _, value, _ in checked) <= MAX_TOTAL_BYTES)
    meta = strict_json(next(raw for name, _, raw in checked if name == "site.json"))
    require(meta["kind"] == "STATIC_RETAINED_RESEARCH_WORKFLOW_V1")
    require(
        meta["decision"] == "DO_NOT_DEPLOY"
        and meta["new_study_created"] is False
        and meta["new_observations"] == 0
    )
    questions = meta["questions"]
    require(type(questions) is list and len(questions) == 8)
    require(len({q["id"] for q in questions}) == 8)
    for q in questions:
        require(type(q["id"]) is str and re.fullmatch(r"[a-z_]+", q["id"]) is not None)
        require(
            q["path"] == "questions/" + q["id"] + ".json" and manifest.get(q["path"]) == q["sha256"]
        )
    return dict(
        schema_version=1,
        status="VERIFIED_PUBLIC_SITE_READBACK",
        base_url=BASE,
        expected_manifest_sha256=expected_sha256,
        snapshot_as_of=meta["as_of"],
        verified_files=[dict(path=name, **value) for name, value, _ in checked],
        verified_file_count=len(checked),
        source_data_refreshed=False,
        live_account_checked=False,
        trading_deployment_authorized=False,
    )


def readback(expected_sha256, get=fetch, attempts=30, pause=time.sleep, clock=time.monotonic):
    require(type(attempts) is int and 1 <= attempts <= 30)
    require(
        type(expected_sha256) is str and re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is not None
    )
    deadline = clock() + 180
    for attempt in range(1, attempts + 1):
        try:
            result = snapshot(expected_sha256, get, deadline, clock)
            return {
                **result,
                "attempts": attempt,
                "failed_snapshot_attempts": attempt - 1,
                "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            }
        except (OSError, ValueError, KeyError, TypeError, URLError, RecursionError):
            if attempt == attempts or clock() + 5 >= deadline:
                raise ReadbackError(
                    "Public readback remained unavailable or different from the pinned build."
                ) from None
            # Retry the entire snapshot after propagation; never accept a subset,
            # an older manifest, or files whose bytes did not match the build.
            pause(5)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest-sha", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        require(not args.output.exists() and not args.output.is_symlink())
        result = readback(args.manifest_sha)
        with args.output.open("x") as stream:
            stream.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
        print(
            f"VERIFIED_PUBLIC_SITE_READBACK: {result['verified_file_count']} files match the pinned build."
        )
        return 0
    except (OSError, ValueError, KeyError, TypeError, URLError, RecursionError):
        print(
            "BLOCKED_PUBLIC_SITE_READBACK: the complete public snapshot did not match the build, or the output was unavailable."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

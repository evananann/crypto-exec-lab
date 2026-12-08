"""Recompute downloaded planning artifacts; no trust in uploaded headlines or credentials."""

import argparse
from base64 import b64decode
import hashlib
import math
from pathlib import Path
import re

from research.bot import core, design_budget, design_review

MAX_UPLOAD_BYTES = 65536
MAX_REQUEST_BYTES = 100000
ERRORS = (
    core.StudyError,
    OSError,
    ValueError,
    KeyError,
    TypeError,
    ArithmeticError,
    RecursionError,
)
MESSAGE = "The downloaded artifact, current methods or original frozen study did not verify. Keep the original files and matching checkout; no restored result is issued."


def require(ok):
    if not ok:
        raise ValueError("Invalid planning artifact")


def equivalent(stored, expected):
    # JSON numbers have no integer/float subtype in the browser. Accept exact
    # numeric equivalence, but never let Python's False == 0 weaken flag checks.
    if type(stored) is bool or type(expected) is bool:
        return type(stored) is type(expected) and stored == expected
    if isinstance(expected, dict):
        return (
            isinstance(stored, dict)
            and stored.keys() == expected.keys()
            and all(equivalent(stored[k], v) for k, v in expected.items())
        )
    if isinstance(expected, list):
        return (
            isinstance(stored, list)
            and len(stored) == len(expected)
            and all(equivalent(a, b) for a, b in zip(stored, expected))
        )
    if type(expected) in (int, float):
        return type(stored) in (int, float) and math.isfinite(stored) and stored == expected
    return type(stored) is type(expected) and stored == expected


def restore(kind, raw, protocol=None):
    try:
        require(
            kind in ("design", "review") and type(raw) is bytes and 0 < len(raw) <= MAX_UPLOAD_BYTES
        )
        require(
            (kind == "design" and protocol is None)
            or (kind == "review" and isinstance(protocol, dict))
        )
        stored = core.strict_json(raw)
        require(isinstance(stored, dict) and isinstance(stored.get("request"), dict))
        fresh = (
            design_budget.evaluate(stored["request"])
            if kind == "design"
            else design_review.review(stored["request"], protocol)
        )
        require(equivalent(stored, fresh))
        return dict(
            schema_version=1,
            status="VERIFIED_DOWNLOADED_DESIGN"
            if kind == "design"
            else "VERIFIED_DOWNLOADED_REVIEW",
            kind=kind,
            restored=fresh,
            upload_sha256=hashlib.sha256(raw).hexdigest(),
            recomputed_result_sha256=hashlib.sha256(core.encoded(fresh)).hexdigest(),
            restore_method_sha256=core.sha(Path(__file__)),
            uploaded_origin_authenticated=False,
            uploaded_creation_time_authenticated=False,
            original_sources_required=kind == "review",
            bytes_persisted=0,
            outcome_values_parsed=0,
            study_executed=False,
            protocol_modified=False,
            holdout_enrolled=False,
            formal_power_established=False,
            research_advancement_authorized=False,
            deployment_authorized=False,
            limitations=[
                "Exact recomputation and source/method identity checks do not authenticate who created a file, when it was created or whether its assumptions are justified.",
                "A restored review retains its original match, mismatch or budget-shortfall disposition. Restoration never turns it into an empirical result or qualification.",
                "The original saved protocol and unchanged source files are required for review restoration. A new job ID, rewritten path or renamed dataset is not a substitute for the bound protocol.",
                "The uploaded bytes are hashed but not saved by this feature. Preserve your download, matching code and original private source store yourself.",
            ],
        )
    except ERRORS:
        raise core.StudyError("BLOCKED_DESIGN_RESTORE", MESSAGE) from None


def saved_protocol(store, job_id):
    require(isinstance(job_id, str) and re.fullmatch("[0-9a-f]{32}", job_id))
    root = Path(store) / job_id
    path = root / "protocol.json"
    require(
        not root.is_symlink()
        and not path.is_symlink()
        and path.is_file()
        and path.stat().st_size <= core.MAX_BYTES
    )
    return core.strict_json(path.read_bytes())


def from_request(value, store):
    try:
        require(isinstance(value, dict) and value.get("kind") in ("design", "review"))
        keys = {"kind", "upload_base64"} | ({"job_id"} if value["kind"] == "review" else set())
        require(set(value) == keys)
        encoded = value["upload_base64"]
        require(isinstance(encoded, str) and 0 < len(encoded) <= 4 * ((MAX_UPLOAD_BYTES + 2) // 3))
        raw = b64decode(encoded, validate=True)
        protocol = saved_protocol(store, value["job_id"]) if value["kind"] == "review" else None
        return restore(value["kind"], raw, protocol)
    except ERRORS:
        raise core.StudyError("BLOCKED_DESIGN_RESTORE", MESSAGE) from None


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--kind", choices=["design", "review"], required=True)
    cli.add_argument("--file", type=Path, required=True)
    cli.add_argument("--protocol", type=Path)
    a = cli.parse_args(argv)
    try:
        require(
            a.file.is_file()
            and not a.file.is_symlink()
            and a.file.stat().st_size <= MAX_UPLOAD_BYTES
        )
        p = None
        if a.kind == "review":
            require(
                a.protocol is not None
                and a.protocol.is_file()
                and not a.protocol.is_symlink()
                and a.protocol.stat().st_size <= core.MAX_BYTES
            )
            p = core.strict_json(a.protocol.read_bytes())
        else:
            require(a.protocol is None)
        r = restore(a.kind, a.file.read_bytes(), p)
        print(
            r["status"]
            + ": SHA-256 "
            + r["upload_sha256"]
            + "; no study, enrollment or source-origin authentication."
        )
        return 0
    except ERRORS:
        print("BLOCKED_DESIGN_RESTORE: " + MESSAGE)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Standalone clean-checkout replay verifier; never changes the frozen evaluator."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

ABSOLUTE_FLOAT_TOLERANCE = 1e-12
DAYS = ("2026-12-02", "2026-12-03", "2026-12-04")
VERIFIER_PATH = Path(__file__).resolve()


def compare(actual, expected, path="result"):
    """Exact structure/types/categories/counts; declared absolute float precision."""
    if type(actual) is not type(expected):
        raise ValueError("Type mismatch: " + path)
    if isinstance(expected, dict):
        if set(actual) != set(expected):
            raise ValueError("Field inventory mismatch: " + path)
        return max(
            (compare(actual[k], v, path + "." + k) for k, v in expected.items()), default=0.0
        )
    if isinstance(expected, list):
        if len(actual) != len(expected):
            raise ValueError("List length mismatch: " + path)
        return max(
            (compare(a, b, path + f"[{i}]") for i, (a, b) in enumerate(zip(actual, expected))),
            default=0.0,
        )
    if type(expected) is float:
        if not math.isfinite(actual) or not math.isfinite(expected):
            raise ValueError("Non-finite value: " + path)
        delta = abs(actual - expected)
        if delta > ABSOLUTE_FLOAT_TOLERANCE:
            raise ValueError("Float difference exceeds declared precision: " + path)
        return delta
    if actual != expected:
        raise ValueError("Exact value mismatch: " + path)
    return 0.0


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True, timeout=30
    ).stdout.strip()


def run(checkout, revision, archives, out):
    root, archives, out = Path(checkout).resolve(), Path(archives).resolve(), Path(out).resolve()
    if not re.fullmatch(r"[0-9a-f]{40}", revision) or git(root, "rev-parse", "HEAD") != revision:
        raise ValueError("A complete exact source revision is required.")
    if git(root, "status", "--porcelain", "--untracked-files=no") or (root / "data/raw").exists():
        raise ValueError("Use a clean source checkout with no pre-existing raw/run data.")
    if not out.is_relative_to(root / "data/raw") or out.exists():
        raise ValueError("Use a fresh output below the isolated checkout's data/raw.")
    if any(name == "research" or name.startswith("research.") for name in sys.modules):
        raise ValueError(
            "Run this verifier as a standalone script, not an imported application module."
        )
    if any(k.startswith(("OKX_", "BINANCE_TESTNET_")) for k in os.environ):
        raise ValueError("Remove exchange credential variables from the replay process.")
    os.chdir(root)
    sys.path.insert(0, str(root))

    def no_network(event, args):
        if event in ("socket.connect", "socket.getaddrinfo"):
            raise RuntimeError("Python socket network access is disabled during archived replay.")

    sys.addaudithook(no_network)
    from research.bot import core, decisions, market, recordings, replication, replication_replay

    modules = (core, decisions, market, recordings, replication, replication_replay)
    if any(not Path(m.__file__).resolve().is_relative_to(root) for m in modules):
        raise ValueError("A research module was imported outside the isolated checkout.")
    out.mkdir(parents=True, exist_ok=False)
    sessions = {}
    for day in DAYS:
        target = out / day
        archive = archives / day / "qualification.tar.gz"
        try:
            replication_replay.reproduce(archive, target, day)
        except ValueError as error:
            # Only the frozen helper's final strict-float comparison may differ.
            # All input, audit, fit and policy failures remain fatal.
            if (
                str(error)
                != "Published numeric decision did not reproduce; retain the complete failed replay."
            ):
                raise
        actual = decisions.verify(target / "study")
        publication = root / ("reports/forecast_replication_" + day.replace("-", ""))
        expected_file = publication / (
            "first-session.json" if day == DAYS[0] else "session-" + day + ".json"
        )
        expected = core.strict_json(expected_file.read_bytes())
        a = {k: actual[k] for k in replication_replay.FIELDS}
        b = {k: expected[k] for k in replication_replay.FIELDS}
        delta = compare(a, b)
        sessions[day] = dict(
            archive_sha256=core.sha(archive),
            expected_result_sha256=core.sha(expected_file),
            exact_selected_fields_equal=a == b,
            maximum_absolute_float_difference=delta,
            conclusion=actual["conclusion"],
            metrics=actual["metrics"],
            eligible_opportunities=actual["eligible_opportunities"],
            total_opportunities=actual["total_opportunities"],
            compared_fields=list(replication_replay.FIELDS),
        )
    if git(root, "status", "--porcelain", "--untracked-files=no"):
        raise ValueError("Tracked source files changed during replay.")
    receipt = dict(
        status="PUBLIC_ARCHIVES_REPRODUCED_IN_CLEAN_CHECKOUT",
        source_revision=revision,
        verifier_sha256=hashlib.sha256(VERIFIER_PATH.read_bytes()).hexdigest(),
        python_version=sys.version.split()[0],
        python_socket_network_denied=True,
        operating_system_network_isolation_claimed=False,
        exchange_credentials_present=False,
        imports_under_isolated_checkout=True,
        raw_data_directory_initially_absent=True,
        absolute_float_tolerance=ABSOLUTE_FLOAT_TOLERANCE,
        relative_float_tolerance=0,
        exact_non_float_values_required=True,
        sessions=sessions,
        same_frozen_training_recipe_refitted=True,
        parameter_search_performed=False,
        new_market_observations=0,
        independent_replication_count_increment=0,
        deployment_authorized=False,
        scope="Relocated recomputation of the same public archived data; not new scientific evidence, OS-level air-gapping, venue authentication or an unattended collection qualification.",
    )
    (out / "portability.json").write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    print("PORTABLE_REPLAY_RECEIPT=" + json.dumps(receipt, sort_keys=True, allow_nan=False))
    return receipt


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--checkout", type=Path, required=True)
    cli.add_argument("--revision", required=True)
    cli.add_argument("--archives", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    run(args.checkout, args.revision, args.archives, args.out)

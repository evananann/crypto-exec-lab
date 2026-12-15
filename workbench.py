"""Launch the local research workbench from any directory using this checkout."""

import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
MODULES = ("numpy", "pandas", "matplotlib", "yaml", "websocket")
RESERVED_PORTS = {8000, 8001, 8080, 8081, 8082, 8083, 8085, 9222, 31460, 50002}
PROBE = r"""
import importlib.util, json, pathlib, sys
root = pathlib.Path(sys.argv[1]).resolve()
missing = [name for name in ("numpy", "pandas", "matplotlib", "yaml", "websocket") if importlib.util.find_spec(name) is None]
found = False
try:
    spec = importlib.util.find_spec("research.bot")
    found = spec is not None and spec.origin is not None and pathlib.Path(spec.origin).resolve().is_relative_to(root / "research")
except (ImportError, ValueError, AttributeError):
    pass
print(json.dumps(dict(python_version=list(sys.version_info[:3]), missing_dependencies=missing, checkout_import_found=found)))
"""


def interpreter():
    relative = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    candidate = ROOT / ".venv" / relative
    # Keep the venv entry path: resolving its symlink can lose pyvenv.cfg selection.
    return str(candidate) if candidate.is_file() else sys.executable


def launch_plan(store=None, port=3000):
    if not (ROOT / "research/bot/__main__.py").is_file() or not (ROOT / "uv.lock").is_file():
        raise ValueError("Use workbench.py from a complete crypto-exec-lab checkout.")
    if type(port) is not int or not 1024 <= port <= 65535 or port in RESERVED_PORTS:
        raise ValueError("Choose a nonreserved loopback port, for example 3000 or 3050.")
    selected = (
        ROOT.parent / "private-model-store" if store is None else Path(store).expanduser().resolve()
    )
    selected = selected.resolve()
    if selected.is_relative_to(ROOT.resolve()):
        raise ValueError(
            "Choose a private --store outside the repository; existing stores are never moved."
        )
    if selected.exists() and not selected.is_dir():
        raise ValueError("The selected private store must be a directory.")
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(ROOT) + (
        os.pathsep + environment["PYTHONPATH"] if environment.get("PYTHONPATH") else ""
    )
    python = interpreter()
    return dict(
        python=python,
        repository=str(ROOT),
        private_store=str(selected),
        host="127.0.0.1",
        port=port,
        command=[
            python,
            "-m",
            "research.bot",
            "serve",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--store",
            str(selected),
        ],
        environment=environment,
    )


def readiness(plan):
    try:
        process = subprocess.run(
            [plan["python"], "-c", PROBE, str(ROOT)],
            cwd=ROOT,
            env=plan["environment"],
            capture_output=True,
            timeout=30,
        )
        if process.returncode != 0 or len(process.stdout) > 8192:
            raise ValueError("Runtime probe did not complete")
        probe = json.loads(process.stdout)
        if type(probe) is not dict or set(probe) != {
            "python_version",
            "missing_dependencies",
            "checkout_import_found",
        }:
            raise ValueError("Runtime probe did not verify")
        version = probe["python_version"]
        missing = probe["missing_dependencies"]
        if not (
            type(version) is list
            and len(version) == 3
            and all(type(v) is int and v >= 0 for v in version)
        ):
            raise ValueError("Runtime probe did not verify")
        if (
            type(missing) is not list
            or len(missing) != len(set(missing))
            or any(v not in MODULES for v in missing)
            or type(probe["checkout_import_found"]) is not bool
        ):
            raise ValueError("Runtime probe did not verify")
        ready = version[:2] >= [3, 11] and not missing and probe["checkout_import_found"]
        return dict(
            status="READY_TO_START_LOCAL_WORKBENCH" if ready else "ENVIRONMENT_SETUP_REQUIRED",
            python=plan["python"],
            python_version=".".join(map(str, version)),
            missing_dependencies=missing,
            checkout_import_found=probe["checkout_import_found"],
            repository=plan["repository"],
            private_store=plan["private_store"],
            url=f"http://127.0.0.1:{plan['port']}",
            server_started=False,
            private_store_created=False,
            dependency_versions_lock_verified=False,
            port_availability_checked=False,
            account_actions_performed=0,
        )
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return dict(
            status="RUNTIME_CHECK_FAILED",
            python=plan["python"],
            repository=plan["repository"],
            private_store=plan["private_store"],
            server_started=False,
            private_store_created=False,
            account_actions_performed=0,
        )


def setup_instruction():
    arguments = ["uv", "sync", "--frozen", "--directory", str(ROOT)]
    return subprocess.list2cmdline(arguments) if os.name == "nt" else shlex.join(arguments)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--store",
        type=Path,
        help="Private directory outside the checkout; relative paths use your calling directory",
    )
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check Python, dependency presence and checkout import without starting the server or creating the store",
    )
    a = parser.parse_args(argv)
    try:
        plan = launch_plan(a.store, a.port)
    except (OSError, ValueError) as error:
        print("WORKBENCH_SETUP_REQUIRED: " + str(error), file=sys.stderr)
        return 2
    result = readiness(plan)
    if a.check:
        print(json.dumps(result, sort_keys=True, indent=2))
    if result["status"] != "READY_TO_START_LOCAL_WORKBENCH":
        print(
            "Workbench environment is not ready. Set up this checkout with:\n  "
            + setup_instruction(),
            file=sys.stderr,
        )
        return 2
    if a.check:
        return 0
    print("Starting the local research workbench at " + result["url"], flush=True)
    print(
        "Private store: " + plan["private_store"] + " (existing stores are never moved)", flush=True
    )
    print("Stop with Ctrl+C. This starts no collection or account actions.", flush=True)
    try:
        os.chdir(ROOT)
        os.execve(plan["python"], plan["command"], plan["environment"])
    except OSError:
        print(
            "WORKBENCH_START_FAILED: verify the project environment and selected private store.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

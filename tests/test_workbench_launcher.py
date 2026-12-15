"""Source-aware launch without cwd assumptions, implicit installs or store migration."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import workbench as launcher


class LaunchPlanTests(unittest.TestCase):
    def test_default_store_is_a_stable_private_sibling(self):
        a = launcher.launch_plan()
        self.assertEqual(Path(a["private_store"]), launcher.ROOT.parent / "private-model-store")
        self.assertFalse(Path(a["private_store"]).is_relative_to(launcher.ROOT))
        self.assertEqual(a["host"], "127.0.0.1")
        self.assertIn(str(launcher.ROOT), a["environment"]["PYTHONPATH"].split(os.pathsep))

    def test_default_is_independent_of_calling_directory(self):
        before = launcher.launch_plan()["private_store"]
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            try:
                os.chdir(tmp)
                after = launcher.launch_plan()["private_store"]
            finally:
                os.chdir(old)
        self.assertEqual(before, after)

    def test_explicit_relative_store_uses_calling_directory_not_child_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            try:
                os.chdir(tmp)
                r = launcher.launch_plan(Path("private data"))
            finally:
                os.chdir(old)
            self.assertEqual(Path(r["private_store"]), Path(tmp) / "private data")
            self.assertIn(str(Path(tmp) / "private data"), r["command"])
            self.assertFalse((Path(tmp) / "private data").exists())

    def test_repository_store_invalid_ports_and_non_directory_store_block(self):
        for port in (80, 8080, 0, 65536, True):
            with self.subTest(port=port), self.assertRaises(ValueError):
                launcher.launch_plan(port=port)
        with self.assertRaises(ValueError):
            launcher.launch_plan(launcher.ROOT / "data/raw/test")
        with tempfile.NamedTemporaryFile() as f:
            with self.assertRaises(ValueError):
                launcher.launch_plan(Path(f.name))

    def test_project_venv_is_preferred_and_its_path_is_not_resolved_away(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(launcher, "ROOT", Path(tmp)):
            relative = "Scripts/python.exe" if os.name == "nt" else "bin/python"
            candidate = Path(tmp) / ".venv" / relative
            candidate.parent.mkdir(parents=True)
            candidate.write_text("fixture only")
            self.assertEqual(launcher.interpreter(), str(candidate))
            candidate.unlink()
            self.assertEqual(launcher.interpreter(), sys.executable)

    def test_missing_checkout_is_reported_before_attempting_a_probe(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(launcher, "ROOT", Path(tmp)),
            patch.object(launcher, "readiness", side_effect=AssertionError("no probe")),
            redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(launcher.main(["--check"]), 2)


class ReadinessTests(unittest.TestCase):
    def result(self, **extra):
        return Mock(
            returncode=0,
            stdout=json.dumps(
                dict(
                    python_version=[3, 12, 1],
                    missing_dependencies=[],
                    checkout_import_found=True,
                    **extra,
                )
            ).encode(),
        )

    def test_check_reports_import_and_environment_without_creating_store_or_exec(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "not-created"
            out = io.StringIO()
            with (
                patch.object(launcher.subprocess, "run", return_value=self.result()) as probe,
                patch.object(launcher.os, "execve", side_effect=AssertionError("must not start")),
                redirect_stdout(out),
            ):
                self.assertEqual(launcher.main(["--check", "--store", str(store)]), 0)
            r = json.loads(out.getvalue())
            self.assertEqual(r["status"], "READY_TO_START_LOCAL_WORKBENCH")
            self.assertFalse(r["server_started"])
            self.assertFalse(r["private_store_created"])
            self.assertFalse(r["dependency_versions_lock_verified"])
            self.assertFalse(r["port_availability_checked"])
            self.assertFalse(store.exists())
            self.assertEqual(probe.call_args.kwargs["cwd"], launcher.ROOT)

    def test_missing_dependencies_old_python_or_wrong_research_package_block(self):
        for change in (
            dict(missing_dependencies=["numpy"]),
            dict(python_version=[3, 10, 12]),
            dict(checkout_import_found=False),
        ):
            payload = dict(
                python_version=[3, 12, 1], missing_dependencies=[], checkout_import_found=True
            )
            payload.update(change)
            response = Mock(returncode=0, stdout=json.dumps(payload).encode())
            out = io.StringIO()
            err = io.StringIO()
            with (
                patch.object(launcher.subprocess, "run", return_value=response),
                patch.object(launcher.os, "execve", side_effect=AssertionError("no start")),
                redirect_stdout(out),
                redirect_stderr(err),
            ):
                self.assertEqual(launcher.main(["--check"]), 2)
            self.assertEqual(json.loads(out.getvalue())["status"], "ENVIRONMENT_SETUP_REQUIRED")
            self.assertIn("uv sync --frozen", err.getvalue())

    def test_unrunnable_timeout_nonfinite_shape_and_large_probe_output_are_sanitized(self):
        outputs = (
            Mock(returncode=1, stdout=b"secret private path"),
            Mock(returncode=0, stdout=b"x" * 9000),
            Mock(returncode=0, stdout=b'{"bad":true}'),
            Mock(returncode=0, stdout=b"not json"),
        )
        for response in outputs:
            with patch.object(launcher.subprocess, "run", return_value=response):
                r = launcher.readiness(launcher.launch_plan())
            self.assertEqual(r["status"], "RUNTIME_CHECK_FAILED")
            self.assertNotIn("secret private path", json.dumps(r))
        for error in (OSError("private executable"), subprocess.TimeoutExpired("probe", 30)):
            with patch.object(launcher.subprocess, "run", side_effect=error):
                self.assertEqual(
                    launcher.readiness(launcher.launch_plan())["status"], "RUNTIME_CHECK_FAILED"
                )

    def test_launch_changes_child_context_and_execs_selected_interpreter_without_shell(self):
        plan = launcher.launch_plan()
        report = dict(status="READY_TO_START_LOCAL_WORKBENCH", url="http://127.0.0.1:3000")
        with (
            patch.object(launcher, "readiness", return_value=report),
            patch.object(launcher.os, "chdir") as chdir,
            patch.object(launcher.os, "execve") as execute,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(launcher.main([]), 0)
        chdir.assert_called_once_with(launcher.ROOT)
        self.assertEqual(execute.call_count, 1)
        arguments = execute.call_args.args
        self.assertEqual(arguments[0], plan["python"])
        self.assertEqual(arguments[1], plan["command"])
        # Never include the inherited environment values in assertion output.
        self.assertEqual(set(arguments[2]), set(plan["environment"]))
        self.assertEqual(arguments[2]["PYTHONPATH"], plan["environment"]["PYTHONPATH"])
        self.assertEqual(plan["command"][1:4], ["-m", "research.bot", "serve"])

    def test_failed_exec_has_no_automatic_install_retry_or_port_change(self):
        report = dict(status="READY_TO_START_LOCAL_WORKBENCH", url="http://127.0.0.1:3000")
        out = io.StringIO()
        err = io.StringIO()
        with (
            patch.object(launcher, "readiness", return_value=report),
            patch.object(launcher.os, "chdir"),
            patch.object(
                launcher.os, "execve", side_effect=OSError("private startup failure")
            ) as execute,
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            self.assertEqual(launcher.main([]), 2)
        self.assertEqual(execute.call_count, 1)
        self.assertNotIn("private startup failure", err.getvalue())

    def test_real_probe_from_an_unrelated_directory_finds_checkout_and_creates_no_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "private"
            r = subprocess.run(
                [
                    sys.executable,
                    str(launcher.ROOT / "workbench.py"),
                    "--check",
                    "--store",
                    str(store),
                ],
                cwd=tmp,
                capture_output=True,
                timeout=45,
            )
            self.assertEqual(r.returncode, 0, r.stderr.decode())
            result = json.loads(r.stdout)
            self.assertTrue(result["checkout_import_found"])
            self.assertEqual(result["repository"], str(launcher.ROOT))
            self.assertFalse(store.exists())


if __name__ == "__main__":
    unittest.main()

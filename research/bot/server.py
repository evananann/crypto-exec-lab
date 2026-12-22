"""Loopback-only research UI with bounded uploads, private runs and checked recovery."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
from threading import Lock
from uuid import uuid4

from research.bot import core, decisions, challengers

MAX_JOBS = 100


def handler(store, recordings_dir=None):
    store = Path(store)
    if store.is_symlink():
        raise ValueError("use a private regular run directory")
    store.mkdir(parents=True, exist_ok=True, mode=0o700)
    inbox = Path(recordings_dir) if recordings_dir is not None else store / "recordings"
    if inbox.is_symlink():
        raise ValueError("use a regular recording inbox")
    gate = Lock()
    chart_replay_gate = Lock()

    class Handler(BaseHTTPRequestHandler):
        server_version = "ResearchLab/1"

        def log_message(self, *args):
            pass  # Never log uploaded ledgers, questions, headers or credentials.

        def send(self, status, body, mime="application/json"):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
            )
            try:
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass  # A closed browser does not invalidate or restart a retained request.

        def response(self, status, value):
            self.send(status, core.encoded(value))

        def local(self):
            port = self.server.server_address[1]
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            return self.headers.get("Host") in hosts and self.headers.get("Origin") in (
                None,
                *("http://" + h for h in hosts),
            )

        def do_GET(self):
            if not self.local():
                self.response(403, {"error": "Local origin required."})
                return
            if self.path in (
                "/current-decision.html",
                "/current-decision.json",
                "/current-decision.pdf",
            ):
                from research.bot import current_decision
                from research.decision_study.okx_demo import DemoError

                try:
                    result = current_decision.verify(current_decision.PUBLICATION)
                    if self.path.endswith(".json"):
                        self.response(200, result)
                    elif self.path.endswith(".pdf"):
                        self.send(
                            200,
                            current_decision.pdf(current_decision.memo(result)),
                            "application/pdf",
                        )
                    else:
                        page = current_decision.generated(result)["report.html"]
                        self.send(
                            200,
                            page.replace(
                                b"href='research-memo.pdf'", b"href='/current-decision.pdf'"
                            ),
                            "text/html; charset=utf-8",
                        )
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    core.StudyError,
                    DemoError,
                ):
                    self.response(
                        409,
                        dict(
                            conclusion="BLOCKED_CURRENT_RESEARCH_DECISION",
                            message="A required source package, method or presentation did not verify.",
                        ),
                    )
                return
            if self.path in ("/account-fees.html", "/account-fees.json"):
                from research.bot import account_fees

                try:
                    result = account_fees.verify(account_fees.PUBLICATION)
                    if self.path.endswith(".json"):
                        self.response(200, result)
                    else:
                        self.send(
                            200, account_fees.render(result)[1].encode(), "text/html; charset=utf-8"
                        )
                except (OSError, ValueError, KeyError, TypeError, ArithmeticError):
                    self.response(
                        409,
                        dict(
                            conclusion="BLOCKED_ACCOUNT_FEES",
                            message="The fixed account fee snapshot, instrument identity or fee-group mapping did not verify.",
                        ),
                    )
                return
            if self.path in ("/spot-error-attribution.html", "/spot-error-attribution.json"):
                from research.bot import spot_error_attribution
                from research.decision_study.okx_demo import DemoError

                try:
                    result = spot_error_attribution.verify(spot_error_attribution.PUBLICATION)
                    if self.path.endswith(".json"):
                        self.response(200, result)
                    else:
                        self.send(
                            200,
                            spot_error_attribution.render(result)[1].encode(),
                            "text/html; charset=utf-8",
                        )
                except (OSError, ValueError, KeyError, TypeError, ArithmeticError, DemoError):
                    self.response(
                        409,
                        dict(
                            conclusion="BLOCKED_NATIVE_ATTRIBUTION",
                            message="The retained spot sources, native units or exact accounting identities did not verify.",
                        ),
                    )
                return
            if self.path in ("/spot-repeat.html", "/spot-repeat.json"):
                from research.bot import spot_repeat

                try:
                    result = spot_repeat.verify(spot_repeat.PUBLICATION)
                    if self.path.endswith(".json"):
                        self.response(200, result)
                    else:
                        self.send(
                            200, spot_repeat.render(result)[1].encode(), "text/html; charset=utf-8"
                        )
                except (OSError, ValueError, KeyError, TypeError, ArithmeticError):
                    self.response(
                        409,
                        dict(
                            conclusion="BLOCKED_SPOT_REPEAT",
                            message="The fixed redacted spot observations, source methods or accounting did not verify.",
                        ),
                    )
                return
            if self.path in (
                "/case-bootstrap-diagnostic.html",
                "/case-bootstrap-diagnostic.json",
                "/case-bootstrap-diagnostic.svg",
            ):
                from research.bot import case_bootstrap_diagnostic as diagnostic

                try:
                    result = diagnostic.verify(diagnostic.PUBLICATION)
                    if self.path.endswith(".json"):
                        self.response(200, result)
                    elif self.path.endswith(".svg"):
                        self.send(
                            200,
                            (diagnostic.PUBLICATION / "operating-characteristics.svg").read_bytes(),
                            "image/svg+xml",
                        )
                    else:
                        self.send(
                            200, diagnostic.render(result)[1].encode(), "text/html; charset=utf-8"
                        )
                except (OSError, ValueError, KeyError, TypeError, ArithmeticError):
                    self.response(
                        409,
                        dict(
                            conclusion="BLOCKED_METHOD_DIAGNOSTIC",
                            message="The fixed synthetic recipe, source methods or publication runtime did not verify. No coverage qualification is available.",
                        ),
                    )
                return
            if self.path == "/constant-controls.html":
                from research.bot import constant_controls

                try:
                    result = constant_controls.verify(constant_controls.PUBLICATION)
                    self.send(
                        200,
                        constant_controls.render(result)[1].encode(),
                        "text/html; charset=utf-8",
                    )
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                    UnicodeError,
                ):
                    self.response(
                        409, dict(error="Training constant control diagnostic did not verify.")
                    )
                return
            if self.path == "/retained-model-ablation.html":
                from research.bot import retained_model_ablation

                try:
                    result = retained_model_ablation.verify(retained_model_ablation.PUBLICATION)
                    self.send(
                        200,
                        retained_model_ablation.render(result)[1].encode(),
                        "text/html; charset=utf-8",
                    )
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                    UnicodeError,
                ):
                    self.response(
                        409, dict(error="Retained development model evidence did not verify.")
                    )
                return
            if self.path == "/compute-recovery.html":
                from research.bot import compute_recovery

                try:
                    result = compute_recovery.verify(compute_recovery.PUBLICATION)
                    self.send(
                        200, compute_recovery.render(result)[1].encode(), "text/html; charset=utf-8"
                    )
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                    UnicodeError,
                ):
                    self.response(409, dict(error="Compute recovery observations did not verify."))
                return
            if self.path == "/compute-timing.html":
                from research.bot import compute_timing

                try:
                    result = compute_timing.verify(compute_timing.PUBLICATION)
                    self.send(
                        200, compute_timing.render(result)[1].encode(), "text/html; charset=utf-8"
                    )
                except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
                    self.response(409, dict(error="Recorded computation timing did not verify."))
                return
            if self.path == "/training-standardization.html":
                from research.bot import training_standardization

                try:
                    result = training_standardization.verify(training_standardization.PUBLICATION)
                    self.send(
                        200,
                        training_standardization.render(result)[1].encode(),
                        "text/html; charset=utf-8",
                    )
                except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
                    self.response(409, dict(error="Training-only standardization did not verify."))
                return
            if self.path == "/microstructure-ablation.html":
                from research.bot import microstructure_ablation

                try:
                    result = microstructure_ablation.verify(microstructure_ablation.PUBLICATION)
                    self.send(
                        200,
                        microstructure_ablation.render(result)[1].encode(),
                        "text/html; charset=utf-8",
                    )
                except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
                    self.response(409, dict(error="Development feature ablation did not verify."))
                return
            if self.path == "/causal-microstructure.html":
                from research.bot import source_microstructure

                try:
                    result = source_microstructure.verify(source_microstructure.PUBLICATION)
                    self.send(
                        200,
                        source_microstructure.render(result)[1].encode(),
                        "text/html; charset=utf-8",
                    )
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                    EOFError,
                ):
                    self.response(409, dict(error="Causal microstructure features did not verify."))
                return
            if self.path == "/source-model-features.html":
                from research.bot import source_model_features

                try:
                    result = source_model_features.verify(source_model_features.PUBLICATION)
                    self.send(
                        200,
                        source_model_features.render(result)[1].encode(),
                        "text/html; charset=utf-8",
                    )
                except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
                    self.response(
                        409, dict(error="Retained source-feature arithmetic did not verify.")
                    )
                return
            if self.path == "/prelabel-models.html":
                from research.bot import prelabel_models

                try:
                    prelabel_models.verify_demonstration(prelabel_models.PUBLICATION)
                    self.send(
                        200,
                        (prelabel_models.PUBLICATION / "report.html").read_bytes(),
                        "text/html; charset=utf-8",
                    )
                except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
                    self.response(
                        409, dict(error="Synthetic frozen-model workflow did not verify.")
                    )
                return
            if self.path == "/paired-missingness.html":
                from research.bot import paired_missingness

                try:
                    paired_missingness.verify_demonstration(paired_missingness.PUBLICATION)
                    self.send(
                        200,
                        (paired_missingness.PUBLICATION / "report.html").read_bytes(),
                        "text/html; charset=utf-8",
                    )
                except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
                    self.response(
                        409, dict(error="Synthetic paired missingness audit did not verify.")
                    )
                return
            if self.path == "/cost-gate-trial.html":
                from research.bot import cost_gate_trial

                try:
                    cost_gate_trial.verify_demonstration(cost_gate_trial.PUBLICATION)
                    self.send(
                        200,
                        (cost_gate_trial.PUBLICATION / "report.html").read_bytes(),
                        "text/html; charset=utf-8",
                    )
                except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
                    self.response(409, dict(error="Synthetic policy trial did not verify."))
                return
            if self.path in ("/cost-gate-proposal.html", "/cost-gate-proposal.json"):
                from research.bot import cost_gate_proposal

                try:
                    result = cost_gate_proposal.verify(cost_gate_proposal.PUBLICATION)
                    if self.path.endswith(".json"):
                        self.send(200, cost_gate_proposal.SPEC.read_bytes())
                    else:
                        self.send(
                            200,
                            cost_gate_proposal.render(result)[1].encode(),
                            "text/html; charset=utf-8",
                        )
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        409, dict(error="Unregistered cost-gate proposal did not verify.")
                    )
                return
            if self.path == "/execution-attribution.html":
                from research.bot import execution_attribution

                if not chart_replay_gate.acquire(blocking=False):
                    self.response(409, dict(error="An audited chart report is already running."))
                    return
                try:
                    result = execution_attribution.verify(execution_attribution.PUBLICATION)
                    svg = execution_attribution.chart(result)
                    reply = (
                        200,
                        execution_attribution.render(result, svg)[1].encode(),
                        "text/html; charset=utf-8",
                    )
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    reply = (
                        409,
                        core.encoded(dict(error="Execution cost attribution did not reconcile.")),
                        "application/json",
                    )
                finally:
                    chart_replay_gate.release()
                self.send(*reply)
                return
            if self.path == "/released-forecast-execution.html":
                from research.bot import released_execution

                try:
                    result = released_execution.verify(released_execution.PUBLICATION)
                    self.send(
                        200,
                        released_execution.render(result)[1].encode(),
                        "text/html; charset=utf-8",
                    )
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(409, dict(error="Retained execution diagnostic did not verify."))
                return
            if self.path in ("/bootstrap-diagnostic", "/bootstrap-diagnostic.html"):
                from research.bot import bootstrap_diagnostic

                if not chart_replay_gate.acquire(blocking=False):
                    self.response(409, dict(error="An audited chart report is already running."))
                    return
                try:
                    value = bootstrap_diagnostic.verify(bootstrap_diagnostic.PUBLICATION)
                    if self.path.endswith(".html"):
                        reply = (
                            200,
                            bootstrap_diagnostic.render(value)[1].encode(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        reply = (200, core.encoded(value), "application/json")
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    reply = (
                        400,
                        core.encoded(
                            dict(
                                conclusion="BLOCKED_BOOTSTRAP_DIAGNOSTIC",
                                message="The fixed synthetic recipe, original methods or retained operating-characteristic report did not reproduce.",
                            )
                        ),
                        "application/json",
                    )
                finally:
                    chart_replay_gate.release()
                self.send(*reply)
                return
            if self.path in ("/campaign", "/recordings", "/jobs"):
                from research.bot import workbench

                try:
                    value = (
                        workbench.campaign()
                        if self.path == "/campaign"
                        else workbench.inventory(inbox)
                        if self.path == "/recordings"
                        else workbench.jobs(store)
                    )
                    self.response(200, value)
                except (core.StudyError, OSError, ValueError, KeyError, TypeError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTEGRITY",
                            message="Workbench evidence did not verify; original inputs were preserved.",
                        ),
                    )
                return
            if self.path == "/study-library":
                from research.bot import study_library

                try:
                    self.response(200, study_library.catalog())
                except (core.StudyError, OSError, ValueError, TypeError, KeyError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_STUDY_LIBRARY",
                            message="Supported templates did not match the current engine contract.",
                        ),
                    )
                return
            if self.path in ("/fill-validation-history", "/fill-validation-history.html"):
                from research.bot import maker_fill_history

                try:
                    value = maker_fill_history.assess(store)
                    if self.path.endswith(".html"):
                        self.send(
                            200,
                            maker_fill_history.render(value)[1].encode(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(200, value)
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    TypeError,
                    KeyError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_FILL_HISTORY",
                            message="Retained files, code or audit budgets did not verify. Preserve the store.",
                        ),
                    )
                return
            if self.path == "/fill-validation-example":
                from research.bot import maker_fill_case

                self.response(
                    200, dict(inputs=maker_fill_case.encoded_example(), evidence_kind="synthetic")
                )
                return
            if self.path == "/fill-validations" or self.path.startswith("/fill-validations/"):
                from research.bot import maker_fill_case

                try:
                    intakes, results = (
                        store / name
                        for name in ("fill-validation-inputs", "fill-validation-results")
                    )
                    if any(
                        p.is_symlink() or (p.exists() and not p.is_dir())
                        for p in (intakes, results)
                    ):
                        raise ValueError("Invalid validation store")
                    if self.path == "/fill-validations":
                        ids = sorted(
                            {
                                p.name
                                for parent in (intakes, results)
                                if parent.exists()
                                for p in parent.iterdir()
                                if re.fullmatch(r"[0-9a-f]{32}", p.name)
                            }
                        )
                        self.response(
                            200,
                            dict(
                                cases=[
                                    dict(
                                        id=id,
                                        status="RESULT_REQUIRES_VERIFICATION"
                                        if (results / id / "checksums.json").is_file()
                                        else "INCOMPLETE_RETAINED"
                                        if (results / id).exists()
                                        else "REVIEW_REQUIRES_VERIFICATION"
                                        if (intakes / id / "checksums.json").is_file()
                                        else "INCOMPLETE_RETAINED",
                                    )
                                    for id in ids[:MAX_JOBS]
                                ],
                                truncated=len(ids) > MAX_JOBS,
                                independent_replication_count=None,
                            ),
                        )
                        return
                    match = re.fullmatch(
                        r"/fill-validations/([0-9a-f]{32})(/report\.html)?", self.path
                    )
                    if not match:
                        self.response(404, dict(error="Unknown fill validation resource."))
                        return
                    if match[2]:
                        value = maker_fill_case.verify(intakes / match[1], results / match[1])
                        self.send(
                            200,
                            maker_fill_case.render(value)[1].encode(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(
                            200,
                            dict(
                                intake_id=match[1],
                                review=maker_fill_case.verify_review(intakes / match[1]),
                            ),
                        )
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_FILL_VALIDATION",
                            message="Retained evidence did not verify. Preserve inputs and incomplete attempts.",
                        ),
                    )
                return
            if self.path in ("/maker-fill-uncertainty", "/maker-fill-uncertainty.html"):
                from research.bot import maker_fill_uncertainty

                try:
                    value = maker_fill_uncertainty.example()
                    if self.path.endswith(".html"):
                        self.send(
                            200,
                            maker_fill_uncertainty.render(value)[1].encode(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(200, value)
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_UNCERTAINTY",
                            message="Clock plan and benchmark inputs did not reconcile.",
                        ),
                    )
                return
            if self.path in ("/maker-development-baseline", "/maker-development-baseline.html"):
                from research.bot import maker_development_baseline

                try:
                    value = maker_development_baseline.example()
                    if self.path.endswith(".html"):
                        self.send(
                            200,
                            maker_development_baseline.render(value)[1].encode(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(200, value)
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_DEVELOPMENT_BENCHMARK",
                            message="Declared split and lifecycle inputs did not reconcile.",
                        ),
                    )
                return
            if self.path in ("/maker-fill-calibration", "/maker-fill-calibration.html"):
                from research.bot import maker_fill_calibration

                try:
                    value = maker_fill_calibration.example()
                    if self.path.endswith(".html"):
                        self.send(
                            200,
                            maker_fill_calibration.render(value)[1].encode(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(200, value)
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_CALIBRATION",
                            message="Synthetic fill-prediction inputs did not reconcile.",
                        ),
                    )
                return
            if self.path in ("/maker-history", "/maker-history.html"):
                from research.bot import maker_history

                try:
                    value = maker_history.assess(store)
                    if self.path.endswith(".html"):
                        self.send(
                            200, maker_history.render(value)[1].encode(), "text/html; charset=utf-8"
                        )
                    else:
                        self.response(200, value)
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_HISTORY",
                            message="Maker history could not be checked within its integrity and size limits.",
                        ),
                    )
                return
            if self.path == "/examples/maker-economics-synthetic.json":
                from research.bot.maker_economics import EXAMPLE

                self.send(200, EXAMPLE.read_bytes())
                return
            if self.path == "/maker-intakes" or self.path.startswith("/maker-intakes/"):
                from research.bot import maker_intake

                try:
                    intakes = store / "maker-intakes"
                    if intakes.is_symlink() or (intakes.exists() and not intakes.is_dir()):
                        raise ValueError("Invalid intake store")
                    if self.path == "/maker-intakes":
                        entries = []
                        for root in sorted(intakes.iterdir()) if intakes.exists() else []:
                            if (
                                re.fullmatch(r"[0-9a-f]{32}", root.name)
                                and root.is_dir()
                                and not root.is_symlink()
                            ):
                                entries.append(
                                    dict(
                                        id=root.name,
                                        status="REVIEW_REQUIRES_VERIFICATION"
                                        if (root / "checksums.json").is_file()
                                        else "INCOMPLETE_RETAINED",
                                    )
                                )
                            if len(entries) >= MAX_JOBS:
                                break
                        self.response(200, dict(intakes=entries))
                        return
                    match = re.fullmatch(r"/maker-intakes/([0-9a-f]{32})", self.path)
                    if not match:
                        self.response(404, dict(error="Unknown intake resource."))
                        return
                    self.response(
                        200,
                        dict(intake_id=match[1], review=maker_intake.verify(intakes / match[1])),
                    )
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTAKE",
                            message="Prepared evidence did not verify. Preserve the retained files.",
                        ),
                    )
                return
            if self.path == "/maker-cases" or self.path.startswith("/maker-cases/"):
                from research.bot import maker_case

                try:
                    cases = store / "maker-cases"
                    if cases.is_symlink() or (cases.exists() and not cases.is_dir()):
                        raise ValueError("Invalid case store")
                    if self.path == "/maker-cases":
                        entries = []
                        for root in sorted(cases.iterdir()) if cases.exists() else []:
                            if (
                                re.fullmatch(r"[0-9a-f]{32}", root.name)
                                and root.is_dir()
                                and not root.is_symlink()
                            ):
                                entries.append(
                                    dict(
                                        id=root.name,
                                        status="SAVED_REQUIRES_VERIFICATION"
                                        if (root / "checksums.json").is_file()
                                        else "INCOMPLETE_RETAINED",
                                    )
                                )
                            if len(entries) >= MAX_JOBS:
                                break
                        self.response(200, dict(cases=entries))
                        return
                    match = re.fullmatch(
                        r"/maker-cases/([0-9a-f]{32})(?:/((?:economics/|decision/|attribution/)?report\.html|cancel-frontier))?",
                        self.path,
                    )
                    if not match:
                        self.response(404, dict(error="Unknown case resource."))
                        return
                    root = cases / match[1]
                    if match[2] == "cancel-frontier":
                        from research.bot.maker_cancel_frontier import from_case

                        self.response(200, from_case(root))
                        return
                    result = maker_case.verify(root)
                    if match[2]:
                        self.send(200, (root / match[2]).read_bytes(), "text/html; charset=utf-8")
                    else:
                        self.response(
                            200,
                            dict(
                                case_id=match[1],
                                result=result,
                                report_url=f"/maker-cases/{match[1]}/report.html",
                            ),
                        )
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_CASE",
                            message="Case did not verify. Preserve the original inputs and outputs.",
                        ),
                    )
                return
            if self.path == "/execution":
                from research.bot.execution import published

                try:
                    self.response(200, published())
                except (core.StudyError, OSError, ValueError, KeyError, TypeError, ArithmeticError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTEGRITY",
                            message="Published execution observations did not reproduce.",
                        ),
                    )
                return
            if self.path in ("/decision-brief", "/decision-brief.zip", "/decision-brief.html"):
                from research.bot import brief

                try:
                    if self.path.endswith(".zip"):
                        self.send(200, brief.archive(), "application/zip")
                    elif self.path.endswith(".html"):
                        self.send(
                            200, brief.render(brief.build())[1].encode(), "text/html; charset=utf-8"
                        )
                    else:
                        self.response(200, brief.build())
                except (core.StudyError, OSError, ValueError, KeyError, TypeError, ArithmeticError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTEGRITY",
                            message="Reviewer evidence did not verify; no brief was exported.",
                        ),
                    )
                return
            if self.path == "/forecast-diagnostics":
                from research.bot.campaign_diagnostics import published

                try:
                    self.response(200, published())
                except (core.StudyError, OSError, ValueError, KeyError, TypeError, ArithmeticError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTEGRITY",
                            message="Published forecast attribution did not reproduce.",
                        ),
                    )
                return
            if self.path in (
                "/model-case-history",
                "/model-case-history.json",
                "/model-case-history.html",
            ):
                from research.bot import model_case_history

                try:
                    result = model_case_history.inspect(store / "model-cases")
                    if self.path.endswith(".html"):
                        self.send(
                            200,
                            model_case_history.render(result)[1].encode(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(200, result)
                except core.StudyError as error:
                    self.response(409, dict(conclusion=error.code, message=str(error)))
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                    UnicodeError,
                ):
                    self.response(
                        409,
                        dict(
                            conclusion="BLOCKED_MODEL_HISTORY",
                            message="The private case history could not be verified. Preserve all attempts.",
                        ),
                    )
                return
            if self.path == "/model-cases" or self.path.startswith("/model-cases/"):
                from research.bot import model_case

                try:
                    example_match = re.fullmatch(
                        r"/model-cases/example/(training|features|measurements)", self.path
                    )
                    if example_match:
                        self.response(200, model_case.example(example_match[1]))
                    elif self.path == "/model-cases":
                        self.response(200, model_case.inventory(store / "model-cases"))
                    else:
                        covariance_plan_match = re.fullmatch(
                            r"/model-cases/([0-9a-f]{32})/covariance-plan\.json", self.path
                        )
                        covariance_match = re.fullmatch(
                            r"/model-cases/([0-9a-f]{32})/covariance/([0-9a-f]{64})/([0-9a-f]{64})\.(json|html)",
                            self.path,
                        )
                        if covariance_plan_match or covariance_match:
                            from research.bot import case_covariance

                            selected = covariance_plan_match or covariance_match
                            folder = model_case.case_path(store / "model-cases", selected[1])
                            plan = model_case.case_path(
                                store / "model-covariance-plans", selected[1]
                            )
                            if covariance_plan_match:
                                self.response(200, case_covariance.load_plan(folder, plan))
                            else:
                                result = case_covariance.inspect(
                                    folder, selected[2], plan, selected[3]
                                )
                                if selected[4] == "html":
                                    self.send(
                                        200,
                                        case_covariance.render(result)[1].encode(),
                                        "text/html; charset=utf-8",
                                    )
                                else:
                                    self.response(200, result)
                            return
                        decision_match = re.fullmatch(
                            r"/model-cases/([0-9a-f]{32})/decision/([0-9a-f]{64})/(unplanned|[0-9a-f]{64})\.(json|html)",
                            self.path,
                        )
                        if decision_match:
                            from research.bot import model_case_decision

                            plan_id = (
                                None if decision_match[3] == "unplanned" else decision_match[3]
                            )
                            folder = model_case.case_path(store / "model-cases", decision_match[1])
                            plan = (
                                None
                                if plan_id is None
                                else model_case.case_path(
                                    store / "model-uncertainty-plans", decision_match[1]
                                )
                            )
                            result = model_case_decision.build(
                                folder, decision_match[2], plan, plan_id
                            )
                            if decision_match[4] == "html":
                                self.send(
                                    200,
                                    model_case_decision.render(result)[1].encode(),
                                    "text/html; charset=utf-8",
                                )
                            else:
                                self.response(200, result)
                            return
                        plan_match = re.fullmatch(
                            r"/model-cases/([0-9a-f]{32})/uncertainty-plan\.json", self.path
                        )
                        uncertainty_match = re.fullmatch(
                            r"/model-cases/([0-9a-f]{32})/uncertainty/([0-9a-f]{64})\.(json|html)",
                            self.path,
                        )
                        if plan_match or uncertainty_match:
                            from research.bot import model_case_uncertainty

                            selected = plan_match or uncertainty_match
                            folder = model_case.case_path(store / "model-cases", selected[1])
                            plan = model_case.case_path(
                                store / "model-uncertainty-plans", selected[1]
                            )
                            if plan_match:
                                self.response(200, model_case_uncertainty.load_plan(folder, plan))
                            else:
                                result = model_case_uncertainty.inspect(folder, plan, selected[2])
                                if selected[3] == "html":
                                    self.send(
                                        200,
                                        model_case_uncertainty.render(result)[1].encode(),
                                        "text/html; charset=utf-8",
                                    )
                                else:
                                    self.response(200, result)
                            return
                        economics_match = re.fullmatch(
                            r"/model-cases/([0-9a-f]{32})/economics/([0-9a-f]{64})\.(json|html)",
                            self.path,
                        )
                        if economics_match:
                            from research.bot import model_case_economics

                            result = model_case_economics.inspect(
                                model_case.case_path(store / "model-cases", economics_match[1]),
                                economics_match[2],
                            )
                            if economics_match[3] == "html":
                                self.send(
                                    200,
                                    model_case_economics.render(result)[1].encode(),
                                    "text/html; charset=utf-8",
                                )
                            else:
                                self.response(200, result)
                            return
                        match = re.fullmatch(
                            r"/model-cases/([0-9a-f]{32})(/report\.html)?", self.path
                        )
                        if not match:
                            self.response(404, dict(error="Choose a saved model case."))
                            return
                        result = model_case.verify(
                            model_case.case_path(store / "model-cases", match[1])
                        )
                        if match[2]:
                            self.send(
                                200,
                                model_case.render(result)[1].encode(),
                                "text/html; charset=utf-8",
                            )
                        else:
                            self.response(200, dict(case_id=match[1], result=result))
                except core.StudyError as error:
                    self.response(409, dict(conclusion=error.code, message=str(error)))
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                    UnicodeError,
                ):
                    self.response(
                        409,
                        dict(
                            conclusion="BLOCKED_MODEL_CASE",
                            message="Private case verification failed. Preserve incomplete attempts and original pins.",
                        ),
                    )
                return
            if self.path in ("/source-reuse.html", "/source-reuse.json"):
                from research.bot import source_reuse

                try:
                    result = source_reuse.verify(source_reuse.PUBLICATION)
                    if self.path.endswith(".json"):
                        self.response(200, result)
                    else:
                        self.send(
                            200, source_reuse.render(result)[1].encode(), "text/html; charset=utf-8"
                        )
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                    UnicodeError,
                ):
                    self.response(409, dict(error="Bounded source reuse index did not verify."))
                return
            if self.path == "/research-library" or self.path.startswith("/research-library/"):
                from research.bot import research_library

                try:
                    if self.path == "/research-library":
                        self.response(200, research_library.catalog())
                    else:
                        match = re.fullmatch(r"/research-library/([a-z_]+)\.(html|json)", self.path)
                        if not match or match[1] not in research_library.IDS:
                            self.response(404, dict(error="Unsupported scoped question."))
                            return
                        bundle = research_library.package(match[1])
                        if match[2] == "json":
                            self.response(200, bundle)
                        else:
                            self.send(
                                200,
                                research_library.render(bundle)[1].encode(),
                                "text/html; charset=utf-8",
                            )
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                    UnicodeError,
                ):
                    self.response(
                        409,
                        dict(
                            conclusion="BLOCKED_RETAINED_EVIDENCE",
                            message="Relevant scoped reports or source identities did not verify.",
                        ),
                    )
                return
            if self.path == "/research-answers" or self.path.startswith("/research-answers/"):
                from research.bot import research_answers

                try:
                    if self.path == "/research-answers":
                        self.response(200, research_answers.catalog())
                    else:
                        match = re.fullmatch(r"/research-answers/([a-z_]+)\.html", self.path)
                        if not match or match[1] not in {
                            q["id"] for q in research_answers.QUESTIONS
                        }:
                            self.response(404, {"error": "Unsupported retained question."})
                            return
                        self.send(
                            200,
                            research_answers.render(research_answers.package(match[1]))[1].encode(),
                            "text/html; charset=utf-8",
                        )
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_RETAINED_EVIDENCE",
                            message="Relevant retained evidence or report identities did not verify.",
                        ),
                    )
                return
            if self.path in ("/label-delay", "/label-delay.html"):
                from research.bot import label_delay

                try:
                    value = label_delay.verify(label_delay.PUBLICATION)
                    if self.path.endswith(".html"):
                        self.send(
                            200, label_delay.render(value)[1].encode(), "text/html; charset=utf-8"
                        )
                    else:
                        self.response(200, value)
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_LABEL_DELAY_STRESS",
                            message="Retained sources or fixed delay stress results did not verify.",
                        ),
                    )
                return
            if self.path in ("/matured-calibration", "/matured-calibration.html"):
                from research.bot import matured_calibration

                try:
                    value = matured_calibration.build()
                    if self.path.endswith(".html"):
                        self.send(
                            200,
                            matured_calibration.render(value)[1].encode(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(200, value)
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_MATURED_REPLAY",
                            message="Original sources, fixed replay plan, maturity rules or loss identities did not verify.",
                        ),
                    )
                return
            if self.path in ("/mae-scaling", "/mae-scaling.html"):
                from research.bot import mae_scaling

                try:
                    value = mae_scaling.build()
                    if self.path.endswith(".html"):
                        self.send(
                            200, mae_scaling.render(value)[1].encode(), "text/html; charset=utf-8"
                        )
                    else:
                        self.response(200, value)
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_MAE_SCALING",
                            message="Closed-campaign sources, fixed diagnostic plan or exact loss identities did not verify.",
                        ),
                    )
                return
            if self.path in ("/label-windows", "/label-windows.html"):
                from research.bot import label_windows

                try:
                    value = label_windows.inspect(store)
                    if self.path.endswith(".html"):
                        self.send(
                            200, label_windows.render(value)[1].encode(), "text/html; charset=utf-8"
                        )
                    else:
                        self.response(200, value)
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_LABEL_WINDOWS",
                            message="Retained sources, declared windows or audit budgets did not verify.",
                        ),
                    )
                return
            if self.path == "/history-audit":
                from research.bot.history import inspect

                try:
                    self.response(200, inspect(store))
                except (core.StudyError, OSError, ValueError, KeyError, TypeError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTEGRITY",
                            message="Local research history could not be inspected.",
                        ),
                    )
                return
            if self.path in ("/maker-shadow", "/maker-shadow.html"):
                from research.bot.maker_shadow import published, PUBLICATION

                try:
                    value = published()
                    if self.path.endswith(".html"):
                        self.send(
                            200,
                            (PUBLICATION / "run/report.html").read_bytes(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(200, value)
                except (core.StudyError, OSError, ValueError, KeyError, TypeError, ArithmeticError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTEGRITY",
                            message="Retained maker policy diagnostics did not verify.",
                        ),
                    )
                return
            if self.path in ("/maker-development", "/maker-development.html"):
                from research.bot.maker_development import published, PUBLICATION

                try:
                    value = published()
                    if self.path.endswith(".html"):
                        self.send(
                            200,
                            (PUBLICATION / "run/report.html").read_bytes(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(200, value)
                except (core.StudyError, OSError, ValueError, KeyError, TypeError, ArithmeticError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTEGRITY",
                            message="Retained training timing frontier did not verify.",
                        ),
                    )
                return
            if self.path in ("/maker-proposal", "/maker-proposal.html"):
                from research.bot.maker_proposal import published, PUBLICATION

                try:
                    value = published()
                    if self.path.endswith(".html"):
                        self.send(
                            200,
                            (PUBLICATION / "run/report.html").read_bytes(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(200, value)
                except (core.StudyError, OSError, ValueError, KeyError, TypeError, ArithmeticError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTEGRITY",
                            message="Draft fallback policy did not verify.",
                        ),
                    )
                return
            if self.path in ("/maker-economics-example", "/maker-economics-example.html"):
                from research.bot.maker_economics import published, PUBLICATION

                try:
                    value = published()
                    if self.path.endswith(".html"):
                        self.send(
                            200,
                            (PUBLICATION / "run/report.html").read_bytes(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(200, value)
                except (core.StudyError, OSError, ValueError, KeyError, TypeError, ArithmeticError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTEGRITY",
                            message="Synthetic draft economics did not verify.",
                        ),
                    )
                return
            if self.path in ("/maker-research-decision", "/maker-research-decision.html"):
                from research.bot.maker_research_decision import published, PUBLICATION

                try:
                    value = published()
                    if self.path.endswith(".html"):
                        self.send(
                            200,
                            (PUBLICATION / "run/report.html").read_bytes(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(200, value)
                except (core.StudyError, OSError, ValueError, KeyError, TypeError, ArithmeticError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTEGRITY",
                            message="Research decision did not verify.",
                        ),
                    )
                return
            if self.path in ("/maker-attribution", "/maker-attribution.html"):
                from research.bot.maker_attribution import published, PUBLICATION

                try:
                    value = published()
                    if self.path.endswith(".html"):
                        self.send(
                            200,
                            (PUBLICATION / "run/report.html").read_bytes(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(200, value)
                except (core.StudyError, OSError, ValueError, KeyError, TypeError, ArithmeticError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTEGRITY",
                            message="Maker mode attribution did not verify.",
                        ),
                    )
                return
            if self.path in ("/operational-readiness", "/operational-readiness.html"):
                from research.bot import operational_readiness

                try:
                    value = operational_readiness.verify(operational_readiness.PUBLICATION)
                    if self.path.endswith(".html"):
                        self.send(
                            200,
                            operational_readiness.render(value)[1].encode(),
                            "text/html; charset=utf-8",
                        )
                    else:
                        self.response(200, value)
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    TypeError,
                    KeyError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_READINESS_RECEIPT",
                            message="Dated operational receipt, redaction or method bindings did not verify.",
                        ),
                    )
                return
            if self.path in ("/latency-value", "/latency-value.html"):
                from research.bot import latency_value

                try:
                    value = latency_value.build()
                    if self.path.endswith(".html"):
                        self.send(
                            200, latency_value.render(value)[1].encode(), "text/html; charset=utf-8"
                        )
                    else:
                        self.response(200, value)
                except (
                    core.StudyError,
                    OSError,
                    ValueError,
                    TypeError,
                    KeyError,
                    ArithmeticError,
                    RecursionError,
                ):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_LATENCY_VALUE",
                            message="Original replay, denominators or component bridge did not verify.",
                        ),
                    )
                return
            if self.path == "/fee-frontier":
                from research.bot.fee_frontier import published

                try:
                    self.response(200, published())
                except (core.StudyError, OSError, ValueError, KeyError, TypeError, ArithmeticError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTEGRITY",
                            message="Published execution fee frontier did not verify.",
                        ),
                    )
                return
            if self.path == "/evidence":
                from research.bot.evidence import catalog

                try:
                    self.response(200, catalog())
                except (core.StudyError, OSError, ValueError, KeyError):
                    self.response(
                        400,
                        {
                            "conclusion": "BLOCKED_INTEGRITY",
                            "message": "Existing evidence did not verify.",
                        },
                    )
                return
            job_match = re.fullmatch(r"/jobs/([0-9a-f]{32})", self.path)
            if job_match:
                try:
                    root = store / job_match[1]
                    path = root / "protocol.json"
                    if (
                        root.is_symlink()
                        or path.is_symlink()
                        or path.stat().st_size > core.MAX_BYTES
                    ):
                        raise ValueError("Invalid saved contract")
                    p = core.strict_json(path.read_bytes())
                    if not isinstance(p, dict):
                        raise ValueError("Protocol object required")
                    if p.get("product") == challengers.PRODUCT:
                        challengers.validate(p)
                    elif p.get("product") in (decisions.PRODUCT, decisions.MARKET_PRODUCT):
                        decisions.validate(p)
                    elif p.get("workflow") == "market_evidence_bridge":
                        from research.bot import market

                        market.validate(p)
                    else:
                        core.validate_protocol(p)
                    self.response(200, dict(job_id=job_match[1], protocol=p))
                except (core.StudyError, OSError, ValueError, KeyError, TypeError):
                    self.response(
                        400,
                        dict(
                            conclusion="BLOCKED_INTEGRITY",
                            message="Saved contract or original source did not verify.",
                        ),
                    )
                return
            if self.path == "/":
                self.send(
                    200,
                    Path(__file__).with_name("ui.html").read_bytes(),
                    "text/html; charset=utf-8",
                )
                return
            if self.path == "/examples/challengers_synthetic.json":
                self.send(
                    200,
                    Path(__file__)
                    .with_name("examples")
                    .joinpath("challengers_synthetic.json")
                    .read_bytes(),
                )
                return
            match = re.fullmatch(
                r"/examples/(synthetic_forecasts|synthetic_quotes)\.(csv|json)", self.path
            )
            if match:
                path = Path(__file__).with_name("examples") / self.path.rsplit("/", 1)[-1]
                self.send(200, path.read_bytes(), "text/plain; charset=utf-8")
                return
            match = re.fullmatch(
                r"/runs/([0-9a-f]{32})/(report\.html|report\.md|result\.json|protocol\.json|checksums\.json)",
                self.path,
            )
            if match:
                path = store / match[1] / "run" / match[2]
                if path.is_file() and not path.is_symlink():
                    mime = (
                        "text/html; charset=utf-8"
                        if path.suffix == ".html"
                        else "application/json"
                        if path.suffix == ".json"
                        else "text/plain; charset=utf-8"
                    )
                    self.send(200, path.read_bytes(), mime)
                    return
            self.response(404, {"error": "No such published result."})

        def do_POST(self):
            if not self.local():
                self.response(403, {"error": "Local origin required."})
                return
            if self.path not in (
                "/model-cases/covariance-plan",
                "/model-cases/uncertainty-plan",
                "/model-cases/prepare",
                "/model-cases/decide",
                "/model-cases/score",
                "/research-library/answer",
                "/research-answer",
                "/design-budget",
                "/design-review",
                "/design-restore",
                "/forecast-packet/export",
                "/forecast-packet/replay",
                "/forecast-execution",
                "/prepare",
                "/market/prepare",
                "/challengers/prepare",
                "/run",
                "/maker-cases",
                "/maker-intakes/prepare",
                "/maker-intakes/diagnose",
                "/maker-intakes/run",
                "/fill-validations/prepare",
                "/fill-validations/run",
            ):
                self.response(404, {"error": "Unsupported endpoint."})
                return
            if (
                self.headers.get("Transfer-Encoding")
                or len(self.headers.get_all("Content-Length", [])) != 1
                or self.headers.get("Content-Type") != "application/json"
            ):
                self.response(
                    400, {"error": "A bounded JSON request with one content length is required."}
                )
                return
            try:
                length = int(self.headers["Content-Length"])
                budget = (
                    8200000
                    if self.path == "/forecast-execution"
                    else 5500000
                    if self.path == "/forecast-packet/replay"
                    else 4096
                    if self.path == "/forecast-packet/export"
                    else 100000
                    if self.path == "/design-restore"
                    else 4096
                    if self.path
                    in (
                        "/model-cases/covariance-plan",
                        "/research-library/answer",
                        "/research-answer",
                        "/design-budget",
                        "/design-review",
                    )
                    else core.MAX_BYTES
                )
                if not 0 < length <= budget:
                    raise core.StudyError("INVALID_REQUEST", "Request exceeds the byte budget.")
                value = core.strict_json(self.rfile.read(length))
                if not isinstance(value, dict):
                    raise core.StudyError("INVALID_REQUEST", "JSON object required.")
                if not gate.acquire(blocking=False):
                    self.response(
                        409, {"error": "Another request is running; retry after it completes."}
                    )
                    return
                try:
                    if self.path == "/model-cases/covariance-plan":
                        from research.bot import model_case, case_covariance

                        if set(value) != {"case_id", "expected_stage", "settings"}:
                            raise ValueError(
                                "Use the original decision pin and bounded covariance assumptions."
                            )
                        folder = model_case.case_path(store / "model-cases", value["case_id"])
                        plan = model_case.case_path(
                            store / "model-covariance-plans", value["case_id"]
                        )
                        result = case_covariance.prepare(
                            folder, value["expected_stage"], value["settings"], plan
                        )
                        self.response(200, result)
                        return
                    if self.path == "/model-cases/uncertainty-plan":
                        from research.bot import model_case, model_case_uncertainty

                        if set(value) != {"case_id", "expected_stage", "settings"}:
                            raise ValueError(
                                "Use only the saved decision-stage pin and analysis settings."
                            )
                        folder = model_case.case_path(store / "model-cases", value["case_id"])
                        plan = model_case.case_path(
                            store / "model-uncertainty-plans", value["case_id"]
                        )
                        result = model_case_uncertainty.prepare(
                            folder, value["expected_stage"], value["settings"], plan
                        )
                        self.response(200, result)
                        return
                    if self.path in (
                        "/model-cases/prepare",
                        "/model-cases/decide",
                        "/model-cases/score",
                    ):
                        from research.bot import model_case

                        root = model_case.private(store / "model-cases")
                        if self.path.endswith("/prepare"):
                            if (
                                set(value)
                                != {
                                    "hypothesis_context",
                                    "training_request",
                                    "trial_request",
                                    "training_csv",
                                }
                                or type(value["training_csv"]) is not str
                            ):
                                raise ValueError(
                                    "Use only training inputs and the future trial specification."
                                )
                            current = model_case.inventory(root)
                            if len(current["cases"]) >= MAX_JOBS:
                                raise core.StudyError(
                                    "STORAGE_LIMIT",
                                    "Preserve existing cases and choose a new private store.",
                                )
                            case_id = uuid4().hex
                            result = model_case.prepare(
                                model_case.case_path(root, case_id),
                                value["hypothesis_context"],
                                core.encoded(value["training_request"]),
                                core.encoded(value["trial_request"]),
                                value["training_csv"].encode(),
                            )
                        else:
                            if (
                                set(value) != {"case_id", "expected_stage", "csv"}
                                or type(value["csv"]) is not str
                            ):
                                raise ValueError(
                                    "Use a saved case, its original stage pin and the next CSV only."
                                )
                            case_id = value["case_id"]
                            folder = model_case.case_path(root, case_id)
                            action = (
                                model_case.decide
                                if self.path.endswith("/decide")
                                else model_case.score
                            )
                            result = action(folder, value["expected_stage"], value["csv"].encode())
                        self.response(200, dict(case_id=case_id, result=result))
                        return
                    if self.path == "/forecast-execution":
                        from research.bot import forecast_execution

                        result = forecast_execution.from_upload(value)
                        self.response(
                            200,
                            dict(result=result, report_html=forecast_execution.render(result)[1]),
                        )
                        return
                    if self.path == "/forecast-packet/export":
                        from research.bot import forecast_packet

                        if (
                            set(value) != {"job_id"}
                            or not isinstance(value["job_id"], str)
                            or not re.fullmatch(r"[0-9a-f]{32}", value["job_id"])
                        ):
                            raise core.StudyError(
                                "INVALID_REQUEST", "Choose a completed single CSV forecast study."
                            )
                        root = store / value["job_id"]
                        if root.is_symlink():
                            raise ValueError("Invalid saved study")
                        self.response(200, forecast_packet.export(root / "run"))
                        return
                    if self.path == "/forecast-packet/replay":
                        from research.bot import forecast_packet

                        result = forecast_packet.from_upload(value)
                        self.response(
                            200, dict(result=result, report_html=forecast_packet.render(result)[1])
                        )
                        return
                    if self.path == "/design-restore":
                        from research.bot import design_restore

                        self.response(200, design_restore.from_request(value, store))
                        return
                    if self.path == "/design-review":
                        from research.bot import design_review

                        if (
                            set(value) != {"job_id", "request"}
                            or not isinstance(value["job_id"], str)
                            or not re.fullmatch(r"[0-9a-f]{32}", value["job_id"])
                        ):
                            raise core.StudyError(
                                "INVALID_REQUEST",
                                "Choose a saved forecast job and one design request.",
                            )
                        root = store / value["job_id"]
                        path = root / "protocol.json"
                        if (
                            root.is_symlink()
                            or path.is_symlink()
                            or path.stat().st_size > core.MAX_BYTES
                        ):
                            raise ValueError("Invalid saved protocol")
                        protocol = core.strict_json(path.read_bytes())
                        result = design_review.review(value["request"], protocol)
                        self.response(200, dict(job_id=value["job_id"], result=result))
                        return
                    if self.path == "/design-budget":
                        from research.bot import design_budget

                        self.response(200, design_budget.evaluate(value))
                        return
                    if self.path == "/research-library/answer":
                        from research.bot import research_library

                        self.response(200, research_library.answer(value))
                        return
                    if self.path == "/research-answer":
                        from research.bot import research_answers

                        self.response(200, research_answers.answer(value))
                        return
                    if self.path in ("/fill-validations/prepare", "/fill-validations/run"):
                        from research.bot import maker_fill_case

                        intakes, results = (
                            store / name
                            for name in ("fill-validation-inputs", "fill-validation-results")
                        )
                        if any(
                            p.is_symlink() or (p.exists() and not p.is_dir())
                            for p in (intakes, results)
                        ):
                            raise ValueError("Invalid fill validation store")
                        if self.path.endswith("/prepare"):
                            from base64 import b64decode

                            if (
                                set(value) != {"hypothesis", "inputs"}
                                or not isinstance(value["inputs"], dict)
                                or set(value["inputs"]) != set(maker_fill_case.KEYS)
                            ):
                                raise ValueError("Four bounded input files required")
                            bodies = {}
                            for key, encoded in value["inputs"].items():
                                if not isinstance(encoded, str) or len(encoded) > 4 * (
                                    (maker_fill_case.LIMITS[key] + 2) // 3
                                ):
                                    raise ValueError("Input exceeds byte budget")
                                bodies[key] = b64decode(encoded, validate=True)
                            intakes.mkdir(exist_ok=True, mode=0o700)
                            if sum(1 for _ in intakes.iterdir()) >= MAX_JOBS:
                                raise core.StudyError(
                                    "STORAGE_LIMIT",
                                    "Preserve existing reviews and use a new store.",
                                )
                            intake_id = uuid4().hex
                            review = maker_fill_case.prepare(
                                value["hypothesis"], bodies, intakes / intake_id
                            )
                            self.response(200, dict(intake_id=intake_id, review=review))
                        else:
                            if (
                                set(value) != {"intake_id"}
                                or not isinstance(value["intake_id"], str)
                                or not re.fullmatch(r"[0-9a-f]{32}", value["intake_id"])
                            ):
                                raise ValueError("Use a prepared fill validation ID")
                            results.mkdir(exist_ok=True, mode=0o700)
                            id = value["intake_id"]
                            if (
                                not (results / id).exists()
                                and sum(1 for _ in results.iterdir()) >= MAX_JOBS
                            ):
                                raise core.StudyError(
                                    "STORAGE_LIMIT",
                                    "Preserve existing results and use a new store.",
                                )
                            completed = maker_fill_case.execute(intakes / id, results / id)
                            self.response(
                                200,
                                dict(
                                    intake_id=id,
                                    report_url=f"/fill-validations/{id}/report.html",
                                    **completed,
                                ),
                            )
                    elif self.path == "/maker-intakes/diagnose":
                        from base64 import b64decode
                        from research.bot import maker_diagnostics

                        if (
                            set(value) != {"bundle_base64"}
                            or not isinstance(value["bundle_base64"], str)
                            or len(value["bundle_base64"]) > 5_333_336
                        ):
                            raise ValueError("One bounded evidence input required")
                        data = b64decode(value["bundle_base64"], validate=True)
                        self.response(200, maker_diagnostics.inspect_bytes(data))
                    elif self.path in ("/maker-intakes/prepare", "/maker-intakes/run"):
                        from research.bot import maker_intake

                        intakes = store / "maker-intakes"
                        if intakes.is_symlink():
                            raise ValueError("Invalid intake store")
                        if self.path == "/maker-intakes/prepare":
                            from base64 import b64decode

                            if (
                                set(value) != {"hypothesis", "bundle_base64"}
                                or not isinstance(value["bundle_base64"], str)
                                or len(value["bundle_base64"]) > 5_333_336
                            ):
                                raise ValueError("One bounded evidence upload required")
                            data = b64decode(value["bundle_base64"], validate=True)
                            intakes.mkdir(exist_ok=True, mode=0o700)
                            if sum(p.is_dir() for p in intakes.iterdir()) >= MAX_JOBS:
                                raise core.StudyError(
                                    "STORAGE_LIMIT",
                                    "Preserve existing reviews and use a new store.",
                                )
                            intake_id = uuid4().hex
                            review = maker_intake.prepare(
                                value["hypothesis"], data, intakes / intake_id
                            )
                            self.response(200, dict(intake_id=intake_id, review=review))
                        else:
                            if (
                                set(value) != {"intake_id"}
                                or not isinstance(value["intake_id"], str)
                                or not re.fullmatch(r"[0-9a-f]{32}", value["intake_id"])
                            ):
                                raise ValueError("Use a prepared intake ID")
                            cases = store / "maker-cases"
                            if cases.is_symlink():
                                raise ValueError("Invalid case store")
                            cases.mkdir(exist_ok=True, mode=0o700)
                            case_id = value["intake_id"]
                            if (
                                not (cases / case_id).exists()
                                and sum(p.is_dir() for p in cases.iterdir()) >= MAX_JOBS
                            ):
                                raise core.StudyError(
                                    "STORAGE_LIMIT", "Preserve existing cases and use a new store."
                                )
                            completed = maker_intake.execute(intakes / case_id, cases / case_id)
                            self.response(
                                200,
                                dict(
                                    case_id=case_id,
                                    report_url=f"/maker-cases/{case_id}/report.html",
                                    **completed,
                                ),
                            )
                    elif self.path == "/maker-cases":
                        from research.bot import maker_case

                        if set(value) != {"hypothesis"}:
                            raise ValueError("One hypothesis context required")
                        cases = store / "maker-cases"
                        if cases.is_symlink():
                            raise ValueError("Invalid case store")
                        cases.mkdir(exist_ok=True, mode=0o700)
                        if sum(p.is_dir() for p in cases.iterdir()) >= MAX_JOBS:
                            raise core.StudyError(
                                "STORAGE_LIMIT", "Preserve existing cases and use a new store."
                            )
                        case_id = uuid4().hex
                        result = maker_case.demo(value["hypothesis"], cases / case_id)
                        self.response(
                            200,
                            dict(
                                case_id=case_id,
                                result=result,
                                report_url=f"/maker-cases/{case_id}/report.html",
                            ),
                        )
                    elif self.path == "/challengers/prepare":
                        if set(value) != {"bundle"}:
                            raise core.StudyError(
                                "INVALID_REQUEST", "Supply one complete challenger bundle."
                            )
                        if sum(p.is_dir() for p in store.iterdir()) >= MAX_JOBS:
                            raise core.StudyError(
                                "STORAGE_LIMIT", "Preserve existing runs and use a new store."
                            )
                        job_id = uuid4().hex
                        root = store / job_id
                        root.mkdir(mode=0o700)
                        p = challengers.prepare(value["bundle"], root)
                        self.response(200, dict(job_id=job_id, protocol=p))
                    elif self.path == "/market/prepare":
                        from research.bot import workbench

                        if set(value) != {"recording_id"} or not isinstance(
                            value["recording_id"], str
                        ):
                            raise core.StudyError(
                                "INVALID_REQUEST",
                                "Choose one recording ID from the configured inbox.",
                            )
                        workbench.recording(inbox, value["recording_id"])
                        if sum(p.is_dir() for p in store.iterdir()) >= MAX_JOBS:
                            raise core.StudyError(
                                "STORAGE_LIMIT", "Preserve existing runs and use a new store."
                            )
                        job_id = uuid4().hex
                        root = store / job_id
                        root.mkdir(mode=0o700)
                        result = workbench.prepare(inbox, value["recording_id"], root)
                        self.response(200, dict(job_id=job_id, **result))
                    elif self.path == "/prepare":
                        if set(value) - {"inference"} != {
                            "question",
                            "family",
                            "source",
                            "parameters",
                            "csv",
                            "metadata",
                        }:
                            raise core.StudyError("INVALID_REQUEST", "Unexpected request fields.")
                        if sum(p.is_dir() for p in store.iterdir()) >= MAX_JOBS:
                            raise core.StudyError(
                                "STORAGE_LIMIT",
                                "Run store is full; preserve/archive existing runs before using a new store.",
                            )
                        job_id = uuid4().hex
                        root = store / job_id
                        root.mkdir(mode=0o700)
                        data = meta = None
                        if value["source"] == "published" and (
                            value["csv"] is not None or value["metadata"] is not None
                        ):
                            raise core.StudyError(
                                "NEEDS_SPECIFICATION", "Choose CSV mode to evaluate uploaded data."
                            )
                        if value["source"] == "csv" and (
                            (value["csv"] is None) != (value["metadata"] is None)
                        ):
                            raise core.StudyError("NEEDS_DATA", "Upload both CSV and metadata.")
                        if (
                            value["source"] == "csv"
                            and value["csv"] is not None
                            and value["metadata"] is not None
                        ):
                            if not isinstance(value["csv"], str) or not isinstance(
                                value["metadata"], dict
                            ):
                                raise core.StudyError(
                                    "INVALID_REQUEST", "Upload CSV text and a metadata object."
                                )
                            data = root / "input.csv"
                            meta = root / "metadata.json"
                            data.write_text(value["csv"])
                            core.save(meta, value["metadata"])
                        p = decisions.prepare(
                            value["question"],
                            value["family"],
                            value["source"],
                            value["parameters"],
                            data,
                            meta,
                            value.get("inference"),
                        )
                        core.save(root / "protocol.json", p)
                        self.response(200, dict(job_id=job_id, protocol=p))
                    else:
                        if set(value) != {"job_id"} or not re.fullmatch(
                            "[0-9a-f]{32}", str(value["job_id"])
                        ):
                            raise core.StudyError(
                                "INVALID_REQUEST",
                                "Use the job ID returned by protocol preparation.",
                            )
                        root = store / value["job_id"]
                        if not (root / "protocol.json").is_file():
                            raise core.StudyError(
                                "INVALID_REQUEST", "No prepared protocol with this ID."
                            )
                        lock = root / ".lock"
                        try:
                            descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                        except FileExistsError:
                            raise core.StudyError(
                                "INCOMPLETE_RUN",
                                "A prior writer or interrupted request needs inspection; do not reset it.",
                            ) from None
                        try:
                            os.close(descriptor)
                            out = root / "run"
                            reused = out.exists()
                            if reused and not (out / "checksums.json").is_file():
                                raise core.StudyError(
                                    "INCOMPLETE_RUN",
                                    "A prior incomplete run is retained; inspect it and prepare a new request.",
                                )
                            p = core.strict_json((root / "protocol.json").read_bytes())
                            engine = (
                                challengers
                                if isinstance(p, dict) and p.get("product") == challengers.PRODUCT
                                else decisions
                            )
                            result = (
                                engine.verify(out)
                                if reused
                                else engine.run(root / "protocol.json", out)
                            )
                        finally:
                            lock.unlink()
                        self.response(
                            200,
                            dict(
                                result=result,
                                reused=reused,
                                report_url=f"/runs/{value['job_id']}/report.html",
                                forecast_packet_supported=(
                                    p.get("product") == decisions.PRODUCT
                                    and p.get("policy", {}).get("family_size") == 2
                                    and p["evaluation"].get("source") == "csv"
                                    and p["evaluation"].get("data_state") == "ATTACHED"
                                    and "message" not in result
                                    and "benchmark_decision" in result
                                    and "metrics" in result
                                ),
                            ),
                        )
                finally:
                    gate.release()
            except (
                core.StudyError,
                ValueError,
                TypeError,
                OSError,
                KeyError,
                ArithmeticError,
                RecursionError,
            ) as error:
                self.response(
                    400,
                    dict(
                        conclusion=error.code
                        if isinstance(error, core.StudyError)
                        else "INVALID_REQUEST",
                        message=str(error)
                        if isinstance(error, core.StudyError)
                        else "Request or run integrity failed. Original files were preserved.",
                    ),
                )

    return Handler


def serve(host, port, store, recordings_dir=None):
    if (
        host not in ("127.0.0.1", "localhost")
        or not 1024 <= port <= 65535
        or port in (8000, 8001, 8080, 8081, 8082, 8083, 8085, 9222, 31460, 50002)
    ):
        raise ValueError("Choose a nonreserved loopback port, e.g. 3000.")
    server = ThreadingHTTPServer((host, port), handler(store, recordings_dir))
    print(f"Research bot: http://{host}:{port} — local process; stop with Ctrl+C.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

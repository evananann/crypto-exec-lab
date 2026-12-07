"""Bounded, read-only collector timeline inspection with retained partial failures.

The registered timeline interpreter remains unchanged. This delivery wrapper adds
request deadlines, transient retries and explicit incomplete evidence states.
"""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess
import time

from cel.study import load_plan
from research.bot import core
from scripts import collection_timeline as original

REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
MAX_PAGES = 10
MAX_RESPONSE = 8_000_000


class InspectionError(ValueError):
    def __init__(self, code, attempts=1, http_status=None):
        super().__init__(code)
        self.code, self.attempts, self.http_status = code, attempts, http_status

    def public(self):
        return dict(code=self.code, attempts=self.attempts, http_status=self.http_status)


class Reader:
    """GET only. Never publish subprocess streams or retry a permanent response."""

    def __init__(self, runner=subprocess.run, pause=time.sleep, clock=time.monotonic):
        self.runner, self.pause, self.clock = runner, pause, clock
        self.deadline = clock() + 600
        self.requests = 0
        self.retries = 0

    def __call__(self, endpoint):
        for attempt in range(1, 4):
            remaining = self.deadline - self.clock()
            if remaining <= 0:
                raise InspectionError("TIME_BUDGET_EXHAUSTED", attempt - 1)
            if self.requests >= 512:
                raise InspectionError("REQUEST_BUDGET_EXHAUSTED", attempt - 1)
            self.requests += 1
            status = None
            limited = False
            try:
                response = self.runner(
                    ["gh", "api", "--method", "GET", endpoint],
                    capture_output=True,
                    text=True,
                    timeout=min(30, remaining),
                )
            except subprocess.TimeoutExpired:
                code, retry = "REQUEST_TIMEOUT", True
            except OSError:
                raise InspectionError("CLIENT_UNAVAILABLE") from None
            else:
                if response.returncode == 0:
                    if len(response.stdout.encode()) > MAX_RESPONSE:
                        raise InspectionError("RESPONSE_TOO_LARGE", attempt)
                    try:
                        value = core.strict_json(response.stdout.encode())
                    except (ValueError, TypeError, RecursionError):
                        raise InspectionError("INVALID_JSON", attempt) from None
                    if not isinstance(value, dict):
                        raise InspectionError("INVALID_SCHEMA", attempt)
                    return value
                # Parse only a bounded classification; remote text never escapes.
                message = response.stderr[:8192]
                match = re.search(r"HTTP\s+(\d{3})\b", message)
                status = int(match[1]) if match else None
                limited = "rate limit" in message.lower()
                retry = status in (500, 502, 503, 504)
                retry = retry or (
                    status is None
                    and any(
                        x in message.lower()
                        for x in [
                            "error connecting",
                            "connection reset",
                            "tls handshake",
                            "i/o timeout",
                            "unexpected eof",
                            "connection refused",
                            "temporary failure in name resolution",
                        ]
                    )
                )
                code = (
                    "RATE_LIMITED"
                    if limited or status == 429
                    else "HTTP_FAILURE"
                    if status
                    else "TRANSPORT_FAILURE"
                )
            retry = retry and not limited
            if not retry or attempt == 3:
                raise InspectionError(code, attempt, status) from None
            if self.deadline - self.clock() <= attempt:
                raise InspectionError("TIME_BUDGET_EXHAUSTED", attempt, status)
            self.retries += 1
            self.pause(attempt)
        raise AssertionError("unreachable")


def jobs(fetch, repository, run):
    result, ids, expected = [], set(), None
    for page in range(1, MAX_PAGES + 1):
        data = fetch(
            f"repos/{repository}/actions/runs/{run}/jobs?filter=latest&per_page=100&page={page}"
        )
        count, rows = data.get("total_count"), data.get("jobs")
        if (
            type(count) is not int
            or count < 0
            or count > MAX_PAGES * 100
            or not isinstance(rows, list)
            or len(rows) > 100
            or (expected is not None and expected != count)
        ):
            raise InspectionError("INVALID_JOB_INVENTORY")
        expected = count
        for row in rows:
            if (
                not isinstance(row, dict)
                or type(row.get("id")) is not int
                or row["id"] <= 0
                or row["id"] in ids
                or type(row.get("run_id")) is not int
                or row.get("run_id") != run
            ):
                raise InspectionError("INVALID_JOB_INVENTORY")
            ids.add(row["id"])
            result.append(row)
        if len(result) == expected:
            return result
        if len(result) > expected or len(rows) != 100:
            raise InspectionError("INCOMPLETE_JOB_INVENTORY")
    raise InspectionError("INCOMPLETE_JOB_INVENTORY")


def inspect(repository, fetch=None):
    if not REPOSITORY.fullmatch(repository):
        raise ValueError("invalid repository")
    for path in original.PLANS:
        load_plan(path)
    fetch = Reader() if fetch is None else fetch
    records, workflows, errors = [], [], []

    def error(context, exc):
        detail = (
            exc.public()
            if isinstance(exc, InspectionError)
            else dict(code="INVALID_SOURCE_EVIDENCE", attempts=None, http_status=None)
        )
        errors.append(dict(context=context, **detail))

    try:
        metadata = fetch(f"repos/{repository}")
        default_main = metadata.get("default_branch") == "main"
    except InspectionError as exc:
        error("repository", exc)
        default_main = None
    for workflow in original.WORKFLOWS:
        try:
            metadata = fetch(f"repos/{repository}/actions/workflows/{workflow}")
            data = fetch(
                f"repos/{repository}/actions/workflows/{workflow}/runs?branch=main&per_page=100"
            )
            runs, total = data["workflow_runs"], data["total_count"]
            if (
                not isinstance(runs, list)
                or len(runs) > 100
                or type(total) is not int
                or total < len(runs)
                or len(runs) != min(total, 100)
            ):
                raise InspectionError("INVALID_RUN_INVENTORY")
            workflows.append(
                dict(
                    workflow=workflow,
                    state=metadata.get("state", "unknown"),
                    default_branch_is_main=default_main,
                    returned_runs=len(runs),
                    scheduled_runs_in_returned_history=sum(
                        isinstance(r, dict) and r.get("event") == "schedule" for r in runs
                    ),
                    total_workflow_runs=total,
                    history_truncated=total > len(runs),
                )
            )
        except (InspectionError, ValueError, KeyError, TypeError) as exc:
            error(workflow, exc)
            continue
        seen = set()
        for run in runs:
            context = workflow
            try:
                # Validate provenance and IDs before constructing the jobs URL.
                if not isinstance(run, dict) or run.get("path") != ".github/workflows/" + workflow:
                    raise InspectionError("INVALID_RUN_PROVENANCE")
                for field in ("created_at", "run_started_at"):
                    if run.get(field) is not None:
                        if (
                            not isinstance(run[field], str)
                            or datetime.fromisoformat(run[field].replace("Z", "+00:00")).tzinfo
                            is None
                        ):
                            raise InspectionError("INVALID_RUN_TIMESTAMP")
                original.run_evidence(run, [], repository)
                if run["id"] in seen:
                    raise InspectionError("DUPLICATE_RUN")
                seen.add(run["id"])
                context += ":" + str(run["id"])
                record = original.run_evidence(run, jobs(fetch, repository, run["id"]), repository)
                records.append(record)
            except (
                InspectionError,
                ValueError,
                KeyError,
                TypeError,
                OverflowError,
                AttributeError,
            ) as exc:
                error(context, exc)
    return dict(
        schema_version=1,
        as_of_utc=datetime.now(timezone.utc).isoformat(),
        repository=repository,
        status="INCOMPLETE_EVIDENCE" if errors else "TIMELINE_INSPECTED",
        runs=records,
        workflows=workflows,
        errors=errors,
        requests=getattr(fetch, "requests", None),
        retries=getattr(fetch, "retries", None),
        original_interpreter_sha256=core.sha(Path(original.__file__)),
        coverage="Latest 100 main runs per collector workflow; at most 1000 latest-attempt jobs per run. Truncation is explicit; this is not complete history.",
        scope="Non-atomic read-only metadata inspection. No logs, orders, market outcomes, scientific enrollment or host qualification. Inspection success does not establish successful collection; missing evidence is never a zero or a passing sample.",
    )


def render(result):
    text = "## Collector timeline inspection\n\n"
    text += f"Status: **{result['status']}**. Retained run timelines: {len(result['runs'])}; unresolved metadata errors: {len(result['errors'])}.\n\n"
    text += f"GET attempts: {result['requests']}; transient retries: {result['retries']}.\n\n"
    text += (
        "| Workflow | Returned runs | Reported total | History truncated |\n|---|---:|---:|---|\n"
    )
    for row in result["workflows"]:
        text += f"| {row['workflow']} | {row['returned_runs']} | {row['total_workflow_runs']} | {row['history_truncated']} |\n"
    text += "\n" + result["scope"] + "\n"
    return text


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args(argv)
    if args.summary is not None and args.summary.resolve() == args.out.resolve():
        parser.error("summary and JSON output must use different files")
    if args.out.exists() or args.out.is_symlink():
        parser.error("choose a new output file; partial failures are retained")
    result = inspect(args.repository)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("xb") as output:
        output.write(core.encoded(result))
    if args.summary is not None:
        with args.summary.open("a") as summary:
            summary.write(render(result))
    ok = result["status"] == "TIMELINE_INSPECTED"
    level = "notice" if ok else "error"
    print(
        f"::{level} title=Collection timeline inspection::status={result['status']} runs={len(result['runs'])} errors={len(result['errors'])} retries={result['retries']}"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

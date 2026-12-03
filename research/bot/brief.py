"""Source-verified reviewer brief; separates prediction, economics and execution."""

import argparse
import hashlib
from html import escape
import io
from pathlib import Path
import re
import zipfile

from research.bot import core, execution, fee_frontier, workbench

REPO = "https://github.com/evananann/crypto-exec-lab/blob/main/"
FILES = {"evidence.json", "brief.md", "index.html", "checksums.json"}


def research_action(campaign):
    return (
        "FURTHER_INDEPENDENT_RESEARCH_ONLY"
        if campaign["conclusion"] == "CONSISTENT_FURTHER_RESEARCH_ONLY"
        and campaign["completed_sessions"] == campaign["expected_sessions"]
        and len(campaign["completed_session_results"]) == campaign["expected_sessions"]
        and all(
            s["conclusion"] == "FURTHER_RESEARCH_ONLY"
            for s in campaign["completed_session_results"]
        )
        else "WITHHOLD_ADVANCEMENT"
    )


def build():
    anchors = {
        p: core.sha(p)
        for p in (
            workbench.CAMPAIGN / "checksums.json",
            fee_frontier.SOURCE / "checksums.json",
            execution.PUBLICATION / "checksums.json",
        )
    }
    campaign = workbench.campaign()
    costs = fee_frontier.published()
    fills = execution.published()
    bindings = {}
    for folder, names in (
        (
            workbench.CAMPAIGN,
            ["result.json", "checksums.json"]
            + ["session-" + s["day"] + ".json" for s in campaign["completed_session_results"]],
        ),
        (
            execution.PUBLICATION,
            ["observations.json", "protocol.json", "result.json", "checksums.json"],
        ),
        (
            fee_frontier.SOURCE,
            ["analysis.json", "session-results.json", "protocol.json", "checksums.json"],
        ),
    ):
        for name in names:
            path = folder / name
            bindings[str(path.relative_to(core.ROOT))] = core.sha(path)
    sessions = []
    for s in campaign["completed_session_results"]:
        raw = core.strict_json(
            (workbench.CAMPAIGN / ("session-" + s["day"] + ".json")).read_bytes()
        )
        sessions.append(dict(**s, benchmark_decision=raw.get("benchmark_decision")))
    pending = [s["day"] for s in campaign["slots"] if s["status"] in ("PENDING", "ATTEMPT_STARTED")]
    result = dict(
        schema_version=1,
        status="VERIFIED_REVIEWER_BRIEF",
        question="Does Binance information improve OKX forecasts, and does the available evidence justify aggressive execution?",
        decision="DO_NOT_DEPLOY",
        research_action=research_action(campaign),
        as_of=campaign["as_of"],
        campaign=dict(
            conclusion=campaign["conclusion"],
            completed_sessions=campaign["completed_sessions"],
            expected_sessions=campaign["expected_sessions"],
            slots=[
                {k: s.get(k) for k in ("day", "status", "conclusion")} for s in campaign["slots"]
            ],
            sessions=sessions,
            report_url=campaign["report_url"],
        ),
        execution={
            k: fills[k]
            for k in (
                "conclusion",
                "accounting_reconciled",
                "evidence_kind",
                "completed_round_trips",
                "observed_orders",
                "quote_snapshots",
                "latency_calibrated",
                "production_calibrated",
                "blockers",
            )
        },
        economics=costs,
        evidence_gates=[
            dict(
                id="campaign",
                state="PENDING" if pending else "RETAIN_ALL_DISPOSITIONS",
                detail="Retain every frozen slot; unresolved dates: "
                + (", ".join(pending) or "none")
                + ". No retries, replacement observations or outcome-driven tuning.",
            ),
            dict(
                id="execution",
                state="NOT_VALIDATED",
                detail="Target-matched, out-of-time execution validation remains unestablished; spot demo accounting does not validate perpetual fills.",
            ),
            dict(
                id="host",
                state="NOT_QUALIFIED",
                detail="Supervised recordings do not qualify an always-on acquisition host; no collection service is installed by this brief.",
            ),
            dict(
                id="improvement",
                state="NEW_EVIDENCE_REQUIRED",
                detail="Retain earlier failures and inspected data as development history. Any new candidate family needs a new declared protocol and untouched evaluation, separate from this frozen campaign.",
            ),
        ],
        scope=[
            "This brief consolidates separate experiments; forecast losses, historical book counterfactuals and spot-demo fills are not one combined backtest.",
            "The dated campaign is exploratory and incomplete until all declared dispositions are retained. Software receive clocks and local hashes do not prove independent preregistration or unseen data.",
            "No pooled significance, executable alpha, capital growth, full raw-tape replay or independent replication is produced by this export.",
            "Public evidence only: no account authentication, private journals, uploaded studies, local request history or credentials are read or bundled.",
        ],
        source_sha256=bindings,
        implementation_sha256=core.sha(Path(__file__)),
        new_observations=0,
        models_fitted=False,
        statistical_inference_performed=False,
        deployment_authorized=False,
        formal_conclusion_authorized=False,
    )
    # Do not export a mixed snapshot if a publication changes during assembly.
    if any(core.sha(p) != digest for p, digest in anchors.items()) or any(
        core.sha(core.ROOT / name) != digest for name, digest in bindings.items()
    ):
        raise ValueError("Evidence changed during brief assembly.")
    return result


def render(r):
    c, e = r["campaign"], r["execution"]
    p = r["economics"]["phases"]["full"]
    curve = next(v for v in p["curves"] if v["delay_ms"] == 50)
    net = fee_frontier.scenario(curve, 5)["conditional_mean_net_bps"]
    text = f"# Research decision brief\n\n**DO NOT DEPLOY · {r['research_action'].replace('_', ' ')}**\n\nEvidence snapshot: {r['as_of']}. This is a dated publication, not live account or collection status.\n\n"
    finding = (
        "The campaign clears its declared forecast screen for further independent research only; aggressive execution remains unsupported."
        if r["research_action"] == "FURTHER_INDEPENDENT_RESEARCH_ONLY"
        else "The available evidence does not justify advancing the current candidate or deploying aggressive execution."
    )
    text += (
        "## Question and decision\n\n"
        + r["question"]
        + "\n\n"
        + finding
        + " This is a scoped research decision, not proof that cross-venue information can never be useful.\n\n"
    )
    text += f"## Forecast evidence\n\n{c['completed_sessions']}/{c['expected_sessions']} frozen sessions completed. Campaign status: {c['conclusion']}. Both local and zero-return controls remain required; every date is retained separately.\n\n"
    text += (
        "Frozen slot dispositions: "
        + "; ".join(s["day"] + " " + s["status"] for s in c["slots"])
        + ".\n\n"
    )
    text += "| UTC session | Local MAE bps | Candidate MAE bps | Zero MAE bps | Eligible / declared | Verdict |\n|---|---:|---:|---:|---:|---|\n"
    for s in c["sessions"]:
        m = s["metrics"]
        values = (
            [f"{m[k]['mae_bps']:.6f}" for k in ("baseline", "candidate", "zero")]
            if m
            else ["Unavailable"] * 3
        )
        coverage = (
            "Unavailable"
            if s["eligible_opportunities"] is None or s["total_opportunities"] is None
            else f"{s['eligible_opportunities']}/{s['total_opportunities']}"
        )
        text += (
            "| "
            + " | ".join(
                [
                    s["day"],
                    *values,
                    coverage,
                    s["conclusion"],
                ]
            )
            + " |\n"
        )
    text += "\nAdjusted paired MAE-reduction intervals, positive favoring the candidate (bps):\n\n"
    for s in c["sessions"]:
        u = (s.get("benchmark_decision") or {}).get("simultaneous_uncertainty", {})
        if not u.get("performed"):
            text += f"- {s['day']}: inference unavailable; no interval is imputed.\n"
            continue
        text += (
            f"- {s['day']}: "
            + "; ".join(
                f"{name} [{v['lower']:+.6f}, {v['upper']:+.6f}]"
                for name, v in u["intervals"].items()
            )
            + f". Declared comparison family: {u['family_size']}.\n"
        )
    text += "\nThese short-window bootstrap intervals depend on unverified stationarity/dependence assumptions and are not power guarantees. No daily pooling or forecast-to-profit conversion occurs.\n\n"
    text += f"## Execution economics — a separate historical experiment\n\nAt 50 ms, price-only round trip: **{curve['price_only_mean_bps']:+.6f} bps**. Entry-notional zero-mean fee: **{curve['break_even_fee_bps_per_fill']:.6f} bps per fill**. At assumed 5 bps per fill, conditional mean: **{net:+.6f} bps**. Both recorded spread crosses are included; exit fees use exit notional. No fee tier is verified.\n\nCoverage: **{p['available_slots']}/{p['planned_slots']} slots**, {p['observed_dates']} dates, {p['overlapping_signals']} overlapping signals. Equal observed-date weights and ex-post quote/depth eligibility do not establish independent executable trades. Original disposition: {r['economics']['original_scientific_conclusion']}. Missing slots remain missing.\n\n"
    text += f"## Execution validation — a separate spot-demo batch\n\n{e['completed_round_trips']} round trips, {e['observed_orders']} orders and {e['quote_snapshots']} quote snapshots. Redacted accounting reconciles: {e['accounting_reconciled']}. Status: {e['conclusion']}. Accounting consistency is not target-matched perpetual execution calibration; no fresh account check is performed.\n\n"
    text += (
        "## Remaining evidence gates\n\n"
        + "\n".join("- " + g["state"] + ": " + g["detail"] for g in r["evidence_gates"])
        + "\n\n"
    )
    text += (
        "## Scope and source verification\n\n" + "\n".join("- " + v for v in r["scope"]) + "\n\n"
    )
    text += (
        "Source reports: [forecast campaign]("
        + c["report_url"]
        + "), [book replay]("
        + REPO
        + "reports/latency_cost_20261124/README.md), [execution diagnostic]("
        + REPO
        + "reports/execution_readiness_20261202/README.md).\n\nThe JSON retains exact values and source hashes. Package checksums detect byte changes; they do not authenticate venues or replace raw-source replay. Verify against the matching repository revision with `python -m research.bot.brief verify --path /path/to/export`.\n"
    )
    return text, html_document(text)


def html_document(text):
    """Render only the fixed brief template's headings, tables and lists."""

    def inline(value):
        value = escape(value)
        value = re.sub(r"\*\*(.*?)\*\*", r"<strong>\1</strong>", value)
        value = re.sub(r"`([^`]+)`", r"<code>\1</code>", value)
        return re.sub(
            r"\[([^\]]+)\]\((https://github\.com/[A-Za-z0-9_./:-]+)\)",
            r'<a href="\2">\1</a>',
            value,
        )

    body, table, listing = [], False, False
    for line in text.splitlines():
        if table and not line.startswith("|"):
            body.append("</tbody></table></div>")
            table = False
        if listing and not line.startswith("- "):
            body.append("</ul>")
            listing = False
        if line.startswith("|"):
            if re.fullmatch(r"[|:\- ]+", line):
                continue
            cells = [inline(v.strip()) for v in line.strip("|").split("|")]
            if not table:
                body.append(
                    '<div class="table"><table><thead><tr>'
                    + "".join("<th>" + v + "</th>" for v in cells)
                    + "</tr></thead><tbody>"
                )
                table = True
            else:
                body.append("<tr>" + "".join("<td>" + v + "</td>" for v in cells) + "</tr>")
        elif line.startswith("- "):
            if not listing:
                body.append("<ul>")
                listing = True
            body.append("<li>" + inline(line[2:]) + "</li>")
        elif line.startswith("## "):
            body.append("<h2>" + inline(line[3:]) + "</h2>")
        elif line.startswith("# "):
            body.append("<h1>" + inline(line[2:]) + "</h1>")
        elif line:
            body.append("<p>" + inline(line) + "</p>")
    if table:
        body.append("</tbody></table></div>")
    if listing:
        body.append("</ul>")
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Research decision brief</title><style>body{font:15px/1.5 system-ui;color:#18372f;max-width:1000px;margin:2rem auto;padding:1rem}h1{font:32px Georgia,serif}h2{font-size:19px;margin-top:1.8rem}p,li,code{overflow-wrap:anywhere}.table{overflow:auto}table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:9px;text-align:left;border-bottom:1px solid #c9d9cd}code{font-size:12px}@media print{@page{size:A4;margin:14mm}body{font-size:10pt;margin:0;padding:0}h2{break-after:avoid}tr{break-inside:avoid}thead{display:table-header-group}.table{overflow:visible}table{font-size:8pt}}</style><main>'
        + "".join(body)
        + "</main></html>"
    )


def package():
    r = build()
    md, html = render(r)
    files = {"evidence.json": core.encoded(r), "brief.md": md.encode(), "index.html": html.encode()}
    files["checksums.json"] = core.encoded(
        {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    )
    return files


def archive():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as out:
        for name, data in package().items():
            out.writestr(name, data)
    return stream.getvalue()


def write(out):
    files = package()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        (out / name).write_bytes(data)


def verify(out):
    out = Path(out)
    if out.is_symlink() or {p.name for p in out.iterdir()} != FILES:
        raise ValueError("Unexpected reviewer brief inventory.")
    expected = package()
    for name in FILES:
        path = out / name
        if (
            path.is_symlink()
            or not path.is_file()
            or path.stat().st_size > core.MAX_BYTES
            or path.read_bytes() != expected[name]
        ):
            raise ValueError("Brief differs from the currently verified publications or method.")
    return True


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    p = sub.add_parser("export")
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("verify")
    p.add_argument("--path", type=Path, required=True)
    args = cli.parse_args()
    try:
        write(args.out) if args.action == "export" else verify(args.path)
        print("VERIFIED_REVIEWER_BRIEF: research only; no deployment authorization.")
        return 0
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, core.StudyError):
        print("BLOCKED_INTEGRITY: Reviewer brief did not verify; preserve the original evidence.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

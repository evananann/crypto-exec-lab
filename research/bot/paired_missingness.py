"""Audit shared-action cancellation and unresolved paired quoted utilities."""

import argparse
import csv
from html import escape
import io
import math
from pathlib import Path
import shutil
import tempfile

from research.bot import core, cost_gate_trial as trial, design_restore

PUBLICATION = core.ROOT / "reports/paired_missingness_synthetic_20261210"
LIMITS = [
    "This is a descriptive missingness audit of an already verified local trial, not new market data, inference, authenticated registration or execution validation.",
    "Shared-action cancellation is conditional on a finite common utility completion for the same action, opportunity, size, clocks, fees and execution rule. Equal intents do not establish equal real fills or make an infeasible full fill feasible.",
    "An unknown utility is never filled with zero. Only the paired difference of identical known actions cancels under the shared-utility assumption. Two unknown actions do not identify a difference.",
    "Original absolute utilities, coverage flags and strict paired means remain unchanged. A conditional relative comparison can be available while both absolute policy means remain unknown; it cannot establish profitability.",
    "Every opportunity and all five planned comparisons remain. Known contributions divide by the complete calendar, never by surviving observations. No missing-at-random assumption or outcome-based exclusion is used.",
    "The unresolved-average tipping value is an algebraic sensitivity threshold, not an estimate, imputation, confidence interval or plausible bound. The actual unresolved average must exceed it for a strictly positive paired mean, conditional on any stated cancellations.",
    "If unresolved comparisons remain, their sign is not established by this audit. Cancellation assumptions do not fix missing source coverage, incomplete decisions, undefined execution outcomes or the absence of a justified dependence plan.",
    "The fixed public cases are entirely synthetic. Supplied inputs remain unauthenticated; hashes bind replay bytes, not creation time, unseen outcomes or original source truth. No deployment or research advancement is authorized.",
]
FIELDS = (
    "opportunity_id",
    "decision_time_ms",
    "candidate",
    "control",
    "candidate_action",
    "control_action",
    "candidate_net_bps",
    "control_net_bps",
    "pair_status",
    "conditional_difference_bps",
)


def require(ok):
    if not ok:
        raise ValueError("Paired missingness audit did not verify")


def methods():
    return {**trial.methods(), str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))}


def comparisons(source):
    """Internal arithmetic; public entry points verify the complete source first."""
    n = source["total_opportunities"]
    require(n > 0 and n == len(source["opportunities"]))
    rows, contrasts = [], []
    for candidate, control in trial.CONTRASTS:
        original = next(
            p for p in source["contrasts"] if (p["candidate"], p["control"]) == (candidate, control)
        )
        values, canceled, unresolved = [], 0, 0
        for opportunity in source["opportunities"]:
            a, b = (opportunity["policies"][name] for name in (candidate, control))
            av, bv = a["net_bps"], b["net_bps"]
            if a["action"] is not None and a["action"] == b["action"]:
                # The parent is one common quote-utility evaluator with shared settings.
                # Reject contradictory records, rather than mask them with cancellation.
                require(type(a["action"]) is int and a["action"] in (-1, 0, 1) and a == b)
                if av is None:
                    canceled += 1
                    status = "CONDITIONAL_SHARED_ACTION_CANCELLATION"
                else:
                    status = "OBSERVED_SAME_ACTION_ZERO"
                delta = 0.0
            elif av is not None and bv is not None:
                require(all(type(v) in (int, float) and math.isfinite(v) for v in (av, bv)))
                delta = av - bv
                status = "OBSERVED_PAIRED_DIFFERENCE"
            else:
                delta = None
                unresolved += 1
                status = "UNRESOLVED_PAIRED_DIFFERENCE"
            if delta is not None:
                values.append(delta)
            rows.append(
                dict(
                    opportunity_id=opportunity["opportunity_id"],
                    decision_time_ms=opportunity["decision_time_ms"],
                    candidate=candidate,
                    control=control,
                    candidate_action=a["action"],
                    control_action=b["action"],
                    candidate_net_bps=av,
                    control_net_bps=bv,
                    pair_status=status,
                    conditional_difference_bps=delta,
                )
            )
        total = math.fsum(values)
        mean = None if unresolved else total / n
        if original["mean_difference_bps"] is not None:
            require(
                mean is not None
                and math.isclose(mean, original["mean_difference_bps"], rel_tol=0, abs_tol=1e-12)
            )
        contrasts.append(
            dict(
                candidate=candidate,
                control=control,
                opportunities=n,
                original_unknown_pairs=original["unknown_pairs"],
                original_strict_mean_difference_bps=original["mean_difference_bps"],
                conditional_canceled_unknown_pairs=canceled,
                unresolved_pairs=unresolved,
                known_or_conditionally_canceled_pairs=n - unresolved,
                known_contribution_to_full_calendar_bps=total / n,
                conditional_mean_difference_bps=mean,
                unresolved_average_to_reach_zero_bps=-total / unresolved if unresolved else None,
                cancellation_assumption_required=canceled > 0,
                status="UNRESOLVED"
                if unresolved
                else "CONDITIONAL_ON_SHARED_UTILITY"
                if canceled
                else "FULLY_MEASURED_PAIRED_DIFFERENCES",
            )
        )
    return contrasts, rows


def analyze(source_dir, expected_id):
    source = trial.verify_result(source_dir, expected_id)
    contrasts, rows = comparisons(source)
    return dict(
        kind="PAIRED_QUOTED_UTILITY_MISSINGNESS_AUDIT_V1",
        journal_id=source["journal_id"],
        evidence_kind=source["evidence_kind"],
        source_status=source["status"],
        total_opportunities=source["total_opportunities"],
        original_missing_label_rows=source["missing_label_rows"],
        original_complete_measurement_coverage=source["complete_measurement_coverage"],
        original_policies=source["policies"],
        contrasts=contrasts,
        paired_rows=rows,
        source_sha256={p.name: core.sha(p) for p in sorted(Path(source_dir).iterdir())},
        methods=methods(),
        statistical_inference_performed=False,
        missing_utilities_imputed=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        observations_collected_by_this_command=0,
        account_actions_performed=0,
        limitations=list(LIMITS),
    )


def csv_report(result):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(result["paired_rows"])
    return out.getvalue()


def render(result):
    def value(v):
        return "WITHHELD / NOT APPLICABLE" if v is None else f"{v:.6f}"

    header = [
        "Candidate / control",
        "Original unknown pairs",
        "Conditional cancellations",
        "Unresolved pairs",
        "Conditional mean bps",
        "Unresolved average for zero bps",
    ]
    rows = [
        [
            p["candidate"] + " / " + p["control"],
            str(p["original_unknown_pairs"]),
            str(p["conditional_canceled_unknown_pairs"]),
            str(p["unresolved_pairs"]),
            value(p["conditional_mean_difference_bps"]),
            value(p["unresolved_average_to_reach_zero_bps"]),
        ]
        for p in result["contrasts"]
    ]
    intro = f"Evidence: {result['source_status']}. Full calendar: {result['total_opportunities']} opportunities. Original missing measurement rows: {result['original_missing_label_rows']}."
    note = "Conditional cancellation requires a finite common utility completion under identical quoted execution rules. It is not an observed fill or a repaired absolute outcome. Tipping values are algebraic thresholds, not estimates or bounds."
    md = "# Paired missingness audit\n\n" + intro + "\n\n**" + note + "**\n\n"
    md += "| " + " | ".join(header) + " |\n|" + "---|" * len(header) + "\n"
    md += "".join("| " + " | ".join(row) + " |\n" for row in rows)
    md += "\n## Original absolute policy means (unchanged)\n\n"
    md += "\n".join(
        f"- {name}: {value(p['mean_net_bps'])}; {p['unknown_utilities']} unknown utilities."
        for name, p in result["original_policies"].items()
    )
    md += "\n\n" + "\n".join("- " + text for text in LIMITS) + "\n"
    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Paired missingness audit</title><style>'
        + trial.STYLE
        + "</style><main><h1>Paired missingness audit</h1><p>"
        + escape(intro)
        + "</p><p><strong>"
        + escape(note)
        + '</strong></p><div class="scroll" tabindex="0"><table><thead><tr>'
    )
    page += "".join("<th>" + escape(h) + "</th>" for h in header) + "</tr></thead><tbody>"
    page += (
        "".join(
            "<tr>" + "".join("<td>" + escape(v) + "</td>" for v in row) + "</tr>" for row in rows
        )
        + "</tbody></table></div>"
    )
    page += "<h2>Original absolute policy means (unchanged)</h2><ul>"
    page += (
        "".join(
            "<li>"
            + escape(
                f"{name}: {value(p['mean_net_bps'])}; {p['unknown_utilities']} unknown utilities."
            )
            + "</li>"
            for name, p in result["original_policies"].items()
        )
        + "</ul><ul>"
    )
    page += "".join("<li>" + escape(text) + "</li>" for text in LIMITS) + "</ul></main></html>"
    return md, page


def write(source_dir, expected_id, out):
    result = analyze(source_dir, expected_id)
    out = Path(out)
    trial.execution.forecast_packet.permitted(out, result["evidence_kind"])
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    shutil.copytree(source_dir, out / "source")
    core.save(out / "audit.json", result)
    (out / "paired-rows.csv").write_text(csv_report(result))
    md, page = render(result)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(
        out / "checksums.json",
        {str(p.relative_to(out)): core.sha(p) for p in out.rglob("*") if p.is_file()},
    )
    require(design_restore.equivalent(verify(out, expected_id), result))
    return result


def verify(out, expected_id):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    # Parent verifies the explicit original pin before admitting any source labels.
    result = analyze(out / "source", expected_id)
    names = {
        "source",
        "audit.json",
        "paired-rows.csv",
        "README.md",
        "report.html",
        "checksums.json",
    }
    require({p.name for p in out.iterdir()} == names)
    for name in names - {"source"}:
        trial.execution.read(out / name, 8000000)
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {
            str(p.relative_to(out)): core.sha(p)
            for p in out.rglob("*")
            if p.is_file() and p != out / "checksums.json"
        }
    )
    require(design_restore.equivalent(core.strict_json((out / "audit.json").read_bytes()), result))
    md, page = render(result)
    require(
        (out / "README.md").read_text() == md
        and (out / "report.html").read_text() == page
        and (out / "paired-rows.csv").read_bytes() == csv_report(result).encode()
    )
    return result


def demonstration(out):
    out = Path(out)
    require(not out.exists())
    trial.verify_demonstration(trial.PUBLICATION)
    summary = core.strict_json((trial.PUBLICATION / "demonstration.json").read_bytes())
    pin = summary["journal_id"]
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        results = {
            name: write(trial.PUBLICATION / name, pin, root / name)
            for name in ("complete", "missing")
        }
        core.save(
            root / "demonstration.json",
            dict(
                kind="SYNTHETIC_PAIRED_MISSINGNESS_DEMONSTRATION_V1",
                journal_id=pin,
                cases={name: r["contrasts"] for name, r in results.items()},
                real_market_evidence=False,
                research_advancement_authorized=False,
                deployment_authorized=False,
                methods=methods(),
            ),
        )
        md = "# Synthetic paired missingness audit\n\n**Invented method demonstration only.** Both cases use the original pinned decision journal. Absolute outcomes are never imputed.\n\n"
        page = (
            '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Synthetic paired missingness audit</title><style>'
            + trial.STYLE
            + "</style><h1>Synthetic paired missingness audit</h1><p><strong>Invented method demonstration only. No new market finding or deployment authorization.</strong></p>"
        )
        for name, r in results.items():
            md += f"- [{name} measurements]({name}/README.md)\n"
            page += (
                "<section><h2>"
                + name
                + " measurements</h2>"
                + render(r)[1].split("<main>", 1)[1].split("</main>", 1)[0]
                + "</section>"
            )
        (root / "README.md").write_text(md)
        (root / "report.html").write_text(page + "</html>")
        core.save(
            root / "checksums.json",
            {str(p.relative_to(root)): core.sha(p) for p in root.rglob("*") if p.is_file()},
        )
        shutil.copytree(root, out)
    return results


def verify_demonstration(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    files = list(out.rglob("*"))
    require(len(files) <= 55 and all(not p.is_symlink() for p in files))
    for p in files:
        if p.is_file():
            trial.execution.read(p, 8000000)
    with tempfile.TemporaryDirectory() as directory:
        fresh = Path(directory) / "fresh"
        result = demonstration(fresh)
        require(
            {str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*") if p.is_file()}
            == {str(p.relative_to(fresh)): p.read_bytes() for p in fresh.rglob("*") if p.is_file()}
        )
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    p = sub.add_parser("audit")
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--expected-journal-id", required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("verify")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--expected-journal-id", required=True)
    for name in ("demonstration", "verify-demonstration"):
        p = sub.add_parser(name)
        p.add_argument("--out", type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        if a.mode == "audit":
            write(a.source, a.expected_journal_id, a.out)
        elif a.mode == "verify":
            verify(a.out, a.expected_journal_id)
        elif a.mode == "demonstration":
            demonstration(a.out)
        else:
            verify_demonstration(a.out)
        print(
            "VERIFIED_DESCRIPTIVE_MISSINGNESS_AUDIT; conditional algebra only; no advancement or deployment."
        )
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        RecursionError,
        UnicodeError,
        csv.Error,
    ):
        print(
            "BLOCKED_MISSINGNESS_AUDIT: verified complete source and original pinned journal identity required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

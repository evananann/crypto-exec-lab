"""Reproduce a bounded, current research decision without changing source studies."""

import argparse
from html import escape
from pathlib import Path
import textwrap

from research import v1_closeout
from research.bot import (
    account_fees,
    brief,
    case_bootstrap_diagnostic as bootstrap,
    core,
    retained_model_ablation as ablation,
    source_reuse,
    spot_error_attribution as attribution,
)
from research.decision_study.okx_demo import DemoError

PUBLICATION = core.ROOT / "reports/current_decision_20261216"
CAMPAIGN = core.ROOT / "reports/reviewer_brief_20261204"
FILES = {"result.json", "README.md", "report.html", "research-memo.pdf"}
SOURCES = (
    (v1_closeout.PACKAGE, "v1-decision.json"),
    (CAMPAIGN, "evidence.json"),
    (ablation.PUBLICATION, "result.json"),
    (bootstrap.PUBLICATION, "result.json"),
    (source_reuse.PUBLICATION, "result.json"),
    (attribution.PUBLICATION, "result.json"),
    (account_fees.PUBLICATION, "result.json"),
)
GATES = [
    (
        "Acquisition",
        "OPEN",
        "Qualified continuous capture, clock diagnostics and retained missing-slot dispositions; hosting remains deferred.",
    ),
    (
        "Execution",
        "OPEN",
        "Target BTC-USDT-SWAP account readiness and out-of-time fill, fee, rejection and cancel evidence; spot fills cannot substitute.",
    ),
    (
        "Inference",
        "OPEN",
        "Independently justified dependence assumptions, calibrated error control and a feasible evidence budget; synthetic method checks alone cannot qualify market inference.",
    ),
    (
        "Independent evaluation",
        "OPEN",
        "Freeze the supported question, models, local-only and zero controls, full calendar, execution rules, hurdle and stopping rule before fresh evaluation. Preserve all failures and abstentions.",
    ),
]


def require(ok):
    if not ok:
        raise ValueError("Current research decision did not verify.")


def receipts():
    return {
        str((folder / name).relative_to(core.ROOT)): core.sha(folder / name)
        for folder, result in SOURCES
        for name in (result, "checksums.json")
    }


def methods():
    return {
        str(Path(m.__file__).relative_to(core.ROOT)): core.sha(Path(m.__file__))
        for m in (
            v1_closeout,
            brief,
            core,
            ablation,
            bootstrap,
            source_reuse,
            attribution,
            account_fees,
        )
    } | {str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))}


def build():
    before, implementation = receipts(), methods()
    v1_closeout.verify_package()
    brief.verify(CAMPAIGN)
    a = ablation.verify(ablation.PUBLICATION)
    b = bootstrap.verify(bootstrap.PUBLICATION)
    reuse = source_reuse.verify(source_reuse.PUBLICATION)
    fills = attribution.verify(attribution.PUBLICATION)
    fees = account_fees.verify(account_fees.PUBLICATION)
    v1 = core.strict_json((v1_closeout.PACKAGE / "v1-decision.json").read_bytes())
    campaign = core.strict_json((CAMPAIGN / "evidence.json").read_bytes())["campaign"]
    require(v1["deployment_decision"] == "DO_NOT_DEPLOY")
    require(v1["scientific_conclusion"] == "inconclusive_missing_coverage_or_precision")
    require(campaign["conclusion"] == "OBSERVED_BENCHMARK_FAILURE")
    require(a["finding"] == "DESCRIPTIVE_BENCHMARK_FAILURE" and not a["independent_holdout"])
    require(
        not b["market_coverage_validated"] and not fills["target_perpetual_execution_validated"]
    )
    require(not fees["target_swap_tradability_established"])
    null_cells = [
        c for c in b["cells"] if c["scenario"] == "global_null" and c["persistence"] == 0.8
    ]
    require(len(null_cells) == 3)
    result = dict(
        kind="CURRENT_BOUNDED_RESEARCH_DECISION_V1",
        as_of="2026-12-16",
        question="Does Binance information add economically usable value to an OKX execution decision beyond local information alone?",
        decision="DO_NOT_DEPLOY",
        research_action="WITHHOLD_ADVANCEMENT",
        economic_value="UNESTABLISHED",
        v1_scientific_conclusion=v1["scientific_conclusion"],
        original_campaign=dict(
            conclusion=campaign["conclusion"],
            completed_sessions=campaign["completed_sessions"],
            expected_sessions=campaign["expected_sessions"],
        ),
        development=dict(
            finding=a["finding"],
            training_rows=a["training_rows"],
            evaluation_rows=a["evaluation_rows"],
            sessions=a["sessions"],
            combined=a["combined"],
            independent_holdout=False,
        ),
        source_reuse={
            k: reuse[k]
            for k in (
                "unique_indexed_archives",
                "unique_indexed_target_rows",
                "mapped_answer_scopes",
                "effective_sample_size",
                "global_selection_history_complete",
            )
        },
        quoted_round_trip=v1["round_trip"],
        synthetic_inference=dict(
            evidence_kind="SYNTHETIC_KNOWN_TRUTH_DIAGNOSTIC",
            persistent_global_null=[
                {
                    k: c[k]
                    for k in (
                        "block_ms",
                        "trials",
                        "false_positive_rate",
                        "conditional_joint_coverage",
                    )
                }
                for c in null_cells
            ],
            market_coverage_validated=False,
        ),
        spot_accounting=dict(
            source_order_count=fills["source_order_count"],
            trace_rows=fills["trace_rows"],
            reference_delay_ms=fills["reference_delay_ms"],
            cells=[
                c for c in fills["cells"] if c["assumed_delay_ms"] == fills["reference_delay_ms"]
            ],
            target_perpetual_execution_validated=False,
        ),
        fee_snapshot={
            k: fees[k]
            for k in (
                "created_at_utc",
                "products",
                "account_mode",
                "target_swap_tradability_established",
                "historical_results_repriced",
            )
        },
        gates=[dict(gate=g, state=s, requirement=r) for g, s, r in GATES],
        scope="Seven specified public source packages, not an exhaustive project or global selection-history audit. Distinct studies are not pooled into one backtest.",
        verification="Parent package verification and derived arithmetic replay; original-archive selection replay remains a separate CI check. Hashes do not independently authenticate venues, accounts, timestamps or preregistration.",
        source_sha256=before,
        methods=implementation,
        new_market_observations=0,
        orders_submitted=0,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        research_advancement_authorized=False,
    )
    require(before == receipts() and implementation == methods())
    return result


def memo(r):
    d = r["development"]
    lines = []
    for day, s in d["sessions"].items():
        m = s["metrics"]
        lines.append(
            f"{day}: local MAE {m['local']['mae_bps']}; augmented MAE {m['cross_venue']['mae_bps']} bps ({s['opportunities']} rows)."
        )
    c = r["quoted_round_trip"]
    page1 = f"""# Cross-venue research decision
As of {r["as_of"]} | DO NOT DEPLOY | WITHHOLD ADVANCEMENT

## Economic question and decision
Does Binance information improve an OKX execution decision beyond local information alone, after costs? Economically usable incremental value remains unestablished. Retain the original V1 inconclusive scientific result and the later campaign's observed benchmark failure. Do not deploy aggressive taker trading or claim that passive quote defense is validated.

## Forecast evidence: mixed, retrospective development
Train fixed local-only and augmented ridge models on 130 December 2 rows. Evaluate on the same 260 December 3-4 rows; only the augmented model adds Binance momentum. Keep zero-return controls and all evaluation sessions.

{chr(10).join(lines)}

Pooled MAE reduction versus local: {d["combined"]["cross_venue_mae_reduction_vs_local_bps"]} bps. The augmented model worsens MAE on December 3 and improves it on December 4, failing the declared per-session screen. A pooled gain cannot override that failure. MAE reduction is forecast accuracy, not trading P&L or a tradable return.

These are already-inspected 130-second recordings with overlapping five-second labels on one-second grids. The bounded reuse index maps six forecast answer scopes to {r["source_reuse"]["unique_indexed_archives"]} archives and {r["source_reuse"]["unique_indexed_target_rows"]} unique target rows, including development training rows. These counts are not independent trades or full market days; effective sample size is unknown. No fresh holdout or population significance is established.

## Execution economics: separate historical quote counterfactual
At {c["delay_ms"]} ms entry delay, the retained one-second round-trip quote replay averages {c["before_fee_bps"]:.6f} bps before commission and {c["after_fee_bps"]:.6f} bps after {c["fee_bps_per_fill"]} bps per fill. Denominator: entry-price notional; equal observed-date means, {c["common_points"]} common points across {c["dates"]} occupied dates. Spread crosses are already embedded. These inspected quotes are not fills, a portfolio backtest, or the development forecast model's P&L.
"""
    rates = "; ".join(
        f"{p['instId']}: maker {p['maker_cost_bps']}, taker {p['taker_cost_bps']}"
        for p in r["fee_snapshot"]["products"]
    )
    cells = r["synthetic_inference"]["persistent_global_null"]
    failures = "; ".join(
        f"{c['block_ms'] // 1000}s blocks: {c['false_positive_rate']['successes']}/{c['trials']} false-positive trials, {c['conditional_joint_coverage']['successes']}/{c['trials']} joint coverage"
        for c in cells
    )
    page2 = f"""# What the evidence supports
## Accounting and fees: engineering evidence with instrument limits
Two short demo cash-spot batches supply {r["spot_accounting"]["source_order_count"]} actual orders. Their {r["spot_accounting"]["trace_rows"]} delay-sensitivity rows reuse those orders. At the fixed 50 ms assumption, the earlier raw fee mismatch is exactly attributed to a changed fill-price basis; the original mismatch count remains. All twelve observed fee vectors match the declared rate on their own observed bases. Native BTC and USDT identities reconcile separately. This does not establish latency calibration or perpetual execution quality.

The saved demo fee snapshot ({r["fee_snapshot"]["created_at_utc"]}) reports positive costs in bps per fill: {rates}. Both ordinary maker quotes are charges, not rebates. Same-venue, equal-notional taker+taker fees are 40 bps for spot and 10 bps for the swap, excluding spread, impact, funding, borrow and another venue's hedge fees. No historical results are repriced. The account reported spot-only mode; receiving a swap fee quote does not establish swap tradability. Future fees and zero-fee promotions are not verified.

## Inference diagnostic: failure retained
In the fixed synthetic persistent global-null scenario (persistence 0.8), {failures}. The family has five comparisons. The nominal interval procedure is unreliable under these tested conditions. All eighteen diagnostic conditions remain; no favorable block is selected. Monte Carlo counts are method diagnostics, not market observations, market p-values or validated market coverage.

## Explicit completion gates
{chr(10).join(g["gate"] + " [OPEN]: " + g["requirement"] for g in r["gates"])}

## Conclusion and scope
The lab can turn supported, structured hypotheses and supplied evidence into reproducible scoped reports. It cannot infer profitable trading from arbitrary text or replace absent evidence with more software. The current decision is complete for this specified source set; the empirical gates above remain open. Maker quote defense remains a separate unvalidated hypothesis.

This memo combines seven specified public packages, not all research or global selection history. Parent verification replays derived arithmetic; separate original-archive CI checks establish raw-line selection. Source hashes do not independently authenticate a venue, account, clock or preregistration. No observations, orders, formal inference or deployment authorization are created by this memo.

Reproduce from repository root:
.venv/bin/python -m research.bot.current_decision verify --out reports/current_decision_20261216
Source paths and SHA-256 receipts: adjacent result.json.
Historical V1 memo: reports/v1_closeout_20261201/final-memo.pdf
"""
    return page1.strip() + "\n\n<!-- pagebreak -->\n\n" + page2.strip() + "\n"


def pdf(text):
    """Render exactly two pages with embedded fonts and fixed PDF metadata."""
    import io
    import hashlib
    import matplotlib as mpl
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.figure import Figure

    pages = text.split("<!-- pagebreak -->")
    require(len(pages) == 2 and text.isascii())
    settings = {k: v for k, v in mpl.rcParamsDefault.items() if k != "backend"}
    settings.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42, "pdf.compression": 0})
    output = io.BytesIO()
    metadata = dict(
        Title="Cross-venue research decision",
        Author="crypto-exec-lab",
        CreationDate=None,
        ModDate=None,
        Subject=hashlib.sha256(text.encode()).hexdigest(),
    )
    with mpl.rc_context(settings), PdfPages(output, metadata=metadata) as document:
        for number, page in enumerate(pages, 1):
            figure = Figure(figsize=(595 / 72, 842 / 72))
            y = 790
            for paragraph in page.strip().splitlines():
                heading = paragraph.startswith("#")
                size, step = (
                    (15, 22) if paragraph.startswith("# ") else ((11, 17) if heading else (9.5, 13))
                )
                content = paragraph.lstrip("# ") if heading else paragraph
                for line in textwrap.wrap(content, width=70 if heading else 101) or [""]:
                    require(y >= 53)
                    figure.text(
                        48 / 595, y / 842, line, fontsize=size, color="#15343b", va="baseline"
                    )
                    y -= step
            figure.text(
                48 / 595,
                28 / 842,
                f"crypto-exec-lab | Current research decision | {number}/2",
                fontsize=8,
                color="#15343b",
            )
            document.savefig(figure)
    return output.getvalue()


def generated(r):
    text = memo(r)
    links = (
        "<p><a href='research-memo.pdf'>Download the two-page PDF</a></p><h2>Verified source packages</h2><ul>"
        + "".join(
            f"<li><a href='{brief.REPO + escape(str(folder.relative_to(core.ROOT)))}/{name}'>{escape(str(folder.relative_to(core.ROOT)))}</a></li>"
            for folder, name in SOURCES
        )
        + "</ul>"
    )
    page = brief.html_document(text.replace("<!-- pagebreak -->", "")).replace(
        "</main>", links + "</main>"
    )
    return {
        "result.json": core.encoded(r),
        "README.md": text.encode(),
        "report.html": page.encode(),
        "research-memo.pdf": pdf(text),
    }


def write(out):
    out = Path(out)
    require(not out.exists())
    files = generated(build())
    out.mkdir(parents=True)
    for name, raw in files.items():
        (out / name).write_bytes(raw)
    core.save(out / "checksums.json", {name: core.sha(out / name) for name in files})


def verify(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    require({p.name for p in out.iterdir()} == FILES | {"checksums.json"})
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {name: core.sha(out / name) for name in FILES}
    )
    r = build()
    require(all((out / name).read_bytes() == raw for name, raw in generated(r).items()))
    return r


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("export", "verify"))
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        (write if args.mode == "export" else verify)(args.out)
        print("VERIFIED_CURRENT_RESEARCH_DECISION: DO_NOT_DEPLOY; empirical gates remain open.")
        return 0
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, core.StudyError, DemoError):
        print("BLOCKED_CURRENT_RESEARCH_DECISION: a source, method or presentation did not verify.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

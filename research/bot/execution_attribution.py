"""Exact quoted P&L attribution on the unchanged retained execution diagnostic."""

import argparse
from base64 import b64decode
import csv
from decimal import Decimal, localcontext
from html import escape
import io
import math
from pathlib import Path

from research.bot import core, design_restore, forecast_execution, released_execution as parent

PUBLICATION = core.ROOT / "reports/execution_attribution_20261209"
COMPONENTS = (
    "decision_mid_markout_bps",
    "entry_mid_change_cost_bps",
    "spread_cross_cost_bps",
    "commission_cost_bps",
    "quoted_gross_bps",
    "quoted_net_bps",
    "fee_exposure_factor",
)
FIELDS = (
    "day",
    "opportunity_id",
    "policy",
    "status",
    "action",
    "signed_forecast_bps",
    "forecast_gap_bps",
    *COMPONENTS,
)
LIMITS = [
    "Deterministic accounting on the same inspected three 130-second windows and original fixed policies. All 390 opportunities and all three controls remain; overlapping targets are not independent trades. No new observations, fitted repair, statistical inference or promotion.",
    "Forecast gap is signed prediction minus realized decision-mid markout on active decisions. It describes ex-post prediction error, not a cash cost. It is never added to or subtracted from realized P&L.",
    "Entry-mid change is the signed price movement between the recorded decision and assumed arrival snapshots. It can help or hurt. It does not identify physical transport latency, an available zero-delay fill or the effect of a network upgrade.",
    "Spread crossing is already inside quoted entry and exit prices. The waterfall decomposes it for explanation, rather than charging it again. Commissions use each leg's own notional; every bps component shares the original decision-mid notional denominator.",
    "Full-calendar means include abstentions. Missing active utilities withhold component means and fee frontiers. Active-only forecasts and charts have explicit separate denominators; no active event is selected by outcome.",
    "The break-even per-fill commission is an algebraic boundary on the unchanged recorded actions and quotes, using equal-opportunity bps weights. It is not an offered fee tier, a fitted strategy, a maker rebate estimate or evidence that lower fees would cause profitable future fills.",
    "The candidate and baseline each act once at different timestamps in the last window. Their difference is a paired calendar-utility contrast, not the same trade with better execution. No pooling across dates or comparison of annualized returns is made.",
    "This layer verifies derived-input arithmetic. Original raw-line selection is checked by the separate original-archive replay chain. Displayed BBO size, receive/writer clocks, funding, borrowing, impact and actual fills retain their parent limitations.",
    "The original campaign and DO_NOT_DEPLOY decision remain unchanged. Target-matched fill validation, untouched evaluation and qualified acquisition remain open.",
]


def require(ok):
    if not ok:
        raise ValueError("Execution attribution did not reconcile")


def components(side, prediction, quote, quantity, fee):
    """A realized identity; forecast error is a separate diagnostic, never a P&L leg."""
    require(type(side) is int and side in (-1, 1))
    price = {
        key: forecast_execution.number(quote[key])
        for key in (
            "decision_bid",
            "decision_ask",
            "entry_bid",
            "entry_ask",
            "exit_bid",
            "exit_ask",
        )
    }
    for role in ("decision", "entry", "exit"):
        require(0 < price[role + "_bid"] <= price[role + "_ask"])
    qty = forecast_execution.number(quantity)
    rate = forecast_execution.number(fee)
    predicted = forecast_execution.number(prediction, Decimal("-1e15"))
    require(qty > 0)
    with localcontext() as ctx:
        ctx.prec = 50
        d, a, e = (
            (price[r + "_bid"] + price[r + "_ask"]) / 2 for r in ("decision", "entry", "exit")
        )
        entry = price["entry_ask" if side == 1 else "entry_bid"]
        exit_price = price["exit_bid" if side == 1 else "exit_ask"]
        mid = side * (e - d) / d * 10000
        change = side * (a - d) / d * 10000
        spread = (
            ((price["entry_ask"] - price["entry_bid"]) + (price["exit_ask"] - price["exit_bid"]))
            / 2
            / d
            * 10000
        )
        exposure = (entry + exit_price) / d
        commission = rate * exposure
        gross = side * (exit_price - entry) / d * 10000
        net = gross - commission
        # Decimal division can round recurring ratios; tolerance is absolute in bps.
        require(abs(mid - change - spread - gross) < Decimal("1e-35"))
        cash_net = qty * side * (exit_price - entry) - qty * (entry + exit_price) * rate / 10000
        require(abs(net - cash_net / (qty * d) * 10000) < Decimal("1e-35"))
        return dict(
            signed_forecast_bps=side * predicted,
            forecast_gap_bps=side * predicted - mid,
            decision_mid_markout_bps=mid,
            entry_mid_change_cost_bps=change,
            spread_cross_cost_bps=spread,
            commission_cost_bps=commission,
            quoted_gross_bps=gross,
            quoted_net_bps=net,
            fee_exposure_factor=exposure,
        )


def aggregate(rows):
    require(rows and all(set(COMPONENTS) <= set(row) for row in rows))
    active = [r for r in rows if r["action"] not in (None, 0)]
    known = all(r[k] is not None for r in rows for k in COMPONENTS)
    means = {
        k: float(sum((r[k] for r in rows), Decimal(0)) / len(rows)) if known else None
        for k in COMPONENTS
    }
    frontier = dict(status="UNKNOWN_UTILITY", signed_break_even_fee_bps_per_fill=None)
    diagnosis = "UNKNOWN_UTILITY"
    if known:
        gross = sum((r["quoted_gross_bps"] for r in rows), Decimal(0))
        exposure = sum((r["fee_exposure_factor"] for r in rows), Decimal(0))
        if exposure == 0:
            frontier["status"] = "NO_ACTIONS_NO_FEE_FRONTIER"
            diagnosis = "NO_ACTIONS_NO_ECONOMIC_DIAGNOSIS"
        else:
            frontier = dict(
                status="POSITIVE_CONDITIONAL_FEE_BUDGET"
                if gross > 0
                else "NO_NONNEGATIVE_FEE_PRODUCES_POSITIVE_UTILITY",
                signed_break_even_fee_bps_per_fill=float(gross / exposure),
            )
            net = sum((r["quoted_net_bps"] for r in rows), Decimal(0))
            diagnosis = (
                "NONPOSITIVE_GROSS_BEFORE_FEES"
                if gross <= 0
                else "POSITIVE_GROSS_ERASED_BY_FEES"
                if net <= 0
                else "POSITIVE_QUOTED_NET_ONLY"
            )
    forecast_known = active and all(r["forecast_gap_bps"] is not None for r in active)
    return dict(
        opportunities=len(rows),
        active_opportunities=len(active),
        unknown_opportunities=sum(r["quoted_net_bps"] is None for r in rows),
        mean_bps_per_opportunity=means,
        fee_frontier=frontier,
        observed_accounting_diagnosis=diagnosis,
        active_mean_signed_forecast_bps=float(
            sum(r["signed_forecast_bps"] for r in active) / len(active)
        )
        if forecast_known
        else None,
        active_mean_forecast_gap_bps=float(sum(r["forecast_gap_bps"] for r in active) / len(active))
        if forecast_known
        else None,
    )


def methods():
    return {
        **parent.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
        "uv.lock": core.sha(core.ROOT / "uv.lock"),
    }


def calculate(source=parent.PUBLICATION):
    source = Path(source)
    before = methods()
    original = parent.verify(source)
    # Only the exact published parent or a byte-identical relocated raw replay is accepted.
    require(core.sha(source / "checksums.json") == core.sha(parent.PUBLICATION / "checksums.json"))
    rows, sessions = [], []
    for session in original["sessions"]:
        day = session["day"]
        packet = core.strict_json((source / (day + "-packet.json")).read_bytes())
        forecasts = list(
            csv.DictReader(io.StringIO(b64decode(packet["inputs"]["csv_base64"]).decode()))
        )
        quotes = list(csv.DictReader(io.StringIO((source / (day + "-quotes.csv")).read_text())))
        e = session["execution"]
        groups = {p: [] for p in ("baseline", "candidate", "do_nothing")}
        for f, q, outcome in zip(forecasts, quotes, e["opportunities"], strict=True):
            require(f["opportunity_id"] == q["opportunity_id"] == outcome["opportunity_id"])
            for name in groups:
                p = (
                    dict(action=0, status="ABSTAIN", net_bps=0)
                    if name == "do_nothing"
                    else (
                        outcome["policies"][name]
                        if outcome["policies"]
                        else dict(action=None, status="EXCLUDED", net_bps=None)
                    )
                )
                if p["action"] == 0:
                    part = dict.fromkeys(COMPONENTS, Decimal(0)) | dict(
                        signed_forecast_bps=None, forecast_gap_bps=None
                    )
                elif p["net_bps"] is None:
                    part = dict.fromkeys((*COMPONENTS, "signed_forecast_bps", "forecast_gap_bps"))
                else:
                    part = components(
                        p["action"],
                        f[name + "_prediction_bps"],
                        q,
                        original["plan"]["quantity_base"],
                        original["plan"]["fee_bps_per_fill"],
                    )
                    for component, key in (
                        ("quoted_gross_bps", "gross_bps"),
                        ("commission_cost_bps", "fee_bps"),
                        ("quoted_net_bps", "net_bps"),
                    ):
                        require(
                            math.isclose(
                                float(part[component]), p[key], abs_tol=1e-11, rel_tol=1e-12
                            )
                        )
                row = dict(
                    day=day,
                    opportunity_id=f["opportunity_id"],
                    policy=name,
                    status=p["status"],
                    action=p["action"],
                    **part,
                )
                groups[name].append(row)
                rows.append(row)
        summaries = {name: aggregate(group) for name, group in groups.items()}
        for name, summary in summaries.items():
            require(
                design_restore.equivalent(
                    summary["mean_bps_per_opportunity"]["quoted_net_bps"],
                    e["policies"][name]["mean_net_bps"],
                )
            )
        sessions.append(dict(day=day, parent_disposition=e["disposition"], policies=summaries))
    require(before == methods())
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return dict(
        schema_version=1,
        kind="RETAINED_QUOTED_EXECUTION_ATTRIBUTION_V1",
        sessions=sessions,
        source_manifest_sha256=core.sha(source / "checksums.json"),
        methods=methods(),
        decision="DO_NOT_DEPLOY",
        models_fitted=False,
        new_market_observations=0,
        statistical_inference_performed=False,
        account_actions_performed=0,
        actual_fills_validated=False,
        research_advancement_authorized=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        limitations=list(LIMITS),
    ), stream.getvalue()


def chart(result):
    import matplotlib as mpl
    from matplotlib.figure import Figure

    active = [
        (s["day"], name, p)
        for s in result["sessions"]
        for name, p in s["policies"].items()
        if p["active_opportunities"]
    ]
    require(0 < len(active) <= 6)
    defaults = {k: v for k, v in mpl.rcParamsDefault.items() if k != "backend"}
    with mpl.rc_context(defaults):
        mpl.rcParams.update(
            {"svg.hashsalt": "retained-execution-attribution-v1", "svg.fonttype": "none"}
        )
        fig = Figure(figsize=(6 * len(active), 4.8), layout="constrained")
        axes = fig.subplots(1, len(active), squeeze=False)[0]
        all_levels = [0.0]
        for ax, (day, name, p) in zip(axes, active):
            m = p["mean_bps_per_opportunity"]
            factor = p["opportunities"] / p["active_opportunities"]
            require(all(m[k] is not None for k in COMPONENTS))
            values = [
                m["decision_mid_markout_bps"],
                -m["entry_mid_change_cost_bps"],
                -m["spread_cross_cost_bps"],
                -m["commission_cost_bps"],
            ]
            total = 0
            levels = [0.0]
            for i, value in enumerate(values):
                value *= factor
                end = total + value
                levels.append(end)
                ax.bar(
                    i,
                    abs(value),
                    bottom=min(total, end),
                    color="#21875b" if value > 0 else "#bd4848",
                    width=0.65,
                )
                ax.plot([i - 0.3, i + 0.3], [end, end], color="#34445b", linewidth=1)
                ax.annotate(
                    "0.000" if value == 0 else f"{value:+.3f}",
                    (i, max(total, end)),
                    xytext=(0, 5),
                    textcoords="offset points",
                    ha="center",
                    fontsize=9,
                )
                total = end
            net = m["quoted_net_bps"] * factor
            require(math.isclose(total, net, abs_tol=1e-10))
            ax.bar(4, abs(net), bottom=min(0, net), color="#324e77", width=0.65)
            ax.annotate(
                f"{net:+.3f}",
                (4, max(0, net)),
                xytext=(0, 5),
                textcoords="offset points",
                ha="center",
                fontsize=9,
            )
            ax.axhline(0, color="#596678", linewidth=0.8)
            ax.set_xticks(
                range(5),
                [
                    "Mid\nmarkout",
                    "Entry-mid\nchange",
                    "Spread\ncrossing",
                    "Commis-\nsions",
                    "Quoted\nnet",
                ],
            )
            ax.set_title(
                f"{day} · {name}\n{p['active_opportunities']} active opportunity", fontsize=11
            )
            ax.set_ylabel("bps per active opportunity")
            all_levels.extend(levels)
            ax.spines[["top", "right"]].set_visible(False)
        span = max(max(all_levels) - min(all_levels), 1.0)
        for ax in axes:
            ax.set_ylim(min(all_levels) - 0.15 * span, max(all_levels) + 0.22 * span)
        fig.suptitle("Realized quoted accounting — forecast error is separate", fontsize=13)
        fig.supxlabel(
            "All active cases shown. Dec 2–3: no actions. 390 calendar opportunities retained in the ledger.\nInspected snapshots, no actual-fill or statistical claim; DO NOT DEPLOY.",
            fontsize=9,
        )
        output = io.StringIO()
        fig.savefig(output, format="svg", metadata={"Date": None, "Creator": "crypto-exec-lab"})
        return "\n".join(line.rstrip() for line in output.getvalue().splitlines()) + "\n"


def render(r, svg):
    md = "# Retained execution cost attribution\n\n**DO NOT DEPLOY. Descriptive accounting on the same evidence.**\n\n"
    md += "mid markout − entry-mid change − spread crossing − commissions = quoted net\n\nForecast gap is reported separately; it is not a cash deduction.\n\n"
    md += "| Date | Policy | Active / opportunities | Mid | Entry-mid cost | Spread | Fees | Net | Signed fee boundary / fill |\n|---|---|---:|---:|---:|---:|---:|---:|---:|\n"
    html_rows, forecast_rows, diagnoses = [], [], []
    for s in r["sessions"]:
        for name, p in s["policies"].items():
            m = p["mean_bps_per_opportunity"]
            vals = ["WITHHELD" if m[k] is None else f"{m[k]:.6f}" for k in COMPONENTS[:4]]
            vals += ["WITHHELD" if m["quoted_net_bps"] is None else f"{m['quoted_net_bps']:.6f}"]
            fee = p["fee_frontier"]["signed_break_even_fee_bps_per_fill"]
            cells = [
                s["day"],
                name,
                f"{p['active_opportunities']} / {p['opportunities']}",
                *vals,
                ("No actions" if p["active_opportunities"] == 0 else "WITHHELD")
                if fee is None
                else f"{fee:.6f}",
            ]
            md += "| " + " | ".join(cells) + " |\n"
            html_rows.append(
                "<tr>" + "".join("<td>" + escape(c) + "</td>" for c in cells) + "</tr>"
            )
            if p["active_opportunities"]:
                diagnoses.append(
                    f"{s['day']} {name}: {p['observed_accounting_diagnosis']}. Descriptive accounting only."
                )
                forecasts = [
                    p["active_mean_signed_forecast_bps"],
                    p["active_mean_forecast_gap_bps"],
                ]
                forecast_rows.append(
                    [
                        s["day"],
                        name,
                        str(p["active_opportunities"]),
                        *["WITHHELD" if v is None else f"{v:.6f}" for v in forecasts],
                    ]
                )
    md += "\n## Active-only forecast diagnosis\n\nForecast gap is ex-post prediction error, not a cash cost. Means in this table use only active decisions.\n\n| Date | Policy | Active decisions | Signed forecast bps | Forecast minus realized mid markout bps |\n|---|---|---:|---:|---:|\n"
    md += "".join("| " + " | ".join(row) + " |\n" for row in forecast_rows)
    md += "\nFinancial component means use the full calendar, including abstentions; the active forecast diagnosis has its own explicit denominator. A negative fee boundary cannot be met by a nonnegative taker fee; it is not a maker rebate estimate.\n\n![All active policy groups, per-active quoted accounting](waterfall.svg)\n\n"
    md += "## Observed accounting diagnoses\n\n" + "\n\n".join(diagnoses) + "\n\n"
    md += "\n".join("- " + v for v in LIMITS) + "\n"
    inline = svg[svg.index("<svg") :]
    page = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Execution cost attribution</title><style>body{max-width:80em;margin:2em auto;padding:0 1em;font:16px system-ui;line-height:1.5;overflow-wrap:anywhere}table{border-collapse:collapse;min-width:1000px}td,th{padding:.5em;text-align:left;border-bottom:1px solid #ccc}.scroll{overflow-x:auto}svg{width:100%;min-width:800px;height:auto}</style><h1>Retained execution cost attribution</h1><p><strong>DO NOT DEPLOY. Same inspected evidence; no actual-fill or statistical claim.</strong></p><p>Mid markout − entry-mid change − spread crossing − commissions = quoted net. Forecast gap is separate.</p><div class="scroll" tabindex="0" aria-label="All dates and policy controls"><table><thead><tr>'
    page += "".join(
        "<th>" + v + "</th>"
        for v in (
            "Date",
            "Policy",
            "Active / opportunities",
            "Mid",
            "Entry-mid cost",
            "Spread",
            "Fees",
            "Net",
            "Signed fee boundary / fill",
        )
    )
    page += (
        "</tr></thead><tbody>"
        + "".join(html_rows)
        + "</tbody></table></div><p>Table components: bps per full calendar opportunity, including abstentions. Scroll sideways on narrow screens. Negative fee boundaries do not identify maker rebates.</p>"
        + '<h2>Active-only forecast diagnosis</h2><p>Ex-post prediction error is separate from realized cash accounting. All active cases are shown.</p><div class="scroll" tabindex="0"><table><thead><tr>'
        + "".join(
            "<th>" + v + "</th>"
            for v in (
                "Date",
                "Policy",
                "Active decisions",
                "Signed forecast bps",
                "Forecast minus realized mid markout bps",
            )
        )
        + "</tr></thead><tbody>"
        + "".join(
            "<tr>" + "".join("<td>" + escape(v) + "</td>" for v in row) + "</tr>"
            for row in forecast_rows
        )
        + "</tbody></table></div>"
        + '<p>Chart: per-active accounting. Scroll horizontally on narrow screens.</p><div class="scroll" tabindex="0" role="img" aria-label="Quoted accounting waterfall for every active policy group">'
        + inline
        + "</div>"
    )
    page += (
        "<h2>Observed accounting diagnoses</h2>"
        + "".join("<p>" + escape(v) + "</p>" for v in diagnoses)
        + "<h2>Limits</h2><ul>"
        + "".join("<li>" + escape(v) + "</li>" for v in LIMITS)
        + "</ul></html>"
    )
    return md, page


def write(source, out):
    r, trace = calculate(source)
    svg = chart(r)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "result.json", r)
    (out / "opportunities.csv").write_text(trace)
    (out / "waterfall.svg").write_text(svg)
    md, page = render(r, svg)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(out, source=parent.PUBLICATION):
    out = Path(out)
    names = {"result.json", "opportunities.csv", "waterfall.svg", "README.md", "report.html"}
    require(
        out.is_dir()
        and not out.is_symlink()
        and {p.name for p in out.iterdir()} == names | {"checksums.json"}
    )
    for name in names | {"checksums.json"}:
        forecast_execution.read(out / name, 10000000)
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {name: core.sha(out / name) for name in names}
    )
    r, trace = calculate(source)
    require(design_restore.equivalent(core.strict_json((out / "result.json").read_bytes()), r))
    svg = chart(r)
    md, page = render(r, svg)
    require(
        all(
            (out / name).read_text() == value
            for name, value in (
                ("opportunities.csv", trace),
                ("waterfall.svg", svg),
                ("README.md", md),
                ("report.html", page),
            )
        )
    )
    return r


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, default=parent.PUBLICATION)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--compare-published", action="store_true")
    a = cli.parse_args(argv)
    try:
        r = verify(a.out, a.source) if a.verify else write(a.source, a.out)
        if a.compare_published:
            require(r == verify(PUBLICATION))
            require(
                {p.name: p.read_bytes() for p in a.out.iterdir()}
                == {p.name: p.read_bytes() for p in PUBLICATION.iterdir()}
            )
        print("VERIFIED_QUOTED_ATTRIBUTION; no new evidence or deployment permission.")
        return 0
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
        print(
            "BLOCKED_EXECUTION_ATTRIBUTION: matching sources, methods and reconciled outputs required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

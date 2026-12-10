"""Locally committed decisions followed by separate quoted-utility measurements."""

import argparse
import csv
from decimal import Decimal, localcontext
import hashlib
from html import escape
import io
import math
from pathlib import Path
import re
import shutil
import tempfile

from research.bot import (
    core,
    cost_gate_proposal as proposal,
    forecast_execution as execution,
    design_restore,
)

QUESTION = "Does a shared predecision cost hurdle improve quoted decision value?"
POLICIES = ("local_nominal", "cross_nominal", "local_cost_gate", "cross_cost_gate", "do_nothing")
CONTRASTS = (
    ("local_cost_gate", "local_nominal"),
    ("cross_cost_gate", "cross_nominal"),
    ("cross_cost_gate", "local_cost_gate"),
    ("local_cost_gate", "do_nothing"),
    ("cross_cost_gate", "do_nothing"),
)
DECISIONS = (
    "opportunity_id",
    "decision_time_ms",
    "decision_status",
    "missing_reason",
    "feature_cutoff_ns",
    "forecast_available_ns",
    "quote_available_ns",
    "bid",
    "ask",
    "baseline_prediction_bps",
    "candidate_prediction_bps",
)
LABELS = (
    "opportunity_id",
    "decision_time_ms",
    "label_status",
    "missing_reason",
    "entry_quote_available_ns",
    "entry_bid",
    "entry_ask",
    "entry_bid_size",
    "entry_ask_size",
    "exit_quote_available_ns",
    "exit_bid",
    "exit_ask",
    "exit_bid_size",
    "exit_ask_size",
)
REQUEST = {"schema_version", "evidence_kind", "clock", "instrument", "calendar"}
MAX_BYTES = 2000000
NS = 1000000
EXAMPLE = Path(__file__).with_name("examples") / "cost-gate-trial"
PUBLICATION = core.ROOT / "reports/cost_gate_trial_synthetic_20261210"
STYLE = "body{max-width:75em;margin:2em auto;padding:0 1em;font:16px system-ui;line-height:1.5;overflow-wrap:anywhere}.scroll{overflow-x:auto}table{min-width:650px;border-collapse:collapse}td,th{padding:.5em;text-align:left;border-bottom:1px solid #ccc}"
LIMITS = [
    "This is a local policy-study sandbox, not authenticated registration, a qualified forward campaign, execution validation or permission to deploy. The canonical economic question, five policies and all five contrasts are fixed; no winner is selected.",
    "The decision journal accepts no target, arrival, exit or outcome columns. Full-calendar intended actions are recomputed and checked against an explicitly pinned journal identity before measurement labels are read. Later missing labels do not rewrite or drop those decisions.",
    "Hashes bind local bytes and methods, not creation time, source authenticity, model delivery, an unseen evaluation or the claim that the operator had not inspected outcomes. A caller can create a different commitment; preserve the original ID independently and disclose all attempts.",
    "This is an offline batch journal. Prelabel means before the measurement file is admitted by this scorer, not proof that each intent was recorded before its real-world outcome matured. Qualified online acquisition needs an independently witnessed per-event journal and original model/timing provenance.",
    "Nominal and cost-gate policies share forecasts, quantity, fee assumptions, latency, horizon and the declared opportunity calendar. Decision information missing or stale is unknown, not an invented abstention. The do-nothing control remains zero.",
    "Actual quote utility uses a 50 ms arrival and decision-relative five-second exit, normalized by quantity times decision midpoint. Both spread crosses are embedded in fills; each leg pays its own commission. Inadequate depth is unknown utility; no partial-fill unwind or book walk is invented.",
    "All opportunities remain. A contrast mean is withheld if any member pair is unknown; it is never a survivor-only estimate. Missing measurement coverage remains visible even when the policies abstain. Overlapping round trips are not a funded portfolio.",
    "The cost gate retains its optimistic static-decision-book and constant absolute exit-half-spread model, zero uncertainty reserve and all unregistered-proposal limitations. Positive forecast-implied utility is not a calibrated expected edge.",
    "Results are descriptive only. No confidence interval, p-value, power estimate, portfolio return, ranking, automatic promotion or new-policy empirical claim is produced. The included examples are entirely synthetic; user-supplied ledgers do not authenticate freshness or replace target-matched fills.",
    "A genuine next experiment still needs an externally reviewable finite future window, full opportunity rule, authenticated source and timing provenance, operational qualification, calibrated execution and a justified dependence/uncertainty plan before enrollment. Existing frozen studies remain unchanged.",
]


def require(ok):
    if not ok:
        raise ValueError("Policy trial contract or journal did not verify")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def methods():
    return {
        **proposal.methods(),
        **execution.methods(),
        str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__)),
    }


def contract(request):
    require(type(request) is dict and set(request) == REQUEST)
    require(type(request["schema_version"]) is int and request["schema_version"] == 1)
    require(request["evidence_kind"] in ("synthetic", "user_supplied"))
    require(
        request["clock"]
        == (
            "synthetic_time_ms"
            if request["evidence_kind"] == "synthetic"
            else "declared_writer_time_ms"
        )
    )
    require(request["instrument"] == "BTC-USDT-SWAP")
    cal = request["calendar"]
    require(type(cal) is dict and set(cal) == {"start_ms", "end_ms", "grid_ms"})
    require(
        all(type(v) is int and 0 <= v <= 9000000000 for v in cal.values()) and cal["grid_ms"] > 0
    )
    span = cal["end_ms"] - cal["start_ms"]
    require(span > 0 and span % cal["grid_ms"] == 0 and 1 <= span // cal["grid_ms"] <= 1000)
    spec = proposal.specification()
    return dict(
        schema_version=1,
        kind="LOCAL_COST_GATE_TRIAL_CONTRACT_V1",
        question=QUESTION,
        leader_venue="binance",
        execution_venue="okx",
        quantity_unit="BTC",
        quote_currency="USDT",
        request=core.strict_json(core.encoded(request)),
        proposal=spec,
        methods=methods(),
        policies=list(POLICIES),
        contrasts=[list(c) for c in CONTRASTS],
        nominal_threshold_bps="10",
        delay_ms=50,
        horizon_ms=spec["forecast_horizon_ms"],
        quantity_base=spec["quantity_base"],
        fee_bps_per_fill=spec["fee_bps_per_fill"],
        max_quote_age_ms=spec["max_decision_quote_age_ms"],
        bps_denominator="quantity times decision midpoint; equal calendar-opportunity means",
        registration_authenticated=False,
        enrollment_authorized=False,
        deployment_authorized=False,
        unmet_enrollment_requirements=[
            "Externally reviewable finite future UTC window and timestamp provenance",
            "Frozen forecast models, training inputs and pre-evaluation training cutoff",
            "Qualified acquisition host and original source lineage",
            "Target-matched execution calibration and risk controls",
            "Justified dependence, uncertainty and power plan for the complete comparison family",
        ],
        limitations=list(LIMITS),
    )


def parsed(raw, fields, c):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES)
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    require(reader.fieldnames == list(fields))
    rows, ids = [], set()
    cal = c["request"]["calendar"]
    n = (cal["end_ms"] - cal["start_ms"]) // cal["grid_ms"]
    for i, row in enumerate(reader):
        require(i < n and set(row) == set(fields) and all(type(v) is str for v in row.values()))
        require(
            re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", row["opportunity_id"])
            and row["opportunity_id"] not in ids
        )
        require(execution.integer(row["decision_time_ms"]) == cal["start_ms"] + i * cal["grid_ms"])
        ids.add(row["opportunity_id"])
        rows.append(row)
    require(len(rows) == n)
    return rows


def availability(row, status, fields):
    require(row[status] in ("AVAILABLE", "MISSING"))
    if row[status] == "MISSING":
        require(1 <= len(row["missing_reason"]) <= 200 and all(row[k] == "" for k in fields[4:]))
        return False
    require(row["missing_reason"] == "")
    return True


def snapshot(seen, stamp, bid, ask, sizes=None):
    values = dict(bid=bid, ask=ask, **(sizes or {}))
    previous = seen.setdefault(stamp, {})
    require(all(k not in previous or previous[k] == v for k, v in values.items()))
    previous.update(values)


def actions(c, raw):
    require(design_restore.equivalent(c, contract(c["request"])))
    result = []
    seen = {}
    for row in parsed(raw, DECISIONS, c):
        plans = dict.fromkeys(POLICIES)
        plans["do_nothing"] = 0
        reasons = {}
        if availability(row, "decision_status", DECISIONS):
            bid, ask = proposal.rational(row["bid"]), proposal.rational(row["ask"])
            require(0 < bid <= ask)
            cutoff = execution.integer(row["feature_cutoff_ns"])
            delivered = execution.integer(row["forecast_available_ns"])
            require(cutoff <= delivered < int(row["decision_time_ms"]) * NS)
            inp = dict(
                decision_time_ms=execution.integer(row["decision_time_ms"]),
                quote_available_ns=execution.integer(row["quote_available_ns"]),
                feature_cutoff_ms=(cutoff + NS - 1) // NS,
                bid=row["bid"],
                ask=row["ask"],
            )
            snapshot(seen, inp["quote_available_ns"], Decimal(row["bid"]), Decimal(row["ask"]))
            # Validate both forecasts and the full shared input boundary before admitting any action.
            checks = {}
            for name, field in (
                ("local", "baseline_prediction_bps"),
                ("cross", "candidate_prediction_bps"),
            ):
                checks[name] = proposal.decide(
                    dict(inp, prediction_bps=row[field]),
                    c["fee_bps_per_fill"],
                    c["proposal"]["minimum_implied_net_bps"],
                    c["max_quote_age_ms"],
                )
                score = proposal.rational(row[field])
                stale = checks[name]["status"].startswith("UNAVAILABLE_STALE")
                plans[name + "_nominal"] = (
                    None
                    if stale
                    else (
                        1
                        if score >= proposal.rational(c["nominal_threshold_bps"])
                        else -1
                        if score <= -proposal.rational(c["nominal_threshold_bps"])
                        else 0
                    )
                )
                plans[name + "_cost_gate"] = checks[name]["action"]
                reasons[name] = checks[name]["status"]
        else:
            reasons["shared"] = row["missing_reason"]
        result.append(
            dict(
                opportunity_id=row["opportunity_id"],
                decision_time_ms=int(row["decision_time_ms"]),
                actions=plans,
                reasons=reasons,
            )
        )
    return result


def commitment(c, raw, planned):
    hashes = dict(
        contract=digest(core.encoded(c)),
        decisions=digest(raw),
        actions=digest(core.encoded(planned)),
    )
    return dict(
        kind="LOCAL_PRELABEL_DECISION_COMMITMENT_V1",
        journal_id=digest(core.encoded(hashes)),
        source_sha256=hashes,
        creation_time_authenticated=False,
        unseen_data_authenticated=False,
    )


def record(c, raw, out):
    require(design_restore.equivalent(c, contract(c["request"])))
    planned = actions(c, raw)
    receipt = commitment(c, raw, planned)
    out = Path(out)
    execution.forecast_packet.permitted(out, c["request"]["evidence_kind"])
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    core.save(out / "contract.json", c)
    (out / "decisions.csv").write_bytes(raw)
    core.save(out / "actions.json", planned)
    core.save(out / "commitment.json", receipt)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return receipt


def verify_journal(out, expected_id):
    out = Path(out)
    require(type(expected_id) is str and re.fullmatch(r"[0-9a-f]{64}", expected_id))
    require(out.is_dir() and not out.is_symlink())
    names = {"contract.json", "decisions.csv", "actions.json", "commitment.json"}
    require({p.name for p in out.iterdir()} == names | {"checksums.json"})
    for name in names | {"checksums.json"}:
        execution.read(out / name, MAX_BYTES)
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {n: core.sha(out / n) for n in names}
    )
    c = core.strict_json((out / "contract.json").read_bytes())
    raw = (out / "decisions.csv").read_bytes()
    planned = actions(c, raw)
    receipt = commitment(c, raw, planned)
    require(receipt["journal_id"] == expected_id)
    require(
        design_restore.equivalent(core.strict_json((out / "actions.json").read_bytes()), planned)
        and design_restore.equivalent(
            core.strict_json((out / "commitment.json").read_bytes()), receipt
        )
    )
    return c, raw, planned, receipt


def measurements(row, c, seen):
    if not availability(row, "label_status", LABELS):
        return "UNKNOWN_MISSING_LABEL"
    q = {
        k: execution.integer(row[k]) if k.endswith("_ns") else execution.number(row[k])
        for k in LABELS[4:]
    }
    t = int(row["decision_time_ms"])
    stale = False
    for role, offset in (("entry", c["delay_ms"]), ("exit", c["horizon_ms"])):
        age = (t + offset) * NS - q[role + "_quote_available_ns"]
        require(age > 0 and 0 < q[role + "_bid"] <= q[role + "_ask"])
        snapshot(
            seen,
            q[role + "_quote_available_ns"],
            q[role + "_bid"],
            q[role + "_ask"],
            {side + "_size": q[role + "_" + side + "_size"] for side in ("bid", "ask")},
        )
        stale |= age > c["max_quote_age_ms"] * NS
    return "UNKNOWN_STALE_MEASUREMENT" if stale else q


def evaluate(journal, label_path, expected_id):
    # Commitment and intended actions are checked BEFORE opening any measurement labels.
    c, raw, planned, receipt = verify_journal(journal, expected_id)
    label_raw = execution.read(label_path, MAX_BYTES)
    decisions = parsed(raw, DECISIONS, c)
    labels = parsed(label_raw, LABELS, c)
    ledgers = []
    seen = {}
    for row in decisions:
        if row["decision_status"] == "AVAILABLE":
            snapshot(seen, int(row["quote_available_ns"]), Decimal(row["bid"]), Decimal(row["ask"]))
    for d, label, intent in zip(decisions, labels, planned, strict=True):
        require(d["opportunity_id"] == label["opportunity_id"] == intent["opportunity_id"])
        q = measurements(label, c, seen)
        if isinstance(q, dict) and d["decision_status"] == "AVAILABLE":
            q.update(decision_bid=Decimal(d["bid"]), decision_ask=Decimal(d["ask"]))
        utilities = {}
        for name, side in intent["actions"].items():
            if side is None:
                utilities[name] = dict(action=None, status="UNKNOWN_DECISION", net_bps=None)
            else:
                with localcontext() as context:
                    context.prec = 50
                    utilities[name] = execution.utility(side, q, c)
        ledgers.append(
            dict(
                opportunity_id=intent["opportunity_id"],
                decision_time_ms=intent["decision_time_ms"],
                label_status=label["label_status"],
                measurement_state=q if isinstance(q, str) else "QUOTED_MEASUREMENTS_AVAILABLE",
                policies=utilities,
            )
        )
    policies = {}
    for name in POLICIES:
        values = [r["policies"][name] for r in ledgers]
        unknown = sum(v["net_bps"] is None for v in values)
        policies[name] = dict(
            opportunities=len(values),
            active_intents=sum(v["action"] not in (0, None) for v in values),
            unknown_utilities=unknown,
            mean_net_bps=None if unknown else math.fsum(v["net_bps"] for v in values) / len(values),
        )
    contrasts = []
    for candidate, control in CONTRASTS:
        pairs = [
            (r["policies"][candidate]["net_bps"], r["policies"][control]["net_bps"])
            for r in ledgers
        ]
        unknown = sum(a is None or b is None for a, b in pairs)
        contrasts.append(
            dict(
                candidate=candidate,
                control=control,
                opportunities=len(pairs),
                unknown_pairs=unknown,
                mean_difference_bps=None
                if unknown
                else math.fsum(a - b for a, b in pairs) / len(pairs),
            )
        )
    verify_journal(journal, expected_id)
    require(contract(c["request"]) == c)
    return dict(
        kind="LOCAL_COST_GATE_TRIAL_DESCRIPTIVE_RESULT_V1",
        journal_id=receipt["journal_id"],
        evidence_kind=c["request"]["evidence_kind"],
        label_sha256=digest(label_raw),
        status="SYNTHETIC_METHOD_CHECK_ONLY"
        if c["request"]["evidence_kind"] == "synthetic"
        else "DESCRIPTIVE_ONLY_UNAUTHENTICATED_SUPPLIED_EVIDENCE",
        total_opportunities=len(ledgers),
        missing_label_rows=sum(r["label_status"] == "MISSING" for r in ledgers),
        complete_measurement_coverage=all(
            r["measurement_state"] == "QUOTED_MEASUREMENTS_AVAILABLE" for r in ledgers
        ),
        policies=policies,
        contrasts=contrasts,
        opportunities=ledgers,
        methods=methods(),
        statistical_inference_performed=False,
        creation_time_authenticated=False,
        source_origin_authenticated=False,
        unseen_data_authenticated=False,
        actual_fills_validated=False,
        campaign_enrolled=False,
        observations_collected_by_this_command=0,
        account_actions_performed=0,
        research_advancement_authorized=False,
        deployment_authorized=False,
        limitations=list(LIMITS),
    )


def render(r):
    md = "# Locally committed cost-gate policy trial\n\n**" + r["status"] + "**\n\n"
    md += f"Calendar opportunities: {r['total_opportunities']}; missing measurement rows: {r['missing_label_rows']}.\n\n"
    md += "| Policy | Active intents | Unknown utilities | Mean quoted net bps / calendar opportunity |\n|---|---:|---:|---:|\n"
    policy_rows, contrast_rows = [], []
    for name, p in r["policies"].items():
        value = "WITHHELD" if p["mean_net_bps"] is None else f"{p['mean_net_bps']:.6f}"
        md += f"| {name} | {p['active_intents']} | {p['unknown_utilities']} | {value} |\n"
        policy_rows.append([name, str(p["active_intents"]), str(p["unknown_utilities"]), value])
    md += "\n| Candidate | Control | Unknown pairs | Paired mean difference bps |\n|---|---|---:|---:|\n"
    for p in r["contrasts"]:
        v = "WITHHELD" if p["mean_difference_bps"] is None else f"{p['mean_difference_bps']:.6f}"
        md += f"| {p['candidate']} | {p['control']} | {p['unknown_pairs']} | {v} |\n"
        contrast_rows.append([p["candidate"], p["control"], str(p["unknown_pairs"]), v])
    md += (
        "\nNo inference, registration, empirical advancement or deployment is authorized.\n\n"
        + "\n".join("- " + v for v in LIMITS)
        + "\n"
    )

    def table(headers, rows):
        return (
            '<div class="scroll" tabindex="0"><table><thead><tr>'
            + "".join("<th>" + escape(v) + "</th>" for v in headers)
            + "</tr></thead><tbody>"
            + "".join(
                "<tr>" + "".join("<td>" + escape(v) + "</td>" for v in row) + "</tr>"
                for row in rows
            )
            + "</tbody></table></div>"
        )

    main = (
        "<main><h1>Locally committed cost-gate policy trial</h1><p><strong>"
        + escape(r["status"])
        + "</strong></p>"
    )
    main += f"<p>Calendar opportunities: {r['total_opportunities']}; missing measurement rows: {r['missing_label_rows']}.</p>"
    main += "<p>All means use the full calendar. No inference, authenticated registration, empirical advancement or deployment is authorized.</p>"
    main += table(
        ["Policy", "Active intents", "Unknown utilities", "Mean quoted net bps / opportunity"],
        policy_rows,
    )
    main += table(
        ["Candidate", "Control", "Unknown pairs", "Paired mean difference bps"], contrast_rows
    )
    main += (
        "<p>Scroll sideways on narrow screens. WITHHELD retains unknown pairs rather than dropping them.</p><ul>"
        + "".join("<li>" + escape(v) + "</li>" for v in LIMITS)
        + "</ul></main>"
    )
    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Local cost-gate policy trial</title><style>'
        + STYLE
        + "</style>"
        + main
        + "</html>"
    )
    return md, page


def score(journal, label_path, expected_id, out):
    result = evaluate(journal, label_path, expected_id)
    label_raw = execution.read(label_path, MAX_BYTES)
    require(digest(label_raw) == result["label_sha256"])
    c = core.strict_json((Path(journal) / "contract.json").read_bytes())
    out = Path(out)
    execution.forecast_packet.permitted(out, c["request"]["evidence_kind"])
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    # Include a complete journal copy without source-machine paths.
    for path in Path(journal).iterdir():
        (out / ("journal-" + path.name)).write_bytes(path.read_bytes())
    (out / "labels.csv").write_bytes(label_raw)
    core.save(out / "result.json", result)
    md, page = render(result)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    require(design_restore.equivalent(verify_result(out, expected_id), result))
    return result


def verify_result(out, expected_id):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    journal_names = {
        "contract.json",
        "decisions.csv",
        "actions.json",
        "commitment.json",
        "checksums.json",
    }
    names = {"journal-" + name for name in journal_names} | {
        "labels.csv",
        "result.json",
        "README.md",
        "report.html",
    }
    require({p.name for p in out.iterdir()} == names | {"checksums.json"})
    with tempfile.TemporaryDirectory() as directory:
        journal = Path(directory)
        for name in journal_names:
            (journal / name).write_bytes(execution.read(out / ("journal-" + name), MAX_BYTES))
        verify_journal(journal, expected_id)
        for name in names | {"checksums.json"}:
            execution.read(out / name, 8000000)
        require(
            core.strict_json((out / "checksums.json").read_bytes())
            == {n: core.sha(out / n) for n in names}
        )
        r = evaluate(journal, out / "labels.csv", expected_id)
    require(design_restore.equivalent(core.strict_json((out / "result.json").read_bytes()), r))
    md, page = render(r)
    require((out / "README.md").read_text() == md and (out / "report.html").read_text() == page)
    return r


def demonstration(out):
    """Fixed invented example, including a missing-label replay of the SAME journal."""
    out = Path(out)
    require(not out.exists())
    request = core.strict_json((EXAMPLE / "request.json").read_bytes())
    require(request["evidence_kind"] == "synthetic")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        receipt = record(
            contract(request), (EXAMPLE / "decisions.csv").read_bytes(), root / "journal"
        )
        id = receipt["journal_id"]
        reports = {
            name: score(root / "journal", EXAMPLE / ("labels-" + name + ".csv"), id, root / name)
            for name in ("complete", "missing")
        }
        require(reports["complete"]["journal_id"] == reports["missing"]["journal_id"])
        summary = dict(
            kind="SYNTHETIC_COMMIT_THEN_MEASURE_DEMONSTRATION_V1",
            journal_id=id,
            policies=list(POLICIES),
            contrasts=[list(c) for c in CONTRASTS],
            cases={
                name: {
                    k: r[k]
                    for k in (
                        "status",
                        "total_opportunities",
                        "missing_label_rows",
                        "policies",
                        "contrasts",
                    )
                }
                for name, r in reports.items()
            },
            example_sha256={p.name: core.sha(p) for p in sorted(EXAMPLE.iterdir()) if p.is_file()},
            real_market_evidence=False,
            registration_authenticated=False,
            campaign_enrolled=False,
            deployment_authorized=False,
            methods=methods(),
            limitations=list(LIMITS),
        )
        core.save(root / "demonstration.json", summary)
        text = "# Synthetic commit-then-measure policy trial\n\n**Invented method demonstration only. No market finding, authenticated registration or deployment permission.**\n\n"
        text += f"The same decision journal `{id}` is used for both measurement cases. All five policies and five contrasts remain.\n\n"
        text += "- [Complete synthetic measurements](complete/README.md)\n- [One measurement missing, same intended actions](missing/README.md)\n\n"
        text += "The first journal is recorded without label columns. Scores verify its explicitly pinned identity before reading labels. Missing active measurements withhold full-calendar comparison means. Hashes do not authenticate the time of recording or prove outcomes were unseen.\n"
        (root / "README.md").write_text(text)
        page = (
            '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Synthetic policy trial journal</title><style>'
            + STYLE
            + "</style><h1>Synthetic commit-then-measure policy trial</h1><p><strong>Invented method demonstration only. No empirical advancement, authenticated registration or deployment.</strong></p>"
        )
        for name, result in reports.items():
            fragment = render(result)[1].split("<main>", 1)[1].split("</main>", 1)[0]
            page += (
                "<section><h2>" + escape(name) + " measurement case</h2>" + fragment + "</section>"
            )
        (root / "report.html").write_text(page + "</html>")

        core.save(
            root / "checksums.json",
            {str(p.relative_to(root)): core.sha(p) for p in root.rglob("*") if p.is_file()},
        )
        shutil.copytree(root, out)
    return summary


def verify_demonstration(out):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink())
    files = list(out.rglob("*"))
    require(len(files) <= 40 and all(not p.is_symlink() for p in files))
    for p in files:
        if p.is_file():
            execution.read(p, 8000000)
    with tempfile.TemporaryDirectory() as directory:
        fresh = Path(directory) / "fresh"
        result = demonstration(fresh)
        require(
            {str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*") if p.is_file()}
            == {str(p.relative_to(fresh)): p.read_bytes() for p in fresh.rglob("*") if p.is_file()}
        )
    return result


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="mode", required=True)
    p = commands.add_parser("prepare")
    p.add_argument("--request", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("record")
    p.add_argument("--contract", type=Path, required=True)
    p.add_argument("--decisions", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("demonstration")
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("verify-demonstration")
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("verify")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--expected-journal-id", required=True)
    p = commands.add_parser("score")
    p.add_argument("--journal", type=Path, required=True)
    p.add_argument("--labels", type=Path, required=True)
    p.add_argument("--expected-journal-id", required=True)
    p.add_argument("--out", type=Path, required=True)
    a = cli.parse_args(argv)
    try:
        if a.mode == "prepare":
            c = contract(core.strict_json(execution.read(a.request, 65536)))
            execution.forecast_packet.permitted(a.out, c["request"]["evidence_kind"])
            a.out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            core.save(a.out, c)
            a.out.chmod(0o600)
            print(
                "LOCAL_CONTRACT_PREPARED; review before decisions; no authenticated registration."
            )
        elif a.mode == "record":
            r = record(
                core.strict_json(execution.read(a.contract, 65536)),
                execution.read(a.decisions, MAX_BYTES),
                a.out,
            )
            print(r["journal_id"])
        elif a.mode == "score":
            r = score(a.journal, a.labels, a.expected_journal_id, a.out)
            print(r["status"] + "; descriptive quoted utilities only; no promotion authorized.")
        elif a.mode == "verify":
            r = verify_result(a.out, a.expected_journal_id)
            print(r["status"] + "; verified same-evidence local replay.")
        elif a.mode == "demonstration":
            demonstration(a.out)
            print("SYNTHETIC_METHOD_DEMONSTRATION; no market finding or enrollment.")
        else:
            verify_demonstration(a.out)
            print("VERIFIED_SYNTHETIC_METHOD_DEMONSTRATION; same invented evidence.")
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
            "BLOCKED_COST_GATE_TRIAL: full calendars, valid causal inputs and the original pinned commitment are required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

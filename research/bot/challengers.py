"""Finite forecast challenger sets with shared-opportunity and multiplicity gates."""

import argparse
from html import escape
from pathlib import Path
import re

from research.bot import core, decisions, market

PRODUCT = "forecast_challenger_set_v1"
MAX_CANDIDATES = 10


def prepare(bundle, root):
    """Copy declared inputs and freeze every candidate before inspecting outcomes."""
    if not isinstance(bundle, dict) or set(bundle) != {
        "schema_version",
        "question",
        "parameters",
        "inference",
        "candidates",
        "scope",
    }:
        raise core.StudyError("NEEDS_SPECIFICATION", "Use the versioned challenger bundle schema.")
    candidates = bundle["candidates"]
    if (
        type(bundle["schema_version"]) is not int
        or bundle["schema_version"] != 1
        or not isinstance(candidates, list)
        or not 1 <= len(candidates) <= MAX_CANDIDATES
        or not isinstance(bundle["scope"], str)
        or len(bundle["scope"]) > 2000
    ):
        raise core.StudyError(
            "NEEDS_SPECIFICATION", "Declare 1–10 forecast candidates and a bounded evidence scope."
        )
    core.identify(bundle["question"], core.FAMILIES[0])
    core.parameters(core.FAMILIES[0], bundle["parameters"])
    ids = []
    for c in candidates:
        if (
            not isinstance(c, dict)
            or set(c) != {"id", "csv", "metadata"}
            or not isinstance(c["id"], str)
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,39}", c["id"])
            or c["id"] in ids
            or not isinstance(c["csv"], str)
            or not isinstance(c["metadata"], dict)
        ):
            raise core.StudyError(
                "NEEDS_SPECIFICATION",
                "Candidate IDs must be unique safe names with CSV text and metadata.",
            )
        ids.append(c["id"])
    if len(core.encoded(bundle)) > core.MAX_BYTES:
        raise core.StudyError(
            "STORAGE_LIMIT", "Challenger bundle exceeds the shared upload budget."
        )
    root = Path(root)
    contracts = []
    for c in candidates:
        folder = root / "inputs" / c["id"]
        folder.mkdir(parents=True, exist_ok=False)
        data, meta = folder / "predictions.csv", folder / "metadata.json"
        data.write_text(c["csv"])
        core.save(meta, c["metadata"])
        p = decisions.prepare(
            bundle["question"],
            core.FAMILIES[0],
            "csv",
            bundle["parameters"],
            data,
            meta,
            bundle["inference"],
        )
        p["policy"] = decisions.policy(bundle["inference"], 2 * len(candidates))
        contracts.append(dict(id=c["id"], protocol=p))
    protocol = dict(
        schema_version=1,
        product=PRODUCT,
        question=bundle["question"],
        family=core.FAMILIES[0],
        candidates=contracts,
        comparison_family_size=2 * len(candidates),
        scope=bundle["scope"],
        implementation_sha256=core.sha(Path(__file__)),
        data_state="ATTACHED",
        deployment_authorized=False,
        formal_conclusion_authorized=False,
        selection_rule="Retain every declared candidate; no ranking, winner selection, tuning or automatic promotion. Both controls and adjusted intervals must clear before further independent research.",
    )
    validate(protocol)
    core.save(root / "protocol.json", protocol)
    core.save(
        root / "prepared.json",
        dict(
            protocol_sha256=core.sha(root / "protocol.json"),
            declared_candidate_ids=ids,
            comparison_family_size=2 * len(candidates),
        ),
    )
    return protocol


def validate(p):
    if (
        not isinstance(p, dict)
        or p.get("product") != PRODUCT
        or type(p.get("schema_version")) is not int
        or p["schema_version"] != 1
    ):
        raise core.StudyError("BLOCKED_INTEGRITY", "Unknown challenger protocol.")
    candidates = p["candidates"]
    if not isinstance(candidates, list):
        raise core.StudyError("BLOCKED_INTEGRITY", "Candidate list required.")
    if (
        not 1 <= len(candidates) <= MAX_CANDIDATES
        or p["comparison_family_size"] != 2 * len(candidates)
        or p["implementation_sha256"] != core.sha(Path(__file__))
        or p["deployment_authorized"] is not False
        or p["formal_conclusion_authorized"] is not False
    ):
        raise core.StudyError(
            "BLOCKED_INTEGRITY",
            "Frozen candidate set, comparison family or implementation changed.",
        )
    ids = set()
    reference = None
    for c in candidates:
        if (
            not isinstance(c, dict)
            or not isinstance(c.get("protocol"), dict)
            or not isinstance(c["protocol"].get("evaluation"), dict)
        ):
            raise core.StudyError("BLOCKED_INTEGRITY", "Candidate contract object required.")
        if (
            not isinstance(c["id"], str)
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,39}", c["id"])
            or c["id"] in ids
        ):
            raise core.StudyError(
                "BLOCKED_INTEGRITY", "Candidate identity changed or is duplicated."
            )
        ids.add(c["id"])
        contract = c["protocol"]
        decisions.validate(contract)
        inner = contract["evaluation"]
        if (
            contract["product"] != decisions.PRODUCT
            or inner["source"] != "csv"
            or inner["data_state"] != "ATTACHED"
            or inner["question"] != p["question"]
            or contract["policy"]["family_size"] != p["comparison_family_size"]
        ):
            raise core.StudyError(
                "BLOCKED_INTEGRITY", "Candidate does not belong to this comparison family."
            )
        meta = inner["metadata"]
        shared = dict(
            parameters=inner["parameters"],
            inference=inner["inference"],
            **{
                k: meta[k]
                for k in (
                    "calendar",
                    "instrument",
                    "clock",
                    "horizon_ms",
                    "model_training_end_ms",
                    "data_end_ms",
                    "evidence_kind",
                )
            },
        )
        if reference is not None and shared != reference:
            raise core.StudyError(
                "BLOCKED_UNPAIRED_EXPERIMENT",
                "Candidates need identical instrument, calendar, training cutoff, metric, horizon, evidence kind and inference settings.",
            )
        reference = shared


def alignment(p):
    """Check the complete candidate calendars before computing any candidate's score."""
    reference = None
    fingerprints = {}
    for c in p["candidates"]:
        rows = core.ledger(c["protocol"]["evaluation"])
        shared = []
        predictions = []
        for r in rows:
            eligible = r["eligible"] == "1"
            shared.append(
                (
                    r["opportunity_id"],
                    r["decision_time_ms"],
                    r["eligible"],
                    core.decimal(r["target_bps"]) if eligible else None,
                    core.decimal(r["baseline_prediction_bps"]) if eligible else None,
                )
            )
            predictions.append(core.decimal(r["candidate_prediction_bps"]) if eligible else None)
        if reference is not None and shared != reference:
            raise core.StudyError(
                "BLOCKED_UNPAIRED_EXPERIMENT",
                "Opportunity identities, times, eligibility, targets or baseline predictions differ; no common subset is selected.",
            )
        reference = shared
        fingerprints[c["id"]] = predictions
    # Equivalent predictions remain in the declared comparison family, never extra observations.
    groups = []
    seen = set()
    for name, values in fingerprints.items():
        if name not in seen:
            same = [other for other, vector in fingerprints.items() if vector == values]
            seen.update(same)
            if len(same) > 1:
                groups.append(same)
    return dict(
        total_opportunities=len(reference),
        shared_eligible_opportunities=sum(r[2] == "1" for r in reference),
        equivalent_prediction_groups=groups,
    )


def run(path, out):
    path, out = Path(path), Path(out)
    if path.is_symlink() or path.stat().st_size > core.MAX_BYTES:
        raise core.StudyError("BLOCKED_INTEGRITY", "A bounded regular contract is required.")
    p = core.strict_json(path.read_bytes())
    if not isinstance(p, dict):
        raise core.StudyError("BLOCKED_INTEGRITY", "A contract object is required.")
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "protocol.json", p)
    core.save(out / "started.json", dict(protocol_sha256=core.sha(out / "protocol.json")))
    result = dict(
        question=p.get("question", ""),
        conclusion="BLOCKED_INTEGRITY",
        candidates=[],
        deployment_authorized=False,
        formal_conclusion_authorized=False,
        models_fitted=False,
        new_observations=0,
        limitations=[
            "Supplied ledgers do not independently prove causal model construction or unseen data.",
            "Joint intervals are conditional on the block-bootstrap approximation and unverified dependence assumptions.",
            "Repeated unplanned studies and model selection outside this frozen family are not corrected.",
            "Forecast loss is not execution profit; no winner, model update or deployment is authorized.",
        ],
    )
    try:
        validate(p)
        receipt = core.strict_json((path.parent / "prepared.json").read_bytes())
        if receipt != dict(
            protocol_sha256=core.sha(path),
            declared_candidate_ids=[c["id"] for c in p["candidates"]],
            comparison_family_size=p["comparison_family_size"],
        ):
            raise core.StudyError(
                "BLOCKED_INTEGRITY", "Prepared candidate set changed before execution."
            )
        result.update(alignment(p))
        for c in p["candidates"]:
            cp = out / (c["id"] + "-protocol.json")
            core.save(cp, c["protocol"])
            raw = decisions.run(cp, out / c["id"])
            result["candidates"].append(
                dict(
                    id=c["id"],
                    conclusion=raw["conclusion"],
                    metrics=raw.get("metrics"),
                    primary_metric=raw.get("primary_metric"),
                    benchmark_decision=raw.get("benchmark_decision"),
                    eligible_opportunities=raw.get("eligible_opportunities"),
                    total_opportunities=raw.get("total_opportunities"),
                    report=c["id"] + "/report.html",
                )
            )
        validate(p)
        statuses = [c["conclusion"] for c in result["candidates"]]
        if any(s.startswith(("BLOCKED", "NEEDS", "UNSUPPORTED")) for s in statuses):
            result["conclusion"] = "BLOCKED_EXPERIMENT"
        elif any(s == "FURTHER_RESEARCH_ONLY" for s in statuses):
            result["conclusion"] = "CANDIDATES_FOR_FURTHER_RESEARCH"
        elif all(s == "OBSERVED_BENCHMARK_FAILURE" for s in statuses):
            result["conclusion"] = "NO_CANDIDATE_CLEARS_CONTROLS"
        else:
            result["conclusion"] = "INCONCLUSIVE_EVIDENCE"
        result["research_candidates"] = (
            [c["id"] for c in result["candidates"] if c["conclusion"] == "FURTHER_RESEARCH_ONLY"]
            if not result["conclusion"].startswith("BLOCKED")
            else []
        )
    except (core.StudyError, OSError, ValueError, TypeError, KeyError) as error:
        result.update(
            conclusion=error.code if isinstance(error, core.StudyError) else "BLOCKED_INTEGRITY",
            research_candidates=[],
            message=str(error)
            if isinstance(error, core.StudyError)
            else "Original contracts, source data or report integrity did not verify.",
        )
    result.update(
        comparison_family_size=p.get("comparison_family_size"),
        declared_candidate_ids=[c["id"] for c in p.get("candidates", [])],
        scope=p.get("scope", ""),
        protocol_sha256=core.sha(out / "protocol.json"),
        answer="Every declared candidate is retained. Further-research eligibility requires both local and zero controls and all adjusted interval hurdles. Missing coverage or an integrity failure blocks a complete positive comparison. Benchmark failures remain visible. No best model is selected; independent validation remains required.",
    )
    if result["conclusion"].startswith("BLOCKED"):
        result["answer"] = (
            "The declared candidate set could not be compared. "
            + result.get(
                "message", "At least one candidate failed an integrity or data-quality gate."
            )
            + " No candidate is advanced; original inputs and outputs are retained."
        )
    core.save(out / "result.json", result)
    body = (
        "# Frozen forecast challenger comparison\n\n**"
        + result["conclusion"]
        + "**\n\n"
        + result["answer"]
        + "\n\n"
        + result["scope"]
        + "\n\n| Candidate | Verdict |\n|---|---|\n"
    )
    body += (
        "\n".join("| " + c["id"] + " | " + c["conclusion"] + " |" for c in result["candidates"])
        + "\n\n"
    )
    body += "\n".join("- " + v for v in result["limitations"]) + "\n"
    body += (
        "\nFull candidate metrics and control gates:\n\n```json\n"
        + core.encoded(result).decode()
        + "```\n"
    )
    (out / "report.md").write_text(body)
    (out / "report.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Frozen challenger comparison</title><main style="font:17px/1.6 system-ui;max-width:1000px;margin:40px auto;padding:20px"><pre style="white-space:pre-wrap">'
        + escape(body)
        + "</pre></main>"
    )
    core.save(
        out / "checksums.json",
        {str(f.relative_to(out)): core.sha(f) for f in sorted(out.rglob("*")) if f.is_file()},
    )
    return result


def verify(out):
    out = Path(out)
    p = core.strict_json((out / "protocol.json").read_bytes())
    validate(p)
    hashes = core.strict_json((out / "checksums.json").read_bytes())
    actual = {
        str(f.relative_to(out))
        for f in out.rglob("*")
        if f.is_file() and f != out / "checksums.json"
    }
    if (
        set(hashes) != actual
        or not {"result.json", "protocol.json", "started.json", "report.md", "report.html"}
        <= actual
    ):
        raise core.StudyError("BLOCKED_INTEGRITY", "Challenger report inventory differs.")
    for name, expected in hashes.items():
        relative = Path(name)
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or (out / relative).is_symlink()
            or core.sha(out / relative) != expected
        ):
            raise core.StudyError("BLOCKED_INTEGRITY", "Challenger report bytes changed.")
    result = core.strict_json((out / "result.json").read_bytes())
    if (
        result["protocol_sha256"] != core.sha(out / "protocol.json")
        or core.strict_json((out / "started.json").read_bytes())["protocol_sha256"]
        != result["protocol_sha256"]
        or result["declared_candidate_ids"] != [c["id"] for c in p["candidates"]]
        or result["deployment_authorized"] is not False
        or result["formal_conclusion_authorized"] is not False
        or result["comparison_family_size"] != p["comparison_family_size"]
    ):
        raise core.StudyError("BLOCKED_INTEGRITY", "Challenger result binding differs.")
    return result


def native_example(out):
    """All four original variants and all evaluation rows; no fitting or trimming."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    config = dict(
        schema_version=1,
        mode="retained_native",
        samples_dir=str(Path(__file__).parent / "examples/retained-native"),
    )
    core.save(out / "native-protocol.json", market.prepare(config))
    original = market.run(out / "native-protocol.json", out / "native")
    if not original.get("all_original_lags_retained"):
        raise core.StudyError("BLOCKED_INTEGRITY", "Original fixed variants did not reproduce.")
    candidates = []
    for case in original["cases"]:
        folder = out / "native" / f"lag-{case['lag_ms']}"
        candidates.append(
            dict(
                id=f"lag-{case['lag_ms']}",
                csv=(folder / "predictions.csv").read_text(),
                metadata=core.strict_json((folder / "metadata.json").read_bytes()),
            )
        )
    bundle = dict(
        schema_version=1,
        question="Does adding Binance information improve the local OKX forecast?",
        parameters=dict(metric="mae", horizon_ms=5000),
        inference=None,
        candidates=candidates,
        scope="Already-inspected 2023-09-01 checkpoint and original frozen models, all four lags and every evaluation row retained. No new observations, fitting, holdout or interval inference; no winner selection. Native-clock alignment is assumed, receive-time causality unverified. The original descriptive scope remains unchanged.",
    )
    core.save(out / "bundle.json", bundle)
    folder = out / "study"
    folder.mkdir()
    prepare(bundle, folder)
    return run(folder / "protocol.json", folder / "run")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("prepare", "study"):
        p = sub.add_parser(name)
        p.add_argument("--bundle", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("run")
    p.add_argument("--protocol", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("verify")
    p.add_argument("--path", type=Path, required=True)
    p = sub.add_parser("native-example")
    p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "native-example":
            result = native_example(args.out)
        elif args.action == "verify":
            result = verify(args.path)
        elif args.action == "run":
            result = run(args.protocol, args.out)
        else:
            if args.bundle.stat().st_size > core.MAX_BYTES:
                raise ValueError("Bounded input required")
            bundle = core.strict_json(args.bundle.read_bytes())
            args.out.mkdir(parents=True, exist_ok=False)
            prepare(bundle, args.out)
            result = (
                dict(conclusion="PREPARED")
                if args.action == "prepare"
                else run(args.out / "protocol.json", args.out / "run")
            )
        print(result["conclusion"])
        raise SystemExit(2 if result["conclusion"].startswith("BLOCKED") else 0)
    except (core.StudyError, OSError, ValueError, KeyError, TypeError):
        print(
            "BLOCKED_EXPERIMENT: Preserve the original bundle, frozen contracts and retained results."
        )
        raise SystemExit(2)

"""One bounded hypothesis-to-report workflow for conditional maker information value."""

import argparse
from decimal import Decimal, InvalidOperation
from html import escape
from pathlib import Path

from research.bot import (
    core,
    maker_attribution as attribution,
    maker_economics as bridge,
    maker_research_decision as decision,
)

EXAMPLE = Path(__file__).with_name("examples") / "maker-hypothesis.json"
TEMPLATE = "maker_fallback_increment_v1"
QUESTION = "Does the draft cross-venue keep/cancel policy improve mean marked utility over both local-only and always-keep controls across every supplied joint scenario?"
require = bridge.require
FILES = {"request.json", "bundle.json", "started.json", "result.json", "report.md", "report.html"}
CHILDREN = {"economics", "decision", "attribution"}


def read(path, limit):
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit)
    return path.read_bytes()


def contract(request_bytes, bundle_bytes):
    require(len(request_bytes) <= 16384 and len(bundle_bytes) <= bridge.economic.LIMIT)
    request, bundle = core.strict_json(request_bytes), core.strict_json(bundle_bytes)
    require(
        isinstance(request, dict)
        and set(request)
        == {
            "schema_version",
            "template_id",
            "hypothesis",
            "minimum_incremental_bps",
            "evidence_sha256",
        }
    )
    require(type(request["schema_version"]) is int and request["schema_version"] == 1)
    require(request["template_id"] == TEMPLATE)
    text = request["hypothesis"]
    require(
        isinstance(text, str)
        and 1 <= len(text.strip()) <= 2000
        and all(ord(c) >= 32 or c in "\n\t" for c in text)
    )
    require(isinstance(request["minimum_incremental_bps"], str))
    try:
        hurdle = Decimal(request["minimum_incremental_bps"])
        source_hurdle = Decimal(str(bundle["economics"]["minimum_incremental_bps"]))
    except (InvalidOperation, TypeError, KeyError):
        raise ValueError("Expected an explicit matching economic hurdle") from None
    require(hurdle.is_finite() and hurdle >= 0 and hurdle == source_hurdle)
    import hashlib

    require(request["evidence_sha256"] == hashlib.sha256(bundle_bytes).hexdigest())
    require(bundle["economics"]["evidence_kind"] in ("synthetic", "user_supplied_counterfactual"))
    return request, bundle


def methods():
    return dict(
        attribution.methods(),
        **{str(Path(__file__).relative_to(core.ROOT)): core.sha(Path(__file__))},
    )


def summarize(request, screen, contributions):
    return dict(
        status="COMPLETED_EXPLORATORY_CASE",
        template_id=TEMPLATE,
        tested_question=QUESTION,
        user_hypothesis_context=request["hypothesis"],
        context_interpreted_as_code=False,
        protocol_status="EXPLORATORY_NOT_REGISTERED",
        evidence_sha256=request["evidence_sha256"],
        evidence_class=screen["evidence_class"],
        disposition=screen["research_disposition"],
        incremental_hurdle_bps=screen["incremental_hurdle_bps"],
        incremental_screen=screen["incremental_screen"],
        absolute_marked_utility_screen=screen["absolute_marked_utility_screen"],
        opportunities=contributions["total_opportunities"],
        scenarios=[
            dict(
                id=w["id"],
                incremental_bps=w["reconciled_incremental_bps"],
                mode_contributions=w["groups"],
            )
            for w in contributions["scenarios"]
        ],
        reason_codes=screen["reason_codes"],
        next_evidence=screen["next_evidence"],
        formal_conclusion_authorized=False,
        statistical_inference_performed=False,
        deployment_authorized=False,
        orders_submitted=0,
        new_observations_acquired=0,
        scope="A complete software workflow for one declared template, not a general interpreter of arbitrary economic hypotheses. User text supplies context only; the displayed fixed question and input-bound hurdle define the actual comparison. Synthetic or unverified counterfactual inputs cannot establish empirical information value. Reusing this bundle adds no independent observations. All source scenarios and both controls are retained; missing outcomes remain unknown. Negative absolute utility does not by itself falsify incremental information value.",
    )


def render(result):
    text = f"# Maker hypothesis case\n\n**{result['disposition']}**\n\n"
    text += f"## Tested question\n\n{result['tested_question']}\n\n"
    text += f"Required incremental margin: {result['incremental_hurdle_bps']} bps/opportunity against each control.\n\n"
    text += (
        "## User-supplied context (not interpreted)\n\n"
        + result["user_hypothesis_context"]
        + "\n\n"
    )
    text += f"## Finding\n\nEvidence: **{result['evidence_class']}**. Incremental value: **{result['incremental_screen']}**. Absolute utility: **{result['absolute_marked_utility_screen']}**. Opportunities: {result['opportunities']}.\n\n"
    text += (
        result["scope"]
        + "\n\n## Reasons\n\n"
        + "".join("- " + r + "\n" for r in result["reason_codes"])
    )
    text += "\n## Next evidence needed\n\n" + "".join(
        "- " + r + "\n" for r in result["next_evidence"]
    )
    text += "\n## Audit trail\n\n[Policy and economics](economics/report.html) · [Decision rules](decision/report.html) · [Per-opportunity contributions](attribution/report.html)\n\n"
    html = (
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Maker hypothesis case</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + '</pre><p><a href="economics/report.html">Policy and economics</a> · <a href="decision/report.html">Decision rules</a> · <a href="attribution/report.html">Per-opportunity contributions</a></p>'
    )
    return text, html


def inventory(folder):
    require(
        all(
            (folder / name / "checksums.json").is_file()
            and not (folder / name / "checksums.json").is_symlink()
            and (folder / name / "checksums.json").stat().st_size <= bridge.economic.LIMIT
            for name in CHILDREN
        )
    )
    return {name: core.sha(folder / name) for name in FILES} | {
        name + "/checksums.json": core.sha(folder / name / "checksums.json") for name in CHILDREN
    }


def run_bytes(request_bytes, bundle_bytes, out):
    request, bundle = contract(request_bytes, bundle_bytes)
    out = Path(out)
    if bundle["economics"]["evidence_kind"] != "synthetic":
        require(not out.resolve().is_relative_to(core.ROOT))
    bindings = methods()
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    (out / "request.json").write_bytes(request_bytes)
    (out / "bundle.json").write_bytes(bundle_bytes)
    core.save(
        out / "started.json",
        dict(
            methods=bindings,
            request_sha256=core.sha(out / "request.json"),
            bundle_sha256=core.sha(out / "bundle.json"),
            status="EXPLORATORY_NOT_REGISTERED",
        ),
    )
    bridge.run(out / "bundle.json", out / "economics")
    screen = decision.run(out / "decision", out / "economics", out / "bundle.json")
    contributions = attribution.run(out / "attribution", out / "economics", out / "bundle.json")
    result = summarize(request, screen, contributions)
    require(
        methods() == bindings
        and read(out / "request.json", 16384) == request_bytes
        and read(out / "bundle.json", bridge.economic.LIMIT) == bundle_bytes
    )
    core.save(out / "result.json", result)
    md, html = render(result)
    (out / "report.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", inventory(out))
    return result


def run(request, bundle, out):
    return run_bytes(read(request, 16384), read(bundle, bridge.economic.LIMIT), out)


def verify(folder):
    folder = Path(folder)
    require(
        folder.is_dir()
        and not folder.is_symlink()
        and {p.name for p in folder.iterdir()} == FILES | CHILDREN | {"checksums.json"}
    )
    require(all((folder / n).is_dir() and not (folder / n).is_symlink() for n in CHILDREN))
    require(
        all(
            (folder / n).is_file()
            and not (folder / n).is_symlink()
            and (folder / n).stat().st_size <= 4 * bridge.economic.LIMIT
            for n in FILES | {"checksums.json"}
        )
    )
    receipt = core.strict_json((folder / "checksums.json").read_bytes())
    require(receipt == inventory(folder))
    request, bundle = contract(
        read(folder / "request.json", 16384), read(folder / "bundle.json", bridge.economic.LIMIT)
    )
    bindings = methods()
    require(
        core.strict_json((folder / "started.json").read_bytes())
        == dict(
            methods=bindings,
            request_sha256=core.sha(folder / "request.json"),
            bundle_sha256=core.sha(folder / "bundle.json"),
            status="EXPLORATORY_NOT_REGISTERED",
        )
    )
    # Each child verifier recomputes its method and source chain, not merely hashes.
    bridge.verify(folder / "economics", folder / "bundle.json")
    screen = decision.verify(folder / "decision", folder / "economics", folder / "bundle.json")
    contributions = attribution.verify(
        folder / "attribution", folder / "economics", folder / "bundle.json"
    )
    result = summarize(request, screen, contributions)
    require(result == core.strict_json((folder / "result.json").read_bytes()))
    md, html = render(result)
    require(
        md == (folder / "report.md").read_text() and html == (folder / "report.html").read_text()
    )
    require(receipt == inventory(folder) and bindings == methods())
    return result


def demo(hypothesis, out):
    request = core.strict_json(read(EXAMPLE, 16384))
    request["hypothesis"] = hypothesis
    return run_bytes(core.encoded(request), read(bridge.EXAMPLE, bridge.economic.LIMIT), out)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--request", type=Path)
    cli.add_argument("--bundle", type=Path)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--verify", type=Path)
    args = cli.parse_args()
    try:
        if args.verify:
            require(all(v is None for v in (args.request, args.bundle, args.out)))
            result = verify(args.verify)
        else:
            require(all(v is not None for v in (args.request, args.bundle, args.out)))
            result = run(args.request, args.bundle, args.out)
        print(result["disposition"])
        return 0
    except bridge.causal.ERRORS:
        print(
            "BLOCKED_CASE: use the supported template, matching evidence and a fresh private output; preserve interrupted runs."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

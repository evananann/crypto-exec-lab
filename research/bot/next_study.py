"""Read-only evidence gaps for the quote-defense draft, not a trial launcher."""

import argparse
from html import escape
from pathlib import Path

from research.bot import campaign_diagnostics, core, execution, forecast_diagnostics

DESIGN = Path(__file__).with_name("examples") / "quote-defense-draft.json"
REQUIREMENTS = (
    "target_instrument_metadata_and_normalized_units",
    "common_clock_public_books_and_executed_trades",
    "causal_quote_intents_and_policy_decisions",
    "order_acknowledgments_and_terminal_reconciliation",
    "unique_fills_native_fees_and_inventory",
    "cancel_requests_responses_and_fill_races",
    "counterfactual_identification_and_missed_fill_valuation",
    "development_validation_separation_and_complete_attempt_calendar",
)


def assess():
    design = forecast_diagnostics.read(DESIGN)
    if (
        type(design["schema_version"]) is not int
        or design["schema_version"] != 1
        or design["status"] != "DRAFT_NOT_REGISTERED"
        or design["instrument"] != "BTC-USDT-SWAP"
        or design["actions"] != ["KEEP", "CANCEL"]
        or design["controls"] != ["ALWAYS_KEEP", "OKX_ONLY"]
        or design["candidate"] != "OKX_PLUS_BINANCE"
        or design["required_evidence"] != list(REQUIREMENTS)
        or not design["unresolved_before_registration"]
        or any(
            design[k] is not False
            for k in (
                "collection_authorized",
                "orders_authorized",
                "deployment_authorized",
                "formal_conclusion_authorized",
            )
        )
    ):
        raise ValueError(
            "Expected the unregistered quote-defense design with no execution authority."
        )
    forecast = campaign_diagnostics.published()
    spot = execution.published()
    bundle = execution.read(execution.PUBLICATION / "observations.json")
    orders = [o for a in bundle["attempts"] for o in a["orders"]]
    matched = [
        o
        for o in orders
        if o["intent"]["instId"] == design["instrument"] and o["intent"]["ordType"] == "post_only"
    ]
    return dict(
        status="EVIDENCE_GAPS_REMAIN",
        question=design["question"],
        research_decision="ECONOMIC_QUOTE_DEFENSE_VALUE_NOT_ESTABLISHED",
        protocol_status=design["status"],
        target_instrument=design["instrument"],
        reviewed_forecast_sessions=len(forecast["sessions"]),
        reviewed_forecast_conclusions=[s["original_conclusion"] for s in forecast["sessions"]],
        reviewed_spot_orders=spot["observed_orders"],
        target_post_only_orders_in_reviewed_bundle=len(matched),
        requirements=[
            dict(id=r, status="NOT_ESTABLISHED_BY_REVIEWED_SOURCES") for r in REQUIREMENTS
        ],
        unresolved_before_registration=design["unresolved_before_registration"],
        source_sha256=dict(
            draft=core.sha(DESIGN),
            forecast_inventory=core.sha(campaign_diagnostics.PUBLICATION / "checksums.json"),
            execution_inventory=core.sha(execution.PUBLICATION / "checksums.json"),
            implementation=core.sha(Path(__file__)),
        ),
        scope="Assessment of the specified public forecast and cash-spot diagnostic sources only. Not a scan of private journals, a future-export admission validator, a maker-effect estimate or proof that evidence does not exist elsewhere.",
        new_observations=0,
        models_fitted=False,
        statistical_inference_performed=False,
        fresh_account_authentication_checked=False,
        collection_authorized=False,
        orders_submitted=0,
        deployment_authorized=False,
        formal_conclusion_authorized=False,
    )


def write(result, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "result.json", result)
    text = "# Quote-defense evidence gate\n\n**" + result["research_decision"] + "**\n\n"
    text += result["question"] + "\n\n" + result["scope"] + "\n\n"
    text += f"Reviewed {result['reviewed_forecast_sessions']} closed forecast sessions and {result['reviewed_spot_orders']} cash-spot orders. Target post-only swap orders in the reviewed bundle: {result['target_post_only_orders_in_reviewed_bundle']}. A source inventory does not identify counterfactual savings.\n\n"
    text += "| Required evidence | Status |\n|---|---|\n"
    text += "".join(f"| {r['id']} | {r['status']} |\n" for r in result["requirements"])
    text += "\n## Resolve before registration\n\n" + "\n".join(
        "- " + v for v in result["unresolved_before_registration"]
    )
    text += "\n\nNo collection, order or deployment is authorized. This design has not been registered.\n"
    (out / "report.md").write_text(text)
    (out / "report.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Quote-defense evidence gate</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>"
    )
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        result = assess()
        write(result, args.out)
        print(result["status"])
        return 0
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, core.StudyError):
        print("BLOCKED_INTEGRITY: Reviewed sources or draft did not verify; no readiness claim.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

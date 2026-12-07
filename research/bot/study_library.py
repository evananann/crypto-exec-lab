"""Executable contracts for the two supported research templates; no outcome scoring."""

from pathlib import Path

from research.bot import core, decisions

BASE = Path(__file__).with_name("examples")
IDS = ("forecast_information_value", "execution_cost_feasibility")


def methods():
    return {
        str(p.relative_to(core.ROOT)): core.sha(p)
        for p in (Path(__file__), Path(core.__file__), Path(decisions.__file__))
    }


def catalog():
    templates = [
        dict(
            id=IDS[0],
            title="Does external information improve a forecast?",
            question="Does Binance information improve an OKX forecast?",
            mechanism="Incremental forecast accuracy on a shared opportunity calendar.",
            controls=["Local-only forecast", "Predict zero"],
            primary_units="MAE in basis points; optional MSE in basis points squared",
            inputs="Full-calendar forecast CSV plus matching metadata. Existing forecasts are supplied; this template does not train a new model.",
            csv_fields=list(core.FORECAST_FIELDS),
            defaults=dict(metric="mae", horizon_ms=5000),
            evidence_sources=["published", "csv"],
            example_name="synthetic_forecasts",
            conclusion_scope="Both controls must clear the declared loss hurdle. A point improvement without supported uncertainty cannot authorize advancement; forecast loss is not trading profit.",
            published_scope="The original published adapter retains its historical incomplete evidence scope. The separate closed December campaign is shown in the public decision brief; these are not one experiment.",
        ),
        dict(
            id=IDS[1],
            title="Can quoted execution clear its fee hurdle?",
            question="Does quoted taker execution survive commissions?",
            mechanism="Independent quoted round-trip counterfactuals with delayed entry and explicit two-fill commissions.",
            controls=["Do not trade: zero quoted surplus"],
            primary_units="Round-trip basis points on entry notional; quantities in base-asset units",
            inputs="Full-calendar quote CSV plus metadata, available bid/ask sizes, receipt times, side and matching base-asset units.",
            csv_fields=list(core.COST_FIELDS),
            defaults=dict(
                horizon_ms=1000,
                delay_ms=50,
                fee_bps_per_fill=5,
                quantity_base=0.001,
                max_quote_age_ms=2000,
                hurdle_bps=0,
            ),
            evidence_sources=["published", "csv"],
            example_name="synthetic_quotes",
            conclusion_scope="Recorded spread crosses are embedded in fills; commissions use entry and exit notionals. Quote availability does not establish executable fills, portfolio PnL, impact, funding or borrowing.",
            published_scope="The published adapter supports its original 24 delay/fee cells and fixed horizon/quantity only. It retains exclusions and conditional evidence scope.",
        ),
    ]
    if tuple(core.FAMILIES) != IDS or tuple(decisions.BENCHMARKS) != ("baseline", "zero"):
        raise ValueError("Study library differs from supported engine families.")
    for t in templates:
        if (
            core.identify(t["question"], t["id"]) != t["id"]
            or core.parameters(t["id"], t["defaults"]) != t["defaults"]
        ):
            raise ValueError("Template defaults do not match the engine contract.")
    return dict(
        schema_version=1,
        status="SUPPORTED_STUDY_LIBRARY",
        templates=templates,
        additional_workflows=[
            dict(
                id="maker_diagnostics",
                anchor="maker-shadow-title",
                scope="Separate unregistered maker and execution diagnostics; not another admitted core hypothesis family.",
            ),
            dict(
                id="public_evidence",
                anchor="brief-title",
                scope="Source-verified dated decision brief; no new observations.",
            ),
        ],
        unsupported=[
            "Arbitrary model generation",
            "General profitability from forecast error",
            "Portfolio optimization",
            "Live trading or collection scheduling",
        ],
        methods=methods(),
        outcomes_evaluated=False,
        models_fitted=False,
        new_observations=0,
        orders_submitted=0,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
    )


def example_protocols():
    """Prepare both contracts from public synthetic fixtures, before scoring either."""
    result = {}
    for t in catalog()["templates"]:
        name = t["example_name"]
        result[t["id"]] = decisions.prepare(
            t["question"],
            family=t["id"],
            source="csv",
            params=t["defaults"],
            data=BASE / (name + ".csv"),
            meta=BASE / (name + ".json"),
        )
    return result

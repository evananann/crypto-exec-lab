"""Source-checked existing evidence and an opt-in GET-only demo account check."""

from pathlib import Path
import os

from research.bot import core


def demo_evidence():
    folder = core.ROOT / "reports/spot_validation_20261115"
    checksums = core.strict_json((folder / "checksums.json").read_bytes())
    for name in ("validation.json", "protocol.json"):
        if core.sha(folder / name) != checksums[name]:
            raise core.StudyError("BLOCKED_INTEGRITY", "Published OKX demo evidence changed.")
    report = core.strict_json((folder / "validation.json").read_bytes())
    if report["protocol_sha256"] != core.sha(folder / "protocol.json"):
        raise core.StudyError("BLOCKED_INTEGRITY", "Demo protocol differs.")
    for name, expected in report["source_sha256"].items():
        if (
            Path(name).name != name
            or core.sha(core.ROOT / "research/decision_study" / name) != expected
        ):
            raise core.StudyError("BLOCKED_INTEGRITY", "Demo evidence implementation differs.")
    fills = 0
    price_errors = []
    for attempt in report["attempts"]:
        audit = attempt["accounting_audit"]
        if (
            audit["status"] != "RECONCILED"
            or audit["balance_discrepancies"]
            or not audit["no_pending_orders"]
        ):
            raise core.StudyError(
                "BLOCKED_INTEGRITY", "Historical demo accounting audit did not pass."
            )
        fills += audit["fill_count"]
        for leg in attempt["legs"]:
            price_errors.append(str(leg["adverse_price_error_bps"]))
    return dict(
        status="PUBLISHED_DEMO_ACCOUNTING_RECONCILED",
        completed_round_trips=len(report["attempts"]),
        fills=fills,
        quote_snapshots=report["received_quote_count"],
        adverse_price_errors_bps=price_errors,
        source_sha256=checksums["validation.json"],
        instrument="BTC-USDT",
        market="cash spot demo",
        fresh_account_authentication_checked=False,
        scope="Existing short demo batch; public hashes do not independently authenticate private journals. Not perpetual execution, predictive alpha, production fill calibration or a new account check.",
    )


def catalog():
    from research.autolab.native_forecast import verify_published
    from research.decision_study.okx_demo import KEY_NAMES

    from research.bot.recording_note import verify_note

    supervised = verify_note()
    demo = demo_evidence()
    verify_published(core.ROOT / "reports/native_forecast_20261130")
    result = core.strict_json(
        (core.ROOT / "reports/native_forecast_20261130/result.json").read_bytes()
    )
    return dict(
        schema_version=1,
        demo=demo,
        supervised_forecast=dict(
            status=supervised["model_comparison"],
            decision=supervised["decision"],
            decision_reason=supervised["decision_reason"],
            evaluation_opportunities=supervised["evaluation_opportunities"],
            metrics=supervised["metrics"],
            scope="Separate short public-feed pilot. Relative improvement does not beat the zero-return control; not a formal holdout conclusion.",
        ),
        historical_forecasts=dict(
            status="RETAINED_NATIVE_EVIDENCE",
            eligible_evaluation_points=result["phases"]["evaluation"]["count"],
            all_original_lags=[0, 100, 500, 1000],
            scope="Already-inspected native-time quotes and frozen models; no fresh holdout validation.",
        ),
        demo_credentials_available=all(bool(os.environ.get(k)) for k in KEY_NAMES),
        fresh_account_authentication_checked=False,
        deployment_authorized=False,
        next_step="Audit a recording with recording-audit, convert an explicit timing recipe with recording-plan, then use market-prepare/market-run. Account fills alone do not provide paired cross-venue forecasts.",
    )


def account_status(region):
    from research.decision_study.okx_demo import Client, DemoError

    try:
        rows = Client(region).get("/api/v5/account/config")
        if len(rows) != 1 or not isinstance(rows[0], dict):
            raise DemoError("Unexpected account response schema")
    except DemoError:
        return dict(
            status="DEMO_AUTHENTICATION_UNAVAILABLE",
            authenticated=False,
            orders_submitted=0,
            message="Check secure runtime credentials, region and connectivity; details suppressed.",
        )
    return dict(
        status="DEMO_AUTHENTICATED_GET_ONLY",
        authenticated=True,
        orders_submitted=0,
        account_details_suppressed=True,
    )

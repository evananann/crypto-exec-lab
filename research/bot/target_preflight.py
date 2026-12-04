"""GET-only demo capability check and allowlisted offline reproduction."""

import argparse
import base64
from html import escape
from pathlib import Path
import re

from research.bot import core, native_capture
from research.decision_study.okx_demo import Client, DemoError

PUBLICATION = core.ROOT / "reports/target_preflight_20261205"
META = (
    "instId",
    "instType",
    "ctType",
    "ctVal",
    "ctMult",
    "ctValCcy",
    "settleCcy",
    "lotSz",
    "minSz",
    "tickSz",
    "state",
)
require = native_capture.require


def packet(directory):
    header, rows, manifest = native_capture.verify(directory)
    require(
        not header["allow_demo_mutations"]
        and not header["declared_client_ids"]
        and manifest["mutating_transport_calls"] == 0
    )
    requests = {r["request_id"]: r for r in rows if r["record_kind"] == "request"}
    config, instrument = [], []
    for row in rows:
        if row["record_kind"] != "response":
            continue
        request = requests[row["request_id"]]
        require(request["method"] == "GET")
        body = native_capture.body_json(base64.b64decode(row["body_base64"], validate=True))
        data = (
            body.get("data")
            if isinstance(body, dict) and body.get("code") == "0" and row["http_status"] == 200
            else None
        )
        if request["path"] == "/api/v5/account/config":
            if isinstance(data, list) and len(data) == 1 and isinstance(data[0], dict):
                raw = data[0]
                mode = raw.get("acctLv")
                position = raw.get("posMode")
                permission = raw.get("perm")
                parts = (
                    {v.strip() for v in permission.split(",")}
                    if isinstance(permission, str)
                    else set()
                )
                config.append(
                    dict(
                        acctLv=mode if mode in ("1", "2", "3", "4") else "unsupported",
                        posMode=position
                        if position in ("net_mode", "long_short_mode")
                        else "unsupported",
                        perm=",".join(sorted(parts))
                        if parts and parts <= {"read_only", "trade", "withdraw"}
                        else "unsupported",
                    )
                )
        elif request["path"] == "/api/v5/public/instruments":
            if isinstance(data, list) and len(data) == 1 and isinstance(data[0], dict):
                instrument.append({k: data[0].get(k) for k in META})
    require(len(config) <= 1 and len(instrument) <= 1)
    return dict(
        schema_version=1,
        evidence_kind="allowlisted_recorded_preflight",
        api_origin=header["origin"],
        config=config[0] if config else None,
        instrument=instrument[0] if instrument else None,
        requests_forwarded=manifest["requests_forwarded"],
        mutating_transport_calls=0,
        transport_faults=manifest["transport_faults"],
        capture_fault=manifest["capture_fault"],
        native_capture_available=manifest["native_capture_available"],
        private_source_sha256={
            name: core.sha(Path(directory) / name)
            for name in ("header.json", "events.jsonl", "manifest.json")
        },
        recorder_sha256=manifest["recorder_sha256"],
        implementation_sha256=core.sha(Path(__file__)),
    )


def derive(data):
    require(
        isinstance(data, dict)
        and set(data)
        == {
            "schema_version",
            "evidence_kind",
            "api_origin",
            "config",
            "instrument",
            "requests_forwarded",
            "mutating_transport_calls",
            "transport_faults",
            "capture_fault",
            "native_capture_available",
            "private_source_sha256",
            "recorder_sha256",
            "implementation_sha256",
        }
    )
    require(data["schema_version"] == 1 and type(data["schema_version"]) is int)
    require(
        data["evidence_kind"] == "allowlisted_recorded_preflight"
        and data["mutating_transport_calls"] == 0
    )
    require(data["api_origin"] in ("https://eea.okx.com", "https://www.okx.com"))
    require(type(data["requests_forwarded"]) is int and 0 <= data["requests_forwarded"] <= 4)
    require(type(data["mutating_transport_calls"]) is int and type(data["transport_faults"]) is int)
    require(type(data["capture_fault"]) is bool and type(data["native_capture_available"]) is bool)
    require(
        data["native_capture_available"] is False
        and 0 <= data["transport_faults"] <= data["requests_forwarded"]
    )
    require(set(data["private_source_sha256"]) == {"header.json", "events.jsonl", "manifest.json"})
    require(
        all(
            isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v)
            for v in list(data["private_source_sha256"].values())
            + [data["recorder_sha256"], data["implementation_sha256"]]
        )
    )
    config, instrument = data["config"], data["instrument"]
    if config is not None:
        require(set(config) == {"acctLv", "posMode", "perm"})
        require(all(isinstance(v, str) for v in config.values()))
    if instrument is not None:
        require(set(instrument) == set(META))
    authenticated = config is not None
    spot_only = authenticated and config["acctLv"] == "1"
    compatible = (
        authenticated and config["acctLv"] in ("2", "3", "4") and config["posMode"] == "net_mode"
    )
    permissions = authenticated and {p.strip() for p in config["perm"].split(",")} == {
        "read_only",
        "trade",
    }
    units = False
    if instrument is not None and all(
        instrument.get(k) == v
        for k, v in {
            "instId": "BTC-USDT-SWAP",
            "instType": "SWAP",
            "ctType": "linear",
            "ctValCcy": "BTC",
            "settleCcy": "USDT",
            "state": "live",
        }.items()
    ):
        try:
            for name in ("ctVal", "ctMult", "lotSz", "minSz", "tickSz"):
                native_capture.lifecycle.number(instrument[name], True)
            units = True
        except (ValueError, TypeError):
            pass
    status = (
        "DEMO_AUTHENTICATION_UNAVAILABLE"
        if not authenticated
        else "BLOCKED_SPOT_ONLY_MODE"
        if spot_only
        else "BLOCKED_ACCOUNT_MODE_OR_POSITION_MODE"
        if not compatible
        else "BLOCKED_KEY_PERMISSION_PROFILE"
        if not permissions
        else "BLOCKED_TARGET_METADATA"
        if not units
        else "BLOCKED_CAPTURE_FAULT"
        if data["capture_fault"] or data["transport_faults"]
        else "REQUIRES_BOUNDED_PLAN_AND_POSITION_CHECKS"
    )
    return dict(
        status=status,
        api_origin=data["api_origin"],
        target_instrument="BTC-USDT-SWAP",
        recorded_authenticated_get_succeeded=authenticated,
        spot_only_mode=spot_only,
        account_and_position_modes_compatible=compatible,
        read_trade_permission_profile=permissions,
        target_public_unit_metadata_compatible=units,
        requests_forwarded=data["requests_forwarded"],
        native_maker_capture_available=data["native_capture_available"],
        orders_submitted=0,
        account_mode_changed=False,
        deployment_authorized=False,
        economic_value_established=False,
        target_execution_validated=False,
        scope="Fresh GET-only account-mode and public-instrument observations, redacted to an explicit allowlist. This does not establish order acceptance, funding/margin reconciliation, maker fills, counterfactual savings, host qualification or an approved experiment. Public hashes do not independently authenticate the private originals or venue.",
    )


def write(data, out):
    result = derive(data)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "observations.json", data)
    core.save(out / "result.json", result)
    text = (
        "# Target demo capability preflight\n\n**" + result["status"] + "**\n\n" + result["scope"]
    )
    text += (
        "\n\nNo account-mode changes or orders were attempted. A spot-only account cannot supply swap-maker validation. Even compatible flags require an approved bounded plan, fresh position/order checks and recorder qualification before any rehearsal.\n\n```json\n"
        + core.encoded(result).decode()
        + "```\n"
    )
    (out / "report.md").write_text(text)
    (out / "report.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Target capability preflight</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>"
    )
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def published():
    from research.bot.forecast_diagnostics import checked_files, read

    checked_files(PUBLICATION)
    data = read(PUBLICATION / "observations.json")
    require(data["implementation_sha256"] == core.sha(Path(__file__)))
    require(data["recorder_sha256"] == core.sha(Path(native_capture.__file__)))
    result = derive(data)
    require(result == read(PUBLICATION / "result.json"))
    return result


def collect(directory, region):
    client = Client(region)
    recorder = native_capture.Recorder(
        directory, client.opener, origin=client.origin, max_requests=4
    )
    client.opener = recorder
    try:
        client.get("/api/v5/account/config")
        client.get(
            "/api/v5/public/instruments",
            {"instType": "SWAP", "instId": "BTC-USDT-SWAP"},
            private=False,
        )
    except (DemoError, ValueError, OSError):
        pass  # Original responses/faults stay private; no auth details are printed.
    finally:
        recorder.close()
    return packet(directory)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument("--capture-private", type=Path)
    source.add_argument("--replay-private", type=Path)
    source.add_argument("--published", action="store_true")
    cli.add_argument("--region", choices=("eea", "global"), default="eea")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        if args.published:
            result = published()
            args.out.mkdir(parents=True, exist_ok=False)
            core.save(args.out / "result.json", result)
        else:
            data = (
                collect(args.capture_private, args.region)
                if args.capture_private
                else packet(args.replay_private)
            )
            result = write(data, args.out)
        print(result["status"])
        return 0  # Successful reporting of a blocker is not a failed software job.
    except (OSError, ValueError, TypeError, KeyError, RecursionError, DemoError):
        print("BLOCKED_INTEGRITY: No trustworthy capability report; preserve private originals.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

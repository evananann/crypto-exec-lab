"""Authenticate and structurally inspect every fixed cross-date source, without labels."""

import argparse
from datetime import date
import json
from pathlib import Path

from research.autolab import native_book_inspection, binance_quote_inspection
from research.autolab.qualification import digest
from research.autolab.reversal_depth import save

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "research/historical/cross_date_forecast_v1.json"
PLAN_SHA = "7b599d54b101489f43ef6e7ed1ddeea1131d2fc60f641cd505dfde9565d338a4"
PLAN_COMMIT = "60805ca659bfa8f21f940aaa5139a1de42ca5a9e"


def plan():
    if digest(PLAN) != PLAN_SHA:
        raise ValueError("cross-date protocol changed")
    value = json.loads(PLAN.read_bytes())
    for key, hash_key in [
        ("base_design", "base_design_sha256"),
        ("frozen_model_result", "frozen_model_result_sha256"),
        ("frozen_training_features", "frozen_training_features_sha256"),
    ]:
        if digest(ROOT / value[key]) != value[hash_key]:
            raise ValueError("frozen forecast input changed")
    for name, expected in value["bound_sources_sha256"].items():
        if digest(ROOT / name) != expected:
            raise ValueError("frozen method source changed")
    return value


def profile_gate(venue, report):
    info = report["inspection"]
    counts = info["counts"]
    if counts["records"] <= 0 or info["native_member_bytes"] <= 0:
        raise ValueError("empty source profile")
    if venue == "okx":
        bad = [info["event_timestamp_regressions"], info["out_of_declared_day_records"]]
        checked = report["gzip_trailer_checked"]
    elif venue == "binance":
        bad = [
            counts.get(k, 0)
            for k in (
                "event_time_regressions",
                "update_id_regressions",
                "event_out_of_declared_day",
                "transaction_out_of_declared_day",
                "crossed_quotes",
                "zero_quantity_quotes",
            )
        ]
        checked = report["zip_crc_checked"]
    else:
        raise ValueError("unknown source")
    if any(bad) or checked is not True:
        raise ValueError("source date/order/quote/container gate failed; do not repair")


def inspect_day(day, directory):
    spec = plan()
    if day.isoformat() not in spec["dates_utc"]:
        raise ValueError("date not declared; no substitution")
    selection = json.loads((directory / "selection.json").read_bytes())
    if selection["day_utc"] != day.isoformat():
        raise ValueError("selection date mismatch")
    downloads = json.loads((directory / "downloads.json").read_bytes())["downloads"]
    result = {}
    for venue, fn in [
        ("binance", binance_quote_inspection.inspect),
        ("okx", native_book_inspection.inspect),
    ]:
        name = (
            f"BTCUSDT-bookTicker-{day}.zip"
            if venue == "binance"
            else f"BTC-USDT-SWAP-L2orderbook-400lv-{day}.tar.gz"
        )
        found = [x for x in downloads if x["filename"] == name]
        if len(found) != 1:
            raise ValueError("exact original receipt required")
        if venue == "binance" and found[0]["publisher_checksum_verified"] is not True:
            raise ValueError("publisher checksum verification required")
        path = directory / name
        print("Inspecting complete source", day, venue, flush=True)
        report = fn(path, found[0]["sha256"], day)
        save(directory / (venue + "-inspection.json"), report)
        profile_gate(venue, report)
        result[venue] = dict(
            filename=name,
            archive_sha256=report["archive_sha256"],
            inspection_sha256=digest(directory / (venue + "-inspection.json")),
        )
    save(
        directory / "source-gate.json",
        dict(
            day_utc=str(day),
            status="STRUCTURE_PASSED_NOT_EXECUTION_QUALIFIED",
            sources=result,
            plan_sha256=PLAN_SHA,
            implementation_sha256=digest(Path(__file__)),
        ),
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--day", type=date.fromisoformat, required=True)
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    inspect_day(args.day, args.directory)

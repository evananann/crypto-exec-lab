"""Offline native OKX REST capture adapter; never reconstructs local times from history."""

import argparse
from collections import Counter
import hashlib
from html import escape
from pathlib import Path
import re

from research.bot import core, maker_lifecycle as lifecycle

PATHS = {
    "order_send": ("/api/v5/trade/order",),
    "order_receive": ("/api/v5/trade/order",),
    "cancel_send": ("/api/v5/trade/cancel-order",),
    "cancel_receive": ("/api/v5/trade/cancel-order",),
    "order_snapshot": ("/api/v5/trade/order",),
    "fills_snapshot": ("/api/v5/trade/fills", "/api/v5/trade/fills-history"),
}
require = lifecycle.require


def milliseconds(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]{1,19}", value))
    return lifecycle.stamp(int(value))


def convert(source):
    require(
        isinstance(source, dict)
        and set(source)
        == {
            "schema_version",
            "evidence_kind",
            "environment",
            "api_origin",
            "session_id",
            "clock",
            "declared_client_ids",
            "instrument_received_ns",
            "instrument_response",
            "events",
        }
    )
    require(type(source["schema_version"]) is int and source["schema_version"] == 1)
    require(
        source["evidence_kind"] in ("synthetic", "user_supplied")
        and source["environment"] == "demo"
    )
    require(source["api_origin"] in ("https://www.okx.com", "https://eea.okx.com"))
    require(source["clock"] == "local_monotonic_ns")
    lifecycle.identifier(source["session_id"])
    clients = source["declared_client_ids"]
    require(isinstance(clients, list) and 0 < len(clients) <= lifecycle.MAX_ORDERS)
    for client in clients:
        require(isinstance(client, str) and re.fullmatch(r"[A-Za-z0-9]{1,32}", client))
    require(len(clients) == len(set(clients)))
    aliases = {client: f"order-{i + 1}" for i, client in enumerate(clients)}
    metadata = source["instrument_response"]
    require(isinstance(metadata, dict) and metadata.get("code") == "0")
    require(isinstance(metadata.get("data"), list) and len(metadata["data"]) == 1)
    instrument = metadata["data"][0]
    require(
        isinstance(instrument, dict)
        and instrument.get("instType") == "SWAP"
        and instrument.get("ctType") == "linear"
    )
    normalized_meta = {k: instrument[k] for k in lifecycle.META}
    raw = source["events"]
    require(isinstance(raw, list) and 0 < len(raw) <= lifecycle.MAX_EVENTS)
    previous = lifecycle.stamp(source["instrument_received_ns"])
    events, links = [], []
    operations, intents, venue_ids, terminals, trade_aliases = {}, {}, {}, {}, {}
    counts = Counter()

    def emit(kind, row, index, client, payload_index=None, **fields):
        require(len(events) < lifecycle.MAX_EVENTS)
        events.append(dict(kind=kind, local_ns=row["local_ns"], order_id=aliases[client], **fields))
        links.append(
            dict(
                normalized_event_1based=len(events),
                source_event_1based=index,
                response_item_1based=payload_index,
            )
        )

    def bind(item, expected=None):
        require(isinstance(item, dict))
        oid = lifecycle.identifier(item["ordId"])
        client = item.get("clOrdId") or venue_ids.get(oid)
        require(client in aliases and (expected is None or client == expected))
        require(oid not in venue_ids or venue_ids[oid] == client)
        require(not any(other != oid and c == client for other, c in venue_ids.items()))
        venue_ids[oid] = client
        return client

    def response(row, single):
        require(type(row["http_status"]) is int and 100 <= row["http_status"] <= 599)
        body = row["response"]
        if row["http_status"] != 200 or not isinstance(body, dict) or body.get("code") != "0":
            return None
        data = body.get("data")
        require(isinstance(data, list) and len(data) <= lifecycle.MAX_EVENTS)
        require(all(isinstance(item, dict) for item in data))
        require(not single or len(data) == 1)
        return data

    for index, row in enumerate(raw, 1):
        require(isinstance(row, dict) and isinstance(row.get("kind"), str) and row["kind"] in PATHS)
        kind = row["kind"]
        fields = {"kind", "local_ns", "path"}
        if kind.endswith("send"):
            fields |= {"request_id", "data"}
        else:
            fields |= {"http_status", "response"}
            if kind.endswith("receive"):
                fields.add("request_id")
        require(set(row) == fields and row["path"] in PATHS[kind])
        stamp = lifecycle.stamp(row["local_ns"])
        require(stamp >= previous)
        previous = stamp
        counts["source_records"] += 1
        if kind.endswith("send"):
            rid = lifecycle.identifier(row["request_id"])
            require(rid not in operations)
            data = row["data"]
            require(isinstance(data, dict) and data.get("instId") == "BTC-USDT-SWAP")
            if kind == "order_send":
                client = data["clOrdId"]
                require(client in aliases and client not in intents)
                require(
                    data.get("tdMode") in ("cross", "isolated")
                    and data.get("ordType") == "post_only"
                )
                intents[client] = data
                emit(
                    "intent",
                    row,
                    index,
                    client,
                    side=data["side"],
                    ordType=data["ordType"],
                    sz=data["sz"],
                    px=data["px"],
                )
            else:
                client = data.get("clOrdId") or venue_ids.get(data.get("ordId"))
                require(client in intents)
                if data.get("ordId"):
                    require(venue_ids.get(data["ordId"]) == client)
                emit(
                    "cancel_request", row, index, client, request_id=f"cancel-{len(operations) + 1}"
                )
            operations[rid] = dict(
                kind=kind, client=client, seen=False, alias=f"cancel-{len(operations) + 1}"
            )
            continue
        if kind.endswith("receive"):
            rid = lifecycle.identifier(row["request_id"])
            require(rid in operations)
            operation = operations[rid]
            require(not operation["seen"] and operation["kind"] == kind.replace("receive", "send"))
            operation["seen"] = True
            items = response(row, True)
            # Non-success/timeout responses never become definitive rejected orders.
            if items is None or items[0].get("sCode") != "0":
                counts[
                    "unresolved_order_responses"
                    if kind == "order_receive"
                    else "unresolved_cancel_responses"
                ] += 1
                continue
            client = bind(items[0], operation["client"])
            if kind == "order_receive":
                emit("ack", row, index, client, 1, accepted=True)
            else:
                emit(
                    "cancel_response",
                    row,
                    index,
                    client,
                    1,
                    request_id=operation["alias"],
                    accepted=True,
                )
            continue
        items = response(row, kind == "order_snapshot")
        if items is None:
            counts["unavailable_snapshot_responses"] += 1
            continue
        for item_index, item in enumerate(items, 1):
            client = bind(item)
            require(client in intents and item.get("instId") == "BTC-USDT-SWAP")
            intent = intents[client]
            require(item.get("side") == intent["side"])
            if kind == "order_snapshot":
                require(item.get("ordType") == "post_only")
                require(
                    all(
                        lifecycle.number(item[k]) == lifecycle.number(intent[k])
                        for k in ("sz", "px")
                    )
                )
                state = item["state"]
                require(state in ("live", "partially_filled", "filled", "canceled"))
                quantity = lifecycle.number(item["accFillSz"])
                require(0 <= quantity <= lifecycle.number(intent["sz"]))
                if state in ("live", "partially_filled"):
                    require(client not in terminals)
                    require(
                        quantity == 0
                        if state == "live"
                        else 0 < quantity < lifecycle.number(intent["sz"])
                    )
                    counts["nonterminal_order_snapshots"] += 1
                elif client in terminals:
                    require(terminals[client] == (state, quantity))
                    counts["duplicate_terminal_snapshots"] += 1
                else:
                    terminals[client] = (state, quantity)
                    emit(
                        "terminal",
                        row,
                        index,
                        client,
                        item_index,
                        state=state,
                        accFillSz=item["accFillSz"],
                    )
            else:
                identity = (client, lifecycle.identifier(item["tradeId"]))
                if identity not in trade_aliases:
                    trade_aliases[identity] = f"fill-{len(trade_aliases) + 1}"
                # fillTime is trade time; ts is only data-generation time.
                emit(
                    "fill",
                    row,
                    index,
                    client,
                    item_index,
                    trade_id=trade_aliases[identity],
                    instId=item["instId"],
                    side=item["side"],
                    fillSz=item["fillSz"],
                    fillPx=item["fillPx"],
                    fee=item["fee"],
                    feeCcy=item["feeCcy"],
                    liquidity=item["execType"],
                    venue_time_ms=milliseconds(item["fillTime"]),
                )
    normalized = dict(
        schema_version=1,
        evidence_kind=source["evidence_kind"],
        environment="demo",
        clock="local_monotonic_ns",
        session_id="capture-" + hashlib.sha256(core.encoded(source)).hexdigest(),
        instrument_metadata=normalized_meta,
        declared_order_ids=list(aliases.values()),
        events=events,
    )
    result = lifecycle.evaluate(normalized)
    summary = dict(
        status="NATIVE_FIELDS_NORMALIZED"
        if result["status"] == "LIFECYCLE_RECONCILED"
        else "NORMALIZED_INCOMPLETE_LIFECYCLE",
        evidence_kind=source["evidence_kind"],
        counters=dict(counts),
        declared_orders=len(clients),
        lifecycle_status=result["status"],
        emitted_events=len(events),
        scope="Offline translation of supplied native REST payloads with original local capture times. Not an API connection, native-source authentication, complete history export, latency calibration, wallet reconciliation or economic-value finding. Missing local lifecycle evidence is never reconstructed from order-history timestamps.",
        native_source_authenticated=False,
        economic_value_established=False,
        deployment_authorized=False,
        orders_submitted=0,
        new_observations_acquired=0,
    )
    return normalized, links, summary


def methods():
    return dict(adapter=core.sha(Path(__file__)), lifecycle=core.sha(Path(lifecycle.__file__)))


def render(summary):
    text = "# Native OKX maker capture conversion\n\n" + summary["status"] + "\n\n"
    text += (
        summary["scope"]
        + "\n\nGenerated aliases omit native client/order/trade/request IDs; amounts and the source hash can still be private.\n\n```json\n"
        + core.encoded(summary).decode()
        + "```\n"
    )
    return (
        text,
        '<!doctype html><meta charset="utf-8"><title>Native maker adapter</title><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
        + escape(text)
        + "</pre>",
    )


def run(source_path, out):
    source_path, out = Path(source_path), Path(out)
    body, digest = lifecycle.read_input(source_path)
    source = core.strict_json(body)
    if isinstance(source, dict) and source.get("evidence_kind") == "user_supplied":
        require(not out.resolve().is_relative_to(core.ROOT))
    out.mkdir(parents=True, exist_ok=False)
    core.save(out / "started.json", dict(source_sha256=digest, methods=methods()))
    try:
        normalized, links, summary = convert(source)
        require(core.sha(source_path) == digest)
        core.save(out / "bundle.json", normalized)
        core.save(out / "links.json", links)
        result = lifecycle.run(out / "bundle.json", out / "lifecycle")
        require(result["status"] == summary["lifecycle_status"])
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        summary = dict(
            status="BLOCKED_INTEGRITY",
            economic_value_established=False,
            deployment_authorized=False,
            orders_submitted=0,
            scope="Native capture did not verify. Preserve the original source; no partial lifecycle or economic claim.",
        )
    summary["source_sha256"] = digest
    core.save(out / "conversion.json", summary)
    text, html = render(summary)
    (out / "report.md").write_text(text)
    (out / "report.html").write_text(html)
    core.save(
        out / "checksums.json",
        {str(p.relative_to(out)): core.sha(p) for p in out.rglob("*") if p.is_file()},
    )
    return summary


def verify(out, source_path):
    out = Path(out)
    require(not out.is_symlink() and out.is_dir())
    require(all(not p.is_symlink() for p in out.rglob("*")))
    require({str(p.relative_to(out)) for p in out.rglob("*") if p.is_dir()} == {"lifecycle"})
    require(
        not (out / "checksums.json").is_symlink()
        and (out / "checksums.json").stat().st_size <= lifecycle.MAX_BYTES
    )
    inventory_bytes = (out / "checksums.json").read_bytes()
    inventory = core.strict_json(inventory_bytes)
    expected_files = {
        "started.json",
        "bundle.json",
        "links.json",
        "conversion.json",
        "report.md",
        "report.html",
    }
    expected_files |= {
        "lifecycle/" + name
        for name in ("started.json", "result.json", "report.md", "report.html", "checksums.json")
    }
    require(isinstance(inventory, dict) and set(inventory) == expected_files)
    require(
        set(inventory)
        == {
            str(p.relative_to(out))
            for p in out.rglob("*")
            if p.is_file() and p != out / "checksums.json"
        }
    )
    for name, digest in inventory.items():
        path = out / name
        require(
            not Path(name).is_absolute() and ".." not in Path(name).parts and not path.is_symlink()
        )
        require(path.stat().st_size <= lifecycle.MAX_BYTES and core.sha(path) == digest)
    body, digest = lifecycle.read_input(source_path)
    require(
        core.strict_json((out / "started.json").read_bytes())
        == dict(source_sha256=digest, methods=methods())
    )
    normalized, links, expected = convert(core.strict_json(body))
    expected["source_sha256"] = digest
    require(expected == core.strict_json((out / "conversion.json").read_bytes()))
    require(normalized == core.strict_json((out / "bundle.json").read_bytes()))
    require(links == core.strict_json((out / "links.json").read_bytes()))
    result = lifecycle.verify(out / "lifecycle", out / "bundle.json")
    require(result["status"] == expected["lifecycle_status"])
    text, html = render(expected)
    require(text == (out / "report.md").read_text() and html == (out / "report.html").read_text())
    require(core.sha(Path(source_path)) == digest)
    require((out / "checksums.json").read_bytes() == inventory_bytes)
    require(all(core.sha(out / name) == value for name, value in inventory.items()))
    return expected


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, required=True)
    output = cli.add_mutually_exclusive_group(required=True)
    output.add_argument("--out", type=Path)
    output.add_argument("--verify", type=Path)
    args = cli.parse_args()
    try:
        result = verify(args.verify, args.source) if args.verify else run(args.source, args.out)
        print(result["status"])
        return 0 if result["status"] == "NATIVE_FIELDS_NORMALIZED" else 2
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        print("BLOCKED_INTEGRITY: Native capture or private output path did not verify.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

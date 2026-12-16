"""Point-in-time, instrument-matched demo account fee quotes; never submits orders."""

import argparse
from datetime import datetime
from decimal import localcontext
from pathlib import Path
import re

from research.bot import core, brief, fee_profile_capture as capture
from research.bot.case_bootstrap_diagnostic import permitted

PUBLICATION = core.ROOT / "reports/account_fees_20261216"
PACKET_SHA256 = "8fed791c059abcd2eb5e16163b266c452b81bc9dee6d9f732fcff997dde69dd3"
META = (
    "instId",
    "instType",
    "instFamily",
    "groupId",
    "baseCcy",
    "quoteCcy",
    "settleCcy",
    "ctType",
    "ctValCcy",
    "state",
)
REFERENCE = "https://my.okx.com/docs-v5/en/#trading-account-rest-api-get-fee-rates"
LIMITS = [
    "One recorded demo account snapshot. Quoted profile rates are not historical fee validation, guaranteed future charges, production fee tiers or proof of a zero-fee promotion. The official API explicitly does not reflect zero-fee trading programs.",
    "The primary match uses instrument type and the instrument metadata groupId. Deprecated makerU/takerU and unscoped headline fields are not substituted for a missing or ambiguous matching fee group. Ordinary maker rates are distinct from RPI maker programs.",
    "Provider maker/taker signs are preserved: negative is commission and positive is rebate. Cost bps reverses that sign. Negative quoted maker cost does not prove a profitable maker policy or that an order will earn maker classification.",
    "Two-fill fee sums assume equal notionals and the stated liquidity roles on the same venue and market. Exit-notional changes, bid/ask spread, market impact, slippage, funding, borrow and the other venue of a hedge are excluded. This is a planning stencil, not realized round-trip friction or strategy P&L.",
    "A derivative fee response does not establish account-mode compatibility, instrument trading permissions, wallet readiness or target-instrument fill validation. No account mode is changed and no order is placed.",
    "Original parsed client data and local timing were checked privately during redaction. The capture is not a raw HTTP/wire journal. Public hashes and replay do not independently authenticate the account, venue or UTC chronology; credentials, native account identifiers and arbitrary response fields are omitted.",
    "All five declared lookups remain, including errors and unsupported identity. Unknown rates withhold the complete affected fee stencil; another market or legacy field is not used as a fallback. Snapshot refresh is required before a separately planned future experiment. Existing cases and historical costs are not changed.",
]


def require(ok):
    if not ok:
        raise ValueError("Fixed account fee snapshot did not verify.")


def digest(value):
    import hashlib

    return hashlib.sha256(core.encoded(value)).hexdigest()


def safe_string(value, pattern):
    return value if type(value) is str and re.fullmatch(pattern, value) else None


def safe_rate(value):
    if type(value) is not str:
        return None
    try:
        d = core.decimal(value)
        return value if d.copy_abs() <= 1 else None
    except ValueError:
        return None


def clean(name, rows):
    require(type(rows) is list and len(rows) <= 100)
    output = []
    for row in rows:
        if type(row) is not dict:
            output.append(None)
            continue
        if name == "account":
            output.append(dict(acctLv=safe_string(row.get("acctLv"), "[1-4]")))
        elif name.endswith("_instrument"):
            output.append({k: safe_string(row.get(k), "[A-Za-z0-9_-]{0,64}") for k in META})
        else:
            groups = row.get("feeGroup")
            normalized = None
            if type(groups) is list and len(groups) <= 100:
                normalized = [
                    dict(
                        groupId=safe_string(g.get("groupId"), "[0-9]{1,12}"),
                        maker=safe_rate(g.get("maker")),
                        taker=safe_rate(g.get("taker")),
                    )
                    if type(g) is dict
                    else None
                    for g in groups
                ]
            output.append(
                dict(
                    instType=safe_string(row.get("instType"), "SPOT|SWAP"),
                    level=safe_string(row.get("level"), "Lv[0-9]{1,3}"),
                    ts=safe_string(row.get("ts"), "[0-9]{1,17}"),
                    feeGroup=normalized,
                )
            )
    return output


def extract(private):
    verified = capture.verify(private)
    root = Path(private)
    source_files = {str(p.relative_to(root)): core.sha(p) for p in root.rglob("*") if p.is_file()}
    items = {}
    for i, (name, path, params, authenticated) in enumerate(capture.LOOKUPS):
        result = verified["records"][2 * i + 1]
        items[name] = dict(
            path=path,
            params=dict(params),
            authenticated=authenticated,
            status=result["status"],
            api_error_codes=result["api_error_codes"],
            data=clean(name, result["rows"]) if result["status"] == "SUCCESS" else None,
        )
    packet = dict(
        schema_version=1,
        kind="RECORDED_DEMO_ACCOUNT_FEE_SNAPSHOT_V1",
        created_at_utc=verified["header"]["created_at_utc"],
        origin=verified["header"]["origin"],
        region=verified["header"]["region"],
        capture_methods=verified["header"]["methods"],
        lookups=items,
        private_source_sha256=source_files,
        scope="Allowlisted parsed client response fields checked against one private GET-only capture. No independent source authentication or historical repricing.",
    )
    require(
        source_files
        == {str(p.relative_to(root)): core.sha(p) for p in root.rglob("*") if p.is_file()}
    )
    capture.verify(private)
    return packet


def cost_bps(rate):
    with localcontext() as ctx:
        ctx.prec = 128
        value = -core.decimal(rate) * 10000
        return "0" if value == 0 else format(value.normalize(), "f")


def add_bps(a, b):
    with localcontext() as ctx:
        ctx.prec = 128
        value = core.decimal(a) + core.decimal(b)
        return "0" if value == 0 else format(value.normalize(), "f")


def instrument_fee(packet, market):
    require(market in ("spot", "swap"))
    lookups = packet["lookups"]
    meta = lookups[market + "_instrument"]
    fee = lookups[market + "_fee"]
    base = dict(
        market=market,
        instId="BTC-USDT" if market == "spot" else "BTC-USDT-SWAP",
        status="WITHHELD_UNAVAILABLE_LOOKUP",
        groupId=None,
        level=None,
        provider_return_time_ms=None,
        maker_signed_fraction=None,
        taker_signed_fraction=None,
        maker_cost_bps=None,
        taker_cost_bps=None,
        equal_notional_two_fill_fee_bps=None,
    )
    if meta["status"] != "SUCCESS" or fee["status"] != "SUCCESS":
        return base
    base["status"] = "WITHHELD_AMBIGUOUS_RESPONSE"
    if (
        type(meta["data"]) is not list
        or len(meta["data"]) != 1
        or type(fee["data"]) is not list
        or len(fee["data"]) != 1
    ):
        return base
    m, p = meta["data"][0], fee["data"][0]
    if type(m) is not dict or type(p) is not dict:
        return base
    expected = "SPOT" if market == "spot" else "SWAP"
    base["status"] = "WITHHELD_INSTRUMENT_IDENTITY"
    if (
        m["instId"] != base["instId"]
        or m["instType"] != expected
        or p["instType"] != expected
        or m["state"] != "live"
    ):
        return base
    if market == "spot":
        if (m["baseCcy"], m["quoteCcy"]) != ("BTC", "USDT"):
            return base
    elif (m["instFamily"], m["settleCcy"], m["ctType"], m["ctValCcy"]) != (
        "BTC-USDT",
        "USDT",
        "linear",
        "BTC",
    ):
        return base
    group = safe_string(m["groupId"], "[0-9]{1,12}")
    base.update(
        groupId=group,
        level=p["level"],
        provider_return_time_ms=p["ts"],
        status="WITHHELD_FEE_GROUP_IDENTITY",
    )
    groups = p["feeGroup"]
    if (
        group is None
        or type(groups) is not list
        or not groups
        or any(
            type(g) is not dict or safe_string(g.get("groupId"), "[0-9]{1,12}") is None
            for g in groups
        )
    ):
        return base
    identities = [g["groupId"] for g in groups]
    if len(identities) != len(set(identities)):
        return base
    matches = [g for g in groups if g["groupId"] == group]
    if len(matches) != 1:
        return base
    selected = matches[0]
    base["status"] = "WITHHELD_UNSUPPORTED_GROUP_RATE"
    if any(safe_rate(selected.get(k)) is None for k in ("maker", "taker")):
        return base
    maker, taker = (cost_bps(selected[k]) for k in ("maker", "taker"))
    base.update(
        status="INSTRUMENT_GROUP_RATE_REPORTED",
        maker_signed_fraction=selected["maker"],
        taker_signed_fraction=selected["taker"],
        maker_cost_bps=maker,
        taker_cost_bps=taker,
        equal_notional_two_fill_fee_bps=dict(
            taker_taker=add_bps(taker, taker),
            maker_taker=add_bps(maker, taker),
            maker_maker=add_bps(maker, maker),
        ),
    )
    return base


def methods():
    paths = (Path(__file__), Path(brief.__file__), Path(permitted.__code__.co_filename))
    return {**capture.methods(), **{str(p.relative_to(core.ROOT)): core.sha(p) for p in paths}}


def calculate(packet):
    require(digest(packet) == PACKET_SHA256)
    require(
        packet["schema_version"] == 1 and packet["kind"] == "RECORDED_DEMO_ACCOUNT_FEE_SNAPSHOT_V1"
    )
    stamp = datetime.fromisoformat(packet["created_at_utc"])
    require(stamp.utcoffset() is not None and stamp.utcoffset().total_seconds() == 0)
    require(
        packet["capture_methods"] == capture.methods()
        and packet["region"] in capture.okx_demo.ORIGINS
        and packet["origin"] == capture.okx_demo.ORIGINS[packet["region"]]
    )
    require(set(packet["lookups"]) == {k for k, _, _, _ in capture.LOOKUPS})
    for name, path, params, authenticated in capture.LOOKUPS:
        item = packet["lookups"][name]
        require(
            item["path"] == path
            and item["params"] == params
            and item["authenticated"] is authenticated
        )
    products = [instrument_fee(packet, m) for m in ("spot", "swap")]
    account = packet["lookups"]["account"]
    mode = (
        account["data"][0]["acctLv"]
        if account["status"] == "SUCCESS"
        and type(account["data"]) is list
        and len(account["data"]) == 1
        and type(account["data"][0]) is dict
        else None
    )
    return dict(
        kind="OBSERVED_DEMO_INSTRUMENT_FEE_PROFILE_V1",
        conclusion="POINT_IN_TIME_COST_INPUT_ONLY",
        decision="DO_NOT_DEPLOY",
        created_at_utc=packet["created_at_utc"],
        products=products,
        account_mode=mode,
        swap_account_mode_compatible=None if mode is None else mode in ("2", "3", "4"),
        all_group_quotes_available=all(
            p["status"] == "INSTRUMENT_GROUP_RATE_REPORTED" for p in products
        ),
        lookups={k: v["status"] for k, v in packet["lookups"].items()},
        recorded_authenticated_get_successes=sum(
            v["authenticated"] and v["status"] == "SUCCESS" for v in packet["lookups"].values()
        ),
        packet_sha256=digest(packet),
        methods=methods(),
        official_reference=REFERENCE,
        transport_requests_measured=None,
        orders_submitted=0,
        account_mode_changed=False,
        historical_results_repriced=False,
        case_cost_assumptions_modified=False,
        zero_fee_promotions_verified=False,
        production_fee_tier_verified=False,
        historical_fee_tier_verified=False,
        target_swap_tradability_established=False,
        target_execution_validated=False,
        independent_source_authentication_established=False,
        formal_conclusion_authorized=False,
        research_advancement_authorized=False,
        deployment_authorized=False,
        limitations=list(LIMITS),
    )


def render(r):
    text = "# Observed demo account fee quotes\n\n**Point-in-time cost inputs. DO_NOT_DEPLOY.**\n\n"
    text += f"Local capture timestamp: {r['created_at_utc']}. Account mode: {r['account_mode']}. Swap account-mode compatibility: {r['swap_account_mode_compatible']}. A returned rate does not establish tradability.\n\n"
    text += "| Instrument | Fee group | Status | Signed maker fraction | Signed taker fraction | Maker cost (bps/fill) | Taker cost (bps/fill) |\n|---|---|---|---:|---:|---:|---:|\n"
    for p in r["products"]:
        text += (
            "| "
            + " | ".join(
                "WITHHELD" if p[k] is None else str(p[k])
                for k in (
                    "instId",
                    "groupId",
                    "status",
                    "maker_signed_fraction",
                    "taker_signed_fraction",
                    "maker_cost_bps",
                    "taker_cost_bps",
                )
            )
            + " |\n"
        )
    text += "\nNegative provider rates are commissions; positive provider rates are rebates. The cost columns reverse that sign. Values are matched through the instrument metadata groupId, without legacy-field substitution.\n\n## Equal-notional, same-venue two-fill fee stencil\n\nFees only: spreads, arrival effects, funding, borrow and other-venue hedge fees are excluded. Maker classification is assumed for maker rows.\n\n| Instrument | Taker + taker (bps) | Maker + taker (bps) | Maker + maker (bps) |\n|---|---:|---:|---:|\n"
    for p in r["products"]:
        s = p["equal_notional_two_fill_fee_bps"]
        values = (
            ["WITHHELD"] * 3
            if s is None
            else [s[k] for k in ("taker_taker", "maker_taker", "maker_maker")]
        )
        text += "| " + " | ".join([p["instId"], *values]) + " |\n"
    text += (
        "\nThese rates support scoped planning for a future experiment. The snapshot does not reprice historical results, change any case or validate target fills. Refresh and bind the relevant quote before a future study.\n\n"
        + "\n".join("- " + v for v in LIMITS)
        + "\n"
    )
    return text, brief.html_document(text)


def write(packet, out):
    out = permitted(out)
    require(not out.exists())
    r = calculate(packet)
    out.mkdir(parents=True)
    core.save(out / "observations.json", packet)
    core.save(out / "result.json", r)
    md, page = render(r)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(page)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return r


def verify(out):
    out = permitted(out)
    names = {"observations.json", "result.json", "README.md", "report.html"}
    require(out.is_dir() and {p.name for p in out.iterdir()} == names | {"checksums.json"})
    require(
        all(
            p.is_file() and not p.is_symlink() and p.stat().st_size <= core.MAX_BYTES
            for p in out.iterdir()
        )
    )
    require(
        core.strict_json((out / "checksums.json").read_bytes())
        == {n: core.sha(out / n) for n in names}
    )
    packet = core.strict_json((out / "observations.json").read_bytes())
    require(core.sha(out / "observations.json") == PACKET_SHA256)
    r = calculate(packet)
    require(core.strict_json((out / "result.json").read_bytes()) == r)
    md, page = render(r)
    require((out / "README.md").read_text() == md and (out / "report.html").read_text() == page)
    return r


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("export", "verify", "audit-private"))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--private-root", type=Path)
    a = p.parse_args(argv)
    try:
        if a.mode == "verify":
            require(a.private_root is None)
            verify(a.out)
        else:
            require(a.private_root is not None)
            packet = extract(a.private_root)
            if a.mode == "export":
                write(packet, a.out)
            else:
                verify(a.out)
                require(core.strict_json((a.out / "observations.json").read_bytes()) == packet)
        print("VERIFIED_FEE_SNAPSHOT; no execution or historical-cost clearance.")
        return 0
    except Exception:
        print(
            "BLOCKED_ACCOUNT_FEES: the fixed source, instrument group or report did not verify; private details suppressed."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Offline normalized L2 replay. No feed connections, collection or orders."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from research.marketdata.l2 import L2Book, MAX_LINE_BYTES, decode, require

DEMO = Path(__file__).with_name("examples") / "l2-synthetic.jsonl"
MAX_REPLAY_EVENTS = 1000


def replay(stream, *, venue, instrument, clock_id):
    book = L2Book(venue, instrument, clock_id)
    rows, counts = [], {"APPLIED": 0, "DUPLICATE": 0, "REJECTED": 0}
    for index in range(MAX_REPLAY_EVENTS + 1):
        raw = stream.readline(MAX_LINE_BYTES + 1)
        if not raw:
            break
        require(index < MAX_REPLAY_EVENTS)
        event = decode(raw)
        receipt = book.apply(event)
        counts[receipt.status] += 1
        row = {"record_1based": index + 1, **asdict(receipt), "book": None}
        if not receipt.snapshot_required:
            view = book.view(cutoff_ns=receipt.available_ns + 1, max_age_ns=2**63 - 1)
            require(view is not None)
            values = {}
            for n in (1, 5, 10):
                value = view.imbalance(n)
                values[str(n)] = (
                    None if value is None else [str(value.numerator), str(value.denominator)]
                )
            row["book"] = dict(
                best_bid=str(view.bids[0][0]),
                best_ask=str(view.asks[0][0]),
                bid_levels=len(view.bids),
                ask_levels=len(view.asks),
                exact_top_n_imbalance=values,
            )
        rows.append(row)
    require(rows)
    return dict(
        kind="NORMALIZED_L2_RECONSTRUCTION_ONLY_V1",
        counts=counts,
        events=rows,
        native_feed_decoder_implemented=False,
        units_independently_verified=False,
        clocks_qualified=False,
        new_market_observations=0,
        account_actions=0,
        execution_calibrated=False,
        deployment_authorized=False,
        limits="Declared normalized BTC sizes and common local clock only. No native snapshot bridge, checksum, contract conversion, capture completeness, historical as-of service, queue position or execution claims. Replay views use each record's admission plus 1 ns, not observed live decisions. Null top-N imbalance means insufficient retained depth. All rejections remain.",
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true")
    group.add_argument("--input", type=Path)
    parser.add_argument("--venue")
    parser.add_argument("--instrument")
    parser.add_argument("--clock-id")
    args = parser.parse_args(argv)
    try:
        if args.demo:
            require(not any((args.venue, args.instrument, args.clock_id)))
            source, venue, instrument, clock = (
                DEMO,
                "synthetic-okx",
                "BTC-USDT-SWAP",
                "fixture-clock",
            )
        else:
            require(all((args.venue, args.instrument, args.clock_id)))
            source, venue, instrument, clock = (
                args.input,
                args.venue,
                args.instrument,
                args.clock_id,
            )
        require(source.is_file() and not source.is_symlink())
        with source.open("rb") as stream:
            result = replay(stream, venue=venue, instrument=instrument, clock_id=clock)
        result["synthetic_demo"] = args.demo
        print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
        return 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        ArithmeticError,
        RecursionError,
        UnicodeError,
    ):
        print("BLOCKED_L2_REPLAY: input, identity, budget or reconstruction did not verify.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

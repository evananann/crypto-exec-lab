"""Sparse, strictly-before native-clock quote sampling for a separate price study."""

from collections import Counter
from datetime import date, datetime, timezone
import gzip
import hashlib
import heapq
import json
import math
from pathlib import Path
import tarfile
import zipfile

import numpy as np

from research.autolab.native_book_inspection import BudgetReader
from research.autolab.qualification import digest
from research.autolab.reversal_depth import save

ROOT = Path(__file__).resolve().parents[2]
DESIGN = ROOT / "research/historical/native_forecast_design_v1.json"
DESIGN_SHA256 = "d3dc87254c1b99147de5b63991af6f64ac30d49291e3d6f7868632435b4dcc79"
DESIGN_COMMIT = "4331d79ae0c861e88168ecc8d336d4f5f73f447a"
DTYPE = np.dtype(
    [
        ("query_ms", "<i8"),
        ("event_ms", "<i8"),
        ("line", "<i8"),
        ("bid", "<f8"),
        ("ask", "<f8"),
        ("state", "u1"),
    ]
)


def design():
    if digest(DESIGN) != DESIGN_SHA256:
        raise ValueError("price-study precommitted design changed")
    return json.loads(DESIGN.read_bytes())


class Book:
    """Unit-scale-invariant price state; invalid books wait for a fresh snapshot."""

    def __init__(self):
        self.levels = {"bids": {}, "asks": {}}
        self.heaps = {"bids": [], "asks": []}
        self.valid = False
        self.issues = Counter()

    def apply(self, row):
        snapshot = row["action"] == "snapshot"
        if snapshot:
            self.levels = {"bids": {}, "asks": {}}
            self.heaps = {"bids": [], "asks": []}
        elif not self.valid:
            self.issues["updates_while_invalid"] += 1
            return
        for side in ("bids", "asks"):
            values, heap = self.levels[side], self.heaps[side]
            for text_price, text_size, _ in row[side]:
                price, size = float(text_price), float(text_size)
                if not math.isfinite(price) or price <= 0 or not math.isfinite(size) or size < 0:
                    raise ValueError("invalid native level during price-state replay")
                if size == 0:
                    if price not in values:
                        self.issues["zero_deletions_not_in_current_state"] += 1
                    values.pop(price, None)
                else:
                    if price not in values:
                        heapq.heappush(heap, -price if side == "bids" else price)
                    values[price] = size
            if len(heap) > 4 * len(values) + 1024:
                heap[:] = [-p if side == "bids" else p for p in values]
                heapq.heapify(heap)
        self.valid = all(0 < len(v) <= 400 for v in self.levels.values())
        if self.valid:
            bid, ask = self.top()
            self.valid = bid <= ask
        if not self.valid:
            self.issues["invalid_state_transitions"] += 1

    def top(self):
        prices = []
        for side in ("bids", "asks"):
            heap = self.heaps[side]
            while heap and (-heap[0] if side == "bids" else heap[0]) not in self.levels[side]:
                heapq.heappop(heap)
            if not heap:
                raise ValueError("missing native price state")
            prices.append(-heap[0] if side == "bids" else heap[0])
        return prices


class Sampler:
    def __init__(self, queries):
        queries = np.asarray(queries, dtype=np.int64)
        if len(queries) == 0 or np.any(np.diff(queries) <= 0):
            raise ValueError("nonempty strictly increasing query grid required")
        self.data = np.zeros(len(queries), dtype=DTYPE)
        self.data["query_ms"] = queries
        self.i = 0
        self.last = None

    def before(self, stamp):
        while self.i < len(self.data) and self.data["query_ms"][self.i] <= stamp:
            if self.last is not None:
                when, line, bid, ask, state = self.last
                if when >= self.data["query_ms"][self.i]:
                    raise ValueError("same-timestamp lookahead in native sampler")
                self.data[self.i] = (self.data["query_ms"][self.i], when, line, bid, ask, state)
            self.i += 1

    def update(self, stamp, line, bid, ask, state):
        if self.last is not None and stamp < self.last[0]:
            raise ValueError("native event time regressed; do not sort")
        self.last = (stamp, line, bid, ask, state)

    # Queries after the last recorded row remain missing, even within the freshness cap.


def sample_okx(stream, queries):
    sampler, book = Sampler(queries), Book()
    count = byte_count = 0
    content = hashlib.sha256()
    for count, raw in enumerate(stream, 1):
        if count > 20_000_000 or len(raw) > 2_000_000:
            raise ValueError("native replay budget exceeded")
        content.update(raw)
        byte_count += len(raw)
        row = json.loads(raw)
        if row["instId"] != "BTC-USDT-SWAP" or row["action"] not in ("snapshot", "update"):
            raise ValueError("wrong native record profile")
        stamp = int(row["ts"])
        sampler.before(stamp)
        book.apply(row)
        bid, ask = book.top() if book.valid else (0.0, 0.0)
        sampler.update(stamp, count, bid, ask, 1 if book.valid else 2)
        if count % 1_000_000 == 0:
            print("okx native rows sampled", count, flush=True)
    return sampler.data, {
        "records": count,
        "member_bytes": byte_count,
        "member_sha256": content.hexdigest(),
        "book_issues": dict(book.issues),
    }


def sample_binance(stream, queries):
    from research.autolab.binance_quote_inspection import HEADER

    sampler = Sampler(queries)
    content = hashlib.sha256()
    raw = stream.readline(4097)
    content.update(raw)
    byte_count = len(raw)
    if raw.decode("utf-8-sig").strip().split(",") != HEADER:
        raise ValueError("wrong Binance quote header")
    count = 0
    for count, raw in enumerate(stream, 1):
        if count > 20_000_000 or len(raw) > 4096:
            raise ValueError("native replay budget exceeded")
        content.update(raw)
        byte_count += len(raw)
        fields = raw.decode("ascii").strip().split(",")
        if len(fields) != 7:
            raise ValueError("native quote schema changed")
        stamp = int(fields[6])
        bid, ask = float(fields[1]), float(fields[3])
        if not (math.isfinite(bid) and math.isfinite(ask) and 0 < bid <= ask):
            raise ValueError("invalid native quote")
        sampler.before(stamp)
        sampler.update(stamp, count + 1, bid, ask, 1)
        if count % 2_000_000 == 0:
            print("binance native rows sampled", count, flush=True)
    return sampler.data, {
        "records": count,
        "member_bytes": byte_count,
        "member_sha256": content.hexdigest(),
    }


def query_grids(spec):
    day = date.fromisoformat(spec["data_day_utc"])
    start = int(datetime.combine(day, datetime.min.time(), timezone.utc).timestamp() * 1000)
    times = np.arange(start, start + 86_400_000, spec["grid_ms"], dtype=np.int64)
    local = np.unique(
        np.concatenate(
            [times, *[times - b for b in spec["lookbacks_ms"]], times + spec["target_horizon_ms"]]
        )
    )
    leader = np.unique(
        np.concatenate(
            [
                times - lag - back
                for lag in spec["binance_information_lags_ms"]
                for back in (0, *spec["lookbacks_ms"])
            ]
        )
    )
    return times, {"okx": local, "binance": leader}


def sample_archives(source, out):
    spec = design()
    _, grids = query_grids(spec)
    out.mkdir(parents=True, exist_ok=False)
    receipts = {}
    for venue in ("okx", "binance"):
        item = spec["archives"][venue]
        path = source / item["filename"]
        if digest(path) != item["sha256"]:
            raise ValueError("precommitted archive hash differs")
        expected_file = (
            ROOT / "reports/run_review_20261130" / f"native-{venue}-2023-inspection.json"
        )
        previous = json.loads(expected_file.read_bytes())
        expected = previous["inspection"]
        if venue == "okx":
            with gzip.open(path, "rb") as decoded:
                budget = BudgetReader(decoded)
                with tarfile.open(fileobj=budget, mode="r|") as archive:
                    members = 0
                    for member in archive:
                        members += 1
                        if (
                            members != 1
                            or not member.isfile()
                            or member.name != path.name.removesuffix(".tar.gz") + ".data"
                        ):
                            raise ValueError("wrong bounded native member")
                        with archive.extractfile(member) as stream:
                            data, audit = sample_okx(stream, grids[venue])
                while budget.read(1024 * 1024):
                    pass
        else:
            with zipfile.ZipFile(path) as archive:
                members = archive.infolist()
                if (
                    len(members) != 1
                    or members[0].filename != path.name.removesuffix(".zip") + ".csv"
                ):
                    raise ValueError("wrong bounded native member")
                with archive.open(members[0]) as stream:
                    data, audit = sample_binance(stream, grids[venue])
        if (
            audit["records"] != item["records"]
            or audit["member_sha256"] != expected["native_member_sha256"]
            or audit["member_bytes"] != expected["native_member_bytes"]
            or digest(path) != item["sha256"]
        ):
            raise ValueError("complete native member identity differs")
        destination = out / (venue + ".npz")
        with destination.open("xb") as stream:
            np.savez_compressed(stream, samples=data)
        receipts[venue] = {
            "source_archive_sha256": item["sha256"],
            "source_inspection_sha256": digest(expected_file),
            "sample_file_sha256": digest(destination),
            "sample_content_sha256": hashlib.sha256(data.tobytes()).hexdigest(),
            "query_count": len(data),
            "sample_valid_count": int(np.sum(data["state"] == 1)),
            "audit": audit,
        }
        print(venue, "completed native sampling", flush=True)
    result = {
        "design_sha256": DESIGN_SHA256,
        "design_precommit": DESIGN_COMMIT,
        "implementation_sha256": digest(Path(__file__)),
        "venues": receipts,
        "scope": "As-reported native event clocks only; strict-before queries; no quantity conversion or execution.",
    }
    save(out / "sampling.json", result)
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sample_archives(args.source, args.out)

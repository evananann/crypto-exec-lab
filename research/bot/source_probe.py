"""Outcome-free official public metadata capability check; no fallback routes."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from research.roadmap.public_instruments import fetch


def probe():
    def one(venue):
        try:
            fetch(venue)
            return venue, dict(available=True)
        except (RuntimeError, ValueError, OSError):
            return venue, dict(available=False, reason="OFFICIAL_PUBLIC_METADATA_UNAVAILABLE")

    with ThreadPoolExecutor(max_workers=2) as pool:
        sources = dict(pool.map(one, ("binance", "okx")))
    return dict(
        status="PUBLIC_METADATA_REACHABLE"
        if all(s["available"] for s in sources.values())
        else "SOURCE_HOST_NOT_READY",
        sources=sources,
        outcomes_computed=0,
        models_fitted=False,
        scope="Connectivity only; no WebSocket, data-quality, host-uptime or scientific qualification guarantee.",
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    result = probe()
    with args.out.open("x") as file:
        json.dump(result, file, indent=2)
    print(json.dumps(result))

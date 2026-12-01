"""Invented, causal-order fixtures for pipeline demonstration, not market evidence."""

import csv
import json
from pathlib import Path
from random import Random

from research.bot.core import FORECAST_FIELDS, COST_FIELDS

ROOT = Path(__file__).parent
rng = Random(7)
start = 1_000_000
n = 40
meta = dict(
    schema_version=1,
    evidence_kind="synthetic",
    clock="synthetic_time_ms",
    instrument="SYNTHETIC-BTC/USDT",
    calendar=dict(start_ms=start, end_ms=start + n * 1000, grid_ms=1000),
    data_end_ms=start + n * 1000 + 5000,
    limitations=["Invented values test protocol and accounting mechanics; no market observations."],
)
forecast = dict(
    meta, family="forecast_information_value", model_training_end_ms=start - 1000, horizon_ms=5000
)
quotes = dict(meta, family="execution_cost_feasibility", quantity_unit="base_asset")
for name, value in [("synthetic_forecasts", forecast), ("synthetic_quotes", quotes)]:
    (ROOT / (name + ".json")).write_text(json.dumps(value, indent=2) + "\n")
with (ROOT / "synthetic_forecasts.csv").open("w", newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(FORECAST_FIELDS)
    for i in range(n):
        t = start + i * 1000
        known_state = (i % 5) - 2
        prediction = 0.6 * known_state  # fixed before the future target noise is drawn
        target = known_state + rng.uniform(-0.25, 0.25)
        writer.writerow([f"synthetic-{i}", t, 1, "", t - 1, 0, prediction, round(target, 8)])
with (ROOT / "synthetic_quotes.csv").open("w", newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(COST_FIELDS)
    for i in range(n):
        t = start + i * 1000
        sign = 1 if i % 2 == 0 else -1
        future = 100.01 + sign * (0.15 if i % 4 < 2 else -0.10)
        writer.writerow(
            [
                f"synthetic-{i}",
                t,
                1,
                "",
                t - 1,
                t + 49,
                "100",
                "100.02",
                ".01",
                ".01",
                t + 999,
                f"{future - 0.01:.2f}",
                f"{future + 0.01:.2f}",
                ".01",
                ".01",
                "buy" if sign == 1 else "sell",
            ]
        )

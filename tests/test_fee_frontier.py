"""Commission denominators, signed budgets, fixed cohorts and read-only delivery."""

from copy import deepcopy
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from research.bot import core, fee_frontier as frontier
from research.bot.server import handler


def phase(gross=10000, factor=3):
    cells = {}
    for delay in frontier.DELAYS:
        for fee in frontier.FEES:
            value = gross - factor * fee
            cells[f"{delay}/{fee}"] = dict(
                occupied_days=1,
                equal_day_mean={frontier.METRIC: value},
                daily_values={"synthetic": {frontier.METRIC: value}},
            )
    return dict(occupied_days=1, cells=cells)


class FeeFrontierTests(unittest.TestCase):
    def test_exit_fees_are_not_forced_to_equal_entry_fees(self):
        # Buy at 100, sell at 200: entry-normalized gross is 10000 bps;
        # total commission exposure is 1 + 200/100 = 3, not 2.
        curve = frontier.phase_curves(phase())[0]
        self.assertEqual(curve["commission_exposure_factor"], 3)
        self.assertAlmostEqual(curve["break_even_fee_bps_per_fill"], 10000 / 3)
        r = frontier.scenario(curve, 5, 100)
        self.assertEqual(r["conditional_mean_net_bps"], 9885)
        self.assertEqual(r["fee_budget_bps_per_fill"], 3300)
        # Sell at 200, cover at 100: exposure is 1 + 100/200 = 1.5.
        short = frontier.phase_curves(phase(5000, 1.5))[0]
        self.assertEqual(frontier.scenario(short, 10)["conditional_mean_net_bps"], 4985)

    def test_negative_and_zero_fee_budgets_are_not_clipped_or_promoted(self):
        curve = frontier.phase_curves(phase(1, 2))[0]
        r = frontier.scenario(curve, 0, 3)
        self.assertEqual(r["fee_budget_bps_per_fill"], -1)
        self.assertFalse(r["above_zero_on_recorded_common_set"])
        self.assertFalse(frontier.scenario(curve, 0.5)["above_zero_on_recorded_common_set"])
        negative = frontier.phase_curves(phase(-1, 2))[0]
        self.assertEqual(negative["break_even_fee_bps_per_fill"], -0.5)

    def test_all_original_fee_cells_and_common_dates_must_reconcile(self):
        original = phase()
        cases = []
        p = deepcopy(original)
        del p["cells"]["25/3"]
        cases.append(p)
        p = deepcopy(original)
        p["cells"]["50/5"]["equal_day_mean"][frontier.METRIC] += 1
        cases.append(p)
        p = deepcopy(original)
        p["cells"]["50/1"]["daily_values"] = {"different": {frontier.METRIC: 1}}
        cases.append(p)
        p = deepcopy(original)
        p["cells"]["50/1"]["occupied_days"] = 2
        cases.append(p)
        p = deepcopy(original)
        p["cells"]["0/0"]["equal_day_mean"][frontier.METRIC] = float("nan")
        cases.append(p)
        cases.append(phase(1, -2))
        for p in cases:
            with self.subTest(case=cases.index(p)), self.assertRaises(ValueError):
                frontier.phase_curves(p)

    def test_invalid_settings_never_produce_a_scenario(self):
        curve = frontier.phase_curves(phase())[0]
        for fee, extra in (
            (True, 0),
            (-1, 0),
            (float("nan"), 0),
            (float("inf"), 0),
            (1001, 0),
            (0, -1),
            (0, 10001),
            (0, float("nan")),
        ):
            with (
                self.subTest(fee=fee, extra=extra),
                self.assertRaises((ValueError, core.StudyError)),
            ):
                frontier.scenario(curve, fee, extra)

    def test_published_all_phases_match_original_cells_and_remain_conditional(self):
        r = frontier.published()
        self.assertEqual(set(r["phases"]), {"development", "holdout", "full"})
        p = r["phases"]["full"]
        self.assertEqual(
            (
                p["available_slots"],
                p["planned_slots"],
                p["observed_dates"],
                p["overlapping_signals"],
            ),
            (22, 56, 21, 11441),
        )
        curve = next(c for c in p["curves"] if c["delay_ms"] == 50)
        self.assertAlmostEqual(curve["break_even_fee_bps_per_fill"], 0.13018174194693205)
        self.assertNotEqual(curve["commission_exposure_factor"], 2)
        for p in r["phases"].values():
            self.assertEqual(len(p["curves"]), 6)
            for c in p["curves"]:
                for cell in c["original_fixed_cells"]:
                    self.assertAlmostEqual(
                        frontier.scenario(c, cell["fee_bps_per_fill"])["conditional_mean_net_bps"],
                        cell["mean_net_bps"],
                        places=10,
                    )
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")
        self.assertFalse(r["deployment_authorized"])
        self.assertFalse(r["statistical_inference_performed"])
        self.assertEqual(r["new_observations"], 0)

    def test_source_tampering_blocks_before_reproduction(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "checksums.json").write_text('{"analysis.json":"wrong"}')
            (folder / "analysis.json").write_text("{}")
            with (
                patch.object(frontier, "SOURCE", folder),
                patch(
                    "research.autolab.controller.latency_reproduction",
                    side_effect=AssertionError("reproduced altered input"),
                ),
            ):
                with self.assertRaises(ValueError):
                    frontier.published()

    def test_local_endpoint_is_read_only_and_hides_failed_verification(self):
        with tempfile.TemporaryDirectory() as temp:
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(Path(temp) / "store"))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/fee-frontier"
                with urlopen(url, timeout=10) as response:
                    self.assertEqual(json.load(response)["decision"], "DO_NOT_DEPLOY")
                with patch.object(frontier, "published", side_effect=ValueError("changed")):
                    with self.assertRaises(HTTPError) as error:
                        urlopen(url, timeout=10)
                    self.assertEqual(error.exception.code, 400)
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(url, headers={"Origin": "https://example.com"}), timeout=10)
                self.assertEqual(error.exception.code, 403)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

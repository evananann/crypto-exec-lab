"""Known-truth quote paths exercise units, timing and full-window witnesses."""

from copy import deepcopy
from fractions import Fraction
import unittest
from unittest.mock import patch

from research.bot import causal_microstructure as f

T = 1000000
C = (T - 1) * f.NS
L = C - 1000 * f.NS
CALENDAR = dict(start_ms=T, end_ms=T + 1, grid_ms=1)


def quote(stamp, pos, bid="100", ask="102", qb="2", qa="3", session="a", receive=None):
    return dict(
        available_ns=stamp,
        receive_ns=stamp - 1 if receive is None else receive,
        normalized_venue_position_1based=pos,
        session=session,
        bid=bid,
        ask=ask,
        bid_qty=qb,
        ask_qty=qa,
        segment_sha256="0" * 64,
        raw_line_1based=pos,
        uncompressed_byte_offset=pos * 100,
    )


def streams():
    rows = [
        quote(L - 1, 1),
        quote(L, 2, qb="4", qa="1"),
        quote(C - 1, 3, bid="101", ask="103", qb="5", qa="2"),
    ]
    return {
        v: dict(
            venue=v,
            instrument=i,
            market="perpetual",
            quantity_unit="BTC",
            clock_id="one-writer",
            quotes=deepcopy(rows),
        )
        for v, i in f.IDENTITIES.items()
    }


class AdapterTests(unittest.TestCase):
    def test_exact_hand_calculated_ofi_microprice_and_depth_normalization(self):
        r = f.extract(streams(), CALENDAR)[0]
        for role in ("local", "leader"):
            s = r[role]
            self.assertEqual(s["ofi_btc"], "10.000000")
            self.assertEqual(s["ofi_per_mean_side_depth"], f.base.rounded(Fraction(60, 17)))
            self.assertEqual(s["microprice_usdt"], f.base.rounded(Fraction(717, 7)))
            self.assertEqual(s["microprice_offset_bps"], f.base.rounded(Fraction(30000, 714)))
            self.assertEqual(s["imbalance"], "0.428571")
            self.assertEqual(s["momentum_bps"], "99.009901")
            self.assertEqual((s["window_quotes"], s["window_updates"]), (3, 2))
            self.assertEqual((s["boundary_position"], s["current_position"]), (1, 3))
            self.assertEqual((s["snapshot_status"], s["window_status"]), ("AVAILABLE", "AVAILABLE"))
        self.assertIsNone(r["feature_available_ns"])
        self.assertIsNone(r["forecast_available_ns"])

    def test_signed_downward_price_changes(self):
        data = streams()
        data["okx"]["quotes"].append(quote(C - 1, 4, bid="99", ask="101", qb="1", qa="4"))
        # Previous OFI is +10; bid deterioration removes 5, ask improvement adds -4.
        self.assertEqual(f.extract(data, CALENDAR)[0]["local"]["ofi_btc"], "1.000000")

    def test_window_includes_left_boundary_but_excludes_cutoff_and_decision(self):
        data = streams()
        expected = f.extract(data, CALENDAR)
        for stream in data.values():
            stream["quotes"].extend([quote(C, 4, qb="9999"), quote(T * f.NS, 5, qb="999999")])
        self.assertEqual(f.extract(data, CALENDAR), expected)
        self.assertEqual(expected[0]["local"]["window_updates"], 2)

    def test_earlier_writer_order_at_equal_timestamps_is_not_collapsed(self):
        data = streams()
        data["okx"]["quotes"] = [
            quote(L - 1, 1),
            quote(L, 2, bid="101", qb="5"),
            quote(L, 3, qb="3"),
        ]
        r = f.extract(data, CALENDAR)[0]["local"]
        self.assertEqual(r["ofi_btc"], "0.000000")
        self.assertEqual(r["window_updates"], 2)
        self.assertEqual(r["current_position"], 3)

    def test_future_quote_values_and_tape_extent_do_not_change_prefix(self):
        data = streams()
        expected = f.extract(data, CALENDAR)
        for venue in data:
            data[venue]["quotes"].append(quote(C + 1, 4, bid="NaN", qb="not-a-size"))
        self.assertEqual(f.extract(data, CALENDAR), expected)

    def test_missing_anchor_retains_snapshot_and_never_invents_zero_ofi(self):
        data = streams()
        data["okx"]["quotes"].pop(0)
        r = f.extract(data, CALENDAR)[0]
        self.assertEqual(r["local"]["snapshot_status"], "AVAILABLE")
        self.assertIn("NO_BOUNDARY_QUOTE", r["local"]["window_reason"])
        self.assertEqual(r["local"]["ofi_btc"], "")
        self.assertEqual(r["leader"]["window_status"], "AVAILABLE")

    def test_quiet_window_has_explicit_minimum_history_rule(self):
        data = streams()
        data["okx"]["quotes"] = data["okx"]["quotes"][:1]
        r = f.extract(data, CALENDAR)[0]["local"]
        self.assertEqual(r["snapshot_status"], "AVAILABLE")
        self.assertIn("NO_WINDOW_UPDATES", r["window_reason"])
        self.assertEqual(r["ofi_btc"], "")

    def test_empty_venue_retains_every_opportunity_and_other_venue(self):
        data = streams()
        data["okx"]["quotes"] = []
        rows = f.extract(data, dict(start_ms=T, end_ms=T + 4000, grid_ms=1000))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["leader"]["window_status"], "AVAILABLE")
        self.assertTrue(all("NO_PRIOR_QUOTE" in r["local"]["snapshot_reason"] for r in rows))
        self.assertEqual(rows[-1]["leader"]["snapshot_status"], "MISSING")

    def test_unknown_quantity_units_are_not_converted_or_zero_filled(self):
        data = streams()
        data["okx"]["quantity_unit"] = "UNKNOWN"
        r = f.extract(data, CALENDAR)[0]
        self.assertIn("UNKNOWN_QUANTITY_UNIT", r["local"]["snapshot_reason"])
        self.assertEqual(r["local"]["microprice_usdt"], "")
        self.assertEqual(r["local"]["ofi_btc"], "")
        self.assertEqual(r["leader"]["window_status"], "AVAILABLE")

    def test_connection_changes_inside_window_cannot_hide_behind_matching_endpoints(self):
        data = streams()
        data["okx"]["quotes"][1]["session"] = "different-connection"
        r = f.extract(data, CALENDAR)[0]["local"]
        self.assertEqual(r["snapshot_status"], "AVAILABLE")
        self.assertIn("CONNECTION_BOUNDARY", r["window_reason"])
        self.assertEqual(r["ofi_btc"], "")

    def test_known_normalized_position_gap_is_explicitly_unavailable(self):
        data = streams()
        data["okx"]["quotes"][2]["normalized_venue_position_1based"] = 4
        r = f.extract(data, CALENDAR)[0]["local"]
        self.assertIn("NORMALIZED_POSITION_GAP", r["window_reason"])
        self.assertEqual(r["snapshot_status"], "AVAILABLE")

    def test_stale_boundary_is_checked_at_nanosecond_precision(self):
        for offset, missing in [(0, False), (1, True)]:
            data = streams()
            data["okx"]["quotes"][0]["receive_ns"] = L - 2000 * f.NS - offset
            r = f.extract(data, CALENDAR)[0]["local"]
            self.assertEqual("STALE_BOUNDARY" in r["window_reason"], missing)

    def test_admission_cannot_refresh_an_old_interior_received_quote(self):
        data = streams()
        qs = data["okx"]["quotes"]
        qs[0]["receive_ns"] = L - 1999 * f.NS
        qs[1]["available_ns"] = L + 500 * f.NS
        qs[1]["receive_ns"] = qs[1]["available_ns"] - 2000 * f.NS - 1
        r = f.extract(data, CALENDAR)[0]["local"]
        self.assertEqual(r["snapshot_status"], "AVAILABLE")
        self.assertIn("STALE_RECEIPT_AT_ADMISSION", r["window_reason"])

    def test_observed_update_gap_is_not_silently_forward_filled(self):
        data = streams()
        data["okx"]["quotes"] = [
            quote(L - 2000 * f.NS, 1, receive=L - 2000 * f.NS),
            quote(C - 1, 2),
        ]
        r = f.extract(data, CALENDAR)[0]["local"]
        self.assertIn("OBSERVED_UPDATE_GAP", r["window_reason"])
        self.assertEqual(r["microprice_usdt"], "100.800000")

    def test_zero_depth_interior_and_current_have_separate_statuses(self):
        for index in (1, 2):
            data = streams()
            data["okx"]["quotes"][index].update(bid_qty="0", ask_qty="0")
            r = f.extract(data, CALENDAR)[0]["local"]
            self.assertIn("ZERO_TOP_DEPTH", r["window_reason"])
            self.assertEqual(r["ofi_btc"], "")
            self.assertEqual(r["snapshot_status"], "AVAILABLE" if index == 1 else "MISSING")

    def test_one_sided_depth_microprice_matches_boundary_and_stays_in_spread(self):
        data = streams()
        data["okx"]["quotes"][-1]["ask_qty"] = "0"
        r = f.extract(data, CALENDAR)[0]["local"]
        self.assertEqual(r["microprice_usdt"], r["ask_usdt"])
        self.assertEqual(r["imbalance"], "1.000000")

    def test_mixed_clocks_spot_identity_and_unknown_fields_fail_closed(self):
        for field, value in [
            ("clock_id", "another-clock"),
            ("market", "spot"),
            ("instrument", "ETH-USDT-SWAP"),
            ("extra", "target"),
        ]:
            data = streams()
            data["okx"][field] = value
            with self.assertRaises(ValueError):
                f.extract(data, CALENDAR)

    def test_unsorted_or_duplicate_source_positions_are_not_repaired(self):
        for field, value in [("available_ns", L - 2), ("normalized_venue_position_1based", 1)]:
            data = streams()
            data["okx"]["quotes"][-1][field] = value
            with self.assertRaises(ValueError):
                f.extract(data, CALENDAR)

    def test_malformed_selected_numeric_and_timestamps_fail_closed(self):
        for field, value in [
            ("bid", "NaN"),
            ("ask", "99"),
            ("bid_qty", "-1"),
            ("receive_ns", C),
            ("available_ns", True),
        ]:
            data = streams()
            data["okx"]["quotes"][-1][field] = value
            with self.assertRaises((ValueError, ArithmeticError)):
                f.extract(data, CALENDAR)

    def test_oversized_window_is_missing_and_global_compute_budget_blocks(self):
        with patch.dict(f.RULE, maximum_window_quotes=2):
            r = f.extract(streams(), CALENDAR)[0]["local"]
        self.assertIn("WINDOW_QUOTE_LIMIT", r["window_reason"])
        self.assertEqual(r["snapshot_status"], "AVAILABLE")
        with patch.dict(f.RULE, maximum_total_window_quotes=1), self.assertRaises(ValueError):
            f.extract(streams(), CALENDAR)

    def test_no_target_forecast_or_delivery_can_enter_adapter_contract(self):
        data = streams()
        data["okx"]["quotes"][1]["target_bps"] = "100"
        with self.assertRaises(ValueError):
            f.extract(data, CALENDAR)

    def test_flat_schema_and_exact_rounding_are_stable(self):
        r = f.extract(streams(), CALENDAR)[0]
        self.assertEqual(set(f.flat(r)), set(f.FIELDS))
        self.assertLess(r["local"]["max_source_available_ns"], r["information_cutoff_ns"])
        self.assertEqual(f.base.rounded(Fraction(1, 2 * 10**6)), "0.000000")
        self.assertEqual(f.base.rounded(Fraction(1, 2 * 10**6) + Fraction(1, 10**30)), "0.000001")

    def test_size_scaling_preserves_microprice_and_normalized_ofi(self):
        data = streams()
        before = f.extract(data, CALENDAR)[0]["local"]
        for q in data["okx"]["quotes"]:
            for name in ("bid_qty", "ask_qty"):
                q[name] = str(10 * int(q[name]))
        after = f.extract(data, CALENDAR)[0]["local"]
        self.assertEqual(after["ofi_btc"], "100.000000")
        for name in ("ofi_per_mean_side_depth", "microprice_usdt", "imbalance"):
            self.assertEqual(after[name], before[name])

    def test_existing_momentum_and_imbalance_match_on_identical_witnesses(self):
        data = streams()
        selected = {}
        for role, venue in [("local", "okx"), ("leader", "binance")]:
            selected[role + "_current"] = data[venue]["quotes"][-1]
            selected[role + "_lookback"] = data[venue]["quotes"][0]
        old = f.base.feature_row(T, selected)
        new = f.extract(data, CALENDAR)[0]
        self.assertEqual(old["local_imbalance"], new["local"]["imbalance"])
        for role in ("local", "leader"):
            self.assertEqual(old[role + "_momentum_bps"], new[role]["momentum_bps"])


if __name__ == "__main__":
    unittest.main()

"""Instrument identity, fee signs and withheld planning inputs use offline fixtures."""

from contextlib import redirect_stdout
from copy import deepcopy
from decimal import localcontext
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.bot import core, account_fees as a


def packet():
    return core.strict_json((a.PUBLICATION / "observations.json").read_bytes())


class FeeMappingTests(unittest.TestCase):
    def test_current_group_quotes_and_equal_notional_role_costs(self):
        p = packet()
        spot = a.instrument_fee(p, "spot")
        swap = a.instrument_fee(p, "swap")
        self.assertEqual((spot["groupId"], swap["groupId"]), ("12", "4"))
        self.assertEqual((spot["maker_cost_bps"], spot["taker_cost_bps"]), ("10", "20"))
        self.assertEqual((swap["maker_cost_bps"], swap["taker_cost_bps"]), ("2", "5"))
        self.assertEqual(
            spot["equal_notional_two_fill_fee_bps"],
            dict(taker_taker="40", maker_taker="30", maker_maker="20"),
        )
        self.assertEqual(
            swap["equal_notional_two_fill_fee_bps"],
            dict(taker_taker="10", maker_taker="7", maker_maker="4"),
        )

    def test_rebate_sign_is_preserved_and_never_turned_into_a_charge(self):
        p = packet()
        p["lookups"]["swap_fee"]["data"][0]["feeGroup"][0]["maker"] = "0.0001"
        r = a.instrument_fee(p, "swap")
        self.assertEqual(r["maker_cost_bps"], "-1")
        self.assertEqual(
            r["equal_notional_two_fill_fee_bps"],
            dict(taker_taker="10", maker_taker="4", maker_maker="-2"),
        )
        self.assertEqual(a.cost_bps("0"), "0")

    def test_deprecated_fields_do_not_replace_a_missing_fee_group(self):
        p = packet()
        profile = p["lookups"]["swap_fee"]["data"][0]
        profile.update(
            feeGroup=None, makerU="-0.0002", takerU="-0.0005", maker="-0.0001", taker="-0.0001"
        )
        r = a.instrument_fee(p, "swap")
        self.assertEqual(r["status"], "WITHHELD_FEE_GROUP_IDENTITY")
        self.assertIsNone(r["equal_notional_two_fill_fee_bps"])

    def test_duplicate_unmatched_or_unknown_groups_withhold_both_roles(self):
        for change in ("duplicate", "unmatched", "missing_id", "missing_rate", "nan"):
            with self.subTest(change=change):
                p = packet()
                profile = p["lookups"]["spot_fee"]["data"][0]
                group = profile["feeGroup"][0]
                if change == "duplicate":
                    profile["feeGroup"].append(deepcopy(group))
                elif change == "unmatched":
                    group["groupId"] = "999"
                elif change == "missing_id":
                    group["groupId"] = None
                elif change == "missing_rate":
                    group["maker"] = None
                else:
                    group["taker"] = "NaN"
                r = a.instrument_fee(p, "spot")
                self.assertTrue(r["status"].startswith("WITHHELD_"))
                self.assertIsNone(r["maker_cost_bps"])
                self.assertIsNone(r["taker_cost_bps"])
                self.assertIsNone(r["equal_notional_two_fill_fee_bps"])

    def test_wrong_instrument_quote_settlement_or_contract_units_block(self):
        for market, key, value in (
            ("spot", "quoteCcy", "USDC"),
            ("spot", "baseCcy", "ETH"),
            ("swap", "settleCcy", "BTC"),
            ("swap", "ctType", "inverse"),
            ("swap", "ctValCcy", "USD"),
            ("swap", "instFamily", "ETH-USDT"),
        ):
            p = packet()
            p["lookups"][market + "_instrument"]["data"][0][key] = value
            r = a.instrument_fee(p, market)
            self.assertEqual(r["status"], "WITHHELD_INSTRUMENT_IDENTITY")
            self.assertIsNone(r["equal_notional_two_fill_fee_bps"])

    def test_error_and_ambiguous_data_remain_unavailable(self):
        for mode in ("api_error", "multiple_profiles", "missing_metadata"):
            p = packet()
            if mode == "api_error":
                p["lookups"]["swap_fee"].update(
                    status="CLIENT_ERROR", data=None, api_error_codes=["51000"]
                )
            elif mode == "multiple_profiles":
                p["lookups"]["swap_fee"]["data"] *= 2
            else:
                p["lookups"]["swap_instrument"]["data"] = []
            r = a.instrument_fee(p, "swap")
            self.assertTrue(r["status"].startswith("WITHHELD_"))
            self.assertIsNone(r["taker_cost_bps"])
            self.assertEqual(a.instrument_fee(p, "spot")["taker_cost_bps"], "20")

    def test_redaction_excludes_arbitrary_account_and_profile_fields(self):
        self.assertEqual(
            a.clean("account", [dict(acctLv="1", uid="PRIVATE_ACCOUNT", apiKey="PRIVATE_SECRET")]),
            [dict(acctLv="1")],
        )
        profile = dict(
            instType="SWAP",
            level="PRIVATE_LABEL",
            ts="1797386162606",
            feeGroup=[
                dict(groupId="4", maker="-0.0002", taker="-0.0005", private_field="PRIVATE_SECRET")
            ],
            uid="PRIVATE_ACCOUNT",
        )
        cleaned = core.encoded(a.clean("swap_fee", [profile])).decode()
        self.assertNotIn("PRIVATE_", cleaned)
        self.assertNotIn("makerU", cleaned)
        self.assertIsNone(a.clean("swap_fee", [profile])[0]["level"])

    def test_signed_basis_point_math_does_not_depend_on_global_precision(self):
        value = "-0.000123456789012345678901234567890123456789"
        with localcontext() as ctx:
            ctx.prec = 6
            self.assertEqual(a.cost_bps(value), "1.23456789012345678901234567890123456789")
            self.assertEqual(ctx.prec, 6)
        self.assertIsNone(a.safe_rate("NaN"))
        self.assertIsNone(a.safe_rate("Infinity"))
        self.assertIsNone(a.safe_rate(0.002))


class PublicationTests(unittest.TestCase):
    def test_fixed_snapshot_replays_without_trade_or_historical_authority(self):
        r = a.verify(a.PUBLICATION)
        self.assertEqual(r["account_mode"], "1")
        self.assertFalse(r["swap_account_mode_compatible"])
        self.assertTrue(r["all_group_quotes_available"])
        self.assertEqual(r["recorded_authenticated_get_successes"], 3)
        self.assertEqual(len(r["lookups"]), 5)
        self.assertIsNone(r["transport_requests_measured"])
        for field in (
            "orders_submitted",
            "account_mode_changed",
            "historical_results_repriced",
            "case_cost_assumptions_modified",
            "zero_fee_promotions_verified",
            "target_swap_tradability_established",
            "target_execution_validated",
            "independent_source_authentication_established",
            "formal_conclusion_authorized",
            "research_advancement_authorized",
            "deployment_authorized",
        ):
            self.assertFalse(r[field])
        self.assertEqual(r["decision"], "DO_NOT_DEPLOY")

    def test_reindexed_packet_or_result_changes_do_not_reproduce(self):
        with tempfile.TemporaryDirectory() as temporary:
            out = Path(temporary) / "copy"
            a.write(packet(), out)
            r = core.strict_json((out / "result.json").read_bytes())
            r["target_swap_tradability_established"] = True
            (out / "result.json").write_bytes(core.encoded(r))
            (out / "checksums.json").write_bytes(
                core.encoded(
                    {p.name: core.sha(p) for p in out.iterdir() if p.name != "checksums.json"}
                )
            )
            with self.assertRaises(ValueError):
                a.verify(out)
        p = packet()
        p["lookups"]["swap_fee"]["data"][0]["feeGroup"][0]["taker"] = "-0.0001"
        with self.assertRaises(ValueError):
            a.calculate(p)

    def test_cli_failure_does_not_echo_private_values(self):
        output = io.StringIO()
        with (
            redirect_stdout(output),
            patch.object(a, "extract", side_effect=RuntimeError("PRIVATE_CREDENTIAL")),
        ):
            self.assertEqual(
                a.main(["export", "--out", "unused", "--private-root", "private-directory"]), 2
            )
        self.assertNotIn("PRIVATE_", output.getvalue())
        self.assertNotIn("private-directory", output.getvalue())


class FeeSnapshotHTTPTests(unittest.TestCase):
    from tests.test_model_case import ModelCaseHTTPTests as Helpers

    setUp = Helpers.setUp
    get = Helpers.get
    post = Helpers.post

    def test_public_routes_are_offline_readonly_and_enforce_origin(self):
        from urllib.error import HTTPError
        from urllib.request import Request

        with patch.object(
            a.capture.FeeClient,
            "get",
            side_effect=AssertionError("Public replay must not call the account API"),
        ):
            result = self.get("/account-fees.json")
            self.assertEqual(result["products"][1]["taker_cost_bps"], "5")
            self.assertFalse(result["target_swap_tradability_established"])
            with self.opener.open(self.base + "/account-fees.html", timeout=20) as response:
                self.assertIn(b"Point-in-time", response.read())
                self.assertEqual(response.headers["Cache-Control"], "no-store")
        with self.assertRaises(HTTPError) as cm:
            self.opener.open(
                Request(
                    self.base + "/account-fees.json", headers={"Origin": "https://example.com"}
                ),
                timeout=20,
            )
        self.assertEqual(cm.exception.code, 403)
        cm.exception.close()
        with self.assertRaises(HTTPError) as cm:
            self.post("/account-fees.json", {})
        self.assertEqual(cm.exception.code, 404)
        cm.exception.close()

    def test_failed_report_blocks_without_exposing_private_details(self):
        from urllib.error import HTTPError

        with patch.object(a, "verify", side_effect=OSError("PRIVATE_ACCOUNT_DATA")):
            with self.assertRaises(HTTPError) as cm:
                self.get("/account-fees.json")
            self.assertEqual(cm.exception.code, 409)
            self.assertNotIn(b"PRIVATE_ACCOUNT_DATA", cm.exception.read())
            cm.exception.close()


if __name__ == "__main__":
    unittest.main()

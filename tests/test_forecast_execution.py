"""Economic invariants for the matched forecast-to-quote decision diagnostic."""

from base64 import b64encode
from contextlib import redirect_stdout
from copy import deepcopy
import csv
from decimal import Decimal
import io
from pathlib import Path
import shutil
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from research.bot import core, decisions, forecast_packet, server, forecast_execution as study


def csv_bytes(rows, fields):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def example_inputs(root, evidence="synthetic", excluded=False):
    """Invented nonoverlapping opportunities; both active policies lose after fees."""
    root = Path(root)
    root.mkdir(parents=True)
    forecasts, quotes = [], []
    for i in range(40):
        t = 1000000 + i * 10000
        target = 0 if i % 4 == 0 else (2 if i % 2 == 0 else -2)
        f = dict(
            zip(
                core.FORECAST_FIELDS,
                [
                    f"example-{i}",
                    str(t),
                    "1",
                    "",
                    str(t - 1),
                    str(-target / 2),
                    str(target * 0.6),
                    str(target),
                ],
            )
        )
        mid = Decimal(100000) * (1 + Decimal(target) / 10000)
        q = dict(
            zip(
                study.FIELDS,
                [
                    f"example-{i}",
                    str(t),
                    "AVAILABLE",
                    "",
                    str(t - 1),
                    "99999",
                    "100001",
                    str(t + 49),
                    "99999",
                    "100001",
                    ".01",
                    ".01",
                    str(t + 4999),
                    str(mid - 1),
                    str(mid + 1),
                    ".01",
                    ".01",
                ],
            )
        )
        if excluded and i == 0:
            f.update(eligible="0", exclusion_reason="missing_features")
            for key in core.FORECAST_FIELDS[4:]:
                f[key] = ""
            q.update(quote_status="EXCLUDED", missing_reason="missing_features")
            for key in study.FIELDS[4:]:
                q[key] = ""
        forecasts.append(f)
        quotes.append(q)
    meta = dict(
        schema_version=1,
        family=core.FAMILIES[0],
        evidence_kind=evidence,
        clock="synthetic_time_ms" if evidence == "synthetic" else "declared_receive_time_ms",
        instrument="SYNTHETIC-BTC/USDT" if evidence == "synthetic" else "BTC/USDT",
        calendar=dict(start_ms=1000000, end_ms=1400000, grid_ms=10000),
        data_end_ms=1405000,
        model_training_end_ms=999000,
        horizon_ms=5000,
        limitations=["Invented mechanical example, not market evidence."],
    )
    (root / "forecast.csv").write_bytes(csv_bytes(forecasts, core.FORECAST_FIELDS))
    core.save(root / "metadata.json", meta)
    protocol = decisions.prepare(
        "Does the candidate improve a forecast?",
        core.FAMILIES[0],
        "csv",
        dict(metric="mae", horizon_ms=5000),
        root / "forecast.csv",
        root / "metadata.json",
        None,
    )
    core.save(root / "protocol.json", protocol)
    decisions.run(root / "protocol.json", root / "run")
    packet = core.encoded(forecast_packet.export(root / "run"))
    quote_meta = dict(
        schema_version=1,
        forecast_csv_sha256=forecast_packet.digest((root / "forecast.csv").read_bytes()),
        instrument=meta["instrument"],
        clock=meta["clock"],
        evidence_kind=evidence,
        horizon_ms=5000,
        quantity_unit="base_asset",
    )
    plan = dict(
        schema_version=1,
        quantity_base="0.001",
        fee_bps_per_fill="5",
        threshold_bps="0.5",
        delay_ms=50,
        max_quote_age_ms=500,
    )
    return dict(
        packet=packet,
        quotes=csv_bytes(quotes, study.FIELDS),
        quote_metadata=core.encoded(quote_meta),
        plan=core.encoded(plan),
    )


def run(inputs):
    return study.analyze(
        inputs["packet"], inputs["quotes"], inputs["quote_metadata"], inputs["plan"]
    )


def change_quotes(inputs, mutate):
    result = dict(inputs)
    rows = list(csv.DictReader(io.StringIO(inputs["quotes"].decode())))
    mutate(rows)
    result["quotes"] = csv_bytes(rows, study.FIELDS)
    return result


def change_plan(inputs, **changes):
    p = core.strict_json(inputs["plan"])
    p.update(changes)
    return dict(inputs, plan=core.encoded(p))


class EconomicsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.inputs = example_inputs(self.root / "source")

    def test_better_forecast_and_incremental_utility_do_not_imply_profitable_execution(self):
        r = run(self.inputs)
        self.assertEqual(r["disposition"], "INCREMENTAL_BUT_NONPOSITIVE_VS_ABSTAIN")
        self.assertEqual((r["total_opportunities"], r["paired_known_utilities"]), (40, 40))
        self.assertAlmostEqual(r["mean_paired_incremental_bps"], 3.0)
        self.assertAlmostEqual(r["policies"]["candidate"]["mean_net_bps"], -6.14975)
        self.assertEqual(r["policies"]["do_nothing"]["mean_net_bps"], 0)
        self.assertEqual(r["policies"]["candidate"]["active_opportunities"], 30)
        for flag in (
            "statistical_inference_performed",
            "actual_fills_validated",
            "formal_conclusion_authorized",
            "research_advancement_authorized",
            "deployment_authorized",
            "account_actions_performed",
            "new_market_observations",
        ):
            self.assertFalse(r[flag])
        packet = forecast_packet.replay(self.inputs["packet"])
        self.assertLess(
            packet["evaluation"]["metrics"]["candidate"]["mae_bps"],
            packet["evaluation"]["metrics"]["baseline"]["mae_bps"],
        )
        self.assertEqual(r["original_forecast_verdict"], packet["conclusion"])

    def test_two_sided_fees_and_bid_ask_crossings_are_each_charged_once(self):
        r = run(self.inputs)
        long = r["opportunities"][2]["policies"]["candidate"]
        short = r["opportunities"][1]["policies"]["candidate"]
        self.assertAlmostEqual(long["gross_quote"], 0.018)
        self.assertAlmostEqual(long["fees_quote"], 0.10001)
        self.assertAlmostEqual(long["net_quote"], -0.08201)
        self.assertAlmostEqual(short["fees_quote"], 0.09999)
        self.assertAlmostEqual(short["net_quote"], -0.08199)
        self.assertAlmostEqual(long["gross_bps"] - long["fee_bps"], long["net_bps"])
        zero_cost = run(change_plan(self.inputs, fee_bps_per_fill="0"))
        self.assertEqual(zero_cost["disposition"], "POSITIVE_CONDITIONAL_QUOTED_VALUE_ONLY")
        self.assertFalse(zero_cost["deployment_authorized"])

    def test_same_actions_tie_and_threshold_can_abstain_without_outcome_selection(self):
        r = run(change_plan(self.inputs, threshold_bps="2"))
        self.assertEqual(r["disposition"], "NO_OBSERVED_INCREMENTAL_VALUE")
        self.assertEqual(r["mean_paired_incremental_bps"], 0)
        self.assertEqual(r["policies"]["candidate"]["active_opportunities"], 0)
        self.assertEqual(study.action(Decimal(".5"), Decimal(".5")), 1)
        self.assertEqual(study.action(Decimal("-.5"), Decimal(".5")), -1)

    def test_depth_shortfalls_are_unknown_and_withhold_full_paired_means(self):
        # A short uses entry bid and exit ask. No invented full fill or zero loss.
        for field in ("entry_bid_size", "exit_ask_size"):
            with self.subTest(field=field):
                inputs = change_quotes(self.inputs, lambda rows: rows[1].update({field: ".0009"}))
                r = run(inputs)
                self.assertEqual(r["disposition"], "INCOMPLETE_MATCHED_EVIDENCE")
                self.assertEqual(r["unknown_paired_utilities"], 1)
                self.assertIsNone(r["mean_paired_incremental_bps"])
                self.assertIsNone(r["policies"]["baseline"]["mean_net_bps"])
                self.assertIsNone(r["policies"]["candidate"]["mean_net_bps"])
                self.assertEqual(
                    r["opportunities"][1]["policies"]["candidate"]["status"],
                    "UNKNOWN_INSUFFICIENT_DEPTH",
                )
        exact = change_quotes(self.inputs, lambda rows: rows[1].update(exit_ask_size=".001"))
        self.assertTrue(run(exact)["complete_quote_evidence"])

    def test_missing_quotes_keep_actions_and_calendar_and_expose_abstention_coverage(self):
        def missing(rows, index):
            rows[index].update(quote_status="MISSING", missing_reason="capture_gap")
            for key in study.FIELDS[4:]:
                rows[index][key] = ""

        r = run(change_quotes(self.inputs, lambda rows: missing(rows, 1)))
        self.assertEqual(len(r["opportunities"]), 40)
        self.assertEqual(r["opportunities"][1]["policies"]["candidate"]["action"], -1)
        self.assertIsNone(r["mean_paired_incremental_bps"])
        r = run(change_quotes(self.inputs, lambda rows: missing(rows, 0)))
        self.assertEqual(r["paired_known_utilities"], 40)  # Two known zero abstentions.
        self.assertFalse(r["complete_quote_evidence"])
        self.assertEqual(r["disposition"], "INCOMPLETE_MATCHED_EVIDENCE")

    def test_horizon_is_decision_relative_and_future_quotes_are_blocked(self):
        # t + 5001 is before arrival + horizon, but after the declared label endpoint.
        inputs = change_quotes(
            self.inputs, lambda rows: rows[2].update(exit_quote_time_ms="1025001")
        )
        with self.assertRaises(core.StudyError):
            run(inputs)
        for key, value in (
            ("entry_quote_time_ms", "1020051"),
            ("decision_quote_time_ms", "1020001"),
        ):
            with self.assertRaises(core.StudyError):
                run(change_quotes(self.inputs, lambda rows: rows[2].update({key: value})))
        r = run(
            change_quotes(self.inputs, lambda rows: rows[2].update(entry_quote_time_ms="1019000"))
        )
        self.assertEqual(r["opportunities"][2]["status"], "UNKNOWN_STALE_QUOTES")
        self.assertIsNone(r["mean_paired_incremental_bps"])

    def test_instrument_clock_horizon_hash_and_target_mismatches_block(self):
        for key, value in (
            ("instrument", "ETH/USDT"),
            ("clock", "native_publisher_time_ms"),
            ("horizon_ms", 5050),
            ("evidence_kind", "user_supplied"),
            ("forecast_csv_sha256", "0" * 64),
            ("quantity_unit", "contracts"),
        ):
            with self.subTest(key=key), self.assertRaises(core.StudyError):
                meta = core.strict_json(self.inputs["quote_metadata"])
                meta[key] = value
                run(dict(self.inputs, quote_metadata=core.encoded(meta)))
        with self.assertRaises(core.StudyError):
            run(
                change_quotes(
                    self.inputs, lambda rows: rows[1].update(exit_bid="99990", exit_ask="99992")
                )
            )

    def test_duplicates_missing_reordered_extra_rows_and_crossed_books_block(self):
        def reorder(rows):
            rows[1], rows[2] = rows[2], rows[1]

        mutations = [
            lambda rows: rows.pop(),
            lambda rows: rows.append(rows[-1]),
            reorder,
            lambda rows: rows[1].update(opportunity_id=rows[0]["opportunity_id"]),
            lambda rows: rows[1].update(entry_bid="100002"),
            lambda rows: rows[1].update(entry_bid_size="-1"),
            lambda rows: rows[1].update(entry_bid="NaN"),
        ]
        for mutate in mutations:
            with self.subTest(mutate=mutate), self.assertRaises(core.StudyError):
                run(change_quotes(self.inputs, mutate))

    def test_contradictory_reused_quote_timestamp_is_not_a_matched_tape(self):
        # The first decision and second entry cannot claim different BBOs at one timestamp.
        def mutate(rows):
            rows[1].update(entry_quote_time_ms=rows[0]["decision_quote_time_ms"], entry_bid="99998")

        # Deliberately stale still cannot contradict the observed tape.
        with self.assertRaises(core.StudyError):
            run(change_quotes(self.inputs, mutate))

    def test_settings_reject_booleans_nonfinite_wrong_units_and_invalid_timing(self):
        for key, value in (
            ("schema_version", True),
            ("quantity_base", 1),
            ("quantity_base", "0"),
            ("fee_bps_per_fill", "-1"),
            ("fee_bps_per_fill", "NaN"),
            ("threshold_bps", "0"),
            ("delay_ms", True),
            ("delay_ms", 5000),
            ("max_quote_age_ms", 0),
            ("unknown", 1),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(core.StudyError):
                run(change_plan(self.inputs, **{key: value}))

    def test_original_exclusions_are_preserved_and_cannot_be_relabelled(self):
        inputs = example_inputs(self.root / "excluded", excluded=True)
        r = run(inputs)
        self.assertEqual(r["excluded_opportunities"], 1)
        self.assertEqual(r["total_opportunities"], 40)
        self.assertEqual(r["eligible_opportunities"], 39)
        self.assertEqual(r["disposition"], "INCOMPLETE_MATCHED_EVIDENCE")
        with self.assertRaises(core.StudyError):
            run(change_quotes(inputs, lambda rows: rows[0].update(missing_reason="different")))

    def test_packet_forgery_cannot_supply_selected_or_rewritten_forecasts(self):
        p = core.strict_json(self.inputs["packet"])
        p["expected"]["evaluation"]["metrics"]["candidate"]["mae_bps"] = 0
        with self.assertRaises(core.StudyError):
            run(dict(self.inputs, packet=core.encoded(p)))

    def test_saved_report_recomputes_after_original_sources_removed_and_rejects_reindexed_forgery(
        self,
    ):
        out = self.root / "report"
        r = study.write(self.inputs, out)
        shutil.rmtree(self.root / "source")
        relocated = self.root / "relocated"
        out.rename(relocated)
        self.assertEqual(study.verify(relocated), r)
        changed = deepcopy(r)
        changed["disposition"] = "POSITIVE_CONDITIONAL_QUOTED_VALUE_ONLY"
        (relocated / "result.json").write_bytes(core.encoded(changed))
        (relocated / "checksums.json").unlink()
        core.save(relocated / "checksums.json", {p.name: core.sha(p) for p in relocated.iterdir()})
        with self.assertRaises(core.StudyError):
            study.verify(relocated)

    def test_user_supplied_bytes_require_private_output_and_bound_inputs(self):
        inputs = example_inputs(self.root / "private", evidence="user_supplied")
        with self.assertRaises(ValueError):
            study.write(inputs, core.ROOT / "data/raw/should-never-be-created-private")
        self.assertFalse((core.ROOT / "data/raw/should-never-be-created-private").exists())
        self.assertEqual(run(inputs)["evidence_kind"], "user_supplied")
        self.assertEqual(study.write(inputs, self.root / "private-output"), run(inputs))
        for key in ("quotes", "quote_metadata", "plan"):
            with self.assertRaises(core.StudyError):
                run(dict(inputs, **{key: b""}))
        with self.assertRaises(core.StudyError):
            run(dict(inputs, quotes=b"x" * (study.MAX_QUOTES + 1)))

    def test_cli_run_verify_and_failure_keep_existing_files(self):
        argv = ["run"]
        for key, name in study.FILES.items():
            path = self.root / name
            path.write_bytes(self.inputs[key])
            argv.extend(["--" + key.replace("_", "-"), str(path)])
        out = self.root / "cli-output"
        argv.extend(["--out", str(out)])
        sink = io.StringIO()
        with redirect_stdout(sink):
            self.assertEqual(study.main(argv), 0)
            self.assertEqual(study.main(["verify", "--out", str(out)]), 0)
            self.assertEqual(study.main(argv), 2)
        self.assertNotIn(str(self.root), sink.getvalue())
        self.assertEqual(study.verify(out), run(self.inputs))

    def test_http_upload_validates_origin_bounds_and_does_not_create_store_jobs(self):
        store = self.root / "store"
        host = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(store))
        thread = Thread(target=host.serve_forever, daemon=True)
        thread.start()
        opener = build_opener(ProxyHandler({}))
        base = f"http://127.0.0.1:{host.server_port}"
        payload = {key + "_base64": b64encode(value).decode() for key, value in self.inputs.items()}

        def post(value, origin=None):
            headers = {"Content-Type": "application/json"}
            if origin:
                headers["Origin"] = origin
            return opener.open(Request(base + "/forecast-execution", core.encoded(value), headers))

        try:
            with post(payload) as response:
                value = core.strict_json(response.read())
                self.assertEqual(value["result"], run(self.inputs))
                self.assertIn("Matched forecast execution diagnostic", value["report_html"])
            for body, origin, code in (
                (payload, "https://example.com", 403),
                ({**payload, "quotes_base64": "!!"}, None, 400),
                ({**payload, "extra": 1}, None, 400),
                ({**payload, "plan_base64": "x" * 6000}, None, 400),
            ):
                with self.assertRaises(HTTPError) as error:
                    post(body, origin)
                self.assertEqual(error.exception.code, code)
            self.assertEqual(list(store.iterdir()), [])
        finally:
            host.shutdown()
            host.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()

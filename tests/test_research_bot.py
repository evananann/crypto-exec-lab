"""Research contracts, independent accounting examples and checked local delivery."""

import csv
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from research.bot import core
from research.bot.server import handler

EXAMPLES = Path(core.__file__).parent / "examples"
FORECAST = dict(metric="mae", horizon_ms=5000)
COST = dict(
    horizon_ms=1000,
    delay_ms=50,
    fee_bps_per_fill=5,
    quantity_base=0.001,
    max_quote_age_ms=2000,
    hurdle_bps=0,
)
QUESTIONS = ("Does Binance improve an OKX forecast?", "Does taker execution survive commissions?")


class ResearchBotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def prepare(self, cost=False, mutate=None):
        name = "synthetic_quotes" if cost else "synthetic_forecasts"
        data = self.root / "input.csv"
        with (EXAMPLES / (name + ".csv")).open() as stream:
            rows = list(csv.DictReader(stream))
        if mutate:
            mutate(rows)
        fields = core.COST_FIELDS if cost else core.FORECAST_FIELDS
        with data.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        meta = self.root / "metadata.json"
        meta.write_bytes((EXAMPLES / (name + ".json")).read_bytes())
        return core.prepare(
            QUESTIONS[cost], source="csv", params=COST if cost else FORECAST, data=data, meta=meta
        )

    def run_protocol(self, protocol):
        path = self.root / "protocol.json"
        core.save(path, protocol)
        return core.run(path, self.root / "run")

    def test_synthetic_forecast_retains_controls_and_metrics(self):
        p = self.prepare()
        result = self.run_protocol(p)
        self.assertEqual(result["eligible_opportunities"], 40)
        self.assertEqual(set(result["metrics"]), {"baseline", "candidate", "zero"})
        self.assertIn("mse_bps_squared", result["metrics"]["zero"])
        self.assertIn("SYNTHETIC", result["scope"])
        self.assertFalse(result["deployment_authorized"])
        self.assertFalse(result["statistical_inference_performed"])
        self.assertEqual(core.verify_completed(self.root / "run"), result)

    def test_published_forecast_retains_every_case_without_refitting(self):
        p = core.prepare(QUESTIONS[0], params=dict(metric="mse", horizon_ms=5000))
        with patch(
            "research.autolab.native_forecast.fit", side_effect=AssertionError("refit"), create=True
        ):
            result = self.run_protocol(p)
        self.assertEqual(len(result["cases"]), 12)
        self.assertEqual(len(result["blocked_dates"]), 1)
        self.assertFalse(result["aggregate_computed"])
        self.assertEqual(result["conclusion"], "INCONCLUSIVE_INCOMPLETE_REPLICATION")
        self.assertEqual(result["primary_metric"], "mse_bps_squared")

    def test_published_cost_reproduces_selected_cell(self):
        result = self.run_protocol(core.prepare(QUESTIONS[1], params=COST))
        self.assertEqual(len(result["all_predeclared_cases"]), 24)
        self.assertAlmostEqual(result["selected_case"]["mean_net_bps"], -9.73966721646677)
        self.assertEqual(result["conclusion"], "INCONCLUSIVE_DATA_SCOPE")

    def test_receipt_and_protocol_exist_before_evaluation(self):
        p = self.prepare()
        original = core.evaluate

        def check(protocol):
            self.assertTrue((self.root / "run/protocol.json").is_file())
            self.assertTrue((self.root / "run/started.json").is_file())
            return original(protocol)

        with patch.object(core, "evaluate", side_effect=check):
            self.run_protocol(p)

    def test_changed_source_is_blocked(self):
        p = self.prepare()
        with (self.root / "input.csv").open("a") as stream:
            stream.write("\n")
        self.assertEqual(self.run_protocol(p)["conclusion"], "BLOCKED_INTEGRITY")

    def test_changed_protocol_is_blocked(self):
        p = self.prepare()
        p["parameters"]["metric"] = "mse"
        p["invented_field"] = True
        self.assertEqual(self.run_protocol(p)["conclusion"], "BLOCKED_INTEGRITY")

    def test_corrupt_completed_result_is_not_reused(self):
        self.run_protocol(self.prepare())
        (self.root / "run/result.json").write_text("{}")
        with self.assertRaises(core.StudyError):
            core.verify_completed(self.root / "run")

    def test_bad_forecast_rows_fail_closed(self):
        cases = [
            lambda r: r[0].update(feature_cutoff_ms="99999999"),
            lambda r: r[1].update(opportunity_id=r[0]["opportunity_id"]),
            lambda r: r[1].update(decision_time_ms=r[0]["decision_time_ms"]),
            lambda r: r[0].update(target_bps="NaN"),
            lambda r: r.pop(),
            lambda r: r[0].update(eligible="true"),
        ]
        for mutate in cases:
            with self.subTest(mutate=mutate), tempfile.TemporaryDirectory() as folder:
                old = self.root
                self.root = Path(folder)
                try:
                    self.assertEqual(
                        self.run_protocol(self.prepare(mutate=mutate))["conclusion"],
                        "BLOCKED_DATA_QUALITY",
                    )
                finally:
                    self.root = old

    def test_explicit_exclusion_preserves_denominator(self):
        def exclude(rows):
            rows[0].update({k: "" for k in core.FORECAST_FIELDS[4:]})
            rows[0].update(eligible="0", exclusion_reason="source unavailable")

        result = self.run_protocol(self.prepare(mutate=exclude))
        self.assertEqual(result["total_opportunities"], 40)
        self.assertEqual(result["eligible_opportunities"], 39)
        self.assertEqual(result["conclusion"], "INCONCLUSIVE_INCOMPLETE_COVERAGE")

    def test_cost_long_short_cash_identity_independent_oracle(self):
        p = self.prepare(cost=True)
        rows = core.ledger(p)
        # A buy of .001 at 100, sold at 110: .010 gain, .000105 two-fill fees.
        # A short at 100, covered at 90: .010 gain, .000095 two-fill fees.
        for row in rows:
            row.update(entry_bid="99", entry_ask="100", exit_bid="110", exit_ask="111", side="buy")
        rows[1].update(entry_bid="100", entry_ask="101", exit_bid="89", exit_ask="90", side="sell")
        result = core.supplied_cost(p, rows)
        self.assertEqual(float(result["trades"][0]["net_after_specified_fees_quote"]), 0.009895)
        self.assertEqual(float(result["trades"][1]["net_after_specified_fees_quote"]), 0.009905)
        self.assertAlmostEqual(result["trades"][0]["net_bps"], 989.5)

    def test_insufficient_depth_is_unavailable_not_zero_return(self):
        p = self.prepare(cost=True)
        rows = core.ledger(p)
        for key in ("entry_bid_size", "entry_ask_size"):
            rows[0][key] = "0"
        result = core.supplied_cost(p, rows)
        self.assertEqual(len(result["trades"]), 39)
        self.assertEqual(
            result["unavailable_opportunities"][0]["reason"], "INSUFFICIENT_DISPLAYED_DEPTH"
        )
        self.assertEqual(result["conclusion"], "INCONCLUSIVE_INCOMPLETE_COVERAGE")

    def test_future_and_stale_quotes_and_crossed_book_rejected(self):
        for update in (
            {"entry_quote_time_ms": "999999999"},
            {"entry_quote_time_ms": "0"},
            {"entry_bid": "999999"},
        ):
            p = self.prepare(cost=True)
            rows = core.ledger(p)
            rows[0].update(update)
            with self.assertRaises(core.StudyError):
                core.supplied_cost(p, rows)

    def test_missing_data_and_partial_upload(self):
        p = core.prepare(QUESTIONS[0], source="csv", params=FORECAST)
        self.assertEqual(self.run_protocol(p)["conclusion"], "NEEDS_DATA")
        with self.assertRaises(core.StudyError):
            core.prepare(QUESTIONS[0], source="csv", params=FORECAST, data=Path("missing"))

    def test_unsupported_ambiguous_and_inconsistent_questions(self):
        for question in (
            "Can maker cancellation save money?",
            "Will Bitcoin rise?",
            "Does a forecast survive fees?",
            "Does a forecast earn profit?",
        ):
            with self.subTest(question=question), self.assertRaises(core.StudyError):
                core.prepare(question, params=FORECAST)
        with self.assertRaises(core.StudyError):
            core.prepare("Does a 1 hour forecast improve?", params=FORECAST)
        with self.assertRaises(core.StudyError):
            core.prepare(QUESTIONS[0], params=dict(metric="mae", horizon_ms=True))

    def test_strict_json_and_extreme_decimal(self):
        for raw in ('{"x":1,"x":2}', '{"x":NaN}'):
            with self.assertRaises(core.StudyError):
                core.strict_json(raw)
        for value in ("1e999999999", "NaN", "Infinity"):
            with self.assertRaises(core.StudyError):
                core.decimal(value)

    def test_reports_escape_untrusted_html(self):
        p = core.prepare(
            "Does a forecast improve? <script>alert(1)</script>", source="csv", params=FORECAST
        )
        self.run_protocol(p)
        html = (self.root / "run/report.html").read_text()
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;", html)


class ResearchBotHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.root))
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        self.base = "http://127.0.0.1:" + str(self.server.server_port)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, path, payload=None, origin=None):
        headers = {"Content-Type": "application/json"}
        if origin:
            headers["Origin"] = origin
        req = Request(
            self.base + path,
            data=None if payload is None else core.encoded(payload),
            headers=headers,
        )
        try:
            with urlopen(req, timeout=30) as response:
                return response.status, response.read()
        except HTTPError as error:
            return error.code, error.read()

    def payload(self):
        return dict(
            question=QUESTIONS[0],
            family=core.FAMILIES[0],
            source="csv",
            parameters=FORECAST,
            csv=(EXAMPLES / "synthetic_forecasts.csv").read_text(),
            metadata=json.loads((EXAMPLES / "synthetic_forecasts.json").read_text()),
        )

    def test_upload_prepare_run_and_checked_restart_reuse(self):
        status, body = self.request("/prepare", self.payload())
        self.assertEqual(status, 200, body)
        job = json.loads(body)["job_id"]
        self.assertFalse((self.root / job / "run").exists())
        status, body = self.request("/run", {"job_id": job})
        self.assertEqual(status, 200, body)
        first = json.loads(body)
        self.assertFalse(first["reused"])
        # Recreate the handler with the retained disk store, as after a process restart.
        self.server.RequestHandlerClass = handler(self.root)
        status, body = self.request("/run", {"job_id": job})
        self.assertEqual(status, 200, body)
        second = json.loads(body)
        self.assertTrue(second["reused"])
        self.assertEqual(first["result"], second["result"])
        self.assertEqual(self.request(first["report_url"])[0], 200)
        self.assertEqual(self.request(f"/runs/{job}/input.csv")[0], 404)
        (self.root / job / "run/result.json").write_text("{}")
        self.assertEqual(self.request("/run", {"job_id": job})[0], 400)

    def test_foreign_origin_and_partial_upload_are_rejected(self):
        self.assertEqual(self.request("/", origin="https://example.com")[0], 403)
        p = self.payload()
        p["metadata"] = None
        self.assertEqual(self.request("/prepare", p)[0], 400)
        p = self.payload()
        p["source"] = "published"
        self.assertEqual(self.request("/prepare", p)[0], 400)

    def test_interrupted_run_is_retained(self):
        _, body = self.request("/prepare", self.payload())
        job = json.loads(body)["job_id"]
        (self.root / job / "run").mkdir()
        status, body = self.request("/run", {"job_id": job})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["conclusion"], "INCOMPLETE_RUN")
        self.assertTrue((self.root / job / "run").is_dir())

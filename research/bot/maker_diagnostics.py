"""Bounded, redacted maker-input diagnostics without policy or economic evaluation."""

import argparse
import hashlib
from pathlib import Path

from research.bot import core, maker_case as case, maker_intake as intake

bridge = case.bridge
LIMIT = bridge.economic.LIMIT
MAX_ISSUES = 50
ERRORS = (core.StudyError, *bridge.causal.ERRORS)


class Inspector:
    def __init__(self):
        self.issues = []
        self.errors = self.warnings = 0
        self.complete = True
        self.missing_valuations = 0

    def add(self, path, code, action, severity="ERROR"):
        if severity == "ERROR":
            self.errors += 1
        else:
            self.warnings += 1
        if len(self.issues) < MAX_ISSUES:
            self.issues.append(dict(path=path, code=code, action=action, severity=severity))

    def shape(self, value, names, path):
        if not isinstance(value, dict):
            self.complete = False
            self.add(path, "OBJECT_REQUIRED", "Use the documented JSON object structure.")
            return False
        expected = set(names.split())
        missing = expected - set(value)
        for key in sorted(missing):
            self.add(
                path + "." + key,
                "MISSING_FIELD",
                "Supply this required field using the documented contract.",
            )
        if set(value) - expected:
            self.add(
                path,
                "UNEXPECTED_FIELDS",
                "Remove unsupported fields; native exports and supplied policy actions are not this input format.",
            )
        ok = not missing and not (set(value) - expected)
        if not ok:
            self.complete = False
        return ok

    def check(self, function, value, path, code, action):
        try:
            return True, function(value)
        except ERRORS:
            self.add(path, code, action)
            return False, None

    def quotes(self, value, clock, role):
        path = "$.quote_streams." + role
        errors_before_stream = self.errors
        if not self.shape(value, "venue instrument market clock_id quotes", path):
            return
        rows = value["quotes"]
        if not isinstance(rows, list) or len(rows) > 10000:
            self.add(
                path + ".quotes",
                "QUOTE_ARRAY_LIMIT",
                "Supply at most 10,000 quote records for this role.",
            )
            self.complete = False
            return
        seen, segments = set(), set()
        previous = None
        for index, q in enumerate(rows):
            p = f"{path}.quotes[{index}]"
            if not self.shape(
                q, "quote_id receive_time_ms segment_id sequence bid_usdt ask_usdt", p
            ):
                continue
            valid = True
            for key in ("quote_id", "segment_id"):
                ok, _ = self.check(
                    bridge.maker_lifecycle.identifier,
                    q[key],
                    p + "." + key,
                    "INVALID_IDENTIFIER",
                    "Use a bounded identifier accepted by the normalized contract.",
                )
                valid &= ok
            for key in ("receive_time_ms", "sequence"):
                ok, _ = self.check(
                    lambda v: bridge.economic.integer(v, high=2**63 - 1),
                    q[key],
                    p + "." + key,
                    "INVALID_INTEGER",
                    "Use a nonnegative integer, not a float, boolean or numeric string.",
                )
                valid &= ok
            numbers = {}
            for key in ("bid_usdt", "ask_usdt"):
                ok, value_ = self.check(
                    bridge.causal.decimal,
                    q[key],
                    p + "." + key,
                    "INVALID_QUOTE_DECIMAL",
                    "Use a finite fixed-point decimal string within the supported price bounds.",
                )
                valid &= ok
                numbers[key] = value_
            if not valid:
                self.complete = False
                continue
            if not 0 < numbers["bid_usdt"] < numbers["ask_usdt"]:
                self.add(
                    p,
                    "CROSSED_OR_NONPOSITIVE_QUOTE",
                    "Require positive bid strictly below ask; preserve the source fault instead of inventing a price.",
                )
            if q["quote_id"] in seen:
                self.add(
                    p + ".quote_id",
                    "DUPLICATE_QUOTE_ID",
                    "Use unique source quote identifiers; do not silently deduplicate observations.",
                )
            seen.add(q["quote_id"])
            if previous is not None:
                if q["receive_time_ms"] <= previous["receive_time_ms"]:
                    self.add(
                        p + ".receive_time_ms",
                        "QUOTE_RECEIPT_ORDER",
                        "Strictly increasing receipt times are required; tied clocks do not establish ordering.",
                    )
                if q["segment_id"] == previous["segment_id"]:
                    if q["sequence"] <= previous["sequence"]:
                        self.add(
                            p + ".sequence",
                            "QUOTE_SEQUENCE_ORDER",
                            "Sequence must advance within a continuous segment; represent genuine resets explicitly.",
                        )
                elif q["segment_id"] in segments:
                    self.add(
                        p + ".segment_id",
                        "REUSED_SEGMENT",
                        "A closed segment cannot be reopened; preserve discontinuities explicitly.",
                    )
            segments.add(q["segment_id"])
            previous = q
        # Preserve the original stream validator as an additional check. No policy,
        # label or economic result is evaluated by this validator.
        try:
            bridge.causal.stream(value, clock, role)
        except ERRORS:
            if self.errors == errors_before_stream:
                self.add(
                    path,
                    "STREAM_NOT_ACCEPTED",
                    "Check the declared venue/instrument/clock identity and original stream invariants.",
                )

    def opportunities(self, e):
        total = 0
        horizon = e["horizon_ms"]
        max_age = e["max_endpoint_quote_age_ms"]
        for index, row in enumerate(e["opportunities"]):
            p = f"$.economics.opportunities[{index}]"
            if not self.shape(
                row,
                "opportunity_id decision_time_ms side quoted_price_usdt requested_qty_btc displayed_depth_btc coverage_end_offset_ms endpoint_mid_usdt endpoint_quote_age_ms events",
                p,
            ):
                continue
            for key, low in (
                ("quoted_price_usdt", 1e-12),
                ("requested_qty_btc", 1e-8),
                ("displayed_depth_btc", 0),
            ):
                self.check(
                    lambda v: bridge.economic.numeric(v, low),
                    row[key],
                    p + "." + key,
                    "INVALID_DECIMAL",
                    "Use a finite supported fixed-point decimal string in normalized BTC/USDT units.",
                )
            if row["endpoint_mid_usdt"] is not None:
                self.check(
                    lambda v: bridge.economic.numeric(v, 1e-12),
                    row["endpoint_mid_usdt"],
                    p + ".endpoint_mid_usdt",
                    "INVALID_ENDPOINT_DECIMAL",
                    "Use a positive finite fixed-point decimal string, or null for an unavailable mark.",
                )
            valid = True
            for key in ("coverage_end_offset_ms", "endpoint_quote_age_ms"):
                if row[key] is not None:
                    ok, _ = self.check(
                        bridge.economic.integer,
                        row[key],
                        p + "." + key,
                        "INVALID_INTEGER",
                        "Use a nonnegative integer offset, or null when unavailable.",
                    )
                    valid &= ok
            if not valid:
                self.complete = False
            if valid and (
                row["coverage_end_offset_ms"] is None
                or row["coverage_end_offset_ms"] < horizon
                or row["endpoint_mid_usdt"] is None
                or row["endpoint_quote_age_ms"] is None
                or row["endpoint_quote_age_ms"] > max_age
            ):
                self.missing_valuations += 1
                self.add(
                    p,
                    "MISSING_OR_STALE_VALUATION",
                    "Supply qualified horizon coverage and a non-stale endpoint mark if available; never impute zero. The economic result may remain not estimable.",
                    "WARNING",
                )
            events = row["events"]
            if not isinstance(events, list):
                self.complete = False
                self.add(
                    p + ".events",
                    "EVENT_ARRAY_REQUIRED",
                    "Use an ordered array of normalized trade or queue-cancel events.",
                )
                continue
            total += len(events)
            if total > 50000 or total * len(e["scenarios"]) > 200000:
                self.add(
                    p + ".events",
                    "EVENT_BUDGET_EXCEEDED",
                    "Reduce the declared input to the documented bounded experiment, preserving all attempts. No truncated clean check is produced.",
                )
                self.complete = False
                return
            previous = -1
            for j, event in enumerate(events):
                ep = f"{p}.events[{j}]"
                if not isinstance(event, dict) or event.get("kind") not in (
                    "trade",
                    "queue_cancel",
                ):
                    self.complete = False
                    self.add(
                        ep, "UNSUPPORTED_EVENT", "Use a documented trade or queue_cancel record."
                    )
                    continue
                side = "aggressor" if event["kind"] == "trade" else "side"
                if not self.shape(
                    event, "kind local_ts price quantity_btc quantity_unit " + side, ep
                ):
                    continue
                if event["quantity_unit"] != "BTC":
                    self.add(
                        ep + ".quantity_unit",
                        "WRONG_QUANTITY_UNIT",
                        "Normalize contract/native size into BTC before supplying this format; do not merely relabel units.",
                    )
                if event[side] not in (("buy", "sell") if side == "aggressor" else ("bid", "ask")):
                    self.add(
                        ep + "." + side,
                        "INVALID_EVENT_SIDE",
                        "Use the documented trade aggressor or resting book side.",
                    )
                for key, low in (("price", 1e-12), ("quantity_btc", 1e-8)):
                    self.check(
                        lambda v: bridge.economic.numeric(v, low),
                        event[key],
                        ep + "." + key,
                        "INVALID_EVENT_DECIMAL",
                        "Use positive finite fixed-point decimal strings in normalized units.",
                    )
                ok, time = self.check(
                    bridge.economic.integer,
                    event["local_ts"],
                    ep + ".local_ts",
                    "INVALID_EVENT_TIME",
                    "Use a nonnegative integer offset on the declared local clock.",
                )
                if ok:
                    if time < previous:
                        self.add(
                            ep + ".local_ts",
                            "EVENT_TIME_ORDER",
                            "Preserve a nondecreasing event sequence; do not silently sort source faults away.",
                        )
                    if (
                        row["coverage_end_offset_ms"] is not None
                        and valid
                        and time > row["coverage_end_offset_ms"]
                    ):
                        self.add(
                            ep + ".local_ts",
                            "EVENT_AFTER_COVERAGE",
                            "An event cannot be later than the declared captured coverage.",
                        )
                    previous = time
                else:
                    self.complete = False


def inspect_bytes(data):
    d = Inspector()
    kind = None
    if not isinstance(data, bytes) or len(data) > LIMIT:
        d.add("$", "INPUT_BYTE_LIMIT", "Supply a JSON bundle no larger than 4,000,000 bytes.")
        d.complete = False
    else:
        try:
            bundle = core.strict_json(data)
        except ERRORS:
            d.add(
                "$",
                "INVALID_JSON",
                "Use strict UTF-8 JSON without duplicate keys or non-finite numbers.",
            )
            d.complete = False
        else:
            if d.shape(
                bundle,
                "schema_version family proposal_sha256 clock_id quote_streams economics",
                "$",
            ):
                e = bundle["economics"]
                if d.shape(
                    e,
                    "schema_version family evidence_kind instrument quantity_unit quote_currency calendar horizon_ms max_endpoint_quote_age_ms minimum_incremental_bps scenarios opportunities",
                    "$.economics",
                ):
                    for key, expected in (
                        ("instrument", "BTC-USDT-SWAP"),
                        ("quantity_unit", "BTC"),
                        ("quote_currency", "USDT"),
                    ):
                        if e[key] != expected:
                            d.add(
                                "$.economics." + key,
                                "UNSUPPORTED_IDENTITY",
                                "Use the supported BTC-USDT-SWAP normalized BTC/USDT contract; native spot/contract exports require a separate adapter.",
                            )
                    if e["evidence_kind"] not in ("synthetic", "user_supplied_counterfactual"):
                        d.add(
                            "$.economics.evidence_kind",
                            "UNSUPPORTED_EVIDENCE_KIND",
                            "Only synthetic or user_supplied_counterfactual inputs are supported; an upload does not authenticate evidence.",
                        )
                    else:
                        kind = e["evidence_kind"]
                    request = dict(
                        schema_version=1,
                        template_id=case.TEMPLATE,
                        hypothesis="Input diagnostics for the fixed supported maker question.",
                        minimum_incremental_bps=str(e["minimum_incremental_bps"]),
                        evidence_sha256=hashlib.sha256(data).hexdigest(),
                    )
                    try:
                        intake.review(core.encoded(request), data)
                    except ERRORS:
                        if not d.errors:
                            d.add(
                                "$",
                                "HEADER_NOT_ACCEPTED",
                                "Check the declared schema version, proposal hash, common clock, full calendar, horizon and scenario limits against the supported contract.",
                            )
                        d.complete = False
                    else:
                        for role in ("local", "leader"):
                            d.quotes(bundle["quote_streams"][role], bundle["clock_id"], role)
                        d.opportunities(e)
            else:
                d.complete = False
    return dict(
        status="INPUT_ERRORS"
        if d.errors
        else "NEEDS_VALUATION_COVERAGE"
        if d.warnings
        else "CHECKS_PASSED_NOT_QUALIFIED",
        evidence_kind=kind,
        bundle_sha256=hashlib.sha256(data).hexdigest()
        if isinstance(data, bytes) and len(data) <= LIMIT
        else None,
        checks_completed=d.complete,
        error_count=d.errors,
        warning_count=d.warnings,
        reported_issues=d.issues,
        issues_omitted=max(0, d.errors + d.warnings - len(d.issues)),
        missing_or_stale_valuation_opportunities=d.missing_valuations,
        original_execution_validation_still_required=True,
        inputs_modified=False,
        policy_evaluated=False,
        economic_results_computed=False,
        orders_submitted=0,
        new_observations_acquired=0,
        scope="Read-only structural diagnostics, not a complete execution admission validator. Header/calendar and original quote-stream invariants are checked; bounded opportunity/event checks produce safe paths and static corrective actions without echoing received values or unknown key names. Optional missing/stale valuations are warnings, never zero outcomes. No policy, fill simulation, PnL, statistical inference, source authentication or unseen-data qualification is performed. Original execution validation remains authoritative. No corrected dataset or research attempt is created.",
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--bundle", type=Path, required=True)
    args = cli.parse_args()
    try:
        r = inspect_bytes(case.read(args.bundle, LIMIT))
    except ERRORS:
        print("BLOCKED_DIAGNOSTICS: supply a bounded regular local input file.")
        return 2
    print(core.encoded(r).decode(), end="")
    return 2 if r["error_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Stage declared source identities and publish the frozen replication, including failures."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import tarfile

from research.autolab import cross_date_forecast as study
from research.autolab.native_book_inspection import BudgetReader
from research.autolab.qualification import digest
from research.autolab.replication_sources import ROOT, PLAN, PLAN_SHA, PLAN_COMMIT, plan
from research.autolab.reversal_depth import save


def stage_sources(raw):
    spec = plan()
    dates = {}
    for day in spec["dates_utc"]:
        directory = raw / ("cross-date-" + day)
        downloads = json.loads((directory / "downloads.json").read_bytes())["downloads"]
        archives = {}
        failures = []
        for venue in ("binance", "okx"):
            name = (
                f"BTCUSDT-bookTicker-{day}.zip"
                if venue == "binance"
                else f"BTC-USDT-SWAP-L2orderbook-400lv-{day}.tar.gz"
            )
            item = next(d for d in downloads if d["filename"] == name)
            path = directory / name
            if digest(path) != item["sha256"] or path.stat().st_size != item["bytes"]:
                raise ValueError("original download changed before identity freeze")
            if venue == "binance" and item["publisher_checksum_verified"] is not True:
                raise ValueError("publisher checksum required")
            source = dict(item)
            profile = directory / (venue + "-inspection.json")
            if profile.exists():
                report = json.loads(profile.read_bytes())
                expected_module = f"research/autolab/{'binance_quote_inspection' if venue == 'binance' else 'native_book_inspection'}.py"
                if report["implementation_sha256"] != spec["bound_sources_sha256"][expected_module]:
                    raise ValueError("wrong source inspector implementation")
                source["inspection"] = report
                from research.autolab.replication_sources import profile_gate

                try:
                    profile_gate(venue, report)
                except ValueError:
                    failures.append(venue + "_STRUCTURE_GATE_FAILED")
            elif venue == "okx":
                with gzip.open(path, "rb") as decoded:
                    with tarfile.open(fileobj=BudgetReader(decoded), mode="r|") as archive:
                        member = archive.next()
                        if (
                            not member.isfile()
                            or member.name != name.removesuffix(".tar.gz") + ".data"
                        ):
                            raise ValueError("unexpected initial native member")
                        with archive.extractfile(member) as stream:
                            first = stream.readline(2_000_001)
                if len(first) > 2_000_000 or json.loads(first)["action"] == "snapshot":
                    raise ValueError("source inspection incomplete; no witnessed failed gate")
                source.update(
                    initial_row_utf8=first.decode(),
                    initial_row_sha256=hashlib.sha256(first).hexdigest(),
                    full_native_member_scan_completed=False,
                    gzip_crc_checked=False,
                )
                failures.append("okx_INITIAL_SNAPSHOT_MISSING")
            else:
                raise ValueError("required source inspection incomplete")
            archives[venue] = source
        dates[day] = dict(
            status="BLOCKED_SOURCE_PROFILE" if failures else "SOURCE_STRUCTURE_PASSED",
            gate_failures=failures,
            archives=archives,
            selection=json.loads((directory / "selection.json").read_bytes()),
            catalog_utf8=(directory / "okx-catalog.json").read_text(),
            publisher_checksum_utf8=(directory / "binance.CHECKSUM").read_text(),
        )
    value = dict(
        plan_sha256=PLAN_SHA,
        dates=dates,
        strategy_outcomes_computed=0,
        note="Fixed source identities before feature evaluation. Failed prefixes are not complete member scans.",
    )
    study.validate_source_manifest(value)
    save(study.SOURCES, value)
    return value


def publish(runs, out, source_commit, code_commit):
    spec = plan()
    identities = study.verify_committed_sources(source_commit)
    out.mkdir(parents=True, exist_ok=False)
    by_day = {}
    for day in spec["dates_utc"]:
        if identities["dates"][day]["status"] == "BLOCKED_SOURCE_PROFILE":
            result = study.blocked_result(day, identities["dates"][day])
        else:
            result = json.loads((runs / day / "result.json").read_bytes())
            shutil.copyfile(runs / day / "features.npz", out / (day + "-features.npz"))
        save(out / (day + "-result.json"), result)
        by_day[day] = result
    summary = study.aggregate(by_day, spec)
    save(out / "summary.json", summary)
    shutil.copyfile(PLAN, out / "protocol.json")
    shutil.copyfile(study.SOURCES, out / "sources.json")
    shutil.copyfile(
        ROOT / "research/historical/cross_date_clock_clarification_v1.json",
        out / "boundary-observation.json",
    )
    save(
        out / "manifest.json",
        dict(
            protocol_precommit=PLAN_COMMIT,
            protocol_sha256=PLAN_SHA,
            source_identity_precommit=source_commit,
            source_identity_sha256=digest(study.SOURCES),
            evaluation_code_precommit=code_commit,
            implementation_sha256=digest(Path(study.__file__)),
            frozen_model_result_sha256=spec["frozen_model_result_sha256"],
            refitted=False,
            registered_study_eligible=False,
            deployment_authorized=False,
        ),
    )
    study.verify_published(out)
    rows = []
    tables = []
    available = []
    for day in spec["dates_utc"]:
        result = by_day[day]
        rows.append(
            f"| {day} | {result['status']} | {result.get('evaluated_points', result['eligible_points']):,} |"
        )
        if result["status"] != "DESCRIPTIVE_ONLY":
            tables.append(
                f"### {day}: blocked\n\n"
                + "; ".join(result.get("gate_failures", [result["status"]]))
                + (
                    ". No features, forecasts or losses computed. No replacement date.\n"
                    if result["status"] == "BLOCKED_SOURCE_PROFILE"
                    else ". Feature grid retained; no predictions or losses computed. No replacement date.\n"
                )
            )
            continue
        available.append(day)
        metrics = result["losses"]["metrics"]
        ordered = [
            "local",
            *[f"local_plus_binance_lag_{lag}" for lag in (0, 100, 500, 1000)],
            "zero",
            "training_mean",
        ]
        body = "\n".join(
            f"| {n} | {metrics[n]['mae_bps']:.6f} | {metrics[n]['mse_bps_squared']:.6f} |"
            for n in ordered
        )
        tables.append(
            f"### {day}\n\n| Model/control | MAE (bps) | MSE (bps²) |\n| --- | ---: | ---: |\n"
            + body
            + "\n"
        )
    visual = ""
    if available:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, axes = plt.subplots(1, 2, figsize=(9, 3.8))
        import numpy as np

        x = np.arange(len(available))
        for i, lag in enumerate((0, 100, 500, 1000)):
            name = f"local_plus_binance_lag_{lag}"
            for ax, metric, label in zip(
                axes,
                ("mae_bps", "mse_bps_squared"),
                ("MAE improvement (bps)", "MSE improvement (bps²)"),
            ):
                values = [
                    by_day[d]["losses"]["paired_improvement"][name][metric] for d in available
                ]
                ax.bar(x + (i - 1.5) * 0.19, values, 0.19, label=f"{lag} ms")
                ax.set_xticks(x, available)
                ax.set_ylabel(label)
                ax.axhline(0, color="black", linewidth=0.8)
        axes[1].legend(title="Binance lag", fontsize=8)
        fig.suptitle("Frozen forecasts on valid dates — partial replication")
        fig.text(
            0.5,
            0.01,
            "Positive = lower candidate loss · no failed-date replacement · no significance claim",
            ha="center",
            fontsize=8,
        )
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        fig.savefig(out / "comparison.svg", metadata={"Date": None})
        plt.close(fig)
        visual = "![Per-date differences for every declared lag](comparison.svg)\n"
    findings = []
    for day in available:
        paired = by_day[day]["losses"]["paired_improvement"]
        a = sum(p["mae_bps"] > 0 for p in paired.values())
        b = sum(p["mse_bps_squared"] > 0 for p in paired.values())
        findings.append(
            f"- {day}: {a}/4 Binance lags reduce MAE and {b}/4 reduce MSE versus the fixed local model."
        )
    status_text = (
        "**The planned three-date replication is incomplete. No overall loss estimate or claim of replication is made.**"
        if summary["status"] != "DESCRIPTIVE_ONLY"
        else "**All three dates passed; aggregate losses use equal date weights as declared.**"
    )
    (out / "README.md").write_text(f"""# Frozen-forecast cross-date replication — November 30, 2026

**Status: {summary["status"]}. Trading decision: DO NOT DEPLOY.**

{status_text}

The question is whether the five fixed September 1 forecasts retain incremental
Binance forecast value on the next three dates. Model coefficients, feature
normalization, the training-mean control, ridge setting and four lags are unchanged.
The protocol was committed at `{PLAN_COMMIT}` before archive checks or new outcomes;
source identities and evaluation code were committed before feature reconstruction.
This is retrospective work, not an independently registered or prospective holdout.

| Declared UTC date | Disposition | Evaluated common points |
| --- | --- | ---: |
{chr(10).join(rows)}

## Empirical findings and research decision

{chr(10).join(findings)}

These statements describe the valid dates only. They do not fill in the missing
date or establish an advantage across regimes. **Retain research status; do not
advance this model as a validated trading signal.** Forecast error is not execution
P&L. Native publication times do not establish measured cross-venue receive order.

{visual}
## Every declared date and control

{chr(10).join(tables)}

## Source failures remain visible

September 2's original Binance file has one publication timestamp exactly at the
following midnight; every transaction timestamp is within the archive date. The
initial strict source gate rejects that spillover. The companion boundary
observation is **not an applied admission change**. Independent OKX prefix inspection
also finds an initial update instead of the snapshot required by the frozen
inspector. No prefix is skipped, no missing snapshot is invented, no record is
sorted or shifted, and the date remains blocked. Its OKX member was not fully scanned
or CRC-validated after the prefix failure. The original downloads, hashes, publisher
checksum and first-row failure witness remain bound in `sources.json`.

## Methods and limits

- Every valid date retains all 86,400 one-second calendar points and rejection masks.
  Evaluation covers each complete date with the original start lookback and ending
  embargo. This differs from the original within-day 16–24 UTC evaluation window.
- Both models and all lags share identical eligibility. Future endpoint availability
  is a retrospective complete-case condition, not a deployable admission rule.
- Freshness ≤500 ms, strict-before queries, target horizon five seconds, features
  and book invalidation rules are unchanged. No quantity conversion is inferred.
- No fitting or standardization update occurs on any replication date. Zero and
  September 1 training-mean controls are retained. Hourly losses are descriptive.
- The declared aggregate is blocked if any fixed date fails. Do not pool the valid
  subset and call it the planned result. Three adjacent dates would still not prove
  generalization across independent regimes. No p-values, confidence intervals,
  annualized statistics, fills, cash P&L or deployment authorization are produced.
- The original registered study and its inconclusive disposition remain unchanged.

## Reproduce

Offline CI verifies fixed model provenance, per-date feature hashes, calendar and
rejection invariants, every reported loss and blocked-date membership. It neither
refits models nor downloads or replays the original archives:

```bash
uv run --frozen python -m research.autolab.cross_date_forecast verify \\
  --out reports/cross_date_forecast_20261130
```

For a new raw reconstruction, retain the exact date directories named in
`sources.json`, then run `cross_date_forecast sample` with `--day`, `--directory`,
`--out` and `--source-commit {source_commit}` for a date whose source gate passed.
Run `cross_date_forecast evaluate` with that sample directory and a fresh output
folder. Outputs refuse overwrite. Source identities must match that exact Git
commit. A source-blocked date cannot be sampled or evaluated.

The next scientific requirement is an explicitly amended source design or qualified
new captures, followed by a separately fixed replication. This report does not
retroactively change admission rules to complete the current experiment.
""")
    save(
        out / "checksums.json",
        {
            p.name: digest(p)
            for p in sorted(out.iterdir())
            if p.is_file() and p.name != "checksums.json"
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["stage-sources", "publish"])
    parser.add_argument("--raw", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--runs", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--source-commit")
    parser.add_argument("--code-commit")
    args = parser.parse_args()
    if args.action == "stage-sources":
        stage_sources(args.raw)
    else:
        if any(x is None for x in (args.runs, args.out, args.source_commit, args.code_commit)):
            parser.error("publication requires --runs --out --source-commit --code-commit")
        publish(args.runs, args.out, args.source_commit, args.code_commit)

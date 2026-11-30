# November 30 run review and native historical data inspection

**Reviewed 123 existing workflow runs since November 27: 122 succeeded and one failed.** These counts describe the saved review snapshot before this change, not all future runs. No new model fit, policy outcome or live-market capture is claimed.

## What the recent green runs mean

The November 30 registered-study run [46342597566](https://github.com/evananann/crypto-exec-lab/actions/runs/46342597566) completed its preparation check and skipped its collection job. The November 29 released-study report [46263575674](https://github.com/evananann/crypto-exec-lab/actions/runs/46263575674) skipped dependency installation, archived-input analysis and report preservation. Neither observation is new study data. The reviewed run inventory and its original creation timestamps are in `reviewed-runs.json`.

The failure was [released secondary model availability, run 46263597624](https://github.com/evananann/crypto-exec-lab/actions/runs/46263597624), created November 29 at 20:41 Shanghai time. The logs show a `gh release download` process exiting 1 while fetching an October 26 original. Captured output did not establish the underlying download cause. No comparison report was produced.

## Workflow improvements

The downstream availability workflow previously treated upstream workflow success as sufficient, even when the released report itself was skipped. Its new stdlib-only gate checks for the exact upstream attempt's non-expired report artifact after the release and frozen-source gates. Replaying the actual November 29 upstream event gives `UPSTREAM_RELEASE_REPORT_NOT_PRODUCED`, with no archive or numerical analysis started. An artifact-list API failure remains an operational error, not an inferred absence.

Explicit push/manual availability checks still run. They authenticate a predeclared required original with the existing bounded-retry archive verifier and reproduce the frozen ordering veto in a streaming scan. A single invalid required input is enough to prevent the entire secondary comparison; this is an availability preflight, not a rerun of every candidate or a favorable subset analysis.

The local preflight authenticated the November 13 original and scanned **1,839,966 records / 482,355,918 bytes**, reproducing all **three recorded receive-time reversals** and the original tape hash. The first reversal is at lines 169729→169730. No sorting, sample repair, feature extraction, labels or model fitting occurred. The executed preflight implementation is preserved with its report; the current implementation adds the upstream-artifact gate. Unexpected source, identity, transport or parse errors still fail the job and preserve a bounded diagnostic receipt. No generic exception becomes an unavailable-data finding.

The scientific model, protocol, source lock and primary estimator are unchanged. Availability reports and source bytes continue to use unique GitHub Release assets with remote readback.

## What was actually acquired and scanned

The archive hosts are now reachable. The old [November 27 discovery report](../historical_sources_20261127/README.md) remains a dated snapshot of the earlier network block.

| Native file | Compressed bytes | Uncompressed member bytes | Rows scanned | Container check |
| --- | ---: | ---: | ---: | --- |
| OKX 400-level book, 2026-09-01 | 378,586,403 | 2,382,103,884 | 5,858,458 | gzip trailer and complete tar member |
| Binance bookTicker, 2023-09-01 | 135,078,846 | 1,108,773,607 | 11,711,582 | publisher SHA-256, ZIP CRC and complete member |
| OKX 400-level book, 2023-09-01 | 320,783,832 | 2,440,000,966 | 6,788,753 | gzip trailer and complete tar member |

This is **24,358,793 native source rows**, not independent trading opportunities. The single-venue 2026 file is not pooled with the separate two-venue 2023 candidate. All rows were scanned in original order with bounded memory; no archive member was extracted to an arbitrary path.

The requested 2026 Binance bookTicker file and checksum return 404. A 2026 aggTrades positive-control URL is reachable, but prints are not substituted for BBOs. The 2023 Binance BBO file is reachable and matches its publisher checksum. OKX's older archive is also listed and downloadable; its explicit `legacy_l2` URL layout differs from the newer `pro_l2` layout. That transport-path distinction does not certify equivalent message semantics. This is a separately recorded availability candidate, not a silent change of registered dates or selection on strategy returns.

The native OKX schema consists of snapshots and updates with `instId`, `action`, `ts`, `asks` and `bids`. Full snapshots have up to 400 levels per side; a transition can remove old levels and add new ones, so delta-operation count can exceed 400. The first inspector's 400-operation assumption rejected a 435-operation update. The corrected profile permits up to 800 operations and retains zero-quantity removal records; original files remain untouched. Both complete inspections passed that structural profile. The 2023 file contains 1,440 snapshots; the separate 2026 file contains 96. Different snapshot cadence is another reason not to treat the files as interchangeable.

## Why the historical pair remains unqualified

The complete 2023 files have no native timestamp regressions, but important evidence is still missing:

- **Clock meaning:** Binance supplies transaction and event timestamps; OKX supplies native timestamps. Neither file contains our receive timestamps. Binance's publisher timestamp difference of 1–266 ms is not a network or decision-latency measurement. Its 5,751,741 equal-event-timestamp transitions also do not establish cross-venue ordering within a millisecond.
- **Freshness and completeness:** the largest successive native event gaps are **3,196 ms on Binance** and **594 ms on OKX**. These are observed gaps, not a packet-loss diagnosis. No gap is interpolated or treated as a freshly observed quote. The OKX files contain no sequence IDs, so sequence completeness is not established.
- **Units:** native quantities are retained without inventing a BTC conversion. Historical instrument-specification and quantity-unit provenance still need review. No fills are inferred from unverified sizes.
- **Book state and design:** L2 state reconstruction and policy replay have not run. A single matched historical date is not the prospective evaluation calendar. A separate design must address the available clocks and gaps before any policy outcomes are computed.

**Decision: usable originals have been obtained for further review; the pair is not qualified for the registered receive-time study.** The original formal conclusion remains `inconclusive_missing_coverage_or_precision`; deployment is not authorized.

## Reproduce the new stages

Acquire the explicitly dated candidate into a fresh ignored directory:

```bash
uv run --frozen python -m research.autolab.historical_pair_inventory \
  --day 2023-09-01 --out data/raw/new-native-pair
```

Run full structural inspections using the original download receipts' hashes:

```bash
uv run --frozen python -m research.autolab.binance_quote_inspection \
  --archive data/raw/new-native-pair/BTCUSDT-bookTicker-2023-09-01.zip \
  --sha256 70aaac0305f2d6389835ac61faf7e61897851fa6a60ce0351a50a9beea5654d2 \
  --day 2023-09-01 --out data/raw/new-binance-inspection
uv run --frozen python -m research.autolab.native_book_inspection \
  --archive data/raw/new-native-pair/BTC-USDT-SWAP-L2orderbook-400lv-2023-09-01.tar.gz \
  --sha256 bcdcc8c8c49eb330a834fcb9250dc0c6bd287f0cb3cbcd3c0cca500eb9756b34 \
  --day 2023-09-01 --out data/raw/new-okx-inspection
```

Reproduce the required-original model-availability check with original GitHub archive access:

```bash
uv run --frozen python -m research.autolab.model_availability \
  --out data/raw/new-model-availability
```

Raw market files remain under ignored `data/raw/`. The committed evidence includes original catalog replies, publisher checksum, measured archive/member hashes, complete inspection summaries, executed acquisition/preflight source snapshots and run-review metadata. CI verifies those artifacts and small synthetic edge cases; it does not redownload or rescan gigabytes of native data on each run.

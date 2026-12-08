# Replay a forecast study without its original workspace

A completed local study binds CSV and metadata files to their original paths.
Copying its report folder to another machine does not relocate those bindings.
The portable packet solves this handoff problem for a bounded contract:
**one completed supplied-CSV forecast benchmark, with both local-only and zero
controls and the original comparison settings**.

This advances roadmap stages 2/3/7. It is a replay of the same evidence, not an
independent replication, newly enrolled experiment or new empirical validation.

## What travels

The JSON packet contains:

- Exact original CSV and metadata bytes, base64 encoded, with their SHA-256 hashes.
- Structured metric, horizon and optional inference settings.
- The complete two-control policy, including minimum effect, family size and
  simultaneous-interval adjustment.
- Recomputed expected metrics, coverage and both-control decision.
- Matching method and dependency-lock hashes, a location-independent replay
  identity and explicit interpretation limits.

The original protocol's machine-path bindings and free-form question text are
omitted. A canonical forecast-comparison question replaces that text. This does
not verify the meaning of arbitrary natural-language hypotheses: the supported
estimand remains candidate forecast loss versus the two controls.

**Source data are not anonymized.** CSV identifiers and free text inside metadata
remain byte-for-byte intact, including anything private they contain. Inspect and
protect a packet before sharing it. Source files are included because they are
needed to reproduce the result, rather than just trusting a reported headline.

## Workbench export and recipient flow

1. Complete or verify a supported CSV forecast study. Under its conclusion, select
   **Download replay packet (includes source data)**. Export re-verifies the
   completed record and recomputes its outcomes before issuing the packet.
2. Keep the packet and its matching code checkout. The original study is unchanged.
3. In another workbench, under **Replay a study from another machine**, upload the
   packet and select **Verify and replay packet**. No original study selection or
   access to its old directory is required.
4. Inspect all three forecast metrics, coverage, both-control decision and
   uncertainty status. Download the reproduced standalone HTML if useful.

The recipient does not get a newly counted workbench study. Sources are recreated
in a private temporary directory, rebound to a new replay contract, evaluated by
the unchanged methods and deleted afterward. Rebinding does not rewrite or claim
to recreate the original frozen protocol's identity.

An actual browser test removes the original synthetic study store and replays the
packet in a different empty store. Metrics and both-control decisions match, no
new jobs appear, and altered files or late responses after an input change cannot
restore an unverified result.

## Try the supplied packet from a clean checkout

The [example packet](../research/bot/examples/portable-forecast-packet.json) contains
only explicitly synthetic forecasts and metadata. It retains the short example's
`TOO_FEW_BLOCKS` uncertainty status rather than inventing a confidence interval.
It is not a market finding or a successful trading model.

```bash
uv sync --frozen
uv run --frozen python -m research.bot.forecast_packet replay \
  --packet research/bot/examples/portable-forecast-packet.json \
  --out data/raw/portable-forecast-example
uv run --frozen python -m research.bot.forecast_packet verify \
  --out data/raw/portable-forecast-example
```

Move the entire reproduced report folder elsewhere and run `verify --out` against
its new location. It contains its own packet and does not need the original
source directory. No script edits or path replacement are required.

## Export an existing completed study

```bash
uv run --frozen python -m research.bot.forecast_packet export \
  --run /path/to/original-study/run \
  --out ../private-replay/packet.json
uv run --frozen python -m research.bot.forecast_packet replay \
  --packet ../private-replay/packet.json \
  --out ../private-replay/reproduced
uv run --frozen python -m research.bot.forecast_packet verify \
  --out ../private-replay/reproduced
```

Fresh output files/directories are required. Packet files are created with mode
0600 and replay directories with mode 0700. Supplied-data exports and replay
reports must be outside the repository; only declared synthetic examples can be
written under `data/raw/`. These are accidental-publication guards, not proof that
a caller labelled evidence honestly.

CLI failure returns exit code 2 with a bounded explanation. A valid negative or
inconclusive research result is a successful replay. Existing files are never
silently overwritten. The report retains MAE and MSE, missing-coverage counts,
both simultaneous intervals when available and explicit unavailability otherwise.

## Integrity and supported boundaries

Export checks the original completed record's inventory, methods, source bytes
and recomputed metrics/decision. Forging cached metrics and rebuilding their
inventory checksums is insufficient. Replay checks the packet's complete content
against newly compiled temporary bindings and recomputed outcomes. Typed boolean
flags cannot be substituted with numeric aliases.

The replay identity hashes the bundled byte hashes, structured settings, policy
and methods. Identical copies in different directories have the same identity.
Renaming events, copying a packet or changing its ID does not establish new
physical observations or independent replication.

Only a single forecast benchmark with family size two is supported. A member of
a larger comparison family cannot be exported alone and silently lose its
multiplicity adjustment. Challenger families, fitted-market workflows, execution
cost studies, prepared-only protocols, invalid inputs and execution-error reports
are rejected rather than converted. Descriptive, MSE, negative and incomplete-
coverage forecast conclusions remain supported when their source ledger is valid.

Packets are limited to 4,000,000 bytes, combined decoded sources to 2,000,000 bytes
and metadata to 65,536 bytes. There is no archive extraction or caller-supplied
filename: temporary filenames are fixed. The local POST endpoints use generated
job IDs for export and bounded base64 content for replay, with the workbench's
origin, JSON and serialized-request guards. No arbitrary source path is accepted
through HTTP. Upload bodies are not logged and no new store records are written.

## What this cannot prove

Matching calculations and hashes establish reproducibility, not source origin,
creation time, genuine model-training chronology, absence of leakage or an unseen
holdout. A caller can construct a new self-consistent packet; it is not an origin
certificate. The recipient verifies the bundled calculation, not an independent
historical attestation of the originating computer.

All inference remains exploratory under the original assumptions. See the
[synthetic bootstrap diagnostic](BOOTSTRAP_OPERATING_CHARACTERISTICS.md) for a
concrete dependence stress case. No replay establishes market power, execution
profitability, host qualification, model promotion or deployment readiness.

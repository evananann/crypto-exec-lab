# Dated acquisition and account readiness

The December 7, 2026 checks made concrete progress on acquisition without
qualifying an unattended research host or submitting any order.

| Check | Observed result |
|---|---|
| Official public metadata | Binance and OKX reachable at probe time |
| Target demo account | GET-only authentication succeeded; spot-only mode blocks target swaps |
| Main public-feed capture | Fixed 600-second rehearsal completed |
| Restart | Fixed 15-second restart completed; original files retained |
| Final recognized BBO records | Binance 539,297; OKX 32,091; total **571,388** |
| Wire/queue observations | 571,390, including two control frames |
| Bounded rehearsal checks | **10/11 passed** |
| Remaining failed check | Clock daemon synchronization diagnostics unavailable in all 24 samples |
| Production qualification / study enrollment | Neither established |

Unavailable clock diagnostics do not demonstrate that the clock is inaccurate.
They prevent satisfying the declared diagnostic gate. The original thresholds
and failed result are retained. A chat workspace completing ten minutes and a
restart does not establish availability for a multi-day campaign.

[Allowlisted observations](../reports/roadmap_readiness_20261207/observations.json) ·
[Derived result](../reports/roadmap_readiness_20261207/result.json) ·
[Readable receipt](../reports/roadmap_readiness_20261207/README.md)

The private producer rereads both final and pre-restart source files using the
original inspector, compares measurements, and checks file retention before
exporting aggregate observations. Account IDs, API bodies, credentials and raw
clock observations are excluded. Public verification checks these declared
observations and source hashes; it is not independent authentication of the
private account or a fresh runtime check. Workbench GET views perform no account
request, capture or order action.

```bash
uv run --frozen python -m research.bot.operational_readiness verify \
  --out reports/roadmap_readiness_20261207
```

## Separate public archive preservation

The public-feed-only raw capture is preserved in the
[dated GitHub Release](https://github.com/evananann/crypto-exec-lab/releases/tag/qualification-cloud-workspace-rehearsal-20261207).
The [subsequent readback receipt](../reports/acquisition_preservation_20261207/README.md)
is distinct from the earlier capture result, whose `remote_retention_verified`
field remains false at capture time. Neither receipt claims immutable storage,
Object Lock, UTC accuracy or production qualification.

Download both `qualification.tar.gz` and `checksums.json` from that exact release,
then independently reproduce both source measurement sets:

```bash
uv run --frozen python -m research.bot.rehearsal_archive \
  --archive /path/to/qualification.tar.gz --checksums /path/to/checksums.json
```

This checks pinned asset identities, bounded safe archive membership, all 53
member hashes, original collector source hashes, pre-restart retention and both
measurement replays. Archived code is never executed. The archive contains public
feed data only; the account capture remains private. CI repeats the download and
replay, while ordinary unit tests require no exchange credentials or live feed.

The outstanding gates remain a qualified always-on collection host and matching
target-instrument order/fill/account evidence. This work does not change account
mode, start an unattended service, enroll a campaign or establish an alpha finding.

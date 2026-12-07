# Public rehearsal archive: verified remote readback

The [repository preservation worker](https://github.com/evananann/crypto-exec-lab/actions/runs/47854682132)
assembled the approved public blobs, verified all **53** archive members, uploaded
without replacing assets, and downloaded both exact assets for hash comparison.
The public-feed-only [release](https://github.com/evananann/crypto-exec-lab/releases/tag/qualification-cloud-workspace-rehearsal-20261207)
contains the fixed 600-second workspace rehearsal plus its restart, protocol,
original measurements and collector sources. Private account capture is excluded.

`preservation.json` reproduces the successful worker's emitted JSON receipt.
The artifact download was unavailable in the chat workspace; the same receipt
was retrieved from the successful worker log. Workflow identity is retained in
`workflow.json`; no execution result was reconstructed from aggregate metrics.

This later preservation receipt does not rewrite the original capture report's
remote-retention field. GitHub Releases are mutable by repository administrators;
this is integrity and readback verification, not WORM/Object Lock or a retention SLA.
The rehearsal remains **QUALIFICATION_INCOMPLETE** (10/11 checks, daemon diagnostics
unavailable); production host qualification and scientific enrollment remain false.

Verify this receipt offline:

```bash
uv run --frozen python -m research.bot.rehearsal_archive
```

Download both release assets, then replay:

```bash
uv run --frozen python -m research.bot.rehearsal_archive \
  --archive /path/qualification.tar.gz --checksums /path/checksums.json
```

The tool pins both asset SHA256 values, bounds and validates archive paths,
checks original collector hashes against the repository, and reproduces both
original measurement sets without executing archived code.
[Scope and detailed instructions](../../docs/OPERATIONAL_READINESS_RECEIPT.md).

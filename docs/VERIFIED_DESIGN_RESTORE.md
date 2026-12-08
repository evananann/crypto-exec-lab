# Reopen a downloaded design or specification review

This closes a restart gap in roadmap stage 2: the workbench could download
planning artifacts, but previously could not verify and reopen those downloads.
The restore flow recomputes the artifact with the current methods before showing
it. A specification review also needs its original frozen study and unchanged
source files. Nothing is accepted just because its headline or status says it
passed.

## Workbench recovery

1. Keep the downloaded `conditional-design.json` or
   `design-specification-review.json`, matching code checkout and original private
   study store. Stop the local process with Ctrl+C when finished.
2. Restart the workbench using that same store. To reopen a review, first choose
   **Saved studies → Review saved protocol** for its original forecast study.
3. Under **Plan the next forecast experiment**, expand **Reopen a downloaded
   design or specification review**. Select the artifact type and downloaded JSON
   file, up to 64 KiB.
4. Select **Verify and reopen download**. The server parses the original bytes,
   recomputes calculations and checks every field. It restores the exact planning
   inputs and shows the existing result only after verification. A restored
   mismatch remains a mismatch; a matched specification still grants no
   qualification or research advancement.
5. Inspect the SHA-256 receipt for the uploaded bytes. The byte receipt identifies
   this file, not its author or creation time. Downloads can be made again from
   the restored result.

A design can be restored without a selected study. A review cannot be substituted
onto a newly prepared protocol merely because the data or candidate names look
similar. Its complete original protocol-content digest, frozen methods and source
bindings must match. Copies or renamed files do not become independent research.

Selecting another file or editing assumptions while restoration is pending
invalidates the pending response. Changing the selected study prevents a late
review response from attaching to a different protocol. Unverified data never
populates the planning form. The feature leaves the saved protocol and source
files unchanged and creates no study, result directory, campaign or account action.

## What verification checks

- Exactly recomputed artifact content and current method identities.
- Original saved protocol and byte bindings for a specification review.
- Exact uploaded bytes, including a separate hash receipt for formatting changes.
- Strict JSON: duplicate keys and nonfinite or malformed input are blocked.
- Boolean flags retain their types: `0` is not accepted as `false`.
- Exact numeric equivalence allows browser JSON to write `1` instead of `1.0`;
  it does not allow changed calculations or a tolerance around edited metrics.
- Invalid, oversized, wrong-kind, altered or obsolete artifacts produce an explicit
  blocked response without reflecting uploaded private text or source paths.

Matching current calculations is not a signature, source-origin authentication,
creation-time evidence, independent preregistration or proof that data were unseen.
A caller who constructs a fully matching artifact has only reproduced those
calculations. Actual power, dependence, eligible coverage, execution validation
and host qualification remain separate requirements.

## CLI verification

Verify a downloaded design without creating files:

```bash
uv run --frozen python -m research.bot.design_restore \
  --kind design --file /path/to/conditional-design.json
```

Verify a review against its original frozen protocol:

```bash
uv run --frozen python -m research.bot.design_restore \
  --kind review --file /path/to/design-specification-review.json \
  --protocol /path/to/original-study/protocol.json
```

Successful verification returns zero and prints the receipt. A blocked restore
returns exit code 2 with a bounded explanation. Old artifacts from changed methods
need their matching checkout; the restore flow does not silently migrate them or
overwrite history. Keep old records if preparing a genuinely new review.

## Local API and privacy

`POST /design-restore` accepts `kind` and `upload_base64`, plus a generated `job_id`
only for a review. It rejects extra fields and arbitrary paths. Original file
bytes are sent as base64 to preserve strict parsing and the byte hash; base64 is
transport encoding, not encryption. The endpoint retains local-origin and JSON
checks, a 100,000-byte request limit and a 65,536-byte decoded-file limit.

The server verifies uploads in memory and does not persist them or log their
bodies. Preserve your own original download and private store. Canonical restored
calculations are returned only after a complete check. Error messages omit private
content. Server restart recovery demonstrates the local workbench lifecycle, not
unattended market-data acquisition or an operationally qualified host.

# Have these maker observations already been used?

The local maker history audit inspects retained cases and upload reviews in one
configured store, using the workbench's generated 32-character hexadecimal IDs
under `maker-cases/` and `maker-intakes/`. Arbitrary CLI output paths are not
automatically discovered. It makes repeated observations visible across changed hypothesis
text, costs, hurdles, sizing and quote features. It keeps prepared, incomplete and
unverifiable attempts in the inventory. It does **not** count independent
replications or pool results into a trading or statistical conclusion.

## Use

In **Run a maker hypothesis case**, expand **Have these maker observations already
been used?** and select **Audit maker research history**. The table distinguishes
case and intake integrity. Reuse groups expose identical input bytes and shared
declared execution observations, with counts of changed scenario families,
sizing sets, quote histories and hurdles. The complete report also includes
coordinate overlap and each verified case's original screen/disposition.

The CLI is read-only and writes its snapshot to stdout:

```bash
uv run --frozen python -m research.bot.maker_history --store ../private-maker-store
```

The browser route uses only the configured store; it accepts no path from the
browser. Neither interface changes studies, reruns economic calculations as a new
attempt, fits models, acquires observations, submits orders or promotes a case.
Full source-chain verification recomputes existing cases before fingerprinting.
An intake and case with the same ID are one retained attempt; differing IDs do not
make their observations independent.

## Two forms of reuse

**Exact bundle reuse** compares original evidence-file SHA-256 values after case
verification. Changing hypothesis context alone creates another case request, not
another evidence bundle.

**Shared execution observations** compare declared tape events, endpoint marks and
coverage under the same declared instrument, units, clock ID and horizon. The
fingerprint deliberately excludes cancellation/fee/queue assumptions, hurdles,
endpoint age limits, requested quantity, quoted intent price, displayed depth,
opportunity names and quote histories. Those design/feature variations cannot
make the same tape and marks new outcomes. Evidence labels are not physical
identity, so relabeling an otherwise identical synthetic input as an unverified
counterfactual also remains a reuse warning.

A separate quote-history fingerprint includes venue/instrument/clock identity,
receipt times, sequence values, segment continuity and bid/ask prices. Quote IDs
and arbitrary segment names are ignored; segment boundaries remain. Numerical
formatting is normalized without rounding. Thus the audit can flag a changed
leader history against reused execution outcomes, or distinguish that from a
cosmetic ID/decimal-format change.

These are declared-content warnings. Hash equality does not authenticate exchange
observations or their provenance; different hashes do not prove independence.

## Cropped windows and changed marks

Pairwise overlap checks shared `(decision_time_ms, side)` coordinates under the
same declared context. A cropped calendar can therefore overlap an older case
even when its complete evidence fingerprint differs. The report counts shared
coordinates, identical execution-observation records, jointly declared endpoint
marks, equal marks and differing marks. It does not export per-opportunity hashes,
tape values or endpoint prices.

Missing endpoint marks do not become matching observed outcomes. Equal marks can
still be stale or otherwise unusable, so matching is not qualification. Changed
marks remain visible rather than being silently treated as a new independent
sample. Unknown physical clock origins, shifted/rounded timestamps, different
grids with no matching points and overlapping label intervals remain unresolved.

## Prepared and failed attempts

Prepared-only reviews are verified using the header-only intake validator; no
features, fills or endpoint outcomes are evaluated for those entries. A case with
failed source verification or an inconsistent intake link supplies no observation
fingerprint. Incomplete folders and symlink attempts are visible as needing
inspection. Deleted, omitted, external and code-incompatible studies remain
unknown; this is not a complete research ledger or a cross-study multiplicity
correction.

The audit allows at most 200 retained attempt IDs, 100 case folders, 100,000
verified opportunity points and 5,000,000 pairwise point probes. Exceeding a budget
blocks the entire audit; it does not publish a truncated clean inventory. A changed
attempt inventory or verified source receipt during the snapshot also blocks it.
The output's `independent_replication_count` is **null**, not zero and never a
count of case IDs or unique fingerprints. Actual independent evidence still needs
an acquisition design, source provenance and an appropriate dependence analysis.

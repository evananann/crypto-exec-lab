# Dated retirement of expired collection automation

Observed and verified December 9, 2026 (UTC). This is an operational receipt,
not a new research result or a continuously monitored workflow-state claim.

- Three expired collection workflows changed from `active` to
  `disabled_manually` through GitHub's workflow API.
- All three had no in-flight runs at preflight. No run was cancelled, no
  artifact was deleted, and frozen workflow/registration bytes were unchanged.
- Nine protected research, preservation, monitoring, reporting and CI workflows
  retained their active states. All 184 frozen source bindings verified.
- An inspected green replication run skipped both venue collectors outside the
  frozen window and produced no artifacts; its success supplied no new evidence.

See [the source/state receipt](receipt.json),
[the inspected-run observation](skipped-run-observation.json), and
[the rationale and recovery procedure](../../docs/COLLECTION_WORKFLOW_RETIREMENT.md).

The receipt names its original source main commit. These files document public
repository settings and run metadata; they contain no account credentials.
Hashes detect changed bytes but do not authenticate origin, time or independence.

# Closed collection workflow retirement

On **December 9, 2026**, the three collection workflows below were disabled in
GitHub's repository settings after their frozen windows had ended. Their YAML,
registered plans, run history and artifacts were retained. No running or queued
attempt was interrupted.

| Workflow | Frozen final date (UTC) | Observed GitHub state after retirement |
|---|---|---|
| `frozen live study` | October 23, 2026 | `disabled_manually` |
| `preregistered replication collection` | November 22, 2026, both venue plans | `disabled_manually` |
| `successor registered study` | November 21, 2026 | `disabled_manually` |

The [dated API receipt](../reports/collection_retirement_20261209/receipt.json)
records exact workflow IDs, before/after states, source hashes, registered end
dates and the source main commit. It also records nine protected workflows whose
states stayed active, including the research controller, preservation, monitoring,
reporting and CI. All 184 frozen source bindings still verified unchanged.
This is a dated operational observation, not a live status feed or signed
attestation.

## Why retire these schedules?

The [observed December 9 replication run](https://github.com/evananann/crypto-exec-lab/actions/runs/48203712526)
was successful because both venue jobs passed through their date gates and
skipped collection with `outside frozen dates or slot`. It produced no artifacts.
The [retained observation](../reports/collection_retirement_20261209/skipped-run-observation.json)
records both skipped jobs and the inspected log hash. The run did not add market
observations, coverage or independent research evidence. GitHub run logs may
expire; the observation is a summary of what was inspected.

Daily wake-ups for an expired plan cannot fill its missing slots or extend its
holdout. Retiring those workflows stops unnecessary collector wake-ups and their
completion-triggered downstream work. Scheduled preservation, monitoring,
reporting and the research controller remain enabled for their separate roles.
Their successful runs should still be interpreted according to their outputs:
recomputing an old result does not add independent evidence.

## Frozen source versus operational state

The successor workflow YAML is itself part of the immutable registration.
Retirement therefore changed the GitHub workflow setting, rather than editing a
registered file or extending dates. The registration's historical
`registered_active` field remains unchanged; it is distinct from the operational
GitHub state `disabled_manually` and does not mean its collection window is open.

No run was cancelled and no artifact, Release or source file was deleted. No
account transaction was submitted. This operation does not qualify a collector
host, validate fills, enroll a replacement campaign or authorize deployment.

## Inspect or restore the setting

Read current states with the authenticated GitHub CLI; keep credentials in its
secure settings:

```bash
gh api repos/evananann/crypto-exec-lab/actions/workflows/386275758 --jq .state
gh api repos/evananann/crypto-exec-lab/actions/workflows/387366648 --jq .state
gh api repos/evananann/crypto-exec-lab/actions/workflows/392447095 --jq .state
```

Disabling a workflow also prevents manual dispatch until it is re-enabled. If a
legacy preflight or operational recovery is deliberately required, restore only
the needed workflow:

```bash
# Choose one exact ID from the table; do not enable the set automatically.
gh workflow enable 387366648 --repo evananann/crypto-exec-lab
```

Re-enabling restores scheduling too. It does **not** extend a frozen window,
make a late recording eligible or authorize a new study. The original date and
authorization gates still apply. Disable it again when that recovery work is
finished. A replacement empirical campaign needs its own declared finite plan,
appropriate evidence and operational qualification; it cannot reuse an expired
study's registration as permission.

The scientific next steps remain untouched evaluation data, target-matched fill
validation and a qualified acquisition host. Retiring expired automation closes
an operational lifecycle task without changing any empirical conclusion.

# Interrupted compute journals

The research pipeline must preserve uncertainty when a process dies between
writing an intent and recording its acknowledgement. This component audits that
boundary; it does not resume the workload or claim exactly-once execution.

## Observed finite rehearsal

The [portable observation receipt](../reports/compute_recovery_20261214/README.md)
contains five fixed cases on the retained 390-opportunity compute workload and
frozen synthetic model. The controller actually started each writer, waited for
its predefined boundary, terminated four of its own subprocesses with SIGKILL,
and started a fresh reader after each writer exited. The clean writer completed
normally. Each reader left its journal byte-for-byte unchanged.

| Fixed boundary | Complete intents | Recorded acknowledgements | Disposition |
| --- | ---: | ---: | --- |
| Before first intent commit | 0 | 0 | `EMPTY_STARTED_ATTEMPT` |
| Half an intent deliberately written, flushed and fsynced | 0 | 0 | `TORN_LOG_TAIL` |
| First full intent fsynced, before acknowledgement clock sample | 1 | 0 | `UNACKNOWLEDGED_INTENT` |
| All logs fsynced, before final observation receipt | 390 | 390 | `COMPLETE_LOGS_UNSEALED` |
| Unmodified clean recorder | 390 | 390 | `NORMAL_COMPLETE` |

These are local process-death observations, not a kernel-crash or hardware
power-loss experiment. PIDs, boundary messages and return codes are reported by
the controller; later artifact verification checks their consistency, not their
independent authenticity. A fresh CI rehearsal checks the same logical outcomes
without selecting timing, PID or throughput thresholds.

## What the auditor proves and preserves

`audit` reads a bounded, nonsymlink journal and verifies the current protocol,
source/model bindings, canonical complete lines, sequence/hash chain, recomputed
feature and prediction digests, and clock ordering. An acknowledgement must
reference the corresponding complete intent. The original timing verifier must
accept the entire ordinary receipt before a run is `NORMAL_COMPLETE`.

A final non-newline fragment is fingerprinted and retained, never repaired or
silently discarded. A corrupt complete line blocks the audit. An acknowledged
prefix is still incomplete; full logs without the original metadata remain
unsealed. An invalid final seal remains invalid. The input inventory is checked
again after validation to detect changes during the audit.

A persisted intent is not an invented acknowledgement. The recorded
`unacknowledged_source_cases` remain uncertain, even when the fault controller
knows it paused after fsync. No new producer clock sample can replace the missing
original sample. Likewise, `opportunities_without_complete_intent` does **not**
mean that no calculation occurred: it describes the surviving log only.

Auditing recomputes deterministic arithmetic for validation. It never invokes
the producer, samples new producer clocks, appends journal records, manufactures
setup observations or authorizes automatic retry. Audit output must be outside
the journal. Incomplete states do not pass ordinary compute-timing verification.

## Reproduce

Use the same source checkout as the receipt: method hashes intentionally bind
the implementation. Use a new output directory for each finite rehearsal.
No account credentials or collection host are required.

```bash
uv run python -m research.bot.compute_recovery verify \
  --out reports/compute_recovery_20261214

uv run python -m research.bot.compute_recovery rehearse \
  --out /tmp/compute-recovery-new-attempt

uv run python -m research.bot.compute_recovery audit \
  --journal /tmp/compute-recovery-new-attempt/cases/after_intent_fsync/journal \
  --out /tmp/compute-recovery-prefix-audit.json
```

The finite rehearsal requires POSIX process semantics. It terminates only the
writers it creates. Both writer and fresh-reader workers reject network access.
Failed attempts retain their files; there is no automatic retry or overwrite.
Verification is portable across directories and never reruns process termination.

The workbench's `/compute-recovery.html` verifies and displays the published
receipt. An invalid receipt returns a sanitized HTTP 409. A GET never starts a
rehearsal or terminates a process.

## Roadmap implication

This advances interruption handling in stages 2/5/7. It does not complete host
qualification, continuous collection, prospective registration, authenticated
feature delivery, exchange-order recovery or actual-fill reconciliation. There
are zero new market observations and zero account actions. The retained research
conclusion and deployment decision remain unchanged. The next operational gate
still requires a qualified collection host; independent local development can
continue without treating these fixtures as market evidence.

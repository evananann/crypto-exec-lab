# Compute-journal process-death rehearsal

**Local engineering evidence only. No automatic recovery or trading qualification.**

Five isolated process-lifecycle fixtures. No producer is resumed, no missing acknowledgement or timestamp is invented, and every journal is preserved. This does not validate exchange recovery or power-loss durability.

| Fixed case | Writer exit | Complete intents | Recorded commit acks | Unacknowledged intents | Read-only disposition |
|---|---|---|---|---|---|
| before_commit | -9 | 0 | 0 | 0 | EMPTY_STARTED_ATTEMPT |
| torn_intent | -9 | 0 | 0 | 0 | TORN_LOG_TAIL |
| after_intent_fsync | -9 | 1 | 0 | 1 | UNACKNOWLEDGED_INTENT |
| after_logs_fsync | -9 | 390 | 390 | 0 | COMPLETE_LOGS_UNSEALED |
| clean | 0 | 390 | 390 | 0 | NORMAL_COMPLETE |

- Local engineering recovery rehearsal on the fixed compute-timing workload only. The model is synthetic and inputs are retained source-derived witnesses; no strategy or account actions are executed.
- Only subprocesses created by this controller are terminated. Four instrumented fixtures pause at predetermined boundaries before SIGKILL; a fifth is the unmodified recorder's clean control. The partial-write fixture deliberately persists half an intent line before termination.
- A fresh reader process audits files after each writer exits. It recomputes deterministic source/model arithmetic for validation, but never resumes a producer, appends intents, creates acknowledgements or backfills timestamps.
- A complete intent without a recorded acknowledgement remains uncertain even in the fixture killed after fsync. Surviving bytes do not supply a missing producer-clock acknowledgement. Complete logs without the original final receipt remain unsealed.
- Torn tails are fingerprinted and left untouched. A valid prefix is a file/arithmetic observation, not permission to rerun an unknown operation. Corrupt complete records, invalid source bindings or inconsistent acknowledgements block the audit.
- This tests controlled process death, not kernel failure, hardware power loss, remote/WORM preservation, an exchange timeout, fill reconciliation, exactly-once trading or production restart qualification.
- Controller process IDs and return codes are locally reported observations. Artifact verification checks their internal consistency and file results, not independently authenticated process events or clock truth.
- Every fixed failure case remains. Expected incomplete states are successful fault handling, not failed market samples. No host, model, candidate, automatic resume, enrollment or deployment is authorized.

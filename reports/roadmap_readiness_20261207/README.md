# Fresh operational readiness observations

**Evidence gates remain. No production host or target execution is qualified.**

Receipt exported at 2026-12-07T15:30:03.072011+00:00. Checks were sequential, not an atomic live status query.

Target GET-only status: **BLOCKED_SPOT_ONLY_MODE**. Orders submitted: 0. Account-mode changes: 0.

Public metadata: binance reachable, okx reachable.

Bounded rehearsal: **QUALIFICATION_INCOMPLETE**.

| Fixed rehearsal check | Result |
|---|---|
| main duration | PASS |
| main exit clean | PASS |
| both feeds | PASS |
| minimum receive span | PASS |
| receive gaps | PASS |
| queue p99 | PASS |
| no source errors | PASS |
| integrity | PASS |
| restart clean | PASS |
| old files retained | PASS |
| daemon clock diagnostics | NOT PASSED |

Private main/final measurement replay: True. Main elapsed seconds: 600.1834640660018.

Daemon synchronization estimates available in 0/24 samples; synchronized estimates in 0/24. Missing daemon diagnostics do not prove clock inaccuracy.

Raw market records are acquisition observations only; zero strategy outcomes were calculated and no study session was enrolled. A bounded rehearsal does not certify long-term uptime, independent UTC accuracy, remote retention or a compatible trading account.

Dated sequential local observations, not an atomic live status query. Public metadata reachability and a bounded workspace rehearsal do not qualify an always-on acquisition host. Export replays private captured measurements when originals remain available; public hashes do not independently authenticate venue/account responses or private originals. Exact account observation UTC is not established by the software monotonic journal. Raw private account bodies, public-feed frames, host clock details and order/session identifiers are omitted. No orders, mode changes, scientific enrollment or strategy outcomes.

```json
{
  "absolute_utc_accuracy_verified": false,
  "candidate_selected": false,
  "clock_diagnostic_counts": {
    "available_samples": 0,
    "synchronized_samples": 0,
    "total_samples": 24
  },
  "deployment_authorized": false,
  "exported_at_utc": "2026-12-07T15:30:03.072011+00:00",
  "final_metrics": {
    "all_daemon_sync_estimates_available": false,
    "clock_samples": 24,
    "enqueue_to_writer": {
      "maximum_ms": 33.394063,
      "n": 571390,
      "p99_ms": 3.234461
    },
    "maximum_receive_gap_ms": {
      "binance-bbo": 10388.122507,
      "okx-bbo": 10597.469109
    },
    "parse_or_subscription_errors": {},
    "receive_span_seconds": {
      "binance-bbo": 623.945675842,
      "okx-bbo": 623.808063132
    },
    "recognized_bbo_counts": {
      "binance-bbo": 539297,
      "okx-bbo": 32091
    },
    "wire_counts": {
      "binance-bbo": 539297,
      "okx-bbo": 32093
    }
  },
  "formal_conclusion_authorized": false,
  "main_metrics": {
    "all_daemon_sync_estimates_available": false,
    "clock_samples": 22,
    "enqueue_to_writer": {
      "maximum_ms": 33.394063,
      "n": 562616,
      "p99_ms": 3.230342
    },
    "maximum_receive_gap_ms": {
      "binance-bbo": 412.182047,
      "okx-bbo": 429.613608
    },
    "parse_or_subscription_errors": {},
    "receive_span_seconds": {
      "binance-bbo": 599.315990933,
      "okx-bbo": 599.190359466
    },
    "recognized_bbo_counts": {
      "binance-bbo": 531121,
      "okx-bbo": 31494
    },
    "wire_counts": {
      "binance-bbo": 531121,
      "okx-bbo": 31495
    }
  },
  "main_process": {
    "elapsed_seconds": 600.1834640660018,
    "exit_code": 0,
    "forced_kill": false
  },
  "metadata_observed_at_utc": "2026-12-07T09:14:43.926191+00:00",
  "orders_submitted": 0,
  "private_rehearsal_measurements_reproduced": true,
  "production_host_qualified": false,
  "public_metadata": {
    "binance": true,
    "okx": true
  },
  "rehearsal_checks": {
    "both_feeds": true,
    "daemon_clock_diagnostics": false,
    "integrity": true,
    "main_duration": true,
    "main_exit_clean": true,
    "minimum_receive_span": true,
    "no_source_errors": true,
    "old_files_retained": true,
    "queue_p99": true,
    "receive_gaps": true,
    "restart_clean": true
  },
  "rehearsal_status": "QUALIFICATION_INCOMPLETE",
  "remote_retention_verified": false,
  "restart_process": {
    "elapsed_seconds": 15.047141038001428,
    "exit_code": 0,
    "forced_kill": false
  },
  "scope": "Dated sequential local observations, not an atomic live status query. Public metadata reachability and a bounded workspace rehearsal do not qualify an always-on acquisition host. Export replays private captured measurements when originals remain available; public hashes do not independently authenticate venue/account responses or private originals. Exact account observation UTC is not established by the software monotonic journal. Raw private account bodies, public-feed frames, host clock details and order/session identifiers are omitted. No orders, mode changes, scientific enrollment or strategy outcomes.",
  "status": "OPERATIONAL_EVIDENCE_GATES_REMAIN",
  "strategy_outcomes_evaluated": 0,
  "study_enrolled": false,
  "target_authenticated_get_succeeded": true,
  "target_execution_validated": false,
  "target_mode_changed": false,
  "target_status": "BLOCKED_SPOT_ONLY_MODE"
}
```

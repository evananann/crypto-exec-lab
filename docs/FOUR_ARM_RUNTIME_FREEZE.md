# Four-arm qualification and runtime/start freeze

The [fresh engineering qualification](../reports/four_arm_live_qualification_v1/README.md)
records four fixed UTC attempts, one balanced Latin block of four launch orders.
This is qualification of the adapter on the recorded host/runtime, not the
24-attempt prospective study or a test of trading alpha.

The qualification source, runtime identity, complete method hashes and UTC slots
are frozen before the first market request. The runner admits an attempt only
inside its original 15-second startup allowance and bounds its entire process
group by the original slot's 120-second deadline. A late start cannot buy another
120 seconds. The 60-second evaluation and original 50 ms / 5 ms / 20 ms decision
limits are unchanged. Every attempt contributes 1,200 buckets for each of four
arms, including failed, missed and canceled attempts: 19,200 decisions overall.

No READY threshold, positive model score, activation or candidate gain determines
engineering qualification. Completion, exact native output parity, the actual
phase-control packet path and independent exact replay do. Unavailable inputs
remain unavailable; no frame or expected prefix poll is removed. A mechanical
audit failure blocks qualification rather than producing an available-case result.

A separate stalled-child probe has no network access and tests the same
120-second watchdog. It records the actual trigger overshoot and verifies that
the owned process group has stopped. Unknown process-group state cancels every
remaining attempt; canceled slots are not shifted or replaced. The exclusive
admission journal prevents a restart from repeating market requests. An
interrupted or incomplete journal is an audit failure, never permission to rerun
or report a successful subset.

The replayable `runtime-start-freeze.json` is deliberately **PREPARED_NOT_ARMED**.
It binds the exact source bundle, methods, protocol, interpreter/dependency
digests and boot-scoped host identity. It contains no invented future start or
runtime commit. A prepared template cannot authorize collection. Even structural
validation of an armed-shaped document is not source authentication or a launch
permission; no prospective cohort launch entry point is exposed here.

Before a prospective start can be frozen:

1. Qualify admission, stop/cancellation and durable-state behavior for the full
   cohort on the intended host.
2. Bind the final merged runtime commit and verified qualification bundle to the
   same host/runtime. The current ephemeral boot is not a persistent-host or UTC
   synchronization attestation.
3. Commit a genuinely future UTC T0 and all 24 immutable slots, chosen for host
   availability rather than qualification outcomes, before any cohort request.
4. Preserve all 115,200 prospective decisions and 14,400 post slots per arm;
   do not reuse these inspected qualification observations as holdout data.

Offline reproduction from the repository root:

```sh
python -c 'from research.marketdata.four_arm_live_report import verify; print(verify()["status"])'
python -m unittest discover -s tests -p test_four_arm_runtime.py -v
```

Those commands never collect market data or enable orders. Read the report's
actual qualification status; a valid negative engineering result does not become
a passed host qualification merely because the software checks pass.

# Fresh four-arm engineering qualification

Status: **FRESH_ENGINEERING_QUALIFIED_NOT_ARMED**.

Four once-only UTC engineering attempts, with the first balanced four-arm Latin block. The source commit and future schedule were published before the first market request. No READY, model-sign or policy-gain inspection occurred between attempts. No replacement or extension was performed.

| Attempt | Admission | Outcome | Exact common features | Noncommon features | Mechanical qualification |
| --- | --- | --- | ---: | ---: | --- |
| 0 | ADMIT | COMPLETED | 609 / 609 | 0 | True |
| 1 | ADMIT | COMPLETED | 608 / 608 | 0 | True |
| 2 | ADMIT | COMPLETED | 605 / 605 | 0 | True |
| 3 | ADMIT | COMPLETED | 608 / 608 | 0 | True |

**All 4,800 original buckets / 19,200 observer decisions remain**, including every failure, gap, missed or canceled attempt. Each arm retains 4,800 total and 2,400 post slots. `slot-audit.jsonl.gz` is rebuilt from the native-source-validated worker replay; an unaudited attempt remains unavailable rather than entering a successful subset.

Qualification requires complete mechanics, native output-set/value parity and exact replay of every worker prefix packet. It requires no READY threshold, positive proxy, candidate gain or activation. Prefix components completed after cutoff remain censored; all selected frames and 40 expected polls stay present. The previous study endpoints and all timing limits remain unchanged.

The separate no-network stalled-child probe exercised the original **120-second watchdog**: stopped=True, exitcode=-9, trigger overshoot=103.474 ms. Overshoot is an observed scheduler diagnostic, not a guarantee of hard real-time service. The runner checks process-group quiescence and cancels remaining attempts if it cannot prove a safe stop.

The runtime fingerprint binds this ephemeral boot, Python executable, dependency lock and monotonic-clock implementation. It is not hardware timestamping, UTC synchronization, CPU reservation, persistent-host attestation or a deployment permission. `runtime_stable` means only that the recorded identity fields remained equal.

**Runtime/start freeze: PREPARED_NOT_ARMED.** `runtime-start-freeze.json` binds the qualification input-source digest and exact current methods/protocol. Its future UTC start, 24 future UTC slots and final merged runtime commit are deliberately unset. Whole-publication bytes are covered by `checksums.json`; final arming must also bind the complete verified publication and merged runtime commit. A prepared template cannot authorize capture, and structural validation alone never authenticates evidence or permits a launch.

Next: follow [runtime/start freeze gates](../../docs/FOUR_ARM_RUNTIME_FREEZE.md), qualify full-cohort admission/cancellation and durable state on the intended host, then freeze a genuinely future start manifest. If qualification failed, retain that blocker; do not replace failed attempts or widen decision timing. These inspected engineering observations are not holdout or prospective study evidence.

Offline reproduction from the repository root:

```sh
python -c 'from research.marketdata.four_arm_live_report import verify; print(verify()["status"])'
python -m unittest discover -s tests -p test_four_arm_runtime.py -v
```

**No 24-attempt prospective study has started. No trading actions are enabled. No financial or scientific endpoint is claimed.**

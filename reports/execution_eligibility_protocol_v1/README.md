# Prospective execution-aware eligibility study

**SPECIFIED — NOT STARTED — NOT CAPTURE READY.** No new collection, empirical result or production permission is created by this definition.

The question is whether causal completion/latency evidence improves a poll-phase decision against the repaired frozen observer. This targets engineering execution availability, not exchange fills or trading profitability.

The machine-readable protocol is `protocol.json`; its exact current digest is **29a10322c257b8884291feb9d0089373c70d9fad5d99cc672b8daad077cd2387**. Runtime source methods, host and a future start manifest must be frozen separately before a future collector is allowed to start. The historical diagnosis motivates the study and is inspected development material, never a holdout.

## Baseline

Use the repaired FIFO engine and original initial two-second medoid-plus-10ms phase. Hold that phase for every bucket, including after reconnect. Same actual 5ms start/finish and 20ms receipt-age gates; no retiming, extra waiting, cache refresh or skipped slot.

## Controls

Retain unconditional original phase recalibration and the unchanged positive receipt-forecast guard with its one first-post-activation-miss future-only rollback. Their model, activation, rollback and source-admission behavior remain frozen. All four arms use the same repaired FIFO engine and genuine independent clocks.

## Candidate

execution_guarded replaces only the activation proxy. It uses its own causally available original post-subscription-prefix feature and poll timing packet, a strictly positive exact execution-aware score, the unchanged nominal proposal phase/activation, and the same single deadline-triggered rollback. No rearm, refit, additional fit window, waiting for a favorable prefix or rescheduled activation.

## Packet

For the original selected native-admitted last-16/minimum-8 receipts in [subscription,subscription+2s), preserve exact source IDs and receipt times. For each, require own-worker processing start and feature completion <= cutoff plus decision eligibility on the connected planned post generation. Also carry the known depth-sufficiency bit computed from all required imbalance levels; False is a known non-ready scenario kept in the denominator. Include every original frozen-phase poll scheduled inside that two-second interval (exactly 40). Require its own recorded start/finish <= cutoff. Any unobserved/ineligible component makes the score UNAVAILABLE. Unknown is not zero, a miss, or an available-case denominator. An event completed after cutoff must be exported with all timing/eligibility fields None, even if known at packet assembly.

## Availability

Packet assembly occurs at/after cutoff in the ordinary phase-control path. Only inputs observable by cutoff enter timing features. Each arm computes the receipt and execution scores on its own packet with the same code/work type inside a measured control interval. No other worker's outcomes, later receipt, post-activation READY, deadline result or historical future label enters a gate. Raw journals and an independent source replay must reconstruct packets; caller-provided clock fields alone are not authenticity evidence.

## Estimator

Uniformly cross every selected feature lag L=C-R with every prefix poll's start/finish lateness (s,f). At phase q let a=(q-R) mod 50ms. Modeled readiness is 1 exactly when a>0, s<=5ms, f<=5ms, L<a+s, and a+f<=20ms, with sufficient required book depth. Completion equal to start is excluded, matching the frozen observer. With N frames and K=40 polls, delta=min(1,50ms*(N-1)/prefix_span)*(count_new-count_old)/(N*K). Forecast zero before nominal activation and delta afterwards on all 600 post buckets. Use exact rational arithmetic, no coefficient fit, hyperparameter choice or alternative phase search.

## Assumptions

The fixed empirical cross-product assumes observed prefix feature lags and poll costs are representative and phase-invariant, and combines them independently. It loses their original joint burst dependence and cannot observe how a shifted poll changes queueing, compute contention, cache selection or READY service cost. Future depth, metadata and sequence validity can change; only actual engine outcomes establish their availability. Abstention-path service may underestimate READY work. The proxy is neither a lower bound nor a causal estimate of an unobserved execution. Test these assumptions only against subsequent genuine outcomes; no assumption grants promotion.

## Activation

Packet assembled, scoring interval completed and validated source packet available before the original nominal activation, with next unconsumed slot <= activation bucket. The proposal still has >=250ms lead from its original freeze. Actual scoring finish must be recorded after computation, not inferred from assembly. Late/unknown/invalid controls leave the original frozen phase and retain all lead/gap slots. No extra time to qualify and no phase offset change after observing future outcomes.

## Fairness

One ordered public stream, metadata and transport controls fan out to four independent workers. All perform both score computations and journal the measured work, even when the score is not used by that arm. Actual timing packets may differ across workers; this is declared local latency evidence, not identical realized inputs. Balanced launch/dispatch, common raw IDs, complete output-set/value parity and source replay are required. Four-worker contention differs from earlier three-worker trials; never pool or claim isolated old/new speed gains.

## Window Selection

Before any market connection, an execution manifest must commit a future UTC cohort start T0 chosen for host/operator availability, not forecasts or READY. Attempt s has absolute slot T0+s*150s for s=0..23, a startup admission budget ending at slot+15s and an overall attempt hard stop at slot+120s. Keep original bounded setup/handshake/worker deadlines inside that envelope. Late wake, failed setup or stop retains the full unknown/unobserved budget; never shift the UTC slot, catch up, replace or extend. Failure to stop a prior worker safely cancels remaining attempts into explicit unavailable rows; no overlapping cohorts. Record wall-to-monotonic mapping and actual startup lateness. The original 60s evaluation calendar begins from the normal causal initial-fit schedule and never moves after it is frozen.

## Dispatch

Cycle the same 24 launch-order permutations for fanout with a session-index rotation. Accepted partial dispatch and queue-full failures remain logged. Do not drop events or slots to improve balance. Launch positions balance twice per arm/position in each fixed eight-session batch.

## Transport

Inherited fixed planned +30s decision cutover, shared FIFO decoder retirement, snapshot requirements, 32-frame queue, bounded original startup and handshake policy, at most two unplanned recoveries. Recovery cannot add calibration, widen timing, restart a session, switch hosts after denial or omit an outage slot.

## Primary

All 600 original post buckets per arm/attempt, all 14400 per arm. Support requires all 24 attempts complete and equivalent, at least one timely execution_guarded activation in each fixed batch, execution_guarded READY strictly above frozen in every batch, and execution_guarded misses <= EACH of frozen, unconditional and receipt-guarded separately in every batch. No weighted trade-off, available-case substitute, pooled override, p-value or production decision. Missing completion/equivalence/excitation is INCONCLUSIVE; an otherwise complete failed conjunction is NOT_SUPPORTED; a pass is descriptive engineering support requiring independent replication.

## Secondary

Report every prefix availability reason, receipt versus execution score, actual activation/rollback, complete pre/post status counts and per-session/batch READY/miss differences. Compare forecasts descriptively with the parallel unconditional-minus-frozen outcome across the full cohort, including inactive candidate sessions; mark unknown forecasts/outcomes unavailable. That parallel-worker outcome is a measured surrogate, not the candidate worker's unobserved counterfactual. No successful-subset forecast score or secondary result can rescue the primary screen.

## Stopping

Exactly 24 precommitted attempts once. No interim outcome inspection, significance stopping, new sessions after unexcited batches, replacements, gate lowering, proxy tuning or promotion. Integrity errors halt inference, preserve original source and all declared budget, and require a separately versioned prospective protocol before another experiment.

## Fixed design and readiness

24 attempts × 60 seconds × 1,200 original buckets; four arms, three fixed batches of eight. All **28,800 buckets / 115,200 decisions** and **14,400 post slots per arm** remain. The study expands the cohort to cover all 24 four-arm launch permutations once, with position balance in every batch. Source selection is precommitted and independent of observed gate excitation.

The fixed timing limits remain **50ms buckets, 5ms actual start/finish deadline, 20ms receipt age, 30s metadata expiry**, original two-second fits, last-16/minimum-8 medoid +10ms and >=250ms activation lead. The 150s attempt spacing / 120s watchdog are new operational envelopes, not relaxed decision timing or permission to extend evaluation windows.

- Versioned four-arm capture adapter and exact packet builder/replay do not exist yet.
- Synthetic scorer tests do not validate live timing, launch balance, cutoff export, watchdog or recovery.
- A host, future UTC start and immutable execution manifest must be supplied and frozen before collection.
- Commit all runtime methods plus this bundle digest before the first network request; verify old-source disjointness and startup/restart behavior.

The pure scorer and activation predicate are contract implementations exercised with synthetic packets only. They do not attest real journal provenance, validate an unobserved future phase, mutate an existing Calendar, start capture or authorize orders. The current receipt guard and every previous endpoint remain unchanged.

```bash
uv run --frozen python -m research.marketdata.execution_eligibility_protocol verify --out reports/execution_eligibility_protocol_v1
```

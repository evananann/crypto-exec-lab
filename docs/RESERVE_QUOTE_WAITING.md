# Deadline diagnosis and reserve-aware quote waiting

The next V2 delivery experiment asks whether leaving more time after awaiting a
fresh feature reduces actual deadline misses. It does not relax the observer's
50 ms calendar, 5 ms start/finish deadline or 20 ms receipt-age limit. It does not
change OFI, microprice, model fits, economic policies or frozen research files.

## What failed in the earlier experiment

The [previous trial](BOUNDED_QUOTE_WAITING.md) retained 150 deadline misses from
4 ms waiting. Replaying all 1,600 original decisions gives this priority partition:

| Observed interval | Misses |
|---|---:|
| No new frame between first check and late resumption | 91 |
| In-flight feature work crosses deadline | 34 |
| Already late at first check | 9 |
| Crosses deadline after final eligibility check | 12 |
| Other post-work/resumption gap | 4 |

These categories describe observed intervals, not exclusive causes. In particular,
the old logs lack inbox call/return stamps: the 91 cases cannot identify a particular
OS scheduling or queue-timeout mechanism. Processing can overrun any awaiting cap.

## Candidate and comparison frozen before fresh collection

The new candidate awaits until scheduled time +2 ms, leaving a nominal 3 ms
before the original deadline. The old 4 ms control leaves 1 ms. Immediate polling
is the third control. An eligible, fully computed fresh feature releases either
waiting policy sooner. The cap is an await target, not a hard real-time guarantee.

Six ten-second public OKX BTC-USDT-SWAP runs use independent worker processes,
one common journaled input stream and the same fast feature implementation in
all three policies. Launch order covers every permutation; each policy launches
first, second and third twice. Frame dispatch cycles through those six orders.
Each leg retains all 200 common decision slots and source observation continues
through the final slot's original deadline. Every action is `NO_ORDER`.

The plan, old development-result identity and runtime source hashes were saved
before collection. The input-file bindings were created after inspection. There
were no retries for a better result. All six legs and every variant remain in the
[recomputable publication](../reports/reserve_quote_waiting_v1/README.md).

The predefined **descriptive** safety screen requires no more 2 ms misses than
4 ms in each leg, strictly fewer pooled and complete, feature-equivalent runs.
READY coverage is reported separately. This count screen is neither statistical
significance nor permission to promote a policy.

## Fresh results

| Leg | Immediate READY / missed | 4 ms READY / missed | 2 ms READY / missed |
|---|---:|---:|---:|
| 0 | 1 / 1 | 0 / 31 | 1 / 0 |
| 1 | 4 / 4 | 4 / 33 | 4 / 1 |
| 2 | 85 / 1 | 86 / 20 | 86 / 2 |
| 3 | 4 / 4 | 4 / 34 | 4 / 8 |
| 4 | 3 / 2 | 4 / 29 | 3 / 4 |
| 5 | 1 / 1 | 0 / 50 | 0 / 1 |
| **Total** | **98 / 13** | **98 / 197** | **98 / 16** |

The candidate passes the predefined screen against 4 ms in all six runs. It does
not beat immediate polling on pooled READY or deadline misses. Equal READY totals
do not mean identical slots: immediate and 2 ms share 95 READY slots, with three
unique to each. The report retains all pairwise READY and miss cells.

All 536 computed feature states shared across the three workers match exactly.
All 3,600 actual decision events preserve the original causal and finish-time gates.
Misses are retained as misses, including the 2 ms candidate's unfavorable legs.

New inbox instrumentation records call time, requested timeout, actual return,
return type and frame ID. Timeout return offset is return minus call minus request;
signed early returns are retained. Median offsets are about 0.61 ms for both
waiting policies, with p95 about 1.08–1.09 ms. The 4 ms policy has 155 timeout
returns after the original deadline; 2 ms has one. This is consistent with the
benefit of additional headroom, not reduced intrinsic jitter. It includes Python
call overhead, IPC polling and wakeup effects; it is not pure OS run-queue time.
Every wire return is checked against source receipt, dispatch and processing start.

## Decision and limits

Keep **immediate polling as the research reference**; retain both waiting policies
as experiments. The 2 ms policy improves on 4 ms under this workload, but has no
pooled READY advantage over immediate. No production policy is selected.

The six short runs share host resources and uncontrolled source phase. They do
not isolate contention or establish performance on an always-on host. Added
instrumentation applies to all fresh controls. The old 150/800 and fresh 197/1,200
4 ms miss counts cannot be compared causally across different source phases and
workloads. No bootstrap inference, economic outcomes or fill probabilities are
computed. NTP was unavailable at all 12 samples; UTC, sustained-host, cross-venue
and execution qualification remain open. This is fresh engineering evidence,
not a new financial holdout.

Reproduce without network access:

```bash
uv run --frozen python -m research.marketdata.reserve_waiting_report verify --out reports/reserve_quote_waiting_v1
uv run --frozen python -m unittest tests.test_reserve_waiting -q
```

Inspect an original source directory with `python -m
research.marketdata.reserve_waiting inspect --source PATH`. A deliberate new
Linux-only, public-feed experiment can use `capture --source NEW_DIRECTORY`;
it retains its own six-leg plan and failures. It needs no exchange keys and
submits no orders. Do not replace the published source or retune a cap on its
outcomes. CI recomputes the retained publication with network calls disabled.

The next useful evidence is repeatability on a qualified collector host, with the
same controls and fixed timing limits. Host access remains deferred; this short
trial does not close that requirement.

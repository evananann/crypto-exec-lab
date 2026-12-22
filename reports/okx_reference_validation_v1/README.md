# Exact-state OKX reference snapshot check

**PARTIAL_REFERENCE_AGREEMENT_UNQUALIFIED**

89 WebSocket book frames; 10 scheduled REST requests. 6 requests agreed at every declared depth; 4 had unmatched sequence IDs; 0 disagreed. Unmatched states are not a pass.

| Depth per side | Assessed requests | Exact agreement | Different | Unavailable / unassessed |
|---|---:|---:|---:|---:|
| 1 | 6 | 6 | 0 | 4 |
| 5 | 6 | 6 | 0 | 4 |
| 10 | 6 | 6 | 0 | 4 |
| 400 | 6 | 6 | 0 | 4 |

NTP diagnostics available: 0/2. No registered economic session, independent holdout, inference or deployment is authorized.

- Only exact reported native sequence IDs are eligible. Unmatched requests are unknown comparisons, not automatic proof of packet loss or successful validation.
- A sequence ID reused across candidate epochs or distinct states is ambiguous; no nearby timestamp or most favorable state is selected.
- REST snapshots are independently requested from the same venue. Both interfaces share captured instrument terms; this is not independent venue authentication or statistical replication.
- All scheduled requests and all declared depths remain. Partial agreement cannot validate every candidate state or the unmatched reference states.
- Receiver and publisher timestamps are retained but never used to invent exchange-to-client latency. Reference prices never become predecision features.
- The probe was an engineering check, not a registered economic experiment. Clock/host qualification, execution calibration and deployment remain withheld.

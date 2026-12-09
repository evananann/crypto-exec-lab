# Retained execution cost attribution

**DO NOT DEPLOY. Descriptive accounting on the same evidence.**

mid markout − entry-mid change − spread crossing − commissions = quoted net

Forecast gap is reported separately; it is not a cash deduction.

| Date | Policy | Active / opportunities | Mid | Entry-mid cost | Spread | Fees | Net | Signed fee boundary / fill |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2026-12-02 | baseline | 0 / 130 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | No actions |
| 2026-12-02 | candidate | 0 / 130 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | No actions |
| 2026-12-02 | do_nothing | 0 / 130 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | No actions |
| 2026-12-03 | baseline | 0 / 130 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | No actions |
| 2026-12-03 | candidate | 0 / 130 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | No actions |
| 2026-12-03 | do_nothing | 0 / 130 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | No actions |
| 2026-12-04 | baseline | 1 / 130 | -0.050926 | 0.000000 | 0.000147 | 0.076898 | -0.127970 | -3.320807 |
| 2026-12-04 | candidate | 1 / 130 | 0.003822 | 0.000000 | 0.000147 | 0.076925 | -0.073250 | 0.238849 |
| 2026-12-04 | do_nothing | 0 / 130 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | No actions |

## Active-only forecast diagnosis

Forecast gap is ex-post prediction error, not a cash cost. Means in this table use only active decisions.

| Date | Policy | Active decisions | Signed forecast bps | Forecast minus realized mid markout bps |
|---|---|---:|---:|---:|
| 2026-12-04 | baseline | 1 | 10.198593 | 16.818930 |
| 2026-12-04 | candidate | 1 | 10.004003 | 9.507184 |

Financial component means use the full calendar, including abstentions; the active forecast diagnosis has its own explicit denominator. A negative fee boundary cannot be met by a nonnegative taker fee; it is not a maker rebate estimate.

![All active policy groups, per-active quoted accounting](waterfall.svg)

## Observed accounting diagnoses

2026-12-04 baseline: NONPOSITIVE_GROSS_BEFORE_FEES. Descriptive accounting only.

2026-12-04 candidate: POSITIVE_GROSS_ERASED_BY_FEES. Descriptive accounting only.

- Deterministic accounting on the same inspected three 130-second windows and original fixed policies. All 390 opportunities and all three controls remain; overlapping targets are not independent trades. No new observations, fitted repair, statistical inference or promotion.
- Forecast gap is signed prediction minus realized decision-mid markout on active decisions. It describes ex-post prediction error, not a cash cost. It is never added to or subtracted from realized P&L.
- Entry-mid change is the signed price movement between the recorded decision and assumed arrival snapshots. It can help or hurt. It does not identify physical transport latency, an available zero-delay fill or the effect of a network upgrade.
- Spread crossing is already inside quoted entry and exit prices. The waterfall decomposes it for explanation, rather than charging it again. Commissions use each leg's own notional; every bps component shares the original decision-mid notional denominator.
- Full-calendar means include abstentions. Missing active utilities withhold component means and fee frontiers. Active-only forecasts and charts have explicit separate denominators; no active event is selected by outcome.
- The break-even per-fill commission is an algebraic boundary on the unchanged recorded actions and quotes, using equal-opportunity bps weights. It is not an offered fee tier, a fitted strategy, a maker rebate estimate or evidence that lower fees would cause profitable future fills.
- The candidate and baseline each act once at different timestamps in the last window. Their difference is a paired calendar-utility contrast, not the same trade with better execution. No pooling across dates or comparison of annualized returns is made.
- This layer verifies derived-input arithmetic. Original raw-line selection is checked by the separate original-archive replay chain. Displayed BBO size, receive/writer clocks, funding, borrowing, impact and actual fills retain their parent limitations.
- The original campaign and DO_NOT_DEPLOY decision remain unchanged. Target-matched fill validation, untouched evaluation and qualified acquisition remain open.

# Native capture recorder and target capability preflight

The [native adapter](OKX_NATIVE_MAKER_ADAPTER.md) now has a producer: a bounded,
synchronous recorder around a caller-supplied `urllib` transport. It preserves
native body bytes and local timestamps when requests occur, rather than asking
someone to reconstruct them from history. It is not a scheduler, execution
strategy, order-recovery manager or qualified unattended host.

## Actual read-only finding

The [retained preflight](../reports/target_preflight_20261205/README.md) made three
GET requests on the EEA demo route. Authentication and public swap metadata
succeeded. The account reported **spot mode** (`acctLv: 1`), so the target
BTC-USDT-SWAP rehearsal is blocked. It made zero orders and changed no account mode.
The official [OKX account configuration documentation](https://my.okx.com/docs-v5/en/)
defines account modes 1/2/3/4 as spot/futures/multi-currency/portfolio margin.

This is a dated configuration observation, not proof that the account can never
support swaps or that it still has the same settings. An earlier manual global-route
probe returned 50119; that did not imply the key was unusable on the correct
regional endpoint. The recorded session used EEA explicitly, without automatic
region switching or retries.

Reproduce the public result without credentials or network access:

```bash
uv run --frozen python -m research.bot.target_preflight \
  --published --out data/raw/reproduced-target-preflight
```

To run a **new GET-only check**, use a fresh private directory outside the repo:

```bash
uv run --frozen python -m research.bot.target_preflight \
  --region eea --capture-private /private/path/new-preflight \
  --out /private/path/new-preflight-summary
```

Credentials remain in the existing secure runtime variables. Do not paste them
into commands. The original private directory contains account response data and
must stay private. A later offline redaction/replay uses `--replay-private` in
place of `--capture-private`. Published files expose only account/position mode,
permission category, public instrument fields, safe flags and source hashes;
unknown account-field values are replaced with `unsupported`.

A successfully evaluated blocker exits zero: research/account readiness and
software failure are different states. Source/integrity failures exit 2. Even
compatible flags only yield `REQUIRES_BOUNDED_PLAN_AND_POSITION_CHECKS`, never
permission to trade or evidence of execution quality. No account-mode setter is
implemented.

## Recorder contract

`research.bot.native_capture.Recorder` wraps an existing redirect-disabled
transport; the real preflight uses the repository's existing `NoRedirect` client.
It originates no requests itself. It supports synchronous JSON clients using
`read`, `status`, `headers`, `getcode`, `geturl` and context-manager close semantics,
not streaming clients or WebSockets. Use one caller/thread and one process clock
session. Restart into a new directory/session; never append a new process to an
old monotonic clock domain.

- HTTPS origin is fixed to the selected EEA or global OKX origin. Initial routes
  and query keys are restricted, and `x-simulated-trading: 1` is required. The
  underlying transport must disable redirects so credentials cannot be forwarded
  before an observer learns about a redirect.
- Authentication headers, signatures and passphrases are never serialized.
  Request/response **bodies** and permitted query parameters can still contain
  private account or order information. They are base64-preserved, not anonymized.
- A request record is appended and fsynced before transport dispatch. Responses
  are timestamped after bounded body reading and persisted before returning the
  buffered body to the caller. These are **pre-dispatch** and **body-available**
  observations; journal I/O is part of elapsed time. They do not measure socket
  wire times, one-way latency or matching-engine arrival.
- HTTP errors retain their original status/body and are rethrown to the caller.
  Transport timeouts remain fault records with no invented HTTP status or ACK.
  There is no automatic retry. A capture/write fault latches further forwarding
  off; a partial directory remains evidence rather than being repaired.
- Directories/files are created privately (0700/0600), exclusively. Defaults are
  32 requests with a maximum configurable bound of 100; each response is bounded
  to 4 MB and the journal to 16 MB. Bounds fail rather than truncate responses.
  A crash before sealing leaves an unverifiable prefix, not a completed capture.

GET support is limited to public time/instruments, account configuration, order
state and fills/history. Instrument requests are fixed to the target swap. The
preflight invokes configuration and metadata only; it does not fetch balances,
positions, order history or fills.

## Demo mutation guard is not an execution runner

POST forwarding is **disabled by default** and has no CLI switch in the preflight.
A separately authorized harness can explicitly enable the library guard for
predeclared client IDs. It allows only one post-only target order per client ID
and cancellation by that client ID. It requires captured compatible unit
metadata, lot/tick consistency and at most **25 USDT aggregate requested order
notional** over the session. The budget is not refunded after rejection, timeout
or cancellation. Attached algorithms, arbitrary endpoints, withdrawals, account
configuration and repeat submission of an ambiguous client ID are refused.

This guard is not an account/exposure/wallet manager or a loss guarantee. It does
not qualify account mode, inspect positions, schedule cancellation, place an
unwind, or establish a safe recovery path. An approved finite rehearsal still
needs those controls in its own harness. No mutation was enabled or executed for
the published preflight; the mutation path has only synthetic transport tests.

## Sealing, adapter handoff and limits

The private directory contains a header, ordered JSONL journal and sealed manifest.
The manifest binds original files and recorder/adapter methods. Verification
checks identities, sequence/clock ordering, request/fault counts and derived
capture content. It does not authenticate the venue independently of the supplied
local files.

When metadata, declared clients and relevant events exist without a capture fault,
the recorder emits `capture.json` in the adapter's format. Native operation IDs,
send/receive times, full response envelopes and individual snapshot items are
derived from actual journal records. Faults and auxiliary GET records remain in
the original journal. A native capture file can still contain an incomplete
lifecycle; availability is not economic or scientific eligibility.

A GET-only preflight has no declared order experiment and therefore emits **no
maker capture**. It cannot be passed off as maker observations. Native-source
authentication, clock qualification/UTC alignment, wallet reconciliation,
counterfactual fills, an untouched evaluation and a qualified host remain separate
gates. The historical forecast campaign and unregistered quote-defense design are
unchanged.

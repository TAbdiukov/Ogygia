# Poll-cache reset review, 2026-10-28

The corrected 500-quantum profile records 17,367 `PollReadCache.flush` calls,
with 0.154 cumulative seconds including all drains, revocations and history
publication. A proposed removal of apparently duplicate gate disarming was
rejected after checking the actual native transport objects.

`PollReadCache._wait_gate` is the Python fallback gate supplied to
`NativeCommittedPoll`. The native committed-poll constructor creates a separate
`gate` for the original native successor proof. `NativeCommittedPoll.disarm()`
always disarms that native gate, but disarms the supplied fallback gate only
when `_fallback_required` is true. Consequently the explicit fallback-gate
disarm in `flush` is not generally repeated by the native disarm.

A real machine constructed with the external supported image and native helper
confirmed exact `NativeCommittedPoll`/`PendingCodeHook` types, distinct native
and fallback gates, and `_fallback_required == False`. With both gates armed,
calling the native disarm alone cleared its native gate and left the fallback
gate armed. The complete existing flush cleared both, `_waiting` and the poll
proof. No guest instructions were executed in this structural check.

The raw check is retained under ignored
`artifacts/devices/alcatel-ot715/poll-reset-review-20261028/gate-identity.json`.
A predicate requiring the native gate and fallback gate to be identical would
never authorize the proposed optimization on this canonical transport, so no
component timing or production change was made for it. The profile count does
not establish that empty flushes can be omitted: they still revoke permissions
and clear transient wait state before subsequent callbacks or device work.

# First native audio stop and receive-marker omission

On2026-11-04 the persisted cold boot's first stopped-player allocation reached
the original end handler. The subsequent job2 receive callback has flags0/2,
AM state0 with producer/consumer2/2, and a two-entry callback tail. This differs
from the earlier [queued OFF overlap](receive-pending-first-wt-off.md), whose
flags were2/1002 and AM queue2/1. Neither phase supplies an audio engine result.

## Confirmed native sequence

The genuine pre-read archive is
`runs/persistent-cold-wt-stopped-pre-rf-20261104-092400/pre-stopped-receive.ppst`,
SHA256`a32839bead61e3049ee933bc13b9cbd436b7ca5a915be515dfe2f7bfdbaf415e`.
It is at PC0818365E, CPU85640621/device147148660, before logical1124's
first H16 read. The existing first-stop owner retains seven notifications,
42 H16 test reads and authored control3. Native VBI839 and end-handler state2
have actually appended; the stopped handle is still the request's sealed12700.
The receive owner has3369 words and1128 pending MCU commands. There are no
native key callbacks and the matrix is released.

The raw frame helper explains the missing marker. Native080EAA64 ORs2 into
BB544 and clears BB4C0. The copied helper at40003200 checks that byte at
4000321A/321E before its audio-manager call at40003250. Zero skips the marker
callback. The consumed OFF packet clears AM state10; the inactive return also
skips OR1000. Only near exit400032AE..32B8 does the firmware rearm BB4C0=1.
Thus the current byte1 is a postcondition, not evidence that a marker callback
was queued. Original supplied C corroborates both operations at lines436373–377
and600884–911; raw code resolves its decompiler's uncertain return dependency.

The callback FIFO has producer1707/consumer1705: in-flight1704 is deferred3,
then1705 is main6 and1706 is NULL. The earlier FIFO marker1702 consumed native
request735, advancing the marker input count321→322. Request736 is a genuine,
eligible, unconsumed replacement at owner-write22785; the accepted barrier is
22739 and the superseded count remains413. No marker input or timing credit is
created by the stopped-audio guard.

## Guard and executable validation

`receive_stopped_audio.py` preserves the full actual1123 queued-OFF triplet,
its1120 deferred origin, the earlier pending/active transition, and the first
WT pre-store/request/seven-event prefix. It requires the actual839/state2
append, AM0/0/2/2, startup asset identity, flags0/2, original AFE/VBI output
histories and exact frame-helper code. The normal receive owner still checks
each command/commit, gain, channel, read width/order, FIFO, clock and budget
before committing a word. It remains classified inactive; this is not a
state10 alias or a generic two-entry FIFO exception.

The first stopped epoch permits its actual deferred callback and same-epoch
three main results. A future return to ordinary marker scheduling additionally
requires the complete four-result omission epoch and exact unconsumed-request
replacement accounting. That future branch has not yet been reached in this
lineage and is not claimed as accepted.

Configured regressions:44 cases passed without skips in132.12s, including the
unchanged native three-read callback, publication and complete state roundtrip;
two following-main cases passed without skips in96.12s, including nine native
reads and another full graph roundtrip. Negative fixtures are explicitly
mutated metadata copies, not runtime inputs or reconstructed history.
The final joint stopped/queued-OFF suite passed106 cases without skips in497.16s.

A clean immutable replay reaches the next main callback at CPU85640899/
device147148938, PC081835CE:
`persistent-cold-wt-stopped-first-three-20261104-102600/pre-stopped-main.ppst`,
SHA256`7c70b9de49eb416f2aa123e8fdc63668d5cc291d4f1b595e7ba798330bfc1434`.
The following nine reads complete through logical1127, leaving3381 words and
the original1128 pending commands. The next actual boundary is a fresh second
native FIR copy at080D97C4, CPU85656487/device147164526. Its legacy12748 handle
guard correctly rejects the cold12700 allocation. No new tone reply, keyboard
dispatch, cold Star acceptance or physical DSP completion is claimed here.

The replay uses ordinary archives, the normal Trace implementation and checked
immutable source copies with no source changes. It performs no new contacts,
RAM patches, callback shortcuts or history reconstruction. A first exploratory
copy's manifest accidentally included Python cache files; its cache-only
comparison is preserved separately and is not the source-identity witness used
above. The verified102600 copy excludes caches before launch.

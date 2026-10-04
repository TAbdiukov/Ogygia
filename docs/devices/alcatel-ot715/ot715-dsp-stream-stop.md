# OT-715 startup stream stop and release

This adapter is limited to the supplied image (SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`)
and the first completed startup stream. It is part of the default OT-715
offline profile. Strict OT-715 mode and LG W5200 do not use it.

## Original firmware evidence

After the [silent startup endpoint](ot715-sound-endpoint.md) delivered its
bounded `02B7,0000` completion, the original receive path copied and
acknowledged it and entered state8. The retained-guest diagnostic continuation
then stopped at tick7818, PC `0x6022`, on:

```text
0225 0002
```

The two original TX sources were `0x0309797E` and `0x03097980`. Captures remain
outside Git in
`artifacts/devices/alcatel-ot715/ot715-baud-probe/sound-endpoint-continuation-summary.json` and its
RAM files. This continuation is diagnostic evidence, not a fresh reset claim.

**CONFIRMED from raw instructions:** the state8 jump-table entry at
`0x03CD8D08` takes `0x03CD8DF6`. With `0x03098738` nonzero, it clears that
flag at `0x03CD8DFE` and calls the ordinary `0x03CD89BC` producer. The producer
requests the two-word template through `0x03CDB0CC -> 0x131BC`; its original
initializer is `0x1466A..0x14676`. At `0x03CD89D2..0x03CD89E0`, kind
`0x0309872B=0` and cleared flag `0x03098738=0` produce value2 by ORing bit1.
The firmware writes the packet, dirty flag and native queue itself.

The caller then queries action6 at `0x03CD8E08`. If absent, the original
`0x03CD8E16..0x03CD8E24` path schedules it for `(current_frame+3) % 0x297000`
through `0x03CD8530`. It leaves state8 and the pending action7 intact. The
captured state was:

| State | Captured value |
| --- | --- |
| Active/state, `0x03098714..15` | `01 08` |
| Kind/request ID/flag, `0x0309872B/33/38` | `0/0/0` |
| Action6/action7 flags, `0x03093DA4..5` | `01 01` |
| Last scheduled action, `0x03093DA8` | `6` |
| Frame/deadline, `0x03093E50/0x03093DAC` | `0x3D1/0x3D4` |
| Clock holds, `0x03094FA4..5` | `01 01` |
| Class1 reference count, `0x0307EB6C` | `2` |

On the next action6, the now-zero flag takes the original cleanup branch at
`0x03CD8E26`. That branch sends the sound-service notification, changes state,
queues further native work and releases the clock. The stop adapter does not
execute or replace any of this cleanup. The decompiler folds much of this
function incorrectly; raw branches, literals and runtime RAM establish the
contract.

## Bounded behavior

**PROVISIONAL:** the virtual DSP retains this exact stop command and completes
its transport after two deterministic device ticks, without a receive packet.
No synchronous RX condition appears in the immediate native branch: it already
scheduled its next action. Actual DSP stop timing and physical playback effects
remain unestablished.

Acceptance requires the exact original code/literals, sources, Thumb/SVC
publication site, live state and clock/action values above. It also requires
exactly eight completed startup data transfers and one endpoint completion
whose response has been fully acknowledged by the original receiver. A
one-use authorization is reserved at staging and retained through the delay;
mutable guest flags, clocks, action state and templates may then advance.
Original code remains checked during that delay.

Separate `stream_stop` and `stream_stop_completions` fields retain this event;
the earlier `stream_control=3` history remains unchanged. An early stop, replay,
neighboring control value, changed source or changed original code traps. The
adapter writes no guest RAM, CPU state, queue, resource or firmware bytes.

## Validation

External-image tests execute the original initializer, state8 branch, packet
producer and action6 scheduling stores, including the frame-counter wrap.
Only action-registry boundaries are isolated in that test. A separate
integration test executes the eight original stream-data producers, endpoint
completion and full acknowledgement before producing and transporting the
stop. It verifies two-tick delay, no RX/IRQ, unchanged guest state during
transport, and preserved startup history. Negative tests cover prerequisites,
sources, code, state, clock references, deadlines, replay and retained
authorization across guest cleanup. Focused positive tests passed 5/5. The
combined stop, stream, shared guard, endpoint, mailbox/ack and native receiver
selection passed 328 tests in 205.91 seconds with no skips.

The retained-guest continuation then confirmed publication at tick7818 and
completion at7820, with no new RX. The original cleanup subsequently reached
the release boundary described below. Capture:
`artifacts/devices/alcatel-ot715/ot715-baud-probe/stream-stop-continuation-summary.json`.

## Original cleanup release command

The next actual packet, observed at tick7842 and PC `0x6022`, was:

```text
0437 0001 1CBA 0001
```

**CONFIRMED:** at `0x03CD8E26..0x03CD8E78`, the original state8 cleanup sends
its request ID to the sound service through `0x03CDBA4C`, clears state, clears
the two dispatch pointers through `0x03CD84B8`, and calls `0x03CDB10C` with
R0=1. That veneer reaches copied original `0x14298`. The producer writes1 to
word3 of the existing template `0x03093FA4`, then queues four halfwords using
the normal firmware queue. Actual TX sources are
`0x03093FA4/0x03093FA6/0x03093FA8/0x03093FAA`.

The same cleanup queues original callback `0x03CD8CB5` in the eight-slot ring
at `0x03093E7C`, indexed by byte `0x03093E78`, and releases activation index5
(clock client6) through `0x03CC193C`. The captured header state has active1,
state0, zero dispatch pointers at `0x0309870C/10`, kind0, flag38 zero and both
action flags zero. Client6's hold is cleared, client8 remains held, and class1
reference count is1. Frame and the last action deadline both equal `0x3D4`.
The subsequent callback clears the active flag; it remains original firmware.

**PROVISIONAL:** `STREAM_RELEASE` completes only the transport of this exact
four-word command after two ticks, without RX. It requires the preceding
stop to have completed once, the startup endpoint completion to have been
fully acknowledged once, the eight data transfers, the exact original
sources/code and the observed native cleanup state above. It reserves its own
one-use authorization before guest callbacks can alter flags or clock holds.
It preserves all startup control/stop history and records separate release
state and completion count. No guest cleanup, notification or clock reference
is manufactured. Different release operations remain blockers.

Tests execute the whole original state8 cleanup, packet producer and callback
queue stores while isolating service-notification and clock-manager boundaries.
They verify notification ID0 and the original index5 clock release request;
they do not claim those isolated services ran. Focused positive tests passed 3/3,
including transport timing and authorization surviving asynchronous cleanup.
The final combined release, stop, shared guard, stream and mailbox selection
passed **283 tests in 154.93 seconds, with no skips**, using the external image.

The retained-guest continuation published release at7842 and completed it at
7844. Original matching1919 cleanup ran and queued0243/E0E7 followed by the
existing035E/8300/0 configuration. Execution next stopped at7848 on that
five-word batch. Protected NOR remained unchanged. This is diagnostic
continuation evidence, not a fresh-reset or interactive-menu claim.

## Release publication can follow the completed action

A later fresh reset with the optional inserted SIM completed all eight native
startup data frames, the bounded endpoint reply, native RX acknowledgement and
STOP. Its retained continuation reached release at tick6770, PC `0x6022`, with
all cleanup/clock/source values above intact, but current frame `0x34E` and
last scheduled deadline `0x34D`. Capture:
`artifacts/devices/alcatel-ot715/ot715-sim-reset-probe/dynamic-sound-summary.json` and its RAM files.

**CONFIRMED from original instructions:** `0x03CD8538/40` records the last
scheduled action number and deadline; this is shared diagnostic state used by
other action producers too. The release path `0x03CD8E54 -> 0x14298 -> 0x1421A`
queues a template pointer and length. It never reads that deadline or the current
frame. By the release header both sound action flags are zero. Requiring the
later TX frame to equal the historical action deadline therefore incorrectly
coupled queue publication to one scheduling instant.

The startup and generated key-tone release guards now require normalized frame
and historical deadline values below `0x297000`, completed action flags, and
their existing original-code, source, clock, state and transaction checks.
They do not impose a guessed maximum queue delay or derive future/past ordering
from a stale wrapping counter. Pending actions and out-of-range counters still
trap. Active START, CONTROL, DATA and STOP timing checks remain unchanged.
After publication each release retains its existing one-use token through the
device delay; this change performs no guest write or synchronous completion.

External-image tests execute the original state8 cleanup and release producer,
then publish the queued native bytes at the same frame, later frames and after
counter wrap. Service notification and clock release remain explicitly isolated
boundaries in those tests. Key-tone lifecycle tests cover the same delay/wrap
while retaining request IDs, reply acknowledgement, STOP, release and cleanup.
Negative tests retain pending-action and invalid-counter rejection.
The focused release, key stream and key cleanup selection passed **121 tests
in 50.64 seconds, with no skips**. Two additional checks confirmed active START
still rejects both earlier and later-than-expected deadlines (**2 passed,
1.34 seconds**). These checks use the external image and do not run LG tests.

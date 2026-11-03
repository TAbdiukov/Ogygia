# Native long-End shutdown lookahead

This is read-only binary/C evidence for the next executable shutdown probe.
It does not claim a completed shutdown, storage drain or physical power state.

**CONFIRMED captured Home registration:** in the genuine
`native-home-return-20261103-202222/home-stable.ppst`, End UI code17 has
`[08027B1D,0,08052C11,0]` at `7132C+16*17`. Contact6 reaches this native code
through the already evidenced driver/UI translation. The short down handler
and long handler are different. Shutdown bytes `96A38..96A3F` are initially zero.

**CONFIRMED raw:** long handler `08052C10` reads NVRAM ID38 via `0803A6BC`,
sets `96A3D`, clears/replaces native UI state and invokes cleanup/animation
work. It registers protocol handler `08034B51` for message0A1C, then enqueues
MMI37→L4C10 message0A1B through `08035C3C`. It schedules timer22 with12000 and
callback `08054179`. Original reference C `sub_5297C`, around lines101059–128,
corroborates the same record read, flags, cleanup, message and timer structure.
Its numeric addresses differ from the unlocked image and are not substituted.

**CONFIRMED raw timeout:** `08054178` stops timer22, sets shutdown flag bytes
`96A3A/96A3B/96A3C`, and schedules5000 with callback `0803A261`.
`08009B48`, the animation callback, checks relevant flags and can also enter
that quit routine. `08052C00` records the0A1C response flag.

**CONFIRMED raw quit request:** `0803A260` performs further native cleanup,
stops timer22 and calls LCD control `08138E3C(1,0)`. It installs the09D1 response
handler and enqueues09D0, again through `08035C3C`. Original C `sub_39FCC`,
around lines78598–625, corroborates this shape. Matching family
`ShutdownApp.c` names this stage `QuitSystemOperation`, sends
`PRT_POWER_OFF_REQ` to L4C and describes the earlier animation/detach guard
timers. Family source supports the software purpose; it does not establish
this image's final power-register protocol.

**Next runtime observers:** `08052C10`, `08054178`, `08009B48`, `0803A260`,
LCD-disable `08138E3C`, native queue09D0/09D1 and subsequent L4C/MMIO behavior.
Publish only a normal held/released contact; do not call the handlers, write
flags, fabricate a response message or force a power register. The native
audio cleanup, filesystem/NVRAM activity, protocol responses and final control
request remain separate acceptance boundaries.

The [persistent-storage host attachment](persistent-storage.md) can flush at a
safe host boundary once native operations are quiescent. Neither a successful
host flush nor message09D0 alone proves the firmware drained its files or
reached its off loop. Physical timing, power/RTC retention and any essential
hardware status remain UNKNOWN until actual runtime evidence supplies a narrow
contract.

## Interface follow-up

OT-208 already has two ROM-selected halfword UART models at80130000/80180000,
explicit `feed_rx`, ordered native TX capture and strict unknown interrupt
causes. Shared `ATInterfaceManager` adapters require `unavailable_reason`,
`receive` returning an accepted byte count, bounded `drain_tx`, and lifecycle
rebinding without resetting guest queues. OT-756's raw UART adapters provide
the applicable transport pattern. Its native AT service activation must not
be transplanted: OT-208 needs its own parser/driver/caller evidence.

Raw endpoints must remain labelled raw, preserve one endpoint owner, hold
bytes when the native receiver is unavailable and retain UART cause traps.
There is no evidence here for synthesized AT replies, UART IRQ delivery,
modem registration or cellular service.

# OT-715 native reset/unregister DSP transfer

Holding physical C (`back`) at Home selected resource 1709 and subsequently
queued the original one-word command `0134`. The formerly unknown mailbox
packet now has a narrow OT-only silent transport policy. This adds no cellular
service, fabricated radio success, firmware patch or playback substitution.

## Native evidence

Evidence uses original KK188451 image SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
ROM offsets are PC minus `03A00000`; copied code offsets are `00507188 + PC`.

**CONFIRMED:** the initializer at low `1433E..14344` calls `142EA` with
opcode `34`, count 1 and template index 23. The unchanged helper stores `0134`
at `03097732 + 2*23 = 03097760`. Producer `13A06..13A18` sets `03098624`,
calls original `131BC(1,23)` to queue that template, then calls `03CC1970`
through its ARM/Thumb thunk. The latter walks eleven and seven registered
channel entries and invokes their native release routines. This is a
reset/unregister control route, rather than a sound-data frame.

Original `03CB9646` clears `03093996` and `03093998`, calls that producer
through `03CDB41C`, installs callback `03CB9481` at `03093968`, then continues
native frame scheduling and cleanup. The raw instructions establish these
operations; Hex-Rays helps locate them but distorts parts of the frame logic.
The exact DSP-side effect of opcode 34 remains **UNKNOWN**. Interpreting the
whole route as radio/channel reset is a **STRONG INFERENCE**.

A physical held-C continuation from a genuine fresh-reset Home checkpoint
observed this chain without changing guest state:

| Compatibility phase | Original execution |
| --- | --- |
| 9544 | Short C requests 1708 row 0. |
| 10976 | Native long-key event 1681 reaches `03C0A968`. |
| 10977..10978 | `03C02D8C(1)` requests alternate 1709 and the original packer runs. |
| 11016 | The native RF worker invokes `03CB9646` through callback `03CB4365`, then `03CDB41C`, low `13A06`, `131BC(1,23)` and `03CC1970`. Original mailbox source is `03097760`. |
| 11018 | The exact transport completes silently after its existing two-phase delay. |

The phases are deterministic board intervals, not physical clock cycles or
new hardware timing measurements. This continuation took 6.80 host seconds
from phase 9536, with native polling cache enabled and narrow observational
hooks. It is not a whole-phone performance measurement. A separate 500-phase
continuation returned a budget result without a host trap, but later inspection
found a native error path. Neither observation establishes shutdown completion
or a usable UI. Its diagnostic template disabled the polling cache, so its host
time is not release-throughput evidence.

## Bounded compatibility policy

`DspMailboxGuard` verifies the original initializer, producer, literal pools,
reset caller, channel-unregister code, ARM/Thumb thunks and sparse sender.
The request must be the first post-startup reset after completed resource
setup, selector 6 and startup sound cleanup. Its actual transmitted source
must be exactly `03097760`, in the original Thumb/SVC header context, with the
unchanged template and native reset callback/flags. Changed sources, callers,
bytes, additional words or repeat resets remain explicit blockers.

Header staging reserves authorization across native queue and flag reuse.
The ordinary `0101` strobe begins the existing provisional two-phase DSP
transport. Completion changes only host mailbox history and transport state;
it generates no RX packet, IRQ, guest memory/register write, callback or
success flag. Original task and frame work continues. Physical reset timing,
any later receive dependency and additional reset generations are unresolved.

## Earlier zero-profile native resource cleanup

The observations below describe the preceding3024-zero profile. The user
subsequently authorized supplying a coherent virtual RF profile. Current
native ownership, original tag22 metadata join and validation are recorded in
[virtual RF evidence](ot715-virtual-radio-profile.md). The earlier capture is
retained to distinguish the failure's cause from transport completion.

Transport completion is distinct from RF reset/shutdown liveness. The original
callback `03CB9480` subsequently reaches `03CB993A -> 03CDB43C -> 16F66`.
This routine releases cached handles at `030986B4`, `030986B6` and `030986B8`
through `2FB18 -> 03C2155A`. All three cached handles remain zero. A passive
ownership probe from uninterrupted reset shows that handle 0 was allocated
for tag `10` at phase 273, with descriptor `0308432C` and byte reference count
1 at offset `0C`. The first release at phase 11040 consumes that unrelated
live reference and clears its descriptor. The second release of cached handle
0 returns original error `10003420`, stored at `0309866C`; the third release
is not attempted. A failure checkpoint alone exposes the already-cleared
descriptor and therefore cannot establish which release failed.

Raw `03C2155A` instructions establish native handle bounds, mutex ownership,
the 16-byte descriptor stride, reference-count decrement and clearing on final
release. This is resource bookkeeping, **not** a checksum or DSP response
validation. The copied error handler `166A6 -> 1668C -> 2F328 -> 03C387A8`
adds fatal bit `8000` and reports category `20`, code `B420`.

The resource owners have a native initializer: `03CB8D9A`, registered for
message `2626` in state column zero. Its true resource-open sequence is
`03CB8E5C -> 03CDB36C -> 16F2E -> 2FB08 -> 03C213DC`, requesting tags
`20`, `21`, `22` for `030986B4`, `030986B6`, `030986B8`. Earlier calls with
the same tag values through `03CDB05C` are channel registration:
`16CB6` subtracts `20` and calls `2ECD8 -> 03C1D45C`. They do not establish
resource-handle ownership.

The fresh probe observes message producer `03CAFB92` at phase 2407 and
initializer entry `03CB8D9A` at phase 2409, once each. None of its 134 native
resource-open entries requests tags `20`, `21`, `22`; the cached handles have
only original reset zero-fill writes. Consequently absence of message `2626`
is **not** established. Raw `03CB8DD2` loads the message pointer from
`03093D6C`. At `03CB8E16..03CB8E1E`, its payload byte at offset `10` is copied
to `03093963`, then shifted left 28 bits to test its low nibble. Zero selects
`03CDB07C(22,0780)` and the original return at `03CB8E2C`, before any resource
open. Nonzero continues directly to `03CB8E5C`; no awaited DSP completion or
callback installation intervenes. The producer copies that payload byte from
`030B2F34`; the genuine fresh Home archive records both that source and the
preserved copy `03093963` as zero. This is a **STRONG INFERENCE** explaining
the absent resource owners, rather than evidence of a missed initialization
event. The intended offline lifecycle still needs investigation. The existing
[offline radio sleep evidence](ot715-offline-radio-sleep.md) already identifies
configuration pointers that remained uninitialized on this earlier route.
At that checkpoint their causal initialization boundary was unresolved; a silent `0134`
transport does not repair resource ownership. No ownership or callback values
were supplied by the probe.

The byte's factory provenance is now established from raw instructions.
Native message builder `03CF6B2C` allocates its request through `03C95E66`;
at `03CF6BA6..03CF6BB4` it loads literal `3001`, adds `23`, calls original
resource accessor `03D28202(3024)`, reads one byte and stores it at message
offset `20`. It forwards the request through `03C95ECA`. On the receiving
route, dispatcher `03CAE116..03CAE12A` in state 6 handles message `3619`
through the pointer at `030B4658`; `03CAEE42` copies its offset-`20` byte to
`030B2F34`, then `03CAFB92` copies that byte to message `2626` offset `10`.
The retained native `3619` packet at `0300C1DC` in the genuine fresh Home
archive has the matching identity/configuration layout and a zero offset-`20`
byte. This archive observation establishes retained data, not an in-flight
message at Home.

The earlier [task resource profile](ot715-task-resources.md) supplied
`3024=0` as **TENTATIVE virtual policy**, not a recovered factory value.
Its constructor separately copies the byte to `030B42EC`. Thus the native
initializer's zero-nibble branch depended on that factory HLE data; it is
not evidence of a lost DSP response or a direct host write to `030B2F34`.
The current [virtual RF profile](ot715-virtual-radio-profile.md) supersedes it
with 3024=1 and original native resource opens; physical RF behavior remains unknown.

Confirmed direct consumers support a bounded **STRONG INFERENCE** that this
field describes radio band/capability configuration, rather than card presence
or current network availability:

| Bits | Original consumer |
| --- | --- |
| `01`, `02`, `10` | Capability serialization at `03CE4E64..03CE4E8A` selects four-bit codes 0, 1 or 2. `03F264F4..03F2663A` independently encodes the same groups, with different selection priority. |
| `04`, `08` | Serialization at `03CE4FF2`/`03CE51AC` and `03F2664C`/`03F2668C` adds capability groups with four-bit codes 3 and 4. |
| `01`, `02` | `03CAEE5A..03CAEE7A` selects channel-list sizes 124 or 174, auxiliary size 30 and a derived mask at `030B4669`. |
| `04`, `08` | `03CAEE7C..03CAEEAA` adds 374 or 299 channel entries, auxiliary size 40 and derived mask bit `04` or `08`. |
| Derived `01`..`08` | `03C8C54A` classifies channel-number ranges `1..124`, `0`/`975..1023`, `512..810` and `811..885`; `03CB5248` has matching range tests. `03CC80A8`/`03CD1754` choose separate table banks for bits `04` and `08`. |

This maps the observed native groups; it does not recover the physical board's
band mask or electrical calibration. The local SIM transport and existing
offline DSP policy do not independently justify a nonzero RF capability byte
or the missing tag-`20`/`21`/`22` configuration payloads. Setting a bit only
to force their opens would introduce an unsupported hardware assertion.
The next work at that checkpoint was to establish band/tuning records and their
native handle lifecycle. The later virtual RF policy documents its explicit
nonzero selection, original opens and guarded approximate data. The historical
probe itself introduced no forced open, fabricated handle or skipped release.

The native long-key service `03C0A968` and `03C02D8C(1)` establish a key-tone
request; the UI route separately selects an exit lifecycle. Home event `0E`
selects `03D80BCE -> 03D7FF9E`, class 3 entry `03D7945C` and state 4 exit
animation/timer handling `03D795AC`. A later class 2 route, `03D8BF40 ->
03D8C00E -> 03DD7AC0(1)`, requests service 6 operation `80`; its handler
`03D42588 -> 03D4DDA2` requests action 2 on multiple services, including RF.
This supports shutdown/deactivation semantics as a **STRONG INFERENCE**,
rather than treating held C as a menu-return action. It does not establish
that the shutdown succeeds. No successful release/OK response or repeat reset
generation is claimed. An earlier retained
continuation reached the native fatal self-branch `03C25174`; a new current-graph
fresh reset reached the original `20/B420` report at phase 11040 and was still
executing native error-report work at phase 12036. A frozen last frame is not
proof that the phone returned to Home. No release result, guest branch, callback
or resource reference count is overridden. The ownership probe stopped
observationally at original `16F8E` with the nonzero release result, before
entering error-report processing. Its captures are in the device-specific
`artifacts/devices/alcatel-ot715/dsp-radio-reset-20261005/fresh-ownership/`.

## Validation

`tests/test_ot715_dsp_radio_reset.py` passed 31 tests with the external image,
no skips. These execute the original template initializer and complete native
reset producer through callback installation, check no response/IRQ/guest
mutation, delayed completion, reservation across state reuse, rejected code
and context mutations, required startup history, and in-flight save/load.
The isolated fixture supplies an empty native queue and caller-owned flags;
its success is not claimed as an uninterrupted boot.

The separate integration probe restored a genuine VERSION2 checkpoint made
by an uninterrupted fresh reset, physically held C and observed the entire
producer route through completed transport. No archive-version migration,
CPU/RAM adjustment or code replacement was used. Its local evidence is under
`artifacts/devices/alcatel-ot715/dsp-radio-reset-20261005/native-route/`; captures,
firmware and states stay outside commits. LG and generic production code are
unchanged by this device-local addition.

The final selected run passed 118 tests with no skips in 26.65 seconds: mailbox,
every supported-packet guard case, existing audio-disable tests and the new
reset suite. This is targeted coverage, separate from the final repository
suite and executable validation performed during integration.

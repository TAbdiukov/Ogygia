# Native DSP audio disable after SIM initialization

The inserted-SIM run reached the original UI readiness query at tick 12188
with return zero and output byte one. At tick 16248, after 106 local SIM
transactions, the next unimplemented DSP packet was `035E,0000,0000` at the
native transmit-header store `00006022`. This is a bounded sound configuration
transition; it does not establish network registration or calling support.

## Confirmed instruction behavior

All code evidence uses the external OT-715 image SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Physical code addresses below use the emulator mapping. Copied low-code source
offsets are `00507188 + PC`.

The image-specific factory guard verifies that SHA256; no firmware or capture
is committed.

The ROM configuration table at `03C464D8` begins with `8000,0000`. Function
`03C05538` has its original Thumb entry `03C05539` at table address `03C46938`.
After its native event/state checks, it reads resource `170D` at `03C0556A`.
The zero branch executes:

| Original PC | Operation |
| --- | --- |
| `03C05584` | Read the first halfword of configuration `0307EBF8`. |
| `03C05586..03C0558A` | Form `8000` and clear precisely that bit. |
| `03C0558C` | Store the resulting first configuration halfword. |
| `03C05592` | Call the original `03C02A94` packet producer. |
| `03C05596..03C055A4` | Request native timer event `1922`, magnitude 3, unit 1, through `03C02CE0`. |

The producer copies both halfwords into a three-word packet headed by `035E`.
Its original ARM/Thumb wrapper and low-code queue copy remain intact. No DSP
receive result is consumed between publication and the independent timer
request. The decompiler incorrectly represents the bit-clear store as a
constant assignment; the raw instructions establish its actual operation.

## Runtime evidence and inference

The retained run's immediately preceding audio configuration was
`035E,8000,0000`, published at tick 16184 and completed at 16186. At the new
header boundary:

- Native configuration `0307EBF8..0307EBFB` is all zero.
- State byte `0307EB97` is 4 and mode byte `0307EB98` is `1A`.
- The actual original sparse mailbox stores read consecutive source
  halfwords `0307ECEE`, `0307ECF0`, `0307ECF2` from the native transmit ring.
- Those source bytes are `5E 03 00 00 00 00`; the packet is unpublished and
  there is no active DSP transaction or unread response.

These observations strongly support the `03C05580` disable branch as this
packet's producer. That producer's live invocation was already past when the
new boundary was captured; this is not a claim that a passive caller trace
was collected. The focused fixture independently executes its original
bit-clear, producer, queue copy and timer argument construction.

Local captures are under `artifacts/devices/alcatel-ot715/ot715-sim-timer-reset/`:
`sim-initialized-summary.json`, the corresponding RAM files,
`disable-producer-sources.json`, and `disable-sound-task-*.bin`.

## Bounded offline policy

Only this exact zero packet is added, after selector 6 and a completed
`8000,0000` configuration. The guard verifies the raw producer, branch,
literal, handler-table, timer and copied queue bytes, native mode/state,
zero configuration, and actual consecutive source halfwords within the
native ring `0307EC98..0307EF90`. Other bit-cleared table values, modes,
states, malformed packets and missing prior configuration remain blockers.

At the header, the guard reserves authorization across the existing delayed
transport, allowing the original task to reuse its queue and state. After
the normal publish strobe and two provisional device ticks, the mailbox
retains `0000,0000` and releases transport. It generates no response, IRQ,
callback, timer event, audio samples, or guest-memory/register write. The
physical electrical effect of bit 15 and measured hardware timing remain
unknown. Repeating the zero packet requires a newly completed `8000,0000`
configuration and the same native context.

## Validation

The focused tests execute original external-image instructions and cover
delayed completion, no response/IRQ/guest mutation, reservation across native
state reuse, and rejection of changed code, literals, state, configuration,
source data, ring bounds, and missing prior transactions. Test fixtures
initialize caller-owned state and an empty queue; they do not claim a full
boot or substitute any firmware instruction. Integration continuation is
recorded separately when the retained original guest is resumed.

Validation with the external firmware: all 26 new disable cases passed. The
broader DSP guard/cleanup/stream run reported 376 passes and one failure in an
older parameterized fixture that did not initialize the new command's required
state. After adding that fixture state, its complete 17-case rerun passed.
The related mailbox and audio-producer suites also passed all 49 existing
cases. No checks in these runs were skipped.

The retained guest was resumed after migrating only host guard metadata;
CPU registers, guest RAM and protected NOR were checked unchanged. The real
published disable completed at tick 16250. Native execution continued through
tick 16748 without a trap, with 1270 observed context switches. This establishes
the bounded device transition, not a complete boot or an interactive-menu
claim. The longer integrated continuation is recorded in the main status notes.

The final source subsequently passes an uninterrupted reset and three physical
keys through the original interactive menu and SMS submenu at tick 20691.
No host adapter migration or guest-state write is needed in that run; see
[final integration evidence](ot715-interactive-boot.md).

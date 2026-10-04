# OT-715 local SIM serial boundary

The optional C300 card endpoint executes the original reset, serial IRQ,
ATR parser and T=0 command driver. It supplies bytes from the shared
`phoneemu.sim_card.SimCard` synthetic local test card, which was extracted
from the existing LG implementation. The LG-specific native transport is not
used by OT-715. There is no radio registration, call transport, GSM network
I/O, UI replacement, service-response injection or readiness-RAM patch.

The backend is optional: `AuxSerialPort(card=None)` retains the previous
configuration-only diagnostics. A supplied card may be absent. Absence
generates no ATR or serial events; the original retry/timeout code selects
the SIM warning. [Machine/CLI selection and restart controls](ot715-local-sim-controls.md)
are separate from the device.

## Native evidence and provisional hardware choices

All code addresses are physical execution addresses in the supplied raw image.
Instruction bytes and access widths are **CONFIRMED**. The following physical
semantics are **STRONG INFERENCE** or **TENTATIVE**, because no chipset manual
is supplied:

| Boundary | Native evidence | Device model |
| --- | --- | --- |
| Reset | `CF091C` sequences C300 low control bits, waits twice, releases bits 1:0 to 3, and writes C31C | A configured low-bits-zero then low-bits-three sequence resets the attached card; ATR is delayed. Exact electrical bits and delay are TENTATIVE. |
| TX | `CF0B8C` writes each source byte as a halfword to C308, then control bit 8 followed by bit 10 | A maximum 16-byte batch queues on C308 and starts on a bit-10 rising edge. Completion occurs on a later device tick; an absent receiver produces no reply. |
| TX completion | `C22D48` event bit 1 invokes `C24E4C`, advancing the original descriptor count | Pending TX produces event 2 and IRQ source 8, gated by C31C bit 1. |
| RX | C314 event bit 0 invokes `C24D8A`; `CF0C7C` reads one C318 byte, while `CF0BC0` uses C320's count | One completed byte is exposed per device advance. C320 bits 11:8 report the count; error flags remain clear for the local card. Empty data reads trap. |
| Event acknowledgement | The original dispatcher returns after one cause and has no explicit C314 write | TX cause clears when read; RX stays pending until the byte is consumed. Other causes are retained. This acknowledgement choice is TENTATIVE. |
| Mask | `CF0F40` clears C31C bits 0/1 during RX, `CF0F64` restores them | Pending causes survive masking and assert IRQ 8 when enabled. |

Default pacing is one deterministic device tick, not a baud-rate or cycle
accuracy claim. TX completion is delivered before its card response, allowing
the original transmit callback to change protocol state first. A single
advance does not drain an arbitrary backlog or produce unsolicited card data.

The original initialization path registers `C21C7F` as receive callback.
Its first ATR byte sets `03084694` at `C21D7C`, increments the count at
`030848A4`, and stores received bytes at `0308469C`. These writes are made
by original instructions. This removes the causal missing-first-byte condition
described in [the native SIM warning notes](ot715-sim-warning.md); later
initialization and menu eligibility still require an integrated boot result.

## Card lifecycle and limits

The shared card preserves its existing synthetic identity, file data, T=0
procedure bytes and explicit status errors. Selecting `3F00` produces `9F16`;
GET RESPONSE returns the native directory data followed by `9000`. Unknown
files and unsupported instructions retain their explicit card errors. No
authentication success is fabricated.

The first integrated card reset (`artifacts/devices/alcatel-ot715/ot715-sim-reset-probe`) executes
five native APDUs: SELECT `7F20`, GET RESPONSE, SELECT `6FAE`, READ BINARY
one byte, and `A0 FA 00 00 00`. The final command is legacy SLEEP. Its previous
unsupported response `6D00` caused original firmware to disable the port and
retain SIM state 2. The shared card now accepts the exact well-formed SLEEP
command with `9000`, as required by the contemporary
[ETSI TS 101 086 V8.0.0, section 6.5.17](https://www.etsi.org/deliver/etsi_ts/101000_101099/101086/08.00.00_60/ts_101086v080000p.pdf).
This is an immediate normal command response, with no need to defer it until
a wake event. It changes no file, selection, PIN or card phase. Malformed
parameters return explicit card errors; authentication remains unsupported.
The firmware still transmits the command and consumes the delayed serial
response itself. The subsequent integrated reset with typed
[idle-timer resources](ot715-sim-idle-resources.md) establishes native
manager/provider state 1. At 12188 the original UI query returns 0 and writes
presence byte 1. By 16248, 106 original APDUs have read IMSI, EF-SPN provider data, five
SMS records and five phonebook records; there are no pending response bytes.
This is original firmware recognition and file access, not a host-written
readiness flag. The later DSP audio-disable boundary has also been addressed;
native Select/Down navigation now establishes the original interactive menu
and SMS submenu. See [integrated boot evidence](ot715-interactive-boot.md).

Card presence changes clear local transfer queues. They do not manufacture a
firmware card-detect interrupt: physical detection wiring is unresolved.
Insertion therefore needs a machine restart through the real reset vector.
Settings persistence belongs to the existing NOR backend; SIM file mutation
persistence across process restart is not implemented by this serial layer.

## Validation

The focused C300 tests passed **29 tests** with external `OT715_FIRMWARE`.
They cover delayed ATR, absence, reset cancellation, retained masked IRQ,
T=0 SELECT/GET RESPONSE/error lifecycles and the unchanged strict device.
Original-instruction cases execute `CF091C`, `CF0B8C`, `CF0C7C`, `CF0BC0`,
and the complete `C22D48 -> C24D8A -> C21C7E` first-byte IRQ/callback path.
The latter proves that real firmware sets the first-byte flag and count.
Every native fixture checks that the external firmware image is unchanged.
These isolated driver checks do not claim full SIM initialization or menu
readiness. The existing shared-card tests also pass **13 tests** after the
SLEEP addition. No LG firmware regression suite was run for this increment.

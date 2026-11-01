# Explicit virtual DSP boot-control peer

`VirtualDSPBootPeer` implements a labelled, opt-in control exchange for the
verified external unlocked image. It stores validated MCU-authored patch input
and responds only to the corresponding boot requests. It does not execute a DSP
instruction set, apply an algorithm, provide radio/audio results or establish
physical DSP boot authenticity/timing. Unknown device data remains diagnostic.
The component does not itself select a profile or wire the board.

**CONFIRMED native requirements:** original C around lines436033–436039 waits
for `5555`, clears its mailbox, loads software patches, sends `6666` to both
cores and waits again. Raw unlocked code establishes the following exact order:
These constants are confirmed as the MCU's expected inputs, not observed DSP
producer results. Every response returned by the peer is **EMULATOR POLICY**.

| Native store/read PC | Access | Required causality |
| --- | --- | --- |
| `080EA91E` | H16 SHARE1=`C` | Current PATCH1 data must match native external tables |
| `080EA93E` | H16 `50000000`=`0` | After the native reset command |
| `080EA942` | H16 SHARE1=`D` | After that mailbox clear |
| `08197558` | H16 `50000000` expects `5555` | First explicitly virtual boot response |
| `08197560` | H16 `50000000`=`0` | MCU consumes that response |
| `081979B6/1979CA` | H16 `5000008A`=`1111` | A complete validated patch chunk must be staged |
| `081979B8/1979CC` | H16 command read expects `0` | Virtual peer has stored that chunk |
| `081979DE` | H16 command=`2222` | Final records and MCU trailer must be complete |
| `0819756A/197570` | H16 `6666` to `50000002/58000002` | Both final start commands, in order |
| `08197572` | H16 `50000000` expects `5555` | Final explicitly virtual control response |

Earlier bootstrap SHARE1 `C/D/E/F` toggles do not authorize any response. The
first patch chunk additionally requires `6666@50000002` at `081979AE`; that
loader command does not prematurely complete the final boot exchange.

**CONFIRMED patch source:** the live getter structure at `F824` points to
`0823342C/0823348C/082334EC/0823354C`. The image's range table at `08236DC0`
selects starts `(4,18,32,46)` and ends `(18,32,46,48)`. Each serialized record is
four halfwords: marker/upper instruction, lower instruction, address and page.
The component derives these bytes from the verified runtime image; no supplied
DSP payload is embedded in the source. Three chunks contain14 records each,
followed by a two-record chunk. Every native buffer address, width, value and
store PC is checked before the record list can grow or an acknowledgement can
be returned. Ordinary reads of that buffer return only bytes actually authored
by the MCU; unwritten data is never zero-filled.

The final chunk also carries16bytes computed by native helper `080EA7C4`.
Its eight halfword stores at `080EA8E4` copy stack `SP+24..33` into
`5000009C..500000AB`. The peer validates the bounded SRAM frame, saved caller
`081979D9`, unchanged helper code and each ordered store against a frozen
capture of that actual MCU data. It does not reconstruct the decompiler's
uninitialized/reserved fields or invent the trailer's contents.

**EMULATOR POLICY:** accepted control responses are immediate and causal.
The external image/hash, live native code, current table pointers and PATCH1
configuration are guarded. Snapshots contain phases, counts and hashes;
the virtual patch list stays runtime state. Source windows are ordinary-memory
captures, not DSP/SE output reads. Runtime integration and native boot/UI
acceptance remain separate checks; a successful control exchange cannot stand
in for DSP instruction execution or later essential algorithm responses.

## Finite post-ready MCU configuration

**CONFIRMED static native contract:** unlocked `08197578..08197586` walks
external table `0826DEB8`, storing each record's halfword value at its address
with `STRH` at `0819757E`. Its129 records have8-byte stride and a zero-address
sentinel at `0826E2C0`. The complete1040-byte table, including that sentinel,
has SHA256 `7810c89d3ff5419ad8917112208d14886f4ad4298f0fedc5b8d3fe42ddbdde94`.
Original C lines436041–436042 independently describe this loop. Some records
clear the same software-patch buffer after the boot exchange has completed;
they are configuration stores, not another patch chunk or DSP response.

**EMULATOR POLICY:** after the final validated boot response, the peer retains
only this finite table's ordered MCU stores. Native PC, code, live table,
address, halfword width and value must agree. Reordered, changed, early or
additional stores stop diagnostically. Readback requires an actual earlier
MCU-authored value. This adds no acknowledgement or algorithm result, and
`60100000` remains unowned. Raw `081976A6` later reads that address once and
stores it at low RAM `BB428`; its producer and meaning remain UNKNOWN.

Validation:26 peer tests plus24 passive PATCH1 tests passed with the external
unlocked image, including real patch/table hashes. The separate optional raw
CALRCOUT test executes30 configurations times8 unknown-bit values (240 native
executions) and passed all30 comparisons. Neither test establishes native
arrival at this post-ready table or a later UI/key milestone.

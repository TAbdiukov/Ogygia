# OT-715 offline radio sleep boundary

The earlier 3024-zero profile completed original activation, then a native frame
callback tried to build two radio commands from configuration pointers that
were still zero. A narrowly guarded omission remains available for that exact
uninitialized route. The current [virtual RF profile](ot715-virtual-radio-profile.md)
uses 3024=1, lets the native initializer populate its resources, and executes
the populated producers without either omission. Their recorded omission counts
are zero. LG W5200 does not use this path.

## Confirmed failure from original instructions

A clean reset publishes the exact activation batch at tick 7427 and completes
it at 7429. At tick 7448, original callback `03CC02E2` reaches
`03CC0342 -> 03CDB58C -> 000137EE`. The latter would queue template `0231`
from `0309792A` through `131BC`, then construct its second word:

- `1380A` loads literal `13908 = 03098630`.
- `1380E` loads the configuration pointer from that slot.
- `13812` reads one byte through the pointer.
- `13810..13818` combines that byte with the flag at `03094804` shifted
  by 15 and writes the packet parameter.

The captured pointer is zero. Therefore the observed parameter `0018` comes
from byte zero of the original ARM vector (`18 F0 9F E5`), not from a valid
radio setting. Accepting `0231,0018` would encode this accidental read into the
hardware model.

The callback then reaches
`03CC0382 -> 03CCA2D8 -> 03CDB7AC -> 0001610E`. Here the original code
loads another configuration pointer from `030959D8`, using literal `16444`.
The fresh diagnostic reset stops before `16128 LDRH R2,[R2]`, with R2 zero.
Without that diagnostic stop, the vector halfword `F018` supplies a packet
length of F0. Native stores at `16130` and `16140` append length F0 and pointer
zero. Together with the two-word 0231 packet, this requests 242 TX words.

Original `13080 -> 16A2E -> 5724` rejects that request because the transmit
window holds 127 words. The native error path reports `20/B801` through
`16A3E -> 166A6 -> 1668C`. This failure does not establish a missing DSP reply.

## Configuration and initialization evidence

Both pointers have original resource initializers:

| Pointer slot | Resource | Native initialization |
| --- | --- | --- |
| `03098630` | `2117` | `CB8F5A..CB8F60`: literal `CB90E0=2108`, add F, output slot from `CB90F0` |
| `030959D8` | `2009` | `CB9144..CB9148`: ID from `CB951C`, output slot from `CB9518` |

Both call `CDB37C -> 16F96 -> 2FB28 -> C215BC`. The original wrapper selects
handles at `030986B6` for 2117 and `030986B4` for 2009. A valid getter stores
the resource base plus its index at `C2161A`; an invalid handle or index
returns an error that the wrapper checks at `17004`. Successful lookup is
not an optional-null contract.

The containing initializer `CB8D9A` is registered for native message 2626 in
state column zero at table entry `CDC474`. Dispatch uses
`DBC24 + 4*(14*38+0)`. The observed activation/control message 2627 uses the
adjacent row. This documents the original initializer and the observed zero
slots. The later [radio-reset investigation](ot715-dsp-radio-reset.md)
establishes that 3024=0 took the native return before resource opens; the
[current RF profile](ot715-virtual-radio-profile.md) supplies an explicit virtual
group and retains original initialization. This fallback does not manufacture it.

Hex-Rays folds mutable state into constants in this area, including a
misleading `"MSGOUP"` payload. All addresses and accesses above come from the
raw image.

## Explicit provisional HLE policy

This retained fallback is a **PROVISIONAL offline peripheral policy**. The exact demonstrated
first callback after completed activation may omit both uninitialized radio
packet tails:

1. Resume from `13802` at original epilogue `1381A`. The original
   `137EE PUSH` and `13800` dirty-flag store have already executed. The optional
   predecessor `1379C` is excluded by requiring its controlling flag
   `03094F9C` to be zero.
2. Resume from `16116` at original epilogue `16158`. The original
   `1610E PUSH` and `16114` dirty-flag store have already executed.

The guard must match the exact image and original code/literals, both null
configuration pointers, demonstrated native caller ancestry, completed
activation and unchanged empty queue. The second omission belongs to the
same callback as the first. Initialized configuration, another caller,
changed code or an independent repeated activation is outside this exception.

No firmware bytes, resource data, queue descriptors or return values are
fabricated. The original POP instructions unwind the original stack. The
normal policy still blocks unknown packets; it does not accept the malformed
0231 packet or the null packet. This provides no DSP execution, RF behavior,
network registration or physical radio power-state fidelity.

## Preserved native continuation

After `137EE` returns, `CC0346` selects original cleanup callback `CC02B9`
from literal `CC04BC`. Instructions `CC0358..CC0362` place it in native
completion ring `03093E7C`, incrementing producer `03093E78`. No response
opcode is registered in this immediate chain. The cleanup callback at
`CC02B8` fills the existing buffer from `03094808` with its native sentinel,
zero and FFFF regions.

With both packet tails omitted, `130B2..130BA` sees zero queued commands and
skips allocation and copying. No 0231 transfer or new mailbox completion is
needed. The original worker `C6A4` drains the completion ring on its empty-RX
path as well. Existing frame interrupts, scheduling and callbacks remain
responsible for progress; the HLE does not invoke them directly.

The captured first producer ancestry is `CC0347` then `CB4375`; the second is
`CCA2DF`, `CC0387`, then `CB4375`. At the fresh stop, state `03093965=2`,
queue selector `03093E00=1`, and the ring contains `CC02B9`.

## Validation status

Raw source evidence and the fresh pre-null diagnostic stop are confirmed.
The focused original-instruction suite passes **38 tests with no skips** on
both hook backends. It executes the original trampolines, callback bookkeeping,
dirty stores and epilogues; checks unchanged queues, templates and stack;
rejects altered caller/code/state and replay; and verifies both populated
pointer paths remain native. With the policy removed, the original producer
still demonstrates the vector-derived0231/0018 failure.
A clean reset under that earlier profile executed both omissions once and passed the former 20/B801
recovery boundary. It reaches tick7480/422 native context switches and stops
at the next unsupported clock client6. The owned GUI surface records3378
native stores; its capture is blank white, so this is not a successful UI boot.
The client6 boundary was subsequently resolved by the guarded
[activation clock policy](ot715-activation-clock.md); current startup uses the
populated RF resource route described above.
The combined offline-radio, native allocator, activation, guard, reset, machine
and factory selection passes **238 tests with no skips**; this includes the38
focused cases and must not be summed with them as a separate total.
Both91f27aa executables pass self-tests, strict OT startup/original blocker,
default1300 and LG400 regression checks. Clean staged audits pass, both frozen
HLE modules match source, and all five protected installed user files remain
unchanged. These packaged runs stop before the new omission boundary.
The earlier retained guest with vector-derived0231 data was discarded; the
reported omission result comes from a fresh reset. A later retained-guest
clock6 continuation is diagnostic evidence, separately identified in the status.

Firmware SHA256:
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Physical raw offset is PC minus `03A00000`; copied low-code offset is
`00507188 + PC`. No supplied firmware or runtime captures are committed.

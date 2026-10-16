# OT-756 fixed-address library and backing audit

This audit uses the same external 16 MiB image identified in
[reset evidence](reset-evidence.md): SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
It investigates the original strict platform stop at `0x0400EC10`. It does
not authorize another ROM alias, identify a physical mask ROM, or establish
that a separate dump is required. No additional payload was discovered.

## Original transfer and live context

**CONFIRMED — BINARY:** raw `0xB4228A..0xB42296` sets `r2=0x2C`,
`r1=0`, loads a destination into `r0`, then calls `0x03AEEF50`.
The bridge at raw `0xAEEF50` uses Thumb `BX PC`, ARM `LDR ip,[pc]` and
`BX ip`; its literal at raw `0xAEEF5C` is `0x00010E99`. The native
scatterload, rather than the host, copies the following original veneers
and their literal pool into independent low RAM:

| Raw veneer | C/decompiler label | Copied runtime veneer | State | Raw literal | Branch target |
| --- | --- | --- | --- | --- | --- |
| `0xFD03E8` | `0x30FD03E8` | `0x10E8C` | Thumb | `0xFD040C` | `0x0400E769`, Thumb |
| `0xFD03EC` | `0x30FD03EC` | `0x10E90` | ARM | `0xFD0410` | `0x0400E770`, ARM |
| `0xFD03F4` | `0x30FD03F4` | `0x10E98` | Thumb | `0xFD0414` | `0x0400EC11`, Thumb |
| `0xFD03F8` | `0x30FD03F8` | `0x10E9C` | ARM | `0xFD0418` | `0x0400EC18`, ARM |
| `0xFD0400` | `0x30FD0400` | `0x10EA4` | Thumb | `0xFD041C` | `0x0400ECE1`, Thumb |
| `0xFD0404` | `0x30FD0404` | `0x10EA8` | ARM | `0xFD0420` | `0x0400ECE8`, ARM |

Each Thumb veneer is a literal `LDR r3` followed by `BX r3`; each ARM
veneer is the corresponding ARM pair. These are explicit interworking
targets, not page-table entries or a run-time relocation list. Each of
the six exact target words occurs once in this raw image. Container
offsets are not applicable to the raw input. Copied backing is writable
RAM after native scatter and until reset; backing, permissions and
lifetime of the **target** `0x0400` region remain **UNKNOWN**.

**CONFIRMED — NATIVE_RUN:** the original reset-to-platform run stops on
an unmapped two-byte instruction fetch at `0x0400EC10` with
`CPSR=0x60000033` (Thumb SVC), `LR=0x03B42297`, `SP=0x2A34`,
`r0=0x03163D94`, `r1=0`, `r2=0x2C`, `r3=0x0400EC11`.
An independent read-only observer reproduced the stop after 581,885
instruction entries and observed no CP15 MCR/MRC instruction entries
and no stores in `[0x04000000,0x05000000)` before that stop. Instruction
entries are not a completed-instruction or physical-clock measurement.

**STRONG INFERENCE — BINARY / NATIVE_RUN:** this particular imported
operation is a bounded memory fill. The caller prepares destination,
zero byte and byte length before continuing native structure
initialization. The target implementation and complete ABI cannot be
instruction-confirmed without resolving its backing.

## Wider fixed-address library

**CONFIRMED — BINARY:** there are 68 additional systematic import
bridges, separate from the six low-code targets above. Twenty bridges
in raw `[0xC01584,0xC016C4)` use the literal pool
`[0xC016C4,0xC01714)`; 48 bridges in
`[0xC01714,0xC01A14)` use `[0xC01A14,0xC01AD4)`.
Each has Thumb `BX PC`, ARM `ORR lr,lr,#1`, `LDR ip,[pc,#offset]`,
and `BX ip`. Their target addresses span `0x04000600` through
`0x0400A118`. These specific instruction-to-literal relationships
distinguish real code imports from the many accidental `0x0400xxxx`
word patterns formed by adjacent Thumb instructions elsewhere.

**STRONG INFERENCE — BINARY:** the image intentionally imports a
fixed-address executable library. This is stronger evidence than a
single failed pointer. It does not distinguish a physical mask ROM
from a separately decoded or banked executable region.

## Alternate backing investigated

The complex OT-715 mappings were examined as a method comparison. Its
verified copied library code and `0x03C00000` executable alias are
model-owned observations; they provide no OT-756 alias delta or target
bytes. OT-756's native copy triples and clear pairs were checked
independently. None populates a destination in the `0x0400` region.

**CONFIRMED — BINARY:** simple candidate translations fail directly:

| Hypothesis | Bytes at the would-be `0x0400EC10` entry | Finding |
| --- | --- | --- |
| Full 16 MiB wrap to raw `0xEC10` | Erased bytes; the entire first raw 64 KiB is `FF` | No executable helper there |
| Upper 8 MiB wrap to raw `0x80EC10` | Zero/data followed by erased halfword | No coherent entry there |
| Main 4 MiB code wrap to raw `0xC0EC10` | Thumb `MOVS r0,#0; POP {r4,r5,r6,pc}` | Existing function tail consumes a frame absent from this call |

All 256 raw 64 KiB pages were also examined as **hypothetical** linear
placements at `0x04000000`; no placement was installed in the production
machine. **CONFIRMED — FIXTURE:** entering their would-be
`0x0400EC11` with the observed platform call frame and a 2,000-requested-
instruction cap produced zero anticipated 44-byte fills and zero complete
fill/return/register-preservation matches. One candidate returned without
filling; seven exhausted the fixture cap; the remaining candidates faulted.
This rejects those bounded candidates under the inferred fill contract.
It cannot rule out an arbitrary, unsupported bank decoder or an unknown
nonlinear mapping. Disassembly plausibility alone was not accepted as
byte-identity or mapping evidence.

Original reset makes 13 halfword writes to the presumed memory-control
register family `0x06002000..0x06002030`, including `0x8400` at `+0`,
`0x0452` at `+4/+8/+12`, `0x804A` at `+0x20`, `0x8A6A` at `+0x24`,
`0xFEFF` at `+0x2C` and `0xAA8A` at `+0x30`. Their values are
**CONFIRMED — BINARY / NATIVE_RUN**; the physical decode, banking and
permission effects are **UNKNOWN**. No word in that sequence directly
provides a source pointer, destination pointer or page-table base for
the unresolved executable region. A hardware remap could occur without
software copying bytes, so absence of a copy is not proof of absence
of an alias.

## Result and remaining boundary

No supplied-image backing for these fixed-address targets is established.
The defensible blocker is an unresolved executable library mapping/contract,
not a proven requirement for another dump. The current native run has
reached the original transfer, rather than an invalid global label
translation or a manually selected UI entry.

Any later virtual service policy must be documented independently and
guard the exact external image, original and copied veneers, mode, caller,
return frame, valid extents and current native ownership. It must not
claim recovered target instructions or physical address decoding.

The subsequently implemented [memory-import HLE policy](rom-library.md)
continues past this transfer using caller-derived contracts. Physical backing
remains UNKNOWN. Disable `rom_library_hle` to reproduce this audit's strict run.

Ignored local evidence is under
`artifacts/devices/alcatel-ot756/mapping-audit/`: the 256-candidate
`page-candidates.json` and the independent
`native-reset-observation.json`, plus their repeatable probe scripts.
The earlier bounded native context is retained in
`native-platform-007/summary.json` and its run manifest. No firmware,
decompiler excerpts or candidate payload bytes were added to source.

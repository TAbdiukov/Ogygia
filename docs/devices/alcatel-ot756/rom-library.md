# OT-756 guarded memory-import HLE

The supported external raw image is 16,777,216 bytes, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Its original code deliberately imports fixed-address functions whose backing
remains **UNKNOWN**; see the [mapping audit](mapping-blocker.md). No executable
`0x0400` mapping, recovered library instructions or replacement firmware is
installed. This model-owned HLE supplies three bounded memory contracts inferred
from original callers. Missing imported instructions do not execute.

`ot756.rom_library.RomLibrary` implements policy
`ot756-memory-imports-thumb-status-nor-array-zero-v3`. Profile setting `rom_library_hle` defaults
to `true`; setting it to `false` restores the strict missing-target stop. The
policy and setting form part of OT-756 state compatibility.

## Contracts and binary anchors

All three contracts below are **STRONG INFERENCE — BINARY**, supported by
independent original callers and their result consumption. Their implementation
is **virtual policy**, not recovered physical ROM behavior. Target addresses
below are instruction addresses; original Thumb pointers have bit zero set.

| Imported Thumb target | Copied entry / raw source | Implemented contract |
| --- | --- | --- |
| `0x0400E768` | `0x10E8C` / `0xFD03E8` | Copy `r2` bytes from `r1` to `r0`; return status zero. Overlapping byte ranges are rejected. |
| `0x0400EC10` | `0x10E98` / `0xFD03F4` | Fill `r2` bytes at `r0` with byte `r1`; return status zero. Values above `0xFF` are rejected. |
| `0x0400ECE0` | `0x10EA4` / `0xFD0400` | Move **`2*r2` bytes** from `r1` to `r0`, preserving overlapping source content; return status zero. Source and destination must be halfword aligned. |

**CONFIRMED — BINARY:** native scatterload copies raw
`[0xFD03E8,0xFD0424)` to `[0x10E8C,0x10EC8)`. The high bridges at
`0x03AEEF40`, `0x03AEEF50` and `0x03B1B1C8` lead respectively to these
copied Thumb entries. Their corresponding ARM imports at `0x0400E770`,
`0x0400EC18` and `0x0400ECE8` remain unsupported; adjacent pointers do not
establish equivalent ARM bodies.

The following independent instruction relationships establish the contracts:

- Byte-copy callers at raw `0xFCD7CA` and `0xFCE2FC` pass twice/four times
  the pixel width and advance row pointers by twice/four times their stride.
- Halfword-copy caller `0x03B2C856` passes pixel width while advancing row
  pointers by twice their stride. Record deletion at `0x03C23A22` and insertion
  at `0x03C23CF4` require overlap in opposite directions. Treating `r2` as bytes
  would truncate those moves.
- Original copied wrappers at raw `0xFE3134`, `0xFE3158` and `0xFE317C`
  compare returned `r0` with zero and report nonzero status. Independent callers
  at `0x03B296D6`, `0x03B7EB04` and `0x03B7EB46` consume the same convention.
  Returning a nonzero destination would take error paths.
- Original fill callers supply zero, `7`, `0x80` and `0xFF`, including raw
  `0xCD8EF2`, `0xAEE13C` and `0xC474E6`. No instruction evidence authorizes
  truncating higher argument bits or inventing failure codes.

The C loses these import arguments; it serves as navigation only. Bounded
instruction spans, hashes and source-line anchors remain in ignored
`artifacts/devices/alcatel-ot756/hle-investigation/contracts.md` and
`validated-callers.json`, rather than copied source excerpts in this guide.

## Execution guards and limits

The assist intercepts only the three original copied Thumb `BX` instructions
at `0x10E8E`, `0x10E9A` and `0x10EA6`, after their native literal loads.
Before mutation it verifies exact image identity, completed virtual remap,
Thumb SVC state, instruction width, target register, the full copied veneer/pool
and the corresponding original high bridge. The original Thumb `BL` immediately
before LR must decode to that bridge or the corresponding copied entry; its
bytes must match their hash-checked original or individual copied backing.
Aligned SP must have bounded ordinary writable RAM backing.

The complete destination must lie in ordinary writable RAM. Every native copied
span and the word at active SP are excluded from destination writes. Sources
must be bounded ordinary RAM or verified upper ROM. MMIO, NOR command/status
traffic and other apertures are excluded. Address/count wrapping, unsupported
alignment, modified veneers and foreign callers fail diagnostically. A genuine
halfword-copy caller at `0x03B5FBFE` uses source `0x0600F804`; that requires a
separately established device contract and cannot bypass the bus through HLE.

All guards are checked before mutation and checked again at completion. Copy
operations snapshot the source before writing, preserving halfword overlap;
executable RAM writes use the shared translation-invalidation facility.
Returning zero while preserving other registers, flags and banked state is
conservative **virtual policy**. Physical scratch-register changes, flag effects,
failure statuses and timing remain **UNKNOWN**. Zero-count calls are rejected
except for the individually guarded table-growth caller described below.
No clock calibration, IRQ-gate
effect or scheduler operation is attributed to these imports.

## Observed continuation and remaining imports

The first policy admitted only ordinary RAM and original upper-ROM copy
sources. After native LCD initialization, copied caller `0x13AAA` (raw
`0xFD3006`) calls the same original copy veneer with source `0x0281FFF8`,
length 8, and destination `0x29A4`. Its original Thumb BL returns to `0x13AAF`.
This new source route is **CONFIRMED — BINARY / NATIVE_RUN under virtual board
and HLE policies**; the absent helper's physical read widths remain **UNKNOWN**.

The revised policy permits a bounded source in the existing lower NOR bank
only when the captured `NorFlash` object is exactly the machine's owned flash,
with the supported image/baseline, idle ARRAY mode, no command phase/owner,
no pending operation (including suspended erase), and no unfinished bus write.
Completion rechecks these conditions before any destination write. Every byte
comes through `NorFlash.read(address, 1)`, including committed deltas; raw mapped
MMIO bytes are never substituted. Width 1 is **virtual source-read policy**,
not a claim about unavailable imported instructions. The helper issues no NOR
write, time advance, status acknowledgement or persistence operation.

The captured NOR reference participates in state ownership validation. A status,
busy, suspended, foreign or changed-before-completion source fails atomically.
The source bank ends at `0x03000000`; that exclusive end is independently valid
main RAM and must follow the ordinary RAM path rather than be misclassified
as a NOR boundary failure. Evidence and focused guard results remain ignored
under `hle-investigation/nor-array-source/`.

**CONFIRMED — BINARY / NATIVE_RUN under virtual board and HLE policies:**
the subsequent original-reset continuation reaches byte-copy caller
`0x03B729F6`, returning to `0x03B729FA`, with `r2=0` and the absent old-table
sentinel `r1=0xFFFFFFFF`. Original routine `[0x03B72978,0x03B72B18)` loads the
copy length as four times its native record count, source from the old-table
pointer, and destination from its allocation result at `[SP+4]`. It issues the
copy unconditionally, then skips freeing the sentinel and publishes the new
pointer itself. This caller does not consume the helper's return value.

Policy v3 permits a zero-byte no-op only for this exact original caller and
sentinel. It verifies the complete routine and literals, a bounded aligned
native record containing pointer `0xFFFFFFFF` and count zero, a bounded stack
frame whose allocation cell equals the destination, and the existing RAM/code
lifetime guards. The no-op accesses neither source nor destination data and
does not invoke a zero-length memory read, write or cache invalidation. Status
zero and register preservation remain **virtual policy**; allocation and pointer
publication execute as native instructions. All other zero-count calls remain
unsupported. Its zero-byte history record is accepted only for this original
caller/sentinel relationship; later native record updates do not invalidate
that historical event. Controlled tests are distinct from the native reset run.

**CONFIRMED — CONTROLLED NATIVE_RUN UNDER HLE:** first-fill probes returning
zero, one or the destination produced the same checked RAM and subsequent
original path, ending at the next unauthorized call. That first caller ignores
the result; this experiment alone cannot select its ABI. The independent
zero-status consumers above justify the implemented return policy.

The first enabled original-reset continuation, `hle-first-resume`, completed
eight HLE fills totaling 328 bytes and reached a new strict stop: halfword store
`0x10` to `0x06000010` at Thumb SVC PC `0x03BB904A`. This confirms progress
through original surrounding code **under the stated HLE policy**. It does not
execute absent target instructions or establish native task dispatch, Home,
LCD output or a later milestone. Run results and subsequent blockers belong in
[status](status.md).

**STRONG INFERENCE — BINARY:** 68 other systematic imports group into 20
GIF-derived and 48 JPEG-derived decoder/utility APIs. Caller analysis supports
27 individual contract candidates; 41 remain **UNKNOWN**. JPEG construction
passes version `62` and structure size `460`; GIF construction supplies original
memory/file read callbacks and returns an object whose dimensions, palettes and
source ownership are consumed by native instructions. Naming comparisons with
the [GIF API](https://giflib.sourceforge.net/gif_lib.html) and
[JPEG utilities](https://raw.githubusercontent.com/libjpeg-turbo/libjpeg-turbo/1.5.3/jutils.c)
do not identify the absent firmware implementation or version.

These codec services are not implemented by this memory policy. A boolean ready
or success response cannot supply actual parsed tables, decoded rows, native
allocations, callback completion or cleanup. Any later endpoint needs its own
bounded contract, guards and execution evidence; no whole-library success
fallback is authorized by these findings.

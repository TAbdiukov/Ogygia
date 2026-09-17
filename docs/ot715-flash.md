# OT-715 NOR, persistence and the missing resource tail

The NOR command backend runs real guest transactions. It contains no embedded
firmware, inferred chip identity, blanket success response or fixed writable
partition. Source addresses here are canonical (`0x03000000 + file offset`),
unless explicitly called physical/runtime.

## Commands confirmed from original instructions

The raw Thumb routine at `0x035FD024` aligns its target down to a 4 KiB command
page and executes these **halfword** stores:

| Operation | Sequence |
| --- | --- |
| Reset array mode | `F0` at command page + `AAA` |
| Block unlock | `AA` at +`AAA`, `55` at +`554`, `60` at +`AAA`, `D0` at target |
| Sector erase | `AA`, `55`, `80`, `AA`, `55` at those same unlock addresses, then `30` at target |
| Program, in `0x035FD0AE` | `AA` at +`AAA`, `55` at +`554`, `A0` at +`AAA`, then one data halfword at target |

The second unlock byte offset is **`0x554`**, unlike W5200's established odd
`0x555` address. All stores above are binary-confirmed `STRH`; the device rejects
unsupported write widths and alignment. Reset commands `F0` and `FF` are data
when they are the data phase of a program transaction.

The erase loop at `0x035FD070..088` polls DQ7 and then DQ5, including the final
DQ7 recheck after a possible failure. The programmer at `0x035FD14C..172`
instead reads pairs of DQ6 toggle bits and checks DQ5 if they differ. The
decompiled C lost part of that polling and some unlock writes. Both loops must
be satisfied by causal status transitions rather than array data alone.

The original programmer also disproves the C representation's apparent fixed
destinations. At `0x035FD108..12A` it loads its current destination through
`u32[0x03000018]` and its source through `u32[0x0300001C]`; neither `0x000100A4`
nor `0x0E1E0004` is a universally established flash/data mapping from those
decompiled expressions. No low-address NOR mapping is installed on that basis.

## Device policies and unresolved hardware

`ot715.flash.NorFlash` retains these separately classified behaviors:

- **CONFIRMED:** command values/order, aligned halfword accesses, command-page
  arithmetic, DQ6/DQ7/DQ5 consumers, original success/failure returns.
- **STRONG INFERENCE:** one-to-zero NOR programming; `60/D0` unlocks a configured
  sector. An unlock never overrides host protection or grants a writable range.
- **TENTATIVE:** bounded operation latency measured by explicit `advance()`
  ticks or status-read count; the exact physical program/erase durations are
  unknown. DQ6 toggles, DQ7 complements expected data and DQ5 remains clear
  until an operation finishes in error. Errors remain visible until reset.
- **Engineering policy:** program/erase bytes commit at completion, not when
  their commands are issued. Reset during an unfinished transaction discards
  uncommitted work. Only committed bytes are eligible for persistence.
- **UNKNOWN:** chip identity, full writable partition layout, historical sector
  geometry, additional command sets and physical status timing.

Uniform or nonuniform erase geometry is configurable. If no geometry is
provided it stays `None`, and erase/block-unlock commands give an explicit
diagnostic. Ordinary array reads and protected program polling do not require
invented sector sizes. No address is writable until explicitly included in
`writable_ranges`. Read-only mode adds an independent protection layer.

The identification routine `0x0350F194` accesses physical `0x03A00000`, first
trying `98` and then an `AA/55/90` family. It branches for several manufacturer
and device IDs. This proves the probe addresses and alternatives, not which
chip the supplied handset has. `AUTOSELECT` reads require explicit
`manufacturer_id` and `device_id`; `QUERY` reads require explicit `query_words`.
An unconfigured identification word traps. The backend does not return a
fabricated known chip, empty query table or unconditional success.

## Physical image mapping and resource evidence

Boot stopped at runtime Thumb PC `0x03C2145A` reading `0x03BFC014`. The original
instruction is `LDR r2,[r1]`; its resource-head literal at canonical
`0x03221760` is exactly `0x03BFC014`.

Mapping `physical = 0x03A00000 + file_offset` makes the raw records coherent:

| Physical record | Raw offset | Next record | Tag | Type |
| --- | --- | --- | --- | --- |
| `0x03BFC014` | `0x1FC014` | `0x03BF0014` | `0x70` | `0x1000` |
| `0x03BF0014` | `0x1F0014` | `0x03BF0120` | `0x72` | `0x1000` |
| `0x03BF0120` | `0x1F0120` | `0x03BF0754` | `0x73` | `0x1000` |
| `0x03BF0754` | `0x1F0754` | `0x03F60014` | `0x74` | `0x1003` |

Further links traverse physical `0x03F6xxxx`, `0x03AFxxxx`, and `0x03B0xxxx`
through `0x03BExxxx`. This supports an image-backed physical view of the complete
6 MiB external image at `0x03A00000..0x03FFFFFF`, protected by default. The first
2 MiB physical view must stay separate from the initialized writable RAM at canonical
`0x03000000..0x031FFFFF`; aliasing it to mutated working RAM would corrupt
resources. The upper 4 MiB can share the already established code/resource
backing at canonical `0x03200000..0x035FFFFF`.

That resource chain ends with:

```text
0x03B77B6C (tag 0x71)
    -> 0x03BEFF30 (tag 0x16)
        -> 0x03FFE014 (erased bytes, next = 0xFFFFFFFF)
```

The original lookup seeks tag `0x10` and dereferences that erased next pointer.
The observed image does not supply a valid required record in this chain.
The separate validator `0x0321C390` expects a resource block at physical
`0x03FFE000`, with length at +8, `AA55` at +12, a checksum at +14 and payload
at +20. Those raw bytes are erased. This is evidence for missing/overlaid
board or factory resources; exact provenance remains **UNKNOWN**.

An isolated diagnostic changed only the in-memory tail-next word to zero,
leaving all instructions and the external image unchanged. Original lookup
then stored invalid handle `0x32` and returned error `0x10003420`. Its caller
at `0x0321C822` immediately invoked the firmware reporting path through
`0x03241400` with arguments `0x10003001, 0x80`, subsequently reaching an
unimplemented UART read. Required opens for tags `0x11`, `0x12`, `0x13` and
`0x17` follow in the caller but were not reached. An empty-tail substitution
therefore does not establish a usable firmware fallback and is **not a
production HLE path**. Neither assertion bypass nor invented resource contents
are justified by this evidence.

## Persistence and machine binding

The constructor accepts absolute physical `base` and `size`, optional external
`initial` bytes of exactly that size, optional `sector_size` or `sector_sizes`,
an optional state `path`, and explicit `writable_ranges` as pairs of start and
exclusive end addresses. `fresh=True` ignores prior saved state;
`read_only=True` prevents host saving and programming. The default writable
range list is empty.

Relevant methods and integration points:

| API | Contract |
| --- | --- |
| `read(address, width)` | Guest array/status/ID access returning an integer; read widths 1/2/4 |
| `write(address, width, value)` | Original aligned halfword command or program transaction |
| `array_read(address, width)` | Committed array integer without status overlay |
| `data` | Committed bytearray; slices provide bytes for executable backing synchronization |
| `advance(ticks)` | Deterministic bounded completion; no clock-frequency claim |
| `on_change(address, bytes)` | Optional callback only after a committed mutation |
| `last_change` | Most recent committed `(address, bytes)` or `None` |
| `save()` | Atomic state replacement; returns whether anything was saved |
| `snapshot()` | Geometry, protection, pending operation and completion/error counters |

A machine owns executable memory mappings and aliases. If commands/status are
observed through executable NOR, preserve committed backing bytes while
intercepting command stores and temporarily exposing status reads. Normalize
alias addresses to the same physical device before dispatch; synchronize
committed changes back to all executable views and invalidate translated code
when appropriate. Merely placing the entire image in a non-executable MMIO
window would not support normal instruction fetches.

The integrated `FlashBus` binds the full physical `03A00000..03FFFFFF` image
and its canonical executable view to this device. Original stores run with their
architectural width; transient command/status bytes are restored before the next
instruction and at stopped run boundaries. Only committed NOR changes update all
views and invalidate executable translations. The default profile specifies no
writable ranges and no erase geometry. Explicit `flash_writable_ranges` and
`flash_sector_size` are experiment settings, not inferred handset partitions.

CLI state defaults to `OUTPUT/ot715.nv`. `--fresh-nvram` ignores saved deltas
relative to the supplied image for this run; saving replaces the previous state.
`--read-only-nvram` prevents programming and saving, so combining the two flags
leaves the existing saved state file intact.
The state path is rejected if it would replace the input firmware. No unchanged
image copy is written to NVRAM.

Saved state is versioned JSON containing the baseline SHA-256, mapping/geometry
and only changed byte runs. It does not serialize unchanged firmware or complete
ROM sectors. Loading rejects mismatched baselines, geometry, overlapping,
out-of-bounds or protected deltas. Saving uses a same-directory temporary file,
flush/fsync and atomic replacement; failed replacement retains the previous
state. State files are external runtime artifacts and must not enter commits.

## Validation

All 19 checks in `tests/test_ot715_flash.py` passed with `OT715_FIRMWARE` pointing
to the supplied external raw image. Four checks execute the original
`0x035FD024`/`0x035FD0AE` routines unmodified, with isolated retained clock
registers and a synthetic explicitly configured NOR bank. Successful erase and
program return native `0x80` and commit the expected bytes; read-only attempts
return native `0x81` and preserve the array. This establishes original command
and polling compatibility, not a historically verified handset partition.

Other checks cover delayed commit, DQ6/DQ7/DQ5, write protection, nonuniform
erase boundaries, unknown geometry/IDs, strict widths, command-bank offsets,
atomic failure, power interruption before commit, fresh state and restart
persistence. External checks skip when `OT715_FIRMWARE` is unset; a skipped
firmware check is not a pass. The full phone boot still requires the missing
resource issue and any subsequent device blockers to be resolved.

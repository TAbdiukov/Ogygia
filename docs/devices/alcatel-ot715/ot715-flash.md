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

The standalone unlock routine at canonical `0x035FC774`, copied to runtime
`0x0004218C`, emits `F0/AA/55/60/D0/F0` for each target. The failing D0 store was
observed at runtime `0x000421CE`. It performs no status poll and returns zero
through its original instructions. Runtime `0x03C12F00` copies the 28-byte
compiled descriptor at physical `0x03C46FC4`, increments its halfword count at
+8 from 14 to 15, and invokes this routine. The descriptor supplies base
`0x03A00000` and stride `0x10000`, establishing fifteen unlock targets through
`0x03AE0000`. The next descriptor is identical. This confirms requested storage
region spacing, not the erase geometry of the complete 6 MiB device.

## Bounded filesystem data partition

The original mounted descriptor pointer at `0x0300002C` resolves to
`0x03C46FC4`. The first fields are `u32 base=0x03A00000`,
`u32 stride=0x10000`, `u16 final_index=14`. These are original image data,
not replacement factory resources.

The raw range checks at `0x03C12F30..44` (erase) and
`0x03C12F5C..76` (program) compute `(final_index+1)*stride`. Program rejects
`offset+length > 0xF0000`; erase rejects `offset >= 0xF0000`. The program
wrapper adds the descriptor's physical base before calling the low NOR driver.
This establishes the software's writable storage extent as
`[0x03A00000, 0x03AF0000)`, excluding the endpoint.

The formatter at `0x03C0BC60` supplies further erase evidence:

- `0x03C0BC94..BCA0` calls the erase wrapper with `index*stride`.
- `0x03C0BD0A..12` iterates indices 0 through 14.
- After erase, it writes an eight-byte footer at `(index+1)*stride-8`.
- The low driver's mode-zero path issues the actual sector-erase `30` command,
  then executes the original DQ7/DQ5 polling loop.

**CONFIRMED:** the firmware uses fifteen 64 KiB filesystem blocks and bounds
its native program/erase wrappers to this extent. **STRONG INFERENCE:** each
of those commands erases one 64 KiB data sector. This does not establish
geometry in the remainder of the NOR. Physical `0x03AF0000` begins an original
resource container with its `AA55` header and tag `0x18` record; it is protected.
Code, other resources and the erased factory tail at `0x03FFE000` stay outside
the writable extent.

The first observed native write was a one-byte metadata change at
`0x03A101FE`. At `0x03C0FC94..FCA8`, original instructions construct byte `7F`
and pass length one to the filesystem wrapper. The RAM source was
`0x0307041A` (`7F 0E`), but the copied programmer at `0x00041CA8..CC6`
explicitly masks the unused second byte with `FF00`. It ANDs this with the
existing `FFFF` and issues a halfword program of `FF7F` at `0x00041CFE`.
Consequently only the first destination byte changes, `FF -> 7F`; the adjacent
byte stays `FF`. The scoped byte-extraction compatibility policy is separate
from NOR transactions; it neither grants writes nor substitutes a program result.

The OT compatibility profile enables this data partition by default. Its
`flash_writable_ranges=null` selects the partition only when factory fallback
is enabled; an explicit empty list protects everything, and strict mode has
no automatic writable range. `flash_sector_size=null` selects only this
partial geometry in compatibility mode. An explicit full geometry or writable
range remains an experiment override. Standalone `NorFlash` retains its
protected, unknown-geometry defaults. All operations still require original
commands, bounded delayed completion and successful status polling.

## Device policies and unresolved hardware

`ot715.flash.NorFlash` retains these separately classified behaviors:

- **CONFIRMED:** command values/order, aligned halfword accesses, command-page
  arithmetic, DQ6/DQ7/DQ5 consumers, original success/failure returns.
- **STRONG INFERENCE:** one-to-zero NOR programming; `60/D0` unlocks a configured
  sector. An unlock never overrides host protection or grants a writable range.
  With an already-empty model lock set, unlock leaves that set unchanged and
  needs no sector extent. The trace records this explicitly, including unknown
  geometry and a null sector identifier where no geometry was configured.
- **TENTATIVE:** bounded operation latency selected in device-time ticks;
  exact physical program/erase durations remain unknown. DQ6 toggles, DQ7
  complements expected data and DQ5 remains clear until completion in error.
  Errors remain visible until reset. The default OT machine retains a bounded
  status-read fallback pending calibrated latency and native startup validation;
  `nor_deadline_clock=true` is a non-default deadline-only experiment.
- **Engineering policy:** program/erase bytes commit at completion, not when
  their commands are issued. Reset during an unfinished transaction discards
  uncommitted work. Only committed bytes are eligible for persistence.
- **UNKNOWN:** chip identity, writable partitions beyond the evidenced filesystem, historical sector
  geometry, additional command sets and physical status timing.

### Autonomous completion and original post-load waits

The original final program-data store or erase `30` starts the operation.
Unlock/setup stores lack the complete request; a later poll/HLE does not
create it. The explicit `nor_deadline_clock=true` profile experiment constructs
`NorFlash(busy_reads=None)`, so status
traffic cannot spend device time, commit array bytes or make persistence
eligible. Independent `advance(board_ticks)` completes the staged operation
at its retained deadline. The previous positive read budget could complete
work before that deadline solely because firmware polled frequently. Existing
device-time latency is unchanged and remains provisional.

The positive `busy_reads` fallback is not physical NOR timing. The OT default
retains its existing value `4` (`nor_deadline_clock=false`), because the unchanged
two-phase deadline failed native startup-audio validation. Physical duration,
subphase timing and CPU-work accounting remain unresolved. Full-phone states
retain staged bytes, deadline and remaining read budget; archive configuration
binds `nor_completion_clock=board-time` or `status-polls-or-board-time` and
rejects mismatched device/in-flight policies. Committed-byte NVRAM persistence
remains separate from those full-phone states.

In the deadline experiment, `NorPollWait` observes only original supported-image
busy loads. It verifies
the original poll bytes, Thumb mode, operation/address and base/register
predicates, then permits the actual load to commit its busy value before
yielding at the unchanged successor PC. A second guard checks all resulting
registers/flags and the same still-pending deadline. The native status branch,
DQ6 pair comparison, DQ5 recheck and retry still execute; no return value or
successful completion is substituted.

| Original poll | Canonical/physical site | Copied site |
| --- | --- | --- |
| Direct program pair | `035FD14E` / `03FFD14E` | — |
| Direct erase | `035FD070` / `03FFD070` | — |
| Main program first/recheck | `035FC402/512` / `03FFC402/512` | `041E1A/041F2A` |
| Main erase first/recheck | `035FC3A6/4B2` / `03FFC3A6/4B2` | `041DBE/041ECA` |
| Main program after pending IRQ | `035FC680` / `03FFC680` | `042098` |

The copied main helper is a separate raw routine: its program-data store
`041CFE` maps to raw `5FC2E6` / physical `03FFC2E6`, not direct-driver
`035FD12A`. These are nineteen address forms across direct, physical and copied
instructions. The final program pair `5FC67E/680` is a normal busy path after
the helper observes eligible pending IRQ bits at `060028A8/AC`; it is not
confined to recovery. Its observer requires mode `r6=1`, DQ6 mask `r7=40`,
the complete original branch/poll region and its IRQ, memory-timing and gate
literals, as well as an unchanged original physical source. Program mode two
and unsupported consumers retain native polling and strict command guards.
At a proved pending-operation wait, deterministic pacing advances a
bounded board event step; elapsed pacing spends actual board-time debt clipped
to the nearest deadline. CPU/calibration work and their fractional remainders
receive no credit. A retained frame cannot freeze this exact NOR deadline;
its cause still coalesces and firmware alone acknowledges/unmasks it. This is
not a general frame-barrier change or a physical clock-rate claim.
The accounting consequence of pausing modeled CPU-work timers during these
waits is also experimental: isolated register/deadline tests do not establish
full-phone timing fidelity, and the default profile does not enable this path.

Erase-suspend `B0` at raw `5FC586` / copied `041F9E` and resume `30` at
raw `5FC332` / copied `041D4A` still require unrecovered access, remaining-time
and reset semantics; unsupported forms trap. The observed block-unlock routine
has no status poll. Empty-lock-set changes perform no array operation; physical
latency for nonempty unlocking remains unknown.

### Geometry and identification boundaries

Uniform, nonuniform or partial erase geometry is configurable. If no geometry is
provided it stays `None`, and erase commands give an explicit diagnostic.
With partial geometry, addresses outside its regions remain unknown even if
another region has established sectors. Geometry never grants write permission.
Changing an existing block lock also requires geometry; idempotent unlock of
an empty lock set does not. This operation changes no array bytes and invents
neither an erase boundary nor a program/erase success status. Ordinary array
reads and protected program polling do not require
invented sector sizes. No address is writable until explicitly included in
`writable_ranges`. Read-only mode adds an independent protection layer.

The identification routine `0x0350F194` accesses physical `0x03A00000`, first
trying `98` and then an `AA/55/90` family. It branches for several manufacturer
and device IDs. This proves the probe addresses and alternatives, not which
chip the supplied handset has. `AUTOSELECT` reads require explicit
`manufacturer_id` and `device_id`; `QUERY` reads require explicit `query_words`.
An unconfigured identification word traps. Strict mode and standalone NOR
devices retain that policy. The default compatibility board now explicitly
configures the narrow virtual identity below.

## Provisional virtual identity

After the UI's original held-key startup check, the firmware reaches copied
routine `0000800C..000081F8` (raw source offset `00507188 + runtime PC`). This
is an identification/opaque-byte probe, not a CFI geometry reader. Native code
writes `98` at `03A00AAA`, reads two identity halfwords at `03A00000/2`, and
resets with `FF`. One supported pair is `20:A0`. That branch selects a second
`98` transaction at `03A000AA`, reads eight halfwords at `03A0010A..03A00118`,
resets with `FF` at `03A0010A`, and emits each halfword's high byte then low
byte into a sixteen-byte output. These addresses, widths and branches are
**CONFIRMED** by original instructions.

Only the exact-image OT compatibility board configures query offsets `0=20`,
`2=A0` and those eight identity words. Investigation of physical `*#06#` proves
that the first eight bytes are packed equipment identity. The preceding ASCII
`OT715EMU` encoding made the original converter stop before writing scratch,
which its native caller then displayed. The corrected synthetic query bytes
are `9A09170500000031` followed by the unchanged opaque suffix `00000001`.
Native conversion/checksum produces `990715000000013`. No checksum, comparison,
return, instruction or security outcome is replaced. See the
[complete source path and lifecycle](ot715-imei.md).

This is **PROVISIONAL** virtual hardware data. The actual chip model and OTP
identity are **UNKNOWN**. The chosen query pair supplies a supported command
personality; it does not establish physical chip geometry. It changes no array
bytes, sector permissions, program/erase timing, status bits, storage format or
locking. Other query offsets/widths remain explicit diagnostics, and the
separate `AUTOSELECT` identity remains unconfigured. The snapshot and `hle`
trace identify the synthetic policy. Save states bind the corrected encoding;
archives with the preceding ASCII factory cache are rejected.

`test_ot715_flash_identity.py` passes twelve external-image checks. Both backends
execute the original copied probe repeatedly and the original interworking
caller/memcpy. They verify the ten halfword reads, four command/reset stores,
exact sixteen-byte and length-prefixed eight-byte results, restored clocks and
interrupt gate, array/alias bytes unchanged, and no program/erase completion.
Unknown fields/widths and strict-mode/standalone defaults remain diagnostic.
The existing flash, bus and resource-probe suites also pass73 checks.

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
6 MiB external image at `0x03A00000..0x03FFFFFF`, initially protected during
bring-up. The current compatibility profile enables only the evidenced data
partition described above. The first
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
production HLE path**. The subsequently authorized, guarded data fallback is
documented in [factory resources](ot715-factory-resources.md). The external image
and physical raw-NOR header remain erased, and that tail remains protected from
guest writes. Current ARRAY/resource reads expose a guarded virtual container
with a valid native checksum and [battery calibration](ot715-virtual-battery.md);
the initial invalid virtual-header policy is historical.

## Persistence and machine binding

The constructor accepts absolute physical `base` and `size`, optional external
`initial` bytes of exactly that size, optional `sector_size`, `sector_sizes`
or `sector_regions`,
an optional state `path`, and explicit `writable_ranges` as pairs of start and
exclusive end addresses. `fresh=True` ignores prior saved state;
`read_only=True` prevents host saving and programming. The default writable
range list is empty.

`sector_regions` contains ordered, disjoint absolute
`(start, exclusive_end, sector_size)` tuples. Each region expands into its own
aligned sectors; holes and the trailing device extent remain unknown. It is
mutually exclusive with full-device `sector_size`/`sector_sizes`. Lock indices
refer to the known sectors in ascending address order. The partial OT data
configuration is `((0x03A00000, 0x03AF0000, 0x10000),)`.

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
views and invalidate executable translations. The machine selects the bounded
filesystem policy above; the backend itself does not infer permissions from
an image. Explicit `flash_writable_ranges` and `flash_sector_size` remain
experiment settings.

CLI state defaults to `OUTPUT/ot715.nv`. `--fresh-nvram` ignores saved deltas
relative to the supplied image for this run; saving replaces the previous state.
`--read-only-nvram` prevents programming and saving, so combining the two flags
leaves the existing saved state file intact.
The state path is rejected if it would replace the input firmware. No unchanged
image copy is written to NVRAM.

Saved state is versioned JSON containing the baseline SHA-256, mapping/geometry
and only changed byte runs. It does not serialize unchanged firmware or complete
ROM sectors. Loading rejects mismatched baselines, geometry, overlapping,
out-of-bounds or protected deltas. Partial region metadata is included in the
geometry check. A verified state with **no changed bytes** may migrate geometry
metadata after format, base, size and baseline SHA-256 match. This permits old
protected bring-up runs to adopt the evidenced data partition. Loading leaves
the existing file untouched; only a subsequent save rewrites its metadata,
and read-only mode preserves it. A nonempty delta with changed geometry still
fails validation. Saving uses a same-directory temporary file,
flush/fsync and atomic replacement; failed replacement retains the previous
state. State files are external runtime artifacts and must not enter commits.

## Initial validation (historical)

All 40 checks in `tests/test_ot715_flash.py` passed with `OT715_FIRMWARE` pointing
to the supplied external raw image. Five checks execute the original
`0x035FD024`/`0x035FD0AE` routines unmodified, with isolated retained clock
registers and a synthetic explicitly configured NOR bank. Successful erase and
program return native `0x80` and commit the expected bytes; read-only attempts
return native `0x81` and preserve the array. A partial-geometry case confirms
the original erase loop succeeds while adjacent unknown geometry stays strict.
Three further checks execute the original filesystem wrappers with the original
descriptor, proving boundary rejection and the empty-write endpoint behavior.

Other checks cover delayed commit, DQ6/DQ7/DQ5, write protection, nonuniform
erase boundaries, unknown geometry/IDs, idempotent unlock with unknown geometry,
unchanged host protection after unlock, individual configured sector locks,
strict widths, command-bank offsets,
partial geometry and its gaps, safe empty-state migration, atomic failure,
power interruption before commit, fresh state and restart persistence. External
checks skip when `OT715_FIRMWARE` is unset; a skipped firmware check is not a
pass. The current full-phone milestone is recorded in `OT715_STATUS.md`.

Four external-firmware checks in `tests/test_ot715_flash_machine.py` also pass.
The default-machine test boots from the real reset vector through the original
filesystem metadata program, stops at its native return, and observes one
successful delayed transaction with status polls. It saves the single `7F`
byte delta at file offset `0x101FE` and constructs a fresh machine against that
state. The restarted physical array contains exactly that change; initialized
RAM remains separate, and the entire code/resource area plus erased factory
tail still matches the input. The input file is unchanged. This proves native
NOR persistence across machine restart, without claiming that all settings or
application save flows have been exercised.

The other three checks execute the original NOR programmer through the machine
bus with explicit-empty writable ranges, strict defaults, and read-only mode.
Each reaches native return `0x81`, records one failed protected transaction,
and leaves all image bytes intact. Strict mode also retains unknown geometry;
read-only mode writes no state file. These checks use a bounded isolated caller
and retained external-memory timing configuration rather than booting unrelated strict
resource paths.

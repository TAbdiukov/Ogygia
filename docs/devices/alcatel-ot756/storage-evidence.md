# OT-756 selected NOR software and user-volume contract

These findings concern the exact external image identified in
[reset evidence](reset-evidence.md). No image, factory payload, supplied C,
personal phone data or storage capture is packaged. All intervals are half-open.
Physical manufacturer/device identification remains **UNKNOWN**.

## Selected executable algorithm

**CONFIRMED — BINARY:** raw `0x7FF800` contains header `FT17IN03`, size
`0x55C`, followed by these original odd Thumb function pointers:

| Header offset | Data pointer | Raw code offset | Role established by instructions |
| --- | --- | --- | --- |
| `+0x34` | `0x02FFF845` | `0x7FF844` | Unlock and erase one addressed block, poll status |
| `+0x38` | `0x02FFF88F` | `0x7FF88E` | Program halfwords using source/destination cells `0x501C/5018` |
| `+0x3C` | `0x02FFF92D` | `0x7FF92C` | Interruptible erase/program/copy, including suspend/resume |
| `+0x40` | `0x02FFFD2D` | `0x7FFD2C` | Unlock a descriptor's blocks |

Native `0x03B479B2` reads this actual header and caps the copy length to
`min(header_size-0x10,0xAAC)`, which is `0x54C` here. It arranges a native
copy of `[0x02FFF844,0x02FFFD90)` and installs four pointers at
`0x033C12E8/E4/EC/F0`, at offsets `0/0x4A/0xE8/0x4E8` from its selected
destination. The source maps to raw `[0x7FF844,0x7FFD90)` within the separate
factory-data window. Allocation and copied-code lifetime remain guest-owned;
an isolated fixture's manually chosen destination does not prove boot reachability.

**CONFIRMED — BINARY:** these selected instructions use halfword NOR
transactions: `FF,60,D0,FF` unlocks, `20,D0` initiates erase, `40,data`
initiates programming, `70` selects status, ready is bit `0x80`, erase/program
error masks are `0x3A/0x1A`, `50` clears status and `FF` selects array mode.
The extended routine also uses `B0` suspend and `D0` resume. This establishes
the selected **software status-register family**, not a physical chip identity.
The header's characters alone are not manufacturer proof.

## Native volume and protection boundary

**CONFIRMED — BINARY:** the 28-byte descriptor at raw `0xB84E30` has:

| Field | Value | Consuming instructions |
| --- | --- | --- |
| `+0`, u32 base | `0x02800000` | `0x03B7024C/256`, `0x03B70326/32A` |
| `+4`, u32 block size | `0x20000` | `0x03B70240/242`, `0x03B70310/312` |
| `+8`, u16 block count | 54 (`0x36`) | `0x03B354E6`, `0x03B7023E`, `0x03B7030E` |

Native `0x03B36734` passes that descriptor to the selected fourth callback
and then explicitly returns index zero. `0x03B354AA` stores the resulting
row pointer at `0x502C`. `0x03B70238` accepts an erase offset only below
`block_size*count`; `0x03B70304` checks program `offset+length` against the
same product and adds the native base. These are software volume bounds,
not a recovery of the chip's complete geometry.

**CONFIRMED — FIXTURE:** the original selected fourth callback executed
against the original descriptor and emitted exactly 216 halfword transactions:
for each of 54 addresses `0x02800000+n*0x20000`, it wrote `FF,60,D0,FF`.
It returned zero with a balanced native inhibit gate. This validates the
descriptor's consumption without replacing its code.

**STRONG INFERENCE — BINARY:** raw `[0,0x6C0000)` backs the native software
volume `[0x02800000,0x02EC0000)`. Its 53 non-erased sector trailers match
the format operations in native `0x03B357B8`; sector zero is erased. The
immediately following raw `0x6C0000` is a different code/data container.
No payloads or personal contents were used as documentation fixtures.

The implementation authorizes mutations only within that selected volume,
with 128-KiB erase alignment. Code, calibration and other extents outside it
are protected. Raw lower-bank offset plus `0x02800000` is an explicit bounded
bank translation, independent of the upper bank's raw `0x800000` to runtime
`0x03800000` mapping. It is not a global alias for analysis labels or RAM.

### What filesystem does the phone use?

The supported image implements a custom record-based NOR filesystem. It has
real directories, filenames, file IDs and open/read/write/close operations;
those features do not require a FAT or ext partition. No official product or
format name has been established from the inspected binary. The observed
layout and native algorithms are unlike FAT12/FAT32 or ext3.

The lower layer stores eight-byte record headers and payloads allocated in
32-byte units within the 128-KiB sectors above. Sector trailers, generation
values and logical-group mappings let the firmware locate records after they
move. Garbage collection copies live records into a spare sector, discards
obsolete versions and erases the old sector. The
[Actraiser compaction analysis](jar-transfer-evidence.md#finite-native-compaction-during-the-import-drain)
records an actual source sector whose obsolete/live accounting matches those
headers and the native collector's progress.

Above this record manager, native file and directory services implement paths
such as `/UD/JAVA` and `/UD/PHO/IMA`. The virtual filesystem also has providers
for resources such as `/SDM`; a path does not imply every provider is a writable
disk filesystem. Settings and JBlend registration additionally use numeric
properties: wrappers `03CEEBB4`/`03CEEBFC` reach `03B35E70`/`03B36050`, split
the 16-bit key into group/subgroup/entry and use the same underlying logical
record storage. JBlend's 264-byte application record is one such property.

The emulator's `ot756.nv` is a separate host container, not the phone's raw
volume. It stores a firmware identity and compressed changed sectors in JSON;
unchanged sectors come from the external firmware image. Reconstructing those
sectors over the baseline yields the phone's actual persistent array. This
explains why inspecting the `.nv` file does not reveal a FAT boot sector or
ordinary disk layout. See [shared NVRAM handling](../../shared/nvram.md).
`FT17IN03` identifies the selected program/erase algorithm header described
above; it is not an established filesystem name.

**CONFIRMED — BINARY:** the short program routine aligns its unlock start
to 8 KiB using `LSR #13` / `LSL #13` at `0x02FFF898..8A2`, and iterates by
`0x2000`. Consequently its unlock command addresses can lie inside a selected
128-KiB volume block. The endpoint accepts only these 8-KiB unlock alignments;
the addressed enclosing volume block owns the lock. Wider physical erase
address acceptance remains unverified and is rejected.

## Endpoint policy and durability

`ot756.flash.NorFlash` requires validation of the full external image before
using its raw lower 8 MiB as immutable array backing. Bounded original array
data supports byte/halfword/word reads, as required by native resource metadata
and payload access. NOR commands, status and program data require aligned
halfwords. Status reads must belong to the active transaction address.
This also applies to data loads through the protected executable backing:
the flash owner supplies its status, temporary backing is restored before
the next original instruction, and protected instruction fetch remains
restricted to idle ARRAY. The [startup regression](nor-byte-tail.md#protected-bank-startup-regression-2026-10-26)
records the original protected-write error path and focused validation.

Unlock completion is **virtual policy**: the native table callback issues
consecutive unlocks without polling, so unlock changes configuration immediately
and commits no array data. Program and erase completion require explicit
`advance(ticks)`. Their current delays, three and twenty virtual ticks, are
uncalibrated policy values. Reads and host elapsed time never finish an operation.
Busy status is zero; completed status is `0x80`; suspended erase status is
`0xC0`. Suspend retains the operation and its remaining time, and resume
continues it. Array reads while unsuspended work remains busy stop diagnostically.

### Suspended erase status clearing — 4 November 2026

The NOR-only cold restart following file import exposed an unsupported `50`
command at Q42225 with the ordinary q2000/four-tick allowance. Original FT17
bytes establish a missing suspend-cleanup transition: the copied extended
writer issues `B0` at `3C78E`, selects status with `70` at `3C792`, tests the
suspend-ready bit, then writes `50` at `3C7AA` and `FF` at `3C7AC`. A suspended
erase remains a pending operation, so the earlier busy-command guard rejected
the status clear. This failure is separate from the independently completed
file import and from the faster cold restart's Home observation.

The endpoint now accepts aligned halfword `50` only at the owned suspended
erase address. It retains the same pending erase, remaining ticks and `C0`
suspend status; it neither resumes nor completes work or writes durable bytes.
The following `FF` can expose the committed array while suspension continues.
An actual later `D0` and the remaining explicit ticks are still required for
completion. Unsuspended program/erase `50`, other owners, widths and unknown
commands remain diagnostic. The state schema and policy identity are unchanged.

With external `OT756_FIRMWARE`, `tests/test_ot756_flash.py` passes **24 checks**.
The added selected-code fixture executes the original `B0,70,50,FF` sequence
against an already pending erase and checks unchanged age, committed backing
and completion count. Separate endpoint cases cover repeated clearing,
suspended save/restore, resumed durable completion, strict rejection and `50`
as ordinary program data. This manually entered instruction fragment is a
storage ABI fixture, not a complete cold boot or physical chip-timing result.
A separate continuation from cold-fast Q10001 used future q2000/four-tick
allowances without retiming saved history. It reached Q11002 and NOR count6175
without observing another pending `50`, then stopped at its diagnostic bound.
That inconclusive replay neither reproduces the earlier failure nor establishes
a completed default-timing cold boot. Its retained report is
`file-push-20261104/busy-clear-native-001/report.json` under ignored artifacts.

### Erase completion before suspend

**Reported run.** A windowed run with `--no-fast-nor --startup-settings
optimized-always` stopped at command `B0` on `0x029C0000` after the
post-Home storage reporter reached +30,000 quanta. That address is the
start of native volume sector 14.

**Original code and controlled replay.** FT17 reads the busy bit with a
halfword load at `0x0003C660` in the boot copy. If work is waiting, it can
leave the polling loop and issue `STRH B0` at `0x0003C78E` without
rechecking whether the erase finished. It then selects and polls status
and returns the array to read mode. The same writer loops back and issues
`STRH D0` at `0x0003C614` before its next explicit status poll.
The selected-code regression runs the original function with a device epoch
just after the busy read and an unmasked deferred-work cause. It triggers the
reported command at the same address and width on the old endpoint. With
the fix, the native writer returns zero, the inhibit depth returns to zero,
and exactly one erase is durable after reloading the NOR delta.

**Virtual NOR policy.** At the same status address, when it is the start of
an unlocked erase unit and the endpoint is ready (`0x80`) with no pending
work, a late halfword `B0` in status mode and a follow-up `D0` in array
mode have no effect. FT17's explicit `70` reads ordinary ready status.
Pending erases retain the existing suspend/resume path. The save-state
identity and stored NOR fields support existing archives, including those
using `--no-fast-nor`.

Program command-looking values such as `0x0070` or `0x00D0` remain data in
the owned program phase. Attempts to set zero bits back to one fail with a
program error. Locked, protected or read-only program/erase attempts return
ready plus native error/lock bits (`0x92` / `0xA2`), and never claim completion
or create durable data. Unknown commands, including identity/CFI queries,
stop instead of selecting a fabricated chip.

Only completed operations publish changed array sectors. Their atomic
`ot756.nor-deltas` file records the firmware hash, format/policy, geometry and
compressed changed sectors; it contains no RAM or CPU snapshot. Loading
rejects foreign identity, protected sector indices, malformed compression,
duplicate sectors and excessive sizes. A failed durable replacement leaves
the operation busy and retains the previous array; completion can be retried
or reset explicitly. The supplied image is never modified.

Reset cancellation is **virtual policy**: reset discards unfinished command
phases and pending operations, returns array mode and relocks blocks, retaining
the live completed sectors, including a save-state rewind or fresh-session
baseline even when the disk holds newer deltas. Reset constructs a replacement
before retiring the active machine and does not rewrite that disk file.
Snapshots additionally cover pending operation/data ownership,
remaining ticks, suspension, status, locks and the virtual clock. Restoration
validates all fields and the firmware/policy before changing live storage and
does not write the delta file. A parent save-state adapter must reconstruct
immutable backing from the validated external image and preserve the current
storage path/read-only policy.

### Bounded host atomic-replace retry — 4 November 2026

The JAR transfer encountered Windows `WinError 5` while atomically replacing
`phone.nv` at Q228367, after 170,426 completed NOR operations. The retained
incident is in `jar-push-20261104/shared-menu-install-001.log`, line 1223.
Subsequent host UI polls retained the same native quanta: this was a host
persistence failure with an unfinished original operation, not evidence that
the firmware had completed its cleanup or Java installation. Its continuously
owned pending operation had already reached zero remaining ticks.

`NorFlash._persist` now retries only `PermissionError` carrying Windows error
5, 32 or 33. It reuses the same closed, flushed and fsynced candidate for at most
six replacement attempts, with five host waits totalling 0.385 seconds. The
candidate remains in the destination directory; the implementation does not
delete the existing storage file or replace it with a partially written one.
Other errors and persistent sharing/access failures retain the diagnostic.

Host waiting advances no guest clock, native task or flash request. Live
sectors, the encoded-sector cache, ready status and completion count publish
only after persistence succeeds. Exhausting the retries preserves the prior
completed backing and the same unfinished native operation. Once the host
obstruction is removed, `advance(0)` may retry that already aged operation;
it supplies no new timing credit, command or reconstructed request history.

With external `OT756_FIRMWARE`, the combined `test_ot756_flash.py` and
`test_ot756_flash_atomic.py` selection passes **32 checks, no skips**. The new
cases cover transient 5/32/33 failures, exact candidate reuse, unchanged guest
ticks/state during retries, persistent and unrelated failures, unchanged prior
disk/cache, temporary-file cleanup, and a later zero-tick retry of the same
pending request.

The retained same-process recovery subsequently reports
`RECOVERED_ORIGINAL_EPOCH` in
`jar-push-20261104/shared-menu-install-001/storage-recovery-001/recovery.json`.
The identical pending program, already at zero remaining ticks, commits through
`advance(0)`; NOR completion count advances from 170,426 to 170,427. CPU state,
quanta, instructions, timers, flash ticks, host work budgets and transfer
identity/history remain unchanged. Only the original epoch's interrupted suffix
then runs once, aligning its remaining devices to tick 913468/epoch 228367 before
the same host session resumes. The original error remains in its diagnostics.
This establishes recovery of that host commit and interrupted epoch, not yet
JAR cleanup, installation, gameplay or cold-launch acceptance.

## Identity contradiction and remaining limits

**CONFIRMED — BINARY:** unique-identity routine `0x03B4D664` is a separate
multi-family probe at `0x03800000`. Unlike its lossy C, instructions at
`0x03B4D698` write the required `AA` unlock value at `+0xAAA`, and at
`0x03B4D6A4` reread the manufacturer halfword after autoselect. Instructions
at `0x03B4D6A8..6B6` normalize either manufacturer `0x20` or `0x2C` to
`manufacturer<<16`, otherwise combining manufacturer and device halfwords.
Several identities choose different unique-data addresses and access protocols.
The C's constant `FF` manufacturer and missing unlock write are decompiler
loss, not an authorized emulator shortcut.

The selected write algorithm does not identify which of those physical chips
is installed, and no manufacturer/device/OTP data is fabricated. Physical chip
capacity, status timing, protection outside the selected volume, full bank
interaction and interrupted-operation electrical behavior remain **UNKNOWN**.
Native settings queue retirement and a separate-process NOR-only cold settings
reader are still required for M7. A native flash function fixture is not that
settings milestone.

Focused validation with external `OT756_FIRMWARE` configured:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q tests/test_ot756_flash.py
```

Result: **20 passed**, including isolated original table-unlock and short
program callbacks. The original programmer wrote command-looking halfwords,
returned its native success value, and a new endpoint reconstructed the bytes
from saved NOR deltas alone. These are controlled storage primitive fixtures,
not reset-to-settings execution or independent process persistence acceptance.
Bounded transaction evidence is ignored under
`artifacts/devices/alcatel-ot756/20261016-storage-evidence/`.

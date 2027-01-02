# CPU backend and ARM7 compatibility

LG W5200, OT-715, OT-756 and OT-311 select Unicorn TI925T, wrapped by
`phoneemu.cpu.UnicornCPU`. OT-208 selects ARM926 for its observed ARMv5+
instructions. The shared interface also supports ARM926 selection for
separate model/fixture use. Complete Unicorn contexts preserve CPSR and banked registers for callbacks
and optional model-owned HLE task scheduling. Each model supplies an explicit
reset state; firmware then installs its own runtime CPSR and stacks. The LG
model does not preset its firmware's eventual CPSR value of 0xD3.

Architectural word-load correction is shared. The odd-halfword and Thumb BX PC
policies below are LG firmware-specific choices installed by its profile and
instruction fingerprints; OT-715 does not inherit them. OT-715's own reset, exception
delivery and timing evidence belongs in its [device guide](../devices/alcatel-ot715/README.md).

## Unaligned word loads

ARMv4/ARM7 word LDR reads the containing aligned word and rotates it right by
`8 * (address & 3)`. ARMv4T LDR into PC preserves instruction state and clears
the low two destination bits; it does not perform BX-style interworking.
These behaviors are specified by the [Arm Architecture Reference Manual,
DDI0100I](https://documentation-service.arm.com/static/5f8dacc8f86e16515cdb865a).

The installed Unicorn TI925T backend instead reads bytes spanning the original
unaligned address. Its `UC_HOOK_MEM_READ` callback can stop execution before the
load updates the destination, base writeback, or PC. The wrapper uses that stop
to decode and execute these specific forms:

- ARM single-word LDR with immediate or immediate-shifted register offset;
- ARM pre-indexing and post-indexing with valid base writeback;
- Thumb word LDR with immediate, register, or SP-relative addressing;
- PC-relative word addressing and ARMv4 PC destination semantics.

The wrapper validates its computed effective address against the actual backend
read address, reads one aligned word, rotates, applies writeback, and restores
CPSR. It then yields. The next `run(count)` begins at the successor instruction.
A compatibility yield can be earlier than the requested instruction quantum.
`last_stop_reason`, `unaligned_loads`, and `last_compatibility_event` expose this
behavior. An optional `trace` callback receives structured CPU events.

Byte loads and aligned transfers remain native. Unaligned LDM, POP, SWP, LDRT,
signed/halfword forms outside the scoped policy below, and unpredictable
writeback combinations trap diagnostically. There is no generic rotation of
arbitrary memory-read results.

## Required MMIO cancellation guard

Unicorn still performs some backend reads after the memory-hook stop. A probe
of an unaligned word LDR through `uc.mmio_map` showed two discarded reads of
adjacent aligned words before control returned to Python. Therefore the
machine's MMIO callback must check `cpu.suppress_mmio_read`:

```python
def device_read(address, size):
    if cpu.suppress_mmio_read:
        return 0
    return devices.read(address, size)
```

This return value belongs only to the aborted backend access and never reaches
a guest register. It is not an unknown-MMIO default. The flag is cleared before
the corrected aligned read, which then reaches the device exactly once with
width four. `memory_read(address, size)` can also be supplied explicitly to the
CPU wrapper; by default it uses `uc.mem_read`, which invokes MMIO callbacks.

The same cancelled byte-spanning read can fault on an unnecessary next page.
The wrapper discards READ_UNMAPPED/READ_PROT errors only while such a stopped
unaligned access is pending, then validates the actual aligned read. The
machine's invalid-read hook must avoid recording an architectural fault for
this cancelled native read while `suppress_mmio_read` is true. Return False to
Unicorn without setting the machine's trap state. Genuine aligned-read failures
still produce diagnostics; no additional memory is mapped.

## Odd halfword policy for the firmware flash loop

Odd-address LDRH is architecturally UNPREDICTABLE on ARMv4T; there is no universal
historical result to implement. Arm's [compiler development guide](https://documentation-service.arm.com/static/5ea04d399931941038de55af)
requires halfword alignment and describes unaligned behavior as unpredictable.
The default wrapper policy therefore remains strict.

A real writable-NVRAM run reached ARM `LDRH r1,[r2]` at runtime `0x011FEFF4`
with the odd RAM source `0x0815C8C1`. The original instructions immediately:

1. test source bit zero;
2. retain only the low byte of the LDRH result;
3. load the next source byte with LDRB;
4. reconstruct the halfword and keep its low 16 bits.

This agrees with supporting decompiler evidence in `sub_1FEF74` but is verified
from the supplied image's actual instruction sequence. The emulator may choose
bytewise little-endian LDRH data at that exact site because its uncertain upper
bits are discarded before the original firmware uses the value.

Enable the **TENTATIVE emulator policy**, not a historical CPU claim, with:

```python
UnicornCPU(
    halfword_policy="bytewise-scoped",
    halfword_sites=[code_base + 0x1FEFFC],
    halfword_ram_ranges=[(ram_base, ram_size)],
)
```

The constructor accepts runtime addresses; the machine/profile derives them
from the loaded image. The handler requires a whitelisted ARM PC, explicitly
allowed RAM, the expected LDRH form, all eight following repair instructions,
and the live 0xFF00 mask. Changed code, a different PC, MMIO source, or a missing
policy traps. Only the LDRH instruction is emulated; the firmware's subsequent
repair loop and NOR programming code execute normally.

`unaligned_halfword_loads` and `scoped_unaligned_ldrh` trace events distinguish
these policy completions from architectural word rotations.

## Stores and remaining limitations

A write-hook stop does not prevent Unicorn from performing the store. The
wrapper therefore does not intercept unaligned stores or attempt to undo bus
side effects. The actual firmware uses odd-address halfword stores for NOR
command cycles, including 0x55 at 0x01000555. Those preserve their original
address and access width and remain the flash/device model's responsibility.
General unaligned ordinary-RAM store fidelity remains a backend limitation.

The compatibility layer is not a complete ARM7 interpreter. It does not add a
physical MMU, exact cycle timing, cold-reset vector mapping, architectural
interrupt routing, or support for every implementation-dependent instruction.
The Python read-hook path adds callback overhead; the optional
[native alignment filter](native-hooks.md) reduces that cost. Future CPU backends
can replace it behind the existing register/context interface.

## Validation

`tests/test_cpu.py` checks the actual wrapper: all three word rotations,
pre/post writeback, signed and rotated offsets including RRX, ARM/Thumb state,
PC-relative and PC-destination loads, skipped conditions, no duplicate execution,
unsupported forms, mapped-page boundaries, single-effect guarded MMIO, and
unaltered odd-address NOR command stores. It also executes the complete
packed-byte repair sequence under the scoped halfword policy and rejects
changed instructions, masks, source ranges, and missing whitelists.

Kernel tests additionally restore real Unicorn FIQ banked SP/SPSR across tasks.
On this Windows/Python runtime, enabling Python's fault handler prints an
access-violation diagnostic at Unicorn's first CPSR read even when execution
continues successfully. Its cause remains unresolved. It is separate from the
alignment behavior above and is not suppressed inside the CPU implementation.

## Scoped Thumb-to-ARM interworking

The Converter digit crash reaches Thumb `BX PC` at runtime `0x01225966`
(file offset `0x22596E`). Unicorn changes to ARM state with PC `0x0122596A`,
but the original ARM double-decomposition routine starts at `0x01225968`.
The [Arm Architecture Reference Manual, DDI0100I, A7-33](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/1023/ARM-Architecture.pdf#page=549)
classifies a non-word-aligned Thumb `BX PC` as UNPREDICTABLE. This is therefore
a **TENTATIVE scoped firmware policy**, not a generic architecture correction.

The W5200 profile enables `cpu.thumb_bx_pc_policy=word-align-scoped` and
`cpu.thumb_bx_pc_file_offsets=[2251118]` (`0x22596E`). The machine converts file
offsets to runtime addresses using `firmware.base - firmware.payload_offset`.
Direct CPU construction remains strict unless explicitly configured:

```python
UnicornCPU(
    thumb_bx_pc_policy="word-align-scoped",
    thumb_bx_pc_sites=[code_base + 0x22596E],
)
```

The exact-address hook stops before the branch. The handler verifies Thumb
state, the unchanged stopped PC/CPSR, a two-byte instruction, and a 64-byte
signature covering the wrapper and ARM prologue. It updates only PC and CPSR's
T bit, entering ARM at `(PC + 4) & ~3`. All other registers and condition flags
survive the correction. The original arithmetic, output store and return then
execute in Unicorn. Mismatches trap; unrelated invalid instructions are not
recovered. Set `cpu.thumb_bx_pc_policy=strict` to disable the compatibility choice.

`scoped_thumb_bx_pc` trace events and `thumb_bx_pc_branches` report its use;
`compatibility_snapshot()` includes these alongside the load corrections.
The external-image `tests/test_converter_numeric.py` passed 20 cases across
both observer backends, checking exact numeric results, signed zero, output
guards and ABI restoration. See [Converter evidence and reproduction](../devices/lg-w5200/converter.md).

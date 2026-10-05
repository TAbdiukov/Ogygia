# Copied NOR helper's masked Thumb byte loads

Actual normal boot reached an odd halfword load at low RAM `00041C98`, with
effective address `0307041B`, opcode `8800`, Thumb SVC state, source pointer
`0307041A` and destination NOR address `03A101FE`. This comes from original
instruction arithmetic: the helper loads the source pointer from `SP+24`, adds
one and executes `LDRH`. It is not a guessed memory alias or corrupted pointer.

The copied bytes uniquely match file offset `5FC258` for low PC `00041C70`,
establishing delta `5BA5E8`. The helper starts at low `00041C02`, original
physical `03FFC1EA` / canonical `035FC1EA`. The C representation incorrectly
collapses this function into infinite loops and is not useful instruction
evidence here.

Raw native sequences at `00041C54..00041C68` and `00041C94..00041CA8` load
halfwords but retain only each loaded low byte:

| LDRH site | Effective source | Destination | Following native use |
| --- | --- | --- | --- |
| `41C56` | source | R0 | Shift left24 then right16, retaining the byte shifted left8 |
| `41C60` | source minus1 | R1 | Shift left24 then right24, retaining the byte |
| `41C98` | source plus1 | R0 | Shift left24 then right16, retaining the byte shifted left8 |
| `41C9E` | source | R1 | Shift left24 then right24, retaining the byte |

The original OR assembles the halfword. The odd-destination path subsequently
ORs `00FF`; the even-destination path can OR `FF00` when only one byte remains.
The original NOR read, AND, command stores and status polling still follow.

ARMv4T odd `LDRH` is architecturally unpredictable. The OT-715 compatibility
profile therefore installs a narrowly guarded observer for these four exact
sites. **Only the consumed low byte is established**; discarded upper bits
remain unknown. For an odd operand the observer obtains that one byte through
`cpu.memory_read`, stores it in the load's destination register and resumes at
the following Thumb instruction without changing flags. The original masking
instructions execute. Aligned loads retain ordinary backend execution.

The policy requires the exact supported six-MiB image hash, byte-identical
original and copied code throughout `41C02..41CC8`, native RAM-source mode
`R6=1`, the exact stack-derived operand, and an established source bank:
internal RAM `00001000..00060000` or main RAM `03000000..03200000`.
The complete two-byte operand extent must fit one of these half-open ranges,
and a live memory descriptor must independently grant both read and write
access to that extent. A numerical bank match alone is insufficient. The low
`00000000..00001000` vector/remap page is excluded even after remapping makes
it writable. ROM, MMIO, foreign RAM, changed code and other
sites remain unsupported. Reading through the CPU's reader preserves the
opaque-resource protections. The policy is enabled only with the OT-715
compatibility profile; strict mode and the LG/generic CPU are unchanged.
Snapshots report assisted load counts separately as `packed_flash_bytes`.

`tests/test_ot715_packed_flash.py` executes both native sequences with even and
odd source pointers. Distinct bytes `3A C7` assemble to `C73A`; the
odd-destination mask produces `C7FF`. Each assisted site also verifies exact
register/flag preservation, code and operand rejection, the protected-reader
path, strict behavior elsewhere, unchanged NOR, and profile isolation. All
native helper instructions come from external `OT715_FIRMWARE`; these tests
skip when it is unavailable.

## Saved-NOR boot and internal RAM sources

The initial guard covered only the main RAM bank. A later immediate-boot
failure reproduced from an isolated copy of the user's existing NOR deltas
reaches the same original even-destination sequence at `00041C98`, but with
effective operand `0000220D`, source `0000220C`, SP `00002198`, caller LR
`03C12FA1` and destination `03AA0166`. The native writer wrapper calls
`03C12F5C` at `03C12FDA`, returning to `03C12FDF`. It occurs at compatibility tick315
after one remap. The programmer's original `03C12F94` passes R7 as sourceR2;
copied `00041C94/96` loads the saved source fromSP+24 and adds1 before
the odd `LDRH`. The source is a valid caller-owned internal RAM buffer in this
observed stack-local path; no equivalence with another physical bank is inferred.

This bank is already mapped separately by `OT715Machine`: ordinary initialized
RAM spans `1000..60000`, while page0 is the boot vector alias. Original
`03C3D2F0` clears through the native60000 bound. The correction admits the
existing internal bank at these same four consumed-byte sites, retaining the
live read/write descriptor, supported external image, original/copied code,
Thumb/nativeRAM-source mode, exact stack operand and CPU-reader checks. It
does not grant arbitrary low-address reads or change generic ARMv4T `LDRH`.
Original source bytes, masks, NOR commands, completion and polling remain active.

Fresh-image boot had exercised a main-bank source and did not cover this
existing-filesystem path. A native boot beginning atPC/time0 with saved NOR
is a different input from a fresh original NOR baseline, even though the
external firmware is identical. The copied delta input has SHA256
`093903f68bcc28eba0461197ed977581b2f25d90b326946af29d14f08eae4bf4`;
the file and runtime captures remain ignored, and the user's file is not
deleted or edited for the reproduction. No firmware or saved-NOR content is
embedded in this change.

The current targeted final-source selection passed **356 tests,0 skipped,
0 failed** in25.26s:40 packed-flash cases plus CPU, exception, flash-bus,
memory-alias and save-state coverage. The expanded original-sequence cases
exercise odd/even source and destination forms in both established banks,
reject the vector page and bank boundaries, reject absent/read-only/write-only
descriptors, and retain the protected CPU-reader behavior. This is a targeted
selection, not the complete repository suite. Evidence is ignored under
`packed-flash-internal-20261006/targeted-final.txt`.

The native saved-NOR reproduction now passes on source fingerprint
`41e0ac3820cd44f52d85d687573f616036ace065c96cfdc4380fb3574c31d527`.
Ignored `packed-flash-internal-20261006/native-saved-nor/report.json`
records the original `41C94` save point with source220C/SP2198 at tick315
after one remap. A complete archive reconstructs the clone's hooks and resumes
that helper, consuming two assisted loads. The original run reaches visible
Home with full virtual battery/LCD output, then consumes physical OK to the
carousel and Down without a trap. Protected firmware, the user's NOR and the
isolated baseline copy remain unchanged. Visible Home is5.464615 modeled guest
seconds/46.940712 diagnostic host seconds; saved NOR is a different initial
state and instrumentation has host cost, so this is not a speed comparison.
Debug and Release are rebuilt and installed at the usual filesystem locations,
with source and staged/installed runtime self-tests passing. Four bounded OT
package checks pass: each build loads isolated saved NOR with SIM and starts
fresh original NOR without SIM. They finish at the expected12000-quantum
budget without a trap and retain the canonical startup WAV, eight DATA packets,
one ACK/STOP/RELEASE/cleanup and full virtual-battery reports. Four LG package
checks also pass for display/key/audio and original AT routes. Native Home and
physical input coverage comes from the separate saved-NOR run above; package
budget completion alone is not substituted for those checks.

Debug EXE SHA256 is
`b376cd0180a36203b239abf9eb042ea3800a63b57ae4c3630e80d2411872005c`;
Release is `df53da42e169f407197aff36d05e7718220d462112e7166bd0fe3742bc67b462`.
The source/native helper remain unchanged after the targeted/native validation.
The final staged/installed audit matches133 embedded source modules and205
support files, preserves1 Debug and43758 Release protected user files, and
retains all10 external firmware/reference input hashes. Publication manifests
are ignored under `artifacts/shared/packed-flash-internal-20261006/`.
No new complete-suite or full native game/persistence rerun is claimed for this
range-only correction; preceding results remain separately dated evidence.

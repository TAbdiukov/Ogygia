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
`R6=1`, the exact stack-derived operand, and readable/writable initialized RAM
within `03000000..03200000`. ROM, MMIO, foreign RAM, changed code and other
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

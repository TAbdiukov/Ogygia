# Converter input compatibility

Converter digit entry is supported by the default guarded
`cpu.thumb_bx_pc_policy=word-align-scoped` policy. Open **F1 (Menu) → phone 7
(Fun & Tools) → phone 5 (Converter)** after each menu renders, then use phone
digits. The policy preserves the original arithmetic and UI; the failure below
is the historical strict-backend reproduction. Counts and package results
belong to that correction's validation checkpoint.

The reported path was **Menu > Fun (7) > Converter (5)**, followed by a digit
such as **8**. The original firmware reached its numeric conversion routine,
but Unicorn stopped with `UC_ERR_INSN_INVALID` at `0x0122596A`. The reproduced
register state matches the report: LR `0x0122595F`, CPSR `0x60000093`, and
R0:R1 `0x40200000:0x00000000`, the firmware ABI's double representation of 8.0.

## Instruction evidence

For this BIF, the payload begins at file offset 8 and loads at `0x01000000`.
Thus `code_base = firmware.base - firmware.payload_offset = 0x00FFFFF8`.
The relevant addresses are:

| Location | File offset | Runtime address |
| --- | --- | --- |
| Original Thumb wrapper | `0x225960` | `0x01225958` |
| Thumb `BX PC` | `0x22596E` | `0x01225966` |
| Original aligned ARM routine | `0x225970` | `0x01225968` |
| Backend's misaligned ARM target | `0x225972` | `0x0122596A` |

The wrapper saves its output pointer and return address, calls the `BX PC`
thunk, then stores the returned exponent and returns to its Thumb caller.
The thunk is at a halfword boundary inside a word. Unicorn uses its PC operand
(`0x01225966 + 4`) and clears Thumb state, leaving an ARM PC with bit 1 set.
The following original ARM routine instead begins at `0x01225968`, with
`MOVS r0,r0,LSL #1` and the zero/exponent handling for double decomposition.
The decompiler's `sub_225960` calls `loc_22596E` and stores the returned R2;
the actual image instructions establish the missing interworking detail.

This form of Thumb `BX PC` is architecturally **UNPREDICTABLE**: the manual
explicitly distinguishes word-aligned and non-word-aligned instruction sites.
It is not a guaranteed generic ARMv4T alignment rule.
See the [Arm Architecture Reference Manual, DDI0100I, A7-32–A7-33](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/1023/ARM-Architecture.pdf#page=548).
The ARM7TDMI bus documentation specifies A[31:2] for word transfers, which is
consistent with the aligned-fetch interpretation but does not establish the
handset's complete behavior for this unpredictable instruction.
See the [ARM7TDMI Technical Reference Manual, DDI0210C, table 3-3](https://documentation-service.arm.com/static/5f4786a179ff4c392c0ff819#page=82).

## Scoped policy

The default W5200 profile enables the **TENTATIVE** `word-align-scoped` policy
only at file offset `0x22596E`. Before executing that instruction, the CPU
wrapper verifies the live Thumb state and the exact 64-byte sequence comprising
the 16-byte Thumb wrapper and the first 48 bytes of its ARM routine. It stops
before Unicorn changes state, then resumes at `(PC + 4) & ~3` in ARM state.
The compatibility operation preserves every other register and all condition
flags; it does not write stack, arithmetic output, or LCD memory. The original
ARM arithmetic and Thumb return/store instructions execute normally.

Different code at the configured site, an incompatible CPU state, or a strict
policy produces a diagnostic. Unconfigured invalid instructions retain normal
backend diagnostics. Other raw `BX PC` byte matches in the image have not been
validated as executable thunks and receive no policy.

The settings are `cpu.thumb_bx_pc_policy` (`strict` or `word-align-scoped`) and
`cpu.thumb_bx_pc_file_offsets` (default `[2251118]`, the JSON integer for
`0x22596E`). File offsets are converted through the loader's code base; the
standalone `UnicornCPU` constructor instead accepts runtime addresses and
remains strict by default. To reproduce the unsupported path diagnostically:

```powershell
.\.venv\Scripts\python.exe run.py C:\path\to\firmware.bif --set cpu.thumb_bx_pc_policy=strict
```

The structured `scoped_thumb_bx_pc` trace and `thumb_bx_pc_branches` counter
record each correction. `compatibility_snapshot()` exposes the policy, count,
and latest compatibility event.

## Validation

Run the automated navigation check against an external image:

```powershell
.\.venv\Scripts\python.exe scripts/validate_converter_ui.py C:\path\to\firmware.bif --output artifacts/devices/lg-w5200/converter
$env:W5200_FIRMWARE='C:\path\to\firmware.bif'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_cpu.py tests/test_converter_numeric.py tests/test_converter_firmware.py
```

The numeric regression passed **20 checks**: ten finite values through the
original firmware wrapper, with both Python and native observer backends.
Exact mantissa bits and signed exponents match `math.frexp` for positive and
negative zero, 1, 8, -8, 0.5, 123.456, the smallest normal and subnormal doubles,
and the largest finite double. Each case requires exactly one scoped branch,
a normal Thumb return, the original SP and callee-saved registers, and intact
guards around the output word. The image is loaded at runtime and is never
embedded in the test. Without `W5200_FIRMWARE`, these numeric checks skip.

The SDL navigation regression passed all ten digit keys and repeated 8 -> 88
-> 8 -> 0 editing through 52 original physical callbacks. It compares exact
frame round-trips after deletion and observes the original numeric thunk on
each nonzero digit. Captures show 8.00 cm -> 0.08000 m and 88.00 cm -> 0.88000 m.
It uses fresh isolated NVRAM and does not modify existing phone data.

To exercise the reported path in either rebuilt standalone executable:

```powershell
.\.venv\Scripts\python.exe scripts/validate_converter_package.py C:\path\to\firmware.bif --mode debug
.\.venv\Scripts\python.exe scripts/validate_converter_package.py C:\path\to\firmware.bif --mode release
```

At the Converter correction checkpoint, the full external-firmware suite passed 821 checks with no
skips. Both rebuilt standalone executables passed the reported menu/digit path
and produced exactly the same original 8.00 cm -> 0.08000 m framebuffer as the
SDL regression, continuing through 8000 quanta without a crash. Their standard
bootstrap/input/AT regressions and package audits also passed.

# Bootstrap blocker analysis: BIF container header

## Result

The supplied image is not malformed. The handoff's rule to map the entire file at its first word includes an eight-byte container header in guest memory. Actual execution disproves that mapping rule for this image. Mapping the payload after the header resolves the bootstrap continuation without patching firmware, seeding vectors, manufacturing state, or intercepting copied guest code.

The corrected bootstrap reaches original Thumb hardware initialization. With the previously unmapped device page deliberately absent, its next reproducible blocker is a halfword write of `0xDF` to `0x8047FFFC` at PC `0x01280E5A`. This is an independent device-mapping discovery, after the header issue is resolved.

## Evidence from the supplied file

The supplied file SHA-256 is `a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed`.

| Field | Observed value |
| --- | --- |
| File length | 0x004AB884 bytes |
| Little-endian word at file offset 0 | 0x01000000 |
| Little-endian word at file offset 4 | 0x014AB87C |
| Second word minus first word | 0x004AB87C |
| File length minus 8 | 0x004AB87C |

The first two words are consistent with start and exclusive end addresses for the remaining payload. This structural inference is supported by successful original-byte execution, internally consistent absolute pointers, vectors, and copied continuation literals.

For this validated container:

```text
payload = file_bytes[8:]
image_base = read_u32_le(file_bytes, 0)
runtime_address(file_offset) = image_base + file_offset - 8   (file_offset >= 8)
runtime_address(payload_offset) = image_base + payload_offset
```

The filename extension is irrelevant. Auto detection checks the start/end span against the actual payload length. Explicit raw mode remains available and preserves every file byte; this avoids treating the observed format as a universal rule for all firmware variants.

## Why the earlier mapping failed

Under full-file mapping, firmware copied exactly the range requested by its instructions. The destination `0x00FE0000..0x00FE016B` matched source bytes; the CPU did not corrupt the copy. The wrong source bytes were mapped eight bytes early.

The continuation pointer is the original `0x00FE0121` read at file offset `0x4338`. On ARM7TDMI, the bootstrap's `MOV PC, LR` stays in ARM state and aligns to `0x00FE0120`. Under full-file mapping, that location held ASCII `andle r ` from an exception-handler string. Accidental conditional execution reached `0x00FE012C`, where `LDR LR, [PC,#0x3C]` read `0x00FE0170`, outside the copied range. Debug poison became a branch to `0xA5A5A5A4`. The first run's snapshot preserves this failure.

Under payload mapping, the same firmware-written continuation starts at a zero ARM word at `0x00FE0120`, followed by:

```text
0x00FE0124: LDR LR, [PC,#0x3C]  ; reads 0x00FE0168 = 0x01057D55
0x00FE0128: BX LR               ; enters Thumb at 0x01057D54
```

The literal at `0x00FE0168` now lies inside the firmware's actual copy. It was populated by executing the copy routine. The program continues through `0x01057CEC` into normal initialization.

## Corrected address provenance

| Item | File offset or evidence | Observed runtime address |
| --- | --- | --- |
| Bootstrap entry | file offset 0x4008 | 0x01004000 |
| Firmware loads CPSR value | file offset 0x4098 | 0x01004090 |
| Firmware writes CPSR | file offset 0x409C | 0x01004094 |
| First early copied-code call | file offset 0x40D4 | call at 0x010040CC to 0x00FEC2AC |
| Second early copied-code call | file offset 0x40D8 | call at 0x010040D0 to 0x00FEC1DC |
| Continuation load | file offset 0x4218 | 0x01004210 |
| Continuation transfer | file offset 0x421C | 0x01004214 |
| Vector source | file offset 0x4A31E0 | 0x014A31D8 |
| Copied ARM vector table | destination of that source | 0x00FE0000 |
| Reset vector branch target | original EA008FFE word | 0x01004000 |
| Thumb continuation | guest literal 0x01057D55 | 0x01057D54 |

Do not subtract eight from every number in an analysis document. Code addresses formed by adding the image base to decompiler file offsets require the correction. Absolute guest pointers stored in the image and peripheral/RAM addresses retain their values. Existing profile fields must state whether they hold file offsets, inferred code addresses, or absolute guest addresses.

## Disproved resident-ROM interpretation

The decompiler analyzed file-relative addresses starting at zero. PC-relative branches to preceding code therefore appeared as wrapped `0xFFFE....` targets. Adding the actual runtime placement modulo 32 bits produces `0x00FE....` targets in the firmware's copied SRAM.

The two early calls were directly observed at `0x00FEC2AC` and `0x00FEC1DC` under the corrected mapping. Their copied ARM instructions execute and return; they do not require synthetic producer/consumer tokens. Nearby task/queue service code is also present in the second copied SRAM block. The old policy's classification of all such targets as missing resident ROM is therefore not established by the decompiler evidence.

This does not permit blanket success for genuine unknown `0xFFFE0000..0xFFFFFFFF` calls. Those must still trap by default. It also does not justify relocating HLE interception onto present SRAM code: first allow the original instructions to run and observe the real scheduler/device dependencies.

## Reproduction and regressions

Two independent executions supported the correction:

1. An isolated Unicorn TI925T bootstrap mapped only the original payload plus poisoned RAM and clock pages. It performed the firmware's initialization, passed through the copied continuation, and stopped on an unmapped MMIO read in original Thumb initialization.
2. The same payload execution using the current project's MMIO devices advanced to the halfword write at `0x8047FFFC`. The corrected full `Machine` produced the same boundary and passed all bootstrap checks.

`tests/test_loader_bootstrap.py` verifies raw preservation, header auto detection, extension independence, explicit malformed-header rejection, firmware-created vectors, copies/clears, CPSR, stacks, copied early-call execution, the initialized continuation literal, and the subsequent exact device boundary. The device page is deliberately withdrawn inside the regression, so later MMIO support does not erase this evidence.

Observed result with the supplied runtime file: `8 passed in 1.49s`.

```powershell
$env:W5200_FIRMWARE = 'C:/Projects/LG/reference_DECOMPILER_OUTPUT_DO_NOT_BUILD_W5200.bif'
.venv/Scripts/python.exe -m pytest -p no:faulthandler tests/test_loader_bootstrap.py -q
Remove-Item Env:W5200_FIRMWARE
```

The original-file integration test skips unless a runtime image path is supplied. No image bytes are embedded. The image stays unchanged throughout these runs.

Earlier NOR test notes used code addresses from the uncorrected file mapping. Their observed command sequences and actual executed bytes remain valid; the correct runtime entry addresses for those original routines are file-offset-derived addresses minus eight. This distinction should be preserved when citing those tests.
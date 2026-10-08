# LG W5200 evidence inventory

This is the original handoff audit, retained for provenance. Its older inferred
addresses and hardware hints do not supersede [runtime discoveries](runtime-discoveries.md)
or the implemented [configuration](configuration.md). Raw handoff inputs remain
external and must be supplied to reproduce the audit.

This audit consumed every record in all five packaged CSVs (15,940 records). The raw handoff and reference C remain external evidence; neither firmware nor decompiler C is an emulator source dependency. See `evidence-index.json` for parsed compact records, source hashes, per-column distributions, and address buckets. To reproduce the audit without overwriting these corrected notes, provide
external handoff/reference paths and select an ignored output directory:

```powershell
.\.venv\Scripts\python.exe scripts/evidence_inventory.py --handoff C:\reference\LG-W5200-ARM7TDMI-Firmware-Emulator-Handoff --reference C:\reference\w5200-reference.c --output artifacts/devices/lg-w5200/evidence-audit
```

The script's historical generated prose is an audit output, not the current
operating guide. Its default `--output` targets this documentation folder, so
use the explicit output above when investigating new external inputs.

| CSV | Records |
| --- | ---: |
| lg_w5200_address_like_constants.csv | 9,702 |
| lg_w5200_direct_absolute_memory_accesses.csv | 6,016 |
| lg_w5200_important_function_map.csv | 58 |
| lg_w5200_memory_map.csv | 27 |
| lg_w5200_mmio_inventory.csv | 137 |

All expected schemas and numeric/address/access fields validated. Validation errors: 0. All 16 manifest entries match: True. Raw supplied/packaged C hashes match: False. The supplied C is an exact suffix of the packaged C: True; the package adds a 666-byte reference-only warning header. Supplied C SHA-256 is `b7eae95df0b555dbb1793931ac4f391e4e2c029b66bb2938d88827c879c1ff1b`. This is an integrity check, not a claim that decompilation is accurate.

## Mapping evidence and precedence

Runtime observations outrank derived invariants, external facts, Command-For-Later, direct-entry analysis, HLE policy, older CSV/reconnaissance, decompiler C, then speculation. This inventory does not promote document instructions into user authorization. The user's request determines project scope.

The older CSV labels the boot shim tentative and copied FE SRAM RW; newer invariants establish direct-entry bootstrap execution and executable SRAM. Use the newer interpretation. Provisionally map FE0000..FEFFFF RWX, leaving firmware to copy/clear it. Do not infer a zero-address vector alias. Main RAM copy/clear extends through 0x0817A47B inclusive, with page padding distinct from confirmed RAM. Shared ranges are 40000800..400013DB, 40002000..40002E53, 40003000..4000375B and 40003800..400049FF, and do not establish all of 40000000 as RAM. Variable pool backing is 08083C94..080C9993. NOR user data is 01700000..017FFFFF. The image base comes from runtime offset zero, not the CSV literal.

The memory table's `end_or_size` mixes exclusive ends, endpoint registers, explicit sizes, and unknown bounds. It must not be blindly converted to mappings. Framebuffer records are exactly 4,096 and 768 bytes; LCD command/data MMIO endpoints designate two byte registers.

## MMIO implementation clues

137 MMIO rows have 6 definite 8-bit, 4 definite 16-bit, 109 tentative 16-bit, 16 tentative 8/16-bit, and 2 unknown widths. Actual CPU widths override decompiler guesses. There are 19 read-only, 67 write-only and 51 read/write inventory records.

Use known predicates from newer analysis: clock C0000000 bit 10 becomes set; C0000084 bit 10 follows both enable and disable. Preserve C0001208/120C/1210 boot writes. RTC 8018000E bit 40 completes an update; the later runtime model makes bit 02 follow its control request rather than stay permanently clear. Key scanner 80040502 is active-low and should be inactive under logical injection. Indexed port 80280002 selects a six-bit index; 80280006 returns index plus register value shifted six bits; 80280008 bits 04/08 represent readiness. Serial 8040000C RX-ready requires a queued byte. Shared handshake 40000C48==110 needs narrow evidence or safe task quarantine.

The highest direct-reference hardware registers include 80380008 (113 references), 80380010 (90), 8018000C (71), 8038000A (66), C0000000 (55), and 8018000E (41). Frequency is a search priority, not proof of semantics. Low-level LCD byte MMIO at 10000000/1 and 18000000/1 is confirmed. The inventory's main and secondary flush anchors are legacy analysis coordinates 011C189C and 011C78F8; corrected BIF runtime addresses are 011C1894 and 011C78F0.

## Functions and decompiler artifacts

All 58 named function records are retained with call relationships, confidence, and cross-referenced hardware addresses in the JSON index. The handoff's legacy analysis anchors are boot 01004008, firmware CPSR write 0100409C, GUI entry 01144086, GUI task-64 loop 01143020 and main flush 011C189C. With the validated eight-byte BIF header excluded, their runtime addresses are respectively 01004000, 01004094, 0114407E, 01143018 and 011C1894. The original timer callback is file offset 28990, executing at 01028988. Data and MMIO addresses are absolute and are not shifted. See [address conventions](configuration.md#address-conventions).

The 6,016 direct-access records contain 4,643 RAM/global, 518 image-relative/data values, 310 flash/image, 135 shared/DSP candidates, 135 MMIO records across categories, 84 resident-ROM records, and 189 suspicious values. The 9,702 constants contain 419 suspicious values. These extraction tables are not exhaustive resident-service allowlists; the newer HLE policy enumerates 87 direct targets and defaults every unknown target to STRICT_TRAP.

Do not turn image-relative constants into absolute CPU mappings. Obvious suspect expressions cluster in sub_43C16A, sub_449EC8, sub_44A566, sub_454068 and related late-image functions: 38243551, 55582024, D4D1F0D4 and similar arbitrary values. The index retains examples and function names for diagnosing a live disagreement, rather than silently mapping them. Uninitialized register-derived locals at startup are another decompiler artifact; execute the original bytes.

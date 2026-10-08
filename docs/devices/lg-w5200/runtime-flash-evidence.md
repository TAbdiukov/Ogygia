# LG W5200 NOR flash evidence

The routine addresses below are recorded in the isolated harness's full-file
mapping, which deliberately retains the BIF header. Full-machine execution maps
the payload after that header: a routine at `image_base + file_offset` below
therefore executes at `image_base + file_offset - 8` in the validated BIF.
Command-bus, RAM and NVRAM addresses are absolute and keep their values. See
[BIF address provenance](bootstrap-blocker-analysis.md#corrected-address-provenance).

## Original NOR routines execute successfully

The optional tests in `tests/test_flash_firmware.py` read the firmware from `W5200_FIRMWARE`. They execute the original ARM instructions for the device routines in a focused Unicorn harness. They do not replace those routines with host application logic and do not embed firmware. These tests validate the device contract independently of full-machine boot; they alone do not establish integrated storage progress. Later [runtime discoveries](runtime-discoveries.md) record native storage initialization and saved-setting behavior.

Observed against the supplied runtime image:

- `image_base + 0x1FEF74`: returns zero after programming four requested bytes through the NOR device.
- `image_base + 0x1FEE40`: returns zero after erasing the selected sector; adjacent sector remains intact.
- Every command/data store in these paths is a 16-bit `STRH`, including the odd unlock address `image_base + 0x555`. Access width is preserved by the bus callback.
- Eight standalone NOR regressions and two real-firmware routine regressions pass (`10 passed`).

The isolated routine harness deliberately creates a privileged ABI context for these function tests. Full bootstrap tests must still let the firmware establish its own CPSR; these tests are not direct-entry initialization evidence.

## Disproved decompiler assumption: command stores are complete

The decompiler C silently omits command stores that write previously used absolute locations. This omission would make a C-derived device accept invalid unlock sequences.

Observed program command sequence:

| Order | Guest address | Halfword value |
| ---: | --- | --- |
| 1 | image base + 0xAAA | 0xAA |
| 2 | image base + 0x555 | 0x55 |
| 3 | image base + 0xAAA | 0xA0 |
| 4 | destination in NVRAM | data |

The initial AA instruction executes at `image_base + 0x1FF07C`; it is absent from the reconstructed C function body.

Observed erase command sequence:

| Order | Guest address | Halfword value |
| ---: | --- | --- |
| 1 | image base + 0xAAA | 0xAA |
| 2 | image base + 0x555 | 0x55 |
| 3 | image base + 0xAAA | 0x80 |
| 4 | image base + 0xAAA | 0xAA |
| 5 | image base + 0x555 | 0x55 |
| 6 | destination sector | 0x30 |

The 0x80 instruction at `image_base + 0x1FEE80` and repeated unlock instructions are absent from the reconstructed C body. Original-byte disassembly and actual instruction execution both confirm them. `NorFlash` therefore requires the complete sequence.

## Explicit implementation policies

Sector geometry is still UNKNOWN historically. `sector_size=0x10000` is a configurable emulator policy. Busy latency defaults to one matching read and is configurable with `busy_reads`. The pending polling value complements requested DQ7 and clears DQ5. A write-protect or attempted 0-to-1 failure holds DQ5 set until reset; successful completion returns array data. Array data can naturally have bit 0x20 set and must not be corrupted merely to imitate status.

Only NVRAM permits programming/erase. Executable image bytes remain immutable, including command-address bytes. `read_only=True` makes guest NVRAM write-protected and prevents host persistence. `fresh=True` ignores existing backing bytes and starts erased. Save writes a temporary file, flushes it, and atomically replaces the destination. A malformed-size backing file is rejected.

`NorFlash.last_change` supplies `(guest_address, changed_bytes)` after a program or sector erase so a mapped CPU backing can be synchronized. Flash reads must still pass through `read()` while polling is pending. Unicorn memory-write hooks run before the store, so command stores require restoration after that instruction if using ordinary writable Unicorn mappings.

## Test invocation on Windows

```powershell
$env:W5200_FIRMWARE = 'C:/firmware/phone.bif'
.venv/Scripts/python.exe -m pytest -p no:faulthandler tests/test_flash.py tests/test_flash_firmware.py -q
Remove-Item Env:W5200_FIRMWARE
```

The default firmware-free suite skips the two original-byte integration tests. Python's pytest faulthandler printed access-violation diagnostics during Unicorn memory mapping even though the exception was handled and both tests passed with exit code zero. Disabling that pytest plugin yields a clean `10 passed`; no guest-device behavior was changed.

## Reference packaging

All 16 packaged evidence hashes match the handoff manifest. The two supplied C copies have different raw hashes because the package prepends a 666-byte reference-only warning. After that prefix the packaged C is byte-for-byte identical to the separately supplied C. See `evidence-index.json` for both hashes and the verified suffix comparison.
# OT-311 firmware intake and engineering boundaries

The emulator accepts the external repair dump or its original 7z, maps the
runtime image at `0x03C00000`, and executes native reset through scatter-load
and the first Thumb configuration reads. Default high-window HLE then reaches
the firmware UI clear, frame/timer IRQs and the service startup flag. The
captured frame is still the firmware clear.
[Runtime milestones](runtime-milestones.md) ·
[Firmware identity](firmware-identification.md) ·
[Runtime](runtime-discoveries.md)

## Reference inputs

Firmware, the recon scanner and inspection C stay outside the repository.
The committed wrapper is `scripts/recon_ot311.py`. Intake hashed an external
placeholder C file. A later IDA C listing of the same dump is inspection
evidence only.

```powershell
.\.venv\Scripts\python.exe scripts/recon_ot311.py --scanner C:\intake\ot311-kit\Alcatel-OT-311-Firmware-Emulator-Handoff-Kit\ot311_recon_scan.py --firmware C:\intake\ot311\firmware\311_v103_KJ155000_repair.bin --c C:\intake\ot311\reference\DECOMPILER_OUTPUT_DO_NOT_BUILD_OT311.c --output C:\intake\ot311\generated-recon
```

## Open boundaries

- No-SIM or other idle-screen content after the first clear frame
- Next UI message on queue `4105` with type 2 or flag bit 0
- Service progress past state `0x03046AD3=3`, including channel open
  `0x03C09578`
- Native consumer or delivery rule for the pending queue `0x1005` flag
- Buffer-shaped `0x03DE0100` delivery for type-1 receivers
- Later unimplemented HLE `0x03DDF596`; `0x03DE0558` currently returns 0
- Pending type-1 buffer on queue `20483` with no blocked receiver
- Parked task 6 at `0x03DDA019` and parked handlers `0x03DDE5A7` /
  `0x03DDE619`
- Tag `0x13` field `0x16` / panel notify gate `0x0304C788`
- Auxiliary SIM serial beyond idle `0x0600C314`
- Complete firmware image covering `0x03DA0000`–`0x03DFFFFF`
- Host keypad contacts and one native key-to-UI transition
- Durable NOR/NVRAM beyond the in-process descriptor window
- Shared-window save-state slots; headless `--save-state` / `--load-state` exist
- Labelled meaning of retained write `0x060028DC`

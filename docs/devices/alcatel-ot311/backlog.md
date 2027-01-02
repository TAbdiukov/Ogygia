# OT-311 firmware intake and engineering boundaries

The emulator accepts the external repair dump or its original 7z, maps the
runtime image at `0x03C00000`, and executes native reset through scatter-load
and the first Thumb configuration reads. Continuation stops at the missing
`0x03DA0000` window. [Firmware identity](firmware-identification.md) ·
[Runtime](runtime-discoveries.md)

## Reference inputs

Firmware and the recon scanner stay outside the repository. The committed
wrapper is `scripts/recon_ot311.py`. No decompiler C was supplied; intake
hashed an external placeholder only.

```powershell
.\.venv\Scripts\python.exe scripts/recon_ot311.py --scanner C:\intake\ot311-kit\Alcatel-OT-311-Firmware-Emulator-Handoff-Kit\ot311_recon_scan.py --firmware C:\intake\ot311\firmware\311_v103_KJ155000_repair.bin --c C:\intake\ot311\reference\DECOMPILER_OUTPUT_DO_NOT_BUILD_OT311.c --output C:\intake\ot311\generated-recon
```

## Open boundaries

- Complete firmware image covering `0x03DA0000`–`0x03DFFFFF`
- Native framebuffer path and confirmation of 96×65 geometry
- Keypad matrix and IRQ delivery
- NOR command set, writable ranges and NVRAM
- Timers, interrupt controller state and save states
- First GUI frame and one native key-to-UI transition

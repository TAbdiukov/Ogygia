# Alcatel OT-311

## Status and scope

The external KJ155000 repair dump and its original 7z archive load by SHA-256
or by the ARM vector table at file offset 0. Native reset, MMIO initialization,
scatter copies, low-RAM remap and the first Thumb configuration reads execute
from that image. Early boot then calls `0x03DFC12C` / `0x03DFC248`, which lie
past the supplied `0x1A0000` bytes when the dump is mapped at `0x03C00000`.
The emulator stops at that missing high window. Native GUI, keypad and
save-state milestones remain open until a complete image is supplied.
[Firmware identity](firmware-identification.md) · [Truncated image](truncated-image-evidence.md) · [Bring-up policy](bring-up-policy.md)

The shared `"ot311"` LCD palette is already implemented. Framebuffer geometry,
drive logic and key wiring are still unidentified. Published 96×65 coverage is
not yet confirmed from this firmware.

## Run and configuration

Supply the raw dump or the original 7z. Identity is independent of filename.

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot311_v103_KJ155000_repair.7z --machine alcatel-ot311 --headless --max-quanta 400 --output C:\captures\ot311-boot
.\.venv\Scripts\python.exe run.py C:\intake\ot311\firmware\311_v103_KJ155000_repair.bin --machine alcatel-ot311 --headless
```

`--machine alcatel-ot311` or `--profile alcatel-ot311` selects the device.
Automatic detection matches the vector table. Profile fields live in
`profiles/alcatel-ot311.json` and may be overridden with `--config` or `--set`.
Unknown profile keys are rejected.

The current support limit is the missing high image. A normal launch reports
that diagnostic and does not invent the absent `0x03DA0000`–`0x03DFFFFF` bytes.

## Controls and host features

The shared window palette for this model is `ot311`. Native display refresh
and a physical key path are not yet available, so there is no verified keypad
mapping. Headless runs write `trace.jsonl` and `summary.json` under the selected
`--output` directory.

## Validation and limitations

Validated on the repair dump SHA-256
`3289063dcb3a5ff87413c07dec833d5e7164d1b3d145befb3c8f9213e0d49579` and archive
SHA-256 `5254dbd159a0ab0dd061a33e29857abf3900698b892c52edd7990d0d6ba22320`:

- raw and 7z intake produce the same runtime image
- reset vectors, 43 early MMIO halfword writes, four scatter copies, low remap
- Thumb reads of `0x06000818`, `0x0600080C` and `0x060080D4`
- diagnostic stop at `0x03DFC248`

No IDA/decompiler C was supplied. Unknown MMIO reads trap. Reset-cause,
cold-memory flags and the `0x060080D4` sample are TENTATIVE virtual inputs.
Do not treat OT-715 register meanings as OT-311 facts.

## Evidence index

- [Firmware identification](firmware-identification.md)
- [Truncated image](truncated-image-evidence.md)
- [Bring-up policy](bring-up-policy.md)
- [Backlog](backlog.md)
- [Runtime discoveries](runtime-discoveries.md)
- [Evidence ledger](evidence-ledger.csv)
- [Memory map](memory-map.csv)

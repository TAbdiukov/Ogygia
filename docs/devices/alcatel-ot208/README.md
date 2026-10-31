# Alcatel OT-208

## Status and scope

The diagnostic runner executes the supplied external image from its
reset-visible ARM branch through its reset-window copies to the next genuine
MMIO blocker. Its own main scatterload and clears pass byte assertions.
Authentic GUI,
tasking, input and persistence are not yet accepted. It never compiles the
decompiler C or embeds the image. Unknown services and essential MMIO trap.

## Run and configuration

From the source environment:

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m ot208 C:\firmware\ot208.bin --output C:\captures\ot208
```

Pass `--config FILE.json` or `FILE.toml`, then repeated `--set key=value`.
Unknown settings are errors. The built-in ARM926 backend is an emulator policy
for evidenced ARMv5+ code; exact historical core and physical clock are unknown.
`--set mode=ui-first` does not relax unknown service/MMIO traps. Outputs default
outside the repository under `%LOCALAPPDATA%\w5200emu\ot208\latest`.
`--set remap=false` reproduces the initial strict controller-read blocker.

Rerun the supplied scanner with explicit external input and output paths:

```powershell
.\.venv\Scripts\python.exe scripts/recon_ot208.py --scanner C:\handoff\ot208_recon_scan.py --firmware C:\firmware\ot208.bin --c C:\reference\ot208.bin.c --output C:\captures\ot208-recon
```

This verifies hashes before/after scanning, validates the scanner manifest,
and reviews every generated inventory into an external metadata report. Input
references and extracted inventories stay outside Git.

## Controls and host features

The current runner is diagnostic only. No host key or LCD completion is claimed.

## Validation and limitations

Build standalone Windows diagnostic executables with the source environment:

```powershell
.\scripts\build_ot208.ps1 -Mode both -Firmware C:\firmware\ot208.bin
```

Packages and their source/file-hash manifests go to unique directories outside
the repository under `%LOCALAPPDATA%\w5200emu\ot208\packages`. Each built
executable accepts the external image path. The build runs help and firmware
smoke checks; a captured diagnostic is recorded separately from boot acceptance.
No firmware or C reference is included. [Packaging evidence](packaging.md)
records the demonstrated checkpoint.

```powershell
$env:OT208_FIRMWARE='C:\firmware\ot208.bin'
.\.venv\Scripts\python.exe -m pytest -q -p no:faulthandler tests/test_ot208_backend.py tests/test_ot208_machine.py
```

An unset image skips the firmware check; a configured missing image fails.
Exit 1 means a diagnostic stop, 2 means budget exhausted; neither means booted.
`diagnostic.json`, `trace.jsonl`, `reset-window.bin`, `low-ram.bin` and
`sram.bin` retain the stopped state (RAM dumps appear after remap).
The [example override profile](../../../profiles/ot208-bringup.toml) lists
the current virtual-board identity and deterministic seed inputs.

## Evidence index

- [M0/M1 backlog](backlog.md)
- [Runtime discoveries and contradictions](runtime-discoveries.md)
- [Evidence ledger](evidence-ledger.csv) and [memory map](memory-map.csv)
- [Debug/release packaging](packaging.md)
- [Reconnaissance log](../../../recon/runtime-discoveries.md)

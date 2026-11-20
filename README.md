# Original-firmware phone emulator

Run original LG W5200 and Alcatel ARM/Thumb firmware, including its bootstrap,
RTOS, menus and graphics. CPU execution and the host window are shared; each
phone owns its hardware model and compatibility policies. Supply your own
firmware at runtime. Firmware and supplied phone/decompiler reference C are
never bundled or compiled into the emulator.

| Device guide | Support at a glance |
| --- | --- |
| [LG W5200](docs/devices/lg-w5200/README.md) | Highly playable, with native menus, both displays, editing and local test SIM support |
| [Alcatel OT-715](docs/devices/alcatel-ot715/README.md) | Generally playable, with native menus, verified game routes and wired AT |
| [Alcatel OT-756](docs/devices/alcatel-ot756/README.md) | Native menus, file import and selected game routes, with several seconds per frame |
| [Alcatel OT-208](docs/devices/alcatel-ot208/README.md) | Experimental. The locked image stops at the startup logo. Unlocked firmware reaches native no-SIM Home and menus with an explicit profile. |

Device guides contain firmware requirements, launch profiles, key bindings,
language instructions, peripheral support and known limits. Shared features
do not imply equal compatibility or performance. Local test SIMs and virtual
board inputs provide no cellular service or claim of physical accuracy.

## Quick start

Keep the packaged directory together, then launch with an external image.
This example uses LG W5200 firmware:

```powershell
.\w5200emu-release.exe C:\firmware\w5200.bif
```

For source runs, use 64-bit CPython 3.11+:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe run.py C:\firmware\w5200.bif
```

The launcher detects supported images by their contents, not filenames or
extensions. Select a model explicitly with `--machine lg-w5200`,
`alcatel-ot715`, `alcatel-ot756` or `alcatel-ot208`. Selectors and profiles must
agree. For the selected model's options:

```powershell
.\.venv\Scripts\python.exe run.py --machine alcatel-ot715 --help
```

Add `--sim` where supported to insert a local test card before boot; the card
is absent by default. Source audio may require a local decoder build; see the
[audio/VOX setup](docs/devices/alcatel-ot715/ot715-vox-playback.md).

## Configuration and storage

| Option | Purpose |
| --- | --- |
| `--config FILE` | Model settings and compatibility policies; accepted formats and fields are device-specific |
| `--host-config FILE` | Shared JSON/TOML host preferences; see [example](profiles/host.json) |
| `--host-set key=value` | Repeatable host preference overrides, such as `rotation_controls=true` or `save_state_directory=C:\phone\states` |
| `--nvram FILE` | Explicit persistent phone storage path; keep separate files for different images |
| `--read-only-nvram` | Prevent storage-file changes; guest-write behavior varies by model |
| `--output DIR` | Captures and diagnostics; choose a named directory to retain a run |
| `--mute` / `--volume 0.5` | Host sound controls; supported formats and synthesis vary by phone |

Normal resets retain phone storage. On supported devices, `--fresh-nvram`
starts from erased storage or the supplied image baseline. Read-only Alcatel
NOR may reject guest program/erase operations, so initial filesystem setup can
require writable storage. Set `--nvram` explicitly to keep storage in one place
when changing capture directories.

Capture and storage defaults depend on the selected model.
See [configuration contracts](docs/shared/device-contracts.md),
[portable NVRAM](docs/shared/nvram.md) and
[artifact locations](docs/shared/artifacts.md).

```powershell
# Keep phone storage separate from captures and host preferences
.\.venv\Scripts\python.exe run.py C:\firmware\ot715.dat --sim --nvram C:\phone\ot715.nv --output C:\captures\ot715 --host-set rotation_controls=true
```

## Controls and host features

Use the clickable keypad or the selected phone's keyboard bindings.
Arrows/Enter navigate; **F2** saves, **F3** cycles five slots and **F4** loads.
The default **Phone** numpad layout maps PC Numpad7 to phone digit 1; choose
**Original** under **Emulation** to follow PC digit labels.

The shared menu bar provides these actions where the device supports them:

- **File**: open firmware or close.
- **NVRAM**: import/export portable `.ppnv` storage and confirmed reset.
- **Phone**: reset and device-specific startup/language instructions.
- **SIM**: insert/eject the local test card; **F9** is the shortcut where supported.
- **Emulation**: scale, numpad layout, rotation, save states and optional direct typing.
- **Interfacing**: AT/serial channels and Console, command-line or TCP endpoints.
- **Help**: project community links and About.

Auto scale fits and centers the window on startup. Rotation remaps the D-pad
and arrow controls; native LCD captures keep their orientation. Direct typing
is off by default and uses the phone's original text routines. Menu guides
display instructions only; they do not send keys or change phone settings.
See the [shared-window guide](docs/shared/shared-host-window.md).

Save slots live at
`savestates/<machine-id>/<firmware-sha256>/slot1.ppst` through `slot5.ppst`,
unless a host preference overrides the directory. Loading requires matching
firmware and compatible runtime/settings. Complete resumable states are
separate from persistent phone storage and diagnostic dumps; see
[save-state compatibility](docs/shared/save-states.md).

AT/serial endpoints start Off. To list a model's channels without loading
firmware, specify its machine ID:

```powershell
.\w5200emu-release.exe --machine alcatel-ot715 --at-list-channels
```

Wired cable attachment, raw UARTs and native AT support vary by device. See
[AT/serial interfaces](docs/shared/at-interfaces.md) for ownership, transport
options and native-service requirements.

## Headless runs and diagnostics

`--headless` omits the window. `--max-quanta N` bounds work; `0` removes the
limit. Windowed runs normally continue until closed; headless defaults vary
by model. `--stop-at` selects a model milestone and `--trace` selects diagnostic
categories. Timing options and instruction budgets are model-specific, not
physical clock calibration.

Console diagnostics display addresses, register values and task identifiers
such as `pc`, `entry` and `task` in hexadecimal. Tick counts and sizes stay
decimal. Structured JSONL traces retain numeric values for analysis tools.

```powershell
# Repeatable LG key/AT run with isolated storage and captures
.\.venv\Scripts\python.exe run.py C:\firmware\w5200.bif --headless --deterministic --nvram C:\captures\key-test\w5200.nv --fresh-nvram --input-script examples/dial-1.json --at-script examples/at-basic.txt --max-quanta 400 --output C:\captures\key-test
```

Exit codes: **0** requested completion, **1** diagnostic, **2** budget exhausted,
**130** interrupted. Reaching a budget does not establish complete boot.
For bug reports, include the command, firmware SHA-256, starting storage,
configuration and relevant captures. Keep firmware, reference inputs, NVRAM,
save states, captures, builds and credentials outside commits.

## Build and validate

```powershell
.\scripts\build.ps1 debug
.\scripts\build.ps1 release
$env:W5200_FIRMWARE='C:\firmware\w5200.bif'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler
```

Windows builds preserve unrelated installed files and run staged/installed
runtime self-tests. Use `-NoInstall` to build a complete staged package while
another emulator is running. Native builders use an existing compiler; pass
`-Zig C:\tools\zig.exe` when needed. See
[packaging and audits](docs/shared/build-packages.md).

Set the external inputs for each device you want to validate. Tests that
require unset optional inputs are skipped.
See [firmware test inputs](docs/README.md#reading-evidence).

[Documentation index](docs/README.md) ·
[Shared architecture](docs/shared/architecture.md) ·
[Device contracts](devices/) ·
[Release notes](docs/releases/v0.2.0.md) ·
[License](LICENSE) · [Dependency notices](THIRD_PARTY_NOTICES.md)

With 🩶 by Tim Abdiukov

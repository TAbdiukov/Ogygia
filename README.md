# Ogygia

<p align="center">
  <img src="docs/images/ogygia-readme.png" width="480" alt="Ogygia Emulator artwork showing a classic mobile phone in an emulator window">
</p>

Original firmware emulator.

[![buymeacoffee](https://www.buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://www.buymeacoffee.com/tabdiukov)

Ogygia runs original LG W5200 and Alcatel ARM/Thumb firmware, including its bootstrap, RTOS, menus and graphics. The phones share CPU execution and the host window. Each phone owns its hardware model and compatibility policies. Supply your own firmware at runtime. Firmware and supplied phone/decompiler reference C are never bundled or compiled into the emulator.

| Device guide | What works | What can be improved |
| --- | --- | --- |
| [LG W5200](docs/devices/lg-w5200/README.md) | Highly playable, with native menus, main and secondary displays, Names/SMS editing, Converter, local test SIM and operator, hot SIM reinsertion, persistent storage and language, direct typing, sampled-wave and Composer audio, native AT, shutdown, and WAP 1.0 browsing with compiled WML. [Internet setup](docs/devices/lg-w5200/README.md#internet). | The internal clock does not keep the current date and time. Voice Memo audio, sampled-wave sequencing, confirmation sounds and Composer voice fidelity. Broader menu, game and peripheral coverage. |
| [Alcatel OT-715](docs/devices/alcatel-ot715/README.md) | Generally playable, with SIM and no-SIM Home, native menus, Killer Expo controls, Run Run Run input and exit, persistent English, direct typing, startup, SEQ, IAL, VOX and Games audio, virtual battery and identity, wired AT, native media file import and held-C shutdown. WAP browsing with compiled WML and public gateways works; startup optimizations prepare its profile. [Internet setup](docs/devices/alcatel-ot715/README.md#internet). | Audio chip synthesis (especially SEQ and IAL) is best effort, with approximate instruments. Guest execution can fall behind real time and cause audio gaps. Standalone sound-chip emulation can play custom tunes in real time. Other settings and game saves need validation. Broader game and peripheral coverage, including optical IrDA. |
| [Alcatel OT-756](docs/devices/alcatel-ot756/README.md) | Native Home and menus, local test SIM, number/SMS/URL typing, English persistence, file and JAR import, Gulo's Tale first level with shortcuts, blank Photo and Video capture, MIDI and WAVE sound, wired AT and raw UARTs, [firmware DCC logging (`--dcc-log`)](docs/devices/alcatel-ot756/debug-channel.md#command-line-logging), and held-End shutdown. WAP browsing works through a WAP 1.x gateway. [Internet setup](docs/devices/alcatel-ot756/README.md#internet). | Rendering takes several seconds per frame. Sound is approximate, sound-menu and Java-player routes remain unverified, and live MP3 and AMR decoding are unavailable. MP4 playback is unconfirmed. Java games can exhaust the stock heap. Unassisted and later game levels, clean game exit and capture-album durability need validation. Optical IrDA is unsupported. |
| [Alcatel OT-208](docs/devices/alcatel-ot208/README.md) | Experimental unlocked profile with native no-SIM Home and menus, native `*#06#`, local TEST SIM Idle/Searching, approximate MIDI and key-tone audio, external storage, English persistence through cold reboot, a verified firmware-driven shutdown with virtual power-off, shared window and save states, native Wired AT and raw UART endpoints. | Physical keyboard acceptance, additional SIM, menu, settings and shutdown routes, direct typing and UART1 DMA. DSP and RF fidelity and wider audio coverage need work. WAP browsing is unsupported. |
| [Alcatel OT-311](docs/devices/alcatel-ot311/README.md) | Experimental bring-up. The repair dump and its 7z archive load, native reset/scatter execute, and guarded high-window HLE reaches the firmware UI clear, timer IRQs and the service startup flag. [Milestones](docs/devices/alcatel-ot311/runtime-milestones.md). | No-SIM or other idle-screen content, and one key-to-UI transition. |

Device guides contain firmware requirements, launch profiles, key bindings,
language instructions, peripheral support and known limits. Shared features
do not imply equal compatibility or performance. Local test SIMs and virtual
board inputs provide no cellular service or claim of physical accuracy.

## Quick start

Keep the packaged directory together, then launch with an external image.
This example uses LG W5200 firmware:

```powershell
.\ogygia-release.exe C:\firmware\w5200.bif
```

For source runs, use 64-bit CPython 3.15. Move an older `.venv` out of the
checkout before creating its replacement.

```powershell
py -3.15 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
$env:PYTHON_JIT = '1'
.\.venv\Scripts\ogygia.exe C:\firmware\w5200.bif
```

`PYTHON_JIT=1` enables CPython's experimental JIT for source runs when the
interpreter supports it. Set it to `0` to compare with the standard interpreter.

The `ogygia` launcher identifies supported firmware by inspecting the image.
Select a model explicitly with `--machine lg-w5200`,
`alcatel-ot715`, `alcatel-ot756`, `alcatel-ot208` or `alcatel-ot311`. Selectors and profiles must
agree. For the selected model's options:

```powershell
.\.venv\Scripts\ogygia.exe --machine alcatel-ot715 --help
```

Use `--sim` or `--no-sim` to choose a local test card before boot. OT-756
starts with a card inserted by default, as does OT-715 when launched from the
dashboard. Source audio may require a local decoder build. See the
[audio/VOX setup](docs/devices/alcatel-ot715/ot715-vox-playback.md).

For OT‑208, both launchers accept the unlocked scatter folder or the original
`OT208_ALNL1_Unlocked.7z`. The verified input selects the unlocked profile by
default. OT‑208 opens in the shared window. Use `--headless` for capture runs
without it. [OT‑208 launch options](docs/devices/alcatel-ot208/README.md#run-and-configuration)

The graphical firmware library opens when Ogygia starts without arguments.
Choose **Open firmware folder…** and select the folder containing your dumps.
Ogygia initially scans the working directory's `firmware` folder. To launch an
image directly, choose **File → Open firmware file…**. The library shows devices from oldest to newest,
and OT-208 cards identify the locked and unlocked firmware. Right-click a
preview card to open **Launch settings…** and save overrides for that model,
including its test SIM, supported hacks, startup optimizations and screen
palette. Internet at startup and WAP gateway settings are available only on
supported devices. **Screen** adjusts the dashboard previews.
Open **Media Player** from the dashboard to switch between supported phones,
play host or guest sounds and save them as WAV.
See the [firmware library and Player guide](docs/shared/shared-host-window.md#firmware-library).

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

Rebooting normally retains phone storage. On supported devices, `--fresh-nvram`
starts from erased storage or the supplied image baseline. Read-only Alcatel
NOR may reject guest program/erase operations, so initial filesystem setup can
require writable storage. Set `--nvram` explicitly to keep storage in one place
when changing capture directories.

Capture and storage defaults depend on the selected model. To carry data forward
from an earlier portable installation, point Ogygia at the existing storage with
`--nvram` or OT-208's `--storage`. Set `save_state_directory` in your host settings
to use an existing folder of save slots.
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

- **File** opens firmware and the Media Player, returns to the dashboard,
  takes a PNG screenshot (**F12**), or closes the emulator.
- **Emulation** contains scale, numpad layout, rotation, save states and optional direct typing.
- **NVRAM** imports or exports portable `.ppnv` storage. **Reset NVRAM**
  clears saved phone data after confirmation.
- **Phone → Reboot phone** boots the current firmware again and retains saved
  data. **Phone** also contains device-specific startup and language instructions.
- **SIM** inserts or ejects the local test card. The shortcut is **F9** where supported.
- **Interfacing** connects to the emulated phone through AT and serial channels or sends files where supported.
- **Internet** enables WAP browsing and configures the gateway on supported devices.
  **Listen to dial-up** is available for virtual circuit-switched data, currently on the W5200.
- **Screen** previews and applies LCD palettes on monochrome phones.
- **Help** contains project community links and About.

Auto scale fits and centers the window on startup. Rotation can reduce zoom to
keep the window on screen and restores the original zoom when it fits again.
Rotation also remaps the D-pad and arrow controls while native LCD captures
keep their orientation. Direct typing is off by default and uses the phone's
original text routines. Menu guides display instructions only; they do not
send keys or change phone settings.
See the [shared-window guide](docs/shared/shared-host-window.md).

Screenshots save a PNG for each visible LCD with a firmware frame, at its
native resolution with the current rotation and selected palette. They go in
the `screenshots` subdirectory of the run's output folder. Filenames use the
local date and time.

Save slots live at
`savestates/<machine-id>/<firmware-sha256>/slot1.ppst` through `slot5.ppst`,
unless a host preference overrides the directory. Loading requires matching
firmware and compatible runtime/settings. Complete resumable states are
separate from persistent phone storage and diagnostic dumps; see
[save-state compatibility](docs/shared/save-states.md).

AT/serial endpoints start Off. To list a model's channels without loading
firmware, specify its machine ID:

```powershell
.\ogygia-release.exe --machine alcatel-ot715 --at-list-channels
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
When a machine stops with an error, Ogygia prints the path to a single JSON
report in `crashreports/`. Review the file and send it to the developer with
a short description of what you did. For other bugs, include the command,
firmware SHA-256, starting storage, configuration and relevant captures.
See [crash reports and runtime artifacts](docs/shared/artifacts.md#crash-reports).

## Build and validate

```powershell
.\scripts\build.ps1 debug
.\scripts\build.ps1 release
.\.venv\Scripts\python.exe scripts/run_firmware_regression.py C:\firmware
```

Windows builds preserve unrelated installed files and run staged/installed
runtime self-tests. Use `-NoInstall` to build a complete staged package while
another emulator is running. Native builders use an existing compiler; pass
`-Zig C:\tools\zig.exe` when needed. See
[packaging and audits](docs/shared/build-packages.md).

The regression runner verifies the external firmware by SHA-256 and runs
the full headless test suite, including interrupt, interruption and resume
checks. With no directory argument it searches the current directory's
`firmware` folder and `C:\firmware` on Windows. It saves a summary, exact
test IDs and traces, a live event journal, the console log and JUnit output.
See [firmware regression and partial runs](docs/README.md#running-firmware-regression).

[Documentation index](docs/README.md) ·
[Shared architecture](docs/shared/architecture.md) ·
[Device contracts](devices/) ·
[Release notes](docs/releases/v0.4.0.md) ·
[License](LICENSE) · [Dependency notices](THIRD_PARTY_NOTICES.md)

With 🩶 by Tim Abdiukov

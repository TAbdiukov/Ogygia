# Original-firmware phone emulator

Run LG W5200 and Alcatel OT-715 ARM/Thumb firmware through their original
bootstrap, RTOS, menus and graphics. Each phone owns its loader, hardware model
and compatibility policies. CPU execution, host UI and reusable services are
shared. Supply firmware at runtime; firmware and supplied phone/decompiler
reference C are never bundled or compiled into the emulator.

## Status and scope

LG W5200 and OT-715 support a clickable keypad, local test SIM, reset, persistent phone
storage, five save-state slots, optional screen rotation and optional direct
typing through guarded original text routines. Both use the shared host audio
mixer and expose their implemented native AT channel through shared endpoints.

| Device | Implemented and evidenced behavior | Main limits |
| --- | --- | --- |
| [LG W5200](docs/devices/lg-w5200/README.md) | Native menus, main and secondary displays, local SIM/registration, phone storage, text input, sampled-wave/Composer audio, ringtone cleanup and Native AT | Scoped hardware substitutions and incomplete peripheral/audio coverage; no cellular service |
| [Alcatel OT-715](docs/devices/alcatel-ot715/README.md) | Native Home/menus, Killer Expo controls, language persistence, startup/SEQ/IAL sound, supported VOX/Games decoding, virtual battery/identity, held-C shutdown and Wired AT | Guarded virtual factory/DSP/radio policies; approximate SEQ/IAL timbres; incomplete timing/game/peripheral coverage; no cellular or optical IrDA service |
| [Alcatel OT-756 diagnostics](docs/devices/alcatel-ot756/README.md) | Original fresh reset to native Home under an explicit virtual-board profile, native No-SIM output, task dispatch/IRQ, saved-route physical menus, test SIM ATR/card-file access, and [native number/SMS typing](docs/devices/alcatel-ot756/direct-typing.md) | Incomplete port; exact-image auto-detection and Home-tested HLE launch defaults; browser typing, gameplay, native settings durability and lifecycle remain incomplete |

The [LG implementation status](docs/devices/lg-w5200/implementation-plan.md)
and [OT current status](OT715_STATUS.md) distinguish supported routes,
compatibility policies and open issues. OT's optional Cyberpoint hack adds a
Games choice and is off by default. Recorded validation covers specific images
and scenarios; it does not establish complete handset compatibility or physical
clock calibration.

## Run and configuration

Keep a packaged directory together and provide your own image:

```powershell
.\w5200emu-release.exe C:\firmware\phone.bif --sim
.\w5200emu-release.exe C:\firmware\ot715.dat --sim
.\w5200emu-release.exe C:\firmware\ot756.bin --sim
```

The launcher recognizes the supported OT-715 vector layout and the exact supported
OT-756 image; other images retain LG's loader. `--machine` selects any registered
model explicitly. Filenames and extensions do not select a device; model/profile
selectors must agree. OT-756 uses its [Home-tested HLE defaults](docs/devices/alcatel-ot756/launch-defaults.md)
without a separate JSON file. Omit `--headless` for its [keypad window](docs/devices/alcatel-ot756/host-window.md),
whose physical-contact API has [native menu evidence](docs/devices/alcatel-ot756/menu-leaf-type.md).
Known wrong-model selections fail. The local SIM is absent by default on all
three phones; `--sim` inserts it before boot.

The [OT-756 guide](docs/devices/alcatel-ot756/README.md) also provides optional
diagnostic startup JSON and the named `lcd-startup` capture command. That route captures
the original ALCATEL startup frame headlessly; it does not establish native Home.
The separate [Home acceptance](docs/devices/alcatel-ot756/home-acceptance.md)
records the uninterrupted native run and its explicit profile/reproduction scope.
OT-756 also exposes [UART 0 and UART 1](docs/devices/alcatel-ot756/uart.md)
through Interfacing and raw console, terminal or TCP endpoints. Firmware must
enable each port; a native AT service remains unidentified.

Source setup requires 64-bit Python 3.11+:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe run.py C:\firmware\phone.bif --sim
```

For OT VOX playback from source, build the independent decoder with an existing
Zig compiler:

```powershell
.\.venv\Scripts\python.exe scripts/build_ot715_vox_codec.py --zig C:\tools\zig.exe
```

An existing GCC/Clang style compiler is also supported through `--cc`.
Packaged builds include the decoder; the builder downloads nothing. See
[VOX playback](docs/devices/alcatel-ot715/ot715-vox-playback.md) for codec evidence
and supported resource boundaries.

Bundled [device contracts](devices/) index each implementation, evidence and
compatibility boundary. Editable JSON/TOML host files use `--host-config`;
repeat `--host-set key=value` for overrides. [profiles/host.json](profiles/host.json)
is an explicit example, including `rotation_controls=false`; loading it
overrides OT's device default of visible rotation buttons.

Model settings remain separate: LG accepts JSON/TOML `--config` and repeated
`--set section.field=value`; OT accepts a validated JSON `--config`. See
[LG configuration](docs/devices/lg-w5200/configuration.md) and the
[OT guide](docs/devices/alcatel-ot715/README.md) for model defaults, timing,
strict compatibility options and diagnostic experiments.

```powershell
# Separate phone storage and host preferences
.\.venv\Scripts\python.exe run.py C:\firmware\ot715.dat --sim --nvram ot715.nv --host-set rotation_controls=true --host-set save_state_directory=states

# Repeatable LG input/AT run with isolated storage
.\.venv\Scripts\python.exe run.py C:\firmware\phone.bif --headless --deterministic --nvram artifacts/devices/lg-w5200/test/phone.nv --fresh-nvram --input-script examples/dial-1.json --at-script examples/at-basic.txt --max-quanta 400 --output artifacts/devices/lg-w5200/test
```

`--operator-name Test` overrides the local card/provider name. Both devices
accept `--mute` and `--volume 0.5`; unmuted headless runs capture supported
decoded/synthesized sound as `audio.wav`.

Normal resets retain phone storage. `--fresh-nvram` starts LG storage erased or
restores OT storage to the supplied image baseline. `--read-only-nvram` prevents
state-file changes; on OT it also rejects guest flash program/erase operations,
so fresh native filesystem initialization needs writable storage. Use separate
state files for separate firmware images.

Defaults without profile or command-line overrides are:

| Setting | LG W5200 | Alcatel OT-715 |
| --- | --- | --- |
| Phone storage | `phone.nv` in the process working directory | `ot715.nv` in the selected output directory |
| Diagnostic output | `artifacts/devices/lg-w5200/latest` | `artifacts/devices/alcatel-ot715/latest` |
| Headless run budget | 2,000 quanta from the model profile | 10,000 quanta from the launcher |
| Windowed run budget | Unlimited | Unlimited |
| Host timing (`auto`) | Elapsed in a window; deterministic headlessly | Elapsed in a window; deterministic headlessly |

Changing OT's output directory also selects a different default storage file.
Use an explicit `--nvram` path when captures should move while phone storage
stays in one place. LG's storage path is configured independently of output.

## Controls and host features

| Host control | LG W5200 | Alcatel OT-715 |
| --- | --- | --- |
| Arrows / Enter | Navigate / OK | Navigate / OK |
| F1 / F11 | Left / right softkey | No corresponding softkey binding |
| F10 | Call | Phone key |
| Backspace | Clear | C |
| Escape | End/Power | C/back |
| PageUp / PageDown | Volume Up / Down | No dedicated volume key binding |
| Numpad + / - | Volume Up / Down in Original layout; reversed in Phone layout | No dedicated volume key binding |
| F9 | Insert/eject local SIM | Insert/eject local SIM and restart, retaining phone storage |
| F2 / F3 / F4 | Save slot / next slot / load slot | Save slot / next slot / load slot |

The default **Phone** numpad arrangement maps PC Numpad7 to phone digit 1.
Choose **Original** in **Emulation** to follow PC digit labels. OT uses the
native navigation key for volume where its current screen supports it. Its
**Personal** button runs the configured shortcut. Device guides contain native
menu routes, language instructions and game controls.

The shared menu bar provides:

- **File**: open firmware or close. Opening another image saves the current
  phone's storage before launching the selected device.
- **Phone**: reset, **Import NVRAM…**, **Export NVRAM…**, **Reset NVRAM…** and **Change language**
  instructions. Language guidance does not change the firmware setting.
- **SIM**: insert or eject the local test card.
- **Emulation**: scale, numpad arrangement, save states, **Direct typing** and
  **Screen and D-pad rotation**. OT also offers **Enable Cyberpoint game** in
  its **Hack** section; changing it restarts the phone and retains storage.
- **Interface**: native AT console, command-line or TCP endpoint selection.
- **Help**: Legacy Computing Wiki, ROMphonix Club support Discord and About.

Rotation buttons are visible by default on OT and hidden by default on LG.
Rotation remaps keyboard arrows and the on-screen D-pad relative to the visible
screen; digits, native pixels and captures retain their meanings. Direct typing
is off by default and follows each device's original text/glyph restrictions.
All devices default to Auto scale and a centered window fitted to the usable
desktop, allowing room for operating-system borders and the taskbar. Manual
scale remains available. LG also offers its secondary display.
The [shared NVRAM controls](docs/shared/nvram.md) import/export portable `.ppnv`
bundles with device configuration metadata, independently of an exact emulator
build. Import restarts the current device with that storage at its own local
path; confirmed Reset NVRAM discards local settings and starts fresh storage.
Routine orange notices clear after seven seconds; storage, restart and
stopped-emulation errors remain visible. See the
[shared window](docs/shared/shared-host-window.md) for the host contract.

Save states use `savestates/<machine-id>/<firmware-sha256>/slot1.ppst` through
`slot5.ppst`. Loading requires matching firmware and compatible runtime/settings.
These complete resumable states are separate from persistent phone storage and
diagnostic dumps. Create new OT states after a reset when upgrading incompatible
sound, factory or timing policies; persistent NOR/settings remain usable. See
[save states](docs/shared/save-states.md) for compatibility and restoration rules.

AT endpoints start Off unless requested:

```powershell
.\w5200emu-release.exe --machine lg-w5200 --at-list-channels
.\w5200emu-release.exe --machine alcatel-ot715 --at-list-channels
.\w5200emu-release.exe C:\firmware\phone.bif --at-console native
.\w5200emu-release.exe C:\firmware\ot715.dat --sim --at-stdio wired
.\w5200emu-release.exe C:\firmware\ot715.dat --headless --max-quanta 0 --at-socket wired=127.0.0.1:7150
```

Console, command line and TCP are exclusive owners of each channel. For
`--at-stdio`, wait for boot, type AT in the launching terminal and press Enter.
Native replies go to stdout; diagnostics go to stderr. TCP defaults to loopback;
port 0 prints a free port. Successful reset/load closes endpoints; reopen them
afterward. Failed reset or state-load validation retains the active session
and endpoints.
OT endpoint requests attach its boot-time virtual wired cable, which is
exclusive with Infrared. The GUI's **Interface → Wired AT → Attach cable and
reset…** / **Detach cable and reset…** actions retain storage and leave
endpoints Off. Optical IrDA has no host AT endpoint. See
[shared AT interfaces](docs/shared/at-interfaces.md).

## Validation and limitations

Windowed runs continue until closed unless given a budget or milestone.
`--max-quanta 0` removes the limit; headless defaults are model-specific.
`--stop-at` accepts model milestones, and `--trace` selects diagnostic categories.
Exit codes are **0** completion, **1** diagnostic, **2** budget exhausted and
**130** interrupted. A bounded run ending at its budget is not a complete-boot
pass. Report issues with the command, firmware hash, starting storage, settings
and relevant captures.

Default captures go to `artifacts/devices/<machine-id>/latest`; select a named
`--output` folder to retain a run. Shared checks and package audits belong under
`artifacts/shared/`. Firmware, reference inputs, NVRAM, save states, captures,
builds and credentials stay outside commits. See
[runtime artifacts](docs/shared/artifacts.md).

```powershell
.\scripts\build.ps1 debug
.\scripts\build.ps1 release
$env:W5200_FIRMWARE='C:\firmware\phone.bif'
$env:OT715_FIRMWARE='C:\firmware\ot715.dat'
$env:OT756_FIRMWARE='C:\firmware\ot756.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler
```

Builds preserve unrelated files in installed distributions. `-NoInstall`
creates a complete staged package while another emulator is running.
`-SkipRuntimeSelfTest` omits executable self-tests only when explicitly selected;
ordinary builds run them. Firmware tests skip when their external image
environment variable is unset. Skipped checks are not passes. Device evidence
records the source revision, scenario and limits of historical results; those
results do not validate later changes automatically.

## Evidence index

- [Documentation guide](docs/README.md): ownership, current guides and evidence conventions.
- [Shared emulator](docs/shared/README.md): architecture, contracts, UI, state and packaging.
- [LG W5200](docs/devices/lg-w5200/README.md): device operation, compatibility and validation.
- [Alcatel OT-715](docs/devices/alcatel-ot715/README.md): device operation, compatibility and validation.
- [LG implementation status](docs/devices/lg-w5200/implementation-plan.md) and [OT current status](OT715_STATUS.md): supported coverage and remaining issues.
- [v0.2.0 release notes](docs/releases/v0.2.0.md) and
  [historical v0.1.0 release](docs/releases/v0.1.0.md).

Future device evidence belongs under `docs/devices/<machine-id>/`, with a bundled
`devices/<machine-id>/definition.json` indexing its implementation and findings.
A definition file needs corresponding model code to implement a device.

[License](LICENSE) · [Dependency notices](THIRD_PARTY_NOTICES.md).

With 🩶 by Tim Abdiukov

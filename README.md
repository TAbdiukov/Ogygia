# Original-firmware phone emulator

Run LG W5200, Alcatel OT-715, Alcatel OT-756 and experimental Alcatel OT-208 ARM/Thumb firmware through
their original bootstrap, RTOS, menus and graphics. Each phone owns its loader, hardware model
and compatibility policies. CPU execution, host UI and reusable services are
shared. Supply firmware at runtime; firmware and supplied phone/decompiler
reference C are never bundled or compiled into the emulator.

## Status and scope

LG W5200 is highly playable, and Alcatel OT-715 is generally playable.
OT-756 runs native Home, menus and selected applications; sound support is best
effort. It can take multiple seconds per frame and is primarily for development
and investigation. Shared launcher and host features do not imply equal
performance or compatibility across the devices.

Experimental [Alcatel OT-208 bring-up](docs/devices/alcatel-ot208/README.md)
executes the original bootstrap and renders its authentic 128x128 ALCATEL
startup logo. Normal launches stop there and show that this is the locked
image's current support limit; further locked-image bring-up is shelved.
The unlocked variant completes its native startup animation and reaches the
[no-SIM standby screen](docs/devices/alcatel-ot208/no-sim-standby.md).
A [fresh-reset internal Star press](docs/devices/alcatel-ot208/native-star-ui-transition.md)
reaches the native number editor and visibly renders `*`. OT-208 now uses the
[shared host window](docs/devices/alcatel-ot208/shared-host-window.md) and
[five complete save-state slots](docs/devices/alcatel-ot208/save-states.md).
Loading the genuine no-SIM state skips the cold boot; the normal window's
on-screen Star button has reached that same native `*` editor. A saved headless
continuation now renders [native `*1`](docs/devices/alcatel-ot208/native-star-one-transition.md)
through the second stop and next tone start. A subsequent native End event
returns to [no-SIM Home/standby](docs/devices/alcatel-ot208/native-end-home-return.md),
confirmed by its frame, handlers and another million stable admissions.
The explicit `profiles/ot208-unlocked-interactive.toml` adds reusable native
audio request epochs and reaches the original `*#06#` screen, displaying the
labelled virtual test identity `135790246811222`. External phone storage,
approximate MIDI playback and raw UART endpoints are implemented. Shared
physical keyboard acceptance, SIM-present Home, full reboot/settings durability
and virtual power-off remain in progress.
The launcher recognizes
its exact supported external image regardless of
filename; `--machine alcatel-ot208` selects the diagnostic runner explicitly.
An [explicit external unlocked scatter variant](docs/devices/alcatel-ot208/unlocked-variant.md)
uses the explicit `profiles/ot208-unlocked.toml` compatibility configuration for
active bring-up. Supplied clear provisioning data and virtual runtime storage
allow native initialization to continue; they do not implement the chip cipher.
Its approved virtual SIM inputs cover native no-response handling, shutdown,
FIFO cleanup and the [four bounded startup attempts](docs/devices/alcatel-ot208/virtual-sim-initial-retries-candidate.md).
FM initialization uses a separately approved virtual unresponsive interface.
Physical card/tuner behavior remains open.

All four phones use shared host controls, device-specific keypads, Reset and
five save-state slots. LG W5200, Alcatel OT-715 and Alcatel OT-756 additionally
provide local test SIMs, persistent phone storage and optional direct typing
through original firmware routines. Their supported
peripherals are listed below; audio and serial services remain model-specific.

| Device | Implemented and evidenced behavior | Main limits |
| --- | --- | --- |
| [LG W5200](docs/devices/lg-w5200/README.md) | Native menus, main and secondary displays, local SIM/registration, phone storage, text input, sampled-wave/Composer audio, ringtone cleanup and Native AT | Scoped hardware substitutions and incomplete peripheral/audio coverage; no cellular service |
| [Alcatel OT-715](docs/devices/alcatel-ot715/README.md) | Native Home/menus, Killer Expo controls, language persistence, startup/SEQ/IAL sound, supported VOX/Games decoding, virtual battery/identity, held-C shutdown and Wired AT | Guarded virtual factory/DSP/radio policies; approximate SEQ/IAL timbres; incomplete timing/game/peripheral coverage; no cellular or optical IrDA service |
| [Alcatel OT-756](docs/devices/alcatel-ot756/README.md) | Original reset to native Home, No-SIM output, physical menus, local test SIM, [virtual battery](docs/devices/alcatel-ot756/battery.md) and [synthetic identity](docs/devices/alcatel-ot756/equipment-identity.md), [number/SMS/browser URL typing](docs/devices/alcatel-ot756/direct-typing.md), practical Gulo's Tale first-level completion with shortcuts, NOR-only language persistence, virtual SOS/Hands-Free controls, native wired AT/raw UARTs, [best-effort MIDI/WAVE sound and track switching](docs/devices/alcatel-ot756/sound.md), and [physical power-key shutdown retaining the window](docs/devices/alcatel-ot756/runtime-errors-and-power.md) | Multiple seconds per frame; virtual board/HLE policies and approximate voices; sound-menu/Java-player routing and clean game exit remain unverified; no live MP3/AMR decoding or confirmed MP4 playback; no cellular or optical IrDA service |
| [Alcatel OT-208](docs/devices/alcatel-ot208/README.md) | Locked-image native logo cap; unlocked no-SIM Home, shared window/states, native `*#06#`, per-request audio, external phone storage and raw UART wires | Experimental virtual board and approximate sound; physical keyboard, SIM-present Home, full persistence reboot, shutdown, direct typing and native AT remain in progress |

OT-756's [Photo](docs/devices/alcatel-ot756/camera.md) and
[Video](docs/devices/alcatel-ot756/video-camera.md) guides cover deterministic
blank capture, native JPEG rendering/H.263 encoding, temporary-capture discard,
exit and physical reopen. These saved-route results do not establish album
durability or general playback. No host camera is used. Its
[shared image layout](docs/devices/alcatel-ot756/shared-image-widget-layout.md)
handles absent images through native logic; the placeholder and release timeout
retain their documented limits. [Infrared controls](docs/devices/alcatel-ot756/infrared.md)
have native evidence without an optical peer.

The [LG implementation status](docs/devices/lg-w5200/implementation-plan.md)
and the [OT-715 status](docs/devices/alcatel-ot715/OT715_STATUS.md) and
[OT-756 status](docs/devices/alcatel-ot756/OT756_STATUS.md) distinguish supported routes,
compatibility policies and open issues. OT-715's optional Cyberpoint hack adds a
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
OT-756 and OT-208 images; other images retain LG's loader. `--machine` selects any registered
model explicitly. Filenames and extensions do not select a device; model/profile
selectors must agree. OT-756 uses model-owned [HLE launch defaults](docs/devices/alcatel-ot756/launch-defaults.md)
without a separate JSON file. Its startup inputs retain their historical Home
evidence; the default clock has [separate staged validation](docs/devices/alcatel-ot756/clock-lifecycle-2026-10-27.md).
Its virtual clock uses four raw ticks
and a 2000-instruction allowance per device epoch, honoring short device
deadlines more closely. `--legacy-clock` selects the legacy frame grid,
yield-based device epochs, 32 raw ticks and 1000-instruction default; an explicit
`--quantum` wins. Existing
archives require their captured clock/profile settings and are never silently
retimed. Physical oscillator frequency remains unknown. Omit `--headless` for its [keypad window](docs/devices/alcatel-ot756/host-window.md),
whose physical-contact API has [native menu evidence](docs/devices/alcatel-ot756/menu-leaf-type.md).
Known wrong-model selections fail. The local SIM is absent by default on LG,
OT-715 and OT-756; `--sim` inserts it before boot. OT-208 has no implemented
host SIM insertion action.

The [OT-756 guide](docs/devices/alcatel-ot756/README.md) covers device-specific
operation and diagnostic tools. Its [Home acceptance](docs/devices/alcatel-ot756/home-acceptance.md)
records the uninterrupted native run and its explicit profile/reproduction scope.
[Console boot progress](docs/devices/alcatel-ot756/console-progress.md) reports work
counts and native stage notices during startup; these do not establish visible output.

The supported source setup uses 64-bit CPython 3.11+:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe run.py C:\firmware\phone.bif --sim
.\.venv\Scripts\python.exe run.py C:\firmware\ot715.dat --sim
.\.venv\Scripts\python.exe run.py C:\firmware\ot756.bin --sim
```

For OT-715 VOX playback from source, build the independent decoder with an existing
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
overrides OT-715's device default of visible rotation buttons.

Model settings remain separate: LG accepts JSON/TOML `--config` and repeated
`--set section.field=value`; OT-715 and OT-756 accept a validated JSON `--config`.
OT-208 accepts JSON/TOML and requires its explicit unlocked compatibility profile.
OT-756 merges partial JSON overrides into its model-owned runtime defaults.
See [LG configuration](docs/devices/lg-w5200/configuration.md), the
[OT-715 guide](docs/devices/alcatel-ot715/README.md) and
[OT-756 launch defaults](docs/devices/alcatel-ot756/launch-defaults.md) for model
settings, timing, compatibility options and diagnostic experiments.

```powershell
# Separate phone storage and host preferences
.\.venv\Scripts\python.exe run.py C:\firmware\ot715.dat --sim --nvram ot715.nv --host-set rotation_controls=true --host-set save_state_directory=states

# Repeatable LG input/AT run with isolated storage
.\.venv\Scripts\python.exe run.py C:\firmware\phone.bif --headless --deterministic --nvram artifacts/devices/lg-w5200/test/phone.nv --fresh-nvram --input-script examples/dial-1.json --at-script examples/at-basic.txt --max-quanta 400 --output artifacts/devices/lg-w5200/test
```

On LG W5200 and OT-715, `--operator-name Test` overrides the local card/provider name.
All three devices accept `--mute` and `--volume 0.5`; unmuted headless runs capture
supported decoded/synthesized sound as `audio.wav`. OT-756's supported formats
and current native-audition limits are listed in its [sound guide](docs/devices/alcatel-ot756/sound.md).

The separate [OT-756 ringtone anthology exporter](docs/devices/alcatel-ot756/ringtone-anthology.md)
uses ffmpeg offline for AMR/MP3 tracks. Those exports do not provide an
in-emulator AMR/MP3 codec or establish MP4 playback.

OT-756 can also play an external `.mid`/`.midi` and render `audio.wav` without
booting the phone. Use a new output directory; add `--mute` for WAV rendering only:

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot756.bin --headless --play-midi C:\music\song.mid --output artifacts\custom-midi
```

This uses the emulator's OT-756 sound engine and host audio output. See
[custom MIDI playback and rendering](docs/devices/alcatel-ot756/host-midi.md).

Normal resets retain phone storage. `--fresh-nvram` starts LG storage erased or
restores Alcatel storage to the supplied image baseline. `--read-only-nvram` prevents
state-file changes; on both Alcatel models it also rejects guest flash program/erase operations,
so fresh native filesystem initialization needs writable storage. Use separate
state files for separate firmware images.

Defaults without profile or command-line overrides are:

| Setting | LG W5200 | Alcatel OT-715 | Alcatel OT-756 |
| --- | --- | --- | --- |
| Phone storage | `w5200.nv` in the working directory | `ot715.nv` under output | `ot756.nv` under output |
| Output | `artifacts/devices/lg-w5200/latest` | `artifacts/devices/alcatel-ot715/latest` | `artifacts/devices/alcatel-ot756/latest` |
| Headless work budget | 2,000 quanta | 10,000 quanta | 10,000 quanta |
| Windowed budget | Unlimited | Unlimited | Unlimited |
| Host timing (`auto`) | Elapsed in a window; deterministic headlessly | Elapsed in a window; deterministic headlessly | Corrected deterministic device epochs; physical clock rate unknown |

Changing either Alcatel model's output directory also selects a different default storage file.
Use an explicit `--nvram` path when captures should move while phone storage
stays in one place. LG's storage path is configured independently of output.

## Controls and host features

OT-208's [shared-window controls](docs/devices/alcatel-ot208/shared-host-window.md)
use F5/F6 softkeys, F7/F8 Star/Hash, Enter/Arrows and F10/F11 Send/End.
F2/F3/F4 save, select one of five slots and load. The on-screen Star button is
confirmed through native rendering after a saved no-SIM start; physical F7
keyboard acceptance remains open. Its SIM, direct typing, AT, portable NVRAM
and Open ROM actions remain unavailable. The following table covers the other
three phones.

| Host control | LG W5200 | Alcatel OT-715 | Alcatel OT-756 |
| --- | --- | --- | --- |
| Arrows / Enter | Navigate / OK | Navigate / OK | Navigate / OK |
| Softkeys | F1 / F11 | No separate binding | F5 / F6 |
| Call | F10 | F10 Phone key | F10 Accept / F11 Deny/End |
| Backspace | Clear | C | C |
| Escape | End/Power | C/back | C/back |
| PageUp / PageDown | Volume Up / Down | No dedicated binding | No dedicated binding |
| Numpad + / − | Volume, following numpad layout | No dedicated binding | No dedicated binding |
| F9 | Insert/eject SIM | Insert/eject SIM and restart | Insert/eject SIM and restart |
| F2 / F3 / F4 | Save / next slot / load | Save / next slot / load | Save / next slot / load |
| Other handset keys | See LG guide | Personal key | F7 Personal/Camera, F8 alternate Call/End |

The default **Phone** numpad arrangement maps PC Numpad7 to phone digit 1.
Choose **Original** in **Emulation** to follow PC digit labels. OT-715 uses the
native navigation key for volume where its current screen supports it. Its
**Personal** button runs the configured shortcut. Device guides contain native
menu routes, language instructions and game controls.

Hold OT-756's **F11 (Deny/End)** for its
[recorded native shutdown route](docs/devices/alcatel-ot756/runtime-errors-and-power.md#physical-end-key-normal-shutdown-2026-10-26).
Reset and load remain available after power-off. Its
[language instructions](docs/devices/alcatel-ot756/language-instructions.md) and
[Gulo's Tale controls and shortcut scope](docs/devices/alcatel-ot756/games-evidence.md#native199-practical-first-level-playability-with-shortcuts)
describe the corresponding native menu routes.

The shared menu bar provides:

- **File**: open firmware or close. Opening another image saves the current
  phone's storage before launching the selected device.
- **NVRAM**: **Import NVRAM…**, **Export NVRAM…** and confirmed **Reset NVRAM…**.
- **Phone**: reset and **Change language**
  instructions. Language guidance does not change the firmware setting.
- **SIM**: insert or eject the local test card.
- **Emulation**: scale, numpad arrangement, save states, **Direct typing** and
  **Screen and D-pad rotation**. OT-715 also offers **Enable Cyberpoint game** in
  its **Hack** section; changing it restarts the phone and retains storage.
- **Interfacing**: native AT and serial console, command-line or TCP endpoint selection.
  OT-756 also offers **Send file to phone…** through its
  [native filesystem bridge](docs/devices/alcatel-ot756/file-transfer.md).
- **Help**: Legacy Computing Wiki, ROMphonix Club support Discord and About.

Rotation buttons are visible by default on OT-715 and hidden by default on LG W5200, OT-756 and OT-208.
Rotation remaps keyboard arrows and the on-screen D-pad relative to the visible
screen; digits, native pixels and captures retain their meanings. Direct typing
is off by default and follows each device's original text/glyph restrictions.
All devices start with Auto scale and a centered window fitted to the usable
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
diagnostic dumps. Create new Alcatel states after a reset when upgrading incompatible
sound, factory or timing policies; persistent NOR/settings remain usable. See
[save states](docs/shared/save-states.md) for compatibility and restoration rules.

AT endpoints start Off unless requested:

```powershell
.\w5200emu-release.exe --machine lg-w5200 --at-list-channels
.\w5200emu-release.exe --machine alcatel-ot715 --at-list-channels
.\w5200emu-release.exe --machine alcatel-ot756 --at-list-channels
.\w5200emu-release.exe C:\firmware\phone.bif --at-console native
.\w5200emu-release.exe C:\firmware\ot715.dat --sim --at-stdio wired
.\w5200emu-release.exe C:\firmware\ot756.bin --sim --at-stdio wired
.\w5200emu-release.exe C:\firmware\ot715.dat --headless --max-quanta 0 --at-socket wired=127.0.0.1:7150
```

Console, command line and TCP are exclusive owners of each channel. For
`--at-stdio`, wait for boot, type AT in the launching terminal and press Enter.
Native replies go to stdout; diagnostics go to stderr. TCP defaults to loopback;
port 0 prints a free port. Successful reset/load closes endpoints; reopen them
afterward. Failed reset or state-load validation retains the active session
and endpoints.
OT-715 endpoint requests attach its boot-time virtual wired cable, which is
exclusive with Infrared. The GUI's **Interfacing → Wired AT → Attach cable and
reset…** / **Detach cable and reset…** actions retain storage and leave
endpoints Off.

OT-756 exposes [Wired AT, UART 0 and UART 1](docs/devices/alcatel-ot756/uart.md)
through Interfacing and console, command-line or TCP endpoints. Wired AT requests
the original firmware service; its native parser and transmitter return `OK`.
Wired AT and raw UART 0 share the same peripheral and cannot be opened together.
Raw UARTs transport bytes without interpreting commands; UART 1 requires prior
native driver initialization. Optical IrDA has no host AT endpoint. See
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
- [Alcatel OT-756](docs/devices/alcatel-ot756/README.md): device operation, compatibility and validation.
- [Alcatel OT-208](docs/devices/alcatel-ot208/README.md): unlocked no-SIM standby, shared UI/save states, native Star button transition and remaining input/audio limits.
- [LG implementation status](docs/devices/lg-w5200/implementation-plan.md): supported coverage and remaining issues.
- [OT-715 current status](docs/devices/alcatel-ot715/OT715_STATUS.md): supported coverage, compatibility policies and remaining issues.
- [OT-756 compatibility status](docs/devices/alcatel-ot756/OT756_STATUS.md): supported routes, open limits and fixed validation records; [bring-up history](docs/devices/alcatel-ot756/status-history.md) preserves earlier checkpoints.
- [v0.2.0 release notes](docs/releases/v0.2.0.md) and
  [historical v0.1.0 release](docs/releases/v0.1.0.md).

Future device evidence belongs under `docs/devices/<machine-id>/`, with a bundled
`devices/<machine-id>/definition.json` indexing its implementation and findings.
A definition file needs corresponding model code to implement a device.

[License](LICENSE) · [Dependency notices](THIRD_PARTY_NOTICES.md).

With 🩶 by Tim Abdiukov

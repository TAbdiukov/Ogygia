# Original-firmware phone emulator

Run LG W5200 and Alcatel OT-715 ARM/Thumb firmware through their original
bootstrap, RTOS, menus and graphics. Each phone has its own loader and hardware
model; CPU, host UI and reusable services are shared. Firmware is supplied at
runtime and is never bundled or compiled from reference C.

Both phones support a clickable keypad, local test SIM, reset, persistent phone
storage, five save-state slots and optional host screen rotation. Both play
firmware sound through the shared host mixer; OT coverage currently includes
its startup sequence and native SEQ/IAL ringtone previews with explicitly approximate
instruments. Supported original OT VOX and Games resources use the independent
GSM-HR decoder described in [VOX playback](docs/devices/alcatel-ot715/ot715-vox-playback.md).

The [ringtone field investigation](docs/devices/alcatel-ot715/ot715-ringtone-field-evidence.md)
corrects implicit melodic routing, authentic ROM channel 9 kit selection,
the provisional IAL octave mapping and its harmonic-family approximation.
The [kit synthesis evidence](docs/devices/alcatel-ot715/ot715-percussion-rendering.md)
distinguishes recovered ROM parameters from remaining timbre approximations.
Create fresh OT save states for these sound policies; existing phone storage remains usable.
OT has an [approximate held-C DSP endpoint](docs/devices/alcatel-ot715/ot715-c-key-sound.md)
for the missing factory cue. A [virtual RF profile](docs/devices/alcatel-ot715/ot715-virtual-radio-profile.md)
now lets original radio initialization and resource teardown execute. Fresh
menu-held C produces finite sound through native DATA, acknowledgement and
cleanup, including repeated input and Reset. Home's later power-off file request
genuinely cancels the earlier cue, then completes its separate native file sound.
The file wake also follows the [native request counter after Games](docs/devices/alcatel-ot715/ot715-game-exit-shutdown.md),
including Killer Expo explosion audio before held-C power-off.
Power-off also retains the [completed C cue after Infrared](docs/devices/alcatel-ot715/ot715-infrared-shutdown.md)
when a second C hold starts from Home.
The [native final shutdown command](docs/devices/alcatel-ot715/ot715-shutdown.md)
lets the phone power off while the host window keeps Reset available. The
evidence notes distinguish the two sounds and the acoustic model's limits.
Both phones offer optional direct typing through their original text routines. W5200 also has its
secondary display and a native AT channel in the shared Interface menu.
OT-715 uses guarded factory-resource HLE by default because the supplied image
has erased board data. Peripheral coverage and timing remain incomplete;
cellular calls and live radio service are outside scope.
OT's original `*#06#` uses a stable numeric virtual factory identity; see
[identity evidence and save-state compatibility](docs/devices/alcatel-ot715/ot715-imei.md).
OT supplies a [coherent virtual factory container and full battery](docs/devices/alcatel-ot715/ot715-virtual-battery.md).
Original firmware checks its checksum and calculates the battery percentage,
voltage status and notifications from virtual board data. Earlier substituted
battery reports have been removed. Factory data also lets physical `#` complete
its native display-timer path. The virtual coefficients remain approximations;
physical factory calibration is unknown.
OT's native Killer Expo gameplay and language settings across process restart
are verified; complete game and peripheral coverage remains unproven.
Native Games use a separate encoded VOX sound bank and retain the original
request, streaming, stop and cleanup paths. See [VOX playback](docs/devices/alcatel-ot715/ot715-vox-playback.md)
for supported resources, validation and remaining physical hardware limits.
OT also exposes its [native AT interpreter](docs/devices/alcatel-ot715/ot715-infrared-at.md)
over an optional localhost wired-serial bridge. Its Infrared menu initializes
the original UART/SIR path; optical IrDA communication remains unsupported.

## Run

Keep a packaged directory together and provide your own image:

```powershell
.\w5200emu-release.exe C:\firmware\phone.bif --sim
.\w5200emu-release.exe C:\firmware\ot715.dat --sim
```

The launcher recognizes the supported OT-715 vector layout; other images use
LG's loader. `--machine lg-w5200` or `--machine alcatel-ot715` selects explicitly.
Filenames and extensions do not select a phone. Model/profile selectors must agree.

Source setup requires 64-bit Python 3.11+:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe scripts/build_ot715_vox_codec.py --zig C:\tools\zig.exe
.\.venv\Scripts\python.exe run.py C:\firmware\phone.bif --sim
```

OT VOX playback requires its independent native decoder. Use an existing Zig
compiler with the command above, or `--cc` with an existing GCC/Clang style
compiler. Packaged builds include it; the builder downloads nothing.

## Controls

| Host control | Action |
| --- | --- |
| Arrows / Enter | Navigate / OK |
| F1 / F11 | LG left / right softkey (Back/Names) |
| F10 | Call contact: LG Call, OT 📞 |
| Backspace | LG clear; OT C |
| Escape | LG End/Power; OT C/back |
| PageUp / PageDown | LG Volume Up / Down |
| Numpad + / - | LG Volume Up / Down in Original layout; reversed in Phone layout |
| F9 | Insert/eject local SIM; OT restarts firmware and retains phone storage |
| F2 / F3 / F4 | Save current slot / cycle slots 1–5 / load current slot |

The default **Phone** numpad arrangement maps PC Numpad7 to phone digit 1.
Choose **Original** in Emulation to follow PC digit labels. Phone F2/F3 bindings
have moved to F10/F11 so save-state shortcuts are consistent across devices.
OT uses the native navigation key for volume adjustment where the current phone
screen supports it. Its full-width **Personal** button runs the configured shortcut.

The shared menu bar offers **File → Open firmware** and **Close**. Opening
another image saves the current phone's storage before launching its selected
device. **Phone → Change language** shows concise instructions stored separately
for each model; it does not change the phone setting.
**Help** opens Legacy Computing Wiki, the ROMphonix Club support Discord and
**About**, with version, supported phones and attribution.

Routine orange notices clear after seven seconds and reveal the normal status
again. Storage, restart and stopped-emulation errors remain visible.

**Emulation** offers scale, numpad arrangement, save states and a toggle for
**Screen and D-pad rotation**, with rotation buttons below the screen. These
buttons are visible by default on OT-715 and hidden by default on LG W5200. Rotating
the view also remaps keyboard arrows and the on-screen D-pad so directions stay
relative to the visible screen on every supported phone. Digits and other phone
keys retain their meanings; native pixels and captures are unchanged. **Reset** retains
phone data. **SIM** has insertion/ejection; **Phone** contains reset and
device-specific storage actions.
LG's **Delete NVRAM** action erases its selected storage.
**Emulation → Direct typing** enables host text in supported phone edit fields;
it is off by default. OT uses guarded original insertion, cursor commit and view
rendering; main keyboard digits type directly, while numpad, Backspace and Enter
retain phone-key actions. Unicode support follows the original glyph resources;
number fields retain native character restrictions. See [OT typing](docs/devices/alcatel-ot715/ot715-direct-typing.md).
Phone-specific options include secondary display. **Interface** offers
dedicated AT consoles, command-line input/output and TCP sockets for the device's implemented channels;
see [shared AT interfaces](docs/shared/at-interfaces.md).

On OT-715, **Enable Cyberpoint game** appears directly in **Emulation**, under the
**Hack** section. It adds a visible Cyberpoint choice to Games. Select it and
press OK to open the embedded game's own menu.
The hack is off by default. Changing it restarts the phone and retains phone
storage; uncheck it to restore the original Games route. At screen rotation 0°,
open Games and use Down to select Cyberpoint after Killer Expo and Run Run Run.
At rotation 270°, use Right to change games; use Down inside Cyberpoint's lists.
The option lasts for the current session; an OT JSON profile with
`"enable_cyberpoint": true` enables it at launch. See
[Cyberpoint evidence and controls](docs/devices/alcatel-ot715/ot715-cyberpoint.md).

OT with SIM: from Home, **Enter → Down ×4 → Enter → phone 6 → phone 4**
opens Language. From Chinese S, **Up ×2 → Enter → Backspace** selects English
and saves it. Click phone digits rather than following PC numpad labels.
For OT, strongly recommended: **Tools → Settings → Input mode → Latin**.
The supplied Killer Expo configuration uses
phone digits **6/4/2/8/5** for directions/fire; see [native game controls](docs/devices/alcatel-ot715/ot715-games-ui-progress.md).

Save states use `savestates/<machine-id>/<firmware-sha256>/slot1.ppst` through
`slot5.ppst`. Loading requires matching firmware and compatible runtime/settings.
These resumable states are separate from persistent NVRAM and diagnostic dumps.
See [save states](docs/shared/save-states.md) and [host preferences](docs/shared/device-contracts.md).
The OT sound factory layout and VOX clock/transport policies require new
OT save states after reset; existing persistent NOR/settings remain usable.

## Power-user settings

Read-only bundled [device contracts](devices/) identify each model's implementation,
parser/detector/state entrypoints, evidence and HLE boundaries. Editable JSON/TOML host files use `--host-config`;
repeat `--host-set key=value` for overrides. Start with [profiles/host.json](profiles/host.json).
Existing model configuration remains separate: LG accepts JSON/TOML `--config`
and repeated `--set section.field=value`; OT accepts a validated JSON `--config`.
OT's `timing_mode` host setting chooses Auto (elapsed time in a window,
deterministic headlessly), Realtime or Deterministic. `native_poll_cache=false`
disables its guarded DSP/IRQ read and repeated-store acceleration for diagnosis. These OT settings do
not establish a physical ARM frequency; host CPU capacity can still limit pace.
OT elapsed catch-up now preserves CPU work opportunities so frame work cannot
starve game keys or held C; see [input timing](docs/devices/alcatel-ot715/ot715-game-responsiveness.md).
Create new OT save states after reset for this timing policy; persistent phone
settings remain usable.
For repeatable stage timings and bounded CPU-work experiments, see
[OT startup measurement](docs/devices/alcatel-ot715/ot715-boot-measurement.md).
OT now uses `cpu_work_scale="1/2"`: 500/3,000 requested instructions per
low/high board phase. This compatibility allowance preserves the sixfold
selector relation and native input; it is not MHz. Larger allowances can make
live animation and note dispatch fall behind host audio. Smaller tested values
can starve game controls. See [ringtone pacing](docs/devices/alcatel-ot715/ot715-ringtone-pacing.md).
OT live IAL tones follow the original register's enable/stop lifetime; the
host does not end a still-enabled tone merely because its predicted clip ran out.
The emulator can still run below real time on slower hosts.
Create new OT save states for this allowance, or use an explicit
`--config` with `{"cpu_work_scale":1}` to load a matching older work-rate state.
Timer0 uses independent board time by default on OT (`timer0_board_clock=true`).
The [asynchronous audit](docs/devices/alcatel-ot715/ot715-early-start-audit.md)
records original starts, waits and remaining timing uncertainties. OT's
`nor_deadline_clock=true` is an optional diagnostic experiment; its provisional
latency does not yet preserve startup audio in elapsed runs, so it stays off.
OT sound diagnostics also default on: startup and bounded original SEQ/IAL previews
remain enabled. Unsupported formats take original error paths and are logged
to `sound-errors.jsonl` in the output folder. This temporarily suppresses those
sounds. See [ringtone coverage and evidence](docs/devices/alcatel-ot715/ot715-ringtone-previews.md).
`--no-sound-diagnostics` selects the strict sound implementation;
unproved callers and structural DSP errors can still stop. See
[sound collection](docs/devices/alcatel-ot715/ot715-sound-diagnostics.md).
`allow_any_input=true` enables the optional host typing preference globally;
it is disabled by default. LG uses its guarded native text producer; OT uses
guarded original text-widget APIs. Existing `allow_any_input` and `input.allow_any`
configuration names remain supported despite the clearer **Direct typing** caption.

```powershell
# Separate phone storage and host preferences
.\.venv\Scripts\python.exe run.py C:\firmware\ot715.dat --sim --nvram ot715.nv --host-set rotation_controls=true --host-set save_state_directory=states

# Repeatable LG input/AT run with isolated storage
.\.venv\Scripts\python.exe run.py C:\firmware\phone.bif --headless --deterministic --nvram artifacts/devices/lg-w5200/test/phone.nv --fresh-nvram --input-script examples/dial-1.json --at-script examples/at-basic.txt --max-quanta 400 --output artifacts/devices/lg-w5200/test
```

`--operator-name Test` overrides the built-in local card/provider identity.
Both phones accept `--mute` and `--volume 0.5`; headless runs capture decoded
sound as `audio.wav`. AT endpoints start Off unless explicitly requested:

```powershell
.\w5200emu-release.exe --machine lg-w5200 --at-list-channels
.\w5200emu-release.exe --machine alcatel-ot715 --at-list-channels
.\w5200emu-release.exe C:\firmware\phone.bif --at-console native
.\w5200emu-release.exe C:\firmware\ot715.dat --at-console wired
.\w5200emu-release.exe C:\firmware\ot715.dat --sim --at-stdio wired
.\w5200emu-release.exe C:\firmware\phone.bif --at-stdio native
.\w5200emu-release.exe C:\firmware\phone.bif --headless --max-quanta 0 --at-socket native=127.0.0.1:5200
.\w5200emu-release.exe C:\firmware\ot715.dat --headless --max-quanta 0 --at-socket wired=127.0.0.1:7150
```

Console, command line and TCP are exclusive owners of each channel. `--at-stdio`
uses the launching cmd/PowerShell/Python terminal: wait for boot, type `AT`, and
press Enter. Native replies go to stdout; emulator diagnostics go to stderr.
TCP defaults to loopback;
port 0 prints a free port. Reset/load closes endpoints; open them again afterward.
OT endpoint requests attach its boot-time virtual wired cable, which is
exclusive with the phone's Infrared function. In the GUI, **Interface → Wired
AT → Attach cable and reset…** enables that native boot path before selecting an
endpoint. When attached, the same top row becomes **Detach cable and reset…**;
both resets preserve phone storage and leave endpoints Off. The SIR/IrDA stack
has no host AT endpoint. Native replies are never replaced by host-generated success.
OT's `--no-factory-resource-fallback` selects strict bring-up, and
`--no-auto-power-on` disables its guarded virtual power-key action.

Normal resets retain phone storage. `--fresh-nvram` starts LG storage erased or
restores OT storage to the supplied image baseline; `--read-only-nvram` prevents
state-file changes. On OT it also rejects guest flash program/erase operations,
so fresh native filesystem initialization needs writable storage. Choose
separate state files for separate firmware images.

Windowed runs continue until closed unless given a budget or milestone.
`--max-quanta 0` removes the limit; headless defaults remain model-specific.
`--stop-at` accepts model milestones, and `--trace` selects diagnostic categories.
The output directory contains summaries, traces, memory/register diagnostics and
native LCD captures. Exit codes: **0** completion, **1** diagnostic, **2** budget
exhausted, **130** interrupted. Report issues with the command, firmware hash,
starting NVRAM, settings and relevant captures.

Default captures go to `artifacts/devices/<machine-id>/latest`. Choose a named
`--output` folder to retain a run. Shared tests and package audits belong under
`artifacts/shared/`; see [runtime artifacts](docs/shared/artifacts.md).

## Documentation and development

- [LG W5200](docs/devices/lg-w5200/README.md): controls, configuration, sound and runtime evidence.
- [Alcatel OT-715](docs/devices/alcatel-ot715/README.md): boot, timing, peripherals and compatibility; [current status](OT715_STATUS.md).
- [Shared emulator](docs/shared/README.md): architecture, contracts, UI, save states and packaging.

Future phone evidence belongs under `docs/devices/<machine-id>/`; a versioned
`devices/<machine-id>/definition.json` indexes the model's code and findings.
JSON alone does not implement new hardware.

```powershell
.\scripts\build.ps1 debug
.\scripts\build.ps1 release
$env:W5200_FIRMWARE='C:\firmware\phone.bif'
$env:OT715_FIRMWARE='C:\firmware\ot715.dat'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler
```

Builds preserve unrelated files in installed distributions. Use `-NoInstall`
for a complete staged package while another emulator is running.
`-SkipRuntimeSelfTest` omits executable self-tests when explicitly requested;
ordinary builds still run them. Firmware tests
skip when their external image environment variable is unset; skipped checks
are not passes.

[License](LICENSE) · [Dependency notices](THIRD_PARTY_NOTICES.md).

With 🩶 by Tim Abdiukov

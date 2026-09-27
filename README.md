# LG W5200 firmware emulator

Run the original phone firmware, from its ARM/Thumb bootstrap and RTOS to the
menus and pixels it draws. Accuracy is pursued through real firmware execution,
stateful devices and narrowly verified compatibility rules, with findings
recorded in the [runtime evidence](docs/runtime-discoveries.md).

## What it implements

- **Both original displays:** 128Ã—128 main LCD and 96Ã—64 secondary LCD, automatic
  integer scaling, and an LG kaleidoscope animation before the firmware takes over.
- **Phone controls:** clickable keypad, physical numpad layouts and optional
  direct typing in supported firmware text editors.
- **Persistent phone state:** NOR/NVRAM storage, reset with settings retained,
  and a separate erase-and-restart control.
- **SIM integration:** card insertion, file exchanges through the original
  driver and configurable operator identity; local registration and the
  firmware's battery gauge complete the idle screen.
- **Sound:** original SMAF/Yamaha ADPCM waves, composer note playback with
  approximate voices, audible host key tones, volume controls and WAV capture.
- **Original AT console:** firmware-parsed commands and replies, enabled by
  default, with scripted input and saved transcripts.
- **Inspection and automation:** native CPU acceleration, deterministic runs,
  input scripts, bootstrap assertions, traces, memory/register dumps and LCD captures.

Validation covers the reference W5200 firmware. Peripheral coverage and audio
synthesis remain incomplete; timing is not cycle accurate and registration
provides no live cellular service. See [validation](docs/validation.md),
[sound](docs/audio.md) and [device behavior](docs/configuration.md).

## Run

Keep the packaged directory together and supply your own firmware:

```powershell
.\dist\w5200emu-release\w5200emu-release.exe C:\firmware\phone.bif --sim
```

Firmware is loaded at runtime and is never bundled. Source setup requires
64-bit Python 3.11+:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe run.py C:\firmware\phone.bif --sim
```

**F1** is the left softkey; **F3 / Back** is the right softkey and opens Names
from idle. Arrows navigate, Enter confirms, Backspace clears, Escape is
End/Power, and **F9** toggles the card. The default numpad follows the phone's
layout: PC Numpad7 sends 1. Choose **Original** to follow PC digit labels.

**Emulation** controls scale, secondary-screen visibility, typing, numpad layout
and AT IO. Type AT commands in the terminal; `:help` lists console controls.
See [all controls](docs/controls.md) and [AT commands](docs/at-console.md).

## Advanced use

JSON/TOML profiles and repeated `--set section.field=value` overrides need no
rebuild. Start with the [default profile](profiles/lg-w5200.json) and
[configuration reference](docs/configuration.md).

```powershell
# Custom identity, storage and display
.\.venv\Scripts\python.exe run.py C:\firmware\phone.bif --sim --operator-name "NTS" --nvram phone.nv --set display.scale=3

# Isolated, repeatable input and AT run
.\.venv\Scripts\python.exe run.py C:\firmware\phone.bif --headless --deterministic --nvram artifacts\test.nv --fresh-nvram --input-script examples/dial-1.json --at-script examples/at-basic.txt --max-quanta 400 --output artifacts/test
```

Windowed runs use elapsed host time; headless runs default to deterministic
ticks. `--max-quanta 0` removes the run budget. `--stop-at first_frame` stops at
that milestone; `--trace hle,task,queue,mmio,key,lcd` selects diagnostic detail.
Use `--mute`, `--volume 0.5` or `--no-at-console` for host output preferences.

`--fresh-nvram` starts LG storage erased, or restores OT storage to the supplied
image baseline, and replaces the selected state file on save;
`--read-only-nvram` prevents changes. Normal resets retain phone data.
[Reset and storage details](docs/runtime-session.md).

The output directory contains `summary.json`, `trace.jsonl`, diagnostic
snapshots, PNG/raw frames and audio/AT captures. Snapshots are not resumable
save states. Exit codes: **0** completion, **1** diagnostic, **2** budget
exhausted, **130** interrupted. Report blockers with the command, configuration,
firmware hash, starting NVRAM state and relevant capture files.
Closing the window exits successfully with a brief message; full diagnostics
remain in the output directory.

## Build and verify

```powershell
.\scripts\build.ps1 debug
.\scripts\build.ps1 release
$env:W5200_FIRMWARE='C:\firmware\phone.bif'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler
```

LG firmware-dependent tests skip when `W5200_FIRMWARE` is unset; OT tests use
`OT715_FIRMWARE`. Debug and release
use the same Unicorn engine and retain diagnostics for unsupported services.
See [native acceleration](docs/native-hooks.md), [performance](docs/performance.md)
and the [runtime findings](docs/runtime-discoveries.md) for deeper investigation.
For new phone ports, see the [shared core and model boundaries](docs/architecture.md).

## Alcatel OT-715 bring-up

An independent ARMv4T OT-715 profile executes the original raw firmware from
its reset vector through RTOS startup, graphics and an interactive menu.
With default compatibility settings and `--sim`, OK opens the original
menu and the arrow keys navigate it; the SMS submenu has also been verified.
Games and saved user settings remain under investigation.
Both phones use a [shared host window](docs/shared-host-window.md) based on
W5200's interface, including its Emulation menu and gray-heart credit.
OT supplies its own clickable joystick, OK, C, Phone and numeric keys,
Reset/SIM controls and LCD scale options. See [OT window controls](docs/ot715-host-window.md).
The launcher recognizes this OT-715 raw layout from its ARM vectors and selects
its separate loader automatically. Other images keep the LG default; filenames
and extensions do not select a phone model. Explicit `--machine` or `--profile`
choices take precedence, and a profile file's `machine` field can select OT-715.
Conflicting model choices are rejected. LG retains its existing features.

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot715.dat --headless --output artifacts\ot715
```

Use `--stop-at MILESTONE_THUMB_BOOTSTRAP` for a bounded early boot check.
OT windowed sessions continue until the window is closed or a requested milestone
is reached. If unsupported firmware behavior stops execution, the last screen
stays visible with a diagnostic and Reset remains available. Headless runs default to 10,000
quanta; `--max-quanta N` sets an explicit budget, and zero removes the limit.
Use `--machine alcatel-ot715` to select the OT-715 loader explicitly, or
`--machine lg-w5200` to force LG's existing loading conventions.
The OT-715 profile enables narrowly guarded factory-resource HLE by default.
Use `--no-factory-resource-fallback` for strict bring-up without that HLE, or set
`"factory_resource_fallback": false` in the OT-715 JSON profile. An explicit
`--factory-resource-fallback` or `--no-factory-resource-fallback` overrides the
profile in either direction. The default also performs a guarded virtual
power-key startup; `--no-auto-power-on` disables that action independently.
Strict mode performs no automatic key action. These options apply only to
OT-715; LG is unchanged.

For the local NTS test card, add `--sim`. In the OT window, **F9** inserts or
ejects the card and restarts the original firmware, preserving phone storage.
The SIM toolbar button performs the same action. Once startup completes,
Enter/OK opens the menu; **Escape / Backspace / C** returns from a submenu.
The single **Phone / F2** contact is inferred from the handset's phone-symbol
key; call/end semantics remain under investigation.
Click and hold on-screen phone keys long enough for the firmware to scan them.
**Reset** retains storage and the current card; **Emulation → Scale** controls LCD zoom.
`--no-sim` selects the default absent card; `--operator-name` changes the local
provider name. This supplies card responses without cellular calls or network
service. See [OT SIM controls](docs/ot715-local-sim-controls.md) and the status
document for the latest integrated boot result.

The compatibility profile supplies narrowly guarded synthetic
board-resource data, a two-row virtual clock table and a bounded panel configuration
to continue beyond the erased directory. Original clock, panel, calendar,
filesystem, analog and output configuration now complete. The default OT-715 profile
also provides delayed virtual-battery measurements, an offline frame timebase
and a bounded DSP mailbox. The original clock and DSP startup checks pass.
See the status document for the current native execution boundary.
The fallback requires the exact supported firmware hash, leaves the image
unchanged and traps unsupported fields, clock
selections or panel indices. This is explicit HLE, not recovered factory data.
Native filesystem writes are confined to the evidenced data partition and saved
as separate NVRAM deltas. Code and resource regions remain protected.
OT tests use `OT715_FIRMWARE`; LG tests continue to use `W5200_FIRMWARE`.
See [OT715_STATUS.md](OT715_STATUS.md) for reached milestones, hardware coverage,
known deviations and the exact blocker, and [OT evidence](docs/ot715-bringup.md)
for corrected handoff assumptions and trace commands.

[Project license](LICENSE) Â· [Dependency notices](THIRD_PARTY_NOTICES.md).
Firmware and reference material remain external.

With ðŸ©¶ by Tim Abdiukov

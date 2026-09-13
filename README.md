# LG W5200 firmware emulator

An executable ARM/Thumb emulator with a Python host, native Unicorn CPU engine, stateful peripheral devices, native RTOS observation, exact-address resident HLE, and an SDL window displaying the firmware's own LCD buffers. The decompiler C is reference evidence only and is never compiled.

Current runtime evidence: the supplied BIF executes its bootstrap, passes scatterload/vector/stack assertions, creates all 50 application tasks through its copied RTOS, enters the GUI, and flushes the main 128x128 and secondary LCDs. Original timer and physical-key callbacks execute and deliver key messages to task 64. The normal writable-NVRAM path renders the original Insert SIM screen. A local test SIM reaches original readiness, supplies a configurable provider name, and enables the original Messages menu; native AT queries confirm READY and the configured IMSI. Physical Numpad7 then produces the documented task64 event and the firmware opens its number-entry UI; a matching run without input retains the Insert SIM screen. English language selection and saved-preference reboot are also validated; see [language settings](docs/language-settings.md). See [validation](docs/validation.md) and [runtime discoveries](docs/runtime-discoveries.md) for observed results and corrected handoff assumptions.

The host uses Python with the native Unicorn CPU engine. A small locally built C helper filters CPU observation callbacks; ARM7 compatibility checks and devices remain in Python. PyInstaller produces standalone Windows x86-64 debug and release executables, including this helper. Source runs can use the complete Python fallback. See [native observers](docs/native-hooks.md).

## Run

Windows development prerequisites: Python 3.11 or later, 64-bit. Validated with CPython 3.14.6. Install into a local environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe run.py C:\path\to\firmware.bif
```

Packaged Windows launch (keep the entire directory together):

```powershell
.\dist\w5200emu-debug\w5200emu-debug.exe C:\path\to\firmware.bif --max-quanta 0
```

Firmware is a runtime input and is excluded from source, builds and distributions. The loader validates the BIF start/end header and maps its payload, independent of filename. `--set boot.format=raw --set boot.image_base=0x01000000` explicitly selects raw images. Neither the runtime path nor this image's hash is hardcoded into emulator behavior.

## Build and verify

```powershell
.\scripts\build.ps1 debug
.\scripts\build.ps1 release
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler
$env:W5200_FIRMWARE='C:\path\to\firmware.bif'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler
```

The Windows build applies an application-local launcher compatibility step for Unicorn and verifies it with `--runtime-self-test`; it does not alter system security settings. The retained `launcher-compatibility.json` records the change.

The toolbar/NTS update passed **209 relevant checks** with the external firmware,
covering display geometry, host actions, SIM/operator overrides, native AT and
reset/NVRAM behavior. A separate original-firmware idle run displayed NTS on
both LCDs and returned NTS through `AT+COPS?`. Both Windows builds passed all
15 reported bootstrap/GUI/input milestones in 400-quanta runs with both key
callbacks complete. Earlier full-suite and compatibility evidence is retained
in [runtime discoveries](docs/runtime-discoveries.md).

Both builds retain explicit firmware assertions and strict unknown-service diagnostics. Release optimizes Python bytecode and removes docstrings; native CPU execution uses the same Unicorn library. The test firmware environment variable enables actual bootstrap, native callback, flash, original audio-worker and key/frame-causality regressions. Without it those runtime-input tests skip. The test runner disables its faulthandler plugin because this Windows Unicorn build emits a handled native exception during its initial register probe; normal source runs/tests complete successfully.

The Converter fix passed the full external-firmware suite: **821 checks, no skips**.
Converter digit entry now preserves the original numeric routine through a
verified Thumb-to-ARM compatibility rule. See [Converter validation](docs/converter.md)
for the reproduced crash, all-digit editing regression and arithmetic checks.

Names now uses the confirmed right softkey (upper-right **Back**, or
**F3**). Its update passed 148 relevant checks with external firmware and a
separate copied-NVRAM/SIM-insertion run. See [Names validation](docs/names.md).

Ring-tone menu cleanup now preserves the original List empty banner and native
audio-stop path. See [Ring-tone compatibility](docs/ringtone.md) for the exact
memory exception and its validation.

## Controls and time

The top toolbar shows **Delete NVRAM | Reset | Insert SIM (F9) | Emulation**.
The SIM button changes to **Eject SIM (F9)** when a card is inserted.
Open **Emulation** to show/hide the secondary LCD, choose Auto or fixed scale,
switch the numpad arrangement, enable optional typing, or toggle AT IO.
The footer reads **With 🩶 by Tim Abdiukov**.

**Auto** is the default scale. It chooses the floored whole-pixel zoom from the
available display area and recalculates when the window or visible displays
change. It retains that available area separately from the smaller fitted
window, so hiding the second display can increase the main LCD's zoom.

**Phone layout** is the default physical numpad arrangement: PC Numpad7 sends
phone digit 1. **Original** matches the PC's printed digits: Numpad7 sends 7.
This setting changes physical numpad mapping, not the on-screen phone keys.

**Reset** reboots the original firmware while retaining saved phone data and
current emulation settings. **Delete NVRAM** asks for confirmation, clears the
configured phone-data file, and restarts with fresh data. Reset does not replay
startup input/AT scripts. See [reset and NVRAM](docs/runtime-session.md).

Menu settings apply to the current run. Startup overrides include
`--set display.scale=auto`, `--set display.scale=3`,
`--set display.show_secondary=false`, `--set input.numpad_arrangement=original`,
and `--set input.allow_any=true`.

With **Allow any input** enabled, type into an original firmware text editor:
`W` is delivered as a character and appears in SMS composition. Case, keyboard
layout, punctuation and supported BMP Unicode characters are preserved. The
firmware's widget and fonts determine what can be entered or displayed;
unsupported characters do not acquire invented handset-key codes. Existing
handset navigation and physical numpad mappings continue to work. See
[controls](docs/controls.md) for the exact limits.

The handset controls use physical SDL scancodes, independent of typed characters and Num Lock. Physical numpad `7 8 9` maps to phone `1 2 3`; numpad `4 5 6` maps to `4 5 6`; numpad `1 2 3` maps to `7 8 9`. Numpad0 is phone0, decimal is #, multiply is *, arrows navigate, Enter confirms, Escape is End/Power, F1 is Soft1, F2 is Call, F3 is Soft2 (Back), and Backspace is Clear/C. The upper-right on-screen button is Back; it opens Names from the idle screen. Clear/C is separate beside the volume controls. Every known logical key also has a clickable button. See [controls](docs/controls.md).

Host transitions call the original firmware key routine, which allocates and sends a native `0x1A01` message. Timers call the original tick routine from a safe native task context. This is an explicit host callback mechanism, not a claim to reproduce historical interrupt wiring. Callback context includes banked CPU state and survives native task switches. The scheduler's idle context defers callbacks until an evidenced safe task is available.

Windowed runs drive the original timers from elapsed monotonic host time at `--tick-hz` (100 Hz by default), beginning when the original timer is ready. Headless runs default to deterministic timing: one virtual tick every configured number of CPU quanta. `--deterministic` and `--realtime` explicitly select either policy. A quantum may end early for a trap or callback. `--max-quanta 0` continues until the window is closed or a diagnostic occurs. Windowed runs continue until closed by default; headless runs retain a finite diagnostic budget.

For the verified interactive sequence, allow the original Insert SIM screen to appear, then press physical Numpad7 (phone digit1). The firmware opens its number-entry screen. `examples/dial-1.json` automates the same scancode mapping and original callback route for repeatable validation. Live SDL input tests simulate events; no physical keyboard press by a person is claimed in automated results.

The measured 400-quantum firmware/input workload improved from **86.02 to 5.92 seconds (14.5x)** while preserving the original frame sequence, key callbacks and audio bytes. A default window test reached Insert SIM in 2.54 seconds and presented a key-driven frame in 213 ms. Detailed RTOS inspection is opt-in with `--set diagnostics.rtos_detail=true`; normal runs still validate native task and queue activity. See [performance measurements and reproduction](docs/performance.md).

## AT console

The AT console is enabled by default and announces itself at startup. Type commands in the terminal and press Enter. Use the Emulation menu to switch terminal IO while running, `--no-at-console` to disable it at startup, or `--at-script examples/at-basic.txt` for repeatable commands while the phone runs:

```powershell
.\dist\w5200emu-debug\w5200emu-debug.exe C:\path\to\firmware.bif --at-console --max-quanta 0
.\.venv\Scripts\python.exe run.py C:\path\to\firmware.bif --headless --fresh-nvram --at-script examples/at-basic.txt --max-quanta 400 --output artifacts/at-basic
```

Input executes the firmware's original task-29 parser; replies are observed from its native serial transmit messages. Validated commands include `AT`, `ATI`, `AT+CSQ`, and `AT+COPS?`; an unknown command receives the original `ERROR`. `ATI` identifies this supplied image as `LG-G5200 GSM Mobile Station`, which is preserved. Host controls are explicitly prefixed with `:` (`:help`, `:status`, `:quit`). No network listener is opened. Each run saves an origin-labeled `at-transcript.jsonl`; signal/operator replies describe the emulated guest state. See [AT console transport and limits](docs/at-console.md).
## Startup, SIM and sound

Before the first main LCD flush, the host displays an animated LG kaleidoscope. The firmware's own pixels replace it immediately, including its initial blank frame.

```powershell
.\dist\w5200emu-debug\w5200emu-debug.exe C:\path\to\firmware.bif --sim --operator-name "NTS" --at-console
```

An initialized SIM now registers with a local simulated cell, leaves Searching, and displays the configured operator (default NTS). Outgoing service establishment receives native unavailable responses. The battery defaults to fully charged through the original ADC/averaging path. See [local network](docs/local-network.md) and [battery](docs/battery.md). Disable either policy with `--set network.local_registration=false` or `--set battery.full=false`.

F9 or the SIM toolbar button inserts/ejects the local test card. The original SIM driver reads its subscriber files, provider name and phonebook records. The provider is configurable through --operator-name or sim.operator_name. Card-file changes last for the process lifetime; the separate phone NVRAM persists normally. This does not provide a cellular network connection.

Keys produce audible host tones. Supported original SMAF/Yamaha ADPCM wave assets also play through the host audio device. Use --mute, --volume 0.5, or audio.keyclick_fallback=false through --set to control sound. Headless runs write audio.wav without opening a speaker. See [sound](docs/audio.md) for decoder limits and provenance.

## Debugging and profiles

```powershell
.\.venv\Scripts\python.exe run.py C:\path\to\firmware.bif --headless --fresh-nvram --stop-at first_frame --output artifacts/boot
.\.venv\Scripts\python.exe run.py C:\path\to\firmware.bif --headless --fresh-nvram --input-script examples/dial-1.json --trace hle,task,queue,mmio,poll,key,lcd --output artifacts/input
.\.venv\Scripts\python.exe run.py C:\path\to\firmware.bif --config profiles/lg-w5200.json --set timer.quanta_per_tick=10
```

`phone.nv` in the working directory stores the separate 1MiB NOR NVRAM device. `--nvram PATH` selects another file, `--fresh-nvram` starts erased, and `--read-only-nvram` rejects guest modifications. Firmware flash command stores are restored before the next instruction; image payload bytes remain immutable. Use a separate NVRAM file for reproducible experiments.

Each run writes `trace.jsonl`, `summary.json`, diagnostic RAM/register snapshots and changed LCD frames as PNG/raw data. Unknown genuine `0xFFFE0000..0xFFFFFFFF` services trap by default and record registers, stack and service context. Only exact evidenced services or explicit reviewed policy overrides are supported. Repeated traces are sampled after their first 100 records, while recent context remains in memory. Snapshot files are diagnostic dumps, not resumable save states. Exit codes: 0 requested milestone/window close, 1 diagnostic failure, 2 budget exhausted, 130 interrupted.

The default profile is [profiles/lg-w5200.json](profiles/lg-w5200.json). The [configuration guide](docs/configuration.md) documents types and merge rules. A JSON/TOML override changes fields without rebuilding; [examples/related-image.toml](examples/related-image.toml) shows entry, RAM, LCD geometry, timer, MMIO and physical-key overrides. Function-address fields use handoff/file-relative rebased addresses, adjusted by a recognized container header. Absolute guest data pointers are never shifted. An unrelated image needs its own evidenced bootstrap/assertion, native-observer and callback definitions; this template alone does not establish compatibility.

Report a blocker with its command, effective config, firmware SHA-256, summary, trace tail, snapshot CPU state and relevant RAM, plus NVRAM state/starting mode. Inspect a dump with `scripts/inspect_snapshot.py`. Keep copyrighted images/reference material outside the repository.

## Evidence and limits

Direct entry executes the image's own bootstrap; it does not reproduce the handset's unavailable pre-bootstrap ROM or electrical reset sequence. Memory begins poisoned, then original code copies/clears it. The eight-byte BIF header and native SRAM RTOS are runtime-confirmed corrections to the original handoff.

Hardware behavior has explicit confidence and scope. DSP/shared-memory initialization completion, RTC status transitions, indexed peripheral responses and device ready bits are limited emulation policies. RF, modem networking, camera, USB, DMA, full interrupt routing and exact bus timing are not implemented. Sound includes the original supported SMAF/Yamaha ADPCM startup wave and configurable host key tones; complex music sequencing and speech remain unsupported. Recognized unsupported confirmation-score starts receive an explicit failure through the verified native audio caller, which performs its original cleanup; see [language settings](docs/language-settings.md). A configurable deferred-service boundary runs the original audio worker at verified channel4 stop and supported format2 start/stop waits, preserves complete CPU state and requires the guest to clear its own request. The original simple text-input wrapper also deliberately stores through a null optional argument; a configurable, instruction-and-callsite-checked write sink accepts only that store. A separate verified ringtone-destructor exception permits its expired-context flag write, while preserving original cleanup and audio-stop messages. Other low-address accesses remain diagnostic. Its historical bus interpretation is tentative. The original Messages menu is additionally validated with a SIM; other menus and games remain unverified. Missing dependencies are investigated at their actual callsites; unsupported tasks are not automatically quarantined and unknown calls never receive blanket success.

The CPU wrapper corrects decoded ARM7 unaligned word LDR forms and diagnoses unsupported unaligned reads. A separately configured, instruction-verified halfword policy supports the original NOR packed-byte repair and odd-destination leading-byte sequence. Original CPU store widths are preserved before Unicorn splits unaligned device writes; odd NOR command addresses are preserved. Other unsupported ARM7 alignment cases remain subject to backend limitations. This is not yet a complete cycle-accurate ARM7TDMI implementation.

Original project code licensing is in LICENSE. Bundled dependencies have separate terms and notices in THIRD_PARTY_NOTICES.md and licenses/. No rights to the external firmware, handoff or reference C are asserted.

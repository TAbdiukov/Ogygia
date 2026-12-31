# Alcatel OT-208

## Status and scope

The original locked image runs its native bootstrap and draws the 128 × 128
ALCATEL startup logo. The launcher retains that frame and reports the supported
limit. Strict continuation reaches an essential MT6223 Security Engine output
that the emulator cannot supply. [Locked and unlocked boot comparison](locked-unlocked-boot-report.md)

The external unlocked ALNL1 package draws its native startup animation and
reaches no-SIM Home. The bundled compatibility profile uses verified external
provisioning data and scoped virtual board inputs. Original firmware executes
the tasks, queues, display updates and key callbacks.
[Native no-SIM standby](no-sim-standby.md) · [Compatibility policy](bring-up-policy.md)

- **No SIM.** Native matrix inputs open the editor for Star, `*1` and
  `*#06#`; End returns to Home. The identity screen shows a labelled virtual
  identifier. The Settings route selects English and the choice survives a
  fresh boot with the same external storage. The shared window also has a
  manually verified on-screen Star transition.
  [Native key and menu results](runtime-feature-milestones.md) · [Shared window](shared-host-window.md)
- **Local test SIM.** The NTS profile reaches native Idle/Searching,
  Directory, the native main menu and supported menu routes. Native keys
  enter `112` and open the outgoing SOS screen. The firmware reports a
  connection failure on the observed NTS route.
  [Local SIM profiles](virtual-sim-card.md) · [Native TEST SIM menu](native-menu-settings.md#local-test-sim-main-menu) · [SOS results](sos-test-matrix.md)
- **Audio and accessories.** The host approximates observed native key tones
  and MIDI playback. The virtual wired headset reaches native detection, and
  no-SIM SOS exercises the firmware's speakerphone controls and cancellation.
  Cellular service, connected call speech and physical DSP behavior remain
  outside the accepted routes.
  [Host audio](host-midi-audio.md) · [Headset](virtual-headset.md) · [SOS results](sos-test-matrix.md)
- **Storage and shutdown.** Complete save states restore supported native
  continuations. The NVRAM menu imports, exports and resets the unlocked
  phone's NOR changes and firmware-created virtual records. Supported
  no-SIM and TEST SIM shutdown routes execute
  native cleanup before a virtual power cut. The observed no-SIM shutdown
  storage cold-boots to Home.
  [Save states](save-states.md) · [Durable storage](persistent-storage.md) · [Shutdown](virtual-rtc-power-off.md)
- **Interfaces.** The wired endpoint exchanges AT commands with the unlocked
  firmware. Raw UART channels expose the supported native transport. UART1
  DMA transmit remains diagnostic.
  [Wired AT and raw UARTs](serial-interfaces.md)

WAP browsing is currently unsupported on the OT-208 in Ogygia.

## Run and configuration

Point the launcher at a supported external image. It identifies the locked
image, the unlocked scatter directory and the original ALNL1 archive by
SHA-256. `--machine alcatel-ot208` or `--profile alcatel-ot208` selects the
device explicitly. An explicit selector must agree with any recognized
firmware image. A configuration file may set `machine="alcatel-ot208"`.

```powershell
python run.py C:\firmware\ot208.bin --headless --stop-at first-frame --output C:\captures\ot208-logo
python run.py C:\firmware\OT208_ALNL1_Unlocked.7z
python run.py C:\firmware\OT208_ALNL1_Unlocked.7z --headless --stop-at no-sim-ready --max-quanta 0 --output C:\captures\ot208-home
```

The Windows executable accepts the same options. The shared phone window opens
by default. Use `--headless` for scripted runs or `--window` to select the
window explicitly. For the locked image, the launcher reports and ignores the
SIM, operator-name, durable-storage and no-SIM-ready options.

An automatically detected ALNL1 launch selects the bundled unlocked
compatibility profile with request-scoped audio cycles. The explicit base
`profiles/ot208-unlocked.toml` retains strict audio cycles unless overridden
with `--set audio_cycle_policy=virtual-request-cycles`. The interactive
profile `profiles/ot208-unlocked-interactive.toml` selects request-scoped
audio and its documented headset test input. Use
`profiles/ot208-unlocked-shutdown.toml` for the virtual shutdown route.
Complete save states retain their stored policy.
[Unlocked firmware intake](unlocked-variant.md) · [Save-state compatibility](save-states.md)

Use `--sim` to boot with the local NTS test card. In the unlocked window,
**SIM → Insert SIM / Eject SIM (F9)** reboots the phone with the chosen card
state. **SIM → Why start without a SIM?** explains the recommended no-card startup.
A `[sim]` section or `--operator-name` sets the card's identity. Pass `--config FILE.json` or
`FILE.toml`, followed by any `--set key=value` overrides. To see interfaces
without loading firmware, run `python run.py --machine alcatel-ot208 --at-list-channels`.
[Virtual SIM profiles](virtual-sim-card.md#selection-and-complete-states) · [Serial interfaces](serial-interfaces.md)

The emulator uses an ARM926 backend for the observed ARMv5+ instructions and
a virtual instruction clock for the configured GPT and TDMA rates. Unknown
services and essential MMIO remain diagnostic. HLE calls still require
validated arguments and device state. The compatibility profile scopes
virtual provisioning, storage, DSP, analog and SIM inputs to documented native
requests. [Clock domains](clock-domain-evidence.md) · [HLE access](hle-access.md) · [Virtual input limits](bring-up-policy.md#profile-input-limits)

## Controls and host features

The unlocked phone window shows startup queue progress out of 800. It uses
the same observed send sequence as the console's **OT-208 queue transfer**
messages. The 800-step reference tracks startup activity. The native screen
and status line indicate when the phone is ready for use.

**SIM → Why start without a SIM?** explains the native **Insert SIM → Enter**
route. **Phone → Change language…** shows the native English selection.
[No-SIM instructions](no-sim-instructions.md) · [Language instructions](language-instructions.md)

For ALNL1, Enter is OK, F5/F6 are the softkeys, F7 is Star, F8 is Hash,
and F10/F11 are Send/End. Arrow keys navigate, Escape sends End and
number-row scancodes enter digits. F2/F3/F4 save, cycle the save slot and
load. This is the configured host mapping. Matrix and shared on-screen
contacts have verified native routes, while general physical keyboard
acceptance remains open. [Host controls](shared-host-window.md) · [Native key map](unlocked-keypad-mapping.md)

The command line reports display transitions such as
`[OT208] Display: No-SIM Home -> No-SIM menu` in both windowed and headless
runs. It reads the native screen ID when a frame changes. Unidentified
screens appear by ID, and successive redraws of the same screen produce
no additional notice.

The unlocked firmware offers **Emulation → Optimizations** and defaults to
**Optimized defaults on first startup only**. The optimized presets select
English and switch **Auto keylock** off. All unbounded window sessions use
tuned polling and shorten the batch while a phone key is held.
[Startup optimizations](startup-optimizations.md) · [Window polling](performance.md#window-execution-batching)

Set host preferences with `--host-config`, `--host-set` or `--scale auto`.
**Phone → Reboot phone** starts a fresh native boot and retains unlocked phone
storage. Data is saved to `%LOCALAPPDATA%\ogygia\ot208\ot208.nv` by default.
Use **NVRAM → Import…**, **Export…** or **Reset NVRAM** to restore,
back up or clear that storage. The Interfacing menu opens Wired AT. Direct
typing remains unavailable. The window retains the last frame when a
run stops. Use `--exit-on-stop` for automated launches.
[Durable storage](persistent-storage.md) · [Serial interfaces](serial-interfaces.md)

Output defaults to `%LOCALAPPDATA%\ogygia\ot208\latest`. PNG and RGB565
captures go under `frames`. Native frame 1 creates `first-frame.*`, and a
restored session continues its native numbering. `--capture-limit` bounds
numbered PNGs and defaults to 64. The headless budget defaults to 1,000
quanta, while a windowed launch runs without a default budget.
`--max-quanta 0` removes the limit.

## Validation and limitations

Build the standalone Windows debug and release packages with a supplied
external image. Packages, manifests and smoke-test captures stay outside Git.
[Packaging](packaging.md)

```powershell
.\scripts\build_ot208.ps1 -Mode both -Firmware C:\firmware\ot208.bin -FirmwareStopAt first-frame
```

Configure both external firmware fixtures for paired native checks. Some
scenarios additionally require a genuine external checkpoint, capture or save
state. Missing optional inputs produce skips. A configured missing firmware
path or mismatched image fails the corresponding check.

```powershell
$env:OT208_FIRMWARE='C:\firmware\ot208.bin'
$env:OT208_UNLOCKED_FIRMWARE='C:\firmware\OT208_ALNL1_Unlocked'
$env:OT208_UNLOCKED_ARCHIVE='C:\firmware\OT208_ALNL1_Unlocked.7z'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -o 'python_files=test_ot208*.py' tests
```

Exit 0 means the requested stop completed, exit 1 means a diagnostic and exit
2 means the execution budget ran out. `diagnostic.json` and `trace.jsonl`
record the stop. `reset-window.bin`, `low-ram.bin` and `sram.bin` retain the
applicable memory windows. The full queue record is in `trace.jsonl`. The
console reports the send sequence and payload SHA-256.
When assertion tracing is enabled, `trace.jsonl` records successful native
key callback checks. The console reports failed checks.

The regression record distinguishes native execution from explicitly virtual
inputs and accounts for skipped checks separately.
[Boot and regression results](locked-unlocked-boot-report.md#regression-evidence)

## Evidence index

- [Static firmware identification and byte comparison](firmware-identification.md)
- [Runtime feature milestones and open limits](runtime-feature-milestones.md)
- [Firmware intake and engine boundaries](backlog.md), [locked and unlocked boot comparison](locked-unlocked-boot-report.md), and [unlocked compatibility profile](unlocked-progress.md)
- [Native no-SIM standby](no-sim-standby.md), [TEST SIM standby](sim-native-standby.md), and [native menus and Settings](native-menu-settings.md)
- [Native input routing](keypad-route-and-native-buffer-evidence.md), [native Star editor](native-star-ui-transition.md), [native End back to Home](native-end-home-return.md), and [physical keyboard acceptance procedure](physical-star-acceptance.md)
- [SIM transport and profiles](virtual-sim-card.md), [SOS outcomes](sos-test-matrix.md), and [headset transport](virtual-headset.md)
- [Request-scoped audio](request-audio-cycles.md), [fresh native audio requests](fresh-audio-request-cycles.md), [host MIDI audio](host-midi-audio.md), and [DSP request evidence](dsp-runtime-request-evidence.md)
- [Native protected storage](nvram-evidence.md), [NOR evidence](flash-evidence.md), [durable storage](persistent-storage.md), and [save states](save-states.md)
- [Native shutdown and virtual power cut](virtual-rtc-power-off.md), [post-shutdown cold Home](post-shutdown-cold-home.md), and [received-data job ownership](receive-job-epochs.md)
- [Wired AT and raw UARTs](serial-interfaces.md), [performance](performance.md), and [packaging](packaging.md)
- [Bring-up policy and virtual input limits](bring-up-policy.md), [evidence ledger](evidence-ledger.csv), [memory map](memory-map.csv), and [runtime observations](runtime-discoveries.md)

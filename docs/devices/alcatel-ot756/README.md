# Alcatel OT-756

Run the supported original OT-756 firmware through its native reset, RTOS,
Home, menus and selected applications. This model is primarily for development
and investigation: recorded routes can take multiple seconds per frame.
Start here for operation; use [compatibility status](OT756_STATUS.md) for
acceptance boundaries and the [evidence index](#evidence-index) for details.

## Status and scope

| Feature | Evidenced behavior | Main limits |
| --- | --- | --- |
| Startup and menus | Original reset to Home, No-SIM output, local test SIM, physical menu navigation | Virtual board/HLE policies; incomplete application and timing coverage |
| Display and input | Native LCD writes, 24 handset contacts, optional number/SMS/browser-URL typing | Physical panel/matrix wiring inferred; separate HTML-field input has controlled coverage only |
| Settings and storage | Native language selection and NOR-only cold restart to English Home | Other settings need their own persistence evidence |
| File import | Interfacing menu sends images, sounds and Java JARs through native APIs, with transfer progress and firmware rejection handling; nonblank JPEG displayed after NOR-only reboot | Bounded names/types; baseline JPEG decoding; [recorded native import/view and reboot scope](file-transfer.md); [JBlend protocol and evidence](jar-transfer-evidence.md) |
| Java apps | Original installer registers Actraiser; independent NOR-only reboot retains it in JBlend's All view and reaches its title/New Game menu | At the recorded settings, level loading exhausts the original Java heap and returns to the catalogue; gameplay unavailable; [native OOM evidence](jar-transfer-evidence.md#confirmed-baseline-out-of-memory-exit) |
| Games | Gulo's Tale first-level exit through native game logic with position/countdown shortcuts | Unassisted play, later levels and clean game exit unverified |
| Photo and Video | Blank capture, native JPEG rendering or H.263 encoding, temporary-capture discard, exit and physical reopen | Saved-route evidence; album durability and general playback unverified; no host camera |
| Sound | Best-effort MIDI/WAVE, original uploads/completions, direct auditions and track replacement | Approximate voices; phone sound-menu/Java-player starts unverified; no live MP3/AMR decoder or confirmed MP4 playback |
| Serial and Infrared | Native wired AT basic/recovery sequence, raw UART ports, native Infrared controls | Broader AT commands and optical transfer unverified or unsupported |
| Calls | Native no-SIM SOS screen and Hands-Free switch | No cellular service or speech audio |
| Lifecycle | Save/load, reset retaining completed NOR, recorded physical-key shutdown with retained host window | Exhaustive lifecycle and uninterrupted cold-to-off acceptance unverified; active GIF snapshots refuse safely |

Acceptance belongs to the image, source revision, settings and scenario recorded
in each evidence page. Historical reset-to-Home acceptance and corrected-clock
lifecycle stages have different scopes. A saved camera continuation or a package
smoke check does not establish a fresh full boot. No clean full-suite result covers
all implemented changes; see [validation status](OT756_STATUS.md#validation-records).

## Run and configuration

Follow the [project setup instructions](../../../README.md#run-and-configuration)
for 64-bit CPython 3.11+ or use a complete packaged distribution. Supply the
external firmware; filenames and extensions do not select a device. The supported
raw image is 16,777,216 bytes with SHA-256:

```text
fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880
```

From the repository root:

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --sim --output artifacts/devices/alcatel-ot756/my-phone
```

Exact-image detection selects OT-756 and its model-owned HLE defaults without a
JSON file. `--machine alcatel-ot756` selects it explicitly. Omit `--sim` for
no-SIM startup. **SIM** or F9 changes the local test card through a restart;
card insertion does not provide cellular registration.

Windowed runs have no work limit by default. Headless runs default to 10,000
opportunities, which can end before Home. Use a named output directory to keep
captures, and choose a longer budget when investigating startup:

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --sim --headless --fresh-nvram --max-quanta 160000 --lcd-capture --output artifacts/devices/alcatel-ot756/cold-capture
```

This captures a bounded run; it does not automatically classify Home acceptance.
`--max-quanta 0` removes the limit. Console progress reports work and native stage
notices, without inspecting the display. Exit 0 means the requested stop or
completion, 1 a diagnostic, 2 budget exhaustion, and 130 interruption.
When an uncaught Java exception stops JBlend, the terminal reports the
exception and available VM context. See [JBlend console reporting](runtime-errors-and-power.md#jblend-exception-exits-in-the-console).

The runtime defaults use `counter32768`, `instruction-budget`, `quantum=2000`
and four raw ticks per device epoch. These are virtual units, without a known
physical oscillator frequency. Optional JSON `--config` fields override runtime
defaults; explicit `--quantum` wins. `--legacy-clock` selects `legacy1024`,
`legacy-yields`, `quantum=1000` and 32 ticks, with an explicit `--quantum` still
taking precedence. Diagnostic constructors and the milestone validator use
separate minimal defaults. See [launch defaults](launch-defaults.md) before
reproducing old runs. Archives require their captured profile and clock; loading
does not retime them.

## Controls and host features

| Host key | Handset action |
| --- | --- |
| Arrows / Enter | Navigate / Select |
| Backspace / Escape | C / Back |
| F5 / F6 | Left / right softkey |
| F10 / F11 | Accept / Deny-End |
| F7 / F8 | Personal-Camera / alternate Call-End contact |
| F9 | Insert/eject local test SIM and restart |
| F2 / F3 / F4 | Save / next slot / load |

The **Phone** numpad arrangement maps PC Numpad7 to phone digit 1; **Original**
follows PC digit labels. Physical contacts pass through the native scanner and
UI callbacks. Hold F11 for the [recorded normal shutdown route](runtime-errors-and-power.md).
A short End contact follows a separate Home route.

- **Phone → Reset** retains completed NOR data. **Change language** shows the
  [native language route](language-instructions.md); it does not change settings.
- **Emulation → Direct typing** enables original editor APIs for supported
  number, SMS and browser URL fields. Sending messages is outside that scope.
- The **Optimizations** slider in **Emulation** selects original defaults each startup,
  no action, optimized defaults on new or reset NVRAM (the default), or
  optimized defaults each startup. Choose **Apply** to save the selection.
  The two every-startup modes ask **Yes** or **No** before rebooting the phone.
  Optimized startup selects English, Latin, the factory Urban Bridge background,
  Electric Blue and screen saver Off. See [startup optimizations](startup-optimizations.md).
- **Interfacing → Wired AT / UART 0 / UART 1** selects console, command-line or
  TCP endpoints. Endpoints start Off. Wired AT and raw UART 0 share one
  peripheral and have exclusive ownership; UART 1 needs native initialization.
- Launch with `--dcc-log` to forward native firmware debug packets to stderr.
  It works in both headless and windowed mode.
  [DCC logging and examples](debug-channel.md#command-line-logging)
- **NVRAM** imports/exports portable phone storage or resets it to the image
  baseline. See [shared window controls](../../shared/shared-host-window.md).
- **Interfacing → Send file to phone…** imports supported image/sound files and
  Java JARs using the original firmware's media and filesystem APIs. The panel
  distinguishes accepted bytes, native storage cleanup, readback, installation
  and firmware rejection. Wait for the saved or installed result; accepted
  bytes alone do not establish durable storage. Open **Media Album → Images →
  Pictures** for images. For installed JARs, open **JBlend → All**; the Games
  and Applications tabs may exclude the imported app. See
  [file transfer and JPEG limits](file-transfer.md) and
  [Java installation and title-specific limits](jar-transfer-evidence.md).

[Photo](camera.md) and [Video](video-camera.md) document their capture controls
and native loss-confirmation/discard routes. Wait for the actual question before
confirming discard. Their blank sensor input is an explicit virtual policy.

Storage defaults to `ot756.nv` under the output directory; `--nvram` selects an
independent path. Changing output changes the default storage location.
`--fresh-nvram` restores the supplied image baseline. `--read-only-nvram` loads
saved deltas but rejects guest program/erase, so fresh filesystem initialization
can fail. The native user volume has 54 × 128-KiB sectors; two bounded
[factory policy slots](factory-policy-slots.md) have separate write ownership.
Code and calibration outside owned ranges remain protected.

Save states retain CPU banks, mutable memory, devices, contacts, LCD, clocks,
IRQs, sound and power state. They are separate from persistent NOR. Loading
requires matching image/model and compatible settings/policies. Successful
reset/load closes host serial endpoints; failed validation preserves the active
session. The window remains available after guest power-off or a trap, with
Reset/load controls and persistent error notices. See [save states](../../shared/save-states.md).

### Local file access

- Openwave's native `file:` loader reads named factory Java archives, media,
  and built-in help pages. The report lists [short factory URLs for keypad
  entry](openwave-file-access.md#short-factory-urls) and records which paths
  returned the original file bytes.
- The [WMLScript file-access report](openwave-wmlscript-file-access.md)
  covers scripted local reads, MIME checks and a firmware-generated hex preview.
- In JBlend, the tested MIDlet received `ClassNotFoundException` for
  `javax.microedition.io.file.FileConnection` and
  `ConnectionNotFoundException` for `Connector.open("file:///")`. See the
  [JSR-75 FileConnection audit](jsr75-fileconnection-audit.md).

## Validation and limitations

Firmware tests use external `OT756_FIRMWARE`; unset input causes skips, while a
configured missing or wrong image fails. Other devices use `W5200_FIRMWARE` and
`OT715_FIRMWARE`. The [project validation instructions](../../../README.md#validation-and-limitations)
cover builds and the repository suite. Focused passes, skips, interrupted runs,
and historical full-run failures retain separate results.

The milestone tool uses **diagnostic profiles**, rather than ordinary launch
defaults. This small reset gate checks relocation only:

```powershell
.\.venv\Scripts\python.exe scripts/validate_ot756_milestones.py $env:OT756_FIRMWARE --scenario reset --max-quanta 10000 --output artifacts/devices/alcatel-ot756/reset-check
```

`startup-admission`, `lcd-startup` and `cold-off` check narrower boundaries with
their documented [startup inputs](startup-inputs.md). `native-m3` has an
[explicit profile and collector](native-m3.md). `all-supported` runs only the
reset scenario and reports the others as NOT_RUN. `cold-home` has no positive
Home classifier and cannot report PASS, regardless of visible output; use
[Home acceptance evidence](home-acceptance.md) to assess that route.
`menus`, `game`, `persistence` and `lifecycle` remain NOT_RUN tool stubs, even
where separate native evidence exists.

The optimized save-slot-2 replay printed
`[OT756] Native Home initialization stage reached` at quantum **54,506**.
The replay resumed at 50,583. [Home notice evidence](console-progress.md#optimized-home-from-save-slot-2)

`scripts/inspect_ot756.py` inspects vectors/key tables;
`scripts/inspect_ot756_resources.py` inspects bounded resource metadata.
The experimental [UART acquisition client](uart-dump.md) reads explicit ranges
through native binary diagnostics with checksums and repeated reads; complete
menu-to-UART activation and full-image acquisition remain unverified.
[Sound inspection](sound-resource-boundaries.md), [menu measurement](menu-measurement.md)
and [custom MIDI rendering](host-midi.md) have separate procedures. The
[offline ringtone anthology](ringtone-anthology.md) uses ffmpeg for compressed
tracks and does not add emulator codecs.

For a reproducible issue, record firmware hash, source/package revision, full
command/configuration, initial NOR or archive identity, requested/completed work,
result and captures. Keep firmware, reference C, NVRAM, states and generated
output outside commits. Runtime does not compile the supplied reference C.

## Evidence index

| Topic | Reference |
| --- | --- |
| Supported routes and open limits | [Compatibility status](OT756_STATUS.md) |
| Launch, clocks and lifecycle | [Defaults](launch-defaults.md), [virtual time](virtual-time.md), [clock/lifecycle record](clock-lifecycle-2026-10-27.md), [power and errors](runtime-errors-and-power.md) |
| Home, menus and games | [Home acceptance](home-acceptance.md), [menu routing](menu-leaf-type.md), [Gulo's Tale](games-evidence.md) |
| Input and host window | [Keypad window](host-window.md), [native keypad](native-keypad.md), [direct typing](direct-typing.md) |
| Settings and storage | [Language instructions](language-instructions.md), [persistence evidence](settings-evidence.md), [NOR](storage-evidence.md), [factory slots](factory-policy-slots.md) |
| File import and nonblank JPEG | [Menu transfer, native storage and viewer evidence](file-transfer.md) |
| Java installation and runtime | [JBlend protocol, persistent All-view registration and Actraiser limits](jar-transfer-evidence.md), [launch size and allocator limits](memory.md#jblend-launch-size-and-allocator-limits), [RMS storage and suite isolation evidence](java-rms-boundary.md), [OBEX export investigation and preservation sources](java-obex-export.md) |
| Openwave local browsing | [Native Java, media and XHTML file reads](openwave-file-access.md) |
| Openwave WMLScript | [Scripted local reads and hex preview](openwave-wmlscript-file-access.md) |
| Openwave JAR saving | [Stock Save Items and guest filesystem tests](openwave-jar-guest-save.md) |
| Openwave memorial page | [Mike Tyler URL checks](openwave-mike-tyler.md) |
| Filesystem and Java storage audits | [Native path handling](native-filesystem-path-audit.md), [JSR-75 FileConnection probe and artifacts](jsr75-fileconnection-audit.md) |
| Photo and Video | [Photo](camera.md), [Video](video-camera.md), [encoder](video-encoder-frame.md), [shared image layout](shared-image-widget-layout.md) |
| Sound | [Playback/format scope](sound.md), [sound evidence](sound-evidence.md), [logical-file recovery](sound-resource-boundaries.md), [host MIDI](host-midi.md) |
| SIM, calls and Infrared | [Local card](sim-card.md), [SOS/Hands-Free](calls.md), [Infrared](infrared.md) |
| Serial, battery and identity | [UART/AT](uart.md), [battery](battery.md), [equipment identity](equipment-identity.md) |
| Debug logging | [Command-line logging](debug-channel.md#command-line-logging), [MAYO marker and log routing](mayo-debug-marker.md) |
| Reset, memory and resources | [Buffer, pool and heap sizes](memory.md), [reset mapping](reset-evidence.md), [resources](resources.md), [ROM imports](rom-library.md), [protected NOR execution](flash-execute.md), [runtime overlay](runtime-overlay.md) |
| IRQs, timers and tasks | [IRQ evidence](irq-evidence.md), [timer evidence](timer-evidence.md), [Source0](source0-timer.md), [frame clock](frame-clock.md), [native contexts](native-contexts.md) |
| Performance | [Measurements and state equivalence](performance.md), [fresh identity-scan measurements](nor-class-identity-performance.md), [PyPy comparison](pypy-and-performance.md) |
| Validation and packaging history | [Validation records](OT756_STATUS.md#validation-records), [bring-up archive](status-history.md) |
| Shared contracts | [Device definitions](../../shared/device-contracts.md), [CPU backend](../../shared/cpu-backend.md), [state format](../../shared/save-states.md), [artifact layout](../../shared/artifacts.md) |

Evidence distinguishes native observations, controlled fixtures, inferred
hardware and virtual policy. Dates, run IDs, hashes and counts identify fixed
records. They do not make old blockers or results apply to another revision.

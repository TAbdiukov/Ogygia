# Alcatel OT-756

## Status and scope

The supported OT-756 firmware runs its original reset, RTOS, Home and selected
applications. The emulator provides documented virtual board inputs and
services. Some native screens take multiple host seconds to advance.
[Compatibility status](OT756_STATUS.md) · [Performance evidence](performance.md)

Native instruction observation, LCD data transport and fresh native timer
validation reduce saved-menu host cost while retaining the original work and
timing. [Menu navigation measurements](performance.md#boot-checkpoint-and-redraw-follow-up-1-january-2027)

- **Home and input.** Native Home, menus with physical contacts and selected
  returns have firmware-backed results. Optional direct typing uses the
  original number, SMS and Openwave address editors.
  [Home](home-acceptance.md) · [Menus](menu-leaf-type.md) · [Direct typing](direct-typing.md)
- **Settings and media.** English selection, an imported nonblank JPEG and
  Actraiser's catalogue registration each survive their verified NOR-only
  restart. Playable Java titles need their own evidence.
  [Language persistence](settings-evidence.md) · [File transfer](file-transfer.md) · [JBlend](jar-transfer-evidence.md)
- **Camera and sound.** The virtual blank sensor supports the recorded native
  Photo and Video capture, review, discard and reopen paths. MIDI and WAVE
  playback are best effort. Live MP3/AMR decoding and MP4 playback are outside
  the verified emulator routes.
  [Photo](camera.md) · [Video](video-camera.md) · [Sound](sound.md)
- **Communication and lifecycle.** The local test SIM supports its native
  initialization routes. Wired AT, raw UART, Infrared controls, SOS and
  Hands-Free have separate evidence. Cellular service, connected speech and
  optical IrDA peers remain unsupported. Complete save states, reset and a native held-End
  shutdown have recorded support.
  [SIM](sim-card.md) · [UART](uart.md) · [Infrared](infrared.md) · [Calls](calls.md) · [Power](runtime-errors-and-power.md)

## Run and configuration

Use 64-bit CPython 3.15 with the repository dependencies, or a complete
packaged distribution. Supply the external original 16,777,216-byte image
with SHA-256 `fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Content detection selects the model automatically. The explicit selector is
`--machine alcatel-ot756`. [Project setup](../../../README.md#quick-start)

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --sim --output C:\captures\ot756
```

The local test SIM is inserted by default. Use `--no-sim` to boot without
a card. **SIM** or F9 changes the local card and
restarts the phone. Use a separate `--nvram` path if you change the output
directory and need to retain the same storage.

A windowed launch has no default work limit. Headless launches default to
10,000 opportunities, which can end before Home. Use `--max-quanta 0` for an
unlimited budget or choose a finite budget for a capture.

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --sim --headless --fresh-nvram --max-quanta 160000 --lcd-capture --output C:\captures\ot756-cold
```

That command captures a bounded run. Home acceptance requires observing the
native initializer's return and stable LCD output. Exit 0 means the requested
stop completed, 1 a diagnostic, 2 budget exhaustion and 130 interruption.
[Home acceptance](home-acceptance.md) · [Boot progress and gauges](console-progress.md)

Ordinary launch uses `counter32768`, `instruction-budget`, a 2,000-instruction
quantum and four raw ticks per device epoch. Partial JSON `--config` files
override runtime settings. `--legacy-clock` selects `legacy1024`,
`legacy-yields`, 1,000 instructions and 32 ticks. Explicit `--quantum` takes
precedence over either configuration. Each save state retains its captured
clock and compatible settings. [Launch defaults](launch-defaults.md) · [Virtual time](virtual-time.md)

## Controls and host features

The phone window and console show boot quanta, native startup milestones
and storage progress from the Home milestone until the queue reaches zero.
The row below the window status shows queue length, reclaim phase,
foreground view and epoch. Identified views have readable aliases: **Home
(static)**, **Home (animated)**, **Main menu (12 items)** and **Contacts**.
[Boot progress and gauges](console-progress.md) · [View names](view-names.md)

| Host key | Handset action |
| --- | --- |
| Arrows / Enter | Navigate / Select |
| Backspace / Escape | C / Back |
| F5 / F6 | Left / right softkey |
| F10 / F11 | Accept / Deny-End |
| F7 / F8 | Personal-Camera / alternate Call-End contact |
| F9 | Insert or eject the local test SIM and reboot |
| F2 / F3 / F4 | Save / next slot / load |

Held keys start blue. A green highlight with a check mark means the native
key router received the press, so you can release without waiting for the next
LCD frame. Releasing clears the highlight. [Registered-key feedback](key-feedback.md)

The **Phone** numpad arrangement maps PC Numpad7 to digit 1. **Original**
follows PC digit labels. Physical keys follow the native scanner and UI
callbacks. Hold F11 for normal shutdown. A short End contact follows a
separate Home route. [Native keypad](native-keypad.md) · [Shutdown evidence](runtime-errors-and-power.md)

- **Phone → Reboot phone** retains completed NOR data. **Change language** opens
  instructions for making the selection in the original settings menu.
  [Language instructions](language-instructions.md)
- **Emulation → Direct typing** enables supported native number, SMS and
  Openwave URL fields. Clear the URL field's prefix and let the native editor
  finish inserting the address before confirming with Select. The original-settings replays verify
  entry and native Select confirmation for `device:mt` and `device:status`.
  Their bounded UI runs did not verify page rendering. Separate browser
  dispatcher probes identify the Mike Tyler memorial and status documents.
  [URL typing evidence](direct-typing.md#waking-the-url-editor-after-clearing-the-prefix) · [Device pages](openwave-mike-tyler.md)
- **Emulation → Optimizations** has four positions. **Original firmware
  defaults every startup** restores the recorded native values for the covered
  settings. **No action** leaves those preferences to the guest.
  **Optimized defaults on first startup only**, the default, applies when NOR
  has no committed deltas. **Optimized defaults every startup** reapplies the
  native English, Latin, Urban Bridge, Electric Blue and screen saver Off
  settings. Choose **Apply** to save. The every-startup modes confirm before
  restarting. Startup settings require writable storage and run independently
  of the virtual clock profile. [Startup settings](startup-optimizations.md)
- **Emulation → Hacks → Fast NOR** starts checked. It completes an eligible
  NOR program or erase at the original writer's ready-bit poll using the
  usual durable commit path. Idle NOR reads already return immediately.
  Uncheck it during play to restore stock timing, or launch with `--no-fast-nor`.
  Use stock timing to load a save state captured with Fast NOR off, including
  states from before the option was introduced.
  [Fast NOR benchmarks](performance.md#home-to-main-menu-latency-and-fast-nor)
- **Emulation → Hacks → Larger Java heap** starts unchecked. Enable it to
  give JBlend a 4 MiB launch buffer. The setting changes live until the first
  JBlend launch and reboots the phone on later changes. It is also available
  in Dashboard launch settings and as `--large-java-heap`.
  [Memory map and validation](memory.md#optional-larger-java-heap)
- **Emulation → Hacks → Extra Openwave heap** adds an extra 1 MiB for
  Openwave. It changes live until the native browser allocator starts
  initializing and reboots the phone on later changes. It starts unchecked
  and can also be enabled in Dashboard launch settings or with
  `--extra-openwave-heap`. The native allocator takes ownership when it
  registers its auxiliary region. Finish any active file transfer before
  changing either heap in the phone window. Use the matching heap settings
  to load a save state. Older saves require a reboot before a heap change
  because they lack first-use records.
  [Openwave storage and upload evidence](openwave-stock-heap.md)
- **Interfacing → Wired AT / UART 0 / UART 1** opens console, command-line
  or TCP endpoints. Endpoints start Off. Wired AT and raw UART 0 share an
  exclusive peripheral, and UART 1 requires its native initialization.
  [Serial interfaces](uart.md)
- **Interfacing → Send file to phone…** sends supported images, sounds,
  JARs and documents using native filesystem calls. Choose **HTML documents
  (beta)** for XHTML and WML formats. Open the phone’s 12-entry main menu and
  press any D-pad direction before sending. The transfer panel waits for
  queue zero. Wait for the saved or installed notice after the closing
  storage drain and exact byte readback.
  Open images under **Media Album → Images → Pictures** and installed titles
  under **JBlend → All**. The other JBlend views filter by native category.
  [File transfer](file-transfer.md) · [JAR installation](jar-transfer-evidence.md)
- `--dcc-log` forwards native debug packets to stderr during both headless
  and windowed runs. [DCC logging](debug-channel.md#command-line-logging)

Use **NVRAM** to import, export or reset portable phone storage. The default
storage file is `ot756.nv` beneath the output directory. `--fresh-nvram` starts
at the firmware baseline. `--read-only-nvram` loads saved deltas and rejects
guest writes, including writes needed to initialize fresh storage. The user
volume and two factory policy slots have separate bounded write ownership.
[Storage](storage-evidence.md) · [Factory slots](factory-policy-slots.md)

Complete save states retain CPU, memory, devices, contacts, LCD, clocks, sound
and power. Persistent NOR retains completed data across launches. A successful
reboot or state load closes active serial endpoints, and a failed load keeps the
active phone. The window retains the native display after power-off or a
diagnostic stop, with reboot and load available. [Save states](../../shared/save-states.md) · [Host window](host-window.md)

See the [OT-756 file, logging and UART quick reference](quick-reference.md)
for short procedures, including OBEX over IrDA on a physical handset.

### Internet

**Internet → Enable Internet** connects the emulated OT-756 packet-data
interface to a WAP 1.x gateway. The initial gateway is `127.0.0.1:9201`.
In **Internet → WAP gateway…**, choose a preset or enter a DNS name or numeric
address. The port defaults to UDP 9201. For manual names and addresses outside
loopback, select **Allow remote gateways**.
Choose **Probe** to check for a WAP ConnectReply on a separate UDP socket,
then choose **Save** to remember the endpoint and its non-loopback setting
across Ogygia restarts. The WSP probe has a three-second response timeout.
The Open ID preset checks the gateway's invitation allowlist first. Open a
URL in the phone's native browser to test browsing.
[Open ID invitation protocol](../../shared/shared-host-window.md#open-id-wap-invitations)

Internet starts off by default. To connect at startup, check **Enable Internet
at startup** in the dashboard's **Launch settings…** or pass `--enable-internet`
when opening a phone window. The dashboard edits the same per-model **WAP
gateway** as the Internet menu. Uncheck **Internet → Enable Internet** to close
the socket. Saving a different gateway while Internet is enabled
switches the UDP socket and signals link loss to the browser. Reopen the
page to connect through the new gateway. Rebooting the emulated phone or
loading a save state starts a fresh gateway connection and trace file if
Internet is enabled.

Use `--wap-udp-adapter HOST:PORT` to override the saved gateway for one
launch, with `--allow-nonloopback` for an address outside loopback.
The browsing gateway in this repository fetches WML, XHTML and other
supported content from the HTTP(S) origins selected when it starts.
[Gateway setup and browsing commands](gateway-test-runbook.md#browse-a-live-http-origin)

The terminal WAP receiver has verified multipart loopback uploads of an
XHTML file and the 108,981-byte factory JAR. With an opt-in virtual 1 MiB
Openwave arena, the emulator also delivered an installed 308,970-byte JAR
and displayed the receiver's reply. The stock heap stopped before that
larger POST. [Upload a stored file](handset-file-upload.md) ·
[Installed archive campaign](u4-runbook.md#mission-objectives-and-acceptance)

### Local file access

Openwave's native `file:` loader reads the tested factory archives, media and
help assets. The tested JBlend MIDlet reports separate class-loading and
`file:` protocol errors for the JSR-75 probe.
[Factory URLs](openwave-file-access.md#short-factory-urls) · [WMLScript reads](openwave-wmlscript-file-access.md) · [JSR-75 probe](jsr75-fileconnection-audit.md)

## Validation and limitations

Set `OT756_FIRMWARE` to the supported external image before firmware-backed
tests. An unset input skips its cases. A configured missing or wrong image
fails the corresponding check. [Build and test instructions](../../../README.md#build-and-validate) · [Regression record](validation.md)

The milestone validator uses diagnostic profiles. The reset gate verifies
relocation with a finite budget.

```powershell
.\.venv\Scripts\python.exe scripts/validate_ot756_milestones.py $env:OT756_FIRMWARE --scenario reset --max-quanta 10000 --output C:\captures\ot756-reset-check
```

`startup-admission`, `lcd-startup`, `cold-off` and `native-m3` have specific
diagnostic boundaries. `all-supported` executes reset and marks the other
scenarios NOT_RUN. The tool's `cold-home` path has no positive Home classifier,
and the `menus`, `game`, `persistence` and `lifecycle` paths are stubs. Use the
linked firmware results for those routes. [Startup inputs](startup-inputs.md) · [Native M3](native-m3.md) · [Home acceptance](home-acceptance.md)

Use `scripts/inspect_ot756.py` for vector and key-table inspection and
`scripts/inspect_ot756_resources.py` for bounded resource metadata.
Use `scripts/inspect_ot756_jblend.py` to look up [JBlend method addresses and
signatures](jblend-rom-methods.md#inspect-a-method-by-name). The native UART
acquisition client reads explicit ranges with checksums. The sound
inspection and standalone MIDI tools have separate procedures.
[UART acquisition](uart-dump.md) · [Sound resources](sound-resource-boundaries.md) · [Host MIDI](host-midi.md)

For a reproducible diagnostic, record the firmware hash, source or package
revision, full command or profile, starting NOR or save state and the observed
stop or output. Keep firmware, reference C, phone data and captures external.
[Artifacts](../../shared/artifacts.md)

## Evidence index

| Topic | Reference |
| --- | --- |
| Accepted routes and regression | [Compatibility status](OT756_STATUS.md), [regression record](validation.md) |
| Boot, clocks and lifecycle | [Defaults](launch-defaults.md), [clock and lifecycle evidence](clock-lifecycle-2026-10-27.md), [power and errors](runtime-errors-and-power.md) |
| Home, input and games | [Native Home](home-acceptance.md), [menus](menu-leaf-type.md), [keypad](native-keypad.md), [direct typing](direct-typing.md), [Gulo's Tale](games-evidence.md) |
| Settings and storage | [Language settings](settings-evidence.md), [startup settings](startup-optimizations.md), [NOR](storage-evidence.md), [factory slots](factory-policy-slots.md) |
| Transfer and Java | [Native file and JPEG import](file-transfer.md), [JBlend installation](jar-transfer-evidence.md), [JBlend ROM method lookup](jblend-rom-methods.md), [bytecode inventory](jblend-rom-methods.md#list-bytecode-bodies), [allocator](memory.md#jblend-launch-size-and-allocator-limits), [RMS](java-rms-boundary.md) |
| OBEX receive and guest storage | [Named PUT, receive controls and OBEX export](java-obex-export.md), [Openwave guest storage and settling results](openwave-jar-guest-save.md), [storage speed ledger](speed-ledger.md) |
| Phase 6A archive receive | [Full L3 case review](java-obex-export.md#task-d-ledger-interpretation) confirms exact archive bytes in four HTML types and JPA in Camera through native readback and cold NOR. [Task E](openwave-jar-guest-save.md#task-e-openwave-lookup) also recovered exact C2 bytes through both absolute Openwave URLs. See the [decision gate](openwave-jar-guest-save.md#phase-4-decision-gate). |
| Archive preservation | [JAR guest-save findings](jar-guest-save-findings.md) and [Phase 7 typed direct create](openwave-jar-guest-save.md#phase-7-typed-direct-create) |
| Openwave | [File access](openwave-file-access.md), [File input and form submission](openwave-file-input.md), [Handset upload guide](handset-file-upload.md), [Upload route findings](openwave-upload-route-findings.md), [WAP receiver and handset test](gateway-test-runbook.md), [Loopback delivery check](bearer-adapter-results.md), [OT-715 and OT-756 transport comparison](../alcatel-ot715/wap-transport-findings.md#4-cross-device-table), [WMLScript](openwave-wmlscript-file-access.md), [memorial and status probes](openwave-mike-tyler.md) |
| Photo, Video and sound | [Photo](camera.md), [Video](video-camera.md), [image layout](shared-image-widget-layout.md), [sound](sound.md), [offline ringtone anthology](ringtone-anthology.md) |
| SIM, calls and ports | [SIM](sim-card.md), [SOS and Hands-Free](calls.md), [Infrared](infrared.md), [UART/AT](uart.md), [serial acquisition](uart-dump.md), [native serial flash-read survey](native-serial-flash-read.md) |
| Native platform and diagnostics | [Reset](reset-evidence.md), [IRQs](irq-evidence.md), [timers](timer-evidence.md), [native contexts](native-contexts.md), [ROM library](rom-library.md), [debug channel](debug-channel.md), [platform evidence](status-history.md) |
| NOR timing and performance | [Home-to-menu and active-write benchmarks](performance.md#home-to-main-menu-latency-and-fast-nor), [FT17 busy-poll equivalence and costs](nor-busy-poll-yield.md), [other performance evidence](performance.md) |
| Shared contracts | [Device contracts](../../shared/device-contracts.md), [CPU](../../shared/cpu-backend.md), [save states](../../shared/save-states.md) |

# Alcatel OT-715

## Status and scope

The supported KK188451 raw image runs its original ARM/Thumb bootstrap, RTOS,
menus, graphics, physical input and phone storage through an OT-specific board
model. Guarded factory-resource HLE is enabled by default because the supplied
image has erased board data. The local SIM, virtual factory identity/battery and
offline DSP/radio endpoints are explicit compatibility policies.

[Current status](OT715_STATUS.md) defines supported behavior, defaults
and remaining limits. Native Killer Expo, Run Run Run input/exit, English language
persistence, startup/ringtone/VOX sound and scoped C/shutdown routes have recorded
validation. Complete handset/game fidelity, cellular service and optical IrDA
remain outside coverage. Historical stopped boundaries and timings are separated
in the [evidence catalog](EVIDENCE.md).

WAP 1.0 browsing works through a gateway that supplies compiled WML. The
Optimization Slider prepares a GPRS profile for fresh storage; see
[Internet setup](#internet).

## Run and configuration

Keep a packaged directory together and supply your own external image:

```powershell
.\ogygia-release.exe C:\firmware\ot715.dat --sim
.\.venv\Scripts\python.exe run.py C:\firmware\ot715.dat --sim
```

Dashboard launches insert the local test SIM by default. To start without it,
choose **Absent** for **Local test SIM** in the card's **Launch settings…**.
For command-line launches, use `--sim` or set `"sim_inserted": true` in the OT
profile to insert the card. [Local test SIM controls](ot715-local-sim-controls.md)

The launcher recognizes the supported OT vector layout. `--machine alcatel-ot715`
selects explicitly; filenames/extensions do not select the device. See the
[repository setup and build instructions](../../../README.md) for source setup.
Source VOX playback requires the independent decoder built with an existing
compiler; packaged builds include it:

```powershell
.\.venv\Scripts\python.exe scripts/build_ot715_vox_codec.py --zig C:\tools\zig.exe
```

OT accepts a validated JSON `--config`; start with
[profiles/alcatel-ot715.json](../../../profiles/alcatel-ot715.json).
Editable shared host settings use `--host-config` and repeated `--host-set`.
Defaults include `cpu_work_scale="1/2"`, `timer0_board_clock=true`,
`sound_diagnostics=true` and `nor_deadline_clock=false`. The work allowance is
500/3,000 requested instructions per low/high selector phase, with no physical
MHz claim. Auto timing uses elapsed time in a window and deterministic time
headlessly. See [virtual-clock policy](ot715-virtual-clock.md) and
[shared host settings](../../shared/device-contracts.md).

The native text cursor uses an explicit virtual half-second toggle cadence;
its original factory timing byte is erased. See the
[cursor timing investigation](ot715-cursor-timing.md) for native behavior and
performance measurements. Reboot the phone before creating new complete save states;
archives using the previous minimum cursor delay are incompatible.

The default output directory is `artifacts/devices/alcatel-ot715/latest`, and
default persistent phone storage is its `ot715.nv`. Changing `--output` therefore
selects a different default storage file; use `--nvram` to keep storage independent
of captures. Headless runs default to a 10,000-quantum budget; windowed runs have
no default quantum limit. `--max-quanta` selects an explicit budget.

`--no-factory-resource-fallback` selects strict bring-up; `--no-auto-power-on`
disables the guarded virtual power-key action. `--no-sound-diagnostics` selects
strict sound handling while retaining the separate factory profile. `--mute`
and `--volume` control host presentation. Supported original startup/SEQ/IAL/VOX
requests remain enabled with normal diagnostics. Unsupported requests from checked
callers take native error paths and are logged to `sound-errors.jsonl`; unproved
callers and structural DSP errors remain strict.

## Controls and host features

| Host control | OT action |
| --- | --- |
| Arrows / Enter | Native navigation / OK |
| Backspace / Escape | Physical C; firmware decides Back, clear or held-C shutdown |
| F10 | Phone contact (handset button) |
| Numbers, `*`, `#` | Physical digit/symbol contacts |
| F9 | Insert or eject the local SIM and reboot with phone storage retained |
| F2 / F3 / F4 | Save / cycle five slots / load |

The default **Phone** numpad arrangement sends phone digit 1 from PC Numpad7.
Select **Original** in Emulation to follow PC digit labels. Use native navigation
keys for volume adjustment where supported by the phone screen. The full-width
**Personal** button runs the configured native shortcut; correspondence to a
separate physical handset key remains unresolved.

The shared menus provide firmware opening and closing, **Reboot phone**, SIM controls, five save
slots and optional **Direct typing**, which starts off. **Screen and D-pad
rotation** starts visible at 0° for OT; rotation remaps navigation relative to the
visible screen while native pixels/captures retain their orientation. See the
[host window](ot715-host-window.md), [typing](ot715-direct-typing.md),
[language instructions](language-instructions.md) and [save states](../../shared/save-states.md).

**Screen** applies a palette to the LCD, starting with **OT-715 Blue**. The
[palette guide](../../shared/screen-palettes.md) records the original handset
evidence and the RGB approximation used by the emulator. The [OT-715 palette
verification](ot715-display-input.md#ot-715-blue-palette-verification) compares
the four shades on a native firmware frame with the rendered colors.

**Emulation → Optimizations** selects which native settings to apply at
startup. The default is **Optimized defaults on first startup only**. The
optimized profile selects English and Latin input, turns automatic keypad
lock off, maps game Up/Down/Left/Right/Action to **2/8/4/6/5**, and prepares
WAP Profile 1 with GPRS and a usable homepage.
Games Sound follows the phone's saved setting. Select **Original** in the
Emulation numpad row for PC keys whose digits match the phone digits.

**Optimized defaults on first startup only** applies to new or reset phone
storage. The two **every startup** modes ask before rebooting when selected
and then apply on each startup. **Original firmware defaults every startup**
restores the settings managed by the profile to the supplied image's values.
For a one-session override, use `--startup-settings optimized-first` (also
available headlessly). See [native startup settings](startup-optimizations.md).

The command line reports display transitions such as
`[OT715] Display: Home -> Main menu` in both windowed and headless runs.
It follows changed frames and uses the active native view descriptor.
The Tools and Settings labels also use the native list entries because both
lists share one view ID. Unidentified views appear by ID. Redrawing the
current view does not produce another notice.

**Tools → Voice memo → Record** shows the phone's **Service not available !**
warning under the default sound policy. Dismiss it to return to Voice memo.
Microphone capture is unavailable. [Sound diagnostics](ot715-sound-diagnostics.md#voice-memo-recording)

**Enable Cyberpoint game** is in the **Hacks** section above **Save states** in
the **Emulation** menu. It adds the embedded game to Games and starts off.
Changing it restarts the phone and retains storage.
At rotation 0°, select it with Down after Killer Expo and Run Run Run. At 270°,
use Right to change games and Down inside Cyberpoint lists. The option lasts for
the session; JSON `"enable_cyberpoint": true` enables it at launch. See
[Cyberpoint controls and validation](ot715-cyberpoint.md).

**Interfacing → Send file to phone…** queues OT-715 melodies, pictures and
animations for import through the phone’s native filesystem. The transfer starts
at Home or **Insert SIM** when storage is ready. The progress panel reports
accepted bytes, storage work and readback.
[Supported formats and instructions](file-transfer.md)

**Interfacing → Wired AT → Attach cable and reboot** enables the separate native
UART0 accessory route before opening Console, command-line or socket input.
Wait for boot before sending commands. Endpoint requests at launch also attach
the virtual cable, which is exclusive with Infrared. Successful reboot or state load
closes endpoints. A refused reboot or failed state validation retains the live endpoints.
Identification commands are validated; arbitrary modem services are not. See
[wired AT/Infrared guidance](ot715-infrared-at.md) and
[shared AT interfaces](../../shared/at-interfaces.md).

### Internet

For existing storage, select **Emulation → Optimizations → Optimized defaults
every startup** and apply the reboot. Fresh or reset storage gets these settings
with the default **Optimized defaults on first startup only**. The preset selects
Profile 1, chooses GPRS, and replaces its empty or factory homepage with
`http://gtrxac.fi/`. It replaces the empty or carrier gateway with the virtual
`127.0.0.1:9201` placeholder. Custom homepage and gateway values and the other
four profiles are retained. **No action** keeps saved settings; **Original
firmware defaults every startup** restores the managed factory values.
[Native profile settings and evidence](wap-startup-validation.md)

**Internet → WAP gateway…** sets the address and UDP port, initially
`127.0.0.1:9201`. Choose a preset or enter a DNS name or numeric address.
**Probe** checks for a WSP 1.0 ConnectReply. **Save** remembers
the destination for future Ogygia sessions. Check **Internet → Enable Internet**
to open the UDP socket and uncheck it to close the socket. Internet starts off
by default. To connect at startup, check **Enable Internet at startup** in the
dashboard's **Launch settings…** or pass `--enable-internet` when opening a phone
window. The dashboard edits the same per-model **WAP gateway** as the Internet
menu. The window records datagrams in `wap-udp-*.jsonl` under the run's output
directory. The Open ID preset checks the gateway's invitation allowlist before
probing WSP. [Open ID invitation protocol](../../shared/shared-host-window.md#open-id-wap-invitations)

The gateway picker and Dashboard startup settings display static OT-715
compatibility labels. Incompatible gateways stay selectable; unverified
endpoints are labelled unverified. Showing these labels does not probe servers.
The three bundled 15pmm01 presets are verified compatible with the handset.
This does not guarantee support for every website.

Choose a public gateway preset under **15pmm01.com**,
allow remote gateways, save it and enable Internet. From native Home, open
**Services → WAP → Homepage**. Use the browser's **Enter address** menu to
visit another site. The host gateway chooser supplies the actual UDP destination;
the guest's loopback address does not start a local gateway service. The default
host loopback choice requires a separately running receiver.

The five-site validation used **WAP Lite Gateway** for gtrxac.fi, wap.ad,
Bs0Dd and UltraATA. For Hutch3G, use the standard **WAP Gateway** preset:
the phone follows its redirect and loads the page there, while Lite and
Extra Lite return Bad Gateway. [Site results](wap-startup-validation.md#public-sites)

All three 15pmm01.com WAP presets passed a live gateway probe and loaded
gtrxac.fi in the native browser with a connection-oriented GPRS profile.
Results depend on the requested site and gateway.
[Public gateway check](wap-transport-findings.md#public-15pmm01com-gateways)

For the loopback fixture, start the receiver with `profiles/ot715.json`, use a
connection-oriented GPRS profile in the phone, and open `http://origin.test/`
from the phone's Internet menu. The KK188451 browser renders the compiled deck
and rejects the text WML reply at its content-type decoder.
[Receiver setup](wap-receiver-runbook.md#select-a-receiver-profile) ·
[ROM and W2 evidence](wap-transport-results.md#text-wml-rejection)

## Validation and limitations

The [Run Run Run callback investigation](run-run-run-performance.md) records
LCD command batching and remaining performance limits. Callback reduction has
not established a whole-game speedup on the measured host.

The evidence distinguishes native phone runs from isolated protocol fixtures,
decoded PCM comparisons, acoustic fits and package checks. SEQ instruments and
the IAL pulse waveform remain approximate. The Media Player shows a synthesis
notice for SEQ and IAL tracks. The independent VOX decoder matches
the original PC Suite preview for all thirty recovered resources. Incremental
decoding and host queue ownership preserve VOX frame delivery; see the
[ringtone distortion investigation](ot715-vox-distortion.md), which also records
remaining live gaps when native execution falls behind real time. These comparisons
do not establish physical DSP/amplifier fidelity. Home's later power-off file request
cancels the immediate C cue before DATA; menu-held C generates the finite cue.

**Reboot phone** preserves native NOR and settings. Fresh storage needs writable NOR;
`--read-only-nvram` also rejects guest program/erase operations. Save states require
matching firmware and board/timing/transport policies; create new states after
rebooting under current defaults. Usable persistent NOR does not make an old complete
archive compatible.

Firmware-dependent checks require external `OT715_FIRMWARE` and skip when it is
absent. Historical test totals and measurements are revision-scoped evidence,
not current whole-device guarantees. Host throughput, real-time startup and
audio/display synchronization remain limited. Full game/peripheral coverage,
calls, live radio and optical IrDA are unproven or unsupported.

The [CPython/PyPy startup comparison](ot715-cpython-pypy-startup.md) records
nine quiet headless boots of a fixed October 26 backend snapshot, including
the optional CPython LCD companion and the common fallback path, plus one
separate CPython startup profile identifying callback/validation overhead.

## Evidence index

| Area | Documentation |
| --- | --- |
| Current implementation and validation | [Status and policy table](OT715_STATUS.md), [classified evidence catalog](EVIDENCE.md), [repeatable native validation](ot715-milestone-validation.md) |
| Bootstrap, runtime and RTOS | [Bring-up evidence](ot715-bringup.md), [native task resources](ot715-task-resources.md), [startup readiness](ot715-startup-readiness.md) |
| Knowledge for related phone ports | [OT-715 environment knowledge for OT-756 support](ot715-environment-for-ot756.md): boot, resource ABI, HLE, peripherals and port validation; [OT-756-to-OT-715 optimization guide](ot756-to-ot715-optimization-guide.md): existing capabilities, porting candidates, evidence and validation |
| Display, input and editors | [Display/input evidence](ot715-display-input.md), [observer performance review](observer-performance-review.md), [special keys](ot715-special-keys.md), [direct typing](ot715-direct-typing.md), [language](language-instructions.md) |
| Local phone services | [Virtual identity/battery](ot715-virtual-battery.md), [offline RF resources](ot715-virtual-radio-profile.md), [AT/Infrared](ot715-infrared-at.md), [shutdown](ot715-shutdown.md) |
| Serial service port | [Easy-EU applicability to the OT-715](easy-eu-ot715-applicability.md), [shared Easy-EU flash-read path](../../shared/alcatel-easy-eu-read-path-notes.md) |
| Internet and WAP | [Transport findings and OT-756 comparison](wap-transport-findings.md), [terminal receiver setup](wap-receiver-runbook.md), [staged delivery results](wap-transport-results.md) |
| Sound | [Native previews](ot715-ringtone-previews.md), [field evidence](ot715-ringtone-field-evidence.md), [VOX playback](ot715-vox-playback.md), [checked diagnostics](ot715-sound-diagnostics.md) |
| Storage and timing | [Native settings persistence](ot715-native-settings-persistence.md), [flash](ot715-flash.md), [virtual clock](ot715-virtual-clock.md), [elapsed input](ot715-game-responsiveness.md) |
| Historical evidence | [Status chronology](ot715-status-history.md), [initial bring-up](ot715-initial-bringup-history.md), [recorded performance](ot715-host-performance.md), [all classified investigations](EVIDENCE.md) |

[All phones](../../README.md) · [Shared emulator](../../shared/README.md).

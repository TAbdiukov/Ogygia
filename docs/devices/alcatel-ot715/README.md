# Alcatel OT-715

## Status and scope

The supported KK188451 raw image runs its original ARM/Thumb bootstrap, RTOS,
menus, graphics, physical input and phone storage through an OT-specific board
model. Guarded factory-resource HLE is enabled by default because the supplied
image has erased board data. The local SIM, virtual factory identity/battery and
offline DSP/radio endpoints are explicit compatibility policies.

[Current status](../../../OT715_STATUS.md) defines supported behavior, defaults
and remaining limits. Native Killer Expo, Run Run Run input/exit, English language
persistence, startup/ringtone/VOX sound and scoped C/shutdown routes have recorded
validation. Complete handset/game fidelity, cellular service and optical IrDA
remain outside coverage. Historical stopped boundaries and timings are separated
in the [evidence catalog](EVIDENCE.md).

## Run and configuration

Keep a packaged directory together and supply your own external image:

```powershell
.\w5200emu-release.exe C:\firmware\ot715.dat --sim
.\.venv\Scripts\python.exe run.py C:\firmware\ot715.dat --sim
```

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

`--no-factory-resource-fallback` selects strict bring-up; `--no-auto-power-on`
disables the guarded virtual power-key action. `--no-sound-diagnostics` selects
strict sound handling while retaining the separate factory profile. `--mute`
and `--volume` control host presentation. Supported original startup/SEQ/IAL/VOX
requests remain enabled with normal diagnostics; unsupported requests take checked
native error paths and are logged to `sound-errors.jsonl`.

## Controls and host features

| Host control | OT action |
| --- | --- |
| Arrows / Enter | Native navigation / OK |
| Backspace / Escape | Physical C; firmware decides Back, clear or held-C shutdown |
| F10 | Phone contact (handset button) |
| Numbers, `*`, `#` | Physical digit/symbol contacts |
| F9 | Insert/eject local SIM and restart with phone storage retained |
| F2 / F3 / F4 | Save / cycle five slots / load |

The default **Phone** numpad arrangement sends phone digit 1 from PC Numpad7.
Select **Original** in Emulation to follow PC digit labels. Use native navigation
keys for volume adjustment where supported by the phone screen. The full-width
**Personal** button runs the configured native shortcut; correspondence to a
separate physical handset key remains unresolved.

The shared menus provide firmware opening/closing, Reset, SIM controls, five save
slots and optional **Direct typing**, which starts off. **Screen and D-pad
rotation** starts visible at 0° for OT; rotation remaps navigation relative to the
visible screen while native pixels/captures retain their orientation. See the
[host window](ot715-host-window.md), [typing](ot715-direct-typing.md),
[language instructions](language-instructions.md) and [save states](../../shared/save-states.md).

**Emulation → Enable Cyberpoint game**, under the **Hack** section, adds the
embedded game's visible Games choice. It starts off; changing it resets the phone
and retains storage.
At rotation 0°, select it with Down after Killer Expo and Run Run Run. At 270°,
use Right to change games and Down inside Cyberpoint lists. The option lasts for
the session; JSON `"enable_cyberpoint": true` enables it at launch. See
[Cyberpoint controls and validation](ot715-cyberpoint.md).

**Interface → Wired AT → Attach cable and reset…** enables the separate native
UART0 accessory route before opening Console, command-line or socket input.
Wait for boot before sending commands. Endpoint requests at launch also attach
the virtual cable; it is exclusive with Infrared, and Reset/load closes endpoints.
Identification commands are validated; arbitrary modem services are not. See
[wired AT/Infrared guidance](ot715-infrared-at.md) and
[shared AT interfaces](../../shared/at-interfaces.md).

## Validation and limitations

The evidence distinguishes native phone runs from isolated protocol fixtures,
decoded PCM comparisons, acoustic fits and package checks. SEQ instruments and
the IAL pulse waveform remain approximate. The independent VOX decoder matches
the original PC Suite preview for all thirty recovered resources; this does not
establish physical DSP/amplifier fidelity. Home's later power-off file request
cancels the immediate C cue before DATA; menu-held C generates the finite cue.

Normal Reset preserves native NOR/settings. Fresh storage needs writable NOR;
`--read-only-nvram` also rejects guest program/erase operations. Save states require
matching firmware and board/timing/transport policies; create new states after
Reset under current defaults. Usable persistent NOR does not make an old complete
archive compatible.

Firmware-dependent checks require external `OT715_FIRMWARE` and skip when it is
absent. Historical test totals and measurements are revision-scoped evidence,
not current whole-device guarantees. Host throughput, real-time startup and
audio/display synchronization remain limited. Full game/peripheral coverage,
calls, live radio and optical IrDA are unproven or unsupported.

## Evidence index

- [Current status and policy table](../../../OT715_STATUS.md).
- [Complete classified evidence catalog](EVIDENCE.md).
- [Repeatable native game and storage validation](ot715-milestone-validation.md).
- [Native sound previews](ot715-ringtone-previews.md), [field evidence](ot715-ringtone-field-evidence.md) and [VOX playback](ot715-vox-playback.md).
- [Virtual factory/battery](ot715-virtual-battery.md), [RF resources](ot715-virtual-radio-profile.md) and [shutdown](ot715-shutdown.md).
- [Elapsed input policy](ot715-game-responsiveness.md), [clock](ot715-virtual-clock.md) and [historical performance measurements](ot715-host-performance.md).

[All phones](../../README.md) · [Shared emulator](../../shared/README.md).

# OT-756 keypad window

The OT-756 uses the same shared host window as LG W5200 and OT-715, with
its own LCD projection, physical key bindings and device services. Native
[Home](home-acceptance.md), [menus](menu-leaf-type.md), [typing](direct-typing.md),
local SIM and [NOR persistence](settings-evidence.md) have separate execution
evidence. Host-only layout checks and historical regression results remain
in [keypad regression](keypad-regression.md); they are not substituted for
native input proof. The captured Home→held-End shutdown and its retained off-state
window have recorded acceptance; other starting states and exhaustive lifecycle coverage
retain their documented limits.

## Layout and controls

The physical arrangement is **CONFIRMED — USER observation; original manual**.
The host draws
the camera in gray, the accept-call receiver in green and the deny-call
receiver in red, independently of platform emoji fonts:

```text
Left soft       Up       Right soft
Left            OK       Right
Camera          Down     C
Accept call              Deny call
1               2        3
4               5        6
7               8        9
*               0        #
          Call / End (alt)
```

The manual names the pictured camera button **Operator/Personal/Camera key**;
these are configurable roles of one physical control, beside Down. It shows
23 front controls and no separate Personal button below the keypad.
[Original Alcatel manual, printed pp. 9–10 and 49](https://www.telefonguru.hu/manuals/alcatel_756_en.pdf).

The additional logical contact `19h` normally translates like the Call key
(`18h`) and can translate like End (`17h`) in a native telephony context.
It is exposed as **Call / End (alt)** below the numeric keypad, a **virtual host
placement** requested by the user. Accept and Deny have an empty center cell.
Its physical existence/legend/location
remain **UNKNOWN**. The independent configurable Personal/Camera route is
contact `0Fh`. The [native routing evidence](keypad-evidence.md#extra-contact-and-personalcamera-identity)
records the conditions and limits; native menu/call routes use the same contact API, while physical wiring remains inferred.

| Host input | Button |
| --- | --- |
| Arrows | Up/Down/Left/Right |
| Enter / numpad Enter | OK |
| Backspace / Escape / C | C |
| F5 / F6 | Left / right soft key |
| F7 / F8 | Camera (Personal/operator role) / Call / End (alt) |
| F10 / F11 | Accept / deny call |
| Main digits / physical numpad | Numeric contacts |
| `*` / numpad multiply | Star |
| `#` / numpad decimal | Hash |
| F2 / F3 / F4 | Save / select next slot / load |

**Emulation → Numpad → Phone layout** enables the existing numpad arrangement
hack: physical PC 7/8/9 send phone 1/2/3, PC 1/2/3 send phone 7/8/9; the middle row
and 0 stay unchanged. This is the device's default. **Original** uses the printed
PC digits. SDL physical keypad scancodes retain these mappings with Num Lock
off. Changing arrangement releases old held bindings before rebuilding them.
No firmware patch or game-specific key hook is involved.

Mouse/keyboard owners share a contact; releasing one keeps another held owner
down. Focus loss, menus, rotation, close and snapshot actions release the
contacts they actually delivered. The existing scripted startup contact and
the host Deny key can independently own contact(4,2): either release preserves
the other owner. The host-only fixture validates independent ownership,
focus/close release, layout and numpad behavior. Native admission and menu navigation are documented separately.

## Rapid keypad entry

OT-756 queues keyboard and on-screen taps together in arrival order. Each tap
gets the same minimum 100 ms held interval and 100 ms released interval in
guest time as the OT-715 on-screen keypad.
A held key stays down until the host releases it. The original firmware scans
the matrix and owns repeat and key translation.
[OT-715 keypad validation](../../shared/rapid-keypad-clicks.md)

Focus loss, menus, save, load and reset discard queued host taps. Rotation
discards old direction mappings and keeps queued digits. If several keys
overlap, each tap waits for the previous contact's release.

### Firmware check, 2026-11-19

With the supported external image and a restored, released Home state, the
control sent Star down on its own, then sent Star up and all four `#06#` taps
in the same dummy SDL poll. With immediate keyboard transitions, the original
GUI saw only Star. With buffering it saw all five presses and releases in
order. The original getter ran at tick 116,096 and the native LCD rendered
the synthetic IMEI `990756000000017`. On-screen taps sent in a single poll
produced the same native input and LCD. All runs used the same state and a
diagnostic budget of 4,000 instructions and 128 raw device ticks per
opportunity. [Virtual equipment identity](equipment-identity.md)

The keyboard and mouse captures had identical PNG SHA-256
`0913e07e8bfd69ab8544daba0e8ddc567a38cfd11c5198f4ac7f4f38fdc0556c`.
The control stayed in the dial editor through 196,608 ticks.
The comparison used `advanced-home-after-keyup.ppst` from
`clock-validation-20261027/stage3-menu-exit-advanced-home-second-end-q2000-ticks4-009`.
Ignored traces and captures are in `rapid-keypad-20261119` under the OT-756
artifact directory. The focused keypad, window and equipment-identity suites
passed 455 tests with both external Alcatel images configured.

## Provisional physical bindings

The supported external image and matrix table remain those in
[keypad evidence](keypad-evidence.md). Numeric native codes and contact lookup
have binary evidence. Native UI routing provides **STRONG INFERENCE** for
Call/End and the configurable Personal/Camera roles; their actual physical
wiring is not measured. Upright directions and remaining nonnumeric legends
remain **TENTATIVE — virtual host policy**. No OT-715 matrix, joystick pattern
or interrupt protocol is imported.

| Host name | Native logical code | Sense, drive |
| --- | --- | --- |
| Up / Down | 0C / 0D | (2,0) / (0,0) |
| Left / Right | 13 / 14 | (1,1) / (3,1) |
| OK / C | 12 / 10 | (2,3) / (3,3) |
| Left / right soft | 15 / 16 | (2,4) / (2,2) |
| Camera / Personal / operator | 0F | (4,4) |
| Accept / deny | 18 / 17 | (1,3) / (4,2) |
| Call / End (alt) | 19 | (4,0) |

All codes here are hexadecimal. Runtime lookup in the hash-checked native
25-byte table resolves these codes to contacts, excluding the FF sentinel.
Every one of its 24 real contacts is wired. Native scanning, messages, debounce,
repeat, client translation, call handling and UI routing remain guest-owned.
The original polling-only endpoint asserted no source 2 IRQ and rejected its
unimplemented status/acknowledgement register. That historical endpoint did not
establish native menu, call or shutdown admission. Later native menu and captured
End-key shutdown evidence use the current IRQ endpoint, without establishing
physical electrical wiring.

## Launch and lifecycle

**Interfacing** first lists Wired AT, UART 0 and UART 1. Select an interface
to open its connection options, including its activation/force checkbox where
available. **‹ Interfacing**, Escape or Left returns to the list. The window
reserves space for one submenu rather than all three sets of options, keeping
Auto scale from enlarging the window to fit the combined list.

Omit `--headless` to open the window; the supported image selects the device:

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot756.bin --sim
```

Use the exact supported external image; the validated HLE profile is selected
automatically. [The device guide](README.md) describes overrides. The window changes no
profile, reset state or device-clock ratio. It presents only the existing
native LCD GRAM projection, withholding incomplete images. There is no host
Home screen. RGB/PIL presentation caches stay outside machine/save-state data.

The positive `--max-quanta` budget applies per successful reboot or load. The
window remains visible after a budget stop, requested milestone, native power
off or trap, with reboot and state controls available. Waiting on that stopped
window advances no guest time. Closing preserves budget-exhausted exit2,
trap exit1 or the requested-stop result; ordinary close exits0.

Native power-off has an explicit **Phone is off** status. Execution and
interface errors remain visible as persistent notices while reboot, state and close
controls stay available. Original flagged firmware error-log requests also
produce advisory notices without replacing native error handling. See
[stopped phones and visible errors](runtime-errors-and-power.md) for the exact
contracts, controlled and captured physical native-power evidence, and focused
validation scope. The physical-off archive passes SDL-window wait/close, F4 load and
**Phone → Reboot phone**. The window stays open with **Phone is off — choose Reboot phone**,
and the old phone has no CPU/time or queued serial-byte progress while paused.
Rebooting starts a fresh guest. The last native GRAM image is retained.

**Reboot phone** uses the model's replacement constructor and retains committed NOR.
The shared **NVRAM** menu provides **Import NVRAM…**, **Export NVRAM…**
and confirmed **Reset NVRAM…**. Portable bundles include device/configuration
metadata without an exact emulator-build requirement. Import adopts storage at
the current local path and cold-boots the device; storage reset returns to the
supplied image baseline. See [portable NVRAM](../../shared/nvram.md).
The default Auto scale centers the initial window in the usable monitor area
and reserves room for the operating-system taskbar and window borders.
State slots use the existing model/image-specific `SlotStore`; load validates
before adopting a replacement. Saving releases host inputs first. Transient
host/manual ownership is excluded from archives; direct save attempts while
host keys remain held reject rather than orphaning those holds after restore.
Manual/scripted physical contacts retain their existing serialized form.

The SIM menu/F9 requests insertion or ejection through the model's public
reset path. The replacement retains committed phone NOR and durable test-card
data, then starts original reset with fresh wire/controller state. A failed
reset keeps the existing session. See the [local test SIM](sim-card.md) for
validation and native acceptance limits. Native direct typing and serial
services have their own controls. Best-effort sound accepts `--volume 0..1`
and `--mute`; headless mode keeps playback disabled. Volume/mute settings remain
host choices across reboot and state replacement and are excluded from saved
phone state. Native shutdown and other stopped-window/work-budget pauses stop host playback
while retaining the window. Successful state load retires the previous output;
a rejected load preserves it. Failed NVRAM import restores the source mute and
volume without opening a backend.
Unavailable output or decoding appears as a persistent advisory notice without
changing the phone's hardware completion. Cyberpoint is an OT-715-only option.

Implementation: [input](../../../src/ot756/input.py),
[window](../../../src/ot756/window.py), [session](../../../src/ot756/session.py),
[contact ownership](../../../src/ot756/keypad.py) and
[launcher](../../../src/ot756/cli.py). Packaging discovery already includes
the model namespace. Package results are tied to the code identity recorded
in the [evidence index](README.md#evidence-index), including the historical
package closures. An older package result does not validate later source changes.

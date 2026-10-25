# OT-756 keypad window

The OT-756 has its own adapter for the shared emulator window. Its initial
implementation at `9563ef0` was **NOT_RUN / untested**, at the user's request.
The 2026-10-19 follow-up moves the alternate key below all buttons, leaves an
empty cell between Accept/Deny and requests full regression validation.
The [completed run](keypad-regression.md) has 12,678 passes, 5 stale-fixture
failures and 34 skips. All five failures pass after fixture-only repairs.
The host-only window check passes 18 checks. No live native key/menu
acceptance is established.
The later native114 continuation reaches the [No-SIM partial milestone](boot-progress-2026-10-23.md#native-no-sim-partial-milestone).
Native key/menu acceptance remains separate from that display result.
The later [native keypad implementation](native-keypad.md) proves headless
public SELECT press/release through IRQ2 and the standby callback. The same
physical-contact API is used by this window; live window/menu acceptance is
still unverified. The [menu leaf input](menu-leaf-type.md) subsequently passes
the child-index read: headless126 opens the native icon menu and127 navigates
and returns to standby using the same public contacts. Live window acceptance
remains separate.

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
records the conditions and limits; none of these actions has been tested live.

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
focus/close release, layout and numpad behavior; native admission is untested.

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
unimplemented status/acknowledgement register. Clicks therefore do not yet
establish normal native menu admission, call service or power-key shutdown.

## Launch and lifecycle

Select the device explicitly and omit `--headless` to open its window:

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot756.bin --machine alcatel-ot756 --config C:\firmware\ot756-profile.json --max-quanta 1000000
```

Use the exact supported external image and an existing diagnostic profile;
[the device guide](README.md) describes those inputs. The window changes no
profile, reset state or device-clock ratio. It presents only the existing
native LCD GRAM projection, withholding incomplete images. There is no host
Home screen. RGB/PIL presentation caches stay outside machine/save-state data.

The positive `--max-quanta` budget applies per successful Reset/load. The
window remains visible after a budget stop, requested milestone, native power
off or trap, with Reset/state controls available. Waiting on that stopped
window advances no guest time. Closing preserves budget-exhausted exit2,
trap exit1 or the requested-stop result; ordinary close exits0.

Reset uses the model's replacement constructor and retains committed NOR.
The shared **Phone** menu also provides **Import NVRAM…**, **Export NVRAM…**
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

The SIM menu/F9 now requests insertion or ejection through the model's public
reset path. The replacement retains committed phone NOR and durable test-card
data, then starts original reset with fresh wire/controller state. A failed
reset keeps the existing session. See the [local test SIM](sim-card.md) for
validation and native acceptance limits. Audio, AT, direct typing and Cyberpoint
remain unavailable.

Implementation: [input](../../../src/ot756/input.py),
[window](../../../src/ot756/window.py), [session](../../../src/ot756/session.py),
[contact ownership](../../../src/ot756/keypad.py) and
[launcher](../../../src/ot756/cli.py). Packaging discovery already includes
the model namespace; a new package build is **NOT_RUN**.

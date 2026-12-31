# LG W5200

## Status and scope

The LG model executes externally supplied BIF firmware through its original
bootstrap, copied RTOS, menus, drawing and input handlers. Validated paths cover
the main and secondary LCDs, number entry, local SIM initialization and removal,
local operator/battery state, Names, SMS text editing, language persistence,
Converter and bounded Composer playback. The native AT parser returns its own
responses with the firmware's `LG-G5200` identity. Shutdown and hot reinsertion
of the local test SIM also work.

This is a compatibility implementation for the evidenced image, with guarded
device policies. Cellular calls, live network service and complete peripheral,
menu and game coverage are outside the validated scope. Physical clock, LCD
intensity and sound-chip accuracy remain limited. Current limitations and
recorded checks are listed below; discovery notes preserve earlier evidence.

The verified V309 image can browse compiled WML through a WAP 1.0 UDP gateway.

## Run and configuration

Keep a packaged directory together and provide your own firmware. The examples
use `w5200.bif` as the filename. You can pass the image under its original name.

```powershell
.\ogygia-release.exe C:\firmware\w5200.bif --machine lg-w5200 --sim
```

From an installed source environment:

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\w5200.bif --machine lg-w5200 --sim
```

Omit `--sim` to start without a card. Windowed runs continue until closed and
use elapsed host time; headless runs use deterministic timing by default.
The default real-time timer rate is `650/3` Hz, inferred from original game
delay conversion rather than measured on a handset.

LG JSON/TOML model settings use `--config` and repeated
`--set section.field=value`; [configuration](configuration.md) lists the complete
schema. Shared host preferences use `--host-config` and `--host-set` separately;
see [device contracts](../../shared/device-contracts.md). Storage defaults to
`w5200.nv` in the working directory. Use a separate `--nvram` file for each
firmware image. Rebooting retains phone storage;
`--fresh-nvram` starts it erased. [Session lifecycle](runtime-session.md) explains
persistence, deletion and per-boot captures. Firmware and runtime output stay
outside commits and packages.

## Controls and host features

| Host control | LG action |
| --- | --- |
| Arrows / Enter | Navigate / OK |
| F1 / F11 | Left softkey / right softkey (Names from Home) |
| F10 | Call |
| Backspace | Clear/C |
| Escape | End/Power |
| PageUp / PageDown | Volume up / down |
| F9 | Insert or eject the local SIM |
| F2 / F3 / F4 | Save / cycle slots 1–5 / load |

The default **Phone layout** maps PC Numpad7 to phone digit 1. **Original**
follows PC digit labels. Both LCD panels are visible by default. **Emulation**
offers Auto/fixed scale, secondary display visibility, Direct typing (off by
default), numpad arrangement and save states. **Screen and D-pad rotation** is
hidden by default; enable it there or with `--host-set rotation_controls=true`.
Keyboard arrows and the on-screen D-pad follow the rotated view, while digits
keep their meanings and native captures keep their original orientation.

**Screen** applies a palette to both LCDs, starting with **LG Blue**. The
[palette guide](../../shared/screen-palettes.md) records the original handset
evidence and the RGB approximation used by the emulator.

Overlapping keyboard/keypad contacts follow the original scanner's single-key
selection and release ordering, including during boot. See
[boot key rollover](boot-key-rollover.md) for the firmware evidence and checks.
The [random boot stress results](random-boot-stress.md) distinguish 21 passing
physical-key scenarios from the still-unconfirmed cause of the original stall.

The later [timer/input stall investigation](scheduling-stalls.md) reproduces a
native scheduling-phase stall and sustained AT traffic starving time/input.
Bounded safe-point sampling and fair service admission correct those defects.
[Rapid Up/Down in Messages](scheduling-stalls.md#rapid-updown-in-messages-2026-12-17)
also exposed an input backlog. While keys are pending, elapsed-time runs use
shorter CPU slices to give the native callbacks more frequent admission checks.
Pending ticks take a turn between queued key edges so the firmware can reclaim
[its 152 software timer slots](scheduling-stalls.md#software-timer-pool-limit).
On the verified V309 image, an attempted out-of-range timer allocation pauses
the emulator with a diagnostic so the user can reboot or load a save state.

**Phone** contains **Reboot phone** and **Change language** instructions.
**NVRAM** contains shared [storage import/export/reset](../../shared/nvram.md).
**SIM** controls card presence. **Interfacing → Native AT** offers Off, Console,
Command line and TCP endpoints; endpoints start Off and close on successful
reboot or state load. A refused reboot or failed state validation retains the live endpoints.
See [controls](controls.md), [AT transport](at-console.md),
[save states](../../shared/save-states.md) and
[language instructions](language-instructions.md).

Create new LG save states after this key-scanner correction; older archives lack
its held-contact tracking and are incompatible. Existing NVRAM remains usable.

Audio is enabled at volume `0.25`. Supported original mono SMAF waves and
Composer scores produce host PCM; Composer instruments are approximate.
Host key clicks are a separate fallback. Direct typing uses the original
character producer and the phone's available fonts and editor restrictions.

### Internet

Insert the local test SIM and wait for it to register. In the Ogygia menu bar,
open **Internet → WAP gateway…** to set the gateway host and port or test the
connection. The default is `127.0.0.1:9201`. Select **Internet → Enable Internet**
to connect. The dashboard's **Launch settings…** can enable Internet at startup.
Gateway preferences are saved separately for each phone model.

The default **Emulation → Optimizations** preset selects WAP **Profile 1**
and English on the first startup with fresh NVRAM. If an
existing phone displays **Неверные настройки** (Invalid settings), select
**Optimized defaults every startup**, apply it, and confirm the reboot. The
preset fills Profile 1's empty homepage with `http://gtrxac.fi/`, a zero IP
address with `127.0.0.1`, and an empty dial number with `123`. The firmware
saves the selection, profile settings and English to NVRAM. **No action** uses
the saved handset settings on later boots. The Dashboard also offers this
preset under **Launch settings…**.

On the handset, **Internet → Home** opens the profile homepage. Use
**Go to URL** to enter another page. With **Emulation → Direct typing**
enabled, append the address when the editor already contains `http://`.
The supported WAP profile uses **Continuous** mode with security **Off**.
[LG W5200 user guide](https://gscs-b2c.lge.com/downloadFile?fileId=KROWM000029347.pdf#page=65)

From a source checkout, run the local WSP 1.0 reference gateway in a separate
terminal to serve the test page.

```powershell
.\.venv\Scripts\python.exe scripts/wap_reference_receiver.py --profile profiles/ot715.json
```

`--enable-internet` starts the window with Internet enabled.
For headless runs, use `--wap-udp-adapter 127.0.0.1:9201` to connect at startup.
`--startup-settings` overrides the saved optimization mode for the launch.
The W5200 uses GSM circuit-switched data (CSD) for WAP. LG lists packet-based
GPRS for the G5200 variant only. The bridge provides a virtual CSD link for
plain Continuous WAP. The phone's IP and dial number satisfy the firmware
profile, and the emulator's gateway setting determines the host UDP destination.
For live audio, enable **Internet → Listen to dial-up** and open a page in
the handset browser. You will hear simulated connection tones and bursts for
outgoing and incoming WAP traffic. Turn the monitor off from the same menu.
WTLS and Temporary (connectionless) WAP are outside the verified route. Close
the browser before saving emulator state.
[WAP evidence and diagnostics](wap.md) · [LG service manual, section 2.1](https://www.manualslib.com/manual/732847/Lg-G5200.html?page=9)

## Validation and limitations

[Validation evidence](validation.md) records bootstrap, key/frame causality,
SIM, AT, storage, local phone state and Composer checkpoints. Test counts,
package hashes and performance measurements in evidence notes belong to their
recorded revisions; they are not a claim that the current suite or binaries
were just tested. To run image-dependent checks:

```powershell
$env:W5200_FIRMWARE='C:\firmware\w5200.bif'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q
```

Without `W5200_FIRMWARE`, LG firmware checks skip; skipped checks are not passes.
See the [repository guide](../../../README.md) for setup, building and the
separate OT firmware variable.

The internal real-time clock (RTC) does not keep the current date and time.
The emulator omits calendar timekeeping to avoid extra runtime overhead.

Holding Clear/C on Home opens the original Voice Memo recording screen on the
verified V309 image. Microphone input and memo audio playback remain unverified.
See [Voice Memo evidence](names.md#voice-memo-initialization). Other limits
include unsupported confirmation-score synthesis and incomplete sampled-wave
sequencing.
Composer uses bounded, guarded score contracts and approximate voices.
Closing the window ends the emulator session and saves phone data.
A firmware trap pauses the phone and displays an orange notice. The same window
can reboot the phone or load a save state. See [session lifecycle](runtime-session.md).
Changing profile addresses alone does not establish compatibility with another
firmware image. Unknown resident services and accesses outside scoped policies
remain diagnostic.

## Evidence index

| Area | Documentation |
| --- | --- |
| Current implementation and validation | [Implementation status](implementation-plan.md), [validation](validation.md) |
| Bootstrap, runtime and RTOS | [BIF header](bootstrap-blocker-analysis.md), [runtime discoveries](runtime-discoveries.md), [native RTOS](native-rtos-discoveries.md), [resident HLE boundary](hle-kernel.md) |
| Display, input and editors | [Controls](controls.md), [static input-capacity findings](native-input-capacity-phase1.md), [direct typing](text-input.md), [Names](names.md), [Converter](converter.md), [language persistence](language-settings.md) |
| Local phone services | [SIM](sim.md), [GPIO](gpio-runtime.md), [local registration](local-network.md), [operator names](local-operator.md), [battery](battery.md), [WAP](wap.md) |
| Sound | [Audio bridge](audio.md), [Composer](composer-audio.md), [ring-tone cleanup](ringtone.md) |
| Storage and timing | [Session lifecycle](runtime-session.md), [NOR evidence](runtime-flash-evidence.md), [performance](performance.md), [game timing](game-timing.md) |
| Original evidence audit | [Inventory](evidence-inventory.md), [machine-readable index](evidence-index.json) |

[All phones](../../README.md) · [Shared emulator](../../shared/README.md).

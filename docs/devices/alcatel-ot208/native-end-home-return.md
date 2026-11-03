# Native End return to the no-SIM Home screen

**CONFIRMED runtime:** the unlocked firmware returns from number entry `*1`
to its native no-SIM Home screen after the already queued short End contact.
The resulting128×128 image shows Dutch “Plaats SIM” with “Opties” and “SOS”.
The native UI callback is code17/kind0/handler`0800DECD`, callback5. Screen
fields `712C6/712C8` become`36E5/36E5`. This is executable native UI evidence;
it is not physical DSP execution, acoustic output or physical-key acceptance.

## Coherent capture and native route

The external run is `runs/native-home-return-20261103-202222` beneath the
OT-208 runtime directory, with the exact unlocked image SHA-256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Its source manifest reports no execution-time source changes and no error.

| Boundary | CPU / device clock | Native state |
| --- | --- | --- |
| Ready hook `0801C642` | `199735092 / 367017885` | Frame31, callbacks5, no-SIM setup guards satisfied |
| Accepted coherent `home-return.ppst`, PC`0801F428` | `199735093 / 367017886` | Frame31, released matrix, key ring5/6 with the existing End-up still queued |
| `home-stable.ppst`,1M further admissions | `200735093 / 435948215` | Frame32, callbacks5, key ring6/6, all contacts released |

The early archive SHA-256 is
`b55d8201d4e2673861d946db7e07161f87db08c9454aa16a3e860ab185356cda`.
The stable archive SHA-256 is
`5b4a1f139b0d2fc8e650700834d67fedd16c95551a9624c42e69056f544c46af`.
The one-million-admission continuation exhausted its requested budget
normally, with no new contacts or callbacks. Eight historical matrix edges
are retained: the boot End pair, Star pair, digit1 pair and final End pair.
“Eight edges” does not mean eight held contacts; none is held.

The [native keypad composition](unlocked-keypad-mapping.md) maps contact6
to driver23 and then UI17. The UI observer verifies the actual handler
against `7132C + 16*code + 4*kind`; it does not dispatch a host callback.
Before execution, row`7143C` contained down`0800DECD`, up0 and long`08052C11`.
The actual short-End callback took the down handler. The null up slot
explains why consuming the queued release adds no sixth callback.

Raw handler `0800DECC` clears ordinary flag`703CC`, calls`08007C8C`, passes
`080BEAA1` through the native helper pointer`4A4BC`, and calls the history
routine`0801F404(0)`. The actual history index`7346` is0 and its first row
at`72640` has screen`36E5` and entry`0801C53D`; the native branch therefore
re-enters the previously evidenced [no-SIM setup](no-sim-standby.md).
Those index/entry values describe the pre-End state. In both resulting Home
archives, native setup has cleared the first history row, set index`FFFF`
and installed Home's new End-down handler`08027B1D`.
Supporting original reference C `sub_DDC0:38789–38798`,
`sub_1F2F8:51493–51543` and `sub_35ACC:73239–73246` corroborate the raw
short-handler/history/cleanup shape. Numeric offsets in that supporting C
are not substituted for the unlocked image's actual addresses.

## Native image and retained compatibility histories

Frame31 was authored at CPU199734075/device367016868 by the native renderer.
Its source is ordinary RAM`59CE0`,32768 bytes,128×128 RGB565 with stride256,
zero control and full source/destination/panel regions. Coordinate bias128
is the existing projection policy; physical panel orientation remains unknown.

Raw pixels, the exported `home.rgb565`, native display canvas and source RAM
have SHA-256
`b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc`.
Decoded RGB888 SHA-256 is
`723ab9a92cf111cb722d0fcadbfd6325f212fef15d115a93cfb06e9ecd21b290`.
The decoded `home.png` and later `last-frame.png` contain those same pixels.
The PNG file SHA-256 is
`cefd4f9c738252fdfede2fe4c11f22c41f4a669d901b9868d8b9de16df2fb3f8`.

The actual fourth programming job, third keytone zero/FF outputs and first
Sleep2 return execute before this End callback. Only the separately selected
third-keytone owner supplies its finite virtual start2 after the real return.
The real return occurs at device366350833/kernel1897 and the iteration1
reply consumer follows at device366350840/kernel1897. The End callback
executes at CPU199070417.
The authored MCU control remains1. The old and current budgets are preserved
as initial1 / first-stop7 / first-tone2 / second-stop7 / second-tone2 /
third-stop7 / third-tone2. The power-output owner records exactly its native
zero and FF; it supplies no power readback or hardware reply.

These finite conventions remain explicitly virtual. The completed GUI
transition does not convert pending AFE/VBI requests into physical completion,
validate DSP timing, produce sound or authorize another playback/stop cycle.

## Regression scope

`tests/test_ot208_native_home_return.py` uses `OT208_HOME_RETURN_RUN` and
`OT208_UNLOCKED_FIRMWARE`. It checks both genuine archives, native callback
and screen fields, raw/RGB/PNG/source-RAM equality, released contacts and
the early5/6 versus stable6/6 queue distinction. It checks exact typed spent
budgets and output proofs, then saves/restores the full stable machine and
compares two no-input256-instruction continuations. No further key is injected.
The suite ran **9 passed, 0 skipped** in39.73s with both genuine archives.
Each restored pair executes exactly256 native instruction admissions; a
genuine intervening timer deadline resumes through the normal scheduler
using only the residual allowance. The resulting full machine states compare
equal, with the same Home pixels, contacts, callbacks and spent budgets.

The shared-window checks are separate headless host-transport tests; they
do not replace the firmware pixels, native callback or coherent archive
evidence above. Firmware, reference C, PNG captures and state archives stay
external. No reference C is compiled, no desktop/cursor/focus/OS-key automation
is used, and the commit pause remains in force.

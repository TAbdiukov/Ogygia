# OT-756 startup optimizations

Open **Emulation** and click a mark or drag the slider under **Optimizations**.
The thumb snaps to one of the four marks. With no saved mode, including a
missing preference file or an empty JSON object, it starts at the third
mark, **Optimized defaults on first startup only**.
With the slider focused, use Left and Right to move between its four stops.
Choose **Apply** or press Enter on the slider to save the selection.
The two every-startup positions show **Yes** and **No** in the same menu
before saving the selection and restarting the phone.
An ordinary reset, SIM restart or new application launch uses the saved mode.

| Position | Behavior |
| --- | --- |
| Original firmware defaults every startup | Restores the original image's values for the settings listed below. |
| No action | Starts the phone without applying a settings policy. |
| Optimized defaults on first startup only | Applies when the committed NOR has no deltas, including new storage and a reset to the image baseline. This is the default. |
| Optimized defaults every startup | Reapplies the optimized settings from the original startup path. |

The selection lives in `%LOCALAPPDATA%\w5200emu\ot756\startup-settings.json`
on Windows. Headless launches use the same preference. Applying settings
requires writable NVRAM. Loading a state resumes its captured guest, including
an armed startup mode if the archive precedes the native settings boundary.
Preferences from the earlier individual checkboxes use the first-startup-only
default until a slider position is applied.

Optimized startup applies these native settings:

- **English** display language and **Latin** input mode.
- **Urban Bridge** (`Urban_Bridge.GIF`) as the Home background. It is a blue
  abstract factory image from Alcatel's picture library. Animated GIF or 3GP
  selections in native media-backed power screens receive the same single-frame
  replacement. Already-static power screens keep their selected artwork.
- **Electric Blue**, the factory theme found in the original filesystem.
- **Screen saver Off** to avoid idle animation. A currently selected animated
  screen saver file is also replaced with Urban Bridge before disabling it.

The terminal prints a **Startup optimization** line for each accepted native
write with the selector and the old and new values. The firmware's normal
storage worker commits those queued writes. Startup skips writes for values that
already match. Removing animation reduces image work on those routes. The boot
progress display reports in steps up to about 70,000 quanta, independently of
the guest clock and work budget.

## Firmware evidence

The supported original image SHA-256 is
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The original GUI callback at `03DF6248` executes after storage initialization
and before the initial GUI language and skin reads. The adapter calls the
original `03B35E70` getter and `03B36050` setter on that GUI task's owned stack,
then resumes the callback. For unknown power media it uses the original file
open/read/close APIs and looks for a second GIF frame or a video file header.
The emulator reads assets from the supplied firmware.

| Record | Original image value | Optimized value |
| --- | --- | --- |
| `602F`, `6073` | `01`, `99` (Russian) | `01`, `05` (English) |
| `607E`, `607F`, `6080` | `00`, `09`, `00` | `01`, `00`, `00` (Latin) |
| `6036`, `603D` | `01`, `800004D2` (Home photo) | `01`, `90A2A208` (Urban Bridge) |
| `6037`, `603A`, `6038`, `603B` | `00`, `90A2A206`, `00`, `90A2A206` (Red Video still) | Replace an active animated media ID with `90A2A208` |
| `6114`, `6115` | `01`, `90AFAF01` (Blind video) | `02`, replacing an active animated media ID with `90A2A208` |
| `608C`, `608E` | `02`, `90A4A417` (Scarlet) | `02`, `90A4A402` (Electric Blue) |

Original values come from the active kind-14 settings journals. The original
reader at `00014F36` selects the nibble marked `1` and indexes the resulting
payload with its original item size. The factory file tables at raw `8B1370`,
`8C24CC` and `9A5450` identify the image, skin and video, respectively.
The Urban Bridge GIF has one frame at 128×160. The alternate factory Color
Stripes animation has six frames and provides a multi-frame parser check.

## Validation

281 focused checks passed using the external supported firmware. They cover
the four modes, the Apply and Yes/No flow, native setting values and access
widths, static and animated factory assets, the 70,000-quanta progress display,
save-state reattachment and NOR persistence mechanics.

A fresh, headless run with the local test SIM and the corrected-clock
16,000-instruction, 32-tick profile reached the source callback at opportunity
4,090. A continuation from the closed state at that native boundary enqueued
seven changed records. The firmware consumed English at `03DF6276` and Electric
Blue at `03E3D03C`. A separate read of the committed NOR resolved all seven new
values, including both Urban Bridge IDs and screen saver Off.

A separate cold run started from a copy of a customized NOR file and selected
original defaults. By opportunity 4,200, the original settings API had accepted
all five changed records for Russian, Cyrillic input, media screen saver and
Scarlet. This run observed queue acceptance. The optimized run above also
verified the committed records.

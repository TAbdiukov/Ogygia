# Change the OT-715 language

From the phone's main screen:

1. **Enter → Down four times → Enter** opens Tools.
2. Click phone **6 → 4** to open Settings → Language. No extra Enter is needed.
3. For English from Chinese S: **Up twice → Enter → Backspace (C)** to save.

**Strongly recommended:** also set **Tools → Settings → Input mode** to
**Latin**. Changing the display language is a separate choice from text input.

Use the clicked phone digits, since the default PC numpad follows phone geometry.
Wait for each screen to finish opening. Other languages can be selected with
Up/Down and Enter; C leaves Language and commits the checked choice.

This route is verified for the supplied image with the local SIM inserted.
Settings is the sixth Tools item and Language the fourth Settings item. Native
availability filtering can change these positions in other configurations.
English is the second entry; the supplied Chinese S setting starts at index 3.

Physical 6 and 4 shortcuts were rechecked on 2026-10-05 by restoring original
Tools and Settings checkpoints without modifying guest RAM or instructions.
Phone 6 changed the original Tools entry list `[19,20,21,22,23,24,109,110]` to
Settings `[25,65,82,83,84,85,86,87,88,89,93,94,95,96]`. Phone 4 executed the
original Language initializer and its committed return, rendering the Language
view with native selected/retained index 3. Native press, release and caller
returns were observed for both digits. The prior fresh-reset persistence run
established Up twice → English → OK → C and saved NOR completion separately.
Ignored captures and machine-readable evidence are under
`artifacts/shared/menu-guides-20261005/shortcut-probe.json`; these continuation
trials establish shortcuts, not a new fresh-reset persistence result.

The Input mode route was checked against the original image on 2026-10-06.
The native Settings cycle includes entry85 (parent24), title resource0255,
action2E, following Dictionary. In the captured SIM-present list above it is
the sixth visible item. Executing the unchanged native English text decoder
`03E53458` with external tag74 data returns `Input mode` for0255 and `Latin`
for0236. The original action switch maps2E to its native group5D. This verifies
the menu name and available wording; no additional numeric shortcut or Input
mode persistence result is claimed. The private decoder evidence is under
`artifacts/devices/alcatel-ot715/language-guide-20261006/input-mode-native-text.json`.

**Phone → Change language** displays these instructions inside the emulator;
it sends no keys or settings to the phone. The bundled guide is kept separately
in [language-guide.json](../../../devices/alcatel-ot715/language-guide.json).
See [native settings and persistence evidence](ot715-native-settings-persistence.md)
for the original menu path, checked selection, C exit and separate saved-NOR boot.

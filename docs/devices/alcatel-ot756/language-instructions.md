# Change the OT-756 language

From Home, tap and release **Enter → 8 → 5 → 2**, waiting for each screen.
This opens **My Settings → More settings… → Languages**. Numbers refer to
phone keys or the main keyboard row; Phone-layout numpad labels differ.

From Russian, **Up twice → Enter → Backspace (C)** applies English. Wait for
the native redraw. For another language, use Up/Down, Enter to mark it, then C
to leave and apply. Display language and text input mode are separate settings.

**Recommended for Latin text:** from Home, **Enter → 8 → 5 → 4** opens
**My Settings → More settings… → Input mode**. Use **Up/Down** to choose
**Latin**, press **Enter** to mark it, then **Backspace (C)** to leave and apply.
Tap and release each digit and wait for its screen; no extra Enter follows the digits.

The numeric route targets the supported standard menu layout. If a customised
layout differs, use the labels **Персонализац. → ПрочиеНастройки → Языки**.
For input mode, the Russian labels are **Режим ввода → Латинский**.
**Phone → Change language** displays these instructions without sending keys.

## Evidence and validation scope

These instructions are derived from the supported original image, not an
OT-715 shortcut. The `630A` menu links join My Settings (item93), More
settings (110) and Languages (112/action91). Original request `(5,110)` later
opens the Languages owner, identifier360; request type110 is not a final
GUI identifier.

The original initializer `03D98546` enumerates the five installed language
resources, sorts their actual byte identifiers and places Automatic first.
`03D986A6` marks the highlighted row. On leaving the view, `03D98666` calls
`03D98632`: an explicit choice writes native settings `602F=1` and `6073`
with the chosen language byte; Automatic writes `602F=0`. Original `03E2230A`
then requests the language reload. The numeric route has original instruction/FSM evidence and observed filtered menu lists: main item93 is ordinal8, More110 is ordinal5, and Languages112 is ordinal2. No extra Enter follows each digit. The numeric route itself has not been rerun natively; native198 separately changes the language with physical navigation.

Four focused host-guide/device-registration checks pass, and the actual host
loader reads the OT-756 guide and its registered evidence path. These are
host-only checks; they do not execute a language change on the phone.

The ignored original-image proof is
`hle-investigation/language-guide-2026-10-24/original-language-proof.json`,
SHA-256 `ef7f8f1a5c8bda6740818fa324d77740d94b3c32273440d6db107770795012e7`.
It records exact code spans, menu resources and language identifiers without
bundling firmware.

Native225 subsequently retires the language writes, and independent187R5
loads only the completed NOR deltas, reads602F=1/6073=5 before matching setters
and renders English Home. See [settings persistence](settings-evidence.md).

The numeric-route proof is
`hle-investigation/language-shortcuts-2026-10-25/original-numeric-route-proof.json`,
SHA256 `3d3d8533b26b8000cab001b3bb12e24ba9e50aaa9e8e1d19c8e251bd2f2f9f26`.

**CONFIRMED — original binary/resources and prior native menu list:** Input
mode is item114 under More settings110, the fourth entry in the recorded
standard list. Action110 has title938 (`Input mode`) and dispatches group5D.
The original initializer `03D962C2` uses that title; renderer `03D96192` reads
the labels at `03DF2F68`, whose Latin entry has title817 and native mode0.
Availability filtering can change its displayed position, so choose Latin by
label. Original `03D963AC` marks the choice; teardown `03D9638E` calls commit
`03D96322`, whose Latin branch writes native settings `607E=1`, `607F=0` and
`6080=0`. This verifies the instructions statically; no new native input-mode
selection or persistence run is claimed.

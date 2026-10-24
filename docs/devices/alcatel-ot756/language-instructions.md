# Change the OT-756 language

From the phone's main screen, press **Enter**, then open **My Settings →
More settings… → Languages**. In the supplied Russian interface these are
**Персонализац. → ПрочиеНастройки → Языки**. Select the menu labels rather
than assuming a numbered shortcut; native availability and the retained menu
selection can affect navigation. Wait for each screen.

Use **Up/Down** to highlight the desired language, then **Enter** to mark it.
From the supplied Russian choice, **Up twice → Enter** marks English.
**Backspace (C)** leaves Languages and applies the checked choice. Allow the
original firmware to finish reloading and drawing its text.

The supported image contains Automatic, English, German, Russian, Ukrainian
and Bulgarian choices, in that native list order. Automatic follows the
firmware's own language-selection logic. Display language and text input mode
are separate settings.

**Phone → Change language** shows these instructions inside the emulator. It
sends no input or settings to the phone. The model-owned instructions are in
[language-guide.json](../../../devices/alcatel-ot756/language-guide.json).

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
then requests the language reload. The UI instructions and list order have
static binary/resource evidence; a physical language-change run has not yet
been performed.

Four focused host-guide/device-registration checks pass, and the actual host
loader reads the OT-756 guide and its registered evidence path. These are
host-only checks; they do not execute a language change on the phone.

The ignored original-image proof is
`hle-investigation/language-guide-2026-10-24/original-language-proof.json`,
SHA-256 `ef7f8f1a5c8bda6740818fa324d77740d94b3c32273440d6db107770795012e7`.
It records exact code spans, menu resources and language identifiers without
bundling firmware.

A checkmark, native setter return or immediate reload does not prove durable
storage. Future persistence acceptance must join the chosen `6073` value to
its native queue and committed NOR record, then boot a separate constructor
from that NOR alone and observe the language again. No cold-restart language
retention or settings-persistence pass is claimed; see the
[native settings acceptance requirements](settings-evidence.md).

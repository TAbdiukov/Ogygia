# Optional host text input

Enable **Emulation > Direct typing** to type printable characters in the
phone window. This option is disabled by default. The ordinary physical
handset bindings continue to work. A shifted W produces `W`, an unshifted W
produces `w`, and the active host keyboard layout determines text. The menu's
scale editor consumes its own typing. Console text belongs to the AT console.
The shared host preference `allow_any_input=true` enables the same original
producer at startup; a host file or override takes precedence over LG's existing
`input.allow_any` setting. The shared toggle is available to every phone, while
each machine must supply its own evidenced character adapter. To enable it
on launch, use `--host-set allow_any_input=true` or the LG model setting
`--set input.allow_any=true`.

Characters go to the original firmware; a field can ignore or reject characters
that are inappropriate there. The tested SMS compose screen accepts `WwЖé!`.
This does not add a font to the phone: a separate `中` probe reached the editor
but displayed its original missing-glyph box. Characters outside the firmware's
single-u16 range, surrogates, controls/nonprinting characters, and the reserved
`0x2100..0x2214` command range are reported as unsupported and never injected.
Unmapped nontext function/modifier keys have no evidenced handset meaning and
are not assigned invented matrix codes. Existing Enter/arrows/Backspace and
other documented phone controls retain their native mappings.

## Original semantic character mechanism

The original physical producer `sub_4C678` emits task 64 event `0x1A01` with a
handset matrix code. `sub_1BFCA4` truncates that code to eight bits and indexes a
keymap. Passing ASCII 87 there is **not** a way to type W.

The original input method instead calls `sub_1BF080(u16 character, u8 action)`.
It allocates a four-byte semantic event `0x2309`, writes the character and action,
appends it to the original GUI-local queue using `sub_27F9C`, updates the
original resource notification, and sends the original task 72 notification.
Committed text uses action 1, once per character. The original simple text
widget `sub_130004` distinguishes characters from commands using the reserved
range above and invokes its own insertion/replacement routines. The SMS editor
also consumes the semantic event through its original handlers.

The emulator invokes this evidenced producer only at the entry to original
GUI dispatch `sub_1428C0`, on task 64's own safe native stack, after matching
instruction signatures. A pending native layout/input-method transition delays
injection. The callback saves the complete CPU context and restores it only
on the same TCB and stack pointer. A timer callback suspended on a different
TCB keeps its independent saved context. Calls from another task, a native
critical section, HLE scheduling, or the middle of a GUI operation are deferred.
The host does not edit text buffers, widgets, glyphs, or firmware instructions.
The queue is bounded at 256 characters; disabling the option cancels text that
has not entered the guest and lets an active original callback return normally.

The snapshot `text_input` records queued/completed/rejected/cancelled counts.
Completion means the original character producer returned successfully; it
alone is not proof that the current widget accepted or displayed that character.

## Runtime regression

`scripts/validate_text_input.py FIRMWARE --output DIRECTORY` loads the shared
`allow_any_input=true` host preference, boots a fresh isolated NVRAM image
with the local SIM, and navigates through original Menu,
Messages, Write using simulated SDL phone-key events, and types W through
SDL KEYDOWN/TEXTINPUT/KEYUP in the actual Pygame window path. It checks original
semantic delivery in order, a changed firmware frame, and the original six
navigation callbacks; text produces no fabricated physical-key callbacks.
Before typing, it disables the live setting and verifies that an SDL W produces
no new semantic events, queued text, or physical callbacks over at least five
guest timer ticks. It then enables the live setting and exercises case,
Cyrillic, an accented letter and punctuation. `--start-disabled` uses the
shared `allow_any_input=false` startup preference and checks the same mapped
navigation and live-enable route.

The script saves the original blank editor, W frame, final sample frame, host
window and validation JSON. `tests/test_text_input_firmware.py` runs it when
`W5200_FIRMWARE` supplies an external image, covering both startup settings;
otherwise it explicitly skips. A skip is not a pass.
Simulated SDL events do not claim a person pressed a physical keyboard.

The 2026-10-21 recheck used emulator revision `b04180d` with the validator
changes above and external `W5200P16_7_V309_040827.bif`, SHA-256
`a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed`.
Both fresh native SMS editor runs passed (**2 passed in 36.17 seconds**).
The enabled-start run completed in 13.64 seconds and the disabled-start run
in 20.88 seconds. Each retained six native navigation callbacks, ignored W
while disabled, then delivered all five `WwЖé!` characters in order after
live enabling; the final original LCD captures were visually checked. The
disabled probes left the three existing navigation semantic events unchanged
and added no text or physical callbacks. The first wrapper run incorrectly
expected zero preexisting navigation semantic events and failed that assertion
in both cases, although both native runs completed; the corrected assertion
checks that disabled input adds none. The clean rerun above passed.
The related host/text/config/control checks passed **260 tests**. Local
captures and reports are retained under
`artifacts/devices/lg-w5200/allow-any-recheck/firmware-rerun/` and remain
ignored. This checks direct typing in the original SMS editor; widgets still
decide which characters they accept.

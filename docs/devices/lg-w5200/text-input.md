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

`scripts/validate_text_input.py FIRMWARE --output DIRECTORY` boots a fresh
isolated NVRAM image with the local SIM, navigates through original Menu,
Messages, Write using simulated SDL phone-key events, and types W through
SDL KEYDOWN/TEXTINPUT/KEYUP in the actual Pygame window path. It checks original
semantic delivery in order, a changed firmware frame, and the original six
navigation callbacks; text produces no fabricated physical-key callbacks.
It then exercises case, Cyrillic, an accented letter and punctuation.

The script saves the original blank editor, W frame, final sample frame, host
window and validation JSON. `tests/test_text_input_firmware.py` runs it when
`W5200_FIRMWARE` supplies an external image; otherwise it explicitly skips. A skip is not a pass.
Simulated SDL events do not claim a person pressed a physical keyboard.

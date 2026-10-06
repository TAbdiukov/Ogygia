# OT-715 direct typing

**Emulation → Direct typing** enables committed host keyboard text in the
phone's focused native edit field. It is off by default. The existing
`allow_any_input` host setting and `input.allow_any` UI identifier remain
unchanged; **Direct typing** replaces the ambiguous **Allow any input** caption
on both phones. LG retains its existing native character-queue implementation.

Main keyboard letters, punctuation and digits supply text through SDL's
committed `TEXTINPUT` events. The numpad still operates phone digits, including
the Phone/Original arrangement. Enter/OK, Backspace/C, arrows and mouse keypad
buttons remain physical contacts. There is no host interpretation of a typed
service code. Open an editor first; typing at Home is rejected with a notice.

## Native evidence

The supported external image is 6 MiB with SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Addresses below are physical executable addresses, checked against original
instructions rather than the decompiler's lost pointer/base additions.

- `03DC1E16` binds the controller record at `03098888 + 24*controller`.
  The active controller byte is `030989A1`; widget root/header/context/state
  are `030989A4/A8/AC/B0`. `030989A8` is not the widget root.
- `03DC21F4` selects original widget callbacks from the view descriptor at
  `03DF8F60 + 4*view`, group/range/visibility tables and the type table.
  Type zero is a text widget. Its offset comes from `03DF623C + 2*widget`.
- `03E0EBCC` tests focus bit 2 at text-record `+44`. Original text pointer,
  encoded length and allocation capacity are at `+48/+4C/+4E`.
  Read-only discovery rejects stale bindings, ambiguous focus, invalid
  allocations and hidden widgets; it does not assume every editor is widget101.
- `03E0D138(widget)` commits the current provisional range to its cursor.
  `03E0EDD0(widget, byte_count, bytes)` inserts original encoded characters,
  calls `03E0DE48` for accepted characters, recalculates layout and marks dirty.
  The second commit keeps later physical multi-tap input from replacing host
  text. Original `03DC2728` draws the dirty view and commits the LCD.
- A string beginning with `80` contains big-endian u16 character pairs.
  This preserves typed case and punctuation without misusing the separate
  legacy single-byte/GSM conversion. Printable BMP input is accepted; original
  fonts may lack a glyph. Controls, surrogates and non-BMP input are rejected.
- Native `03E00B5C` writes the input-engine mode to header byte zero.
  `03DF10CE` selects its table row; `03DF1232` produces single-byte packets
  for numeric key tables. The adapter derives those tables' character repertoire
  and retains ASCII bytes for original phone-number consumers, including mode7
  SMS-center view `A5`. Widget field `+34`
  is not a general numeric filter: original initialization sets it to2 even
  for other text widgets. It must not be used to guess numeric restrictions.
- That header interpretation belongs to basic editor group5. The default
  Chinese SMS screen is custom group9/view `180`, widget204. Its header has a
  different layout: byte zero is zero without making the field numeric.
  Original `03E0EDD0` accepts wide characters there too. Applying the basic
  layout to every view incorrectly restricted this real text editor to digits;
  discovery now keeps the two header contracts separate.
- Cancelling Chinese composition changes widget `+34` from6 to2 after the
  physical C event, while its owner, allocation, text and cursor stay intact.
  This visual/editing style is observed but excluded from logical target
  identity. View, input-mode and allocation changes still reject stale typing.

## Browser EnterAddress toolkit

The browser's Right context menu **EnterAddress** uses a separate UTF-8 toolkit.
The generic Home controller remains bound underneath it, so the original generic
widget tables cannot discover this actual address box. The basic Internet menu's
EnterAddress editor is a different, already-supported generic view. Discovery
now recognizes the browser field through its own original focus and heap APIs,
without relaxing the generic editor guards.

- Original `03EA7BF6` reads the focused toolkit record from `030D2F10+C4`
  using the signed index at `+BA` and count at `+B8`; the records are eight
  bytes. Type2 dispatch in `03EACA22` reaches text class `03ED5CA4`.
  Discovery also retains the observed toolkit ROM marker at `+48` (`03EC9F2C`,
  the browser version string); this marker alone is not the dialog owner.
- Original `03E7F72A` resolves a u16 handle through the heap base/size at
  `030D233C/40`: the slot's u16 quarterword offset locates an eight-byte
  allocation header. Discovery checks bounds, allocated type, owning handle,
  header/data sizes, focused class, enabled/insert/read-only state, maximum
  characters, terminated UTF-8 and cursor boundaries. Generic overlays and
  inactive, unfocused, read-only or incompatible toolkit records are excluded.
- The text record holds its buffer handle at `+0`, UTF-8 byte cursor at `+2`,
  character count at `+4`, capacity at `+52` and maximum characters at `+54`.
  Native allocation growth can relocate the buffer while keeping its logical
  handle. Target identity therefore follows those handles and the toolkit/focus
  owner, while rediscovering the current allocation before each call.
- `03E7FE7E/03E7FF94` increment/decrement allocation lock bits `[6:4]` while
  preserving the other header bits. Both return zero unconditionally, including
  an unresolved handle; that return is not a success flag. The adapter validates
  the allocation before calling them and verifies its owner on return. Because
  those bits wrap modulo8, a preexisting depth7 waits without consuming the
  queued character; the host never turns a saturated pinned allocation into an
  unpinned one. Depth6 can acquire depth7 and then release it normally.
- Original `03EABC10` validates a committed character event whose word contains
  packed big-endian UTF-8 bytes. `03EAD7B6` inserts the terminated UTF-8 string
  at the original cursor, grows storage and updates the native character count;
  its fifth stack argument is the field's native insert mode. `03EAD6A2` then
  advances the cursor by one Unicode character. Directly invoking the higher
  `03EAE09C` event callback would reopen this image's Chinese composition UI;
  the host committed-text adapter uses the lower original insertion API.
- `03E7A916(3,0,0)` marks the browser for redraw. The adapter calls original
  timer API `03EA37B8` once per drained batch with delay1 and original
  no-argument layout callback `03EA82FD`. This preserves the original bounded
  timer list and wakes the native WAP worker, which recalculates layout, draws
  and submits the LCD on its own stack. Both layout's font measurements and
  full browser drawing are too deep for the interrupted DSP worker's stack;
  the adapter schedules them on the original 7,000-byte WAP worker stack.
- The original timer list at `030D2DDC` has fifteen slots; `03EA37B8` returns
  zero when full. A full list waits before consuming a queued character.
  Redraw is published only after a nonzero native timer ID. An unexpected zero
  restores the CPU/frame and retries only refresh, without repeating inserted
  text. That continuation survives disabling typing, blocks save until finished
  and is discarded on native owner replacement. Three retries bound unexpected
  booking failures; exhausted retries report `refresh_failed` and native
  result3 rather than fabricating successful layout.

This remains opt-in host compatibility input. Only the eight-byte call argument
frame is written by the host; UTF-8 text, allocation metadata, cursor, layout,
timers and rendering are produced by original firmware routines. The toolkit
path requires a conservative 512-byte downward stack reserve. It retains the
native field's character limit and the shared queue/cancellation and complete
CPU/task/gate/frame restoration contracts.

## Compatibility boundary and lifecycle

This is an explicit, opt-in **host input compatibility adapter**, not a
discovered physical keyboard or a native RTOS input-message producer. It calls
the original insertion and rendering routines; the host never writes the
text allocation, widget state, RTOS records, framebuffer or firmware.

The bridge waits for a verified native kernel wait in Thumb/SVC, with controller
gate depth1, no unfinished MMIO/IRQ/frame transaction and the current observed
native task's own stack. The original DSP snapshot loop at `544A..544E`
(`LDRH; LSRS; BEQ`, bytes `1989CD0BFCD0`) supplies this boundary even when
power-command2 is not used. A low SVC-stack poll can be inside an interrupt;
it is deliberately excluded. A conservative downward stack reserve protects
native calls; it is a host guard, not a claim about hardware stack sizes.

For generic editors, four ordinary CPU calls execute commit, insertion, commit
and view redraw. The browser toolkit uses the separate original API sequence
described above.
The bridge supplies an eight-byte argument frame below SP, validates original
code, editor/allocation identity, return SP/TCB and controller-gate balance,
then restores that frame and the complete interrupted CPU context. Normal
CPU work accounting, device clocks and IRQ arbitration continue. No readiness
flags, fabricated wake messages, firmware branches or clock multipliers change.

Typing is bounded to256 queued characters. Native capacity rejection is
reported separately from completion of the callback. Changing view, input mode
or allocation owner discards stale queued characters. Native toolkit buffer
growth retains its logical owner. Switching the option releases
held keyboard contacts; reset/load clears host typing. A save discards queued
host keystrokes and refuses an active native callback until it finishes.
Completed native text is ordinary saved RAM. The host bridge and hook handles
are rebuilt rather than serialized; existing compatible OT archives remain
loadable.

## Reproduction and validation

`scripts/validate_ot715_text_input.py` uses an external firmware and either a
fresh native keypad route or an explicitly supplied editor checkpoint. It
records native encoded bytes, cursor, task/CPU/gate restoration, physical-key
mixing, save/load and protected image/NOR hashes. Checkpoint runs test the
editor path and do not independently prove earlier boot initialization.

For example, from the repository:

```powershell
.\.venv\Scripts\python.exe scripts\validate_ot715_text_input.py --firmware C:\firmware\ot715.dat --output artifacts\devices\alcatel-ot715\typing-fresh --modes deterministic
```

To repeat a captured editor without booting again, add `--checkpoint` with an
empty original text-editor archive; `--numeric-checkpoint` verifies the original
SMS-center Validate/getter route, and `--sdl-window` exercises actual committed
SDL text plus main-row digit suppression through the shared window.

Native C handling is deferred until its original release/semantic-event path
finishes. The validator waits for that actual buffer mutation; generic keypad
release alone does not prove deletion. Right can insert a native word separator.
Queued text is intentionally cancelled if the view is replaced. A fresh entry
can pass briefly through basic SMS view `AC` before opening the custom `180`
editor; the fresh validator must wait for the original transition to finish.

Private evidence belongs under
`artifacts/devices/alcatel-ot715/direct-typing-20261006/`; shared tests and
packaging results belong under `artifacts/shared/direct-typing-20261006/`.
Firmware, checkpoints, user data and screenshots are not committed.

Focused component tests cover native target discovery, unsafe/nested wait
rejection, encoded arguments, callback restoration, queue limits, stale targets,
native full-field refusal, option routing and save-state ownership. Native
runtime and final package results are recorded with the implementation commit.

Final native validation on 2026-10-06 used the current source hashes and original
image above. `production-validator-8` passed deterministic and realtime editor
trials, the numeric SMS-center Validate/getter path, and actual SDL input.
`production-Chinese-validator-3` passed the custom Chinese editor and SDL paths,
including typing after its composition-style transition. `production-fresh-reset-3`
started at PC/time/work zero with pristine NOR, navigated physically to the
Chinese editor, and passed typing, C deletion, Right, Chinese composition/C,
retyping, full CPU/task/gate/frame restoration and new typing after save/load.
The mixed-input result was `Hello @[]{} X`; the separate restored original
buffer accepted `Z` as `Hello @[]{}éZ`. SDL `Hi 23é` reached the original field
without duplicating a main-row digit contact. Protected NOR and the external
firmware remained unchanged. These are text-path checks, not new claims about
game, radio or complete sound coverage.

The final focused test run passed **282 tests in 103.45 seconds**, with both external
firmware paths configured and no skips. It covered both phones' host input,
OT target/callback guards, shared save states, reset/SIM lifecycle, protected
OT code restoration and LG's original SMS SDL/Unicode route. This was a focused
selection, not the complete repository suite.

WAP validation on 2026-10-07 used the same external image and current native
resource layout. Private `wap-typing-20261006/final-fresh-2` reached the browser
address field from a real reset with a SIM using Home OK, Up, Internet, Homepage,
Right, three Down contacts and EnterAddress. After finalizing the host guards,
`final-resumed-5` resumed that empty native editor and passed UTF-8 insertion of
`http://Example.org/LongPath?A=2&b=é`, visible wrapped native rendering, original
buffer growth from32 to95 capacity with unchanged logical handles, physical Left
across the two-byte `é`, and host insertion at that original cursor. The mixed
result was `http://Example.org/LongPath?A=2&b=Xé`; save/load retained it and new
typing produced `http://Example.org/LongPath?A=2&b=XZé` without replaying keys.

All29 original-run characters and the new restored character preserved the
complete CPU banks, current task, IRQ gate and argument frame. Every borrowed
phase stayed within the observed DSP allocation: minimum SP `03071104`, base
`03070F98`. Layout ran on original WAP task `17A0`; its measured font-layout
minimum SP was `0307BBFC`, above that task's `0307A418` base. Native drawing
followed the layout return and submitted LCD writes. Protected NOR and the
external firmware remained unchanged. The focused target/bridge selection passed
**126 tests**; the full regression suite was intentionally not run for this
follow-up. These checks establish local editing and rendering, not a WAP network
connection or completion of the browser's unrelated connection prompts.

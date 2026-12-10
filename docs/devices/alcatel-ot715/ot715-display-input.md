# OT-715 display and input evidence

The supplied raw 6 MiB image is authoritative. Addresses below are canonical
firmware virtual addresses (file offset plus `0x03000000`) unless stated
otherwise. No firmware or decompiler content is shipped with these backends.

## Graphics: an important handoff correction

The handoff labels `0x55430000` as a confirmed framebuffer address. Inspection
of the actual clear loop contradicts that fixed-address interpretation:

| Address | Original machine behavior |
| --- | --- |
| `0x03534212` | Loads R4 from literal `0x03534424`, whose value is `0x030DA06C` |
| `0x03534218` | Passes R4, the address of the framebuffer pointer, in R0 |
| `0x0353421A` | Calls allocation wrapper `0x03534710` with R1 = 8000 |
| `0x03534710` | Moves output-pointer address to R2 and calls `0x03511586` |
| `0x035115F0..F2` | Reloads saved R2 and writes the allocated pointer through it |
| `0x0353423C..3E` | Builds the clear count `0x41 << 6`, exactly 4160 bytes |
| `0x0353424E` | `LDR r2,[r4]` loads the live framebuffer pointer |
| `0x03534250` | `STRB r1,[r2,r0]` clears the pointed-to surface to `0xFF` |

The decompiler propagated the initial value `0x55430000` from the data image at
`0x030DA06C` into later expressions. The actual code dereferences a mutable
pointer. The allocated size 8000 also must not be confused with the 4160-byte
clear size. **CONFIRMED:** dynamic pointer and clear size. **UNKNOWN:** the
runtime allocation address and whether this particular graphics surface is the
normal whole-phone GUI rather than an application surface.

`OT715Display` therefore supports `bind_surface(address)` and
`refresh_surface()`, which follows `u32[0x030DA06C]` only into existing readable,
writable mapped memory. It does not allocate guest RAM or patch guest pointers.
The old `0x55430000` candidate is retained as a configurable observation address,
with no claim that it is an LCD register or actual scanout. Calling
`refresh_surface()` once per CPU quantum can miss the first individual store
before attachment; it marks the new region dirty for capture but does not invent
a firmware-write milestone. Subsequent writes use an address-filtered hook.

**CONFIRMED:** the original graphics code has packed two-bit operations,
40-byte row increments, and a 104-row byte-swap helper (`0x03534994`).
**STRONG INFERENCE:** 160 × 104 diagnostic presentation. Byte-swapping a word before and
after applying right-shifted graphics masks (`0x03534A7A`) supports MSB-first
pixel groups; the initial backend uses that interpretation but exposes bit
order and palette. The optical palette and final transfer/orientation remain
**UNKNOWN**. Four grayscale levels are diagnostic, not measured LCD levels.
Original physical `0x03F3371C` copies 38 bytes for each of 100 rows into this
buffer with a 40-byte destination stride. Since 150 two-bit pixels occupy 38
bytes, the surface may be a padded, rotated 150 × 100 view of the 100 × 150
panel below. This is **STRONG INFERENCE**, not proof of the final transfer
transform. The observer retains its 160 × 104 storage geometry and dynamic
pointer; it does not classify the buffer as unrelated to the normal GUI.

The backend reuses `phoneemu.display` for packed-pixel decoding, PNG/raw captures,
hashes and frame metadata. Capture is explicit after a guest slice so it never
reads a partially committed store from a pre-write hook. Dirty rows and store
counts are observable under the `framebuffer` trace category. It renders only
bytes written by guest execution or an explicit diagnostic test.

## Main GUI allocation and direct observation

The main GUI has a separately confirmed 100 × 150 surface. Addresses in this
section use the physical executable alias (`file offset + 0x03A00000`). Original
`0x03DF011C` submits handle `0x030AB090` to `0x03C36826`; handle bytes `00 01`
select descriptor zero at `0x03093078`, with descriptor stride `0x54`.
The descriptor contains its allocated pointer at `+0`, width/height at `+8/+9`,
format bytes `00 01` at `+10/+11`, origin at `+12/+13`, owner at `+0x40`, active
state at `+0x44`, and rotation at `+0x51`. Descriptor-zero ownership matches
`u16[0x030931D4]` in the original allocation path. These fields are **CONFIRMED**
by raw instructions and the captured native descriptor, rather than decompiler
constant propagation.

Original allocator caller `0x03C3642C..0x03C36474` requests and clears:

```text
2 * width * ceil((height + ((origin_y + 2) & 7)) / 8) bytes
```

For the observed width 100, height 150, and origin (0,0), this is exactly 3,800
bytes. Original pixel writer `0x03C3121E..0x03C31284` selects a little-endian
halfword at `2 * ((y >> 3) * width + x)` and replaces the pair at shift
`14 - 2 * (y & 7)`. Drawing `0x03C353BC` and submission `0x03C361BA` add the
origin-dependent hidden-row offset. Visible (x,y) therefore uses halfword
`((y + 2) >> 3) * 100 + x`, most significant pair first. The first two physical
rows are hidden. This format and extent are **CONFIRMED**; the optical palette
remains **UNKNOWN**.

`refresh_surface()` follows this live descriptor only for the exact supported
external image, matching live allocator/drawing/pixel/submission code. It also
requires the original main handle, owner agreement, active state, evidenced
geometry/format/origin/rotation, aligned pointer, and the full extent inside
initialized RAM (`0x03000000..0x03200000`) with readable/writable backing. A NOR
mapping's backend write permission cannot make it a GUI allocation. Unsupported,
uninitialized, freed, or changed descriptors are ignored or release observation;
they never stop or modify the firmware. Capture revalidates ownership even when
called during trap cleanup before the next normal pointer refresh.

The observer follows allocations; `0x030200D8` is one runtime result, not a
hardcoded framebuffer. Binding may capture an already initialized blank buffer,
but only an observed bounded guest store earns `MILESTONE_FIRST_FRAMEBUFFER_WRITE`.
Descriptor metadata writes, host writes, binding, and uniform frames do not earn
`MILESTONE_RECOGNIZABLE_FRAME`. Per-quantum binding can miss stores performed
before the allocation is observed; it does not retrospectively invent them.

Host captures normalize the 3,800 native bytes into 3,750 bytes of row-major
packed two-bit pixels. The existing capture format/metadata describes these
normalized bytes; the OT snapshot separately reports `gui_native_bytes`,
`gui_top_padding`, descriptor/pointer, bindings, and actual observed store count.
Source priority is observed LCD GRAM, then the validated main GUI surface, then
the existing 160 × 104 candidate. Following a game allocation cannot overwrite
the selected main GUI or controller capture. Both RAM observers remain distinct,
and actual LCD transfers retain final display precedence. No drawing HLE or
guest memory changes are involved.

A full reset with this observer reaches 3,800 native GUI RAM stores and a
complete 15,000-pixel LCD update. Both sources produce normalized SHA256
`a60bb0878a2f243bd3ac9e87effdeb479151e95e767e94bd4a5131e931999707`.
Both inspected captures are blank white. This confirms the direct observation
boundary against the original LCD transfer, but does not establish recognizable
UI or input navigation.

Validation in `test_ot715_gui_surface.py` executes the external original
allocation-size calculation, format-context constructor, and pixel writer with
both hook backends. It checks hidden rows, byte/pair order, first/last pixels,
unchanged neighboring RAM and firmware bytes, cached repeated native stores,
owner/free/code/geometry rejection, capture-time invalidation, overlapping
out-of-bounds stores, source priority, rebinding, and hook cleanup. Without
`OT715_FIRMWARE` the native fixtures skip; the complete synthetic format test
still runs. A pre-drawing runtime capture at tick 7293 contained 3,800 zero bytes,
so it is evidence of allocation, not a recognizable frame.

## Host capture optimization

Equal LCD pixels no longer mark the host display dirty. The original firmware
store still reaches `LCDWriteBus`: command/data history, GRAM, masks, cursor
advancement, write counters and observed-pixel coverage remain intact. The
first visible write still selects the LCD source and captures it, even if its
value is zero. Subsequent identical pixels do not request another capture;
changed pixels dirty only their affected rows. This is an observer optimization,
not a skipped guest transaction or a new hardware behavior.

For direct main-GUI capture, ownership, live code, geometry and mapped RAM
are validated as before. Exact native bytes, the owned descriptor and the host
screen descriptor identify a cached normalization. An identical validated
buffer reuses its row-major bytes while preserving shared capture counters,
metadata and trace records. Pointer, owner, palette, source and mapping changes
invalidate or change the cache key. Save states exclude these host caches and
rebuild them from restored guest memory.

The focused regression module `test_ot715_display_capture_cache.py` checks
equal stores, single-bit masks, cursor/history preservation, first-zero source
selection, changed rows, ownership release, remapping and complete save/load.
LG and shared display decoding are unchanged. Performance results belong to
the [timing investigation](ot715-ringtone-pacing.md); removing this overhead
does not establish LCD work as the main cause of slow host execution.

## LCD command/data bus

`LCDWriteBus` accepts original writes at command port `0x02800000` and data
port `0x02880000`. These are distinct from the RAM surface above. The selected
driver descriptor at physical `0x03CF13A8` has a port-table pointer at `+0x54`
to `0x03CF13A0`; its two words are the command and data addresses. Its transfer
callback at `+0x44` is Thumb `0x03CF1268`. **CONFIRMED:** that callback uses
`LDRH` from the source, then two `STRB` stores to the same destination, high
byte first (`0x03CF1272`, `0x03CF127A`). The count is source halfwords, not MMIO
transactions. Original helper `0x03CF03EC` uses the same transfer order.

An alternative original helper at `0x03CF03BC` performs one `STRH` per source
halfword (`0x03CF03E0`), optionally swapping its value according to byte
`0x0307DF8C`. Both byte and halfword stores are therefore preserved with their
architectural width. Only the exact two addresses are accepted. The host maps
one backend page per port; the remaining bytes are rejected padding, not an
inferred controller aperture or alias. No additional address remap is known.

The bus retains every raw transfer and decodes register words only after
`attach_display(display, selected_panel=...)` reports the selected descriptor
`0x03CF13A8`. The machine supplies `u32[0x030005B0]`. The nearby alternative
descriptor at `0x03CF1340` shares the same ports and has a different byte
protocol: original `0x03CF056A` sends single-byte commands `0x15` and `0x75`.
That protocol remains a raw sink. In the selected driver, two byte stores
form a high-byte-first word; a halfword store preserves its actual bus value.
Interrupting an incomplete word traps instead of guessing framing.

**UNKNOWN:** electrical controller identity, refresh timing, readback/status
protocol and optical effects of initialization/control commands.
Reads always trap, even following a write. No ready value or device ID is
manufactured. The sink is a documented write-only peripheral approximation,
not a replacement of original panel initialization or graphics code.

`lcd` traces sample the first eight and subsequent power-of-two transfer counts
for each port; `lcd_bytes` explicitly enables every transfer. Snapshots retain
the last 64 transactions, width/byte totals and a digest of address/width/value
records. Snapshots also expose selected descriptor, last command, shadowed
registers, current GRAM cursor and observed word counts. Shadows are host
diagnostics and do not create guest-readable registers.

### Original controller RAM writes

The selected descriptor's bytes at `+0x58` and `+0x59` are **CONFIRMED**
100 × 150 drawing bounds: original physical `0x03C1AD20` rejects a rectangle
whose last X or Y reaches those values. Original `0x03FE9012` validates cursor
coordinates against the same fields; `0x03FE9244` exports them as display
information. Thus these are more than unexplained table constants.

Original physical `0x03CF01A4` programs command `0x11` with:

```text
address = ((99 - x) << 5) + 18 - ((y + 2) >> 3)
```

It programs command `0x10` with two-bit groups before the requested first Y
and after the requested last Y set. Original `0x03CF040E` then selects command
`0x12`; original transfer `0x03CF1268` writes the source halfwords. Each word
therefore represents eight vertical two-bit pixels, most significant pair
first, with a two-pixel offset before visible Y=0. The host observer applies
the mask as preserved bits and decodes the other pairs into the 100 × 150
image. **CONFIRMED:** original address/mask calculations and transfer bytes.
**STRONG INFERENCE:** the physical mask preserves bits and each consecutive
word advances X by one, decrementing the address by 32. The native contiguous
one-row `0x03C1AD20` path sends width source words, then advances its cached
logical X by that width, supporting the bounded cursor behavior. Tests execute
that actual path and the original edge-mask function.

Original initialization `0x03CEFD7C` with the current zero configuration writes
register 5 = 4. Only this observed cursor mode is decoded. GRAM requires prior
original mask/address writes; unsupported modes, missing setup or a cursor
outside the evidenced 100 columns and 19 vertical word groups trap. No wrap
past the final column is invented. Other original register writes are simply
shadowed, without guessed power, contrast or timing effects.

`OT715Display` switches its main capture to the controller image only after a
visible, unmasked original GRAM store. It retains the dynamic RAM observer as
an alternate source and continues following its allocation pointer, without
letting later RAM activity overwrite the active controller capture. The OT
window resizes to the actual captured frame. Controller snapshots record how
many pixels have received writes. Unwritten pixels start at diagnostic zero;
this is not a claim about hardware power-on GRAM and is never guest-readable.
Metadata identifies the source address as the write port, not a readable RAM
framebuffer. The optical four-level palette remains uncalibrated.

This is a display peripheral observation boundary. Original firmware still
executes panel initialization, drawing, mask calculation and source transfers.
No UI or application drawing HLE is involved.

## OT-715 Blue palette verification

Alcatel's user manual documents four gray levels for its Picture Maker.
Independent launch coverage identifies a blue backlight on the 100 × 150
display, and a period hands-on review describes the light as dark blue.
[Alcatel user manual, p. 53](https://manualzz.com/doc/6934644/alcatel-lucent-ot-715-owner-manual) ·
[Redes&Telecom](https://www.redestelecom.es/comunicaciones/alcatel-muestra-su-nuevo-one-touch-715/) ·
[Mobile-review](https://mobile-review.com/review/alcatel-715.shtml)

A headless deterministic run with a fresh NOR overlay and the local test SIM
used the supported external BF51 image (SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`).
A 100 × 150 frame from native LCD GRAM was captured at quantum 3,749. Its
3,750-byte normalized framebuffer SHA-256 was
`d55ef02e12b6974cf736e859e01150a875c6805a446e9672b696cb2eb07df558`.
The shared window and its PNG screenshot mapped all four grayscale levels
to the following RGB values:

| Decoded grayscale | Pixels in the native frame | OT-715 Blue |
| --- | ---: | --- |
| 0 | 1,318 | `#111842` |
| 85 | 3,417 | `#32457C` |
| 170 | 3,306 | `#5472B5` |
| 255 | 6,959 | `#759FEF` |

The rendering check compared the rendered pixel positions with the firmware
frame, checked the four color counts in the native-resolution screenshot,
and verified the original grayscale frame. The source descriptions support
the preset's blue appearance. Exact panel chromaticity and contrast remain
unmeasured. [Shared palette settings](../../shared/screen-palettes.md)

## Key matrix and IRQ

Original Thumb `0x0320A656` writes halfwords to `0x06000824` and reads halfwords
from `0x06000820`. It masks seven sense bits with `0x7F` and scans drive indices
3, 2, 1, 0. The drive table at `0x03C46F79` (canonical `0x03246F79`) is
`1E, 1D, 1B, 17, 0F`. These are five active-low drive selections. The lookup
code at `0x0320A8FA..906` reads a logical code indexed by `sense * 5 + drive`
from `0x03C46F7E`.

The 25-byte table describes five logical sense rows. It does not prove the
whole electrical keypad is a plain 5 × 5 matrix: the normal scan reads seven
sense bits, starts with only four of the five drive entries and interprets
certain drive-3 results by selecting drive 1 and testing chord masks
`0x13`, `0x16`, `0x1C`, `0x19`. The navigation contacts are described below.
The implementation exposes five drive lines and seven sense lines
for diagnostics, without claiming all 35 intersections correspond to keys.

Binary-confirmed numeric contacts:

| Key | Drive bit | Sense bit |
| --- | ---: | ---: |
| 0 | 1 | 0 |
| 1 | 2 | 3 |
| 2 | 1 | 3 |
| 3 | 0 | 3 |
| 4 | 2 | 2 |
| 5 | 1 | 2 |
| 6 | 0 | 2 |
| 7 | 2 | 1 |
| 8 | 1 | 1 |
| 9 | 0 | 1 |
| * | 2 | 0 |
| # | 0 | 0 |

The inactive sense value is `0x7F`; held contacts clear their sense bit when
their drive bit is low. Driving all five lines high yields no contact. Multiple
pressed keys combine their active sense bits. Unknown register lanes, word
accesses and sense-register writes trap rather than returning a success value.
Only the two observed halfword register extents are implemented; electrical
ghosting, debounce and repeat belong to future hardware evidence/firmware.

IRQ source 2 is established by original `0x03C0A730`: it masks bitmask 4,
installs Thumb handler `0x03C0A6E5` at `0x41934`, then unmasks bitmask 4.
The handler reads halfword `0x06004014` at `0x03C0A6E8` and saves it at
`0x03080028`. Bit 15 skips processing; bit 1 queues the original scanner
`0x03C0A656`, and bit 0 queues original release-message constructor
`0x03C0A600`. Both bits can be handled from the same saved status word.
These instructions and bit tests are **CONFIRMED**.

The keypad latches bit 1 for added physical contacts and bit 0 for removed
contacts; causes coalesce until the guest reads `0x06004014`. That read consumes
the whole saved cause and deasserts only source 2. **STRONG INFERENCE:** this
read-to-clear acknowledgment, because the original handler has no other
device-status access or acknowledgment before returning. **TENTATIVE:** empty
status `0x8000`, contact-transition timing and electrical debounce. The empty
value selects the observed native no-event branch; it is not readiness for any
other register. Unsupported status widths/lanes and all status writes trap.

The interrupt controller retains pending state while masked. Matrix reads,
drive writes and controller pending reads do not acknowledge the keypad.
Duplicate host key-down events and logical ownership changes that leave the
physical contacts unchanged produce no event. Matrix scanning itself never
synthesizes repeated interrupts. There is no high-level key-event HLE or host
replacement of the firmware event queue.

`Keypad.set_key(key, pressed)` accepts digits, `*`, `#`, `up`, `down`,
`left`, `right`, and `select`;
`set_matrix(drive, sense, pressed)` permits explicit diagnostic coordinates.
The optional independent Pygame window supports numeric keys, numeric keypad,
`*`, `#`, the four arrow keys, and Enter/keypad Enter for the joystick press.
It releases held contacts on focus loss or closure. It has no
dependency on W5200 input constants or phone controls.

### Original joystick scanning and key semantics

The addresses in this subsection are physical execution addresses. Original
Thumb scanner `0x03C0A656` scans drive lines 3, 2, 1, 0 in that order, writing
the original drive table values and calling delay `0x03C37A5A` before reading
the sense register. A contact on drive 3, except sense 4, triggers a second
phase: select drive 1 and test these active-low masks. The original key table
lookup at `0x03C0A8FA..906` converts the resulting coordinates to a key code.

| Host key | Decoded sense / drive | Required low sense bits with drive 1 selected | Native key code |
| --- | --- | --- | --- |
| Left | 0 / 3 | `0x13` | 19 |
| Up | 1 / 3 | `0x16` | 12 |
| Right | 2 / 3 | `0x1C` | 20 |
| Down | 3 / 3 | `0x19` | 13 |
| Enter / select | 4 / 1 | `0x10`, ordinary scan | 18 |

**CONFIRMED:** scan phases, masks, coordinates and logical codes. An incomplete
drive-3 contact sets byte `0x03080022` to 1 and returns without constructing a
key event; retry routine `0x03C0A766` uses the same masks. The host supplies
an atomic contact set containing the corresponding drive-3 contact plus the
required drive-1 contacts. **STRONG INFERENCE:** this bounded representation
of the electrical joystick topology; it reproduces the observed scan phases
without replacing any firmware scanner or event routine. Electrical ghosting
and conflicting direction combinations remain uncharacterized. Simultaneous
host keys combine contacts and the original scan precedence decides the result.

Direction names come from actual consumers. With its portrait flag `0x40`,
original `0x03EE8A9E` maps codes 12/13/19/20 to actions 2/3/4/5. Original game
consumer `0x03EE519A` changes Y by -2/+2 and X by -2/+2 respectively. In landscape
mode, the firmware changes the translation itself; the host does not rotate
physical keys. Code 18 maps to action 7, which original list handler
`0x03EE8FE0` uses to confirm the current selection. These routines execute in
the regression fixture, rather than copying their logic into the emulator.

Each host transition publishes the entire contact set before asserting its
latched IRQ2 cause. Logical keys and explicit diagnostic contacts retain independent
ownership, so releasing a direction cannot release a numeric or center contact
that is still held separately. Repeated host key-down events have no effect.

**CONFIRMED:** contact `(drive=2,sense=4)` produces logical code 16 and UI event
14. A physical press returned the original SMS submenu to the SMS carousel.
The host now exposes this as Back, also bound to Escape/Backspace; see
[special-key evidence](ot715-special-keys.md) and the
[host window](ot715-host-window.md).

At this original keypad-mapping checkpoint, separate soft-key, Send/End and
text-deletion identities had not been established. Later [special-key evidence](ot715-special-keys.md)
and the [current controls](README.md#controls-and-host-features) establish F10's
Phone contact and C/Backspace for native Back, clear and held-C behavior. F2 is
the shared host save shortcut; F1 has no OT phone binding. Separate left/right
physical soft-key identities and a distinct End contact remain unknown.
Runtime Power is not inferred from table code 25: the regular scanner never
selects drive 4 and the original power callback is separate.

The bounded startup resource `0x130D` selects native code `0x19` at table index
4, so original query `0x03C0A9A4` tests drive 4/sense 0. Initialization
`0x03C0A570` accepts the contact being released: it records zero at
`0x03080010` and does not schedule a held-key retry. Only a held result remembers
the code at `0x0308001D` and starts retry work. The matrix device itself does
not generate a startup action. The default OT compatibility profile separately
holds and releases this contact through the guarded
[startup action](ot715-startup-power.md); strict mode and `--no-auto-power-on`
supply no automatic contact.
Separate routine `0x03C0A7E2` constructs coordinates (sense 0, drive 4); its
caller `0x03C1BF2C` is an analog threshold/event path, so this evidence does not
establish a normal matrix-driven host power-key binding.

For future UI-event observation, `0x03C0A940` calls logical dispatcher
`0x03C32028`, but entry alone is insufficient: its subscriber masks can discard
the event. After filtering, the original code constructs a 20-byte message
(event ID at `+0x0C`, logical key byte at `+0x10`, type byte 8 at `+0x11`) and
queues it at `0x03C3227A` or `0x03C322B8`. Successful return from those calls
is suitable evidence of a native queued key event; eventual UI receipt and
menu response still require runtime observation. No UI key milestone is
claimed merely from matrix transitions, IRQ entry or the raw scan constructor.

## Validation

`tests/test_ot715_display_input.py` covers packed pixel ordering and row padding,
surface bounds, last-row capture, metadata, actual synthetic ARM stores through
the dirty hook, safe dynamic pointer rebinding, active-low numeric scans,
multiple contacts, access widths, latched press/release causes, and SDL input/close.
Its external-firmware check requires `OT715_FIRMWARE`; without it the check
skips. It verifies the original table entries and pointer-based clear opcode.
These are device/observer tests, not proof of a booted OT-715 GUI.

With the external OT-715 image selected, all 118 tests in
`test_display_core.py`, `test_display_input.py`, and
`test_ot715_display_input.py` passed. This includes the existing W5200
framebuffer hashes/metadata and phone host-control regressions.

`tests/test_ot715_lcd_bus.py` covers strict port widths/lanes, absent readback,
bounded diagnostics and external original byte/halfword callbacks. Its native
driver fixture executes `0x03CEFD7C` with an explicit bounded configuration and
`0x03CF0120` with its boolean argument; all command/data writes come from the
unmodified external instructions. It also checks the descriptor pointers and
unchanged image bytes. Further external tests execute the native bulk draw and
window setup, checking source-word order, cached X advancement, mask
preservation, the bottom-right pixel and rejected X=100/Y=150 bounds. Device
tests cover guarded protocol selection, incomplete words, unsupported
modes/wrap, retained RAM observation, capture without MMIO reads and host-window
resizing. These isolated driver tests do not claim the full boot has initialized
a visible panel. Together with `test_ot715_display_input.py`, the focused check
passed 49 tests with the external image available; without it, the
external-instruction cases skip.

`tests/test_ot715_keypad_firmware.py` runs the unmodified external scanner,
its real stable-read delay loop against the timer device, and the original
key-table lookup for every supported host key. It observes the event-constructor
ABI before RTOS allocation; those scanner cases do not claim that the complete
keypad ISR or UI event queue has run. Further cases execute native portrait translation, actual game
coordinate updates and list confirmation, and reject an incomplete joystick
pattern. All original flash bytes are checked unchanged. Device tests cover
atomic IRQ visibility, shared contact ownership, focus loss and duplicate host
Enter keys. With `OT715_FIRMWARE` set, these tests plus the existing OT display
and LCD tests passed **81 tests**; without the variable the 23 new native cases
skip. No booted menu or game milestone is inferred from these isolated tests.

The later IRQ2 regression executes original low vectors, source selection,
`0x03C0A6E4`, copied deferred-queue helper `0x66B4`, and exception return from
both ARM and Thumb callers. Press, release and coalesced causes queue the exact
original scan/release callbacks, clear only IRQ2 and leave software source 19
pending while masked. Empty status takes the native no-event branch. Original
NOR bytes remain unchanged. Device cases additionally cover retained causes
through masking/scanning, shared joystick contacts, focus-loss coalescing,
strict status accesses and rearming. With `OT715_FIRMWARE`, the focused keypad
and display/input suites passed **73 tests**. This proves the isolated ISR and
deferred queue path, not delivery to a booted UI.

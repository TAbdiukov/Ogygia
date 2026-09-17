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
**STRONG INFERENCE:** 160 × 104 presentation. Byte-swapping a word before and
after applying right-shifted graphics masks (`0x03534A7A`) supports MSB-first
pixel groups; the initial backend uses that interpretation but exposes bit
order and palette. The optical palette and final transfer/orientation remain
**UNKNOWN**. Four grayscale levels are diagnostic, not measured LCD levels.

The backend reuses `phoneemu.display` for packed-pixel decoding, PNG/raw captures,
hashes and frame metadata. Capture is explicit after a guest slice so it never
reads a partially committed store from a pre-write hook. Dirty rows and store
counts are observable under the `framebuffer` trace category. It renders only
bytes written by guest execution or an explicit diagnostic test.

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
`0x13`, `0x16`, `0x1C`, `0x19`. These special navigation contacts remain
unassigned. The implementation exposes five drive lines and seven sense lines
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

IRQ source 2 is established by handler installation. The exact electrical
trigger and acknowledgement are unresolved. The provisional device emits an
IRQ2 pulse for each changed host press/release; duplicate host key-down events
have no effect. This is **TENTATIVE** and trace-labeled. The IRQ controller owns
pending state, masks and acknowledgements. Matrix drive writes themselves do
not synthesize repeated interrupts during scanning. There is no high-level key
event HLE or host replacement of the firmware event queue.

`Keypad.set_key(key, pressed)` accepts digits, `*` and `#`;
`set_matrix(drive, sense, pressed)` permits explicit diagnostic coordinates.
Navigation key names are rejected until the chord mapping is established.
The optional independent Pygame window supports numeric keys, numeric keypad,
`*` and `#`, releasing held contacts on focus loss or closure. It has no
dependency on W5200 input constants or phone controls.

## Validation

`tests/test_ot715_display_input.py` covers packed pixel ordering and row padding,
surface bounds, last-row capture, metadata, actual synthetic ARM stores through
the dirty hook, safe dynamic pointer rebinding, active-low numeric scans,
multiple contacts, access widths, press/release IRQ pulses, and SDL input/close.
Its external-firmware check requires `OT715_FIRMWARE`; without it the check
skips. It verifies the original table entries and pointer-based clear opcode.
These are device/observer tests, not proof of a booted OT-715 GUI or keypad ISR.

With the external OT-715 image selected, all 118 tests in
`test_display_core.py`, `test_display_input.py`, and
`test_ot715_display_input.py` passed. This includes the existing W5200
framebuffer hashes/metadata and phone host-control regressions.

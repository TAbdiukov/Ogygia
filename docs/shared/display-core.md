# Shared display components

`phoneemu.display` owns framebuffer formats, screen geometry, pixel decoding,
frame hashing, change detection and PNG/raw/metadata capture. It imports no
handset model, CPU implementation, MMIO device or window/input framework.

A model declares immutable `PixelFormat` and `ScreenDescriptor` values and passes
them to `Display`. Dimensions and guest framebuffer addresses are explicit;
there is no shared default handset size or address. Screen names select captures
and artifact filenames. A secondary screen exists only when the model declares
one. For example, this synthetic two-screen declaration exercises reusable
formats without claiming another handset boots:

```python
from phoneemu.display import Display, PixelFormat, ScreenDescriptor

screens = [
    ScreenDescriptor("main", 0x20000000, 160, 120,
                     PixelFormat(layout="rgb565", bpp=16, byte_order="little")),
    ScreenDescriptor("status", 0x20010000, 80, 32, PixelFormat(bpp=1)),
]
display = Display(screens, "artifacts/shared/screens", dump_frames=True)
display.capture(memory_read, "main")
display.capture(memory_read, "status")
```

The supported planar format stores vertical eight-pixel pages consecutively
within each column, with one or two separately contiguous bitplanes. Bit order,
plane significance and grayscale palette remain explicit policies. Its Pillow
unpacking path is unchanged, preserving the W5200's pixel interpretation and
performance. Planar height must be a multiple of eight. The separate `packed`
layout stores one- or two-bit grayscale pixels in row-major order, with explicit
bit order and palette. Its byte stride is `(width * bpp + 7) // 8`, allowing
widths that do not fill the final byte. OT-715's normalized RAM surfaces use this
format; native LCD bus decoding remains in its model.
RGB565 is a separate row-major packed color format with explicit byte
order; five- and six-bit channels expand by bit replication. This format is
covered by synthetic color/endianness tests, not an additional phone image.

Geometry, source byte count, plane ordering, palette, artifact names and the
32-bit guest address extent are validated before capture. A frame is limited to
16 million pixels (16 × 1024 × 1024). Short or oversized memory reads fail before
changing capture counters or writing artifacts. Screens deduplicate separately;
changing an existing descriptor's geometry, source address or pixel interpretation
requires a new decode even when its source bytes are identical.

Every capture still reads the declared guest buffer, validates its full length,
increments the flush counter and emits its normal trace. Exact byte equality
with the previous immutable frame reuses the SHA256 and decoded image before
doing further pixel work. Changed bytes are hashed and decoded normally. This
applies to all shared formats and separately to each screen, including W5200's
main and secondary LCDs and OT-715's normalized surfaces. There is no new
serialized cache: complete state loading rebuilds frames from restored RAM.
The OT-715-specific LCD mask/cursor and native-layout observer remain in `ot715`;
other phones do not inherit those hardware assumptions.

`w5200.display` retains the historical `Display(config, ...)`, `Frame`,
`decode_framebuffer(...)` and `PygameUI` entry points. The thin adapter translates
W5200 profile fields and retains its main/secondary default addresses and sizes.
The shared module contains none of these addresses. Firmware flush callsites
remain model policy. Existing raw/frame filenames, counters, hashes and planar
metadata fields are preserved.

The [shared host shell](shared-host-window.md) owns layout, scaling and menu
presentation for both devices. Model adapters supply phone controls, optional
features and startup art. LCD rectangles and scale calculations use screen
descriptors instead of fixed handset dimensions. Synthetic tests also exercise
a 160×80 main screen with no secondary while preserving physical keys and
window scaling; those fixtures do not establish another handset implementation.

Validation: `tests/test_display_core.py` checks standalone imports, asymmetric
planar geometry, RGB565 colors in both byte orders, mixed screens, absent
secondary screens, bounds, deduplication, metadata and adapter/UI behavior.
Existing display/input, startup, host-window and emulation-menu tests retain
the original W5200 behavior. Runtime firmware validation belongs to the model
integration checks and uses an external image path.

## Shared unchanged-frame optimization (2026-10-06)

Three alternating before/after trials of 50,000 unchanged W5200 captures
measured median main-screen cost **1.312 → 0.607 seconds**, and secondary-screen
cost **0.831 → 0.608 seconds**. These are isolated host capture costs with frame
dumps disabled, not whole-phone speedups. The baseline was the shared capture
method from `2a9ecab`; both variants used the current W5200 descriptor adapter.

Four fresh native 400-quantum W5200 runs, alternating the original and new
capture method, retained exactly the same CPU endpoint, 39 timer ticks,
eight main / fourteen secondary flushes, four / two changed frames, two original
key callbacks, milestones, raw hashes and decoded pixel hashes. Host times
ranged **10.154–10.983 seconds before** and **10.663–10.728 seconds after**;
this does not establish a whole-phone speed gain. Private inputs and comparisons
remain ignored under `artifacts/shared/display-rotation-20261006/`.

The final affected display/state/native selection passed **303 tests with no
skips**. It includes original OT-715 LCD drawing/masks and GUI ownership/cache tests,
external LG keypad/frame causality, and complete save/load plus native
continuation in both devices and fresh processes. Window/input validation and
packaged checks are recorded separately in [shared host window](shared-host-window.md).

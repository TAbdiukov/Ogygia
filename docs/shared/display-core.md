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
performance. RGB565 is a separate row-major packed format with explicit byte
order; five- and six-bit channels expand by bit replication. This format is
covered by synthetic color/endianness tests, not an additional phone image.

Geometry, source byte count, plane ordering, palette, artifact names and the
32-bit guest address extent are validated before capture. A frame is limited to
16 million pixels (16 × 1024 × 1024). Short or oversized memory reads fail before
changing capture counters or writing artifacts. Screens deduplicate separately;
changing an existing descriptor's geometry or pixel interpretation requires a
new decode even when its source bytes have the same hash.

`w5200.display` retains the historical `Display(config, ...)`, `Frame`,
`decode_framebuffer(...)` and `PygameUI` entry points. The thin adapter translates
W5200 profile fields and retains its main/secondary default addresses and sizes.
The shared module contains none of these addresses. Firmware flush callsites
remain model policy. Existing raw/frame filenames, counters, hashes and planar
metadata fields are preserved.

The current Pygame shell still owns W5200 controls, branding, splash and host
menu behavior. Its LCD rectangles and scale calculations now use screen
descriptors instead of fixed dimensions. Synthetic tests exercise a160×80 main
screen with no secondary while preserving physical keys and window scaling.
This separates reusable display duties without presenting the shell as a
completed frontend for another handset.

Validation: `tests/test_display_core.py` checks standalone imports, asymmetric
planar geometry, RGB565 colors in both byte orders, mixed screens, absent
secondary screens, bounds, deduplication, metadata and adapter/UI behavior.
Existing display/input, startup, host-window and emulation-menu tests retain
the original W5200 behavior. Runtime firmware validation belongs to the model
integration checks and uses an external image path.

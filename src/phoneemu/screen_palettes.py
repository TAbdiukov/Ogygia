"""Host-only color ramps for grayscale LCD frames."""

from functools import lru_cache


# Dark pixel and light background endpoints. See docs/shared/screen-palettes.md.
SCREEN_PALETTES = {
    "lg-blue": ("LG Blue", (15, 36, 58), (170, 224, 244)),
    "ot715-blue": ("OT-715 Blue", (17, 24, 66), (117, 159, 239)),
    "siemens-c45": ("Siemens C45", (57, 32, 12), (246, 193, 85)),
    "ot311": ("OT-311", (61, 38, 14), (239, 166, 47)),
    "green": ("Green", (27, 44, 21), (177, 207, 112)),
    "amber": ("Amber", (63, 28, 9), (255, 179, 72)),
    "grayscale": ("Grayscale", (0, 0, 0), (255, 255, 255)),
}


@lru_cache(maxsize=len(SCREEN_PALETTES))
def _color_ramp(palette):
    _, dark, light = SCREEN_PALETTES[palette]
    return tuple(tuple(start + ((end - start) * level + 127) // 255
                       for level in range(256))
                 for start, end in zip(dark, light))


def palette_swatches(palette):
    """Return the colors at the four standard LCD intensity levels."""
    return tuple(tuple(channel[level] for channel in _color_ramp(palette))
                 for level in (255, 170, 85, 0))


def tint_lcd(image, palette):
    """Translate grayscale intensities without mutating the captured image."""
    if image.mode != "L" or palette in (None, "grayscale"):
        return image
    red, green, blue = _color_ramp(palette)
    return image.convert("RGB").point(red + green + blue)

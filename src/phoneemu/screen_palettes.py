"""Host-only color ramps for grayscale LCD frames."""

from functools import lru_cache
import os
from pathlib import Path
import tempfile

from .artifacts import device_artifact_root, user_data_root


DEVICE_DEFAULT = 'device-default'

# Two endpoints or four LCD levels, from dark pixels to light background.
# See docs/shared/screen-palettes.md.
SCREEN_PALETTES = {
    "lg-blue": ("LG Blue", ((15, 36, 58), (170, 224, 244))),
    "ot715-blue": ("OT-715", ((17, 24, 66), (117, 159, 239))),
    "siemens-c45": ("C45", ((57, 32, 12), (246, 193, 85))),
    "ot311": ("OT-311", ((61, 38, 14), (239, 166, 47))),
    "green": ("Green", ((27, 44, 21), (177, 207, 112))),
    "grayscale": ("Grayscale", ((0, 0, 0), (255, 255, 255))),
    "one-day": ("One Day", ((32, 40, 41), (69, 65, 110), (99, 94, 198), (185, 177, 239))),
}

BACKLIGHT_PALETTE_GROUPS = {
    "Blue": ("lg-blue", "ot715-blue"),
    "Amber": ("siemens-c45", "ot311"),
}


def resolve_palette_id(palette):
    """Resolve the retired generic Amber choice to the closest named preset."""
    if palette == "amber":
        return "siemens-c45"
    return palette if isinstance(palette, str) and palette in SCREEN_PALETTES else None


def palette_preference_path(device_id):
    return user_data_root() / device_artifact_root(device_id).name / "screen-palette.txt"


def load_palette_preference(path):
    try:
        palette = path.read_text(encoding="utf8").strip()
    except (OSError, UnicodeError):
        return None
    return DEVICE_DEFAULT if palette == DEVICE_DEFAULT else resolve_palette_id(palette)


def save_palette_preference(path, palette):
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=path.parent,
                                         prefix=path.name + ".", suffix=".tmp", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(palette + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


@lru_cache(maxsize=len(SCREEN_PALETTES))
def _color_ramp(palette):
    _, colors = SCREEN_PALETTES[resolve_palette_id(palette)]
    span = 255 // (len(colors) - 1)
    ramp = []
    for dark, light in zip(colors, colors[1:]):
        ramp.extend(tuple(start + ((end - start) * level + span // 2) // span
                          for start, end in zip(dark, light))
                    for level in range(span))
    ramp.append(colors[-1])
    return tuple(zip(*ramp))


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

"""Static artwork from external firmware images."""

from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from math import isfinite
from pathlib import Path
from time import monotonic

from PIL import Image

from .device_definition import load_device_entrypoint, select_firmware_device
from .screen_palettes import tint_lcd


@dataclass(frozen=True)
class FirmwarePreview:
    device_id: str
    image: Image.Image
    palette_affected: bool
    default_palette: str | None = None

    def display_image(self, palette: str | None = None) -> Image.Image:
        if self.palette_affected:
            return tint_lcd(self.image, palette or self.default_palette)
        return self.image


def read_firmware_gif(data: bytes, offset: int, size: tuple[int, int]) -> Image.Image | None:
    """Decode a bounded native GIF resource only at the expected dimensions."""
    if data[offset:offset + 6] not in (b'GIF87a', b'GIF89a'):
        return None
    with Image.open(BytesIO(data[offset:offset + 65536]), formats=['GIF']) as image:
        if image.size != size:
            return None
        return image.convert('RGB')


def capture_firmware_preview(firmware: str | Path, *, device_id: str | None = None,
                             timeout: float = 180,
                             cancelled: Callable[[], bool] | None = None) -> FirmwarePreview | None:
    """Read artwork from the supplied ROM without initializing a phone.

    Return None for an unsupported resource layout, cancellation or a missed
    deadline. The decoder reads a finite resource and the caller checks the
    deadline on either side of decoding. No runtime or disk cache is involved.
    """
    if type(timeout) not in (int, float) or not isfinite(timeout) or timeout <= 0:
        raise ValueError('Preview timeout must be a finite positive number of seconds')
    if cancelled is not None and not callable(cancelled):
        raise ValueError('Preview cancellation must be a callable')
    deadline = monotonic() + timeout

    def stopped():
        return monotonic() >= deadline or (cancelled is not None and cancelled())

    if stopped():
        return None
    source = Path(firmware).expanduser().resolve(strict=True)
    selected, _ = select_firmware_device(source, device_id)
    if stopped():
        return None
    preview = read_device_preview(source, selected)
    return None if stopped() else preview


def read_device_preview(source, device_id):
    """Read a resource after the caller has identified the firmware model."""
    extract = load_device_entrypoint(device_id, 'firmware_preview')
    artwork = extract(source)
    if artwork is None:
        return None
    image, palette = artwork
    return FirmwarePreview(device_id, image, palette is not None, palette)

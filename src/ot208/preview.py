"""Original OT-208 startup logo from the common ROM resource bank."""

from phoneemu.firmware_preview import read_firmware_gif

from .firmware import validate_image
from .variant import is_unlocked, load_unlocked


def capture_preview(firmware):
    if is_unlocked(firmware):
        raw = load_unlocked(firmware)[0].data
    else:
        raw = firmware.read_bytes()
        validate_image(raw)
    image = read_firmware_gif(raw, 0x2A1A14, (128, 128))
    return (image, None) if image is not None else None

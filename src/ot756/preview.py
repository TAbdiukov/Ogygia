"""Original OT-756 startup logo stored as a native GIF resource."""

from phoneemu.firmware_preview import read_firmware_gif

from .firmware import load_ot756


def capture_preview(firmware):
    image = read_firmware_gif(load_ot756(firmware).data, 0x57E9D8, (128, 160))
    return (image, None) if image is not None else None

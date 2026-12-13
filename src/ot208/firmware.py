"""Exact supported external-image identity, independent of name or extension.

The hash identifies the image used for recorded bring-up assertions. It does
not authorize substituting reference C, a similarly named ROM or factory data.
"""
from hashlib import sha256
from pathlib import Path

from .profile import FIRMWARE_SHA256
from .variant import is_unlocked


IMAGE_SIZE = 0x400000
IMAGE_SHA256 = FIRMWARE_SHA256


def validate_image(data):
    if len(data) != IMAGE_SIZE or sha256(data).hexdigest() != IMAGE_SHA256:
        raise ValueError('Unsupported OT-208 image: requires the validated external 4 MiB image')


def is_original(path):
    """Identify the exact original locked image regardless of filename."""
    path = Path(path).expanduser()
    try:
        if path.is_file() and path.stat().st_size == IMAGE_SIZE:
            validate_image(path.read_bytes())
            return True
    except (OSError, ValueError):
        pass
    return False


def is_ot208(path):
    """Claim only the exact original image or authenticated ALNL1 package."""
    return is_original(path) or is_unlocked(path)


def firmware_variant(path):
    """Label a source already recognized as OT-208 firmware."""
    return 'Unlocked' if is_unlocked(path) else 'Locked'


def validate_media_firmware(path):
    if not is_ot208(path):
        raise ValueError('Choose a verified OT-208 firmware image or scatter package.')

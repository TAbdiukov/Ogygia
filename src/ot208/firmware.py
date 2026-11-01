"""Exact supported external-image identity, independent of name or extension.

The hash identifies the image used for recorded bring-up assertions. It does
not authorize substituting reference C, a similarly named ROM or factory data.
"""
from hashlib import sha256
from pathlib import Path

from .profile import FIRMWARE_SHA256


IMAGE_SIZE = 0x400000
IMAGE_SHA256 = FIRMWARE_SHA256


def validate_image(data):
    if len(data) != IMAGE_SIZE or sha256(data).hexdigest() != IMAGE_SHA256:
        raise ValueError('Unsupported OT-208 image: requires the validated external 4 MiB image')


def is_ot208(path):
    """Claim only the recorded image; missing and unrelated inputs are not matches."""
    path = Path(path)
    try:
        if path.stat().st_size != IMAGE_SIZE:
            return False
        validate_image(path.read_bytes())
    except (OSError, ValueError):
        return False
    return True

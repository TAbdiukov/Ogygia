"""Explicit external ALNL1 scatter-image intake and variant-owned evidence.

This is a separate user-supplied image, never a substitute or decryption oracle
for the original encrypted image. Supplied sections are mapped without stripping
their native headers. Unprovided flash bytes use a labelled erased-FF policy.
"""
from pathlib import Path
import hashlib
import re

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage


UNLOCKED_VARIANT = 'alnl1-unlocked'
UNLOCKED_IMAGE_SHA256 = '4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb'
IDENTITY_DEFAULT_OFFSET = 0x2321B6
IDENTITY_DEFAULT_SIZE = 10
IDENTITY_DEFAULT_SHA256 = '161b0b20a90c8e9b9d3437317d97ce2a5d05014b5908995d112c3da59915be21'
SCATTER_SHA256 = '57891b90890309a5fc3abd86f7474f753215bf29fb7595aa5e8f1f0000505f47'
# name, runtime address, supplied length, SHA-256: metadata only, no image bytes.
SECTIONS = (
    ('ROM', 0x08000000, 2631720, 'bdc2237b8414675fae1ab4d6a78fcfdd8b738e7c7379d3268db7498f157e81c9'),
    ('CUSTPACK_ROM', 0x08283800, 916948, '034ce5ac97cd213c9dd827bb8b8d8b77806c4148e91f98fbe6f02a8952a0ea5a'),
    ('STUDYPARA_ROM', 0x083F8000, 3436, '014a7b96b89e7277a0b93587f0b133ee0d4682dce7ebf33eae3d2ee2b7bfa22f'),
    ('JUMP_TABLE', 0x083F9000, 2072, '1560512143f0888b4bc41b1db34b83e0018fdaa26a56170e38ac15422319c0ed'),
    ('SECURE_RO', 0x083FA000, 2056, '68d4728015be70a0c9266cf45a8c3f48edab0210778ee570c3d74b78171340b0'),
)
UNLOCKED_COPIES = ((0x082729BC, 0x478C, 0x9B7C),
                   (0x0827C590, 0x40000000, 0x5EC0),
                   (0x0826EBEC, 0x140, 0xAA4),
                   (0x0827C538, 0xE0000, 0x58))
UNLOCKED_CLEARS = ((0xE308, 0xAD518), (0x40005EC0, 0x2530),
                   (0x367C, 0x634), (0xE0058, 0xF0), (0xF0000, 0x2A8))
# Copied native 0x40003324 performs retained halfword configuration operations,
# not polling or a request for a synthetic completion. Reset zero is policy.
UNLOCKED_TIMING_LATCHES = frozenset((0x80200150, 0x80200154, 0x80200158,
                                    0x8020015C, 0x80200160, 0x80200164, 0x80200168))


def _assemble(directory, sections, *, base=0x08000000, size=0x400000):
    """Checked assembly is also tested with independent synthetic sections."""
    data = bytearray(b'\xFF' * size)
    inputs, ranges = [], []
    for name, address, length, digest in sections:
        path = directory / name
        payload = path.read_bytes()
        actual = hashlib.sha256(payload).hexdigest()
        if len(payload) != length or actual != digest:
            raise ValueError(f'Unlocked {name} identity mismatch; a different variant needs its own evidence')
        offset = address - base
        if offset < 0 or length <= 0 or offset + length > size:
            raise ValueError(f'Unlocked {name} lies outside the declared flash extent')
        if any(offset < end and start < offset + length for start, end in ranges):
            raise ValueError(f'Unlocked {name} overlaps another supplied section')
        ranges.append((offset, offset + length))
        data[offset:offset + length] = payload
        inputs.append(dict(name=name, path=str(path), address=address, size=length, sha256=actual))
    return bytes(data), inputs


def load_unlocked(path, *, base=0x08000000, format='raw'):
    """Load only the explicitly selected, hash-guarded user scatter package."""
    path = Path(path).expanduser().resolve()
    directory = path if path.is_dir() else path.parent if path.name == 'ROM' else None
    if directory is None:
        raise ValueError('alnl1-unlocked requires its external directory or ROM file path')
    if base != 0x08000000 or format != 'raw':
        raise ValueError('Unlocked scatter evidence requires raw mapping at 0x08000000')
    scatter = directory / 'scat.sca'
    text = scatter.read_bytes()
    if hashlib.sha256(text).hexdigest() != SCATTER_SHA256:
        raise ValueError('Unlocked scatter identity mismatch')
    # Validate addresses as well as the scatter hash; never infer placement from
    # filenames/extensions or strip the native MAUI structures as file headers.
    decoded = text.decode('utf-8-sig')
    for name, address, _, _ in SECTIONS:
        scatter_name = '__HIDDEN_SECURE_RO' if name == 'SECURE_RO' else name
        pattern = rf'^\s*{scatter_name}\s+0x{address:08x}\b'
        if not re.search(pattern, decoded, re.MULTILINE | re.IGNORECASE):
            raise ValueError(f'Unlocked scatter lacks its evidenced {name} mapping')
    data, inputs = _assemble(directory, SECTIONS, base=base)
    image = FirmwareImage(data, data, base, 0, 'ot208-unlocked-scatter', path)
    metadata = dict(variant=UNLOCKED_VARIANT, inputs=inputs,
                    scatter_path=str(scatter), scatter_sha256=SCATTER_SHA256,
                    composed_sha256=image.sha256,
                    gap_policy='EMULATOR POLICY: unprovided flash bytes remain erased FF',
                    original_cipher_plaintext='NOT ESTABLISHED')
    return image, metadata


def assert_unlocked_bootstrap(machine):
    if machine.profile.variant != UNLOCKED_VARIANT or machine.variant_metadata is None:
        raise Trap('Unlocked bootstrap assertions require verified external scatter intake')
    for source, destination, size in UNLOCKED_COPIES:
        machine.assertion(f'copy_{destination:08x}', machine.read(destination, size) == machine.read(source, size),
                          source=source, destination=destination, size=size)
    for destination, size in UNLOCKED_CLEARS:
        machine.assertion(f'clear_{destination:08x}', machine.read(destination, size) == bytes(size),
                          destination=destination, size=size)
    machine.mark('native_scatterload_complete', pc=machine.cpu.reg(15))


def unlocked_identity_default(firmware_data):
    """Initialize an explicit virtual slot from this image's native LID50 default.

    No identity bytes are bundled here. This is emulator-owned provisioning,
    never evidence of the dumped handset's factory OTP or historical identity.
    """
    if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
        raise ValueError('Virtual identity requires the verified external unlocked image')
    firmware_data = bytes(firmware_data)
    if len(firmware_data) != 0x400000 or hashlib.sha256(firmware_data).hexdigest() != UNLOCKED_IMAGE_SHA256:
        raise ValueError('Virtual identity unlocked image identity mismatch')
    result = firmware_data[IDENTITY_DEFAULT_OFFSET:IDENTITY_DEFAULT_OFFSET + IDENTITY_DEFAULT_SIZE]
    if hashlib.sha256(result).hexdigest() != IDENTITY_DEFAULT_SHA256:
        raise ValueError('Virtual identity native default identity mismatch')
    return result


def native_imei_check_digit(prefix):
    """The native seven-byte packed-BCD checksum (unlocked 080CBB2C)."""
    if (not isinstance(prefix, (bytes, bytearray, memoryview)) or len(prefix) != 7
            or any((value & 15) > 9 or value >> 4 > 9 for value in prefix)):
        raise ValueError('Virtual identity prefix must contain seven decimal packed-BCD bytes')
    total = 0
    for value in prefix:
        doubled = 2 * (value >> 4)
        total += (value & 15) + doubled // 10 + doubled % 10
    return (-total) % 10


def unlocked_virtual_identity(firmware_data):
    """Provision a labelled virtual test identity, preserving the native prefix.

    The image's default check byte is invalid under its own validator. Compute
    that byte using the proved native rule; do not alter the image or validator.
    """
    result = bytearray(unlocked_identity_default(firmware_data))
    result[7] = native_imei_check_digit(result[:7])
    return bytes(result)

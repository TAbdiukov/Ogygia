"""OT-311 image identity for a raw dump or a 7z container of that dump."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from .hardware import IMAGE_SIZE, IMAGE_WINDOW, matches_vector_table

IMAGE_SHA256 = '3289063dcb3a5ff87413c07dec833d5e7164d1b3d145befb3c8f9213e0d49579'
ARCHIVE_SHA256 = '5254dbd159a0ab0dd061a33e29857abf3900698b892c52edd7990d0d6ba22320'
SEVEN_ZIP_MAGIC = b"7z\xbc\xaf'\x1c"
MAX_ARCHIVE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_BYTES = IMAGE_WINDOW


def _digest(data):
    return sha256(data).hexdigest()


def _is_seven_zip(path, data):
    return data.startswith(SEVEN_ZIP_MAGIC) or Path(path).suffix.lower() == '.7z'


def _extract_archive(data):
    try:
        from py7zr import SevenZipFile
        from py7zr.exceptions import ArchiveError
        from py7zr.io import BytesIOFactory
    except ImportError as error:
        raise ValueError('OT-311 7z support requires py7zr. Install the project dependencies or rebuild the EXE.') from error
    factory = BytesIOFactory(limit=MAX_IMAGE_BYTES + 1)
    try:
        with SevenZipFile(BytesIO(data), max_extract_size=MAX_IMAGE_BYTES) as archive:
            members = [item for item in archive.list()
                       if item.is_file and not item.is_symlink]
            if len(members) != 1:
                raise ValueError('OT-311 7z archive must contain exactly one firmware file')
            member = members[0]
            if member.uncompressed > MAX_IMAGE_BYTES:
                raise ValueError('OT-311 7z member exceeds the 2 MiB flash window')
            archive.extractall(factory=factory)
        extracted = factory.get(member.filename)
        if extracted is None:
            raise ValueError('OT-311 7z member could not be read')
        return extracted.read()
    except (ArchiveError, KeyError, OSError) as error:
        raise ValueError(f'Cannot read the OT-311 7z package: {error}') from error


def load_image_bytes(path):
    """Return the mapped runtime image from a raw dump or 7z container."""
    path = Path(path).expanduser()
    data = path.read_bytes()
    container = data
    if _is_seven_zip(path, data):
        if len(data) > MAX_ARCHIVE_BYTES:
            raise ValueError('OT-311 7z archive is larger than the supported intake limit')
        data = _extract_archive(data)
    if not 0x1000 <= len(data) <= MAX_IMAGE_BYTES:
        raise ValueError('OT-311 image must fit the 2 MiB code window and include its vector table')
    if not matches_vector_table(data):
        raise ValueError('OT-311 image has no expected ARM vector table at file offset 0')
    return data, dict(source_sha256=_digest(container), image_sha256=_digest(data),
                      container='7z' if container is not data else 'raw',
                      size=len(data))


def validate_image(data):
    if not matches_vector_table(data) or not 0x1000 <= len(data) <= MAX_IMAGE_BYTES:
        raise ValueError('Unsupported OT-311 image: requires the vector table at file offset 0')


def is_ot311(path):
    """Claim a raw dump or 7z whose inner image has the OT-311 vector table."""
    if path is None:
        return False
    try:
        path = Path(path).expanduser()
        if not path.is_file() or path.stat().st_size > MAX_ARCHIVE_BYTES:
            return False
        data, _ = load_image_bytes(path)
        return matches_vector_table(data)
    except (OSError, ValueError):
        return False


def is_known_repair_image(path):
    try:
        data, identity = load_image_bytes(path)
    except (OSError, ValueError):
        return False
    return identity['image_sha256'] == IMAGE_SHA256 and len(data) == IMAGE_SIZE

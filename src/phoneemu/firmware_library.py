"""Discover external firmware for the dashboard and the Media Player."""

from dataclasses import dataclass
from pathlib import Path
import os

from .device_definition import get_device_definition, load_device_entrypoint, select_firmware_device

IMAGE_SUFFIXES = {'.bif', '.bin', '.dat', '.rom', '.7z', '.img'}


@dataclass(frozen=True)
class FirmwareSource:
    path: Path
    device_id: str
    model: str
    release_year: int | None = None
    variant: str | None = None

    @property
    def filename_label(self):
        return f'{self.variant} · {self.path.name}' if self.variant else self.path.name

    @property
    def order(self):
        lg_first = self.release_year == 2002 and self.device_id == 'lg-w5200'
        return (self.release_year or 10000, not lg_first, self.model.casefold(), self.device_id,
                self.filename_label.casefold(), self.path.name)

    @classmethod
    def for_device(cls, path, device_id):
        definition = get_device_definition(device_id)
        variant = (load_device_entrypoint(device_id, 'firmware_variant')(path)
                   if 'firmware_variant' in definition.entrypoints else None)
        return cls(path, device_id, definition.display_name, definition.release_year, variant)


def library_directory():
    return Path(os.environ.get('OGYGIA_FIRMWARE_DIRECTORY', 'firmware')).resolve()


def firmware_sources(directory):
    """Enumerate supported containers and OT-208 scatter folders one level deep."""
    for path in sorted(directory.iterdir(), key=lambda path: (path.name.casefold(), path.name)):
        if path.is_dir():
            if (path / 'scat.sca').is_file():
                yield path
            continue
        if path.suffix.lower() in IMAGE_SUFFIXES or path.name == 'ROM':
            try:
                if path.is_file() and path.stat().st_size <= 32 * 1024 * 1024:
                    yield path
            except OSError:
                continue


def identify_firmware(path, *, only_device=None):
    if only_device is None:
        device_id, detected = select_firmware_device(path)
    else:
        device_id = only_device
        definition = get_device_definition(device_id)
        detected = ('detector' in definition.entrypoints
                    and load_device_entrypoint(device_id, 'detector')(path))
        if not detected and device_id != 'lg-w5200':
            return None
    if not detected:
        # Explicit raw LG images are allowed at launch. Arbitrary raw files
        # cannot be classified as LG firmware in an automatic library scan.
        if not path.is_file():
            return None
        with path.open('rb') as stream:
            header = stream.read(8)
        start = int.from_bytes(header[:4], 'little')
        end = int.from_bytes(header[4:], 'little')
        if start != 0x01000000 or end - start != path.stat().st_size - 8:
            return None
    return FirmwareSource.for_device(path, device_id)


def discover_firmware(directory, *, only_device=None, cancelled=None):
    """Sort recognized images by model release year without opening their previews."""
    sources = []
    skipped = 0
    if directory.exists():
        for path in firmware_sources(directory):
            if cancelled is not None and cancelled():
                break
            try:
                source = identify_firmware(path, only_device=only_device)
            except (OSError, ValueError):
                source = None
            if source is None:
                skipped += 1
            else:
                sources.append(source)
    sources.sort(key=lambda source: source.order)
    return sources, skipped

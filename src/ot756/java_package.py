"""Bounded MIDlet package inspection; Java code remains native JBlend work.

No archive member is extracted to the host filesystem. Manifest values are
package data, never host commands, URLs to fetch or emulator instructions.
"""
from io import BytesIO
import re
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
import zlib


MAX_ARCHIVE_BYTES = 1024 * 1024 - 1
MAX_MEMBERS = 1024
MAX_EXPANDED_BYTES = 16 * 1024 * 1024
MAX_MEMBER_BYTES = 8 * 1024 * 1024
MAX_MANIFEST_BYTES = 64 * 1024
_KEY = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,69}\Z')
_CLASS = re.compile(r'[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*\Z')


def _manifest(payload):
    if not 0 < len(payload) <= MAX_MANIFEST_BYTES:
        raise ValueError('Java manifest exceeds its supported extent')
    try:
        # Some compatible handset packages use CRCRLF for each physical line.
        text = payload.decode('utf-8').replace('\r\r\n', '\n').replace('\r\n', '\n').replace('\r', '\n')
    except UnicodeError as error:
        raise ValueError('Java manifest must contain valid UTF-8') from error
    if any(ord(c) < 32 and c not in '\n\t' for c in text):
        raise ValueError('Java manifest contains control characters')
    unfolded = []
    for line in text.split('\n'):
        if line.startswith(' '):
            if not unfolded or not unfolded[-1]:
                raise ValueError('Java manifest has an orphan continuation')
            unfolded[-1] += line[1:]
        else:
            unfolded.append(line)
    values = {}
    for line in unfolded:
        if not line:
            if values:
                break  # Per-member sections do not supply application fields.
            continue
        key, separator, value = line.partition(': ')
        if not separator or not _KEY.fullmatch(key) or not value or len(value) > 2048:
            raise ValueError('Java manifest has an invalid attribute')
        if key.lower() in values:
            raise ValueError('Java manifest repeats an attribute')
        values[key.lower()] = (key, value)
    return values


def inspect_jar(payload):
    """Validate bounded ZIP/CRC/entry metadata without executing any Java."""
    if type(payload) is not bytes or not 0 < len(payload) <= MAX_ARCHIVE_BYTES:
        raise ValueError('Choose a nonempty Java JAR smaller than 1 MiB')
    try:
        with ZipFile(BytesIO(payload)) as archive:
            members = archive.infolist()
            if not 0 < len(members) <= MAX_MEMBERS:
                raise ValueError('Java JAR has too many members')
            names, expanded, manifest, classes = set(), 0, None, set()
            for member in members:
                # ZipInfo normalizes Windows backslashes and truncates NULs
                # in filename. Inspect the archive's original name as well.
                name = member.orig_filename
                parts = name.rstrip('/').split('/')
                if (not name or len(name) > 255 or '\\' in name or name.startswith('/')
                        or any(p in ('', '.', '..') for p in parts) or '\0' in name
                        or name in names):
                    raise ValueError('Java JAR has an unsafe or repeated member name')
                names.add(name)
                expanded += member.file_size
                if (member.flag_bits & 1 or member.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                        or not 0 <= member.file_size <= MAX_MEMBER_BYTES
                        or expanded > MAX_EXPANDED_BYTES):
                    raise ValueError('Java JAR compression or expanded size exceeds support')
                data = archive.read(member)  # Includes the member's CRC check.
                if len(data) != member.file_size:
                    raise ValueError('Java JAR has an incomplete member')
                if name.upper() == 'META-INF/MANIFEST.MF':
                    if manifest is not None:
                        raise ValueError('Java JAR has more than one manifest')
                    manifest = _manifest(data)
                if name.endswith('.class'):
                    if len(data) < 8 or data[:4] != b'\xca\xfe\xba\xbe':
                        raise ValueError('Java JAR has an invalid class header')
                    classes.add(name)
            if manifest is None:
                raise ValueError('Java JAR requires META-INF/MANIFEST.MF')
    except (BadZipFile, OSError, RuntimeError, NotImplementedError, zlib.error) as error:
        raise ValueError('Java JAR archive or CRC check failed: '+str(error)) from error
    required = ('midlet-name', 'midlet-vendor', 'midlet-version',
                'microedition-configuration', 'microedition-profile', 'midlet-1')
    if any(key not in manifest for key in required):
        raise ValueError('Java JAR is missing its MIDlet application metadata')
    entries = []
    for key, (_, value) in manifest.items():
        if not re.fullmatch(r'midlet-[1-9][0-9]*', key):
            continue
        number = int(key[7:])
        fields = [part.strip() for part in value.split(',')]
        if (number > 255 or len(fields) != 3 or not fields[0]
                or not _CLASS.fullmatch(fields[2])
                or fields[2].replace('.', '/')+'.class' not in classes):
            raise ValueError('Java JAR MIDlet entry does not identify an included class')
        entries.append((number, *fields))
    entries.sort()
    if [entry[0] for entry in entries] != list(range(1, len(entries)+1)):
        raise ValueError('Java JAR MIDlet entries must be consecutive from 1')
    return dict(name=manifest['midlet-name'][1], vendor=manifest['midlet-vendor'][1],
                version=manifest['midlet-version'][1], midlets=tuple(entries),
                attributes=tuple(manifest.values()), members=len(members), expanded_bytes=expanded)

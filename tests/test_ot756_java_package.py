"""Package-data validation only; these generated classes are not VM fixtures."""
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pytest

from ot756 import java_package as module


HEADER = (b'Manifest-Version: 1.0\r\nMIDlet-Name: Local Test\r\n'
          b'MIDlet-Vendor: Test Vendor\r\nMIDlet-Version: 1.0.0\r\n'
          b'MicroEdition-Configuration: CLDC-1.0\r\nMicroEdition-Profile: MIDP-1.0\r\n'
          b'MIDlet-1: Local Test, /icon.png, example.Main\r\n')
CLASS = b'\xca\xfe\xba\xbe\0\x03\0\x2d'


def package(manifest=HEADER, extra=(), *, class_data=CLASS):
    stream = BytesIO()
    with ZipFile(stream, 'w', compression=ZIP_DEFLATED) as archive:
        if manifest is not None:
            archive.writestr('META-INF/MANIFEST.MF', manifest)
        archive.writestr('example/Main.class', class_data)
        for name, data in extra:
            info = ZipInfo(name)
            info.filename = info.orig_filename = name
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, data)
    return stream.getvalue()


@pytest.mark.parametrize('newline', (b'\r\n', b'\n', b'\r\r\n'))
def test_manifest_line_conventions_preserve_metadata_and_original_bytes(newline):
    payload = package(HEADER.replace(b'\r\n', newline))
    original = bytes(payload)
    result = module.inspect_jar(payload)
    assert result['name'] == 'Local Test' and result['vendor'] == 'Test Vendor'
    assert result['version'] == '1.0.0'
    assert result['midlets'] == ((1, 'Local Test', '/icon.png', 'example.Main'),)
    assert payload == original


def test_manifest_unfolding_does_not_read_per_member_sections_as_app_metadata():
    header = HEADER.replace(b'Test Vendor', b'Test\r\n  Vendor')
    result = module.inspect_jar(package(header+b'\r\nName: icon.png\r\nMIDlet-Name: Different\r\n'))
    assert result['vendor'] == 'Test Vendor' and result['name'] == 'Local Test'


@pytest.mark.parametrize('header', (None, b'', HEADER.replace(b'MIDlet-Name:', b'Missing-Name:'),
    HEADER+b'MIDlet-Name: Repeated\r\n', HEADER+b'bad attribute\r\n',
    HEADER.replace(b'example.Main', b'absent.Main'), HEADER+b'MIDlet-3: Third,,example.Main\r\n',
    b' orphan\r\n'+HEADER, HEADER+b'Control: x\0y\r\n'))
def test_missing_ambiguous_or_invalid_midlet_metadata_is_rejected(header):
    with pytest.raises(ValueError):
        module.inspect_jar(package(header))


@pytest.mark.parametrize('name', ('../escape', '/absolute', 'x/../../escape', 'x\\escape', 'a//b', 'a/./b'))
def test_unsafe_member_names_are_rejected_without_extracting(name):
    with pytest.raises(ValueError, match='member name'):
        module.inspect_jar(package(extra=((name, b'asset'),)))


def test_crc_corruption_is_rejected():
    payload = bytearray(package())
    # Damage central-directory CRC; the member read must check its own CRC.
    position = payload.index(b'PK\x01\x02')
    payload[position+16] ^= 1
    with pytest.raises(ValueError, match='CRC'):
        module.inspect_jar(bytes(payload))


def test_repeated_zip_member_and_unsupported_class_are_rejected():
    with pytest.warns(UserWarning), pytest.raises(ValueError, match='repeated'):
        module.inspect_jar(package(extra=(('example/Main.class', CLASS),)))
    with pytest.raises(ValueError, match='class header'):
        module.inspect_jar(package(class_data=b'not a class'))


def test_declared_member_count_and_expanded_size_are_checked_before_unbounded_read(monkeypatch):
    payload = package(extra=(('asset', b'A'*1024),))
    monkeypatch.setattr(module, 'MAX_MEMBERS', 2)
    with pytest.raises(ValueError, match='members'):
        module.inspect_jar(payload)
    monkeypatch.setattr(module, 'MAX_MEMBERS', 1024)
    monkeypatch.setattr(module, 'MAX_EXPANDED_BYTES', 1024)
    with pytest.raises(ValueError, match='expanded size'):
        module.inspect_jar(payload)


@pytest.mark.parametrize('payload', (b'', b'not ZIP', bytearray(b'ZIP'), None))
def test_non_archive_or_mutable_input_refuses(payload):
    with pytest.raises(ValueError):
        module.inspect_jar(payload)

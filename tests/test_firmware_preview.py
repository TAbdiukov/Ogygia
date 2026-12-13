"""The dashboard reads original artwork without a phone runtime."""

from hashlib import sha256
import os

from PIL import Image
import pytest

from phoneemu import firmware_preview


def test_previews_read_the_supplied_image_each_time(tmp_path, monkeypatch):
    source = tmp_path / 'image.bif'
    source.write_bytes(bytes((0, 255)))
    reads = []

    def decode(path):
        reads.append(path)
        return Image.frombytes('L', (2, 1), path.read_bytes()), 'lg-blue'

    monkeypatch.setattr(firmware_preview, 'load_device_entrypoint', lambda *_: decode)
    first = firmware_preview.capture_firmware_preview(source)
    source.write_bytes(bytes((255, 0)))
    second = firmware_preview.capture_firmware_preview(source)
    assert tuple(first.image.tobytes()) == (0, 255)
    assert tuple(second.image.tobytes()) == (255, 0)
    assert reads == [source, source]
    assert first.display_image().tobytes() != first.display_image('green').tobytes()
    assert first.display_image('grayscale') is first.image


@pytest.mark.parametrize('cancel', [True, False])
def test_stopped_extraction_is_never_published(tmp_path, monkeypatch, cancel):
    source = tmp_path / 'image.bif'
    source.write_bytes(b'firmware input')
    now = [0]
    monkeypatch.setattr(firmware_preview, 'monotonic', lambda: now[0])

    def decode(path):
        now[0] = 2
        return Image.new('RGB', (2, 1)), None

    monkeypatch.setattr(firmware_preview, 'load_device_entrypoint', lambda *_: decode)
    assert firmware_preview.capture_firmware_preview(
        source, timeout=10 if cancel else 1,
        cancelled=lambda: cancel and now[0] == 2) is None


@pytest.mark.parametrize('firmware_input,device,size,palette,digest', [
    ('W5200_FIRMWARE', 'lg-w5200', (128, 80), 'lg-blue',
     '63dd55741c1c5b8dc771ab4296f5ec2397e0ebdbf75b28d21f792c506e8310bd'),
    ('OT715_FIRMWARE', 'alcatel-ot715', (100, 150), 'ot715-blue',
     'd7d4f0526c0ee3b402abcf680bf19ae1710dabbae6bbc69c0a054f98d00ee237'),
    ('OT756_FIRMWARE', 'alcatel-ot756', (128, 160), None,
     'f01b878053c5e6880c40cdfb62d120834c91b6207c46d003315b3af25288372c'),
    ('OT208_FIRMWARE', 'alcatel-ot208', (128, 128), None,
     '8267607594879cd2b3eee081fb7836b8d4fd9c54aa51e36320f8070796fd083a'),
    ('OT208_UNLOCKED_FIRMWARE', 'alcatel-ot208', (128, 128), None,
     '8267607594879cd2b3eee081fb7836b8d4fd9c54aa51e36320f8070796fd083a'),
])
def test_preview_from_external_original_firmware(firmware_input, device, size, palette, digest):
    source = os.environ.get(firmware_input)
    if source is None:
        pytest.skip(f'Set {firmware_input} to the external firmware source')
    preview = firmware_preview.capture_firmware_preview(source)
    assert preview is not None
    assert (preview.device_id, preview.image.size, preview.default_palette) == (device, size, palette)
    assert preview.palette_affected == (palette is not None)
    assert sha256(preview.image.tobytes()).hexdigest() == digest
    if palette is None:
        assert preview.display_image('green') is preview.image
    else:
        assert preview.display_image().mode == 'RGB'
        assert preview.display_image('green').tobytes() != preview.display_image().tobytes()

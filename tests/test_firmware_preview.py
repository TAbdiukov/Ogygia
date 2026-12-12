"""Firmware-store previews come from a fresh native boot."""
import os
from types import SimpleNamespace

from PIL import Image
import pytest

from phoneemu import firmware_preview
from phoneemu.display import PixelFormat


def preview_fixture(tmp_path, monkeypatch, adapter):
    firmware = tmp_path / 'firmware.bif'
    firmware.write_bytes(b'firmware input')
    monkeypatch.setattr(firmware_preview, 'load_device_entrypoint',
                        lambda device_id, entrypoint: adapter)
    return firmware


def test_first_suitable_main_publication_wins_and_each_call_uses_a_fresh_boot(tmp_path, monkeypatch):
    boots = []

    def boot(firmware, output, capture):
        boots.append(output)
        (output / 'phone.nv').write_bytes(b'temporary phone storage')
        display = SimpleNamespace(frames={}, screen=lambda: SimpleNamespace(format=PixelFormat()))
        capture.watch_display(display, minimum_detail=4)

        def publish(name, detail, color):
            image = Image.new('L', (8, 8), 255)
            for x in range(detail):
                image.putpixel((x, 0), color)
            display.frames[name] = SimpleNamespace(image=image)
            display.trace('lcd', 'frame', display=name, changed=True)

        def step():
            publish('secondary', 6, 0)
            publish('main', 0, 0)
            publish('main', 1, 0)
            publish('main', 4, 32)
            publish('main', 5, 64)
            return 'budget_exhausted'

        capture.run(step)

    firmware = preview_fixture(tmp_path, monkeypatch, boot)
    for _ in range(2):
        preview = firmware_preview.capture_firmware_preview(firmware)
        assert preview.device_id == 'lg-w5200'
        assert preview.palette_affected
        assert preview.image.getextrema() == (32, 255)
    assert len(set(boots)) == 2 and all(not path.exists() for path in boots)
    assert firmware.read_bytes() == b'firmware input'


def test_color_preview_skips_uniform_frames_and_preserves_native_rgb(tmp_path, monkeypatch):
    def boot(firmware, output, capture):
        image = Image.new('RGB', (2, 1), (40, 50, 60))
        capture.offer(image, palette_affected=False)
        assert capture.preview is None
        image.putpixel((1, 0), (1, 2, 3))
        capture.offer(image, palette_affected=False)
        image.putpixel((1, 0), (0, 0, 0))

    firmware = preview_fixture(tmp_path, monkeypatch, boot)
    preview = firmware_preview.capture_firmware_preview(firmware, device_id='alcatel-ot756')
    assert preview.device_id == 'alcatel-ot756' and not preview.palette_affected
    assert preview.image.getpixel((1, 0)) == (1, 2, 3)


@pytest.mark.parametrize('stop', ['cancelled', 'timeout'])
def test_preview_stops_between_slices_and_cleans_up(tmp_path, monkeypatch, stop):
    now, outputs = [0], []
    monkeypatch.setattr(firmware_preview, 'monotonic', lambda: now[0])

    def boot(firmware, output, capture):
        outputs.append(output)

        def step():
            now[0] += 1
            return 'budget_exhausted'

        capture.run(step)

    firmware = preview_fixture(tmp_path, monkeypatch, boot)
    timeout = 10 if stop == 'cancelled' else 2
    preview = firmware_preview.capture_firmware_preview(
        firmware, timeout=timeout, cancelled=lambda: stop == 'cancelled' and now[0] == 2)
    assert preview is None and now[0] == 2
    assert len(outputs) == 1 and not outputs[0].exists()


@pytest.mark.parametrize('firmware_input, device, size, mode, palette_affected', [
    ('W5200_FIRMWARE', 'lg-w5200', (128, 128), 'L', True),
    ('OT715_FIRMWARE', 'alcatel-ot715', (100, 150), 'L', True),
    ('OT756_FIRMWARE', 'alcatel-ot756', (128, 160), 'RGB', False),
    ('OT208_FIRMWARE', 'alcatel-ot208', (128, 128), 'RGB', False),
    ('OT208_UNLOCKED_FIRMWARE', 'alcatel-ot208', (128, 128), 'RGB', False),
])
def test_preview_from_external_original_firmware(firmware_input, device, size, mode, palette_affected):
    source = os.environ.get(firmware_input)
    if source is None:
        pytest.skip(f'Set {firmware_input} to the external firmware source')
    preview = firmware_preview.capture_firmware_preview(source)
    assert preview is not None
    assert (preview.device_id, preview.image.size, preview.image.mode, preview.palette_affected) == (
        device, size, mode, palette_affected)
    assert any(low < high for low, high in preview.image.convert('RGB').getextrema())

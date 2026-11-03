"""Host audio controls do not select or change guest hardware policies."""
import pytest

from ot208 import cli
from ot208.profile import FIRMWARE_SHA256
from tests.test_ot208_launch_policy import arguments, stub_machine
from tests.test_ot208_shared_cli import install_window


def test_audio_flags_reach_shared_host_sink_settings(tmp_path, monkeypatch):
    stub_machine(monkeypatch, FIRMWARE_SHA256)
    windows = install_window(monkeypatch, [None, 'close'])
    assert cli.main([*arguments(tmp_path, window=True), '--mute', '--volume', '0.6']) == 0
    assert windows[0].settings['audio'] == dict(enabled=False, volume=0.6)


@pytest.mark.parametrize('value', ['-0.01', '1.01', 'nan', 'inf'])
def test_invalid_volume_rejects_before_constructing_a_phone(tmp_path, monkeypatch, value):
    instances = stub_machine(monkeypatch, FIRMWARE_SHA256)
    assert cli.main([*arguments(tmp_path), '--volume', value]) == 1
    assert instances == []

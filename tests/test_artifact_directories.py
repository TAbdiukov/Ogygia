"""Default captures are separated by machine while user output overrides remain free."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from phoneemu.artifacts import device_artifact_root
from ot208.cli import build_parser as ot208_parser
from ot715.cli import build_parser as ot_parser
from w5200.cli import build_parser as lg_parser
from test_ot715_cli import lifecycle  # noqa: F401


@pytest.mark.parametrize('parser,machine_id', [(ot_parser, 'alcatel-ot715'), (lg_parser, 'lg-w5200')])
def test_phone_default_and_explicit_capture_paths(parser, machine_id):
    expected = Path('artifacts') / 'devices' / machine_id / 'latest'
    assert Path(parser().parse_args(['external-image.dat']).output) == expected
    explicit = 'custom-captures/my-session'
    assert parser().parse_args(['external-image.dat', '--output', explicit]).output == explicit


def test_ot208_default_capture_path_uses_ogygia_app_data(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    old_captures = tmp_path / 'w5200emu' / 'ot208' / 'latest'
    old_captures.mkdir(parents=True)
    assert ot208_parser().parse_args(['external-image.dat']).output == (
        tmp_path / 'ogygia' / 'ot208' / 'latest')
    assert ot208_parser().parse_args(['external-image.dat', '--output', str(old_captures)]).output == old_captures


def test_future_devices_get_an_independent_capture_root_without_hardware_registration(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert device_artifact_root('future-phone') == Path('artifacts/devices/future-phone')
    assert device_artifact_root('future-phone') != device_artifact_root('alcatel-ot715')
    assert not device_artifact_root('future-phone').exists()


@pytest.mark.parametrize('machine_id', ['../lg-w5200', 'other/device', 'C:/captures', '', None])
def test_device_artifact_ids_cannot_escape_the_model_folder(machine_id):
    with pytest.raises(ValueError, match='machine ID'):
        device_artifact_root(machine_id)


def test_ot715_default_session_uses_its_capture_and_nvram_folder(lifecycle, tmp_path, monkeypatch):
    from ot715 import cli
    monkeypatch.chdir(tmp_path)
    assert cli.main(['external.dat', '--headless', '--max-quanta', '1']) == 0
    expected = device_artifact_root('alcatel-ot715') / 'latest'
    assert lifecycle.kwargs['output_dir'] == expected
    assert lifecycle.kwargs['nvram'] == expected / 'ot715.nv'
    assert (expected / 'summary.json').is_file()
    assert not (device_artifact_root('lg-w5200') / 'latest').exists()


def test_lg_default_session_uses_its_own_capture_folder(tmp_path, monkeypatch):
    from w5200 import cli
    monkeypatch.chdir(tmp_path)
    captures = []
    class Session:
        def __init__(self, firmware, config, output, categories, stop_at, *, startup_mode):
            captures.append(output)
            self.machine = SimpleNamespace(
                model_id='lg-w5200', at=SimpleNamespace(),
                run=lambda *args, **kwargs: 'budget_exhausted')
        def close(self, result): return {'result': result}
    monkeypatch.setattr(cli, 'RuntimeSession', Session)
    assert cli.main(['external.bif', '--headless', '--max-quanta', '1']) == 2
    assert captures == [(device_artifact_root('lg-w5200') / 'latest').as_posix()]

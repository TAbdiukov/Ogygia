"""Model routing contracts; synthetic identity fixtures never execute firmware."""
import argparse
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from phoneemu import device_definition as definitions
from phoneemu.at_interfaces import channels_for, list_channels, validate_requests
from w5200 import machine_selection as routing


def parsers():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('firmware', nargs='?')
    parser.add_argument('--profile')
    parser.add_argument('--config')
    parser.add_argument('--headless', action='store_true')
    return [parser]


@pytest.fixture
def identity_claim(tmp_path, monkeypatch):
    """Exercise routing with a claimed identity, not a fake supported binary."""
    image = tmp_path / 'routing-only.bin'
    image.write_bytes(b'synthetic model-routing fixture, never executed')
    original = routing.load_device_entrypoint

    def entrypoint(device_id, name='cli'):
        if device_id == 'alcatel-ot756' and name == 'image_identity':
            return lambda path: Path(path) == image
        return original(device_id, name)

    monkeypatch.setattr(routing, 'load_device_entrypoint', entrypoint)
    return image


@pytest.mark.parametrize('device_id', [device_id for device_id in definitions.device_ids()
                                       if device_id != 'alcatel-ot756'])
def test_known_ot756_identity_rejects_every_registered_foreign_model(identity_claim, device_id):
    with pytest.raises(ValueError, match=f'belongs to alcatel-ot756.*requested device is {device_id}'):
        routing.select_machine(['--machine', device_id, str(identity_claim)], parsers())


@pytest.mark.parametrize('selector', [[], ['--machine', 'auto']])
def test_ot756_identity_requires_explicit_selection_until_detection_is_enabled(identity_claim, selector):
    with pytest.raises(ValueError, match='requires explicit --machine alcatel-ot756'):
        routing.select_machine([*selector, str(identity_claim)], parsers())


@pytest.mark.parametrize('selector', [['--machine', 'alcatel-ot756'],
                                     ['--profile', 'alcatel-ot756']])
def test_explicit_ot756_preserves_forwarded_options(identity_claim, selector):
    arguments = [*selector, str(identity_claim), '--headless']
    machine, forwarded, detected = routing.select_machine(arguments, parsers())
    assert machine == 'alcatel-ot756'
    assert forwarded == (arguments[2:] if selector[0] == '--machine' else arguments)
    assert detected is False


def test_no_image_identity_matches_preserve_default_lg_routing(tmp_path):
    image = tmp_path / 'unknown.bin'
    image.write_bytes(b'not a supported handset image')
    arguments = [str(image), '--headless']
    assert routing.select_machine(arguments, parsers()) == ('lg-w5200', arguments, False)


def test_ambiguous_registered_identity_claims_fail_before_routing(tmp_path, monkeypatch):
    image = tmp_path / 'routing-only.bin'
    image.write_bytes(b'synthetic identity conflict; never executed')
    monkeypatch.setattr(routing, 'MACHINES', ('candidate-a', 'candidate-b'))
    monkeypatch.setattr(routing, 'get_device_definition',
                        lambda model: SimpleNamespace(entrypoints={'image_identity': 'test:identity'}))
    monkeypatch.setattr(routing, 'load_device_entrypoint', lambda *args: lambda path: True)
    with pytest.raises(ValueError, match='Ambiguous firmware identity: candidate-a, candidate-b'):
        routing.select_machine(['--machine', 'candidate-a', str(image)], parsers())


def test_ot756_contract_keeps_unproved_host_services_unavailable():
    contract = definitions.get_device_definition('alcatel-ot756')
    assert 'detector' not in contract.entrypoints
    assert contract.entrypoints['image_identity'] == 'ot756.firmware:is_ot756'
    assert not contract.host_defaults['native_poll_cache']
    assert not contract.host_defaults['allow_any_input']
    assert not channels_for('alcatel-ot756')
    assert 'No implemented AT channels.' in list_channels('alcatel-ot756')
    with pytest.raises(ValueError, match='Unknown AT channel'):
        validate_requests(channels_for('alcatel-ot756'), [('wired', 'socket', None, None)])


def test_external_ot756_identity_rejects_foreign_device_selection():
    filename = os.environ.get('OT756_FIRMWARE')
    if filename is None:
        pytest.skip('Set OT756_FIRMWARE to the supported external OT-756 raw image')
    from ot756.firmware import is_ot756
    image = Path(filename)
    assert image.is_file(), 'OT756_FIRMWARE must name an existing image'
    assert is_ot756(image), 'OT756_FIRMWARE does not match the supported OT-756 image'
    for device_id in definitions.device_ids():
        if device_id == 'alcatel-ot756':
            continue
        with pytest.raises(ValueError, match='belongs to alcatel-ot756'):
            routing.select_machine(['--machine', device_id, str(image)], parsers())

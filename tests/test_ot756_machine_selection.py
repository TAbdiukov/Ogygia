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
    original = definitions.load_device_entrypoint

    def entrypoint(device_id, name='cli'):
        if device_id == 'alcatel-ot756' and name in ('image_identity', 'detector'):
            return lambda path: Path(path) == image
        return original(device_id, name)

    monkeypatch.setattr(definitions, 'load_device_entrypoint', entrypoint)
    return image


@pytest.mark.parametrize('device_id', [device_id for device_id in definitions.device_ids()
                                       if device_id != 'alcatel-ot756'])
def test_known_ot756_identity_rejects_every_registered_foreign_model(identity_claim, device_id):
    with pytest.raises(ValueError, match=f'belongs to alcatel-ot756.*requested device is {device_id}'):
        routing.select_machine(['--machine', device_id, str(identity_claim)], parsers())


@pytest.mark.parametrize('selector', [[], ['--machine', 'auto']])
def test_ot756_exact_identity_uses_its_registered_detector(identity_claim, selector):
    arguments = [*selector, str(identity_claim), '--headless']
    assert routing.select_machine(arguments, parsers()) == (
        'alcatel-ot756', [str(identity_claim), '--headless'], True)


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
    candidates = ('candidate-a', 'candidate-b')
    monkeypatch.setattr(routing, 'MACHINES', candidates)
    monkeypatch.setattr(definitions, 'device_ids', lambda: candidates)
    monkeypatch.setattr(definitions, 'get_device_definition',
                        lambda model: SimpleNamespace(entrypoints={'image_identity': f'test:{model}'}))
    monkeypatch.setattr(definitions, 'load_device_entrypoint', lambda *args: lambda path: True)
    with pytest.raises(ValueError, match='Ambiguous firmware identity: candidate-a, candidate-b'):
        routing.select_machine(['--machine', 'candidate-a', str(image)], parsers())


def test_ot756_contract_keeps_unproved_host_services_unavailable():
    """AT uses its own original producer, while raw UART remains a separate option."""
    contract = definitions.get_device_definition('alcatel-ot756')
    assert contract.entrypoints['detector'] == contract.entrypoints['image_identity']
    assert contract.snapshot()['firmware']['automatic_detection'] is True
    assert contract.entrypoints['image_identity'] == 'ot756.firmware:is_ot756'
    assert not contract.host_defaults['native_poll_cache']
    assert not contract.host_defaults['allow_any_input']
    channels = channels_for('alcatel-ot756')
    assert tuple(channel.id for channel in channels) == ('wired', 'uart0', 'uart1')
    assert channels[0].protocol == 'at' and all(channel.protocol == 'raw' for channel in channels[1:])
    assert all(channel.endpoints == ('console', 'stdio', 'socket') for channel in channels)
    assert channels[0].adapter == 'ot756.uart_interface:WiredATInterface'
    assert channels[0].exclusive_group == channels[1].exclusive_group == 'ot756-uart0'
    assert 'raw' in list_channels('alcatel-ot756')
    with pytest.raises(ValueError, match='Unknown AT channel'):
        validate_requests(channels, [('unknown-port', 'socket', None, None)])
    with pytest.raises(ValueError, match='exclusive hardware'):
        validate_requests(channels, [('wired', 'socket', None, None),('uart0','socket',None,None)])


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


@pytest.mark.parametrize('selector', [[], ['--machine', 'auto']])
def test_external_supported_image_is_detected_without_a_profile_file(selector):
    filename = os.environ.get('OT756_FIRMWARE')
    if filename is None:
        pytest.skip('Set OT756_FIRMWARE to the supported external OT-756 raw image')
    from ot756.firmware import load_ot756
    image = Path(filename)
    load_ot756(image)  # Explicitly configured invalid firmware is a failure.
    assert routing.select_machine([*selector, str(image), '--headless'], parsers()) == (
        'alcatel-ot756', [str(image), '--headless'], True)


def test_same_size_and_vectors_without_exact_digest_do_not_select_ot756(tmp_path):
    import struct
    from ot756.firmware import IMAGE_SIZE, VECTOR_OFFSET, VECTOR_TARGETS, is_ot756
    image = tmp_path / 'alcatel-ot756.bin'
    data = bytearray(IMAGE_SIZE)
    struct.pack_into('<16I', data, VECTOR_OFFSET, *((0xE59FF018,) * 8 + VECTOR_TARGETS))
    image.write_bytes(data)
    assert is_ot756(image) is False
    assert routing.select_machine([str(image), '--headless'], parsers()) == (
        'lg-w5200', [str(image), '--headless'], False)

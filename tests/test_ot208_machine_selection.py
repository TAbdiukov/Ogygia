"""OT-208 registration and exact external-image routing, without fake firmware."""
import json
import os
from pathlib import Path

import pytest

from ot208 import firmware
from phoneemu import device_definition as definitions
from phoneemu.at_interfaces import channels_for, list_channels
from w5200 import cli as launcher
from w5200 import machine_selection as routing


def parsers():
    return [definitions.load_device_entrypoint(device_id, 'parser')()
            for device_id in definitions.device_ids()]


@pytest.fixture
def identity_claim(tmp_path, monkeypatch):
    image = tmp_path / 'routing-fixture.unrelated-extension'
    image.write_bytes(b'Only a synthetic routing claim; never executed as firmware')
    original = routing.load_device_entrypoint

    def entrypoint(device_id, name='cli'):
        if device_id == 'alcatel-ot208' and name in ('image_identity', 'detector'):
            return lambda path: Path(path) == image
        return original(device_id, name)

    monkeypatch.setattr(routing, 'load_device_entrypoint', entrypoint)
    return image


def test_contract_exposes_only_implemented_entrypoints_and_separate_open_milestones():
    contract = definitions.get_device_definition('alcatel-ot208')
    assert contract.entrypoints['detector'] == contract.entrypoints['image_identity'] == 'ot208.firmware:is_ot208'
    assert contract.entrypoints['state_adapter'] == 'ot208.state:state_adapter'
    channels = channels_for(contract.id)
    assert [(channel.id, channel.protocol) for channel in channels] == [
        ('wired', 'at'), ('uart0', 'raw'), ('uart1', 'raw')]
    assert 'Wired AT' in list_channels(contract.id)
    data = contract.snapshot()
    assert data['firmware']['compatibility_sha256'] == firmware.IMAGE_SHA256
    assert data['firmware']['bundled'] is False
    assert data['cpu']['silicon'] is None and data['cpu']['silicon_confidence'] == 'UNKNOWN'
    assert data['cpu']['clock_hz'] is None
    assert data['host_defaults']['timing_mode'] == 'deterministic'
    frame = next(record for record in data['peripherals'] if record['name'] == 'Native first ALCATEL startup frame')
    assert frame['confidence'] == 'CONFIRMED'
    assert 'remain open' in frame['limits']


@pytest.mark.parametrize('selector', [[], ['--machine', 'auto']])
def test_exact_identity_selects_ot208_independently_of_filename(identity_claim, selector):
    arguments = [*selector, '--headless', '--output', 'captures', str(identity_claim)]
    assert routing.select_machine(arguments, parsers()) == (
        'alcatel-ot208', ['--headless', '--output', 'captures', str(identity_claim)], True)


@pytest.mark.parametrize('device_id', [device_id for device_id in definitions.device_ids()
                                       if device_id != 'alcatel-ot208'])
def test_known_ot208_identity_rejects_foreign_explicit_model(identity_claim, device_id):
    with pytest.raises(ValueError, match=f'belongs to alcatel-ot208.*requested device is {device_id}'):
        routing.select_machine(['--machine', device_id, str(identity_claim)], parsers())


def test_explicit_machine_removes_only_machine_selector_and_retains_options(identity_claim):
    arguments = ['--machine', 'alcatel-ot208', '--headless', str(identity_claim),
                 '--stop-at', 'first-frame', '--set', 'mode=strict']
    assert routing.select_machine(arguments, parsers()) == ('alcatel-ot208', arguments[2:], False)


def test_profile_selector_reaches_model_parser_without_becoming_a_firmware_path(identity_claim):
    arguments = ['--profile', 'alcatel-ot208', '--headless', str(identity_claim)]
    assert routing.select_machine(arguments, parsers()) == ('alcatel-ot208', arguments, False)
    selected = definitions.load_device_entrypoint('alcatel-ot208', 'parser')().parse_args(arguments)
    assert selected.profile == 'alcatel-ot208' and selected.firmware == identity_claim


def test_config_machine_selector_is_validated_by_model_settings(tmp_path):
    config = tmp_path / 'model.json'
    config.write_text(json.dumps({'machine': 'alcatel-ot208'}), encoding='utf8')
    arguments = ['--config', str(config), '--headless', 'external.raw']
    assert routing.select_machine(arguments, parsers()) == ('alcatel-ot208', arguments, False)
    profile = definitions.load_device_entrypoint('alcatel-ot208', 'settings')(config)
    assert profile.machine == 'alcatel-ot208'


def test_conflicting_explicit_machine_and_profile_fail_before_dispatch(identity_claim):
    with pytest.raises(ValueError, match='Conflicting machine selectors'):
        routing.select_machine(['--machine', 'alcatel-ot208', '--profile', 'lg-w5200',
                                str(identity_claim)], parsers())


def test_main_launcher_dispatches_auto_detection_to_model_cli(identity_claim, monkeypatch, capsys):
    import ot208.cli
    calls = []
    monkeypatch.setattr(ot208.cli, 'main', lambda arguments: calls.append(arguments) or 19)
    arguments = [str(identity_claim), '--headless', '--stop-at', 'first-frame']
    assert launcher.main(arguments) == 19
    assert calls == [arguments]
    assert 'Detected Alcatel OT-208 firmware' in capsys.readouterr().out


def test_different_suffix_size_or_hash_cannot_claim_ot208(tmp_path):
    for name, data in [('ot208.bin', b'Unrelated input'),
                       ('same-size.unrelated', bytes(firmware.IMAGE_SIZE))]:
        image = tmp_path / name
        image.write_bytes(data)
        assert firmware.is_ot208(image) is False
        with pytest.raises(ValueError, match='validated external 4 MiB'):
            firmware.validate_image(data)
    assert firmware.is_ot208(tmp_path / 'missing.bin') is False
    assert firmware.is_ot208(tmp_path) is False


def test_external_exact_image_is_recognized_and_wrong_model_rejected():
    filename = os.environ.get('OT208_FIRMWARE')
    if filename is None:
        pytest.skip('Set OT208_FIRMWARE to the supported external OT-208 image')
    image = Path(filename)
    assert image.is_file(), 'OT208_FIRMWARE must name an existing image'
    firmware.validate_image(image.read_bytes())
    assert firmware.is_ot208(image)
    assert routing.select_machine([str(image), '--headless'], parsers()) == (
        'alcatel-ot208', [str(image), '--headless'], True)
    for device_id in definitions.device_ids():
        if device_id != 'alcatel-ot208':
            with pytest.raises(ValueError, match='belongs to alcatel-ot208'):
                routing.select_machine(['--machine', device_id, str(image)], parsers())


@pytest.mark.parametrize('variable', ['OT208_UNLOCKED_FIRMWARE', 'OT208_UNLOCKED_ARCHIVE'])
def test_external_alnl1_input_detects_ot208_and_rejects_a_wrong_model(variable):
    from ot208.variant import UNLOCKED_IMAGE_SHA256, load_unlocked

    source = os.environ.get(variable)
    if not source:
        pytest.skip(f'Set {variable} to the verified external ALNL1 input')
    assert load_unlocked(source)[0].sha256 == UNLOCKED_IMAGE_SHA256
    arguments = [source, '--headless', '--sim']
    assert routing.select_machine(arguments, parsers()) == ('alcatel-ot208', arguments, True)
    with pytest.raises(ValueError, match='belongs to alcatel-ot208.*requested device is lg-w5200'):
        routing.select_machine(['--machine', 'lg-w5200', *arguments], parsers())

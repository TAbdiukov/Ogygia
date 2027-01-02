"""Bundled registry contracts and editable host settings stay separate."""
import json

import pytest

from phoneemu import device_definition as definitions


def test_bundled_models_and_entrypoints_are_discoverable_and_immutable():
    assert definitions.device_ids() == (
        'alcatel-ot208', 'alcatel-ot311', 'alcatel-ot715', 'alcatel-ot756', 'lg-w5200')
    for device_id in definitions.device_ids():
        contract = definitions.get_device_definition(device_id)
        assert contract.id == device_id
        assert callable(definitions.load_device_entrypoint(device_id, 'machine'))
        assert callable(definitions.load_device_entrypoint(device_id, 'settings'))
        if 'firmware_preview' in contract.entrypoints:
            assert callable(definitions.load_device_entrypoint(device_id, 'firmware_preview'))
        if contract.media_extensions:
            assert callable(definitions.load_device_entrypoint(device_id, 'media_library'))
            assert callable(definitions.load_device_entrypoint(device_id, 'media_render'))
        parser = definitions.load_device_entrypoint(device_id, 'parser')()
        assert parser.parse_args(['external-firmware.bin', '--headless']).headless
        with pytest.raises(TypeError):
            contract.entrypoints['cli'] = 'untrusted.module:execute'
        with pytest.raises(TypeError):
            contract.data['cpu']['backend'] = 'unknown'
        editable = contract.snapshot()
        editable['host_defaults']['rotation'] = 90
        assert contract.host_defaults['rotation'] == 0


def test_device_without_media_player_is_omitted_from_discovery(tmp_path, monkeypatch):
    from phoneemu.player_media import player_devices

    device_id = 'lg-w5200'
    contract = definitions.get_device_definition(device_id).snapshot()
    del contract['media_player']
    del contract['entrypoints']['media_library']
    del contract['entrypoints']['media_render']
    device_dir = tmp_path / device_id
    device_dir.mkdir()
    (device_dir / 'definition.json').write_text(json.dumps(contract), encoding='utf8')
    monkeypatch.setattr(definitions, 'definition_directory', lambda: tmp_path)
    assert definitions.get_device_definition(device_id).media_extensions == ()
    assert player_devices() == ()


def test_metadata_indexes_the_actual_backend_and_single_memory_authority():
    from w5200.models.lg_w5200.profile import DEFAULT

    ot = definitions.get_device_definition('alcatel-ot715').snapshot()
    lg = definitions.get_device_definition('lg-w5200').snapshot()
    assert lg['cpu']['backend'] == DEFAULT['cpu']['model']
    assert ot['cpu']['backend'] == 'TI925T'
    # An execution backend and compatible instruction set identify neither
    # the original handset ASIC nor its oscillator.
    assert ot['cpu']['architecture'] == 'ARMv4T'
    assert ot['cpu']['silicon'] is None
    assert ot['cpu']['silicon_confidence'] == 'UNKNOWN'
    assert ot['cpu']['silicon_hypothesis'] == 'ARM7TDMI'
    assert ot['cpu']['silicon_hypothesis_confidence'] == 'TENTATIVE'
    assert ot['cpu']['clock_hz'] is None
    assert lg['memory'][0]['settings_authority'].endswith(':DEFAULT.memory')
    assert ot['memory'][0]['symbol_authority'] == 'src/ot715/hardware.py'
    assert all('base' not in entry for entry in lg['memory'] + ot['memory'])


@pytest.mark.parametrize('device_id,version', [('lg-w5200', 1), ('alcatel-ot715', 3),
                                             ('alcatel-ot756', 2), ('alcatel-ot311', 1)])
def test_state_adapter_is_selected_by_the_bundled_contract(device_id, version):
    adapter = definitions.load_device_entrypoint(device_id, 'state_adapter')()
    assert adapter.MODEL == device_id
    assert adapter.VERSION == version
    assert callable(adapter.before_save)
    assert callable(adapter.construct)


@pytest.mark.parametrize('device_id', ['../lg-w5200', 'LG-W5200', '', 'future-phone'])
def test_unknown_or_path_like_model_cannot_select_arbitrary_files(device_id):
    with pytest.raises(ValueError):
        definitions.get_device_definition(device_id)


@pytest.mark.parametrize('device_id,rotation_controls,poll_cache', [
    ('lg-w5200', False, True), ('alcatel-ot715', True, True), ('alcatel-ot756', False, False)])
def test_host_defaults_use_phone_numpad_and_device_rotation_preference(device_id, rotation_controls, poll_cache):
    settings = definitions.load_host_settings(device_id)
    assert settings == dict(numpad_arrangement='phone', rotation_controls=rotation_controls,
                            rotation=0, save_state_directory='savestates',
                            timing_mode='auto', native_poll_cache=poll_cache, allow_any_input=False,
                            at_socket_host='127.0.0.1', at_socket_port=0)


@pytest.mark.parametrize('extension, text', [
    ('.json', '{"rotation_controls": false, "rotation": 90, "numpad_arrangement": "original"}'),
    ('.toml', 'rotation_controls = false\nrotation = 90\nnumpad_arrangement = "original"\n'),
])
def test_user_host_preferences_and_overrides_do_not_rewrite_contract(tmp_path, extension, text):
    path = tmp_path / ('host' + extension)
    path.write_text(text, encoding='utf8')
    before = definitions.get_device_definition('alcatel-ot715').definition_path.read_bytes()
    settings = definitions.load_host_settings('alcatel-ot715', path,
                                               ['rotation=270', 'save_state_directory=local states'])
    assert settings == dict(numpad_arrangement='original', rotation_controls=False,
                            rotation=270, save_state_directory='local states',
                            timing_mode='auto', native_poll_cache=True, allow_any_input=False,
                            at_socket_host='127.0.0.1', at_socket_port=0)
    assert before == definitions.get_device_definition('alcatel-ot715').definition_path.read_bytes()


@pytest.mark.parametrize('override', [
    'rotation=45', 'rotation=true', 'rotation_controls=1', 'numpad_arrangement=unknown',
    'save_state_directory=', 'cpu.backend=ARM926', 'entrypoints.cli=evil:run', 'rotation',
    'timing_mode=turbo', 'timing_mode=true', 'native_poll_cache=1', 'allow_any_input=1',
    'at_socket_host=localhost', 'at_socket_host=', 'at_socket_port=true',
    'at_socket_port=-1', 'at_socket_port=65536',
    'screen_palette=sepia', 'screen_palette=null', 'screen_palette=["green"]',
])
def test_invalid_or_hardware_host_overrides_are_rejected(override):
    with pytest.raises(ValueError):
        definitions.load_host_settings('alcatel-ot715', overrides=[override])


@pytest.mark.parametrize('custom', [{'cpu': {'model': 'ARM926'}}, [], {'rotation': None}])
def test_host_config_allowlist_is_enforced(tmp_path, custom):
    path = tmp_path / 'host.json'
    path.write_text(json.dumps(custom), encoding='utf8')
    with pytest.raises(ValueError):
        definitions.load_host_settings('lg-w5200', path)


def test_palette_config_can_set_a_startup_preference(tmp_path):
    path = tmp_path / 'host.toml'
    path.write_text('screen_palette = "siemens-c45"\n', encoding='utf8')
    assert definitions.load_host_settings('lg-w5200', path)['screen_palette'] == 'siemens-c45'
    assert definitions.load_host_settings(
        'alcatel-ot715', path, ['screen_palette=one-day'])['screen_palette'] == 'one-day'
    assert definitions.load_host_settings(
        'alcatel-ot715', path, ['screen_palette=amber'])['screen_palette'] == 'amber'


def test_explicit_host_values_override_legacy_model_preferences(tmp_path):
    base = {'numpad_arrangement': 'original'}
    assert definitions.load_host_settings('lg-w5200', base=base)['numpad_arrangement'] == 'original'
    path = tmp_path / 'host.json'
    path.write_text('{"numpad_arrangement": "phone"}', encoding='utf8')
    assert definitions.load_host_settings('lg-w5200', path, base=base)['numpad_arrangement'] == 'phone'
    assert definitions.load_host_settings('lg-w5200', path, ['numpad_arrangement=original'],
                                          base=base)['numpad_arrangement'] == 'original'
    assert base == {'numpad_arrangement': 'original'}
    with pytest.raises(ValueError):
        definitions.load_host_settings('lg-w5200', base={'cpu': {}})


@pytest.mark.parametrize('mode', ['auto', 'realtime', 'deterministic'])
def test_timing_mode_and_poll_cache_have_explicit_opt_out(mode):
    settings = definitions.load_host_settings('alcatel-ot715',
        overrides=[f'timing_mode={mode}', 'native_poll_cache=false'])
    assert settings['timing_mode'] == mode
    assert settings['native_poll_cache'] is False


@pytest.mark.parametrize('mutation', ['schema', 'identity', 'entrypoint', 'missing-parser', 'confidence',
                                     'confidence-type', 'evidence-type', 'host', 'media-extension', 'media-render', 'media-declaration'])
def test_malformed_installed_contract_fails_before_import(tmp_path, monkeypatch, mutation):
    value = definitions.get_device_definition('lg-w5200').snapshot()
    if mutation == 'schema':
        value['schema_version'] = 999
    elif mutation == 'identity':
        value['id'] = 'another-device'
    elif mutation == 'entrypoint':
        value['entrypoints']['cli'] = '../../execute'
    elif mutation == 'missing-parser':
        del value['entrypoints']['parser']
    elif mutation == 'confidence':
        value['cpu']['confidence'] = 'unlabeled guess'
    elif mutation == 'confidence-type':
        value['cpu']['confidence'] = ['CONFIRMED']
    elif mutation == 'evidence-type':
        value['cpu']['evidence'] = [7]
    elif mutation == 'media-extension':
        value['media_player']['extensions'] = ['.MMF']
    elif mutation == 'media-render':
        del value['entrypoints']['media_render']
    elif mutation == 'media-declaration':
        del value['media_player']
    else:
        value['host_defaults']['memory_base'] = 0
    path = tmp_path / 'lg-w5200' / 'definition.json'
    path.parent.mkdir()
    path.write_text(json.dumps(value), encoding='utf8')
    monkeypatch.setattr(definitions, 'definition_directory', lambda: tmp_path)
    with pytest.raises(ValueError):
        definitions.get_device_definition('lg-w5200')


def test_frozen_registry_uses_internal_package_data_not_working_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(definitions.sys, 'frozen', True, raising=False)
    monkeypatch.setattr(definitions.sys, '_MEIPASS', str(tmp_path), raising=False)
    assert definitions.definition_directory() == tmp_path / 'devices'


@pytest.mark.parametrize('mutation', ['duplicate', 'empty-endpoints', 'invalid-endpoint',
                                     'invalid-adapter', 'unknown-field', 'invalid-id'])
def test_malformed_at_capabilities_fail_before_import(tmp_path, monkeypatch, mutation):
    value = definitions.get_device_definition('lg-w5200').snapshot()
    channel = value['at_channels'][0]
    if mutation == 'duplicate':
        value['at_channels'].append(dict(channel))
    elif mutation == 'empty-endpoints':
        channel['endpoints'] = []
    elif mutation == 'invalid-endpoint':
        channel['endpoints'] = ['stdin']
    elif mutation == 'invalid-adapter':
        channel['adapter'] = '../execute'
    elif mutation == 'unknown-field':
        channel['auto_enable'] = True
    else:
        channel['id'] = '../channel'
    path = tmp_path / 'lg-w5200' / 'definition.json'
    path.parent.mkdir()
    path.write_text(json.dumps(value), encoding='utf8')
    monkeypatch.setattr(definitions, 'definition_directory', lambda: tmp_path)
    with pytest.raises(ValueError, match='AT channels'):
        definitions.get_device_definition('lg-w5200')


def test_socket_preferences_are_separate_from_endpoint_enablement(tmp_path):
    path = tmp_path / 'host.toml'
    path.write_text('at_socket_host = "::1"\nat_socket_port = 5200\n', encoding='utf8')
    settings = definitions.load_host_settings('lg-w5200', path)
    assert settings['at_socket_host'] == '::1'
    assert settings['at_socket_port'] == 5200
    assert 'at_enabled' not in settings


@pytest.mark.parametrize('device_id', ['lg-w5200', 'alcatel-ot715'])
def test_bundled_channels_advertise_separate_graphical_and_command_line_endpoints(device_id):
    channel, = definitions.get_device_definition(device_id).at_channels
    assert tuple(channel['endpoints']) == ('console', 'stdio', 'socket')
    parser = definitions.load_device_entrypoint(device_id, 'parser')()
    assert parser.parse_args(['external.bin', '--at-stdio', channel['id']]).at_stdio == [channel['id']]

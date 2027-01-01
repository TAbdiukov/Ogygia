"""Launcher routing by OT-715 format evidence; synthetic headers never execute."""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
from types import SimpleNamespace

import pytest

from ot715 import cli as ot_cli
from ot715.hardware import VECTOR_OFFSET, VECTOR_TARGETS
from w5200 import cli as lg_cli


def write_ot_layout(path, *, size=VECTOR_OFFSET + 0x1000):
    # A sparse format fixture contains only vector instructions/literals from
    # the public hardware declaration, not the supplied firmware or its code.
    with path.open('wb') as stream:
        stream.seek(VECTOR_OFFSET)
        stream.write(struct.pack('<16I', *((0xE59FF018,) * 8 + VECTOR_TARGETS)))
        stream.truncate(size)
    return path


@pytest.fixture
def ot_layout(tmp_path):
    return write_ot_layout(tmp_path / 'renamed-phone.bin')


def select(arguments):
    from w5200.machine_selection import select_machine
    return select_machine(arguments, [lg_cli.build_parser(), ot_cli.build_parser()])


@pytest.fixture
def routes(monkeypatch):
    calls = []

    def ot_main(arguments):
        calls.append(('alcatel-ot715', list(arguments)))
        return 17

    class Session:
        def __init__(self, firmware, config, output, categories, stop_at, *, startup_mode):
            calls.append(('lg-w5200', firmware, config))
            self.machine = SimpleNamespace(
                model_id='lg-w5200', at=SimpleNamespace(),
                run=lambda *args, **kwargs: 'budget_exhausted')

        def close(self, result):
            return {'result': result}

    monkeypatch.setattr(ot_cli, 'main', ot_main)
    monkeypatch.setattr(lg_cli, 'RuntimeSession', Session)
    return calls


@pytest.mark.parametrize('size', [VECTOR_OFFSET + 0x1000, 0x600000])
def test_ot715_detector_uses_known_vectors_and_machine_size_bounds(tmp_path, size):
    from ot715.hardware import matches_firmware
    assert matches_firmware(write_ot_layout(tmp_path / 'no-phone-extension', size=size))


@pytest.mark.parametrize('mutation', ['opcode', 'target', 'short', 'oversized', 'plain-dat'])
def test_ot715_detector_rejects_suffix_only_and_near_matches(tmp_path, mutation):
    from ot715.hardware import matches_firmware
    path = write_ot_layout(tmp_path / 'alcatel-looking.dat')
    if mutation == 'plain-dat':
        path.write_bytes(b'Unrelated data file')
    elif mutation in ('opcode', 'target'):
        with path.open('r+b') as stream:
            stream.seek(VECTOR_OFFSET + (0 if mutation == 'opcode' else 32))
            stream.write(b'\x00\x00\x00\x00')
    else:
        with path.open('r+b') as stream:
            stream.truncate(VECTOR_OFFSET + 0xFFF if mutation == 'short' else 0x600001)
    assert not matches_firmware(path)


def test_ot715_detector_missing_path_or_directory_is_not_a_machine_match(tmp_path):
    from ot715.hardware import matches_firmware
    assert not matches_firmware(tmp_path / 'missing.dat')
    assert not matches_firmware(tmp_path)


@pytest.mark.parametrize('ordering', ['firmware-first', 'options-first', 'equals-options'])
def test_automatic_ot715_routing_preserves_argument_order_and_values(ot_layout, tmp_path, routes, ordering):
    output, nvram = str(tmp_path / 'output'), str(tmp_path / 'phone.nv')
    options = ['--headless', '--output', output, '--quantum', '13', '--max-quanta', '2',
               '--trace', 'bootstrap,poll', '--nvram', nvram,
               '--fresh-nvram', '--read-only-nvram']
    if ordering == 'firmware-first':
        arguments = [str(ot_layout), *options]
    elif ordering == 'options-first':
        arguments = [*options, str(ot_layout)]
    else:
        arguments = ['--headless', f'--output={output}', '--quantum=13', '--max-quanta=2',
                     '--trace=bootstrap,poll', f'--nvram={nvram}', str(ot_layout)]
    assert lg_cli.main(arguments) == 17
    assert routes == [('alcatel-ot715', arguments)]
    assert '--factory-resource-fallback' not in routes[0][1]


def test_automatic_routing_uses_sys_argv_when_main_has_no_argument(ot_layout, routes, monkeypatch):
    arguments = ['--headless', str(ot_layout)]
    monkeypatch.setattr(sys, 'argv', ['ogygia.exe', *arguments])
    assert lg_cli.main() == 17
    assert routes == [('alcatel-ot715', arguments)]


@pytest.mark.parametrize('ordering', ['firmware-first', 'options-first', 'equals-options'])
def test_stdio_channel_argument_is_not_mistaken_for_firmware(ot_layout, routes, ordering):
    options = ['--at-stdio', 'wired', '--headless']
    if ordering == 'firmware-first':
        arguments = [str(ot_layout), *options]
    elif ordering == 'options-first':
        arguments = [*options, str(ot_layout)]
    else:
        arguments = ['--at-stdio=wired', '--headless', str(ot_layout)]
    assert select(arguments) == ('alcatel-ot715', arguments, True)
    assert lg_cli.main(arguments) == 17
    assert routes == [('alcatel-ot715', arguments)]


@pytest.mark.parametrize('hint', ['--machine=alcatel-ot715', '--profile=alcatel-ot715'])
def test_explicit_model_retains_stdio_argument_before_unknown_firmware(routes, hint):
    arguments = ['--at-stdio', 'wired', hint, '--headless', 'external-phone.raw']
    forwarded = [argument for argument in arguments if not argument.startswith('--machine=')]
    assert select(arguments) == ('alcatel-ot715', forwarded, False)
    assert lg_cli.main(arguments) == 17
    assert routes == [('alcatel-ot715', forwarded)]


def test_auto_stdio_detection_banner_does_not_enter_native_stdout(ot_layout, routes, capsys):
    assert lg_cli.main(['--at-stdio', 'wired', '--headless', str(ot_layout)]) == 17
    output = capsys.readouterr()
    assert output.out == ''
    assert '[Ogygia] Detected Alcatel OT-715 firmware' in output.err
    assert routes == [('alcatel-ot715', ['--at-stdio', 'wired', '--headless', str(ot_layout)])]


@pytest.mark.parametrize('suffix', ['.bif', '.dat', '.bin'])
def test_non_ot715_input_preserves_default_lg_configuration(tmp_path, routes, suffix):
    path = tmp_path / ('legacy' + suffix)
    # A valid synthetic BIF header remains LG even when renamed to .dat.
    path.write_bytes(struct.pack('<II', 0x01000000, 0x01000004) + b'\x00' * 4)
    assert lg_cli.main([str(path), '--headless']) == 2
    assert len(routes) == 1 and routes[0][0:2] == ('lg-w5200', str(path))
    assert routes[0][2]['boot']['image_base'] is None
    assert routes[0][2]['boot']['format'] == 'auto'


@pytest.mark.parametrize('selector', [
    ['--machine', 'alcatel-ot715'], ['--machine=alcatel-ot715'],
    ['--mach', 'alcatel-ot715'], ['--mach=alcatel-ot715'],
    ['--profile', 'alcatel-ot715'], ['--profile=alcatel-ot715'],
])
@pytest.mark.parametrize('leading', [True, False])
def test_explicit_ot715_hints_work_on_either_side_of_firmware(routes, selector, leading):
    remainder = ['unavailable.raw', '--headless']
    arguments = selector + remainder if leading else remainder + selector
    expected = [item for item in arguments if item not in ('--machine', '--mach', 'alcatel-ot715')]
    if selector[0].startswith(('--machine=', '--mach=')):
        expected = [item for item in arguments if not item.startswith(('--machine=', '--mach='))]
    elif selector[0].startswith('--profile'):
        expected = arguments
    assert lg_cli.main(arguments) == 17
    assert routes == [('alcatel-ot715', expected)]


@pytest.mark.parametrize('hint', ['machine', 'profile'])
def test_explicit_lg_selection_takes_precedence_over_ot715_detection(ot_layout, routes, hint):
    arguments = [f'--{hint}', 'lg-w5200', str(ot_layout), '--headless']
    assert lg_cli.main(arguments) == 2
    assert routes[0][0:2] == ('lg-w5200', str(ot_layout))
    assert select(arguments)[2] is False


def test_ot715_config_can_select_machine_without_a_filename_convention(tmp_path, routes):
    config = tmp_path / 'custom.json'
    config.write_text(json.dumps({'machine': 'alcatel-ot715'}), encoding='utf8')
    arguments = ['--config', str(config), '--headless', 'unavailable.firmware']
    assert lg_cli.main(arguments) == 17
    assert routes == [('alcatel-ot715', arguments)]
    assert select(arguments)[2] is False


@pytest.mark.parametrize('bad_config', ['missing', 'malformed'])
def test_config_read_and_parse_errors_remain_for_selected_loader(tmp_path, ot_layout, bad_config):
    config = tmp_path / 'config.json'
    if bad_config == 'malformed':
        config.write_text('{ invalid JSON', encoding='utf8')
    arguments = ['--config', str(config), str(ot_layout), '--headless']
    assert select(arguments) == ('alcatel-ot715', arguments, True)


@pytest.mark.parametrize('hints', [
    ['--machine', 'lg-w5200', '--profile', 'alcatel-ot715'],
    ['--machine', 'alcatel-ot715', '--profile', 'lg-w5200'],
    ['--machine', 'lg-w5200', '--config'],
    ['--profile', 'lg-w5200', '--config'],
])
def test_contradictory_explicit_model_hints_are_rejected(tmp_path, hints):
    config = tmp_path / 'ot-profile.json'
    config.write_text(json.dumps({'machine': 'alcatel-ot715'}), encoding='utf8')
    arguments = [*hints]
    if arguments[-1] == '--config':
        arguments.append(str(config))
    arguments.append('unavailable.firmware')
    with pytest.raises(ValueError):
        select(arguments)


def test_auto_hint_is_removed_and_matching_explicit_hints_are_preserved(tmp_path, ot_layout):
    config = tmp_path / 'ot-profile.json'
    config.write_text(json.dumps({'machine': 'alcatel-ot715'}), encoding='utf8')
    arguments = [str(ot_layout), '--machine=auto', '--profile=alcatel-ot715', '--config', str(config)]
    assert select(arguments) == ('alcatel-ot715', [arguments[0], *arguments[2:]], False)


def test_dash_prefixed_firmware_after_separator_is_not_a_machine_option(tmp_path, monkeypatch, routes):
    monkeypatch.chdir(tmp_path)
    write_ot_layout(tmp_path / '--machine')
    arguments = ['--headless', '--', '--machine']
    assert select(arguments) == ('alcatel-ot715', arguments, True)
    assert lg_cli.main(arguments) == 17
    assert routes == [('alcatel-ot715', arguments)]


def test_dash_prefixed_stdio_firmware_after_separator_keeps_normal_diagnostics(
        tmp_path, monkeypatch, routes, capsys):
    monkeypatch.chdir(tmp_path)
    write_ot_layout(tmp_path / '--at-stdio')
    arguments = ['--headless', '--', '--at-stdio']
    assert select(arguments) == ('alcatel-ot715', arguments, True)
    assert lg_cli.main(arguments) == 17
    output = capsys.readouterr()
    assert '[Ogygia] Detected Alcatel OT-715 firmware' in output.out
    assert output.err == ''
    assert routes == [('alcatel-ot715', arguments)]


@pytest.mark.parametrize('arguments,expected', [
    (['--help'], 'lg-w5200'),
    (['--machine=alcatel-ot715', '--help'], 'alcatel-ot715'),
    (['--profile=alcatel-ot715', '--help'], 'alcatel-ot715'),
])
def test_help_does_not_require_a_firmware_argument(arguments, expected):
    machine, forwarded, detected = select(arguments)
    assert machine == expected and '--help' in forwarded and not detected


@pytest.mark.parametrize('flags,enabled', [([], True), (['--no-factory-resource-fallback'], False)],
                         ids=['default-compatible', 'explicit-strict'])
def test_external_ot715_auto_launch_uses_default_hle_and_honors_strict_override(tmp_path, flags, enabled):
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to an external original OT-715 raw image')
    firmware = Path(filename)
    before = hashlib.sha256(firmware.read_bytes()).hexdigest()
    output = tmp_path / 'auto-ot715'
    assert lg_cli.main([str(firmware), '--headless', '--output', str(output), *flags,
                        '--stop-at', 'MILESTONE_OS_BOOTSTRAP', '--max-quanta', '2000']) == 0
    summary = json.loads((output / 'summary.json').read_text(encoding='utf8'))
    assert summary['machine'] == 'alcatel-ot715'
    for milestone in ('MILESTONE_RESET_VECTOR', 'MILESTONE_RESET_HANDLER',
                      'MILESTONE_THUMB_BOOTSTRAP', 'MILESTONE_OS_BOOTSTRAP'):
        assert summary['milestones'][milestone]
    assert summary['factory_resources']['active'] is enabled
    assert summary['profile']['factory_resource_fallback'] is enabled
    assert hashlib.sha256(firmware.read_bytes()).hexdigest() == before

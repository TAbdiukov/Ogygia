"""Synthetic contracts and external native reset checks, explicitly separated."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

from ot756.board import Board
from ot756.cli import main, validate_paths
from ot756.firmware import IMAGE_SHA256, IMAGE_SIZE, is_ot756, load_ot756
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile, load_profile
from phoneemu.errors import Trap


@pytest.fixture
def firmware():
    filename = os.environ.get('OT756_FIRMWARE')
    if not filename:
        pytest.skip('Set OT756_FIRMWARE to the external validated OT-756 binary')
    path = Path(filename)
    # Explicitly configured bad inputs are failures, never skipped checks.
    assert path.is_file(), 'OT756_FIRMWARE points to a missing/non-file input'
    load_ot756(path)
    return path


@pytest.mark.parametrize('name,value', [('machine', 'alcatel-ot715'), ('quantum', True),
    ('quantum', 0), ('quantum', 1000001), ('virtual_reset_remap', 1), ('startup_latch', 1)])
def test_profile_rejects_foreign_and_unbounded_policy(name, value):
    with pytest.raises(ValueError):
        OT756Profile(**{name: value})


def test_profile_unknown_fields_and_bad_input_fail(tmp_path):
    config = tmp_path / 'profile.json'
    config.write_text('{"enable_cyberpoint":true}')
    with pytest.raises(ValueError):
        load_profile(config)
    config.write_text('[]')
    with pytest.raises(ValueError):
        load_profile(config)
    with pytest.raises(FileNotFoundError):
        load_profile(tmp_path / 'missing')


def test_identity_and_loader_reject_synthetic_wrong_images(tmp_path):
    path = tmp_path / 'phone.bin'
    assert not is_ot756(path)
    assert not is_ot756(tmp_path)
    path.write_bytes(b'not a phone')
    assert not is_ot756(path)
    with pytest.raises(ValueError, match='Unsupported OT-756'):
        load_ot756(path)
    with pytest.raises(ValueError, match='owned raw-image mapping'):
        load_ot756(path, base=0x03000000)


def test_strict_board_preserves_width_and_never_uses_write_as_ready():
    def cpu_register(index):
        assert index == 15
        return 0x1234

    owner = SimpleNamespace(context=lambda: dict(pc=0x1234, state='ARM', mode=19),
                            trace=lambda *args, **kwargs: None, profile=OT756Profile(),
                            cpu=SimpleNamespace(reg=cpu_register), firmware=SimpleNamespace(sha256=IMAGE_SHA256))
    board = Board(owner)
    owner.board = board
    mailbox_before = board.dsp_mailbox.summary()
    board.write(0x06002000, 2, 0x8400)
    assert board.configuration[0x06002000] == 0x8400
    assert board.read(0x06002000, 2) == 0x8400
    assert board.timers.elapsed_ticks == 0 and board.interrupts.causes == 0
    with pytest.raises(Trap, match='configuration storage.*width=4'):
        board.write(0x06002000, 4, 0x8400)
    for address in (0x06000000, 0x06003800, 0x0600FFFF):
        with pytest.raises(Trap):
            board.read(address, 1)
    # Binary ARM B6AECC and Thumb B477DC use different legitimate widths.
    assert board.read(0x0600080C, 4) == board.read(0x0600080C, 2) == 0
    for width in (1, 8):
        with pytest.raises(Trap):
            board.read(0x0600080C, width)
    assert board.dsp_mailbox.summary() == mailbox_before


def test_output_and_storage_aliases_fail_before_output_open(tmp_path):
    firmware = tmp_path / 'trace.jsonl'
    firmware.write_bytes(b'input')
    with pytest.raises(ValueError, match='aliases'):
        validate_paths(firmware, tmp_path, tmp_path / 'phone.nv')
    with pytest.raises(ValueError, match='separate'):
        validate_paths(firmware, tmp_path / 'other', firmware)
    alias = tmp_path / 'hardlink'
    os.link(firmware, alias)
    with pytest.raises(ValueError, match='separate'):
        validate_paths(firmware, tmp_path / 'other', alias)
    assert firmware.read_bytes() == b'input'


def test_installed_runtime_manifest_does_not_require_checkout_or_git(tmp_path, monkeypatch):
    import ot756.cli as cli
    def missing(*args, **kwargs):
        raise FileNotFoundError('git unavailable')
    monkeypatch.setattr(cli.subprocess, 'run', missing)
    assert cli.tree_identity()['revision'] is None
    monkeypatch.setattr(cli, '__file__', str(tmp_path / 'package' / 'ot756' / 'cli.py'))
    identity = cli.tree_identity()
    assert identity['code_fingerprint'] is None and 'package_version' in identity


def test_milestone_report_alias_is_diagnostic_not_budget_exhaustion(tmp_path, monkeypatch):
    import importlib.util
    script = Path(__file__).resolve().parents[1] / 'scripts' / 'validate_ot756_milestones.py'
    spec = importlib.util.spec_from_file_location('ot756_milestone_test', script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    firmware = tmp_path / 'input.bin'
    firmware.write_bytes(b'synthetic protected input')
    target = tmp_path / 'milestone-report.json'
    os.link(firmware, target)
    monkeypatch.setattr(module, 'load_ot756', lambda path: SimpleNamespace(path=Path(path)))
    with pytest.raises(SystemExit) as error:
        module.main([str(firmware), '--scenario', 'game', '--output', str(tmp_path)])
    assert error.value.code == 1
    assert firmware.read_bytes() == b'synthetic protected input'


@pytest.mark.parametrize('options', [[], ['--headless', '--sim'],
    ['--headless', '--host-set', 'allow_any_input=true'], ['--headless', '--realtime'],
    ['--headless', '--volume', '0.5'], ['--headless', '--max-quanta', '0']])
def test_invalid_host_or_missing_firmware_does_not_create_output(tmp_path, options):
    output = tmp_path / 'output'
    assert main(['nonexistent.firmware', '--output', str(output), *options]) == 1
    assert not output.exists()


def test_external_native_reset_relocates_without_host_scatter(firmware, tmp_path):
    machine = OT756Machine(firmware, output=tmp_path, stop_at='RUNTIME_RELOCATION')
    assert machine.cpu.reg(15) == 0 and machine.cpu.cpsr == 0xD3
    assert machine.read(0xD0C8, 32) == bytes(32)
    assert machine.read(0, 32) == machine.read(0x03C00000, 32)
    assert machine.run(10000) == 'RUNTIME_RELOCATION'
    assert machine.remapped and machine.cpu.reg(15) == 0x03C00868
    assert machine.milestones['RESET_HANDLER']
    assert machine.read(0x13924, 64) == machine.firmware.data[0xFD2E80:0xFD2EC0]
    assert not (tmp_path / 'ot756.nv').exists()
    assert hashlib.sha256(firmware.read_bytes()).hexdigest() == IMAGE_SHA256


def test_external_disabled_virtual_remap_stops_before_original_store(firmware, tmp_path):
    machine = OT756Machine(firmware, replace(OT756Profile(), virtual_reset_remap=False), output=tmp_path)
    with pytest.raises(Trap, match='physical remap unresolved'):
        machine.run(10000)
    assert machine.cpu.reg(15) == 0x03B6AE38
    assert machine.cpu.reg(2) == 0 and not machine.remapped


def test_external_kernel_entry_and_native_bank_setup(firmware, tmp_path):
    from phoneemu.savestates import export_context
    machine = OT756Machine(firmware, output=tmp_path, stop_at='KERNEL_ENTRY')
    assert machine.run(10000) == 'KERNEL_ENTRY'
    context = export_context(machine.cpu.save(), machine.cpu)
    assert context['banks'][str(0x12)]['registers'][5] == 0x3C2FC
    for mode in (0x17, 0x1B):
        assert context['banks'][str(mode)]['registers'][5] == 0x0315F570
    assert machine.cpu.cpsr & 0x3F == 0x33
    assert machine.cpu.reg(13) == 0x2ACC
    assert machine.board.interrupts.depth == 1
    reset = machine.reset()
    assert reset.cpu.reg(15) == 0 and not reset.remapped
    assert reset.flash.path == machine.flash.path
    assert machine.cpu.reg(15) == 0x03B7FC50


def test_external_state_roundtrip_and_foreign_identity_rejection(firmware, tmp_path):
    from phoneemu.savestates import load_state, save_state
    from ot756.state import dispose
    machine = OT756Machine(firmware, output=tmp_path, stop_at='RUNTIME_RELOCATION')
    assert machine.run(10000) == 'RUNTIME_RELOCATION'
    snapshot = machine.cpu.snapshot()
    path = tmp_path / 'state.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert restored.cpu.snapshot() == snapshot
    assert restored.board.machine is restored and restored.remapped
    assert restored.read(0xD0C8, 0x1B17C) == machine.read(0xD0C8, 0x1B17C)
    assert restored.flash.path == machine.flash.path
    other = OT756Machine(firmware, replace(OT756Profile(), startup_latch=0x10), output=tmp_path / 'other')
    before = other.cpu.snapshot()
    with pytest.raises(ValueError, match='different device'):
        load_state(other, path)
    assert other.cpu.snapshot() == before
    dispose(restored)


def test_external_reset_retains_live_native_stop_boundary(firmware, tmp_path):
    machine = OT756Machine(firmware, output=tmp_path, stop_at='KERNEL_ENTRY',
                          fresh=True, read_only=True)
    assert machine.run(10000) == 'KERNEL_ENTRY'
    before = machine.cpu.snapshot()
    reset = machine.reset()
    assert reset.stop_at == 'KERNEL_ENTRY'
    assert reset.cpu.reg(15) == 0 and not reset.milestones
    assert reset.run(10000) == 'KERNEL_ENTRY'
    assert reset.cpu.reg(15) == 0x03B7FC50
    assert machine.cpu.snapshot() == before
    assert not reset.flash.path.exists()


def test_external_load_uses_live_stop_boundary_instead_of_archived_boundary(firmware, tmp_path):
    from phoneemu.savestates import load_state, save_state
    source = OT756Machine(firmware, output=tmp_path / 'source',
                         stop_at='RUNTIME_RELOCATION', fresh=True, read_only=True)
    assert source.run(10000) == 'RUNTIME_RELOCATION'
    path = tmp_path / 'relocated.ppst'
    save_state(source, path)
    active = OT756Machine(firmware, output=tmp_path / 'active', stop_at='KERNEL_ENTRY',
                         fresh=True, read_only=True)
    before = active.cpu.snapshot()
    restored = load_state(active, path)
    assert restored.stop_at == 'KERNEL_ENTRY'
    assert restored.cpu.snapshot() == source.cpu.snapshot()
    assert restored.run(10000) == 'KERNEL_ENTRY'
    assert restored.cpu.reg(15) == 0x03B7FC50
    assert active.cpu.snapshot() == before
    assert not active.flash.path.exists()


def test_external_native_unbacked_target_stops_with_original_thunk_evidence(firmware, tmp_path):
    machine = OT756Machine(firmware, OT756Profile(rom_library_hle=False), output=tmp_path)
    with pytest.raises(Trap, match='0x0400ec10'):
        machine.run(10000)
    assert machine.milestones['KERNEL_ENTRY']
    assert machine.cpu.reg(15) == 0x0400EC10
    assert machine.cpu.cpsr & 0x3F == 0x33
    assert machine.cpu.reg(14) == 0x03B42297
    assert [machine.cpu.reg(index) for index in range(3)] == [0x03163D94, 0, 0x2C]
    assert machine.read(0x10E98, 4) == machine.firmware.data[0xFD03F4:0xFD03F8]
    assert machine.u32(0x10EB8) == 0x0400EC11
    assert not machine.flash.path.exists()


def test_external_nor_bus_owns_commands_and_pending_state(firmware, tmp_path):
    from ot756.flash import BASE, PROGRAM_TICKS
    from phoneemu.savestates import save_state, load_state
    machine = OT756Machine(firmware, output=tmp_path)
    def command(value):
        machine.write(BASE, value.to_bytes(2, 'little'))
    for value in (0xFF, 0x60, 0xD0, 0xFF, 0x40, 0x70):
        command(value)
    # 0x70 was data in the active program phase, not a status-select command.
    assert machine.flash.pending['value'] == 0x70
    assert machine.read(BASE, 2) == b'\0\0'
    assert not machine.flash.path.exists()
    path = tmp_path / 'pending.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert restored.flash.pending == machine.flash.pending
    assert not machine.flash.path.exists()
    restored.flash.advance(PROGRAM_TICKS)
    restored.flash.write(BASE, 2, 0xFF)
    assert restored.read(BASE, 2) == b'\x70\x00'
    cold = OT756Machine(firmware, output=tmp_path)
    assert cold.cpu.reg(15) == 0 and cold.read(BASE, 2) == b'\x70\x00'
    assert machine.flash.pending is not None
    assert machine.read(0x03C00000, 32) == machine.firmware.data[0xC00000:0xC00020]


@pytest.mark.parametrize('read_only', [False, True])
def test_external_reset_retains_state_rewound_nor_without_reloading_or_writing_disk(
        firmware, tmp_path, read_only):
    """Controlled storage/state lifecycle; no native setting or boot claim."""
    from ot756.flash import BASE, PROGRAM_TICKS
    from phoneemu.savestates import load_state, save_state
    machine = OT756Machine(firmware, output=tmp_path, fresh=True)
    baseline = machine.flash.read(BASE, 2)
    state = tmp_path / 'baseline.ppst'
    save_state(machine, state)
    for value in (0xFF, 0x60, 0xD0, 0xFF, 0x40, 0x70):
        machine.flash.write(BASE, 2, value)
    machine.flash.advance(PROGRAM_TICKS)
    durable = machine.flash.path.read_bytes()
    active = OT756Machine(firmware, output=tmp_path, read_only=read_only)
    assert active.flash.read(BASE, 2) == 0x70
    loaded = load_state(active, state)
    assert loaded.flash.read(BASE, 2) == baseline
    before = loaded.flash.snapshot()
    reset = loaded.reset()
    assert reset.flash.read(BASE, 2) == baseline
    assert reset.flash.sectors is not loaded.flash.sectors
    assert reset.flash.path == loaded.flash.path
    assert reset.flash.read_only is read_only
    assert reset.cpu.reg(15) == 0 and not reset.remapped
    assert loaded.flash.snapshot() == before
    assert reset.flash.path.read_bytes() == durable


def test_external_reset_retains_committed_nor_and_cancels_only_unfinished_work(firmware, tmp_path):
    """A replacement reset cannot publish or persist an unfinished program."""
    from ot756.flash import BASE, PROGRAM_TICKS
    machine = OT756Machine(firmware, output=tmp_path, fresh=True)
    for value in (0xFF, 0x60, 0xD0, 0xFF, 0x40, 0x70):
        machine.flash.write(BASE, 2, value)
    machine.flash.advance(PROGRAM_TICKS)
    machine.flash.write(BASE, 2, 0xFF)
    machine.flash.write(BASE + 2, 2, 0x40)
    machine.flash.write(BASE + 2, 2, 0)
    machine.flash.advance(1)
    durable = machine.flash.path.read_bytes()
    before = machine.flash.snapshot()
    reset = machine.reset()
    assert reset.flash.read(BASE, 4) == 0xFFFF0070
    assert reset.flash.pending is None and reset.flash.phase is None and not reset.flash.unlocked
    assert machine.flash.snapshot() == before
    assert reset.flash.path.read_bytes() == durable


@pytest.mark.parametrize('corruption', ['unimplemented-register', 'configuration-width',
    'transaction-container', 'transaction-record', 'core-counter', 'instruction-container',
    'instruction-record'])
def test_external_malformed_board_and_core_archives_reject_before_session_change(
        firmware, tmp_path, corruption):
    from phoneemu.savestates import load_state, save_state
    from ot756.flash import BASE
    machine = OT756Machine(firmware, output=tmp_path, fresh=True)
    path = tmp_path / 'valid.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    nodes = manifest['graph']['nodes']
    board = next(node for node in nodes if node.get('cls') == 'ot756.board.Board')
    core = next(node for node in nodes if node.get('cls') == 'ot756.machine.OT756Machine')
    if corruption.startswith('configuration') or corruption == 'unimplemented-register':
        configuration = nodes[board['attrs']['configuration']['ref']]
        configuration['items'] = [[0x06008038, 0]] if corruption == 'unimplemented-register' else [
            [0x06008000, 0x10000]]
    elif corruption == 'transaction-container':
        board['attrs']['transactions'] = 1
    elif corruption == 'transaction-record':
        nodes[board['attrs']['transactions']['ref']]['items'] = [1]
    elif corruption == 'core-counter':
        core['attrs']['requested_instructions'] = 'invalid counter'
    elif corruption == 'instruction-container':
        core['attrs']['recent_instructions'] = 1
    else:
        nodes[core['attrs']['recent_instructions']['ref']]['items'] = [1]
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path / 'malformed.ppst'
    with zipfile.ZipFile(bad, 'w') as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    before_cpu, before_flash = machine.cpu.snapshot(), machine.flash.snapshot()
    with pytest.raises(ValueError, match='Invalid OT756 saved'):
        load_state(machine, bad)
    assert machine.cpu.snapshot() == before_cpu
    assert machine.flash.snapshot() == before_flash and not machine.flash.path.exists()
    with pytest.raises(Trap, match='unimplemented MMIO read'):
        machine.board.read(0x06008038, 2)

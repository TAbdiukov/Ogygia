"""Controlled console boundary checks. Native replay evidence is documented separately."""
import struct
from zipfile import ZipFile

import pytest
from unicorn import UC_HOOK_CODE

from ot756 import cli, java_exceptions, session, state
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_cli_defaults import launch, window_fixture  # noqa: F401
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401


def exit_context(machine, *, origin=0x02F37955, status=127):
    machine.w32(java_exceptions.JUMP_BUFFER, 0x03010100)
    machine.w32(java_exceptions.EXIT_STATUS, 0x03010200)
    machine.w32(0x03010200, status & 0xFFFFFFFF)
    machine.cpu.set_reg(0, 0x03010100)
    machine.cpu.set_reg(1, status & 0xFFFFFFFF)
    machine.cpu.set_reg(5, 0x03010300)
    machine.cpu.set_reg(13, 0x03010400)
    machine.cpu.set_reg(14, origin)
    machine.cpu.branch(java_exceptions.EXIT_JUMP | 1)


def text_node(machine, address, name, *, key=0):
    value = name.encode()
    machine.write(address, struct.pack('<IHH', 0, len(value), key) + value)
    return address


def observed_metadata(machine):
    machine.w32(0x03010300, 0x03010500)
    machine.w32(0x03010500, 0x03010600)
    package = text_node(machine, 0x03010700, 'java/lang')
    simple = text_node(machine, 0x03010800, 'IllegalStateException')
    machine.write(0x03010608, struct.pack('<II', package, simple))
    method = bytearray(28)
    struct.pack_into('<H', method, 0, 91)
    struct.pack_into('<I', method, 4, 0x03010B00)
    struct.pack_into('<H', method, 16, 64)
    struct.pack_into('<I', method, 24, 0x03010600)
    machine.write(0x03010A00, method)
    machine.w32(java_exceptions.PUBLISHED_IP, 0x03010B0F)
    machine.w32(java_exceptions.PUBLISHED_IP + 0x10, 0x03010900)
    machine.w32(0x0301090C, 0x03010A00)
    machine.w32(java_exceptions.INTERN_TABLE, 0x03010C00)
    machine.w32(0x03010C00 + 8 + 4 * 91,
                text_node(machine, 0x03011000, 'startApp', key=91))


def test_one_exit_hook_reports_exception_and_bounded_context_without_writing_guest(
        controlled_library, monkeypatch, capsys):
    machine = controlled_library
    exit_context(machine)
    observed_metadata(machine)
    hooks = []
    hook_add = machine.uc.hook_add

    def capture(kind, callback, **bounds):
        hooks.append((kind, bounds))
        return hook_add(kind, callback, **bounds)

    monkeypatch.setattr(machine.uc, 'hook_add', capture)
    reporter = java_exceptions.attach(machine)
    assert hooks == [(UC_HOOK_CODE, dict(begin=java_exceptions.EXIT_JUMP,
                                        end=java_exceptions.EXIT_JUMP))]
    snapshot = (export_context(machine.cpu.save()), machine.memory.host_write_generation)
    reporter._observe(machine.uc, java_exceptions.EXIT_JUMP, 2, None)
    assert (export_context(machine.cpu.save()), machine.memory.host_write_generation) == snapshot
    streams = capsys.readouterr()
    assert streams.out == ''
    assert 'java.lang.IllegalStateException (uncaught exception, VM status 127' in streams.err
    assert 'native PC 0x02F37950' in streams.err
    assert 'published Java frame java/lang/IllegalStateException.startApp+0xF' in streams.err
    state.dispose(machine)
    assert reporter.hook is None


@pytest.mark.parametrize('case', ['normal exit', 'throw entry', 'wrong status', 'wrong jump target'])
def test_observer_ignores_unqualified_exits(controlled_library, case):
    machine = controlled_library
    messages = []
    reporter = java_exceptions.attach(machine, messages.append)
    exit_context(machine, origin=0x02F2D437 if case == 'normal exit' else 0x02F37955)
    if case == 'wrong status':
        machine.cpu.set_reg(1, 0)
    if case == 'wrong jump target':
        machine.cpu.set_reg(0, 0x03010500)
    site = 0x02F37758 if case == 'throw entry' else java_exceptions.EXIT_JUMP
    reporter._observe(machine.uc, site, 2, None)
    assert messages == []


def test_bad_exception_and_frame_metadata_are_omitted_without_reading_device_memory(
        controlled_library, monkeypatch):
    machine = controlled_library
    exit_context(machine)
    machine.w32(0x03010300, 0x02000000)
    machine.w32(java_exceptions.PUBLISHED_IP + 0x10, 0x02000000)
    messages = []
    reporter = java_exceptions.attach(machine, messages.append)
    read = machine.memory.read

    def ordinary_only(address, size):
        assert address < 0x02000000 or address >= 0x03000000
        return read(address, size)

    monkeypatch.setattr(machine.memory, 'read', ordinary_only)
    reporter._observe(machine.uc, java_exceptions.EXIT_JUMP, 2, None)
    assert len(messages) == 1 and 'unknown Java exception' in messages[0]
    assert 'published Java frame' not in messages[0]


def test_native_fatal_allocation_requires_saved_caller(controlled_library):
    machine = controlled_library
    exit_context(machine, origin=java_exceptions.FATAL_RETURN)
    messages = []
    reporter = java_exceptions.attach(machine, messages.append)
    reporter._observe(machine.uc, java_exceptions.EXIT_JUMP, 2, None)
    assert not messages
    machine.w32(machine.cpu.reg(13) + 4, java_exceptions.HEAP_OOM_RETURN)
    reporter._observe(machine.uc, java_exceptions.EXIT_JUMP, 2, None)
    assert len(messages) == 1 and 'OutOfMemoryError (fatal VM allocation' in messages[0]


def test_reporter_is_host_only_and_rebinds_after_restore(controlled_library, tmp_path):
    machine = controlled_library
    messages = []
    original = java_exceptions.attach(machine, messages.append)
    archive = tmp_path / 'state.ppst'
    save_state(machine, archive)
    with ZipFile(archive) as data:
        assert b'JavaExceptionReporter' not in data.read('manifest.json')
    restored = load_state(machine, archive)
    java_exceptions.rebind(machine, restored)
    assert original.hook is None
    exit_context(restored)
    reporter = java_exceptions._OBSERVERS[restored]
    reporter._observe(restored.uc, java_exceptions.EXIT_JUMP, 2, None)
    assert len(messages) == 1
    state.dispose(restored)
    assert reporter.hook is None


@pytest.mark.parametrize('headless', [True, False])
def test_ordinary_cli_owns_reporter_lifetime(launch, monkeypatch, headless):
    lifecycle = []
    monkeypatch.setattr(java_exceptions, 'attach', lambda machine: lifecycle.append(('attach', machine)))
    monkeypatch.setattr(java_exceptions, 'detach', lambda machine: lifecycle.append(('detach', machine)))
    assert cli.main(launch.arguments + (['--headless'] if headless else [])) == (2 if headless else 0)
    assert lifecycle == [('attach', launch.machines[0]), ('detach', launch.machines[0])]


@pytest.mark.parametrize('action', ['reset_requested', 'load_state_requested'])
def test_window_moves_reporter_to_adopted_guest(monkeypatch, tmp_path, action):
    old, replacement, _, _, settings = window_fixture(monkeypatch, tmp_path, [action, None])
    rebinds = []
    monkeypatch.setattr(java_exceptions, 'rebind', lambda a, b: rebinds.append((a, b)))
    adopted, _, status, _ = session.run_windowed(old, settings, max_quanta=0)
    assert adopted is replacement and status == 0 and rebinds == [(old, replacement)]

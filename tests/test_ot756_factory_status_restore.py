"""Original FT17 busy loads keep every guest instruction and service write."""
from dataclasses import replace

import pytest
from unicorn import UC_HOOK_CODE

from ot756.flash import FACTORY_START, PROGRAM_TICKS
from ot756.nor_byte_tail import COPY_BASE, COPY_RAW, COPY_SIZE
from phoneemu.savestates import load_state, save_state
from test_ot756_flash import unlock, program
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_poll_yield import guest_state


LOAD, NEXT = 0x3C708, 0x3C70A


def busy(m, load=LOAD):
    m.profile = replace(m.profile, virtual_epoch_policy='instruction-budget')
    m.memory.write_code(COPY_BASE, m.firmware.data[COPY_RAW:COPY_RAW+COPY_SIZE])
    m.flash.read_only = False
    unlock(m.flash, FACTORY_START)
    program(m.flash, FACTORY_START, 0)
    m.cpu.set_reg(5, FACTORY_START)
    m.cpu.set_reg(6, 1)
    m.cpu.branch(load | 1)
    return m


@pytest.mark.parametrize('load', [0x3C6D2, LOAD])
def test_original_load_and_cmp_continue_without_backend_retry(controlled_library, load):
    m = busy(controlled_library, load)
    before = m.flash.snapshot(), m.board.timers.counter
    entry = m.instruction_entries
    m.cpu.run(2)
    assert m.cpu.reg(15) == load+4 and m.cpu.reg(0) == 0
    assert m.instruction_entries == entry+2
    assert m.pending is None and m.flash_execute._retry is None
    assert (m.flash.snapshot(), m.board.timers.counter) == before
    assert not m.flash_execute._pending and m.flash_execute._pending_reads_only is False
    assert m.read(FACTORY_START, 2) == m.flash.protected_backing_bytes(FACTORY_START, 2)


@pytest.mark.parametrize('load', [0x3C6D2, LOAD])
def test_legacy_retains_original_status_restore_stop_and_retry(controlled_library, load):
    m = busy(controlled_library, load)
    m.profile = replace(m.profile, virtual_epoch_policy='legacy-yields')
    m.cpu.run(2)
    assert m.cpu.reg(15) == load+2 and m.pending == ('nor_execute_retry', None)
    assert m.flash_execute._retry is not None


@pytest.mark.parametrize('change', ['write-origin', 'wrong-next', 'code', 'r0', 'r5',
    'ready', 'not-factory', 'pending-kind', 'ram-repair', 'crossing', 'foreign-owner'])
def test_unsafe_context_uses_original_restore_retry_path(controlled_library, monkeypatch, change):
    m = busy(controlled_library)
    view = m.flash_execute
    # Actual load installs the temporary busy-status shadow; stop at the next
    # code callback before the pending restoration observer is dispatched.
    observed = []
    original = view._continue_status_read
    def checked(address, width):
        if change == 'write-origin': view._pending_reads_only = False
        elif change == 'wrong-next': address += 2
        elif change == 'code': m.memory.write_code(COPY_BASE, b'\0\0')
        elif change == 'r0': m.cpu.set_reg(0, 1)
        elif change == 'r5': m.cpu.set_reg(5, FACTORY_START+2)
        elif change == 'ready': m.flash.status = 0x80
        elif change == 'not-factory': view._pending[0] = (0x02EF2F58, 2)
        elif change == 'pending-kind': m.flash.pending['kind'] = 'foreign'
        elif change == 'ram-repair': view._ram_pending[0x51000] = m.read(0x51000, 1)[0]
        elif change == 'crossing': view._crossing.append((FACTORY_START, FACTORY_START+2))
        elif change == 'foreign-owner': m.flash._commit_observer = None
        answer = original(address, width)
        observed.append(answer)
        return answer
    monkeypatch.setattr(view, '_continue_status_read', checked)
    m.cpu.run(2)
    assert observed == [False]
    assert m.pending == ('nor_execute_retry', None) and m.cpu.reg(15) == NEXT
    assert view._retry is not None and not view._pending and not view._ram_pending


def test_equal_instruction_budget_keeps_all_guest_state_and_busy_checkpoint(controlled_library, tmp_path, monkeypatch):
    m = busy(controlled_library)
    # A synthetic fragment declares the call/loop register prerequisites; the
    # actual copied original instructions are retained in full and execute.
    m.cpu.set_reg(1, 0x50); m.cpu.set_reg(2, 1); m.cpu.set_reg(4, 0xFFFF)
    m.cpu.set_reg(13, 0x500F0); m.cpu.set_reg(14, 0x50001)
    m.write(0x500F0, bytes(32))
    source = tmp_path / 'busy.ppst'; save_state(m, source)
    a, b = load_state(m, source), load_state(m, source)
    # Full native poll body includes the original timer service stores; both
    # machines see the same device epoch after exactly this work allowance.
    with monkeypatch.context() as patch:
        patch.setattr(a.flash_execute, '_continue_status_read', lambda *args: False)
        assert a.run(1, quantum=32, device_ticks=1) == 'budget_exhausted'
    assert b.run(1, quantum=32, device_ticks=1) == 'budget_exhausted'
    assert a.instruction_entries == b.instruction_entries
    assert guest_state(a) == guest_state(b)
    assert a.board.timers.service_writes == b.board.timers.service_writes
    assert a.flash.pending['remaining'] == b.flash.pending['remaining'] == PROGRAM_TICKS-1
    path = tmp_path / 'after.ppst'; save_state(b, path)
    c = load_state(b, path)
    assert guest_state(a) == guest_state(b) == guest_state(c)


@pytest.mark.parametrize('owner', ['machine', 'memory'])
def test_replaced_code_reader_is_not_called_and_keeps_original_retry(controlled_library, monkeypatch, owner):
    m = busy(controlled_library)
    called = []
    def foreign(*args):
        called.append(args)
        m.cpu.set_reg(0, 123)
        return m.firmware.data[COPY_RAW:COPY_RAW+COPY_SIZE]
    monkeypatch.setattr(m if owner == 'machine' else m.memory, 'read', foreign)
    m.cpu.run(2)
    assert not called and m.cpu.reg(0) == 0
    assert m.pending == ('nor_execute_retry', None) and m.cpu.reg(15) == NEXT

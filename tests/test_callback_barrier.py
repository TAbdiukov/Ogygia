"""Explicit board callbacks retain publication without opaque invalidation."""
import pytest
from unicorn import UC_HOOK_CODE

from phoneemu.machine import CoreMachine
from phoneemu.native_hooks import NativeHooks


@pytest.fixture
def core():
    if not NativeHooks('auto').pending_group_available:
        pytest.skip('optional native pending-group extension is unavailable')
    machine = CoreMachine(native_hooks='native', grouped_pending_hooks=True,
                          sparse_code_hooks=True)
    machine.uc.mem_map(0x1000, 0x1000)
    machine.uc.mem_write(0x1000, bytes.fromhex('0000a0e10000a0e1'))
    return machine


@pytest.mark.parametrize('dispatch', ['sparse', 'range', 'pending'])
@pytest.mark.parametrize('initial', ['observer', 'board'])
def test_callback_policy_is_captured_at_registration(core, dispatch, initial):
    helper = core.cpu.native_hooks
    kinds, calls = [], []
    helper.set_python_callback_barrier(kinds.append)
    def callback(*args):
        calls.append(core.cpu.reg(15))
    if initial == 'board':
        callback._phoneemu_callback_kind = 'board'
    if dispatch == 'pending':
        gate = helper.pending_code_hook(core.uc, callback)
        gate.arm()
    else:
        core.uc.hook_add(UC_HOOK_CODE, callback, begin=0x1000,
                         end=0x1000 if dispatch == 'sparse' else 0x1003)
    callback._phoneemu_callback_kind = 'board' if initial == 'observer' else 'observer'
    core.cpu.branch(0x1000)
    core.cpu.run(1)
    assert kinds == [initial] and calls == [0x1000]


@pytest.mark.parametrize('managed', [False, True])
@pytest.mark.parametrize('board', [False, True])
def test_device_opt_in_marks_read_store_and_mapped_fragment_callbacks(core, managed, board):
    helper = core.cpu.native_hooks
    kinds, writes = [], []
    class Device:
        def read(self, address, width):
            assert (address, width) == (0x2000, 2)
            return 8
        def write(self, address, width, value):
            writes.append((address, width, value))
    core.map_device(0x2000, 0x1000, Device(), board_callbacks=board,
                    mapper=helper.map_repeated_counter_mmio if managed else None)
    helper.set_python_callback_barrier(kinds.append)
    core.uc.mem_write(0x1000, bytes.fromhex('b010d0e1b010c0e1'))
    core.cpu.set_reg(0, 0x2000)
    core.cpu.branch(0x1000)
    core.cpu.run(2)
    assert writes == [(0x2000, 2, 8)] and core.device_transaction is None
    expected = 'board' if board else 'mmio' if managed else 'observer'
    assert kinds == [expected]*3


@pytest.mark.parametrize('selected', [None, 0, 1, 'board'])
def test_device_board_callback_selection_requires_bool_before_mapping(core, selected):
    before = tuple(core.uc.mem_regions())
    with pytest.raises(ValueError, match='must be boolean'):
        core.map_device(0x2000, 0x1000, object(), board_callbacks=selected)
    assert tuple(core.uc.mem_regions()) == before


@pytest.mark.parametrize('closed', ['cache', 'fallback'])
def test_committed_poll_factory_rejects_closed_mapping_or_fallback(core, closed):
    helper = core.cpu.native_hooks
    if not helper.committed_poll_available:
        pytest.skip('optional native committed-poll extension is unavailable')
    class Device:
        def read(self, *args):
            return 0
        def write(self, *args):
            pass
    cache = core.map_device(0x2000, 0x1000, Device(), mapper=helper.map_repeated_counter_mmio)
    gate = helper.pending_code_hook(core.uc, lambda *args: None)
    (cache if closed == 'cache' else gate).close()
    assert helper.committed_zero_poll(cache, gate) is None

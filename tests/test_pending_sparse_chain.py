"""Explicit consecutive dispatch fusion preserves two logical hook owners."""
import ctypes

import pytest
from unicorn import UC_HOOK_CODE

from phoneemu import native_hooks
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion


def core(fused=True):
    helper = native_hooks.NativeHooks('auto')
    if not helper.pending_sparse_available:
        pytest.skip('optional native pending/sparse chain is unavailable')
    machine = CoreMachine(native_hooks='native', grouped_pending_hooks=fused,
                          sparse_code_hooks=fused)
    if not fused:
        machine.cpu.native_hooks.enable_pending_code_group(machine.uc)
        machine.cpu.native_hooks.enable_sparse_code_hooks(machine.uc)
    machine.memory.map(MemoryRegion(0x1000, 0x1000, 'dispatch fixture', 'rwx', 0))
    machine.write(0x1000, bytes.fromhex('010080e2010080e2feffffea'))
    machine.cpu.branch(0x1000)
    return machine


def unconfigured():
    machine = CoreMachine(native_hooks='native')
    if not machine.cpu.native_hooks.pending_sparse_available:
        pytest.skip('optional native pending/sparse chain is unavailable')
    machine.memory.map(MemoryRegion(0x1000, 0x1000, 'dispatch fixture', 'rwx', 0))
    machine.write(0x1000, bytes.fromhex('010080e2010080e2feffffea'))
    machine.cpu.branch(0x1000)
    return machine


def test_only_explicit_consecutive_core_selection_shares_one_physical_hook():
    fused, separate = core(), core(False)
    for machine, expected in ((fused, True), (separate, False)):
        helper = machine.cpu.native_hooks
        assert (helper.pending_group.hook == helper.sparse_code.hook) is expected
        assert 'emu_start' not in machine.uc.__dict__
        assert helper.library.phoneemu_pending_group_size() == ctypes.sizeof(native_hooks._PendingGroupState)
        assert helper.library.phoneemu_pending_sparse_size() == ctypes.sizeof(native_hooks._PendingSparseState)


def test_interleaved_observer_rejects_fusion_and_retains_original_registration_order():
    machine = unconfigured()
    helper, uc = machine.cpu.native_hooks, machine.uc
    group = helper.enable_pending_code_group(uc, chain_sparse=True)
    calls = []
    uc.hook_add(UC_HOOK_CODE, lambda *args: calls.append('between'), begin=0x1000, end=0x1000)
    with pytest.raises(ValueError, match='consecutive'):
        helper.enable_sparse_code_hooks(uc, chain_pending=True)
    assert 'emu_start' not in uc.__dict__
    sparse = helper.enable_sparse_code_hooks(uc)
    assert group.hook != sparse.hook
    group.add(lambda *args: calls.append('pending')).arm()
    uc.hook_add(UC_HOOK_CODE, lambda *args: calls.append('sparse'), begin=0x1000, end=0x1000)
    machine.cpu.run(1)
    assert calls == ['pending', 'between', 'sparse']


@pytest.mark.parametrize('direct', [False, True])
def test_guest_execution_between_installations_rejects_fusion(direct):
    machine = unconfigured()
    helper, uc = machine.cpu.native_hooks, machine.uc
    helper.enable_pending_code_group(uc, chain_sparse=True)
    if direct:
        uc.emu_start(0x1000, 0x1008, count=1)
    else:
        machine.cpu.run(1)
    assert machine.cpu.reg(0) == 1
    with pytest.raises(ValueError, match='before guest execution'):
        helper.enable_sparse_code_hooks(uc, chain_pending=True)
    assert 'emu_start' not in uc.__dict__


@pytest.mark.parametrize('replace', [False, True])
def test_consecutive_reservation_preserves_preexisting_or_replaced_execution_method(replace):
    machine = unconfigured()
    helper, uc = machine.cpu.native_hooks, machine.uc
    original = uc.emu_start
    saved = lambda *args, **kwargs: original(*args, **kwargs)
    uc.emu_start = saved
    helper.enable_pending_code_group(uc, chain_sparse=True)
    if replace:
        replacement = lambda *args, **kwargs: original(*args, **kwargs)
        uc.emu_start = replacement
        with pytest.raises(ValueError, match='consecutive'):
            helper.enable_sparse_code_hooks(uc, chain_pending=True)
        assert uc.emu_start is replacement
    else:
        helper.enable_sparse_code_hooks(uc, chain_pending=True)
        assert uc.emu_start is saved


def test_missing_reservation_and_nonboolean_selection_cannot_merge_public_hooks():
    machine = unconfigured()
    helper = machine.cpu.native_hooks
    with pytest.raises(ValueError, match='boolean'):
        helper.enable_pending_code_group(machine.uc, chain_sparse=1)
    helper.enable_pending_code_group(machine.uc)
    with pytest.raises(ValueError, match='boolean'):
        helper.enable_sparse_code_hooks(machine.uc, chain_pending=1)
    with pytest.raises(ValueError, match='consecutive'):
        helper.enable_sparse_code_hooks(machine.uc, chain_pending=True)


def test_old_optional_helper_keeps_both_existing_dispatchers_separate():
    machine = unconfigured()
    helper = machine.cpu.native_hooks
    library = helper.library
    class Older:
        def __getattr__(self, name):
            if name.startswith('phoneemu_pending_sparse_'):
                raise AttributeError(name)
            return getattr(library, name)
    helper.library = Older()
    group = helper.enable_pending_code_group(machine.uc, chain_sparse=True)
    sparse = helper.enable_sparse_code_hooks(machine.uc, chain_pending=True)
    assert group.hook != sparse.hook
    assert not isinstance(group._state, native_hooks._PendingSparseState)
    machine.cpu.run(1)
    assert machine.cpu.reg(0) == 1


@pytest.mark.parametrize('first', ['pending', 'sparse'])
def test_independent_close_keeps_remaining_owner_and_unhooks_only_the_last(first):
    machine = core()
    helper, uc = machine.cpu.native_hooks, machine.uc
    group, sparse = helper.pending_group, helper.sparse_code
    physical = group.hook
    calls = []
    gate = group.add(lambda *args: calls.append('pending'))
    gate.arm()
    token = uc.hook_add(UC_HOOK_CODE, lambda *args: calls.append('sparse'), begin=0x1000, end=0x1000)
    (group if first == 'pending' else sparse).close()
    if first == 'pending':
        with pytest.raises(RuntimeError, match='closed'):
            gate.arm()
        # Model a retained native producer publishing its former active bit.
        # A closed pending owner stays inert while its sparse peer survives.
        group._state.active = 1 << gate._slot
    assert physical in uc._callbacks
    machine.cpu.run(1)
    assert calls == (['sparse'] if first == 'pending' else ['pending'])
    (sparse if first == 'pending' else group).close()
    assert physical not in uc._callbacks
    group.close(); sparse.close()
    assert not gate.active and not token.active


@pytest.mark.parametrize('close', ['pending-from-sparse', 'sparse-from-pending'])
def test_callback_can_close_other_owner_without_deleting_active_dispatch(close):
    machine = core()
    helper, uc = machine.cpu.native_hooks, machine.uc
    group, sparse = helper.pending_group, helper.sparse_code
    calls = []
    if close == 'pending-from-sparse':
        gate = group.add(lambda *args: calls.append('pending'))
        uc.hook_add(UC_HOOK_CODE, lambda *args: (calls.append('sparse'), group.close()),
                    begin=0x1000, end=0x1000)
    else:
        gate = group.add(lambda *args: (calls.append('pending'), sparse.close()))
        uc.hook_add(UC_HOOK_CODE, lambda *args: calls.append('sparse'), begin=0x1000, end=0x1000)
    gate.arm()
    machine.cpu.run(1)
    assert calls == (['pending', 'sparse'] if close == 'pending-from-sparse' else ['pending'])
    assert machine.cpu.reg(0) == 1


def test_pending_stop_then_inactive_next_entry_preserves_sparse_meter_admissions():
    machine = core()
    helper, uc = machine.cpu.native_hooks, machine.uc
    sparse = helper.sparse_code
    gate = None
    def stop(uc, *args):
        gate.disarm()
        uc.emu_stop()
    gate = helper.pending_group.add(stop)
    sparse.reset_meter()
    gate.arm()
    machine.cpu.run(1)
    assert machine.cpu.reg(0) == 0 and sparse.instruction_entries == 0
    assert sparse.meter_snapshot()['last_seen_address'] == 0x1000
    assert not sparse.meter_snapshot()['last_seen_admitted']
    machine.cpu.run(2)
    assert machine.cpu.reg(0) == 2 and sparse.instruction_entries == 2


def test_live_pending_registration_and_sparse_rearming_keep_same_boundary_order():
    results = []
    for fused in (False, True):
        machine = core(fused)
        helper, uc = machine.cpu.native_hooks, machine.uc
        calls = []
        gate = None
        def pending(uc, pc, size, data):
            calls.append(('pending', pc))
            gate.disarm()
            uc.hook_add(UC_HOOK_CODE, lambda uc, address, *args: calls.append(('new', address)),
                        begin=pc, end=pc)
        gate = helper.pending_group.add(pending)
        def exact(uc, pc, size, data):
            calls.append(('exact', pc))
            gate.arm()
        uc.hook_add(UC_HOOK_CODE, exact, begin=0x1000, end=0x1000)
        uc.hook_add(UC_HOOK_CODE, exact, begin=0x1004, end=0x1004)
        gate.arm()
        helper.sparse_code.reset_meter()
        machine.cpu.run(2)
        results.append((machine.cpu.snapshot(), calls, helper.sparse_code.meter_snapshot()))
    assert results[0] == results[1]
    assert results[1][1] == [('pending', 0x1000), ('exact', 0x1000), ('new', 0x1000),
                            ('pending', 0x1004), ('exact', 0x1004), ('new', 0x1004)]


def test_closing_reserved_group_restores_temporary_execution_guard():
    machine = unconfigured()
    helper = machine.cpu.native_hooks
    group = helper.enable_pending_code_group(machine.uc, chain_sparse=True)
    assert 'emu_start' in machine.uc.__dict__
    group.close()
    assert 'emu_start' not in machine.uc.__dict__
    assert helper._chain_reservation is None

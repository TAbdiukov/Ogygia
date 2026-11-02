"""Optional native CPSR predicates preserve instruction-boundary semantics."""
import ctypes
import gc
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SPSR

from phoneemu import native_hooks as module
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from test_pending_code_hooks import pending_backend  # noqa: F401


def core(backend, grouped=False, sparse=False):
    machine = CoreMachine(native_hooks=backend, grouped_pending_hooks=grouped, sparse_code_hooks=sparse)
    machine.memory.map(MemoryRegion(0x1000, 0x2000, 'CPSR predicate fixture', 'rwx', 0))
    # NOP; MSR CPSR_c,r0; ADD r1,r1,#1; B .
    machine.write(0x1000, bytes.fromhex('0000a0e100f021e1011081e2feffffea'))
    machine.cpu.set_reg(0, 0x13)
    machine.cpu.set_reg(1, 0)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x93)
    machine.cpu.branch(0x1000)
    return machine


@pytest.mark.parametrize('grouped', [False, True])
def test_native_msr_unmask_is_seen_before_its_successor(pending_backend, grouped):
    machine = core(pending_backend, grouped)
    seen = []
    gate = machine.cpu.native_hooks.pending_cpsr_hook(machine.uc,
        lambda uc, pc, size, data: (seen.append((pc, machine.cpu.cpsr)), uc.emu_stop()), mask=0x80)
    gate.arm()
    machine.cpu.run(10)
    assert seen == [(0x1008, 0x13)] and machine.cpu.reg(1) == 0 and gate.active
    gate.disarm()
    machine.cpu.run(1)
    assert machine.cpu.reg(1) == 1
    gate.close()


@pytest.mark.parametrize('opcode', [0xE321F013, 0xE1B0F00E, 0xE25EF004, 0xE8F08000])
def test_msr_immediate_and_exception_returns_hit_exact_unmasked_boundary(pending_backend, opcode):
    machine = core(pending_backend, True)
    machine.write(0x1000, opcode.to_bytes(4, 'little'))
    machine.cpu.set_reg(0, 0x2000)
    machine.write(0x2000, (0x1010).to_bytes(4, 'little'))
    machine.write(0x1010, bytes.fromhex('011081e2feffffea'))
    machine.cpu.set_reg(14, 0x1014 if opcode == 0xE25EF004 else 0x1010)
    machine.uc.reg_write(UC_ARM_REG_SPSR, 0x13)
    expected = 0x1004 if opcode == 0xE321F013 else 0x1010
    seen = []
    gate = machine.cpu.native_hooks.pending_cpsr_hook(machine.uc,
        lambda uc, pc, size, data: (seen.append(pc), uc.emu_stop()), mask=0x80)
    gate.arm()
    machine.cpu.run(5)
    assert seen == [expected] and machine.cpu.reg(1) == 0


def test_false_condition_msr_never_manufactures_an_unmask(pending_backend):
    machine = core(pending_backend)
    machine.write(0x1000, bytes.fromhex('00f02101feffffea'))  # MSREQ CPSR_c,r0, Z clear.
    calls = []
    gate = machine.cpu.native_hooks.pending_cpsr_hook(machine.uc, lambda *args: calls.append(args[1]), mask=0x80)
    gate.arm()
    machine.cpu.run(10)
    assert calls == [] and machine.cpu.cpsr & 0x80


def test_grouped_predicate_observes_live_cpsr_after_an_earlier_consumer(pending_backend):
    machine = core(pending_backend, True)
    seen = []
    first = machine.cpu.native_hooks.pending_code_hook(machine.uc,
        lambda uc, pc, size, data: uc.reg_write(UC_ARM_REG_CPSR, 0x13))
    gate = machine.cpu.native_hooks.pending_cpsr_hook(machine.uc,
        lambda uc, pc, size, data: (seen.append(pc), uc.emu_stop()), mask=0x80)
    first.arm(); gate.arm()
    machine.cpu.run(1)
    assert seen == [0x1000] and machine.cpu.reg(1) == 0


def test_native_filter_avoids_python_cpsr_reads_while_masked(pending_backend, monkeypatch):
    machine = core(pending_backend, True)
    machine.write(0x1000, bytes.fromhex('0000a0e1fdffffea'))  # NOP; B1000, no MSR.
    helper = machine.cpu.native_hooks
    gate = helper.pending_cpsr_hook(machine.uc, lambda *args: pytest.fail('masked callback'), mask=0x80)
    reads, original = [], machine.uc.reg_read
    def read(register, *args, **kwargs):
        if register == UC_ARM_REG_CPSR:
            reads.append(register)
        return original(register, *args, **kwargs)
    monkeypatch.setattr(machine.uc, 'reg_read', read)
    gate.arm()
    machine.cpu.run(200)
    assert len(reads) == (0 if gate.predicate_backend == 'native' else 200)


def test_cached_translated_code_and_rearming_keep_exact_first_boundary(pending_backend):
    machine = core(pending_backend, True)
    seen = []
    gate = machine.cpu.native_hooks.pending_cpsr_hook(machine.uc,
        lambda uc, pc, size, data: (seen.append(pc), uc.emu_stop()), mask=0x80)
    # Warm the same translated code while the preinstalled gate is inactive.
    machine.cpu.run(3)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x93)
    machine.cpu.branch(0x1000)
    gate.arm()
    machine.cpu.run(5)
    assert seen == [0x1008]
    gate.disarm()
    machine.cpu.branch(0x1008)
    machine.cpu.run(1)
    gate.arm()
    machine.cpu.branch(0x1008)
    machine.cpu.run(1)
    assert seen == [0x1008, 0x1008] and machine.cpu.reg(1) == 2


def test_native_grouped_stop_precedes_sparse_admission(pending_backend):
    if pending_backend != 'native':
        pytest.skip('native admission meter requires the native sparse dispatcher')
    machine = core(pending_backend, True, True)
    sparse = machine.cpu.native_hooks.sparse_code
    sparse.reset_meter()
    gate = machine.cpu.native_hooks.pending_cpsr_hook(machine.uc,
        lambda uc, *args: uc.emu_stop(), mask=0x80)
    gate.arm()
    machine.cpu.run(10)
    assert machine.cpu.reg(15) == 0x1008 and machine.cpu.reg(1) == 0
    assert sparse.instruction_entries == 2
    assert not sparse.meter_snapshot()['last_seen_admitted']


@pytest.mark.parametrize('error', [RuntimeError, KeyboardInterrupt])
def test_predicate_callback_errors_retain_guarded_stop(pending_backend, error):
    machine = core(pending_backend, True)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    def failed(*args):
        raise error('CPSR predicate sentinel')
    gate = machine.cpu.native_hooks.pending_cpsr_hook(machine.uc, failed, mask=0x80)
    gate.arm()
    with pytest.raises(error, match='predicate sentinel'):
        machine.cpu.run(1)
    assert machine.cpu.reg(15) == 0x1000


def test_native_predicate_reports_actual_python_entry_to_later_native_members(pending_backend):
    machine = core(pending_backend, True)
    helper, group = machine.cpu.native_hooks, machine.cpu.native_hooks.pending_group
    if not helper.pending_cpsr_available or group is None or not group.native_members:
        pytest.skip('native CPSR/group extension is unavailable')
    calls, prior = [], []
    gate = helper.pending_cpsr_hook(machine.uc, lambda *args: calls.append(args[1]), mask=0x80)
    @module.binding.HOOK_CODE_CFUNC
    def native(uc, pc, size, data):
        prior.append(module._NativeCodeEntry.from_address(data).prior_python)
    later = group.add_native(native, None)
    gate.arm(); later.arm()
    machine.cpu.run(1)
    assert calls == [] and prior == [0]
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    machine.cpu.branch(0x1000)
    machine.cpu.run(1)
    assert calls == [0x1000] and prior == [0, 1]


def test_native_register_read_failure_falls_back_to_guarded_python(pending_backend):
    machine = core(pending_backend)
    helper, seen = machine.cpu.native_hooks, []
    gate = helper.pending_cpsr_hook(machine.uc, lambda uc, pc, size, data: (seen.append(pc), uc.emu_stop()), mask=0x80)
    if gate.predicate_backend != 'native':
        pytest.skip('native CPSR predicate export is unavailable')
    @ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)
    def failed(*args):
        return 1
    gate._cpsr_state.reg_read = ctypes.cast(failed, ctypes.c_void_p)
    gate.arm()
    machine.cpu.run(10)
    assert seen == [0x1008]


def test_old_helper_uses_exact_instruction_predicate_fallback():
    machine = core('python')
    helper = module.NativeHooks('python')
    helper.library = SimpleNamespace()
    seen = []
    gate = helper.pending_cpsr_hook(machine.uc, lambda uc, pc, size, data: (seen.append(pc), uc.emu_stop()), mask=0x80)
    assert gate.predicate_backend == 'python'
    gate.arm()
    machine.cpu.run(10)
    assert seen == [0x1008]


def test_native_layout_keeps_original_abi_prefix(pending_backend):
    helper = module.NativeHooks(pending_backend)
    if not helper.pending_cpsr_available:
        pytest.skip('native CPSR predicate export is unavailable')
    assert helper.library.phoneemu_pending_cpsr_size() == ctypes.sizeof(module._PendingCPSRState)
    assert helper.library.phoneemu_pending_code_size() == ctypes.sizeof(module._PendingCodeState)
    assert helper.library.w5200_hooks_abi() == 1


def test_gate_state_and_callback_lifetime_survive_collection(pending_backend):
    machine = core(pending_backend, True)
    calls = []
    gate = machine.cpu.native_hooks.pending_cpsr_hook(machine.uc,
        lambda uc, pc, size, data: (calls.append(pc), uc.emu_stop()), mask=0x80)
    gate.arm()
    del gate
    gc.collect()
    machine.cpu.run(10)
    assert calls == [0x1008]


@pytest.mark.parametrize('options', [dict(mask=0), dict(mask=True), dict(mask=-1), dict(mask=1 << 32),
    dict(mask=0x80, value=1), dict(mask=0x80, value=True), dict(mask=0x80, value=-1)])
def test_invalid_masks_are_rejected_without_registering_a_gate(options):
    machine = core('python')
    with pytest.raises(ValueError):
        machine.cpu.native_hooks.pending_cpsr_hook(machine.uc, lambda *args: None, **options)

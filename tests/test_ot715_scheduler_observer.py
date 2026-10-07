"""Native context construction/restoration with controlled caller-owned stacks.

Only the tiny task bodies are synthetic. The external firmware executes its
context builder, Thumb-to-ARM switch, ARM register restoration and task
trampoline. These fixture dispatches are not normal-boot milestone evidence.
"""
import os
from pathlib import Path

import pytest

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import assert_virtual_nor_views


OLD_TCB, TCB, DESCRIPTOR, OUTPUT = 0x00100100, 0x00100200, 0x00100300, 0x00100380
RETURN, ENTRY, OTHER_ENTRY = 0x00100000, 0x00102000, 0x00103000
STACK, STACK_SIZE, CALL_SP = 0x00104000, 0x1000, 0x0010F000


@pytest.fixture(scope='module')
def firmware():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to an external original OT-715 raw image')
    return Path(filename)


@pytest.fixture
def native(firmware, tmp_path):
    events = []
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
        profile=OT715Profile(factory_resource_fallback=False),
        trace=lambda category, event, **fields: events.append((category, event, fields)))
    machine.memory.map(MemoryRegion(0x00100000, 0x10000, 'controlled task caller/stack', 'rwx', 0))
    machine.write(ENTRY, bytes.fromhex('5a20fee7'))  # Synthetic Thumb task: MOVS r0,#5A; B .
    machine.write(OTHER_ENTRY, bytes.fromhex('a520fee7'))
    machine.write(RETURN, bytes.fromhex('fee7'))
    machine.w32(DESCRIPTOR + 8, ENTRY | 1)
    machine.w32(TCB + 0x18, STACK)
    machine.w32(TCB + 0x1C, STACK_SIZE)
    machine.w32(0x25D4, OLD_TCB)
    machine.w32(0x25D8, 2)  # Native trampoline releases one nested scheduler gate.

    def stop_at(pc, reason):
        def stop(uc, address, size, data):
            machine.pending = ('stop', reason)
            uc.emu_stop()
        return machine._code_hook(stop, pc)

    def execute(pc, reason):
        machine.cpu.branch(pc | 1)
        assert machine.run(1, quantum=1000) == reason

    machine.fixture_events = events
    machine.fixture_stop = stop_at
    machine.fixture_execute = execute
    # Register a real observed create call. Stop before its allocator: the
    # fixture supplies storage explicitly, then runs the actual builder below.
    machine.cpu.set_reg(13, CALL_SP)
    machine.cpu.set_reg(14, RETURN | 1)
    machine.cpu.set_reg(1, OUTPUT)
    machine.w32(CALL_SP, DESCRIPTOR)
    hook = stop_at(0x03C4320E, 'create_entry_observed')
    execute(0x03C4320C, 'create_entry_observed')
    machine.uc.hook_del(hook)
    assert not machine.tasks and not machine.milestones.get('MILESTONE_FIRST_TASK_CREATED')
    return machine


def initialize_context(machine):
    machine.cpu.set_reg(13, CALL_SP - 0x28)
    machine.cpu.set_reg(14, 0x03C432B9)
    for register, value in ((0, TCB + 0x14), (1, DESCRIPTOR), (4, TCB), (5, DESCRIPTOR)):
        machine.cpu.set_reg(register, value)
    hook = machine.fixture_stop(0x03C432B8, 'native_context_built')
    machine.fixture_execute(0x03C42A2C, 'native_context_built')
    machine.uc.hook_del(hook)


def install_and_dispatch(machine):
    machine.cpu.set_reg(13, CALL_SP - 0x28)
    machine.cpu.set_reg(14, RETURN | 1)
    machine.cpu.set_reg(0, TCB)
    hook = machine.fixture_stop(ENTRY + 2, 'task_instruction_executed')
    machine.fixture_execute(0x03C43138, 'task_instruction_executed')
    machine.uc.hook_del(hook)


def assert_original_image(machine):
    raw = machine.firmware.data
    assert machine.read(0x03A00000, len(raw)) == bytes(machine.flash.data) == raw
    assert machine.read(0x03200000, 0x400000) == raw[0x200000:]


def test_native_context_construction_precedes_restore_trampoline_and_scheduler_milestone(native):
    initialize_context(native)
    frame = STACK + STACK_SIZE - 0x28
    assert native.u32(TCB + 0x14) == frame
    assert native.u32(STACK) == ENTRY | 1
    assert native.u32(frame + 0x18) == STACK and native.u32(frame + 0x24) == 0x03C4310D
    assert native.tasks == [dict(tcb=TCB, handle=None, entry=ENTRY | 1,
                                 stack_base=STACK, stack_size=STACK_SIZE)]
    assert native.milestones['MILESTONE_FIRST_TASK_CREATED']
    assert not native.milestones.get('MILESTONE_SCHEDULER_RUNNING')
    install_and_dispatch(native)
    assert native.cpu.reg(0) == 0x5A and native.cpu.reg(14) == 0x03C4311F
    assert native.cpu.reg(13) == STACK + STACK_SIZE - 8
    assert native.cpu.reg(10) == STACK and native.cpu.cpsr & 0x3F == 0x33
    assert native.u32(0x25D4) == TCB and native.u32(OLD_TCB + 0x14) == CALL_SP - 0x28 - 8 - 0x28
    assert native.read(0x25D8, 1) == b'\x01'
    assert native.context_switches == 1 and native.milestones['MILESTONE_SCHEDULER_RUNNING']
    assert list(native.milestones).index('MILESTONE_FIRST_TASK_CREATED') < list(native.milestones).index('MILESTONE_SCHEDULER_RUNNING')
    assert_original_image(native)


def test_preexisting_current_task_pointer_and_real_trampoline_are_not_a_switch(native):
    initialize_context(native)
    native.w32(0x25D4, TCB)
    native.cpu.set_reg(13, STACK + STACK_SIZE)
    native.cpu.set_reg(14, RETURN | 1)
    hook = native.fixture_stop(ENTRY + 2, 'task_instruction_executed')
    native.fixture_execute(0x03C4310C, 'task_instruction_executed')
    native.uc.hook_del(hook)
    assert native.cpu.reg(0) == 0x5A and native.cpu.reg(14) == 0x03C4311F
    assert native.context_switches == 0 and not native.milestones.get('MILESTONE_SCHEDULER_RUNNING')


@pytest.mark.parametrize('fault', ['wrong-lr', 'wrong-saved-entry', 'installation-mismatch'])
def test_incomplete_or_inconsistent_native_dispatch_cannot_mark_scheduler(native, fault):
    initialize_context(native)
    if fault == 'installation-mismatch':
        # Observe the genuine requested TCB, then corrupt the native STR value
        # before it executes. The installation observer must reject the mismatch.
        def alter_store(uc, address, size, data):
            native.cpu.set_reg(1, OLD_TCB)
        native._code_hook(alter_store, 0x03C43140)
    hook = native.fixture_stop(0x03C43142, 'installed_only')
    native.cpu.set_reg(13, CALL_SP - 0x28)
    native.cpu.set_reg(14, RETURN | 1)
    native.cpu.set_reg(0, TCB)
    native.fixture_execute(0x03C43138, 'installed_only')
    native.uc.hook_del(hook)
    assert not native.milestones.get('MILESTONE_SCHEDULER_RUNNING')
    if fault == 'wrong-saved-entry':
        native.w32(STACK, OTHER_ENTRY | 1)
    native.cpu.set_reg(14, (RETURN | 1) if fault == 'wrong-lr' else 0x03C4311F)
    hook = native.fixture_stop(ENTRY + 2, 'unproven_entry_executed')
    native.fixture_execute(ENTRY, 'unproven_entry_executed')
    native.uc.hook_del(hook)
    assert not native.milestones.get('MILESTONE_SCHEDULER_RUNNING')
    if fault == 'installation-mismatch':
        assert native.context_switches == 0
        assert any(event == 'switch_observation_mismatch' for _, event, _ in native.fixture_events)
    assert_original_image(native)


def test_native_create_return_adds_real_handle_without_duplicate_task(native):
    initialize_context(native)
    # Execute the original handle store and function epilogue. The fixture
    # supplies the preceding handle-conversion result, not a host output store.
    native.cpu.set_reg(0, 7)
    native.cpu.set_reg(13, CALL_SP - 0x28)
    hook = native.fixture_stop(RETURN, 'caller_return')
    native.fixture_execute(0x03C432D6, 'caller_return')
    native.uc.hook_del(hook)
    assert native.u32(OUTPUT) == 7 and native.cpu.reg(0) == 0 and native.cpu.reg(13) == CALL_SP
    assert len(native.tasks) == 1 and native.tasks[0]['handle'] == 7
    assert not native._pending_task_creations


def test_external_real_boot_marks_created_before_first_native_dispatch(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
                           stop_at='MILESTONE_SCHEDULER_RUNNING',
                           profile=OT715Profile(factory_resource_fallback=True))
    assert machine.run(10000, quantum=1000) == 'MILESTONE_SCHEDULER_RUNNING'
    milestones = list(machine.milestones)
    assert milestones.index('MILESTONE_FIRST_TASK_CREATED') < milestones.index('MILESTONE_SCHEDULER_RUNNING')
    assert machine.tasks and machine.tasks[0]['entry'] == 0x03C42511
    assert machine.tasks[0]['tcb'] == machine.u32(0x25D4)
    # The first native create has not returned to its public caller yet.
    assert machine.tasks[0]['handle'] is None
    assert machine.cpu.reg(14) == 0x03C4311F and machine.context_switches == 1
    assert bytes(machine.flash.data) == machine.firmware.data
    assert_virtual_nor_views(machine)

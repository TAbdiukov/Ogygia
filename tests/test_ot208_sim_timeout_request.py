"""A native CONF80 output request is never a timeout/status completion."""
from copy import deepcopy
import os
import struct

import pytest

from ot208.provisioning import UNLOCKED_SHA256
from ot208.sim_startup import (BASE, IRQ_ENABLE, BAUD_RATE, CONFIGURATION,
    WAITING_TIME, SIMPassiveStartup)
from phoneemu.errors import Trap
from test_ot208_sim_waiting_time import prefix


def completed_discard():
    return dict(enabled=True, firmware_sha256=UNLOCKED_SHA256, issued=True, sequence_pending=False,
        completed=True, admitted_reads=1, completed_discards=1, address=BASE + 0x14,
        read_pc=0x0822C0A4, clobber_gate=0x0822C0A8, physical_status_known_mask=0, read_clear_strobes=1)


def ready():
    model, proof = prefix(), completed_discard()
    model.write_override(WAITING_TIME, 2, 0x09D4, pc=0x0822C09A)
    assert model.read_override(CONFIGURATION, 2) == 0
    assert model.read_override(CONFIGURATION, 2) == 0
    model.configure_timeout_request(enabled=True, status_discard_snapshot=lambda: proof)
    return model, proof


def issue(model):
    return model.write_override(CONFIGURATION, 2, 0x80, pc=0x0822C0AA)


def test_default_off_and_lazy_explicit_configuration_do_not_query_or_capture_a_request():
    model = prefix()
    with pytest.raises(Trap): issue(model)
    calls = []
    model.configure_timeout_request(enabled=True, status_discard_snapshot=lambda: calls.append(1))
    assert not calls and model.snapshot()['accepted_active_commands'] == 0
    assert model.snapshot()['timeout_request']['requests'] == 0


def test_exact_native_request_is_retained_as_rw_control_without_status_or_timeout_reply():
    model, proof = ready()
    before = deepcopy(proof)
    assert issue(model)
    assert proof == before
    assert model.read_override(CONFIGURATION, 2) == 0x80
    state = model.snapshot()
    assert state['configuration']['value'] == 0x80 and state['configuration']['writes'] == 2
    assert state['configuration']['last_write_pc'] == 0x0822C0AA
    assert state['accepted_active_commands'] == state['timeout_request']['requests'] == 1
    assert state['timeout_request']['pending_execution_unimplemented']
    assert 'UNIMPLEMENTED' in state['timeout_request']['counter_start_gating_completion']
    for offset in (0, 0x14, 0x30, 0x34, 0x60):
        with pytest.raises(Trap): model.read_override(BASE + offset, 2)
    with pytest.raises(Trap): model.write_override(BASE, 2, 1)
    with pytest.raises(Trap): model.write_override(IRQ_ENABLE, 2, 0x3E)
    assert 'UNKNOWN' in model.snapshot()['physical_card_presence']
    model.configure_timeout_request(enabled=False)
    assert model.snapshot()['accepted_active_commands'] == 1  # Never restore quiet provenance.
    assert model.read_override(CONFIGURATION, 2) == 0x80


@pytest.mark.parametrize('address,value', [(CONFIGURATION, 0x80), (CONFIGURATION, 0),
    (BAUD_RATE, 0x05D1), (WAITING_TIME, 0x09D4)])
def test_further_configuration_during_unimplemented_request_does_not_silently_succeed(address, value):
    model, _ = ready()
    issue(model)
    before = model.snapshot()
    with pytest.raises(Trap, match='requested timeout engine is unimplemented'):
        model.write_override(address, 2, value, pc=0x0822C0AA)
    assert model.snapshot() == before


@pytest.mark.parametrize('failure', ['irq', 'baud', 'conf_reads', 'conf_writer', 'wait', 'wait_writer',
    'pc', 'not_completed', 'pending', 'wrong_image', 'known_status', 'wrong_read', 'wrong_gate', 'two_reads'])
def test_missing_or_wrong_actual_prefix_discard_proof_and_writer_are_diagnostic(failure):
    model, proof = ready()
    if failure == 'irq': model.disable_writes = 0
    elif failure == 'baud': model.baud_rate = 0
    elif failure == 'conf_reads': model.configuration_reads = 1
    elif failure == 'conf_writer': model.last_configuration_write_pc = 0
    elif failure == 'wait': model.wait_time = 0
    elif failure == 'wait_writer': model.last_wait_time_write_pc = 0
    elif failure == 'not_completed': proof['completed'] = False
    elif failure == 'pending': proof['sequence_pending'] = True
    elif failure == 'wrong_image': proof['firmware_sha256'] = 'unknown'
    elif failure == 'known_status': proof['physical_status_known_mask'] = 0xFFFF
    elif failure == 'wrong_read': proof['read_pc'] -= 2
    elif failure == 'wrong_gate': proof['clobber_gate'] += 2
    elif failure == 'two_reads': proof['admitted_reads'] = 2
    before = model.snapshot()
    with pytest.raises(Trap):
        model.write_override(CONFIGURATION, 2, 0x80, pc=0 if failure == 'pc' else 0x0822C0AA)
    assert model.snapshot() == before


@pytest.mark.parametrize('options', [dict(enabled=1), dict(enabled=True),
    dict(enabled=True, status_discard_snapshot={}), dict(enabled=False, status_discard_snapshot=3)])
def test_capture_requires_explicit_boolean_and_lazy_callable(options):
    with pytest.raises(ValueError): SIMPassiveStartup().configure_timeout_request(**options)


def test_held_upgrade_initializes_only_previously_known_configuration_and_empty_request_metadata():
    model = prefix()
    del model.configuration_value
    for name in ('timeout_enable_requests', 'last_timeout_write_pc', 'capture_timeout_request', '_status_discard_snapshot'):
        delattr(model, name)
    model.configure_timeout_request(enabled=True, status_discard_snapshot=completed_discard)
    assert model.configuration_value == 0 and model.configuration_writes == 1
    assert model.snapshot()['accepted_active_commands'] == 0
    assert model.snapshot()['timeout_request']['requests'] == 0


def test_actual_native_discard_reload_or_and_store_capture_only_an_unexecuted_request():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import UC_HOOK_CODE
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from ot208.opaque_sim_status import SIM_STACK, SIM_STACK_SIZE, SIM_ENTRY
    events = []
    profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
        dsp_policy='boot-peer', calibration_policy='virtual-failure', frame_control_policy='virtual-input',
        entry=0x0822C0A0, reset_cpsr=0x33, remap=False, nor_identification=False,
        assert_bootstrap=False, timers=False, interrupts=False, boot_power=False,
        boot_inputs=False, security_engine=False, capture_frames=False)
    machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
                           events.append((category, event, fields)))
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'independent native SIM task/frame')
    machine.map_region(0x40000000, 0xA000, 'independent current-task pointer')
    sp, tcb = 0x2471C, 0x24860
    machine.write(sp + 4, struct.pack('<I', 0x080F6EC9))
    machine.write(sp + 0x34, struct.pack('<I', 0x080F6B1D))
    machine.write(0x40006594, struct.pack('<I', tcb))
    for offset, value in ((0xC, 0x5441534B), (0x24, SIM_STACK), (0x30, SIM_STACK_SIZE), (0x5C, SIM_ENTRY)):
        machine.write(tcb + offset, struct.pack('<I', value))
    machine.write(tcb + 0x10, b'SIM\0')
    model = machine.board.sim_startup
    model.configure_baud_rate(enabled=True)
    model.configure_configuration(enabled=True)
    model.configure_wait_time(enabled=True)
    model.write_override(IRQ_ENABLE, 2, 0, pc=0x080F6EB4)
    model.write_override(BAUD_RATE, 2, 0x05D1, pc=0x0817F6C0)
    model.read_override(CONFIGURATION, 2)
    model.write_override(CONFIGURATION, 2, 0, pc=0x0822C08C)
    model.write_override(WAITING_TIME, 2, 0x09D4, pc=0x0822C09A)
    model.configure_timeout_request(enabled=True, status_discard_snapshot=machine.opaque_sim_status.snapshot)
    registers = [0x9D4, CONFIGURATION, 0x80, BASE, 0xFFFF, BASE, 4, 0x67CFC,
        0, 0, SIM_STACK, SIM_STACK + SIM_STACK_SIZE - 4, 0x40001B75, sp, 0x080F6EC9]
    for index, value in enumerate(registers): machine.cpu.set_reg(index, value)
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_sim_timeout_request_captured')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x0822C0AC, end=0x0822C0AC)
    machine.cpu.branch(0x0822C0A1)
    try:
        assert machine.run(1, quantum=20) == 'native_sim_timeout_request_captured'
    finally:
        machine.uc.hook_del(hook)
    assert machine.opaque_sim_status.snapshot()['completed']
    assert machine.opaque_sim_status.snapshot()['physical_status_known_mask'] == 0
    assert model.snapshot()['accepted_active_commands'] == 1
    assert model.snapshot()['timeout_request']['pending_execution_unimplemented']
    assert model.snapshot()['configuration']['value'] == 0x80
    assert model.read_override(CONFIGURATION, 2) == 0x80
    with pytest.raises(Trap): machine.board.read(BASE + 0x14, 2)
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    assert not any(event == 'native_irq_entry' for category, event, fields in events)

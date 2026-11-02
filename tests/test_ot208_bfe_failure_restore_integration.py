"""Real native restore and Board preflight preserve the saved unknown lanes.

Caller, fault metadata and state are explicit independent fixtures. These do
not claim that a physical DSP produced the approved virtual failure inputs.
"""
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208 import opaque_bfe_backup as opaque
from phoneemu.errors import Trap
from test_ot208_afe_guard_integration import native_machine
from test_ot208_bfe_backup_integration import saved_machine, CONTROL, MISC, execute
from test_ot208_bfe_failure_restore import failure_metadata


@pytest.fixture
def restoring_machine(saved_machine):
    machine, events = saved_machine
    machine.write(0x459EC, b'\1\0')
    machine.write(0x459C8, b'\xFF\x7F')
    machine.write(0x459B8, b'\0\0')
    machine.write(0x459BE, b'\0\0')
    for index, value in {0: 0x80500400, 4: 0x459EC, 5: 0x080EB305, 6: 0xE0000,
                         13: 0x40001000, 14: opaque.SAVED_RETURN}.items():
        machine.cpu.set_reg(index, value)
    metadata = failure_metadata(0x40001000, opaque.UNLOCKED_SHA256)
    machine.opaque_bfe_backup.configure_failure_restore(lambda: metadata, enabled=True)
    machine.board.bfe.write_override(opaque.ADDRESS, 2, 1)  # Separate current state before restoration.
    machine.board.bfe.write_override(0x80500408, 2, 0)
    machine.cpu.branch(opaque.RESTORE_READ_PC | 1)
    return machine, events


def test_real_restore_rearms_shared_gate_before_echo_and_retains_unknown_ram(restoring_machine):
    machine, _ = restoring_machine
    before = machine.diagnostic_memory_read(opaque.SHADOW, 4)
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_failure_restore_complete')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080EB4B4, end=0x080EB4B4)
    try:
        assert machine.run(1, quantum=10) == 'native_failure_restore_complete'
    finally:
        machine.uc.hook_del(hook)
    state = machine.opaque_bfe_backup.snapshot()
    assert state['failure_restore']['board_echo_validated']
    assert state['failure_restore']['global_echo_observed']
    assert state['failure_restore']['discarded_register_verified']
    assert machine.board.bfe.calrcout_control_value() == CONTROL
    assert machine.cpu.reg(1) == MISC and machine.cpu.reg(0) == 0x80500400
    assert machine.diagnostic_memory_read(opaque.SHADOW, 4) == before
    assert state['unknown_bit_mask'] == 0xE000 and state['known_overwrite_bytes'] == 0
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    # The next ordinary known-data store executes after the opaque scalar is gone.
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert machine.board.bfe.read_override(0x80500408, 2) == MISC
    with pytest.raises(Trap, match='unknown CALRCOUT'):
        machine.read(opaque.SHADOW, 2)
    with pytest.raises(Trap, match='unknown CALRCOUT'):
        execute(machine, 0xE1D010B0, address=opaque.SHADOW)


@pytest.mark.parametrize('address,width,value', [(opaque.ADDRESS, 4, CONTROL),
    (opaque.ADDRESS, 2, CONTROL ^ 1), (0x80500408, 2, MISC)])
def test_pending_restore_board_preflight_cannot_mutate_bfe_on_an_unexpected_store(
        restoring_machine, address, width, value):
    machine, _ = restoring_machine
    assert machine.run(1, quantum=1) == 'budget_exhausted'  # Actual native unknown RAM load.
    guard = machine.opaque_bfe_backup
    assert guard.sequence_pending and machine._active_opaque_control is guard
    before = dict(machine.board.bfe.backing)
    with pytest.raises(Trap, match='Board write'):
        machine.board.write(address, width, value)
    assert machine.board.bfe.backing == before
    assert guard.unknown_byte_mask == 2 and guard.known_overwrite_bytes == 0

"""Native captured low2 RMW through the real Board and exclusive observers."""
import copy
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.opaque_analog_audio_power_low2_clear import ADDRESS, READ_PC, STORE_PC, PATH
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine
from tests.test_ot208_opaque_analog_audio_power_low2_clear import low2_evidence, low2_fixture
from tests.test_ot208_analog_control_read_machine import captured_machine


def machine_at_clear(create_machine, f):
    # Restore only the captured parent/ordinary state needed for this short
    # native snippet. This is not a full RTOS/peripheral checkpoint.
    parents = SimpleNamespace(low=f.low, sram=f.sram, backing=f.backing,
        analog=f.analog.snapshot(), afe=f.afe, wt=f.wt, diagnostic=f.diagnostic, regs=f.regs)
    m = captured_machine(create_machine, parents)
    first = m.opaque_analog_audio_power_read
    first._issued, first._completed = f.first['issued'], f.first['completed']
    assert first.snapshot() == f.first
    m.cpu.branch(READ_PC | 1)
    return m


def test_constructor_binds_actual_partial_authority_and_delegates_before_first_read(create_machine):
    m = create_machine()
    owner = m.opaque_analog_audio_power_low2_clear
    assert owner._read == m.read and owner._analog == m.analog_audio_power_request.snapshot
    assert owner._first == m.opaque_analog_audio_power_read.snapshot
    assert owner._record == m.analog_audio_power_request.record_partial_low2_clear
    before = owner.snapshot()
    assert owner.read_override(ADDRESS, 2, pc=0, sp=0) is None
    assert owner.snapshot() == before and m._active_opaque_control is None


def test_actual_native_rmw_publishes_only_known_low5_then_discards_unknown_register(create_machine, low2_fixture):
    f = low2_fixture
    m = machine_at_clear(create_machine, f)
    owner = m.opaque_analog_audio_power_low2_clear
    memory_before = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    other_before = m.virtual_wt_stop_service.snapshot(), m.opaque_analog_audio_power_read.snapshot(), m.interrupts.snapshot()
    initial = m.analog_audio_power_request.snapshot()
    events = []
    m.trace = lambda category, event, **fields: events.append(event)
    def stop(uc, pc, size, user):
        m.pending = ('stop', 'native_partial_analog_clear_complete'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=PATH[-1], end=PATH[-1])
    try:
        assert CoreMachine.run(m, 1, quantum=50) == 'native_partial_analog_clear_complete'
    finally:
        m.uc.hook_del(hook)
    assert [(row['pc'], row['direction'], row['width'], row['value']) for row in m.board.accesses] == [
        (READ_PC, 'read', 2, 0x1F), (STORE_PC, 'write', 2, 0x1C)]
    state, analog = owner.snapshot(), m.analog_audio_power_request.snapshot()
    assert state['completed'] and not state['sequence_pending']
    assert state['board_store_validated'] and state['global_store_observed']
    assert m._active_opaque_control is None and m._opaque_debug_write_hook is None
    assert analog['captured_request'] == initial['captured_request']
    assert analog['partial_control_word'] == dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0)
    assert m.board.afe.backing[ADDRESS] == 0x1C
    assert memory_before == (m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000))
    assert other_before == (m.virtual_wt_stop_service.snapshot(), m.opaque_analog_audio_power_read.snapshot(), m.interrupts.snapshot())
    assert [event for event in events if event.startswith('opaque_analog_power_low2')] == [
        'opaque_analog_power_low2_clear', 'opaque_analog_power_low2_clear_completed']
    for operation in (lambda: m.board.read(ADDRESS, 2), lambda: m.board.write(ADDRESS, 2, 0),
                      lambda: m.board.afe.write_override(ADDRESS, 2, 0)):
        with pytest.raises(Trap): operation()
    assert m.board.afe.backing[ADDRESS] == 0x1C


@pytest.mark.parametrize('operation', ['wrong_width', 'unguarded_store', 'unrelated_pending_store'])
def test_failures_cannot_publish_partial_authority_or_mutate_another_word(create_machine, low2_fixture, operation):
    m = machine_at_clear(create_machine, low2_fixture)
    before = copy.deepcopy(m.board.afe.backing), m.analog_audio_power_request.snapshot()
    with pytest.raises(Trap):
        if operation == 'wrong_width': m.board.read(ADDRESS, 4)
        elif operation == 'unguarded_store':
            m.cpu.branch(STORE_PC | 1); m.board.write(ADDRESS, 2, 0x1C)
        else:
            assert m.board.read(ADDRESS, 2) == 0x1F
            m.board.write(0x80500200, 2, 0)
    assert before == (m.board.afe.backing, m.analog_audio_power_request.snapshot())

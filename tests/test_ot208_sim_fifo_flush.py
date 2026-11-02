"""A real native FIFO flush establishes emptiness, not a card response."""
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE

from ot208.sim_startup import BASE, FIFO_COUNT, SIMPassiveStartup
from phoneemu.errors import Trap
from test_ot208_sim_timeout_request import ready, issue
from test_ot208_sim_startup_integration import native_sim


def configured():
    model, _ = ready()
    issue(model)
    model.configure_fifo_flush(enabled=True)
    return model


def flush(model):
    return model.write_override(FIFO_COUNT, 2, 1, pc=0x0817F1D2)


def test_default_off_and_before_flush_do_not_supply_a_count_reset():
    model = SIMPassiveStartup()
    with pytest.raises(Trap): model.read_override(FIFO_COUNT, 2)
    with pytest.raises(Trap): flush(model)
    model.configure_fifo_flush(enabled=True)
    with pytest.raises(Trap, match='before a modeled native FIFO flush'):
        model.read_override(FIFO_COUNT, 2)
    with pytest.raises(Trap, match='startup/request prefix'):
        flush(model)
    assert model.snapshot()['fifo']['count'] is None
    model.fifo_count = 0
    with pytest.raises(Trap, match='before a modeled native FIFO flush'):
        model.read_override(FIFO_COUNT, 2)  # No inherited zero can replace actual flush provenance.


def test_actual_flush_makes_only_fifo_count_known_empty_and_preserves_pending_timeout():
    model = configured()
    pending = deepcopy(model.snapshot()['timeout_request'])
    for count in (1,):
        assert flush(model)
        assert model.read_override(FIFO_COUNT, 2) == 0
        state = model.snapshot()
        assert state['fifo']['flush_writes'] == state['fifo']['reads'] == count
        assert state['fifo']['count'] == 0 and state['fifo']['last_write_pc'] == 0x0817F1D2
        assert state['timeout_request'] == pending and state['accepted_active_commands'] == 1
        assert state['control_knowledge']['known_mask'] == 3 and state['control_knowledge']['known_value'] == 0
        assert state['control_knowledge']['accepted_writes'] == 0
    with pytest.raises(Trap): flush(model)  # The second flush belongs to its later distinct native writer.
    for offset in (0, 0x14, 0x30):
        with pytest.raises(Trap): model.read_override(BASE + offset, 2)
    with pytest.raises(Trap): model.write_override(BASE, 2, 1)


@pytest.mark.parametrize('failure', ['width', 'bool_width', 'value', 'bool_value', 'pc',
    'timeout', 'timeout_writer', 'configuration', 'irq', 'baud', 'waiting_time'])
def test_unknown_flush_width_value_caller_or_prefix_cannot_establish_empty_count(failure):
    model = configured()
    args = dict(address=FIFO_COUNT, width=2, value=1, pc=0x0817F1D2)
    if failure == 'width': args['width'] = 4
    elif failure == 'bool_width': args['width'] = True
    elif failure == 'value': args['value'] = 0
    elif failure == 'bool_value': args['value'] = True
    elif failure == 'pc': args['pc'] += 2
    elif failure == 'timeout': model.timeout_enable_requests = 0
    elif failure == 'timeout_writer': model.last_timeout_write_pc = 0
    elif failure == 'configuration': model.configuration_value = 0
    elif failure == 'irq': model.last_write_pc = 0
    elif failure == 'baud': model.baud_rate = 0
    else: model.wait_time = 0
    before = model.snapshot()
    with pytest.raises(Trap): model.write_override(**args)
    assert model.snapshot() == before


@pytest.mark.parametrize('enabled', [0, 1, None, 'true'])
def test_fifo_selection_requires_boolean(enabled):
    with pytest.raises(ValueError): SIMPassiveStartup(retain_fifo_flush=enabled)
    with pytest.raises(ValueError): SIMPassiveStartup().configure_fifo_flush(enabled=enabled)


def test_held_model_upgrade_never_erases_pending_timeout_or_performs_a_flush():
    model = configured()
    pending = deepcopy(model.snapshot()['timeout_request'])
    for name in ('fifo_flush_writes', 'fifo_count_reads', 'last_fifo_flush_pc', 'fifo_count', 'retain_fifo_flush'):
        delattr(model, name)
    model.configure_fifo_flush(enabled=True)
    assert model.snapshot()['timeout_request'] == pending
    assert model.snapshot()['fifo']['count'] is None and model.snapshot()['fifo']['flush_writes'] == 0
    assert model.snapshot()['accepted_active_commands'] == 1


def test_real_native_count1_store_flushes_without_status_data_or_timeout_completion(native_sim):
    machine, events = native_sim()
    model = configured()
    machine.board.sim_startup = model
    machine.map_region(0x40000000, 0xA000, 'independent native SIM flush frame')
    machine.cpu.set_reg(13, 0x40005000)
    machine.cpu.set_reg(0, 4)
    machine.cpu.set_reg(14, 0x080F6EDB)
    pending = deepcopy(model.snapshot()['timeout_request'])
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_sim_fifo_flushed')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x0817F1D4, end=0x0817F1D4)
    machine.cpu.branch(0x0817F1C9)
    try:
        assert machine.run(1, quantum=15) == 'native_sim_fifo_flushed'
    finally:
        machine.uc.hook_del(hook)
    assert model.snapshot()['fifo']['flush_writes'] == 1
    assert model.snapshot()['timeout_request'] == pending
    accesses = [fields for category, event, fields in events if category == 'mmio' and event == 'access']
    assert [(fields['direction'], fields['address'], fields['width'], fields['value'], fields['pc']) for fields in accesses] == [
        ('write', FIFO_COUNT, 2, 1, 0x0817F1D2)]
    assert machine.board.read(FIFO_COUNT, 2) == 0
    with pytest.raises(Trap): machine.board.read(BASE + 0x14, 2)
    with pytest.raises(Trap): machine.board.read(BASE, 2)
    assert machine.device_transaction is None

"""Only the enabled preactivation subset is known, never a full SIM status."""
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE

from ot208.sim_startup import BASE, IRQ_ENABLE, FIFO_COUNT, FIFO_TIDE, INITIAL_IRQ_MASK, SIMPassiveStartup
from phoneemu.errors import Trap
from test_ot208_sim_tide_configuration import configured as tide_configured
from test_ot208_sim_timeout_request import completed_discard
from test_ot208_sim_startup_integration import native_sim


def configured(*, enabled=True):
    model, proof = tide_configured(), completed_discard()
    model.read_override(FIFO_TIDE, 2)
    model.write_override(FIFO_TIDE, 2, 1, pc=0x081A9B94)
    model.configure_initial_interrupt_mask(enabled=enabled, status_strobe_snapshot=lambda: proof)
    return model, proof


def issue(model):
    return model.write_override(IRQ_ENABLE, 2, INITIAL_IRQ_MASK, pc=0x0817EE4A)


def test_default_off_and_lazy_selection_do_not_invent_a_clear_strobe_or_status():
    model, _ = configured(enabled=False)
    before = model.snapshot()
    with pytest.raises(Trap): issue(model)
    assert model.snapshot() == before and before['status_eligibility']['known_mask'] == 0
    calls = []
    model.configure_initial_interrupt_mask(enabled=True, status_strobe_snapshot=lambda: calls.append(1))
    assert not calls and model.snapshot()['status_eligibility']['clear_strobe_epoch'] == 0


def test_exact_mask_retains_rw_control_and_only_known_eligible_subset_with_no_full_status():
    model, proof = configured()
    before, history = deepcopy(proof), deepcopy(model.snapshot()['timeout_request'])
    assert issue(model)
    assert proof == before and model.read_override(IRQ_ENABLE, 2) == 0x122
    state = model.snapshot()
    assert state['irq_enable'] == 0x122 and state['accepted_active_commands'] == 3
    assert state['interrupt_mask']['requests'] == 1 and state['interrupt_mask']['last_write_pc'] == 0x0817EE4A
    eligibility = state['status_eligibility']
    assert eligibility['known_mask'] == 0x122 and eligibility['known_value'] == 0
    assert eligibility['unknown_mask'] == 0xFEDD and eligibility['clear_strobe_epoch'] == 1
    assert eligibility['last_strobe_pc'] == 0x0822C0A4
    assert eligibility['RX_producer_gating_classification'].startswith('STRONG INFERENCE')
    assert model.snapshot()['timeout_request'] == history
    with pytest.raises(Trap): model.read_override(BASE + 0x14, 2)
    with pytest.raises(Trap): model.read_override(BASE, 2)
    with pytest.raises(Trap): issue(model)


def test_only_actual_second_guard_strobe_moves_epoch_without_learning_unknown_status_lanes():
    model, _ = configured()
    issue(model)
    before = deepcopy(model.snapshot())
    model.record_status_read_strobe(pc=0x0817EE4C)
    after = model.snapshot()
    expected = deepcopy(before)
    expected['status_eligibility'].update(clear_strobe_epoch=2, last_strobe_pc=0x0817EE4C)
    assert after == expected
    assert after['status_eligibility']['unknown_mask'] == 0xFEDD
    with pytest.raises(Trap): model.record_status_read_strobe(pc=0x0817EE4C)
    with pytest.raises(Trap): model.read_override(BASE + 0x14, 2)


@pytest.mark.parametrize('failure', ['controller', 'rx', 'fifo', 'flushes', 'tide', 'tide_writes',
    'retry', 'configuration', 'handshake', 'timeout_disable', 'missing_strobe', 'wrong_strobe',
    'wrong_image', 'full_status_claim', 'value', 'width', 'bool_value', 'pc'])
def test_unknown_producer_context_mask_or_clear_proof_never_becomes_zero_pending(failure):
    model, proof = configured()
    args = dict(address=IRQ_ENABLE, width=2, value=0x122, pc=0x0817EE4A)
    if failure == 'controller': model.accepted_controller_writes = 1
    elif failure == 'rx': model.accepted_rx_producer_inputs = 1
    elif failure == 'fifo': model.fifo_count = 1
    elif failure == 'flushes': model.fifo_flush_writes = 1
    elif failure == 'tide': model.tide_value = 0
    elif failure == 'tide_writes': model.tide_writes = 0
    elif failure == 'retry': model.retry_limit_value = 0x301
    elif failure == 'configuration': model.configuration_value = 0x80
    elif failure == 'handshake': model.handshake_configuration_requests = 0
    elif failure == 'timeout_disable': model.timeout_disable_requests = 0
    elif failure == 'missing_strobe': proof['read_clear_strobes'] = 0
    elif failure == 'wrong_strobe': proof['read_pc'] -= 2
    elif failure == 'wrong_image': proof['firmware_sha256'] = 'unknown'
    elif failure == 'full_status_claim': proof['physical_status_known_mask'] = 0xFFFF
    elif failure == 'value': args['value'] = 0x123
    elif failure == 'width': args['width'] = 4
    elif failure == 'bool_value': args['value'] = True
    else: args['pc'] += 2
    before = model.snapshot()
    with pytest.raises(Trap): model.write_override(**args)
    assert model.snapshot() == before
    assert model.snapshot()['status_eligibility']['known_mask'] == 0


@pytest.mark.parametrize('producer', ['accepted_controller_writes', 'accepted_rx_producer_inputs'])
@pytest.mark.parametrize('value', [1, 0.0, False])
def test_later_unmodeled_producer_invalidates_subset_and_empty_fifo_instead_of_leaking_zero(producer, value):
    model, _ = configured()
    issue(model)
    setattr(model, producer, value)  # Simulate an unmodeled producer or invalid adapter counter type.
    state = model.snapshot()
    assert state['status_eligibility']['known_mask'] == 0 and state['status_eligibility']['unknown_mask'] == 0xFFFF
    assert state['fifo']['count'] is None
    with pytest.raises(Trap): model.read_override(IRQ_ENABLE, 2)
    with pytest.raises(Trap): model.read_override(FIFO_COUNT, 2)
    with pytest.raises(Trap): model.record_status_read_strobe(pc=0x0817EE4C)
    with pytest.raises(Trap): model.read_override(BASE + 0x14, 2)


@pytest.mark.parametrize('options', [dict(enabled=1), dict(enabled=True),
    dict(enabled=True, status_strobe_snapshot={}), dict(enabled=False, status_strobe_snapshot=3)])
def test_mask_selection_requires_boolean_and_typed_lazy_callback(options):
    with pytest.raises(ValueError): SIMPassiveStartup().configure_initial_interrupt_mask(**options)


def test_actual_native_literal_construction_and_halfword_irqen_store_generate_no_status_reply(native_sim):
    machine, events = native_sim()
    model, _ = configured()
    machine.board.sim_startup = model
    machine.cpu.set_reg(4, BASE)
    pending = deepcopy(model.snapshot()['timeout_request'])
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_sim_initial_irq_mask')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x0817EE4C, end=0x0817EE4C)
    machine.cpu.branch(0x0817EE47)
    try:
        assert machine.run(1, quantum=10) == 'native_sim_initial_irq_mask'
    finally:
        machine.uc.hook_del(hook)
    accesses = [row for category, event, row in events if category == 'mmio' and event == 'access']
    assert [(row['direction'], row['address'], row['width'], row['value'], row['pc']) for row in accesses] == [
        ('write', IRQ_ENABLE, 2, 0x122, 0x0817EE4A)]
    assert model.snapshot()['status_eligibility']['known_mask'] == 0x122
    assert model.snapshot()['timeout_request'] == pending
    assert model.snapshot()['accepted_active_commands'] == 3
    assert machine.device_transaction is None

"""Foreign native CONT admission invalidates history; this owner admits none."""
from copy import deepcopy
import os

import pytest

from ot208.sim_startup import BASE, FIFO_COUNT, IRQ_ENABLE, SIMPassiveStartup
from phoneemu.errors import Trap
from test_ot208_sim_initial_interrupt_mask import configured, issue


def ready():
    model, _ = configured()
    issue(model)
    model.record_status_read_strobe(pc=0x0817EE4C)
    return model


def invalidated(before):
    expected = deepcopy(before)
    expected['control_knowledge'].update(known_mask=0, known_value=None, accepted_writes=1)
    expected['status_eligibility'].update(known_mask=0, known_value=None, unknown_mask=0xFFFF)
    expected['fifo']['count'] = None
    return expected


def test_observation_changes_only_authoritative_producer_and_derived_unknown_metadata():
    model = ready()
    before, attributes = deepcopy(model.snapshot()), deepcopy(model.__dict__)
    assert model.record_external_control_write(pc=0x0817EE66, value=1) is None
    assert model.snapshot() == invalidated(before)
    assert model.snapshot()['accepted_active_commands'] == 3
    assert model.snapshot()['timeout_request']['pending_execution_unimplemented'] is True
    attributes['accepted_controller_writes'] = 1
    assert model.__dict__ == attributes
    for address in (BASE, BASE + 0x14, IRQ_ENABLE, FIFO_COUNT):
        with pytest.raises(Trap):
            model.read_override(address, 2)
    for value in (0, 1, 4):
        with pytest.raises(Trap):
            model.write_override(BASE, 2, value, pc=0x0817EE66)
    assert model.snapshot() == invalidated(before)


@pytest.mark.parametrize('field,value', [
    ('pc', 0x0817EE64), ('pc', float(0x0817EE66)), ('pc', True),
    ('value', 0), ('value', 3), ('value', 1.0), ('value', True),
])
def test_wrong_native_observation_has_no_mutation(field, value):
    model, args = ready(), dict(pc=0x0817EE66, value=1)
    args[field] = value
    before = deepcopy(model.snapshot())
    with pytest.raises(Trap, match='observation provenance'):
        model.record_external_control_write(**args)
    assert model.snapshot() == before


@pytest.mark.parametrize('field,value', [
    ('status_clear_strobe_epoch', 1), ('last_status_strobe_pc', 0x0822C0A4),
    ('initial_interrupt_mask_requests', 0), ('last_interrupt_mask_write_pc', 0x080F6EB4),
    ('irq_enable_value', 0), ('capture_initial_interrupt_mask', False),
    ('accepted_controller_writes', 1), ('accepted_controller_writes', False),
    ('accepted_controller_writes', 0.0), ('accepted_rx_producer_inputs', 1),
    ('accepted_rx_producer_inputs', False), ('fifo_flush_writes', 1),
    ('fifo_count', 1), ('tide_value', 0), ('configuration_value', 0x80),
])
def test_missing_or_invalid_native_prefix_never_records_foreign_activation(field, value):
    model = ready()
    setattr(model, field, value)
    before = deepcopy(model.snapshot())
    with pytest.raises(Trap):
        model.record_external_control_write(pc=0x0817EE66, value=1)
    assert model.snapshot() == before


def test_default_and_incomplete_held_owner_never_synthesize_a_native_activation():
    models = [SIMPassiveStartup(), ready()]
    del models[1].accepted_controller_writes
    for model in models:
        before = deepcopy(model.__dict__)
        with pytest.raises(Trap):
            model.record_external_control_write(pc=0x0817EE66, value=1)
        assert model.__dict__ == before


def test_held_selection_and_duplicate_observation_cannot_restore_pristine_knowledge():
    model = ready()
    model.record_external_control_write(pc=0x0817EE66, value=1)
    before = deepcopy(model.snapshot())
    # A held class/configuration refresh may install callbacks, never replay or
    # erase the producer history that invalidated the old inactive-state proof.
    model.configure_initial_interrupt_mask(enabled=True, status_strobe_snapshot=lambda: {})
    assert model.snapshot() == before
    with pytest.raises(Trap):
        model.record_external_control_write(pc=0x0817EE66, value=1)
    with pytest.raises(Trap):
        model.record_status_read_strobe(pc=0x0817EE4C)
    assert model.snapshot() == before


def test_real_native_foreign_store_invalidates_only_after_its_post_store_boundary():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R6, UC_ARM_REG_PC, UC_ARM_REG_CPSR
    image = load_unlocked(path)[0].data
    model, cpu, stores = ready(), Uc(UC_ARCH_ARM, UC_MODE_ARM), []
    before = deepcopy(model.snapshot())
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0x08000000, image)
    cpu.mem_map(BASE, 0x1000)
    cpu.reg_write(UC_ARM_REG_R0, 0)
    cpu.reg_write(UC_ARM_REG_R1, BASE)
    cpu.reg_write(UC_ARM_REG_R6, 1)
    cpu.reg_write(UC_ARM_REG_CPSR, 0x80000033)
    def write(uc, access, address, size, value, user):
        # An isolated foreign-owner fixture accepts only this actual MCU store.
        # The base owner is deliberately not asked to accept CONT.
        assert (uc.reg_read(UC_ARM_REG_PC), address, size, value) == (0x0817EE66, BASE, 2, 1)
        assert model.snapshot() == before
        stores.append((address, size, value))
    def post(uc, pc, width, user):
        assert stores == [(BASE, 2, 1)] and model.snapshot() == before
        model.record_external_control_write(pc=0x0817EE66, value=1)
        uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, post, begin=0x0817EE68, end=0x0817EE68)
    cpu.emu_start(0x0817EE65, 0, count=3)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x0817EE68
    assert model.snapshot() == invalidated(before)
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image

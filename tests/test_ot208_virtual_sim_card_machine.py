"""Explicit TEST-SIM selection, native cold wiring and complete reset states.

The seeded cold-frame case is labelled an isolated native fixture. It is not
a SIM-present reset-to-Home result; that requires separate cold execution.
"""
from dataclasses import replace
from pathlib import Path
import os

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile, load_profile
from ot208.virtual_sim_card import VirtualSIMCard, CARD_CONFIG
from ot208.virtual_sim_no_atr import BASE, READ_PC, POST_PC
from phoneemu.savestates import save_state, load_state
from phoneemu.sim_card import bcd_digits
from tests.ot208_state_comparison import compare
from test_ot208_virtual_sim_no_atr import build_context
from test_ot208_sim_initial_interrupt_mask import configured


ACTIVE = Path(__file__).resolve().parents[1] / 'profiles/ot208-unlocked.toml'


@pytest.fixture(scope='module')
def firmware():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('external unlocked firmware is required')
    return Path(value)


def selected():
    return load_profile(ACTIVE, overrides=['sim_policy=virtual-card',
        'sim_shutdown_policy=strict', 'sim_retry_policy=strict'])


def test_card_selection_is_explicit_exclusive_and_does_not_change_active_noatr_defaults(firmware):
    before = ACTIVE.read_bytes()
    assert OT208Profile().sim_policy == 'strict' and load_profile(ACTIVE).sim_policy == 'virtual-no-atr'
    machine = OT208Machine(firmware, selected())
    owner = machine.virtual_sim_card
    assert type(owner) is VirtualSIMCard and owner.enabled
    assert machine.virtual_sim_no_atr is machine.virtual_sim_deactivation is machine.virtual_sim_initial_retries is None
    assert machine.opaque_sim_diagnostics is machine.opaque_sim_deactivation_probe is None
    assert owner._sim.__self__ is machine.board.sim_startup
    assert owner._second.__self__ is machine.opaque_sim_status_second
    assert owner._clock.__self__ is owner._on_irq.__self__ is machine
    assert owner.card.config == CARD_CONFIG and owner.card.inserted
    assert not owner.snapshot()['activation_epoch_started'] and owner.card.resets == 0
    assert machine.timed_device_deadlines() == [] and owner.next_deadline() is None
    assert ACTIVE.read_bytes() == before


@pytest.mark.parametrize('change', [dict(sim_shutdown_policy='virtual-completion'),
    dict(sim_retry_policy='virtual-no-response'), dict(timers=False), dict(interrupts=False),
    dict(startup_config=False), dict(variant='original'), dict(mode='strict')])
def test_card_policy_cannot_share_noatr_owners_or_omit_native_startup_dependencies(change):
    with pytest.raises(ValueError): replace(selected(), **change)


def test_complete_cold_card_archive_roundtrip_preserves_cpu_backend_files_and_callbacks(firmware, tmp_path):
    machine = OT208Machine(firmware, selected())
    target = tmp_path / 'cold-test-card.ppst'
    save_state(machine, target)
    replacement = load_state(machine, target)
    result = compare(machine, replacement)
    assert result['equal'], result['differences']
    owner = replacement.virtual_sim_card
    assert owner is not machine.virtual_sim_card and owner.card is not machine.virtual_sim_card.card
    assert owner._sim.__self__ is replacement.board.sim_startup
    assert owner._second.__self__ is replacement.opaque_sim_status_second
    assert owner._clock.__self__ is owner._on_irq.__self__ is replacement
    assert owner.card.files == machine.virtual_sim_card.card.files and owner.card.resets == 0


def test_configured_card_files_and_archive_identity_use_the_selected_profile(firmware, tmp_path):
    profile = load_profile(ACTIVE, ['sim.imsi="001019876543210"', 'sim.iccid="89010000000000000002"'],
                           sim_inserted=True, operator_name='Lab')
    machine = OT208Machine(firmware, profile)
    card = machine.virtual_sim_card.card
    assert card.files[0x6F46] == b'\0Lab' + b'\xff' * 13
    assert card.files[0x6F07] == b'\x08\x09' + bcd_digits('01019876543210')
    assert card.files[0x2FE2] == bcd_digits('89010000000000000002')
    assert card.files[0x6F74] == bytes(16)
    target = tmp_path / 'configured-card.ppst'
    save_state(machine, target)
    restored = load_state(OT208Machine(firmware, profile), target)
    assert restored.virtual_sim_card.card.config == card.config
    assert restored.virtual_sim_card.card.files == card.files
    del restored
    for other in (selected(), replace(profile, sim=replace(profile.sim, operator_name='Other'))):
        with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
            load_state(OT208Machine(firmware, other), target)


def test_native_cold_read_store_commit_uses_board_owner_invalidation_and_deadline_reschedule(firmware):
    # This fixture begins after the independently tested native configuration
    # prefix. Its declared ordinary RAM is not imported as a live phone state.
    profile = replace(selected(), entry=0x08000000, reset_cpsr=0x13, remap=False,
        boot_power=False, boot_inputs=False, assert_bootstrap=False, capture_frames=False)
    machine = OT208Machine(firmware, profile)
    context = build_context(machine.firmware.data)
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'isolated original SIM native-frame fixture')
    if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
        machine.map_region(0x40000000, 0xA000, 'isolated SIM native SRAM fixture')
    machine.write(0, bytes(context['low']))
    machine.write(0x40000000, bytes(context['sram']))
    passive, _ = configured()
    passive.write_override(BASE + 0x10, 2, 0x122, pc=0x0817EE4A)
    passive.record_status_read_strobe(pc=0x0817EE4C)
    machine.board.sim_startup = passive
    machine.opaque_sim_status = machine.opaque_sim_status_second = machine.opaque_sim_control = None
    machine.virtual_sim_card = VirtualSIMCard(machine.firmware.data, enabled=True,
        memory_read=machine.read, registers=machine.cpu.reg,
        sim_snapshot=passive.snapshot, second_status_snapshot=lambda: context['second'],
        clock=machine.device_clock, on_irq=machine.sim_irq_changed,
        on_activation=passive.record_external_control_write, instructions_per_qbit=profile.tdma_divisor)
    for index, value in enumerate(context['regs']): machine.cpu.set_reg(index, value)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x80000033)
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'isolated_native_test_card_activation')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=POST_PC, end=POST_PC)
    machine.cpu.branch(READ_PC | 1)
    try:
        assert machine.run(1, quantum=20) == 'isolated_native_test_card_activation'
    finally:
        machine.uc.hook_del(hook)
    owner = machine.virtual_sim_card
    assert owner.snapshot()['board_store_validated'] and owner.snapshot()['global_store_observed']
    assert owner.snapshot()['activation_epoch_started'] and owner.card.resets == 0
    assert passive.snapshot()['control_knowledge']['accepted_writes'] == 1
    assert passive.snapshot()['status_eligibility']['known_mask'] == 0
    assert owner.next_deadline() > machine.device_clock() and not owner.sequence_pending
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None


def test_old_no_sim_archive_cannot_select_the_new_card_or_reconstruct_activation(firmware):
    value = os.environ.get('OT208_HOME_RETURN_RUN')
    if not value:
        pytest.skip('external genuine OT208_HOME_RETURN_RUN is required')
    machine = OT208Machine(firmware, selected())
    with pytest.raises(ValueError, match='configuration'):
        load_state(machine, Path(value) / 'home-return.ppst')
    assert machine.virtual_sim_card.card.resets == 0 and machine.virtual_sim_card.next_deadline() is None

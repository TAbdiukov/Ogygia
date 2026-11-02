"""Prepared audio-off RMW through real Board/CPU with constructed entry data.

This is not a live WT-stop capture: queue, stack and readiness metadata are
explicit test doubles. Firmware instructions and constructor bindings are real.
"""
import copy
import os

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208 import opaque_audio_off_control as echo
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine
from test_ot208_opaque_audio_off_control import SP, context


def constructed_entry(machine):
    fixture = context(machine.firmware.data)
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'constructed audio-off test RAM')
    if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
        machine.map_region(0x40000000, 0xA000, 'constructed audio-off test SRAM')
    machine.write(0, bytes(fixture['low']))
    machine.write(0x40000000, bytes(fixture['sram']))
    # Synthetic readiness and authored seed maps activate the real authoritative
    # object. Keep the constructor's bound callbacks intact; do not replace the
    # Board, SHERIF object, opaque owner, native CPU or global write observer.
    sherif = machine.board.sherif
    sherif._state_callbacks = fixture['owner']._state_callbacks
    sherif._word_callbacks = fixture['owner']._word_callbacks
    assert sherif.try_activate()
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x20000033)
    for register, value in enumerate(fixture['initial_regs']):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(echo.READ_PC | 1)
    return fixture


def test_boot_peer_constructor_binds_real_authoritative_owner_without_unproved_read(create_machine):
    machine = create_machine()
    owner = machine.opaque_audio_off_control
    assert isinstance(owner, echo.OpaqueDSPAudioOffControl) and owner.enabled
    assert owner._read == machine.read
    assert owner._sherif == machine.board.sherif.snapshot
    assert owner._record == machine.board.sherif.record_audio_ctrl2_clear
    assert owner._mask == machine.board.sherif.word_known_mask
    machine.cpu.set_reg(13, SP)
    assert owner._regs(13) == machine.cpu.reg(13) == SP
    machine.cpu.branch(echo.READ_PC | 1)
    before = copy.deepcopy(owner.snapshot())
    with pytest.raises(Trap):
        machine.board.read(echo.ADDRESS, 2)
    assert owner.snapshot() == before
    assert machine.board.sherif.word_known_mask(echo.ADDRESS) == 0
    assert machine._active_opaque_control is None


def test_strict_dsp_constructor_has_no_passive_audio_off_owner():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not image:
        pytest.skip('external unlocked firmware is not configured')
    profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
        entry=0x08000000, reset_cpsr=0x13, remap=False,
        boot_power=False, boot_inputs=False, assert_bootstrap=False, capture_frames=False)
    machine = OT208Machine(image, profile)
    assert machine.opaque_audio_off_control is None
    machine.cpu.branch(echo.READ_PC | 1)
    with pytest.raises(Trap):
        machine.board.read(echo.ADDRESS, 2)
    machine.cpu.branch(echo.STORE_PC | 1)
    with pytest.raises(Trap):
        machine.board.write(echo.ADDRESS, 2, 0)


@pytest.mark.parametrize('bad', ['wrong_read_width', 'unguarded_store', 'other_word_while_pending'])
def test_board_failure_cannot_promote_unknown_or_mutate_other_authored_word(create_machine, bad):
    machine = create_machine()
    constructed_entry(machine)
    sherif, owner = machine.board.sherif, machine.opaque_audio_off_control
    before = sherif.snapshot()
    before_words = sherif.known_words
    with pytest.raises(Trap):
        if bad == 'wrong_read_width':
            machine.board.read(echo.ADDRESS, 4)
        elif bad == 'unguarded_store':
            machine.cpu.branch(echo.STORE_PC | 1)
            machine.board.write(echo.ADDRESS, 2, 0)
        else:
            assert machine.board.read(echo.ADDRESS, 2) == 0
            assert machine._active_opaque_control is owner and owner.sequence_pending
            machine.board.write(0x580002A6, 2, 0xAAAA)
    assert sherif.known_words == before_words
    assert sherif.word_known_mask(echo.ADDRESS) == 0
    assert sherif.snapshot()['full_known_words_sha256'] == before['full_known_words_sha256']
    assert sherif.snapshot()['counts']['partial_updates'] == before['counts']['partial_updates']
    assert owner.snapshot()['global_store_observed'] is False


def test_native_constructed_entry_runs_board_sequence_and_releases_only_after_known_clobbers(create_machine):
    machine = create_machine()
    fixture = constructed_entry(machine)
    owner, sherif = machine.opaque_audio_off_control, machine.board.sherif
    events = []
    machine.trace = lambda category, event, **fields: events.append((category, event, fields))
    owners = {name: copy.deepcopy(getattr(machine, name).snapshot())
              for name in ('dsp_runtime_request', 'virtual_frame_marker',
                           'dsp_upsample_fir_copy', 'afe_pending_audio_start',
                           'vbi_pending_audio_notification', 'analog_audio_power_request',
                           'virtual_initial_playback_ack', 'virtual_wt_stop_service')
              if getattr(machine, name, None) is not None}
    before_irq, before_words = machine.interrupts.snapshot(), sherif.known_words
    before_low, before_sram = bytes(fixture['low']), bytes(fixture['sram'])
    def stop(uc, pc, size, user):
        machine.pending = ('stop', 'native_audio_off_register_and_flag_clobber')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=echo.PATH[-1], end=echo.PATH[-1])
    try:
        assert CoreMachine.run(machine, 1, quantum=100) == 'native_audio_off_register_and_flag_clobber'
    finally:
        machine.uc.hook_del(hook)
    assert machine.cpu.reg(15) == echo.PATH[-1]
    assert [(row['pc'], row['address'], row['direction'], row['width'], row['value'])
            for row in machine.board.accesses] == [
        (echo.READ_PC, echo.ADDRESS, 'read', 2, 0),
        (echo.STORE_PC, echo.ADDRESS, 'write', 2, 0)]
    state = owner.snapshot()
    assert state['completed'] and not state['sequence_pending']
    assert state['board_store_validated'] and state['global_store_observed']
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    assert sherif.word_known_mask(echo.ADDRESS) == 3 and sherif.known_words == before_words
    assert sherif.snapshot()['partial_words'][echo.ADDRESS] == dict(
        representative=0, known_mask=3, unknown_mask=0xFFFC)
    assert machine.cpu.reg(0) == 1 and machine.cpu.reg(1) == 0
    assert machine.cpu.reg(13) == SP + 8 and machine.cpu.cpsr == 0x60000033
    lifecycle = [(event, data['completed'], data['sequence_pending'])
                 for category, event, data in events if event.startswith('opaque_audio_off_clear')]
    assert lifecycle == [('opaque_audio_off_clear', False, True),
                         ('opaque_audio_off_clear_completed', True, False)]
    assert machine.interrupts.snapshot() == before_irq
    for name, state in owners.items():
        assert getattr(machine, name).snapshot() == state
    assert machine.read(0, 0x100000) == before_low
    assert machine.read(0x40000000, 0xA000) == before_sram
    assert machine.read(0x08000000, len(machine.firmware.data)) == machine.firmware.data
    # No essential full-word value appears after the native echo, even when
    # the one-use owner delegates future accesses to the authoritative map.
    for width in (1, 2, 4):
        with pytest.raises(Trap):
            machine.board.read(echo.ADDRESS, width)
    machine.cpu.branch(echo.STORE_PC | 1)
    with pytest.raises(Trap):
        machine.board.write(echo.ADDRESS, 2, 0)
    assert sherif.word_known_mask(echo.ADDRESS) == 3

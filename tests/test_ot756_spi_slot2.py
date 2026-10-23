"""Controlled native slot-two TX beside the calibrated ADC, never boot proof.

Original controller reset/allocators/callbacks/counted TX/cleanup execute. Direct
ADC bus cases are declared controller tests. Legacy-parent metadata is explicitly
declared only to reproduce historical full-ADC archives; it is never a guest fix.
"""
from copy import deepcopy

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot756.serial_adc import SerialAdc
from ot756.serial_fifo import SerialFIFO, BASE, DESCRIPTOR
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_serial_adc import (adc_machine, begin, exchange, enter as adc_enter,
                                  RETURN as ADC_RETURN)  # noqa:F401
from test_ot756_serial_two_descriptors import (seed, finish, enter, protected,
    SLOT2, SP, ENTRY_SP, RETURN)
from test_ot756_external_link import until as cpu_until, advance_epoch

CS = 0x06008020


def at(m, data=b'\xC0', site=0x16480):
    f = seed(m, data)
    cpu_until(m, site, budget=200, quantum=20)
    assert m.cpu.reg(4) == SLOT2 and m.cpu.reg(13) == SP
    assert m.board.configuration[CS] == 0x8003
    return f


def old_parent(m):
    """Declared exact historical parent metadata, preserving all ADC work."""
    t = m.board.serial
    assert t.owner is t.pending is None and not t.tx_queue and not t.rx_tokens
    assert t.transfer_count == t.total_bytes == t.cancelled_transfers == 0
    assert not t.history
    t.initialized, t.phase = False, 'uninitialized'


def fail_write(m, address=BASE, width=2, value=0):
    before = protected(m)
    with pytest.raises(Trap):
        m.board.serial.write(address, width, value)
    assert protected(m) == before


@pytest.mark.parametrize('data', (b'\xC0', b'\x20\xD7\xC0',
    bytes((0xC0, 0, 0x82, 0xFF, 0xCE, 0x10, 0xEA, 0, 0xA8, 0, 0))))
def test_original_slot_two_bytes_are_discarded_transport_not_adc_commands(adc_machine, data):
    m = adc_machine
    f = at(m, data, 0x164B4)
    adc = m.board.serial.adc
    before = (deepcopy(adc.registers), deepcopy(adc.history), adc.calls,
              adc.conversion_count, adc.completed_count)
    finish(m, f)
    assert (adc.registers, adc.history, adc.calls,
            adc.conversion_count, adc.completed_count) == before
    assert adc.phase == 'idle' and adc.pending is None and not adc.tx_bytes
    assert m.board.configuration[CS] == 3


def test_slot_one_unary_c0_still_rejects_without_register_or_transport_effects(adc_machine):
    m = adc_machine
    begin(m, (0xC0,))
    assert m.board.serial.owner is None
    fail_write(m, value=1)
    assert m.board.serial.adc.registers.get(0) is None
    assert m.board.serial.transfer_count == 0


def test_inactive_cs_does_not_interpret_unconsumed_r4_as_device_selection(adc_machine):
    m = adc_machine
    m.board.configuration[CS] = 3
    m.cpu.set_reg(4, SLOT2)
    before = deepcopy(m.board.serial.adc.registers)
    assert exchange(m, (0xEA, 0)) == (b'\0\0', False)
    assert m.cpu.reg(4) == SLOT2 and m.board.serial.adc.registers == before
    assert m.board.serial.owner is None and m.board.serial.transfer_count == 0


def test_common_controller_reset_initializes_both_views_without_an_adc_result(adc_machine):
    m = adc_machine
    t = m.board.serial
    assert t.initialized is True and t.phase == 'idle'
    assert t.adc.phase == 'idle' and t.adc.calls == 0 and t.adc.conversion is None
    assert t.transfer_count == 0 and not t.history


def test_adc_pending_wire_cancellation_does_not_complete_a_conversion(adc_machine):
    m = adc_machine
    begin(m, (0xCE, 0x10))
    t = m.board.serial
    t.write(BASE, 2, 1)
    assert t.adc.phase == 'busy' and t.adc.conversion is None
    t.write(BASE, 2, 0x200)
    advance_epoch(m)
    assert t.adc.phase == 'idle' and t.adc.conversion is None
    assert t.adc.conversion_count == t.adc.completed_count == 0
    assert t.adc.calls == 0 and not t.adc.history and t.phase == 'idle'


def test_conversion_and_generic_tx_complete_only_from_their_independent_epochs(adc_machine):
    m = adc_machine
    f = seed(m, b'\xC0')
    # Declared independent ADC bus call before entering the original TX frame.
    adc_enter(m, ADC_RETURN)
    exchange(m, (0xCE, 0x10))
    t = m.board.serial
    assert t.adc.conversion is not None and t.adc.conversion['ready_ticks'] is None
    enter(m, 0x16410, ((0, 2), (1, ENTRY_SP), (2, 1)))
    cpu_until(m, 0x164D4, budget=200, quantum=20)
    assert t.phase == 'busy' and t.pending is not None
    before = protected(m)
    for _ in range(8):
        assert t.read(BASE+4, 2) == 0
    assert protected(m) == before
    advance_epoch(m, 1)
    assert t.phase == 'complete' and t.pending is None
    assert t.adc.conversion['ready_ticks'] is None
    advance_epoch(m, 1)
    assert t.adc.completed_count == 1 and t.adc.interrupt_pending
    assert t.adc.conversion['sample'] == 771
    finish(m, f)
    assert t.adc.registers.get(0) is None


@pytest.mark.parametrize('site', (0x164B4, 0x164B6, 0x164D4, 0x16504, 0x16506))
def test_current_slot_two_boundary_replacement_resave_and_native_return(
        adc_machine, tmp_path, monkeypatch, site):
    m = adc_machine
    f = at(m, site=0x164B4)
    if site != 0x164B4:
        if site in (0x164B6, 0x164D4):
            cpu_until(m, site, budget=200, quantum=20)
            assert m.board.serial.phase == 'busy'
        else:
            from test_ot756_flash_execute import until
            until(m, site, budget=200, quantum=20)
    if site == 0x16504:
        assert m.board.serial.owner is not None and m.board.configuration[CS] == 3
        assert m.u32(SLOT2) == 0
    if site == 0x16506:
        assert m.board.serial.owner is None and m.board.serial.phase == 'idle'
    path = tmp_path / f'current-slot2-{site:x}.ppst'
    old = m
    before = protected(old)
    save_state(old, path)
    with monkeypatch.context() as patch:
        def forbidden(*args, **kwargs):
            raise AssertionError('Restore must not reset, clock or replay either wire endpoint')
        patch.setattr(SerialFIFO, 'advance', forbidden)
        patch.setattr(SerialFIFO, 'write', forbidden)
        patch.setattr(SerialAdc, 'write', forbidden)
        patch.setattr(SerialAdc, 'observe_epoch', forbidden)
        m = load_state(old, path)
    assert m is not old and protected(m) == protected(old) == before
    save_state(m, tmp_path / f'resaved-slot2-{site:x}.ppst')
    finish(m, f)
    assert protected(old) == before


def test_old_full_adc_parent_omission_remains_uninitialized_until_actual_queue(
        adc_machine, tmp_path, monkeypatch):
    m = adc_machine
    exchange(m, (0xEA, 0))
    f = at(m)
    old_parent(m)
    t = m.board.serial
    assert t.adc.calls == 1 and t.adc.history[-1]['cleanup_epoch'] <= t.epochs
    before = protected(m)
    path = tmp_path / 'declared-historical-full-adc-parent.ppst'
    save_state(m, path)
    old = m
    with monkeypatch.context() as patch:
        def forbidden(*args, **kwargs):
            raise AssertionError('Load must not recover initialization or replay a wire command')
        patch.setattr(SerialFIFO, 'write', forbidden)
        patch.setattr(SerialFIFO, 'advance', forbidden)
        patch.setattr(SerialAdc, 'write', forbidden)
        patch.setattr(SerialAdc, 'observe_epoch', forbidden)
        m = load_state(old, path)
    assert protected(m) == protected(old) == before
    assert m.board.serial.initialized is False
    adc_before = deepcopy(m.board.serial.adc.summary())
    m.cpu.run(1)  # Actual original16480 STRH queue reset, not a host state default.
    assert m.board.serial.initialized is True and m.board.serial.owner is not None
    assert m.board.serial.adc.summary() == adc_before
    finish(m, f)
    assert protected(old) == before


@pytest.mark.parametrize('change', ('no-cleanup', 'nonpristine', 'bad-source'))
def test_old_parent_recovery_requires_cleanup_and_all_queue_prerequisites(adc_machine, change):
    m = adc_machine
    if change != 'no-cleanup':
        exchange(m, (0xEA, 0))
    at(m)
    old_parent(m)
    if change == 'nonpristine':
        m.board.serial.cancelled_transfers = 1
    elif change == 'bad-source':
        m.w32(SP, 0x06009800)
    fail_write(m)
    assert m.board.serial.initialized is False


@pytest.mark.parametrize('change', ('missing-cs', 'cleared-cs', 'changed-cs', 'callback',
    'saved-channel', 'lease', 'pending', 'width'))
def test_slot_two_admission_proofs_reject_atomically_without_adc_fallback(adc_machine, change):
    m = adc_machine
    at(m)
    if change == 'missing-cs':
        del m.board.configuration[CS]
    elif change == 'cleared-cs':
        m.board.configuration[CS] = 3
    elif change == 'changed-cs':
        m.board.configuration[CS] = 0x8002
    elif change == 'callback':
        m.w32(SLOT2+4, 0x03BBA965)
    elif change == 'saved-channel':
        m.w32(SP+0x10, 1)
    elif change == 'lease':
        m.device_transaction = (m.board, BASE+4, BASE+6)
    elif change == 'pending':
        m.pending = ('stop', 'DECLARED_FOREIGN_WORK')
    fail_write(m, width=4 if change == 'width' else 2)
    assert m.board.serial.adc.phase == 'idle' and m.board.serial.owner is None


def test_active_generic_owner_cannot_be_reinterpreted_as_an_adc_transaction(adc_machine):
    m = adc_machine
    at(m, site=0x164B4)
    before = protected(m)
    with pytest.raises(Trap):
        m.board.serial.adc.write(BASE, 2, 0)
    assert protected(m) == before
    m.cpu.set_reg(4, DESCRIPTOR)
    fail_write(m, value=1)


def test_active_adc_wire_prevents_native_slot_two_admission(adc_machine):
    m = adc_machine
    seed(m)
    adc_enter(m, ADC_RETURN)
    begin(m, (0xEA, 0))
    m.board.serial.write(BASE, 2, 1)
    enter(m, 0x16410, ((0, 2), (1, ENTRY_SP), (2, 1)))
    cpu_until(m, 0x16480, budget=200, quantum=20)
    fail_write(m)
    assert m.board.serial.adc.phase == 'busy' and m.board.serial.owner is None


def test_pending_generic_transfer_cannot_complete_with_its_clock_removed(adc_machine):
    m = adc_machine
    at(m, site=0x164B4)
    m.cpu.run(1)
    assert m.board.serial.phase == 'busy'
    m.board.requested_clock_mask &= ~0x10
    before = protected(m)
    with pytest.raises(Trap):
        m.board.serial.advance(1)
    assert protected(m) == before


def test_quiet_adc_epochs_do_not_revalidate_historical_journals(adc_machine, monkeypatch):
    m = adc_machine
    exchange(m, (0xEA, 0))
    t = m.board.serial
    before_calls = t.adc.calls
    def forbidden(*args, **kwargs):
        raise AssertionError('Quiet epoch must not scan serial saved-state history')
    with monkeypatch.context() as patch:
        patch.setattr(t, 'validate_state', forbidden)
        advance_epoch(m)
    assert t.adc.calls == before_calls and t.owner is None and t.phase == 'idle'


def test_asserted_slot_two_cs_cannot_fall_back_into_a_valid_slot_one_native_frame(adc_machine):
    m = adc_machine
    seed(m)
    enter(m, 0x16410, ((0, 1), (1, ENTRY_SP), (2, 1)))
    cpu_until(m, 0x16480, budget=200, quantum=20)
    assert m.cpu.reg(4) == DESCRIPTOR and m.u32(SP+0x10) == 1
    m.board.configuration[CS] = 0x8003
    fail_write(m)
    assert m.board.serial.adc.phase == 'idle' and m.board.serial.owner is None

"""Real SPI helper fragments plus controlled bus/state contracts, not boot proof."""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.machine import COPY_RANGES, OT756Machine
from ot756.profile import OT756Profile
from ot756.serial_adc import BASE, SerialAdc
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_flash_execute import until
from test_ot756_external_link import advance_epoch, architecture


RETURN, STACK, OUTPUT = 0x50000, 0x52000, 0x53000


def enter(m, pc, registers=()):
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xB3)  # Controlled no automatic IRQ dispatch.
    m.cpu.set_reg(13, STACK)
    m.cpu.set_reg(14, RETURN | 1)
    for register, value in registers:
        m.cpu.set_reg(register, value)
    m.cpu.branch(pc | 1)


@pytest.fixture
def adc_machine(firmware, tmp_path):
    m = OT756Machine(firmware, OT756Profile(virtual_full_battery=True,
        virtual_task_query_status=0, virtual_property_pair=0x1234ABCD),
        output=tmp_path/'controlled', fresh=True, read_only=True)
    m.remap()
    for destination, source, size in COPY_RANGES:
        m.memory.write_code(destination, m.firmware.data[source:source+size])
    m.memory.write_code(RETURN, b'\xfe\xe7')
    # Explicit outer board pin-selection prerequisite, matching the initialized
    # channel1 path. This is accepted storage, not an ADC/callback result.
    m.board.write(0x06002024, 2, 0x8A6A)
    # Original peripheral reset, then original channel1 allocator/template
    # initializer. No descriptor, handle, callback or returned count is planted.
    enter(m, 0x03B7561C)
    until(m, RETURN, budget=100, quantum=20)
    enter(m, 0x03B4A526)
    until(m, RETURN, budget=100, quantum=20)
    assert m.cpu.reg(0) == m.u32(0x03168244) == 1
    assert isinstance(m.board.serial.adc, SerialAdc)
    return m


def native(m, pc, registers=()):
    enter(m, pc, registers)
    until(m, RETURN, budget=1000, quantum=20)
    assert m.cpu.reg(13) == STACK


def begin(m, data):
    s = m.board.serial
    m.board.requested_clock_mask |= 0x10
    s.write(BASE, 2, 0)
    for byte in data:
        s.write(BASE+8, 2, byte)


def exchange(m, data):
    begin(m, data)
    s = m.board.serial
    s.write(BASE, 2, 1)
    before = s.adc.summary()
    assert s.read(BASE+4, 2) == 0
    s.adc.observe_epoch()
    assert s.adc.summary() == before
    advance_epoch(m)
    count = s.read(BASE+4, 2) & 7
    error = bool(s.read(BASE+4, 2) & 0x800)
    result = bytes(s.read(BASE+0x14, 1) for _ in range(count))
    s.write(BASE, 2, 0x200)
    return result, error


def protected(m):
    return (architecture(m), m.read(OUTPUT, 8), deepcopy(m.board.serial.summary()),
            m.board.interrupts.snapshot(), m.flash.snapshot(), m.pending, m.device_transaction)


@pytest.mark.parametrize('channel,sample', ((0, 771), (2, 128)))
def test_original_adc_start_status_result_bytes_and_native_return(adc_machine, channel, sample):
    m = adc_machine
    m.write(OUTPUT, b'\xA5' * 8)
    native(m, 0x03B4ABE6, ((0, channel),))
    adc = m.board.serial.adc
    assert m.cpu.reg(0) == 1
    assert adc.conversion['channel'] == channel
    assert adc.conversion['sample'] == sample
    native(m, 0x03B4AB92, ((0, OUTPUT),))
    assert m.cpu.reg(0) == 1 and m.read(OUTPUT, 2) == b'\x01\xA5'
    native(m, 0x03B4AC22, ((0, OUTPUT+2),))
    assert m.cpu.reg(0) == 1 and m.read(OUTPUT+2, 2) == sample.to_bytes(2, 'little')
    assert m.read(OUTPUT+4, 4) == b'\xA5' * 4
    assert [r['tx'] for r in list(adc.history)[-3:]] == [(0xCE, 0x10|channel), (0xEA, 0), (0xA8, 0, 0)]
    assert adc.history[-1]['reply'] == (None, sample >> 8, sample & 255)
    assert not adc.interrupt_pending
    assert not m.board.interrupts.causes  # No invented ADC IRQ owner.
    m.board.serial.validate_state()


def test_conversion_is_causal_and_status_reads_do_not_advance_time(adc_machine):
    m = adc_machine
    assert exchange(m, (0xEA, 0)) == (b'\0\0', False)
    assert m.board.serial.adc.conversion is None
    assert exchange(m, (0xCE, 0x10)) == (b'\0\0', False)
    adc = m.board.serial.adc
    before = deepcopy(adc.summary())
    for _ in range(10):
        adc.observe_epoch()
    assert adc.summary() == before and adc.completed_count == 0
    advance_epoch(m)
    assert adc.completed_count == 0
    advance_epoch(m)
    assert adc.completed_count == 1 and adc.interrupt_pending
    assert exchange(m, (0xEA, 0)) == (b'\0\1', False)
    assert adc.interrupt_pending
    assert exchange(m, (0xA8, 0, 0)) == (b'\0\x03\x03', False)
    assert not adc.interrupt_pending


@pytest.mark.parametrize('command,expected,error', ((0xE0, b'\0\0', False),
    (0xF0, b'\0', True), (0xB4, b'\0\x12\x34', False), (0xB2, b'\0\xAB\xCD', False)))
def test_existing_configured_inputs_and_explicit_revision_error_use_wire_counts(adc_machine, command, expected, error):
    m = adc_machine
    data = (command, 0, 0) if command in (0xB4, 0xB2) else (command, 0)
    assert exchange(m, data) == (expected, error)
    assert m.board.serial.receive_error.attempt_count == 0
    assert m.board.serial.material_reply.calls == m.board.serial.query_reply.calls == 0
    m.board.serial.validate_state()


@pytest.mark.parametrize('data', ((0xEF, 0), (0xEA, 0, 0), (0xA8, 0, 0),
                                (0xCE, 0x11), (0x82, 1), (0xEA, 7)))
def test_unknown_or_malformed_exchange_fails_before_start_effect(adc_machine, data):
    m = adc_machine
    begin(m, data)
    before = protected(m)
    with pytest.raises(Trap):
        m.board.serial.write(BASE, 2, 1)
    assert protected(m) == before


@pytest.mark.parametrize('address,width,value', ((BASE+8, 1, 1), (BASE+8, 2, True),
    (BASE+8, 2, 256), (BASE, 4, 0), (BASE, 2, 7)))
def test_invalid_register_abi_is_atomic(adc_machine, address, width, value):
    m = adc_machine
    before = protected(m)
    with pytest.raises(Trap):
        m.board.serial.write(address, width, value)
    assert protected(m) == before


@pytest.mark.parametrize('change', ('clock', 'lease', 'legacy-owner'))
def test_foreign_hardware_ownership_remains_strict(adc_machine, change):
    m = adc_machine
    m.board.requested_clock_mask |= 0x10
    if change == 'clock':
        m.board.requested_clock_mask &= ~0x10
    elif change == 'lease':
        m.device_transaction = (m.board, BASE+4, BASE+6)
    else:
        m.board.serial.receive_error.phase = 'queue'
    before = protected(m)
    with pytest.raises(Trap):
        m.board.serial.write(BASE, 2, 0)
    assert protected(m) == before


@pytest.mark.parametrize('mode', (0x10, 0x11, 0x12, 0x13, 0x17, 0x1B, 0x1F))
def test_valid_new_cpu_modes_and_depths_are_not_serial_admission_whitelists(adc_machine, mode):
    m = adc_machine
    m.uc.reg_write(UC_ARM_REG_CPSR, mode)
    m.cpu.set_reg(13, 0x54000)
    m.cpu.set_reg(14, 0x12345678)
    m.cpu.branch(0x50000)
    before = architecture(m)
    assert exchange(m, (0xEA, 0)) == (b'\0\0', False)
    assert architecture(m) == before


@pytest.mark.parametrize('boundary', ('conversion-pending', 'result-active', 'retired'))
def test_adc_owned_state_restores_returned_replacement_without_live_changes(adc_machine, tmp_path, boundary):
    m = adc_machine
    exchange(m, (0xCE, 0x10))
    if boundary != 'conversion-pending':
        advance_epoch(m, 2)
        if boundary == 'result-active':
            begin(m, (0xA8, 0, 0))
            m.board.serial.write(BASE, 2, 1)
            advance_epoch(m)
            assert m.board.serial.read(BASE+0x14, 1) == 0
        else:
            assert exchange(m, (0xA8, 0, 0)) == (b'\0\x03\x03', False)
    before = protected(m)
    path = tmp_path/f'CONTROLLED-ADC-{boundary}.ppst'
    save_state(m, path)
    old = m
    m = load_state(m, path)
    assert m is not old and protected(m) == before == protected(old)
    if boundary == 'conversion-pending':
        advance_epoch(m, 2)
        assert exchange(m, (0xA8, 0, 0)) == (b'\0\x03\x03', False)
    elif boundary == 'result-active':
        assert bytes(m.board.serial.read(BASE+0x14, 1) for _ in range(2)) == b'\x03\x03'
        m.board.serial.write(BASE, 2, 0x200)
    m.board.serial.validate_state()
    assert protected(old) == before


def test_replayed_conversion_or_aliased_fifo_state_is_rejected(adc_machine):
    m = adc_machine
    exchange(m, (0xCE, 0x10))
    begin(m, (0xCE, 0x12))
    before = protected(m)
    with pytest.raises(Trap, match='pending'):
        m.board.serial.write(BASE, 2, 1)
    assert protected(m) == before
    adc = m.board.serial.adc
    adc.rx_bytes = adc.tx_bytes
    with pytest.raises(ValueError):
        adc.validate_state()


def test_busy_spi_cannot_complete_after_its_clock_is_removed(adc_machine):
    m = adc_machine
    begin(m, (0xEA, 0))
    m.board.serial.write(BASE, 2, 1)
    m.board.requested_clock_mask &= ~0x10
    before = protected(m)
    with pytest.raises(Trap, match='clock'):
        m.board.serial.advance(1)
    assert protected(m) == before

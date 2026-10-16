"""Bounded stored PWM fields leave native policy and output unimplemented."""
from types import SimpleNamespace

import pytest

from ot756.board import Board
from ot756.firmware import IMAGE_SHA256
from ot756.pwm import BASE, READ_SITES, WRITE_SITES, CODE_GUARDS, PwmConfig
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def original_bytes():
    data = bytearray(0xB707A4)
    for _, _, spans in CODE_GUARDS:
        for start, size in spans:
            offset = start-0x03000000
            data[offset:offset+size] = bytes((index*3+1) & 255 for index in range(size))
    return bytes(data)


class PwmMachine:
    def __init__(self, original_bytes):
        self.firmware = SimpleNamespace(sha256=IMAGE_SHA256, data=original_bytes)
        self.overrides = {}
        self.pc, self.cpsr = 0x03B70786, 0x33
        self.board = Board(self)
        self.board.requested_clock_mask = 0x840

    def context(self):
        return dict(pc=self.pc, cpsr=self.cpsr, mode=self.cpsr & 31,
                    state='Thumb' if self.cpsr & 32 else 'ARM', lr=0x03B70779, sp=0x2A1C)

    def trace(self, *args, **kwargs):
        pass

    def read(self, address, size):
        offset = address-0x03000000
        return bytes(self.overrides.get(address+index, self.firmware.data[offset+index])
                     for index in range(size))


@pytest.fixture
def machine(original_bytes):
    return PwmMachine(original_bytes)


@pytest.mark.parametrize('address,pc', tuple((a, pc) for a, pcs in READ_SITES.items() for pc in pcs))
def test_original_halfword_consumers_read_only_virtual_reset_storage(machine, address, pc):
    machine.pc = pc
    assert machine.board.read(address, 2) == 0
    assert machine.board.read(address, 2) == 0
    assert machine.board.pwm.write_count == 0
    assert machine.board.pwm.read_count == 2
    assert machine.board.requested_clock_mask == 0x840
    assert machine.board.timers.elapsed_ticks == 0
    assert machine.board.interrupts.causes == 0


@pytest.mark.parametrize('address,pc,value', ((BASE, 0x03B7079A, 100),
    (BASE+8, 0x03B7078C, 1023), (BASE+8, 0x03B3BD3E, 20),
    (BASE+12, 0x03B4B89C, 0xA000), (BASE+12, 0x03B4B8A8, 0xA123)))
def test_original_stores_retain_native_fields_without_signal_completion(machine, address, pc, value):
    machine.pc = pc
    machine.board.write(address, 2, value)
    machine.pc = min(READ_SITES[address])
    assert machine.board.read(address, 2) == value
    assert machine.board.pwm.write_count == 1
    assert machine.board.configuration == {0x06000004: 0}
    assert machine.board.requested_clock_mask == 0x840
    assert 'no physical waveform' in machine.board.pwm.summary()['coverage']
    machine.board.pwm.validate_state()


@pytest.mark.parametrize('changed', ('width', 'pc', 'arm', 'mode', 'clock', 'image', 'code', 'literal'))
def test_first_observed_read_requires_original_supported_context(machine, changed):
    width = 2
    if changed == 'width':
        width = 4
    elif changed == 'pc':
        machine.pc += 2
    elif changed == 'arm':
        machine.cpsr = 0x13
    elif changed == 'mode':
        machine.cpsr = 0x32
    elif changed == 'clock':
        machine.board.requested_clock_mask = 0
    elif changed == 'image':
        machine.firmware.sha256 = '0'*64
    else:
        address = 0x03B70774 if changed == 'code' else 0x03B707A0
        machine.overrides[address] = machine.read(address, 1)[0] ^ 1
    with pytest.raises(Trap, match='PWM configuration'):
        machine.board.read(BASE+8, width)
    assert machine.board.pwm.read_count == 0
    assert not any(machine.board.pwm.registers.values())


@pytest.mark.parametrize('address,width,pc,value', ((BASE+4, 2, 0x03B7079A, 1),
    (BASE+8, 4, 0x03B7078C, 1), (BASE+8, 2, 0x03B70786, 1),
    (BASE+8, 2, 0x03B7078C, 0x400), (BASE+8, 2, 0x03B7078C, True),
    (BASE+12, 2, 0x03B4B89C, 0x0400)))
def test_no_other_width_command_register_or_preserved_reset_bits_are_authorized(machine, address, width, pc, value):
    machine.pc = pc
    with pytest.raises(Trap, match='PWM configuration'):
        machine.board.write(address, width, value)
    assert machine.board.pwm.write_count == 0


def test_storage_survives_clock_disable_and_new_reset_recreates_virtual_baseline(machine):
    machine.pc = 0x03B7078C
    machine.board.write(BASE+8, 2, 1023)
    machine.board.requested_clock_mask = 0
    assert machine.board.pwm.registers[BASE+8] == 1023
    machine.board.pwm.validate_state()
    machine.board.pwm = PwmConfig(machine)
    assert all(value == 0 for value in machine.board.pwm.registers.values())
    machine.board.pwm.validate_state()


@pytest.mark.parametrize('changed', ('register_missing', 'register_extra', 'duty_reserved',
    'period_reserved', 'unwritten_channel1_period', 'bool_value', 'negative_count', 'bool_count'))
def test_saved_configuration_rejects_unknown_or_unrecovered_fields(machine, changed):
    pwm = machine.board.pwm
    if changed == 'register_missing':
        del pwm.registers[BASE]
    elif changed == 'register_extra':
        pwm.registers[BASE+16] = 0
    elif changed == 'duty_reserved':
        pwm.registers[BASE+8] = 0x400
    elif changed == 'period_reserved':
        pwm.registers[BASE+12] = 0x400
    elif changed == 'unwritten_channel1_period':
        pwm.registers[BASE+4] = 1
    elif changed == 'bool_value':
        pwm.registers[BASE] = False
    elif changed == 'negative_count':
        pwm.read_count = -1
    else:
        pwm.write_count = True
    with pytest.raises(ValueError, match='PWM configuration'):
        pwm.validate_state()


def test_neighboring_aperture_does_not_become_readable(machine):
    with pytest.raises(Trap, match='unimplemented MMIO read'):
        machine.board.read(BASE+16, 2)

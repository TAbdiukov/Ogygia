"""Native cold shutdown owns one bounded, causal virtual power transition."""
from types import SimpleNamespace

import pytest

from ot756.board import Board
from ot756.firmware import IMAGE_SHA256
from ot756.profile import OT756Profile
from ot756.power import (BASE, STATUS, PREPARE_PC, STATUS_PC, OFF_PC,
                         ENTRY_LR, POLL_LR, PowerControl)
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def original_bytes():
    # Synthetic code bytes exercise identity guards; native execution is a
    # separate external-image milestone, never established by this fixture.
    data = bytearray(0xBB9C30)
    for offset, size in ((0xB42790, 0x24), (0xB42820, 8), (0xB48A00, 4),
                         (0xBB9BB8, 0x4A), (0xBB9C2C, 4)):
        data[offset:offset+size] = bytes((index*7+3) & 255 for index in range(size))
    return bytes(data)


class PowerMachine:
    def __init__(self, original_bytes):
        # This synthetic cold-power fixture has no ADC/factory image. The real
        # Board now requires a profile; battery behavior is covered separately.
        self.profile = OT756Profile(virtual_full_battery=False)
        self.firmware = SimpleNamespace(sha256=IMAGE_SHA256, data=original_bytes)
        self.ram = bytearray(0x60000)
        self.memory = SimpleNamespace(descriptors=[SimpleNamespace(
            base=0, size=len(self.ram), permissions='rwx')])
        self.overrides = {}
        self.pc, self.lr, self.sp, self.cpsr = PREPARE_PC, ENTRY_LR, 0x2A34, 0x33
        self.registers = {4: 0x060028C0, 5: BASE}
        self.cpu = SimpleNamespace(reg=lambda index: self.registers[index])
        self.events = []
        self.board = Board(self)
        self.board.configuration[BASE] = 0x14
        self.board.interrupts.depth = 1
        self.ram[self.sp+12:self.sp+16] = ENTRY_LR.to_bytes(4, 'little')

    def trace(self, *args, **kwargs):
        self.events.append((args, kwargs))

    def context(self):
        return dict(pc=self.pc, lr=self.lr, sp=self.sp, cpsr=self.cpsr,
                    mode=self.cpsr & 31, state='Thumb' if self.cpsr & 32 else 'ARM')

    def read(self, address, size):
        if 0 <= address and address+size <= len(self.ram):
            return bytes(self.ram[address:address+size])
        offset = address-0x03000000
        return bytes(self.overrides.get(address+index, self.firmware.data[offset+index])
                     for index in range(size))


@pytest.fixture
def machine(original_bytes):
    return PowerMachine(original_bytes)


def prepare(machine):
    machine.board.write(BASE, 2, 0x10)
    machine.pc, machine.lr = STATUS_PC, POLL_LR
    machine.board.interrupts.depth -= 1  # The original LDRH gate release executes.


def finish(machine):
    prepare(machine)
    machine.board.power.advance(2)
    assert machine.board.read(STATUS, 2) == 0
    machine.pc = OFF_PC
    machine.board.write(BASE, 2, 1)


def test_prepare_wait_and_off_require_causal_completion_and_native_observation(machine):
    power = machine.board.power
    before = bytes(machine.ram)
    context = machine.context()
    prepare(machine)
    assert power.phase == 'preparing' and power.pending == {'remaining_ticks': 2}
    assert machine.board.read(STATUS, 2) == 2
    assert machine.board.read(STATUS, 2) == 2
    power.advance(0)
    assert machine.board.read(STATUS, 2) == 2
    power.advance(1)
    assert machine.board.read(STATUS, 2) == 2
    power.validate_state()
    power.advance(1)
    assert power.phase == 'prepared' and power.pending is None
    assert machine.board.read(STATUS, 2) == 0
    machine.pc = OFF_PC
    machine.board.write(BASE, 2, 1)
    assert power.phase == 'off' and power.off_ticks == 2
    assert power.summary()['coverage'].startswith('virtual cold shutdown')
    assert machine.board.configuration[BASE] == 0x14
    assert bytes(machine.ram) == before
    assert machine.cpu.reg(4) == 0x060028C0 and machine.cpu.reg(5) == BASE
    # The endpoint does not jump to or emulate the original terminal loop.
    assert machine.pc == OFF_PC and machine.sp == context['sp']
    power.validate_state()


@pytest.mark.parametrize('ticks', (2, 3, 50))
def test_large_time_epoch_completes_at_requested_tick_without_poll_side_effects(machine, ticks):
    prepare(machine)
    machine.board.power.advance(ticks)
    assert machine.board.power.prepared_ticks == 2
    assert machine.board.power.elapsed_ticks == ticks
    assert not machine.board.power.ready_observed
    machine.board.power.validate_state()


def test_off_rejected_before_prepare_completion_or_zero_busy_observation(machine):
    prepare(machine)
    machine.pc = OFF_PC
    with pytest.raises(Trap, match='off command requires'):
        machine.board.write(BASE, 2, 1)
    machine.board.power.advance(2)
    with pytest.raises(Trap, match='off command requires'):
        machine.board.write(BASE, 2, 1)
    assert machine.board.power.phase == 'prepared'


@pytest.mark.parametrize('address,width,value', ((BASE, 1, 0x10), (BASE, 4, 0x10),
    (BASE, 2, 0x20), (BASE, 2, True), (STATUS, 2, 1)))
def test_cold_owner_only_accepts_original_halfword_prepare_command(machine, address, width, value):
    with pytest.raises(Trap, match='cold power'):
        # Test the cold protocol itself; Board20 is now a separate pulse.
        machine.board.power.write(address, width, value)
    assert machine.board.power.phase == 'idle'


@pytest.mark.parametrize('changed', ('pc', 'lr', 'arm', 'mode', 'sp', 'frame',
    'r4', 'r5', 'gate', 'initialization', 'image', 'code', 'literal', 'caller', 'delay'))
def test_prepare_requires_exact_native_shutdown_ownership(machine, changed):
    if changed == 'pc':
        machine.pc += 2
    elif changed == 'lr':
        machine.lr += 2
    elif changed == 'arm':
        machine.cpsr = 0x13
    elif changed == 'mode':
        machine.cpsr = 0x32
    elif changed == 'sp':
        machine.sp += 2
    elif changed == 'frame':
        machine.ram[machine.sp+12] ^= 1
    elif changed in ('r4', 'r5'):
        machine.registers[int(changed[1])] += 4
    elif changed == 'gate':
        machine.board.interrupts.depth = 0
    elif changed == 'initialization':
        del machine.board.configuration[BASE]
    elif changed == 'image':
        machine.firmware.sha256 = '0'*64
    else:
        address = {'code': 0x03B42792, 'literal': 0x03B42820, 'caller': 0x03B48A00,
                   'delay': 0x03BB9BFC}[changed]
        machine.overrides[address] = machine.read(address, 1)[0] ^ 1
    with pytest.raises(Trap, match='cold power'):
        machine.board.write(BASE, 2, 0x10)
    assert machine.board.power.phase == 'idle'


@pytest.mark.parametrize('changed', ('pc', 'lr', 'sp', 'gate', 'width'))
def test_status_preserves_original_owner_and_gate_release(machine, changed):
    prepare(machine)
    width = 2
    if changed == 'pc':
        machine.pc += 2
    elif changed == 'lr':
        machine.lr += 2
    elif changed == 'sp':
        machine.sp += 4
    elif changed == 'gate':
        machine.board.interrupts.depth = 1
    else:
        width = 4
    with pytest.raises(Trap, match='cold power'):
        machine.board.read(STATUS, width)
    assert machine.board.power.pending['remaining_ticks'] == 2


def test_no_unowned_status_or_command_readback(machine):
    machine.pc, machine.lr = STATUS_PC, POLL_LR
    machine.board.interrupts.depth = 0
    with pytest.raises(Trap, match='cold power'):
        machine.board.read(STATUS, 2)
    with pytest.raises(Trap, match='unimplemented power read'):
        machine.board.read(BASE, 2)


def test_reset_new_component_cancels_pending_without_modifying_ram(machine):
    prepare(machine)
    before = bytes(machine.ram)
    machine.board.power = PowerControl(machine)
    assert machine.board.power.phase == 'idle' and machine.board.power.pending is None
    machine.board.power.advance(2)
    assert machine.board.power.phase == 'idle'
    assert bytes(machine.ram) == before
    machine.board.power.validate_state()


@pytest.mark.parametrize('ticks', (-1, True, 1.5))
def test_advance_requires_raw_nonnegative_integer_ticks(machine, ticks):
    with pytest.raises(ValueError, match='nonnegative integer'):
        machine.board.power.advance(ticks)
    assert machine.board.power.elapsed_ticks == 0


@pytest.mark.parametrize('changed', ('pending_count', 'pending_extra', 'overdue', 'epoch_only', 'tick_only', 'ready',
    'owner_sp', 'owner_depth', 'owner_extra', 'saved_frame', 'code'))
def test_pending_state_rejects_unreproducible_or_foreign_ownership(machine, changed):
    prepare(machine)
    power = machine.board.power
    if changed == 'pending_count':
        power.pending['remaining_ticks'] = 3
    elif changed == 'pending_extra':
        power.pending['reply'] = 0
    elif changed == 'overdue':
        power.elapsed_ticks = 2
    elif changed == 'epoch_only':
        power.elapsed_ticks = power.epochs = 1
    elif changed == 'tick_only':
        power.elapsed_ticks, power.pending['remaining_ticks'] = 1, 1
    elif changed == 'ready':
        power.ready_observed = True
    elif changed == 'owner_sp':
        power.owner['sp'] = 0x60000
    elif changed == 'owner_depth':
        power.owner['entry_gate_depth'] = 0
    elif changed == 'owner_extra':
        power.owner['ready'] = True
    elif changed == 'saved_frame':
        machine.ram[machine.sp+12] ^= 1
    else:
        machine.overrides[0x03B42790] = 0
    with pytest.raises(ValueError, match='cold power'):
        power.validate_state()


@pytest.mark.parametrize('changed', ('ready', 'prepared_ticks', 'prepared_epoch', 'off_ticks', 'pending'))
def test_completed_state_rejects_inconsistent_shutdown_lifetime(machine, changed):
    finish(machine)
    power = machine.board.power
    if changed == 'ready':
        power.ready_observed = False
    elif changed == 'prepared_ticks':
        power.prepared_ticks = 1
    elif changed == 'prepared_epoch':
        power.prepared_epoch = 0
    elif changed == 'off_ticks':
        power.off_ticks = 1
    else:
        power.pending = {'remaining_ticks': 1}
    with pytest.raises(ValueError, match='cold power'):
        power.validate_state()


def test_initial_startup_command_remains_separate_board_initialization(machine):
    machine.pc = 0x03B4223C
    machine.board.write(BASE, 2, 0x14)
    assert machine.board.configuration[BASE] == 0x14
    assert machine.board.power.phase == 'idle'
    machine.board.validate_state()
    machine.board.power.validate_state()

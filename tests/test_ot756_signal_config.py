"""Stored signal/pin configuration; isolated native fixtures are not boot."""
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot756.board import (Board, PIN_MODE, WRITE_ONLY_PIN_SITES, WRITE_ONLY_PIN_GUARDS,
                         COPIED_PIN_START, COPIED_PIN_RAW, COPIED_PIN_SIZE)
from ot756.firmware import IMAGE_SHA256, load_ot756
from ot756.profile import OT756Profile
from ot756.pwm import CODE_GUARDS, READ_SITES, WRITE_SITES, SIGNAL
from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


@pytest.fixture(scope='module')
def original_bytes():
    data = bytearray(COPIED_PIN_RAW + COPIED_PIN_SIZE)
    spans = [(start, size) for _, _, group in CODE_GUARDS for start, size in group]
    spans += [(start, size) for _, _, group in WRITE_ONLY_PIN_GUARDS for start, size in group]
    spans.append((0x03B4B910, 0x22))
    for start, size in spans:
        offset = start-0x03000000
        data[offset:offset+size] = bytes((index*3+1) & 255 for index in range(size))
    data[COPIED_PIN_RAW:COPIED_PIN_RAW+COPIED_PIN_SIZE] = bytes(
        (index*7+3) & 255 for index in range(COPIED_PIN_SIZE))
    return bytes(data)


class SignalMachine:
    def __init__(self, original_bytes):
        self.profile = OT756Profile()
        self.firmware = SimpleNamespace(sha256=IMAGE_SHA256, data=original_bytes)
        self.pc, self.cpsr = 0x03B706F8, 0x33
        self.overrides = {}
        self.remapped = True
        self.board = Board(self)
        self.board.requested_clock_mask = 0x800

    def context(self):
        return dict(pc=self.pc, cpsr=self.cpsr, mode=self.cpsr & 31,
                    state='Thumb' if self.cpsr & 32 else 'ARM', lr=0x03B706F7, sp=0x2A24)

    def trace(self, *args, **kwargs):
        pass

    def read(self, address, size):
        if COPIED_PIN_START <= address and address+size <= COPIED_PIN_START+COPIED_PIN_SIZE:
            offset = COPIED_PIN_RAW + address-COPIED_PIN_START
        else:
            offset = address-0x03000000
        return bytes(self.overrides.get(address+index, self.firmware.data[offset+index])
                     for index in range(size))


@pytest.fixture
def machine(original_bytes):
    return SignalMachine(original_bytes)


@pytest.mark.parametrize('pc', tuple(READ_SITES[SIGNAL]))
def test_original_halfword_sites_read_stored_signal_fields(controlled_library, pc):
    machine = controlled_library
    machine.cpu.branch(pc | 1)
    machine.board.requested_clock_mask = 0x800
    assert machine.board.read(SIGNAL, 2) == 0
    machine.board.pwm.registers[SIGNAL] = 0xC140
    assert machine.board.read(SIGNAL, 2) == 0xC140
    assert machine.board.requested_clock_mask == 0x800
    assert machine.board.timers.elapsed_ticks == 0
    assert machine.board.interrupts.causes == 0


@pytest.mark.parametrize('pc,value', ((0x03B706C8, 0xC140), (0x03B70702, 0x2080),
    (0x03B4B8E6, 0x80), (0x03B4B8F2, 0x40), (0x03B3BE16, 0xC140)))
def test_original_signal_stores_are_retained_even_if_clock_later_disabled(controlled_library, pc, value):
    machine = controlled_library
    machine.cpu.branch(pc | 1)
    machine.board.write(SIGNAL, 2, value)
    assert machine.board.pwm.registers[SIGNAL] == value
    machine.board.requested_clock_mask = 0
    machine.board.pwm.validate_state()
    # Neither an over-period duty nor clock removal normalizes software bit15.
    assert machine.board.pwm.registers[SIGNAL] == value


@pytest.mark.parametrize('changed', ('width', 'image'))
def test_signal_requires_known_width_and_supported_image(controlled_library, changed):
    machine = controlled_library
    width = 2
    if changed == 'width': width = 4
    else: machine.firmware = SimpleNamespace(data=b'', file_data=b'', sha256='0'*64)
    with pytest.raises(Trap):
        machine.board.read(SIGNAL, width)
    assert machine.board.pwm.read_count == 0


@pytest.mark.parametrize('changed', ('pc', 'mode', 'arm', 'clock', 'code', 'literal'))
def test_signal_storage_does_not_admit_callers_or_require_requested_clock(controlled_library, changed):
    from unicorn.arm_const import UC_ARM_REG_CPSR
    from test_ot756_pwm import other_state
    machine = controlled_library
    if changed == 'pc': machine.cpu.branch(0x50001)
    elif changed == 'mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x32)
    elif changed == 'arm': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif changed == 'clock': machine.board.requested_clock_mask = 0
    else:
        address = 0x03B706FC if changed == 'code' else 0x03B70710
        machine.write(address, b'\0' * 4)
    before = other_state(machine)
    machine.board.write(SIGNAL, 2, 0xFFFF)
    assert machine.board.read(SIGNAL, 2) == 0xFFFF
    assert other_state(machine) == before


@pytest.mark.parametrize('value', (-1, 0x10000, True))
def test_signal_saved_word_is_bounded_without_invented_reserved_bits(machine, value):
    machine.board.pwm.registers[SIGNAL] = value
    with pytest.raises(ValueError, match='PWM configuration'):
        machine.board.pwm.validate_state()


def test_signal_missing_word_and_adjacent_aperture_are_not_authorized(machine):
    del machine.board.pwm.registers[SIGNAL]
    with pytest.raises(ValueError, match='PWM configuration'):
        machine.board.pwm.validate_state()
    with pytest.raises(Trap, match='unimplemented MMIO read'):
        machine.board.read(SIGNAL+4, 2)


def test_pin_virtual_baseline_and_native_init_shutdown_values_need_no_signal_clock(machine):
    machine.board.requested_clock_mask = 0
    machine.pc = 0x03B4B900
    assert machine.board.read(PIN_MODE, 2) == 0
    machine.pc = 0x03B4B90C
    machine.board.write(PIN_MODE, 2, 6)
    machine.pc = 0x03B4B922
    assert machine.board.read(PIN_MODE, 2) == 6
    machine.pc = 0x03B4B92E
    machine.board.write(PIN_MODE, 2, 3)
    machine.board.validate_state()
    assert machine.board.signal_pin_mode == 3
    assert machine.board.timers.elapsed_ticks == 0
    assert machine.board.interrupts.causes == 0


@pytest.mark.parametrize('changed', ('width', 'pc', 'mode', 'image', 'code', 'literal'))
def test_pin_read_is_independent_of_caller_and_instruction_bytes(machine, changed):
    machine.pc, width = 0x03B4B900, 2
    if changed == 'width':width = 4
    elif changed == 'pc':machine.pc += 2
    elif changed == 'mode':machine.cpsr = 0x32
    elif changed == 'image':machine.firmware.sha256 = '0'*64
    else:
        address = 0x03B4B908 if changed == 'code' else 0x03B4BAB0
        machine.overrides[address] = machine.read(address, 1)[0] ^ 1
    if changed in ('width', 'image'):
        with pytest.raises(Trap, match='configuration storage'):machine.board.read(PIN_MODE, width)
    else:assert machine.board.read(PIN_MODE, width) == 0
    assert machine.board.signal_pin_mode == 0


@pytest.mark.parametrize('pc,value', ((0x03B4B90C, 3), (0x03B4B92E, 6),
    (0x03B4B900, 6), (0x03B4B90C, True), (0x03B4B900, None)))
def test_pin_writes_retain_halfword_values_from_new_callers(machine, pc, value):
    machine.pc = pc
    if type(value) is not int:
        with pytest.raises(Trap, match='configuration storage'):machine.board.write(PIN_MODE, 2, value)
        assert machine.board.signal_pin_mode == 0
    else:
        machine.board.write(PIN_MODE, 2, value)
        assert machine.board.read(PIN_MODE, 2) == value


@pytest.mark.parametrize('value', (True, -1, 0x10000))
def test_pin_saved_policy_rejects_invalid_halfword(machine, value):
    machine.board.signal_pin_mode = value
    with pytest.raises(ValueError, match='signal pin'):
        machine.board.validate_state()


def test_pin_reset_and_missing_state_do_not_reuse_foreign_fields(machine):
    machine.board.signal_pin_mode = 6
    replacement = Board(machine)
    assert replacement.signal_pin_mode == 0
    del machine.board.signal_pin_mode
    with pytest.raises(ValueError, match='signal pin'):
        machine.board.validate_state()


@pytest.mark.parametrize('pc,value', tuple(WRITE_ONLY_PIN_SITES[0x06008058].items()))
def test_display_pin_only_records_original_halfword_store_without_readback(machine, pc, value):
    machine.pc = pc
    machine.board.write(0x06008058, 2, value)
    assert machine.board.configuration[0x06008058] == value
    machine.board.validate_state()
    for address in (0x06008058, 0x06008054, 0x0600805C):
        with pytest.raises(Trap, match='unimplemented MMIO read'):
            machine.board.read(address, 2)
    assert machine.board.signal_pin_mode == 0
    assert machine.board.timers.elapsed_ticks == 0
    assert machine.board.interrupts.causes == 0


@pytest.mark.parametrize('changed', ('width', 'pc', 'mode', 'image', 'code', 'literal', 'value'))
def test_display_pin_stores_do_not_inspect_the_callers_code_or_field_value(machine, changed):
    machine.pc, width, value = 0x03B48716, 2, 3
    if changed == 'width':width = 4
    elif changed == 'pc':machine.pc += 2
    elif changed == 'mode':machine.cpsr = 0x32
    elif changed == 'image':machine.firmware.sha256 = '0'*64
    elif changed == 'value':value = 0x8003
    else:
        address = 0x03B48714 if changed == 'code' else 0x03B48AF4
        machine.overrides[address] = machine.read(address, 1)[0] ^ 1
    if changed in ('width', 'image'):
        with pytest.raises(Trap, match='configuration storage'):machine.board.write(0x06008058, width, value)
        assert 0x06008058 not in machine.board.configuration
    else:
        machine.board.write(0x06008058, width, value)
        assert machine.board.configuration[0x06008058] == value


def test_display_pin_saved_key_is_full_halfword_and_reset_clears_storage(machine):
    machine.pc = 0x03B48716
    machine.board.write(0x06008058, 2, 3)
    assert 0x06008058 not in Board(machine).configuration
    machine.board.configuration[0x06008058] = 0x4003
    machine.board.validate_state()
    machine.board.configuration[0x06008058] = 0x10000
    with pytest.raises(ValueError, match='board configuration'):machine.board.validate_state()


@pytest.fixture(scope='module')
def external_image():
    filename = os.environ.get('OT756_FIRMWARE')
    if not filename:
        pytest.skip('Set OT756_FIRMWARE for isolated original signal configuration fixtures')
    path = Path(filename)
    assert path.is_file(), 'OT756_FIRMWARE is configured but missing'
    return load_ot756(path)


@pytest.fixture
def native_signal_fixture(external_image):
    """Controlled original routine entry; no reset, task or UI coverage claim."""
    from phoneemu.cpu import CPUModel, ResetState
    from phoneemu.machine import CoreMachine
    from phoneemu.memory import MemoryRegion
    from ot756.profile import OT756Profile
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0x33), native_hooks='python')
    machine.profile = OT756Profile(virtual_full_battery=False)
    machine.firmware = external_image
    machine.memory.map(MemoryRegion(0, 0x60000, 'controlled signal fixture RAM', 'rwx', 0))
    machine.memory.map(MemoryRegion(0x03000000, 0x400000, 'controlled signal shadow RAM', 'rwx', 0))
    machine.memory.map(MemoryRegion(0x03800000, 0x800000, 'original signal fixture ROM', 'rx'))
    machine.write(0x03800000, external_image.data[0x800000:])
    machine.context = lambda: dict(pc=machine.cpu.reg(15), cpsr=machine.cpu.cpsr,
        mode=machine.cpu.cpsr & 31, state='Thumb' if machine.cpu.cpsr & 32 else 'ARM',
        lr=machine.cpu.reg(14), sp=machine.cpu.reg(13))
    machine.board = Board(machine)
    # The general PWM endpoint shares this model's actual image proof only;
    # this isolated CoreMachine has no NOR device and executes no ROM import.
    from ot756.rom_library import RomLibrary
    machine.flash = None
    machine.rom_library = RomLibrary(machine)
    machine.map_device(0x06000000, 0x10000, machine.board)
    machine.cpu.set_reg(13, 0x3000)
    machine.cpu.set_reg(14, 0x1001)
    return machine


def execute_to_fixture_return(machine, entry, argument=0):
    machine.cpu.set_reg(0, argument)
    machine.cpu.branch(entry | 1)
    for _ in range(12):
        machine.uc.emu_start(machine.cpu.reg(15) | 1, 0x1000, count=200)
        assert machine.pending is None
        if machine.cpu.reg(15) == 0x1000:
            return
        # Explicit controlled time epochs; reads never advance the counter.
        machine.board.timers.advance(1)
    pytest.fail('isolated original signal routine did not return within bounded fixture work')


@pytest.mark.parametrize('initial,duty,expected,clock_enabled', (
    (0x8040, 0, 0x0040, False),
    (0x80C0, 32, 0xA0C0, True),
    (0x00C0, 65, 0xC1C0, False),
    (0x0080, 1, 0x8180, False),
    (0xFF64, 5, 0x8564, True),
))
def test_external_original_setter_and_control_retain_fields_and_native_clock_choice(
        native_signal_fixture, initial, duty, expected, clock_enabled):
    machine = native_signal_fixture
    machine.board.pwm.registers[SIGNAL] = initial
    execute_to_fixture_return(machine, 0x03B706EC, duty)
    assert machine.board.pwm.registers[SIGNAL] == expected
    assert bool(machine.board.requested_clock_mask & 0x800) == clock_enabled
    assert machine.board.interrupts.depth == 0
    assert machine.cpu.reg(13) == 0x3000
    if not clock_enabled:
        assert machine.board.timers.elapsed_ticks > 0  # Original delay ran.
    else:
        assert machine.board.timers.elapsed_ticks == 0


def test_external_original_pin_branch_stores_init6_then_shutdown3_without_signal_clock(native_signal_fixture):
    machine = native_signal_fixture
    # Enter original final branch with its explicitly constructed saved frame.
    machine.w32(0x3014, 0x1001)
    execute_to_fixture_return(machine, 0x03B4B8FE)
    assert machine.board.signal_pin_mode == 6
    machine.cpu.set_reg(13, 0x3000)
    machine.w32(0x3004, 0x1001)
    execute_to_fixture_return(machine, 0x03B4B920)
    assert machine.board.signal_pin_mode == 3
    assert machine.board.requested_clock_mask == 0


@pytest.mark.parametrize('entry,end', ((0x03B48712, 0x03B48718),
    (0x03BBAF78, 0x03BBAF7E), (0x03BBAF9E, 0x03BBAFA4)))
def test_external_original_display_pin_store_width_and_literal_fixture(native_signal_fixture, entry, end):
    """Original LDR/MOV/STRH fragment, controlled PC; not LCD init or boot."""
    machine = native_signal_fixture
    machine.cpu.branch(entry | 1)
    machine.uc.emu_start(entry | 1, end, count=10)
    assert machine.pending is None
    assert machine.cpu.reg(15) == end
    assert machine.board.configuration[0x06008058] == 3
    assert machine.board.transactions[-1]['width'] == 2


@pytest.mark.parametrize('argument,expected', ((0, 0x4A8), (1, 0x454)))
def test_external_original_stored_clock_selector_interworks_to_halfword_bus_timing(
        native_signal_fixture, argument, expected):
    """Controlled routine fixture, not native reset or LCD initialization."""
    machine = native_signal_fixture
    machine.board.configuration[0x06000000] = 0x646  # Controlled native selector4.
    execute_to_fixture_return(machine, 0x03BBAE9C, argument)
    assert machine.board.configuration[0x0600200C] == expected
    assert machine.board.configuration[0x06000000] == 0x646
    transaction = machine.board.transactions[-1]
    assert transaction['operation'] == 'write' and transaction['width'] == 2
    assert transaction['state'] == 'ARM' and transaction['address'] == 0x0600200C
    assert machine.cpu.cpsr & 0x3F == 0x33


@pytest.mark.parametrize('pc,value', ((0x13BFC, 3), (0x13C3A, 0x8003),
    (0x13BFE, 0x8003), (0x13BFC, True), (0x13BFC, None)))
def test_pin_storage_accepts_new_sites_and_rejects_noninteger_values(machine, pc, value):
    machine.pc = pc
    if type(value) is not int:
        with pytest.raises(Trap, match='configuration storage'):machine.board.write(0x06008058, 2, value)
        assert 0x06008058 not in machine.board.configuration
    else:
        machine.board.write(0x06008058, 2, value)
        assert machine.board.configuration[0x06008058] == value


@pytest.mark.parametrize('changed', ('width', 'mode', 'arm', 'image', 'remap',
    'body', 'bus_literal', 'mask_literal', 'last_byte'))
def test_pin_storage_does_not_depend_on_copied_instruction_lifetime(machine, changed):
    machine.pc, width = 0x13BFC, 2
    if changed == 'width':width = 4
    elif changed == 'mode':machine.cpsr = 0x32
    elif changed == 'arm':machine.cpsr = 0x13
    elif changed == 'image':machine.firmware.sha256 = '0'*64
    elif changed == 'remap':machine.remapped = False
    else:
        address = {'body': COPIED_PIN_START, 'bus_literal': 0x13C48,
                   'mask_literal': 0x13C4C, 'last_byte': 0x13C4F}[changed]
        machine.overrides[address] = machine.read(address, 1)[0] ^ 1
    if changed in ('width', 'image'):
        with pytest.raises(Trap, match='configuration storage'):machine.board.write(0x06008058, width, 0x8003)
        assert 0x06008058 not in machine.board.configuration
    else:
        machine.board.write(0x06008058, width, 0x8003)
        assert machine.board.configuration[0x06008058] == 0x8003


@pytest.mark.parametrize('entry,end,expected', ((0x13BF8, 0x13BFE, 0x8003),
    (0x13C38, 0x13C3C, 3)))
def test_external_original_copied_pin_store_width_and_literals(native_signal_fixture, entry, end, expected):
    """Controlled copied instruction fragment; not a boot or pixel-transfer pass."""
    machine = native_signal_fixture
    machine.remapped = True
    machine.write(COPIED_PIN_START,
                  machine.firmware.data[COPIED_PIN_RAW:COPIED_PIN_RAW+COPIED_PIN_SIZE])
    # The second fragment retains r7 from the preceding original literal load.
    machine.cpu.set_reg(7, 0x06008040)
    machine.cpu.branch(entry | 1)
    machine.uc.emu_start(entry | 1, end, count=10)
    assert machine.pending is None
    assert machine.cpu.reg(15) == end
    assert machine.board.configuration[0x06008058] == expected
    transaction = machine.board.transactions[-1]
    assert transaction['operation'] == 'write' and transaction['width'] == 2
    assert transaction['pc'] in (0x13BFC, 0x13C3A)

"""Original halfword set/clear clock requests do not fabricate readiness."""
from types import SimpleNamespace

import pytest

from ot756.board import Board, CLOCK_COMMANDS, CLOCK_CONFIG_READ_SITES, CLOCK_CONFIG_WRITE_SITES, CONFIG_READ_SITES
from ot756.firmware import IMAGE_SHA256
from ot756.profile import OT756Profile
from phoneemu.errors import Trap


class ClockMachine:
    def __init__(self):
        # This synthetic Board now declares the new dormant sound policy; all
        # unrelated omitted options retain their earlier fixture defaults.
        self.profile = SimpleNamespace(virtual_sound=True)
        data = bytearray(0xFD59DE)
        data[0xBB904A:0xBB904C] = bytes.fromhex('0882')
        data[0xBB9066:0xBB9068] = bytes.fromhex('8882')
        data[0xB7563C:0xB7563E] = bytes.fromhex('0880')
        data[0xFD59DC:0xFD59DE] = bytes.fromhex('1880')
        data[0xBBAE9C:0xBBAEBA] = bytes(range(0x1E))  # Synthetic identity fixture.
        extra_code = {0x03B38C30: '9988', 0x03B2BD0E: '8188',
                      0x03B38C44: '9880', 0x03B2BD16: '8180',
                      0x03B38C4C: '1880', 0x03B38C5C: '1a80'}
        for pc, code in extra_code.items():
            data[pc-0x03000000:pc-0x03000000+2] = bytes.fromhex(code)
        for pc in CONFIG_READ_SITES[0x06002024]:
            data[pc-0x03000000:pc-0x03000000+2] = bytes.fromhex(
                '8988' if pc == 0x03BBA912 else '8088')
        self.firmware = SimpleNamespace(sha256=IMAGE_SHA256, data=bytes(data))
        self.live_code = {0x03BB904A: bytes.fromhex('0882'),
                          0x03BB9066: bytes.fromhex('8882'),
                          0x03B7563C: bytes.fromhex('0880'),
                          0x00016480: bytes.fromhex('1880')}
        self.live_code.update({pc: data[pc-0x03000000:pc-0x03000000+2]
                               for pc in CONFIG_READ_SITES[0x06002024]})
        self.live_code.update({pc: bytes.fromhex(code) for pc, code in extra_code.items()})
        self.live_selector_code = bytes(data[0xBBAE9C:0xBBAEBA])
        self.pc, self.cpsr = 0x03BB904A, 0x33
        # The dormant material-query router first reads the current PC.
        # This clock fixture models no copied-service registers or ownership.
        self.cpu = SimpleNamespace(reg=self._cpu_reg)
        self.remapped = True
        self.events = []

    def _cpu_reg(self, index):
        assert index == 15, 'Clock fixture exposes only PC for endpoint dispatch'
        return self.pc

    def trace(self, *args, **kwargs):
        self.events.append((args, kwargs))

    def context(self):
        return dict(pc=self.pc, cpsr=self.cpsr, mode=self.cpsr & 31,
                    state='Thumb' if self.cpsr & 32 else 'ARM', lr=0x03B75637, sp=0x2A34)

    def read(self, address, size):
        if address == 0x03BBAE9C and size == 0x1E:
            return self.live_selector_code
        assert size == 2
        return self.live_code[address]


@pytest.fixture
def clock_board():
    board = Board(ClockMachine())
    board.machine.board = board
    return board


def command(board, address, value, width=2):
    board.machine.pc = CLOCK_COMMANDS[address]
    board.write(address, width, value)


def test_clock_requests_are_idempotent_set_clear_commands(clock_board):
    board = clock_board
    assert board.requested_clock_mask == 0  # Explicit virtual reset policy.
    command(board, 0x06000010, 0x10)
    command(board, 0x06000010, 0x10)
    command(board, 0x06000010, 0x20)
    assert board.requested_clock_mask == 0x30
    command(board, 0x06000014, 0x10)
    command(board, 0x06000014, 0x10)
    assert board.requested_clock_mask == 0x20
    assert board.configuration == {0x06000004: 0}
    assert board.interrupts.depth == 0
    assert board.timers.elapsed_ticks == 0


@pytest.mark.parametrize('address', (0x06000010, 0x06000014, 0x06000018))
def test_clock_commands_do_not_authorize_reads(clock_board, address):
    command(clock_board, 0x06000010, 0x10)
    with pytest.raises(Trap, match='unimplemented MMIO read'):
        clock_board.read(address, 2)


@pytest.mark.parametrize('width', (1, 4))
def test_clock_commands_reject_other_access_widths(clock_board, width):
    with pytest.raises(Trap, match='configuration storage'):
        command(clock_board, 0x06000010, 0x10, width)
    assert clock_board.requested_clock_mask == 0


@pytest.mark.parametrize('field,value', (('pc', 0x03BB9048), ('cpsr', 0x13), ('cpsr', 0x32)))
def test_clock_commands_accept_independent_cpu_context(clock_board, field, value):
    setattr(clock_board.machine, field, value)
    clock_board.write(0x06000010, 2, 0x10)
    assert clock_board.requested_clock_mask == 0x10
    assert clock_board.timers.elapsed_ticks == 0 and clock_board.interrupts.causes == 0


@pytest.mark.parametrize('changed', ('image', 'instruction'))
def test_clock_commands_depend_on_image_but_not_callers_code(clock_board, changed):
    if changed == 'image':
        clock_board.machine.firmware.sha256 = '0' * 64
        with pytest.raises(Trap, match='configuration storage'):
            clock_board.write(0x06000010, 2, 0x10)
        assert clock_board.requested_clock_mask == 0
    else:
        clock_board.machine.live_code[0x03BB904A] = bytes.fromhex('c046')
        clock_board.write(0x06000010, 2, 0x10)
        assert clock_board.requested_clock_mask == 0x10


@pytest.mark.parametrize('value', (-1, 0x10000, True))
def test_clock_state_rejects_invalid_or_missing_bitmap(clock_board, value):
    clock_board.requested_clock_mask = value
    with pytest.raises(ValueError, match='requested clock mask'):
        clock_board.validate_state()
    del clock_board.requested_clock_mask
    with pytest.raises(ValueError, match='requested clock mask'):
        clock_board.validate_state()


def test_clock_state_accepts_pending_requests_without_readback(clock_board):
    command(clock_board, 0x06000010, 0x8000)
    clock_board.validate_state()
    assert clock_board.requested_clock_mask == 0x8000
    with pytest.raises(Trap, match='unimplemented MMIO write'):
        clock_board.write(0x06000018, 2, 1)


def test_original_startup_command_is_write_only_and_does_not_complete_work(clock_board):
    command(clock_board, 0x06000010, 0x10)
    clock_board.machine.pc = 0x03B7563C
    clock_board.write(0x06009800, 2, 0x200)
    assert clock_board.configuration == {0x06000004: 0}
    assert clock_board.serial.initialized and clock_board.serial.phase == 'idle'
    command(clock_board, 0x06000014, 0x10)
    assert clock_board.requested_clock_mask == 0
    assert clock_board.timers.elapsed_ticks == 0
    clock_board.validate_state()
    with pytest.raises(Trap, match='serial FIFO'):
        clock_board.read(0x06009800, 2)
    with pytest.raises(Trap, match='serial FIFO'):
        clock_board.read(0x06009804, 2)


@pytest.mark.parametrize('width,value,pc', ((1, 0x200, 0x03B7563C),
    (2, 0, 0x03B7563C), (2, 0x200, 0x03B7563A)))
def test_startup_command_rejects_unproved_forms(clock_board, width, value, pc):
    clock_board.machine.pc = pc
    with pytest.raises(Trap, match='serial FIFO'):
        clock_board.write(0x06009800, width, value)
    assert clock_board.configuration == {0x06000004: 0}


def test_startup_command_saved_value_is_validated(clock_board):
    clock_board.configuration[0x06009800] = 1
    with pytest.raises(ValueError, match='board configuration'):
        clock_board.validate_state()


@pytest.mark.parametrize('pc', sorted(CONFIG_READ_SITES[0x06002024]))
def test_initialized_routing_configuration_reads_original_reset_value(clock_board, pc):
    clock_board.write(0x06002024, 2, 0x8A6A)
    clock_board.machine.pc = pc
    assert clock_board.read(0x06002024, 2) == 0x8A6A
    assert clock_board.read(0x06002024, 2) == 0x8A6A
    assert clock_board.configuration[0x06002024] == 0x8A6A
    assert clock_board.interrupts.causes == 0


def test_configuration_reset_zero_and_known_bank_readback(clock_board):
    assert clock_board.read(0x06002024, 2) == 0
    assert 0x06002024 not in clock_board.configuration  # Passive virtual reset.
    clock_board.write(0x06002024, 2, 0x8A6A)
    for width in (1, 4):
        with pytest.raises(Trap, match='configuration storage'):
            clock_board.read(0x06002024, width)
    assert clock_board.read(0x06002020, 2) == 0
    with pytest.raises(Trap):clock_board.read(0x06002034, 2)


@pytest.mark.parametrize('changed', ('pc', 'mode', 'image', 'instruction'))
def test_configuration_read_is_caller_independent_with_model_identity(clock_board, changed):
    clock_board.write(0x06002024, 2, 0x8A6A)
    clock_board.machine.pc = 0x03BBA966
    if changed == 'pc':clock_board.machine.pc += 2
    elif changed == 'mode':clock_board.machine.cpsr = 0x32
    elif changed == 'image':clock_board.machine.firmware.sha256 = '0' * 64
    else:clock_board.machine.live_code[0x03BBA966] = bytes.fromhex('c046')
    if changed == 'image':
        with pytest.raises(Trap, match='configuration storage'):clock_board.read(0x06002024, 2)
    else:assert clock_board.read(0x06002024, 2) == 0x8A6A
    assert clock_board.configuration[0x06002024] == 0x8A6A


def test_virtual_initial_clock_field_is_storage_without_status_or_time(clock_board):
    clock_board.machine.pc = 0x03B38C30
    assert clock_board.read(0x06000004, 2) == 0
    clock_board.machine.pc = 0x03B38C44
    clock_board.write(0x06000004, 2, 5)  # Native resource1A00 row4 field20.
    clock_board.machine.pc = 0x03B2BD0E
    assert clock_board.read(0x06000004, 2) == 5
    clock_board.machine.pc = 0x03B2BD16
    clock_board.write(0x06000004, 2, 0x105)  # Native optional resource180A setsbit8.
    clock_board.machine.pc = 0x03B38C30
    assert clock_board.read(0x06000004, 2) == 0x105
    assert clock_board.timers.elapsed_ticks == 0
    assert clock_board.interrupts.causes == 0
    clock_board.validate_state()


@pytest.mark.parametrize('pc', sorted(CLOCK_CONFIG_WRITE_SITES[0x06000000]))
def test_native_clock_selector_writes_read_back_storage_without_readiness(clock_board, pc):
    clock_board.machine.pc = pc
    clock_board.write(0x06000000, 2, 0x646)
    assert clock_board.configuration[0x06000000] == clock_board.read(0x06000000, 2) == 0x646
    assert clock_board.timers.elapsed_ticks == 0 and clock_board.interrupts.causes == 0
    clock_board.validate_state()


@pytest.mark.parametrize('changed', ('width', 'pc', 'mode', 'image', 'instruction'))
def test_clock_configuration_reads_keep_width_and_image_checks(clock_board, changed):
    clock_board.machine.pc = 0x03B38C30
    width = 4 if changed == 'width' else 2
    if changed == 'pc':clock_board.machine.pc += 2
    elif changed == 'mode':clock_board.machine.cpsr = 0x32
    elif changed == 'image':clock_board.machine.firmware.sha256 = '0' * 64
    elif changed == 'instruction':clock_board.machine.live_code[0x03B38C30] = bytes.fromhex('c046')
    if changed in ('width', 'image'):
        with pytest.raises(Trap, match='configuration storage'):clock_board.read(0x06000004, width)
    else:assert clock_board.read(0x06000004, width) == 0
    assert clock_board.configuration[0x06000004] == 0


@pytest.mark.parametrize('address,value,width,pc', ((0x06000004, 5, 4, 0x03B38C44),
    (0x06000004, True, 2, 0x03B38C44), (0x06000000, 0x8000, 2, 0x03B38C4C),
    (0x06000000, 0x646, 2, 0x03B38C44)))
def test_clock_configuration_writes_retain_full_words_and_reject_invalid_bus_values(clock_board, address, value, width, pc):
    clock_board.machine.pc = pc
    if width != 2 or type(value) is not int:
        with pytest.raises(Trap, match='configuration storage'):clock_board.write(address, width, value)
        assert clock_board.configuration == {0x06000004: 0}
    else:
        clock_board.write(address, width, value)
        assert clock_board.read(address, 2) == value
        clock_board.validate_state()


@pytest.mark.parametrize('changed', ('missing_baseline', 'selector_highbit', 'wide_value'))
def test_clock_configuration_saved_fields_are_bounded(clock_board, changed):
    if changed == 'missing_baseline':del clock_board.configuration[0x06000004]
    elif changed == 'selector_highbit':clock_board.configuration[0x06000000] = 0x8000
    else:clock_board.configuration[0x06000004] = 0x10000
    if changed == 'selector_highbit':clock_board.validate_state()
    else:
        with pytest.raises(ValueError, match='board configuration'):clock_board.validate_state()


@pytest.mark.parametrize('latch', (0, 0x10))
def test_startup_latch_word_and_halfword_share_policy_without_acknowledgement(clock_board, latch):
    clock_board.machine.profile = OT756Profile(startup_latch=latch)
    assert clock_board.read(0x0600080C, 4) == latch
    assert clock_board.read(0x0600080C, 2) == latch
    assert clock_board.read(0x0600080C, 4) == latch
    assert clock_board.read(0x0600080C, 2) == latch
    assert clock_board.interrupts.causes == 0
    for width in (1, 8):
        with pytest.raises(Trap, match='unimplemented MMIO read'):
            clock_board.read(0x0600080C, width)
    for width in (2, 4):
        with pytest.raises(Trap, match='unimplemented MMIO write'):
            clock_board.write(0x0600080C, width, latch)


def test_unimplemented_power_command_reports_original_transaction_context(clock_board):
    clock_board.machine.pc = 0x03B4279A
    with pytest.raises(Trap) as stopped:
        clock_board.write(0x06000800, 2, 0x10)
    message = str(stopped.value)
    assert '0x06000800' in message and 'width=2' in message and 'value=0x10' in message
    assert str(0x03B4279A) in message and 'Thumb' in message and "'mode': 19" in message
    assert 0x06000800 not in clock_board.configuration


def test_original_clock_selector_consumer_reads_stored_configuration(clock_board):
    board = clock_board
    board.machine.pc = 0x03BBAEA4
    assert board.read(0x06000000, 2) == 0
    assert 0x06000000 not in board.configuration
    board.machine.pc = 0x03B38C4C
    board.write(0x06000000, 2, 0x646)
    board.machine.pc = 0x03BBAEA4
    assert board.read(0x06000000, 2) == board.read(0x06000000, 2) == 0x646
    assert board.timers.elapsed_ticks == 0 and board.interrupts.causes == 0


@pytest.mark.parametrize('changed', ('width', 'mode', 'image', 'code'))
def test_clock_selector_read_does_not_validate_callers_routine(clock_board, changed):
    board = clock_board
    board.configuration[0x06000000] = 0x646
    board.machine.pc, width = 0x03BBAEA4, 2
    if changed == 'width':width = 4
    elif changed == 'mode':board.machine.cpsr = 0x32
    elif changed == 'image':board.machine.firmware.sha256 = '0'*64
    else:board.machine.live_selector_code = b'\0'*0x1E
    if changed in ('width', 'image'):
        with pytest.raises(Trap, match='configuration storage'):board.read(0x06000000, width)
    else:assert board.read(0x06000000, width) == 0x646
    assert board.configuration[0x06000000] == 0x646

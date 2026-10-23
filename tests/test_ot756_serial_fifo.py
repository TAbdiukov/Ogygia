"""Virtual transport tokens cannot become an invented peripheral reply."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from ot756.firmware import IMAGE_SHA256
from ot756.profile import OT756Profile
from ot756.rom_library import RomLibrary
from ot756.serial_fifo import BASE, CAPACITY, DESCRIPTOR, ROUTINE_RAW, ROUTINE_SIZE, ROUTINE_START, SerialFIFO
from phoneemu.errors import Trap

SP, SOURCE = 0x29EC, 0x0315F572


class SerialMachine:
    """Synthetic board fixture, not evidence of firmware execution."""
    def __init__(self):
        data = bytearray(ROUTINE_RAW + ROUTINE_SIZE)
        routine = bytes(range(256)) + bytes(range(ROUTINE_SIZE-256))
        data[ROUTINE_RAW:ROUTINE_RAW+ROUTINE_SIZE] = routine
        data[0xB7563C:0xB7563E] = bytes.fromhex('0880')
        self.firmware = SimpleNamespace(sha256=IMAGE_SHA256, data=bytes(data))
        self.low = bytearray(0x60000)
        self.main = bytearray(0x3CEBB8)
        self.low[ROUTINE_START:ROUTINE_START+ROUTINE_SIZE] = routine
        self.board = SimpleNamespace(machine=self, requested_clock_mask=0x10)
        # This synthetic fixture exercises the historical discard-only FIFO.
        self.profile = OT756Profile(virtual_full_battery=False)
        self.device_transaction = None
        self.instruction_entries = 0
        self.flash = None
        self.rom_library = RomLibrary(self)
        self.memory = SimpleNamespace(descriptors=(
            SimpleNamespace(base=0, size=len(self.low), permissions='rwx'),
            SimpleNamespace(base=0x03000000, size=len(self.main), permissions='rwx')))
        self.registers = {4: DESCRIPTOR, 6: DESCRIPTOR, 7: 0x060028C0}
        self.cpu = SimpleNamespace(reg=lambda number: self.registers.get(number, 0))
        self.pc, self.cpsr, self.sp, self.remapped = 0x03B7563C, 0x33, SP, True
        self.events = []
        self.put(DESCRIPTOR, (SP.to_bytes(4, 'little') + (0x03BBA965).to_bytes(4, 'little')
                              + (0x03BBA983).to_bytes(4, 'little') + bytes.fromhex('01000700')))
        self.word(DESCRIPTOR+0x20, DESCRIPTOR)

    def context(self):
        return dict(pc=self.pc, cpsr=self.cpsr, mode=self.cpsr & 31,
                    state='Thumb' if self.cpsr & 32 else 'ARM', lr=0x16469, sp=self.sp)

    def trace(self, *args, **kwargs):
        self.events.append((args, kwargs))

    def read(self, address, size):
        if address == 0x03B7563C:
            return self.firmware.data[0xB7563C:0xB7563C+size]
        if address < len(self.low):
            return bytes(self.low[address:address+size])
        offset = address - 0x03000000
        assert 0 <= offset and offset + size <= len(self.main)
        return bytes(self.main[offset:offset+size])

    def put(self, address, data):
        if address < len(self.low):
            self.low[address:address+len(data)] = data
        else:
            offset = address - 0x03000000
            self.main[offset:offset+len(data)] = data

    def word(self, address, value):
        self.put(address, value.to_bytes(4, 'little'))


@pytest.fixture
def serial():
    machine = SerialMachine()
    serial = SerialFIFO(machine)
    machine.board.serial = serial
    return serial


def write(serial, pc, address, value, width=2):
    serial.machine.pc = pc
    serial.write(address, width, value)


def read(serial, pc, address=BASE+4, width=2):
    serial.machine.pc = pc
    return serial.read(address, width)


def begin(serial, data=b'\x82\x10\x00'):
    write(serial, 0x03B7563C, BASE, 0x200)
    serial.machine.put(SOURCE, data)
    serial.machine.word(SP, SOURCE)
    serial.machine.word(SP+8, len(data))
    write(serial, 0x16480, BASE, 0)


def enqueue(serial, value, index):
    serial.machine.word(SP+0x14, SOURCE+index+1)
    write(serial, 0x1649E, BASE+8, value)


def pending(serial, data=b'\x82\x10\x00'):
    begin(serial, data)
    for index, value in enumerate(data):
        enqueue(serial, value, index)
    write(serial, 0x164B4, BASE, 1)


def test_transfer_waits_for_board_time_and_creates_only_discard_tokens(serial):
    pending(serial)
    serial.validate_state()
    assert serial.phase == 'busy' and serial.pending['remaining_ticks'] == 1
    assert read(serial, 0x164D4) == 0
    assert read(serial, 0x164DA) == 0
    serial.advance(0)
    assert read(serial, 0x164D4) == 0
    assert serial.transfer_count == 0 and serial.elapsed_ticks == 0
    serial.advance(1)
    assert read(serial, 0x164DA) == 3
    assert serial.history[-1]['data'] == [0x82, 0x10, 0]
    assert serial.history[-1]['completed_ticks'] == 1
    assert serial.transfer_count == 1 and serial.total_bytes == 3
    serial.validate_state()
    # A following native command drains the previous transport's RX tokens.
    write(serial, 0x16480, BASE, 0)
    for remaining in (2, 1, 0, 0):
        assert read(serial, 0x16486, BASE+0x14, 1) == 0
        assert read(serial, 0x16488) == remaining
    serial.validate_state()


def test_virtual_capacity_full_flag_has_queue_cause(serial):
    data = bytes(range(CAPACITY+1))
    begin(serial, data)
    for index, value in enumerate(data[:CAPACITY]):
        enqueue(serial, value, index)
    assert read(serial, 0x164A6) == 0x8000
    with pytest.raises(Trap, match='full TX queue'):
        enqueue(serial, data[-1], CAPACITY)
    write(serial, 0x164B4, BASE, 1)
    assert read(serial, 0x164D4) == 0x8000
    serial.advance(1)
    assert read(serial, 0x164DA) == CAPACITY
    assert serial.tx_queue == []


def test_original_reset_cancels_pending_without_publishing_success(serial):
    pending(serial)
    serial.machine.word(DESCRIPTOR, 0)  # Original 164FC before the16504 command.
    write(serial, 0x16504, BASE, 0x200)
    serial.advance(10)
    assert serial.phase == 'idle' and serial.pending is None
    assert serial.tx_queue == serial.rx_tokens == []
    assert serial.cancelled_transfers == 1
    assert serial.transfer_count == serial.total_bytes == 0 and not serial.history
    serial.validate_state()


def test_native_completed_cleanup_accepts_only_original_cleared_descriptor(serial):
    pending(serial)
    serial.advance(1)
    with pytest.raises(Trap, match='descriptor'):
        write(serial, 0x16504, BASE, 0x200)
    serial.machine.word(DESCRIPTOR, 0)
    serial.validate_state()  # A stopped state between164FC and16504 is valid.
    write(serial, 0x16504, BASE, 0x200)
    assert serial.phase == 'idle' and serial.rx_tokens == [] and serial.owner is None
    assert serial.transfer_count == 1 and serial.total_bytes == 3
    serial.validate_state()


def test_native_stack_advance_owns_the_second_transmit_chunk(serial):
    data = bytes(range(10))
    begin(serial, data)
    for index, value in enumerate(data[:CAPACITY]):
        enqueue(serial, value, index)
    write(serial, 0x164B4, BASE, 1)
    # Original164B8/164BA save remaining count and advanced local source.
    serial.machine.word(SP+8, len(data)-CAPACITY)
    serial.machine.word(SP, SOURCE+CAPACITY)
    serial.advance(1)
    write(serial, 0x16480, BASE, 0)
    for unused in range(CAPACITY):
        read(serial, 0x16486, BASE+0x14, 1)
    for index, value in enumerate(data[CAPACITY:]):
        serial.machine.word(SP+0x14, SOURCE+CAPACITY+index+1)
        write(serial, 0x1649E, BASE+8, value)
    write(serial, 0x164B4, BASE, 1)
    serial.advance(1)
    assert serial.transfer_count == 2 and serial.total_bytes == 10
    assert serial.history[-1]['source'] == SOURCE+CAPACITY
    assert serial.history[-1]['data'] == list(data[CAPACITY:])
    serial.validate_state()


@pytest.mark.parametrize('pc,address,width,operation', (
    (0x16486, BASE+0x14, 2, 'read'), (0x16488, BASE+4, 1, 'read'),
    (0x1649E, BASE+8, 1, 'write'), (0x164B4, BASE, 4, 'write'),
    (0x03B75548, BASE+0x14, 1, 'read'), (0x16488, BASE+0x10, 2, 'read')))
def test_unsupported_receive_and_widths_do_not_consume_tokens(serial, pc, address, width, operation):
    pending(serial)
    serial.advance(1)
    before = serial.summary()
    serial.machine.pc = pc
    with pytest.raises(Trap, match='serial FIFO'):
        if operation == 'read':
            serial.read(address, width)
        else:
            serial.write(address, width, 0)
    assert serial.summary() == before


@pytest.mark.parametrize('changed', ('mode', 'image', 'copy', 'lifetime', 'clock',
    'descriptor', 'active', 'stack', 'channel'))
def test_original_context_and_native_transaction_guards(serial, changed):
    begin(serial)
    if changed == 'mode':
        serial.machine.cpsr = 0x32
    elif changed == 'image':
        serial.machine.firmware = SimpleNamespace(sha256=IMAGE_SHA256, data=serial.firmware.data)
    elif changed == 'copy':
        serial.machine.low[ROUTINE_START] ^= 1
    elif changed == 'lifetime':
        serial.machine.remapped = False
    elif changed == 'clock':
        serial.machine.board.requested_clock_mask = 0
    elif changed == 'descriptor':
        serial.machine.put(DESCRIPTOR+12, b'\x02\x00')
    elif changed == 'active':
        serial.machine.word(DESCRIPTOR+0x20, 0)
    elif changed == 'stack':
        serial.machine.sp += 4
    else:
        serial.machine.registers[4] = DESCRIPTOR+16
    with pytest.raises(Trap, match='serial FIFO'):
        read(serial, 0x16488)
    assert serial.phase == 'queue' and serial.tx_queue == []


@pytest.mark.parametrize('changed', ('pointer', 'byte', 'source_extent'))
def test_payload_ownership_checks_fail_before_enqueue(serial, changed):
    begin(serial)
    if changed == 'source_extent':
        serial.machine.word(SP, 0x06009814)
        with pytest.raises(Trap, match='buffer outside'):
            write(serial, 0x16480, BASE, 0)
    else:
        serial.machine.word(SP+0x14, SOURCE+(2 if changed == 'pointer' else 1))
        with pytest.raises(Trap, match='payload ownership'):
            write(serial, 0x1649E, BASE+8, 0x81 if changed == 'byte' else 0x82)
    assert serial.tx_queue == []


def test_pending_transfer_does_not_advance_with_clock_disabled(serial):
    pending(serial)
    serial.machine.board.requested_clock_mask = 0
    with pytest.raises(Trap, match='lost its native clock request'):
        serial.advance(1)
    assert serial.elapsed_ticks == serial.epochs == 0
    assert serial.pending['remaining_ticks'] == 1
    with pytest.raises(ValueError, match='pending serial FIFO'):
        serial.validate_state()


@pytest.mark.parametrize('changed', ('count', 'overdue_ticks', 'overdue_epoch',
    'reply_byte', 'pending_data', 'history'))
def test_saved_state_rejects_impossible_or_reply_bearing_state(serial, changed):
    pending(serial)
    if changed == 'count':
        serial.owner['count'] = serial.pending['owner']['count'] = 1
    elif changed == 'overdue_ticks':
        serial.elapsed_ticks = 1
    elif changed == 'overdue_epoch':
        serial.elapsed_ticks = serial.epochs = 1
    elif changed == 'reply_byte':
        serial.rx_tokens = [0xFF]
    elif changed == 'pending_data':
        serial.pending['data'][2] = False
    else:
        serial.history.append({})
    with pytest.raises(ValueError, match='serial FIFO'):
        serial.validate_state()


def test_history_is_bounded_and_completed_batches_are_not_repeated(serial):
    for unused in range(35):
        pending(serial)
        serial.advance(1)
    assert serial.transfer_count == 35 and serial.total_bytes == 105
    assert len(serial.history) == 32
    serial.advance(20)
    assert serial.transfer_count == 35
    serial.validate_state()


@pytest.mark.parametrize('changed', ('total', 'tokens', 'descriptor', 'copy'))
def test_completed_state_keeps_history_tokens_and_original_ownership_consistent(serial, changed):
    pending(serial)
    serial.advance(1)
    if changed == 'total':
        serial.total_bytes = 1
    elif changed == 'tokens':
        serial.rx_tokens.pop()
    elif changed == 'descriptor':
        serial.machine.word(DESCRIPTOR, SP+4)
    else:
        serial.machine.low[ROUTINE_START] ^= 1
    with pytest.raises(ValueError, match='serial FIFO'):
        serial.validate_state()


@pytest.mark.parametrize('ticks', (-1, True, 1.5))
def test_invalid_time_input_is_rejected(serial, ticks):
    before = deepcopy(serial.summary())
    with pytest.raises(ValueError, match='ticks'):
        serial.advance(ticks)
    assert serial.summary() == before

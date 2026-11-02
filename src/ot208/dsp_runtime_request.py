"""Capture bounded MCU runtime requests; never execute or answer the DSP.

Command3 is observed after native receive-associated parameter setup. Its
algorithm, acknowledgement protocol and result layout remain UNKNOWN.
"""
import hashlib
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .bsi import BASE as BSI_BASE, CONTROL_OFFSETS, PASSIVE_TIMED_SLOT_CONTROLS
from .dsp_calibration import INVALIDATED_START, INVALIDATED_END


REQUEST_PC = 0x080EE04E
COMMAND_BASE = 0x5000008A
COMMAND_SLOTS = tuple(COMMAND_BASE + 4 * index for index in range(4))
ROW, ROW_SIZE = 0x0826E924, 10
CALLER, CALLER_SIZE = 0x080EDE10, 0x274
RETIRED_BOOT_RANGES = ((0x50000000, 0x50000004), (0x58000002, 0x58000004))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 DSP runtime request: ' + detail)


class DSPRuntimeRequestCapture:
    def __init__(self, firmware_data, *, memory_read, registers, peer_snapshot,
                 bsi_snapshot, bpi_snapshot, tdma_enable_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('DSP runtime request capture enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('DSP runtime request capture requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('DSP runtime request capture unlocked image identity mismatch')
        if any(not callable(callback) for callback in (
                memory_read, registers, peer_snapshot, bsi_snapshot, bpi_snapshot, tdma_enable_snapshot)):
            raise ValueError('DSP runtime request capture requires ordinary memory/register and request metadata callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._peer, self._bsi, self._bpi = peer_snapshot, bsi_snapshot, bpi_snapshot
        self._tdma_enables = tdma_enable_snapshot
        self._requests, self._sp = [], None
        self.blocked_reads = 0

    @property
    def sequence_pending(self):
        return False  # MCU output capture introduces no opaque CPU register.

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in (
                (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'provenance is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _code(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native receive caller or row changed')

    def _context(self, address, sp):
        index = len(self._requests)
        _guard(index < 4, 'the bounded four-slot batch is already captured; no completion/reuse is established')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x80 <= 0x4000A000,
               'native request frame is outside bounded SRAM')
        _guard(self._sp is None or sp == self._sp, 'another caller frame cannot reuse the pending batch')
        expected = {0: 3, 1: 0x50000080 + 4 * index, 2: 0x50000080,
                    4: index, 5: index, 6: index, 7: 0xBB544, 12: 0x080EDE11,
                    13: sp, 14: 0x080EE047, 15: REQUEST_PC}
        _guard(address == COMMAND_SLOTS[index] and all(
            type(self._regs(register)) is int and self._regs(register) == value
            for register, value in expected.items()), 'native request registers, slot or prefix order changed')
        self._code(CALLER, CALLER_SIZE)
        self._code(ROW, ROW_SIZE)
        _guard(self._ordinary(ROW, ROW_SIZE) == bytes((0, 1, 2, 3, 0, 2, 4, 6, 9, 99)),
               'only the observed bounded four-window row is supported')
        _guard(self._ordinary(0xBB58A, 1) == b'\0' and self._ordinary(0xBB5B8, 1) == b'\0'
               and self._ordinary(0xBB5F0, 1) == b'\0', 'native row selector or special mode changed')
        frame = self._ordinary(sp, 0x80)
        for offset, value in ((0x28, ROW + 5 + index), (0x2C, ROW + 1 + index),
                              (0x38, 0xBB5C4), (0x64, 0xBB5D4), (0x68, 0xBB5E4),
                              (0x7C, 0x40003575)):
            _guard(struct.unpack_from('<I', frame, offset)[0] == value,
                   'native row pointers or saved caller frame changed')
        producer, consumer = struct.unpack('<2I', self._ordinary(0xBB620, 8))
        _guard(producer == 4 and consumer == index + 1,
               'actual bounded MCU queue producer/consumed prefix changed')
        record = self._ordinary(0xBB628 + 12 * index, 12)
        _guard(frame[0x18:0x24] == record, 'native dequeued record differs from the current frame')
        _guard(self._ordinary(0x45A28, 1) == bytes((index,))
               and self._ordinary(0x45A2A, 1) == bytes((index,)),
               'native published parameter indices differ from this request')
        return index, frame, record, producer, consumer

    def _parameters(self, index):
        peer = self._peer()
        _guard(isinstance(peer, dict) and peer.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
               and peer.get('phase') == 'complete' and peer.get('completed_control_exchange') is True
               and type(peer.get('post_ready_table_applied')) is int and peer['post_ready_table_applied'] == 129
               and peer.get('post_ready_table_complete') is True,
               'the actual completed boot exchange and post-ready MCU configuration are required')
        enables = self._tdma_enables()
        _guard(isinstance(enables, dict) and all(type(enables.get(port)) is int and enables[port] == 0
            for port in (0x80200158, 0x8020015C)), 'actual TDMA BSI enable banks must remain known zero')
        bsi, bpi = self._bsi(), self._bpi()
        _guard(isinstance(bsi, dict) and bsi.get('control') == 0xA7 and bsi.get('pair_count') == 44,
               'native BSI write-bank configuration changed')
        capture = bsi.get('passive_timed_slot_configuration')
        _guard(isinstance(capture, dict) and capture.get('enabled') is True
               and capture.get('selected_bank') == 'write'
               and type(capture.get('control_write_count')) is int
               and capture['control_write_count'] == 5 * (index + 1),
               'each request requires its complete five-control native BSI prefix')
        controls, words = bsi.get('write_controls'), bsi.get('data_registers')
        _guard(isinstance(controls, dict) and isinstance(words, dict)
               and set(controls) == {BSI_BASE + offset for offset in CONTROL_OFFSETS}
               and all(type(word) is int and (word == 20 or (
                   port - BSI_BASE in PASSIVE_TIMED_SLOT_CONTROLS
                   and word == PASSIVE_TIMED_SLOT_CONTROLS[port - BSI_BASE]))
                   for port, word in controls.items()), 'complete known BSI write-bank capture is unavailable')
        slots = (3 * index, 3 * index + 1, 3 * index + 2, 12 + 2 * index, 13 + 2 * index)
        bsi_words = {}
        for slot in slots:
            offset = 4 + 8 * slot
            _guard(type(controls.get(BSI_BASE + offset)) is int
                   and controls[BSI_BASE + offset] == PASSIVE_TIMED_SLOT_CONTROLS[offset]
                   and type(words.get(BSI_BASE + offset + 4)) is int
                   and 0 <= words[BSI_BASE + offset + 4] <= 0xFFFFFFFF,
                   'one of the five current native BSI control/data pairs is incomplete')
            bsi_words[BSI_BASE + offset + 4] = words[BSI_BASE + offset + 4]
        _guard(isinstance(bpi, dict) and type(bpi.get('petev')) is int
               and bpi['petev'] == 0 and isinstance(bpi.get('write_slots'), dict),
               'native BPI write-bank capture is unavailable')
        bpi_words = {}
        for slot in (*range(4 * index, 4 * index + 4), 35 + index):
            value = bpi['write_slots'].get(slot)
            _guard(type(value) is int and 0 <= value <= 0x3FF,
                   'one of the five current native BPI parameter stores is incomplete')
            bpi_words[0x80230004 + 4 * slot] = value
        return bsi_words, bpi_words

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or pc != REQUEST_PC:
            return False
        _guard(type(address) is int and type(width) is int and width == 2
               and type(value) is int and value == 3,
               'only the exact native halfword command3 is supported')
        index, frame, record, producer, consumer = self._context(address, sp)
        bsi_words, bpi_words = self._parameters(index)
        self._requests.append(dict(sequence=index + 1, slot=index, address=address, width=2,
            command=3, pc=REQUEST_PC, frame_sp=sp, queue_producer=producer, queue_consumer=consumer,
            queue_record_address=0xBB628 + 12 * index, queue_record_sha256=hashlib.sha256(record).hexdigest(),
            native_frame_sha256=hashlib.sha256(frame).hexdigest(),
            bsi_data_words=bsi_words, bpi_data_words=bpi_words, state='pending; DSP execution unsupported'))
        self._sp = sp
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if not self._requests or type(address) is not int:
            return None
        ranges = ((INVALIDATED_START, INVALIDATED_END), *RETIRED_BOOT_RANGES)
        if type(width) is not int or width <= 0:
            _guard(not any(start <= address < end for start, end in ranges),
                   'invalid access to retired DSP command/status data')
            return None
        if any(address < end and start < address + width for start, end in ranges):
            self.blocked_reads += 1
            raise Trap('OT208 DSP runtime request is pending without an implemented DSP response: '
                       f'address={address:#010x}, width={width}; prior boot/calibration words are not fresh results')
        return None

    def snapshot(self):
        requests = [dict(request, bsi_data_words=dict(request['bsi_data_words']),
                         bpi_data_words=dict(request['bpi_data_words'])) for request in self._requests]
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED MCU-authored receive-setup-associated request capture',
            request_count=len(requests), pending_request_count=len(requests), requests=requests,
            sequence_pending=False, command_slots=list(COMMAND_SLOTS), frame_sp=self._sp,
            pending=bool(requests), blocked_reads=self.blocked_reads,
            invalidated_command_buffer_range=[INVALIDATED_START, INVALIDATED_END] if requests else None,
            invalidation_scope='preserves prior command7 staging retirement; not a recovered command3 result layout',
            retired_boot_control_ranges=[list(extent) for extent in RETIRED_BOOT_RANGES] if requests else [],
            historical_boot_acknowledgements='retired after runtime request; never replayed by this owner',
            dsp_execution_acknowledgements_readiness_results_irqs='unsupported',
            command3_algorithm_and_result_layout='UNKNOWN',
            timeout_or_completion='not implemented or inferred',
            source_scope='one native caller frame, prefix of observed four-slot MCU queue/batch; no slot reuse')

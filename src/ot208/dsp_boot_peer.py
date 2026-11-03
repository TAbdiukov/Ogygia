"""Explicit virtual boot-control peer; no DSP ISA or algorithm execution.

Responses are limited to the validated unlocked release/patch-load exchange.
All patch bytes come from the external image or the MCU's own computed trailer.
Unknown mailboxes, algorithm results and unrequested completion remain strict.
"""
import hashlib
import struct

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


SHARE1 = 0x80300000
STATUS = 0x50000000
CORE0_COMMAND, CORE1_COMMAND = 0x50000002, 0x58000002
PATCH_COMMAND, BUFFER = 0x5000008A, 0x5000008C
READY, CONSUME_CHUNK, FINISH_PATCHES, RUN = 0x5555, 0x1111, 0x2222, 0x6666
TABLES = (0x0823342C, 0x0823348C, 0x082334EC, 0x0823354C)
PATCH_STORE_PCS = (0x0819797C, 0x08197984, 0x0819798C, 0x08197994)
TRAILER_PC = 0x080EA8E4
POST_TABLE, POST_STORE_PC = 0x0826DEB8, 0x0819757E
_CONTROL_PORTS = frozenset((SHARE1, STATUS, CORE0_COMMAND, CORE1_COMMAND, PATCH_COMMAND))


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual DSP boot peer: ' + detail)


class VirtualDSPBootPeer:
    def __init__(self, firmware_data, *, memory_read, patch_backing):
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Virtual DSP boot peer requires the external unlocked image buffer')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or _digest(self._image) != UNLOCKED_SHA256:
            raise ValueError('Virtual DSP boot peer unlocked image identity mismatch')
        if not callable(memory_read) or not isinstance(patch_backing, dict):
            raise ValueError('Virtual DSP boot peer requires ordinary-memory and patch-configuration access')
        self._read = memory_read
        self._patch_backing = patch_backing
        flags, pages, addresses = [struct.unpack_from('<48H', self._image, address - 0x08000000)
                                    for address in TABLES[:3]]
        instructions = struct.unpack_from('<48I', self._image, TABLES[3] - 0x08000000)
        starts = struct.unpack_from('<4H', self._image, 0x236DC0)
        ends = struct.unpack_from('<4H', self._image, 0x236DC8)
        if (starts != (4, 18, 32, 46) or ends != (18, 32, 46, 48)
                or any(flag not in (0, 1) for flag in flags)):
            raise ValueError('Virtual DSP boot peer patch-table layout mismatch')
        self._expected_patch = {}
        for index in range(16):
            for lane, value in enumerate((pages[index], addresses[index], instructions[index] & 0xFFFF,
                                           instructions[index] >> 16)):
                self._expected_patch[0x80310000 + 16 * index + 4 * lane] = value
        self._expected_patch[0x80310100] = ((flags[0] << 8) | (flags[1] << 9)
                                          | flags[2] | (flags[3] << 1))
        records = tuple(((0xA500 if flags[index] else 0x5A00) | (instructions[index] >> 16),
                         instructions[index] & 0xFFFF, addresses[index], pages[index]) for index in range(48))
        self._chunks = tuple(tuple(records[start:end]) for start, end in zip(starts, ends))
        self._chunk_bytes = tuple(b''.join(struct.pack('<4H', *record) for record in chunk)
                                   for chunk in self._chunks)
        self._buffer_end = BUFFER + max(max(map(len, self._chunk_bytes)), len(self._chunk_bytes[-1]) + 16)
        post_records = []
        for offset in range(0, 0x800, 8):
            address, value, reserved = struct.unpack_from('<IHH', self._image, POST_TABLE - 0x08000000 + offset)
            if address == 0:
                break
            if (reserved or address & 1 or not any(start <= address < end for start, end in (
                    (0x50000000, 0x50000800), (0x58000000, 0x58000800),
                    (0x80300000, 0x80300100), (0x80320000, 0x80320100)))):
                raise ValueError('Virtual DSP boot peer post-ready table layout mismatch')
            post_records.append((address, value))
        else:
            raise ValueError('Virtual DSP boot peer post-ready table has no bounded sentinel')
        if not post_records:
            raise ValueError('Virtual DSP boot peer post-ready table is empty')
        self._post_records = tuple(post_records)
        self._post_addresses = frozenset(address for address, _ in post_records)
        table_offset = POST_TABLE - 0x08000000
        self._post_table_bytes = self._image[table_offset:table_offset + 8 * (len(post_records) + 1)]
        self._post_written = {}
        self.post_table_index = 0
        self.phase = 'inactive'
        self.chunk_index = 0
        self._staged_words = []
        self._authored = {}
        self._records = []
        self._trailer = None
        self._trailer_sp = None
        self._trailer_words = 0
        self._loader_run = False
        self._initial_read = False
        self._last_ack_pc = None
        self._final_core0 = False
        self.initial_ready_reads = 0
        self.chunk_ack_reads = 0
        self.final_ready_reads = 0

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and 0 < size <= 0x1000
               and any(start <= address < address + size <= end for start, end in (
                   (0, 0x100000), (0x40000000, 0x4000A000), (0x08000000, 0x08400000))),
               'source extent is not bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _code(self, address, size):
        expected = self._image[address - 0x08000000:address - 0x08000000 + size]
        _guard(self._ordinary(address, size) == expected, 'native control code changed')

    def _configuration(self):
        _guard(self._ordinary(0xF82C, 16) == struct.pack('<4I', *TABLES),
               'native patch-table pointers changed')
        _guard(all(type(self._patch_backing.get(address)) is int
                   and self._patch_backing[address] == value for address, value in self._expected_patch.items()),
               'native PATCH1 configuration is incomplete or changed')

    def _known(self, address):
        return type(address) is int and (address in _CONTROL_PORTS or BUFFER <= address < self._buffer_end
                                        or (self.phase == 'complete' and address in self._post_addresses))

    @staticmethod
    def _access(address, width, value=None):
        _guard(type(width) is int and width == 2 and not address & 1, 'access is not an aligned halfword')
        if value is not None:
            _guard(type(value) is int and 0 <= value <= 0xFFFF, 'invalid halfword value')

    def _buffer_write(self, address, value, pc, sp):
        _guard(self.phase == 'patches' and self.chunk_index < 4, 'patch data outside the declared boot exchange')
        expected = self._chunk_bytes[self.chunk_index]
        position = 2 * len(self._staged_words)
        if position < len(expected):
            _guard(address == BUFFER + position and pc == PATCH_STORE_PCS[len(self._staged_words) % 4]
                   and value == int.from_bytes(expected[position:position + 2], 'little'),
                   'ordered external-image patch record mismatch')
            self._staged_words.append(value)
            self._last_ack_pc = None
        else:
            _guard(self.chunk_index == 3 and position == len(expected)
                   and self._trailer_words < 8 and pc == TRAILER_PC,
                   'unexpected patch-buffer trailer')
            _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp
                   and sp + 0x48 <= 0x4000A000, 'native trailer stack is outside verified SRAM')
            if self._trailer is None:
                self._code(0x080EA7C4, 0x13C)
                _guard(int.from_bytes(self._ordinary(sp + 0x44, 4), 'little') == 0x081979D9,
                       'native trailer caller mismatch')
                self._trailer = self._ordinary(sp + 0x24, 16)
                self._trailer_sp = sp
            _guard(sp == self._trailer_sp and self._ordinary(sp + 0x24, 16) == self._trailer,
                   'native computed trailer changed')
            index = self._trailer_words
            _guard(address == BUFFER + len(expected) + 2 * index
                   and value == int.from_bytes(self._trailer[2 * index:2 * index + 2], 'little'),
                   'ordered MCU-authored trailer mismatch')
            self._trailer_words += 1
        self._authored[address] = value

    def write_override(self, address, width, value, *, pc, sp=None):
        if pc == POST_STORE_PC or (self.phase == 'complete' and address in self._post_addresses):
            self._access(address, width, value)
            _guard(self.phase == 'complete' and pc == POST_STORE_PC,
                   'post-ready configuration lacks the completed native boot exchange')
            index = self.post_table_index
            _guard(index < len(self._post_records) and (address, value) == self._post_records[index],
                   'ordered external-image post-ready configuration mismatch')
            self._code(0x08197578, 0x10)
            if index == 0:
                _guard(self._ordinary(POST_TABLE, len(self._post_table_bytes)) == self._post_table_bytes,
                       'native post-ready configuration table changed')
            _guard(self._ordinary(POST_TABLE + 8 * index, 8) == self._post_table_bytes[8 * index:8 * index + 8],
                   'native post-ready configuration record changed')
            self._post_written[address] = value
            self._authored[address] = value
            self.post_table_index += 1
            return True
        if not self._known(address):
            return False
        # Earlier reset toggles/zero stores belong to the existing board
        # contract and cannot authorize a peer response.
        if self.phase == 'inactive' and ((address == SHARE1 and pc not in (0x080EA91E, 0x080EA942))
                                         or (address == STATUS and pc != 0x080EA93E)):
            return False
        self._access(address, width, value)
        if BUFFER <= address < self._buffer_end:
            self._buffer_write(address, value, pc, sp)
            return True
        if address == SHARE1 and value == 0xC and pc == 0x080EA91E:
            _guard(self.phase == 'inactive', 'unexpected DSP reset/start epoch')
            self._code(0x080EA908, 0x3E)
            self._code(0x081978DC, 0x128)
            self._configuration()
            self.phase = 'held_reset'
        elif address == STATUS and value == 0 and pc == 0x080EA93E:
            _guard(self.phase == 'held_reset', 'mailbox clear did not follow native reset')
            self.phase = 'cleared_before_release'
        elif address == SHARE1 and value == 0xD and pc == 0x080EA942:
            _guard(self.phase == 'cleared_before_release', 'DSP release lacks the native clear/start order')
            self._configuration()
            self.phase = 'initial_ready'
        elif address == STATUS and value == 0 and pc == 0x08197560:
            _guard(self.phase == 'initial_ready' and self._initial_read, 'native boot response was not consumed')
            self.phase = 'patches'
        elif address == CORE0_COMMAND and value == RUN and pc == 0x081979AE:
            _guard(self.phase == 'patches' and self.chunk_index == 0
                   and not self._loader_run
                   and len(self._staged_words) * 2 == len(self._chunk_bytes[0]),
                   'patch-loader command precedes its complete first chunk')
            self._loader_run = True
        elif address == PATCH_COMMAND:
            expected_pc = 0x081979B6 if self.chunk_index == 0 else 0x081979CA if self.chunk_index < 3 else 0x081979DE
            expected_value = CONSUME_CHUNK if self.chunk_index < 3 else FINISH_PATCHES
            _guard(self.phase == 'patches' and pc == expected_pc and value == expected_value
                   and self._loader_run and len(self._staged_words) * 2 == len(self._chunk_bytes[self.chunk_index]),
                   'patch command does not match a complete declared chunk')
            if self.chunk_index == 3:
                _guard(self._trailer is not None and self._trailer_words == 8,
                       'final patch command lacks the validated MCU trailer')
            self._configuration()
            self._records.extend(tuple(self._staged_words[index:index + 4])
                                 for index in range(0, len(self._staged_words), 4))
            self.phase = 'chunk_ack' if self.chunk_index < 3 else 'final_commands'
        elif address == CORE0_COMMAND and value == RUN and pc == 0x0819756A:
            _guard(self.phase == 'final_commands' and not self._final_core0,
                   'final DSP start precedes complete patch consumption')
            self._final_core0 = True
        elif address == CORE1_COMMAND and value == RUN and pc == 0x08197570:
            _guard(self.phase == 'final_commands' and self._final_core0,
                   'second DSP start precedes first DSP start')
            self.phase = 'final_ready'
        else:
            _guard(False, 'unknown or reordered DSP boot command')
        self._authored[address] = value
        return True

    def read_override(self, address, width, *, pc):
        if not self._known(address):
            return None
        self._access(address, width)
        if self.phase == 'complete' and address in self._post_addresses:
            _guard(address in self._authored, 'unwritten post-ready configuration has no MCU-authored value')
            return self._authored[address]
        if BUFFER <= address < self._buffer_end:
            _guard(address in self._authored, 'unwritten DSP buffer data has no known source')
            return self._authored[address]
        if address == STATUS and pc == 0x08197558:
            _guard(self.phase == 'initial_ready', 'initial DSP response lacks a validated release')
            self.initial_ready_reads += 1
            self._initial_read = True
            return READY
        if address == PATCH_COMMAND:
            ack_pc = 0x081979B8 if self.chunk_index == 0 else 0x081979CC
            if self.phase == 'chunk_ack' and pc == ack_pc:
                self.chunk_ack_reads += 1
                self.chunk_index += 1
                self._staged_words = []
                self._last_ack_pc = pc
                self.phase = 'patches'
                return 0  # Acknowledges only the chunk consumed above.
            _guard(self.phase == 'patches' and not self._staged_words and pc == self._last_ack_pc,
                   'DSP chunk acknowledgement has no consumed request')
            return 0
        if address == STATUS and pc == 0x08197572:
            _guard(self.phase in ('final_ready', 'complete'), 'final DSP response precedes validated patch/start sequence')
            self.final_ready_reads += 1
            self.phase = 'complete'
            return READY
        _guard(False, 'unknown DSP mailbox/algorithm output')

    @property
    def patch_records(self):
        return tuple(self._records)

    def mcu_authored_words(self):
        """Copy actual MCU stores; virtual replies are never added here."""
        return dict(self._authored)

    def readiness_snapshot(self):
        """Fresh handoff fields, excluding unrelated patch/trailer diagnostics."""
        return dict(firmware_sha256=UNLOCKED_SHA256, phase=self.phase,
                    completed_control_exchange=self.phase == 'complete',
                    consumed_patch_records=len(self._records), chunk_ack_reads=self.chunk_ack_reads,
                    post_ready_table_records=len(self._post_records),
                    post_ready_table_applied=self.post_table_index,
                    post_ready_table_complete=self.post_table_index == len(self._post_records),
                    post_ready_table_sha256=_digest(self._post_table_bytes))

    def snapshot(self):
        encoded = b''.join(struct.pack('<4H', *record) for record in self._records)
        return dict(policy='EMULATOR POLICY: virtual validated DSP boot-control peer only',
                    firmware_sha256=UNLOCKED_SHA256, phase=self.phase,
                    initial_ready_reads=self.initial_ready_reads, chunk_ack_reads=self.chunk_ack_reads,
                    final_ready_reads=self.final_ready_reads, consumed_patch_records=len(self._records),
                    consumed_patch_sha256=_digest(encoded), current_chunk=self.chunk_index,
                    staged_record_halfwords=len(self._staged_words),
                    native_trailer_halfwords=self._trailer_words,
                    native_trailer_sha256=_digest(self._trailer) if self._trailer is not None else None,
                    completed_control_exchange=self.phase == 'complete',
                    post_ready_table_records=len(self._post_records),
                    post_ready_table_applied=self.post_table_index,
                    post_ready_authored_locations=len(self._post_written),
                    post_ready_table_sha256=_digest(self._post_table_bytes),
                    post_ready_table_complete=self.post_table_index == len(self._post_records),
                    dsp_isa_execution='not implemented', algorithm_outputs='unsupported',
                    physical_boot_timing_and_execution='UNKNOWN')

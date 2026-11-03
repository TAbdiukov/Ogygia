"""Finite MCU-authored DSP parameter initialization; no DSP-produced data."""
import hashlib
import struct

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256
from .dsp_bridge import (HELPER as AUDIO_HELPER, CALLER as AUDIO_CALLER, SAVED_RETURN as AUDIO_RETURN,
                         SOURCE as BRIDGE_SOURCE, DESTINATION as BRIDGE_DESTINATION,
                         WORD_COUNT as BRIDGE_WORDS, RAM_COPIES, ROM_COPIES)


# Native store PC, destination register, external ROM source for argument/index0.
WRITE_CONTRACT = (
    (0x0819787E, 0x5800004A, 0x0826E3C0),
    (0x08197884, 0x5800004C, 0x0826E3CE),
    (0x08197888, 0x5800004E, 0x0826E3DC),
    (0x0819788C, 0x58000050, 0x0826E3EA),
    (0x08197890, 0x5800005A, 0x0826E3F8),
    (0x0819789A, 0x580001D2, 0x0826E406),
    (0x081978A0, 0x580001D4, 0x0826E414),
    (0x081978AE, 0x580004FA, 0x0826E422),
    (0x081978B4, 0x580004FC, 0x0826E424),
    (0x081978B8, 0x580004FE, 0x0826E426),
    (0x081978C0, 0x58000500, 0x0826E428),
    (0x081978C4, 0x58000502, 0x0826E42A),
)
POST_TABLE_SHA256 = '7810c89d3ff5419ad8917112208d14886f4ad4298f0fedc5b8d3fe42ddbdde94'
# Remaining parent stores, followed by its copied SRAM mode setter.
PARENT_STORES = (
    (0x08197594, 0x50000248), (0x0819759A, 0x5000025E),
    (0x081975A6, 0x8030000C), (0x081975B2, 0x8032000C),
    (0x081975E2, 0x58000074), (0x081975E6, 0x58000076),
    (0x08197678, 0x80300018), (0x0819767E, 0x8030001C),
    (0x08197688, 0x80300020), (0x0819768E, 0x80300024),
    (0x08197694, 0x80320018), (0x08197696, 0x8032001C),
    (0x0819769C, 0x80320020), (0x0819769E, 0x80320024),
    (0x40002B7E, 0x500000A2), (0x40002B80, 0x58000040),
    (0x40002B94, 0x500000AA), (0x40002B98, 0x5000002A),
)
PARENT_READS = ((0x0819759E, 0x8030000C, 2), (0x081975AA, 0x8032000C, 3),
                (0x40002B6C, 0x58000040, 14))
AUDIO_INTERRUPT_REGISTER = 0x8032000C
AUDIO_INTERRUPT_READS = (0x081851D8, 0x081851DE)
AUDIO_INTERRUPT_WRITES = (0x081851DC, 0x081851E2)
RUNTIME_ZERO_STORES = PARENT_STORES[14:]
RUNTIME_ZERO_PCS = frozenset(pc for pc, _ in RUNTIME_ZERO_STORES)
RUNTIME_ZERO_SHARED = frozenset((0x58000040, 0x5000002A))
MODE_HELPER, MODE_SOURCE, MODE_SIZE = 0x40002B68, 0x0827F0F8, 0x40
FRAME_HELPER, FRAME_SOURCE, FRAME_SIZE = 0x400031F8, 0x0827F788, 0xF4
FRAME_CALLER, FRAME_CALLER_SOURCE, FRAME_CALLER_SIZE = 0x400017A4, 0x0827DD34, 0xC4
RUNTIME_SHARE_STORES = (
    (0x40002BAE, 0x80300018), (0x40002BB4, 0x8030001C),
    (0x40002BBE, 0x80300020), (0x40002BC8, 0x80300024),
    (0x40002BCE, 0x80320018), (0x40002BD0, 0x8032001C),
    (0x40002BD6, 0x80320020), (0x40002BD8, 0x80320024),
)
RUNTIME_SHARE_PCS = frozenset(pc for pc, _ in RUNTIME_SHARE_STORES)
RUNTIME_SHARE_ADDRESSES = frozenset(address for _, address in RUNTIME_SHARE_STORES)
SHARE_HELPER, SHARE_SOURCE, SHARE_SIZE = 0x40002BA8, 0x0827F138, 0x78


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 native DSP configuration: ' + detail)


class DSPNativeConfiguration:
    def __init__(self, firmware_data, *, memory_read, peer_snapshot, audio_snapshot=None, bridge_snapshot=None):
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Native DSP configuration requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Native DSP configuration unlocked image identity mismatch')
        if not callable(memory_read) or not callable(peer_snapshot):
            raise ValueError('Native DSP configuration requires memory and boot-peer state callbacks')
        self._read, self._peer_snapshot = memory_read, peer_snapshot
        self._expected = tuple(struct.unpack_from('<H', self._image, source - 0x08000000)[0]
                               for _, _, source in WRITE_CONTRACT)
        self._addresses = frozenset(destination for _, destination, _ in WRITE_CONTRACT)
        self._frame_sp = None
        self.index = 0
        self.registers = {}
        self._parent_addresses = frozenset(address for _, address in PARENT_STORES)
        self._parent_pcs = frozenset(pc for pc, _ in PARENT_STORES)
        self._post_values = dict(struct.unpack_from('<IH', self._image, 0x26DEB8 + 8 * index)
                                 for index in range(129))
        self.parent_index = 0
        self._parent_sp = None
        self._parent_reads = set()
        self._captured = {}
        self._audio_snapshot = self._bridge_snapshot = None
        self.audio_interrupt_writes = 0
        self.audio_interrupt_reads = 0
        self._audio_interrupt_frame = None
        self._runtime_known_word = None
        self.runtime_zero_writes = self.runtime_zero_calls = 0
        self._runtime_zero_index = 0
        self._runtime_zero_sp = self._runtime_zero_prior = None
        self._runtime_zero_last_sp = None
        self.runtime_share_writes = self.runtime_share_calls = 0
        self._runtime_share_index = 0
        self._runtime_share_sp = self._runtime_share_values = None
        if audio_snapshot is not None or bridge_snapshot is not None:
            self.configure_audio_interrupts(audio_snapshot=audio_snapshot, bridge_snapshot=bridge_snapshot)

    def configure_runtime_zero_mode(self, *, known_word):
        """Attach authoritative current SHERIF data, without reseeding any word."""
        if not callable(known_word):
            raise ValueError('Runtime DSP zero-mode requests require an authoritative known-word callback')
        if getattr(self, 'runtime_zero_writes', 0):
            raise ValueError('Runtime DSP zero-mode requests have already started')
        self._runtime_known_word = known_word
        self.runtime_zero_writes = self.runtime_zero_calls = 0
        self._runtime_zero_index = 0
        self._runtime_zero_sp = self._runtime_zero_prior = None
        self._runtime_zero_last_sp = None
        self.runtime_share_writes = self.runtime_share_calls = 0
        self._runtime_share_index = 0
        self._runtime_share_sp = self._runtime_share_values = None

    def configure_audio_interrupts(self, *, audio_snapshot, bridge_snapshot):
        """Attach later native proof callbacks; do not alter existing APB data."""
        if not callable(audio_snapshot) or not callable(bridge_snapshot):
            raise ValueError('DSP audio interrupt configuration requires audio and bridge snapshot callbacks')
        if getattr(self, 'audio_interrupt_writes', 0) or getattr(self, 'audio_interrupt_reads', 0):
            raise ValueError('DSP audio interrupt configuration has already started')
        self._audio_snapshot, self._bridge_snapshot = audio_snapshot, bridge_snapshot
        self.audio_interrupt_writes = self.audio_interrupt_reads = 0
        self._audio_interrupt_frame = None

    def initialize_runtime_share_requests(self, *, last_zero_frame):
        """Extend a held first-call object without resetting its actual zero-mode proof.

        This accepts only the already validated first four requests, before
        any SHARE request has been admitted. It cannot reconstruct history.
        """
        if hasattr(self, 'runtime_share_writes'):
            raise ValueError('Runtime SHARE request state is already initialized')
        _guard(self.index == 12 and self.parent_index == 18 and self.runtime_zero_calls == 1
               and self.runtime_zero_writes == 4 and self._runtime_zero_index == 0,
               'held SHARE initializer requires the actual completed first zero-mode call')
        _guard(type(last_zero_frame) is int and not last_zero_frame & 3
               and 0x40000000 <= last_zero_frame and last_zero_frame + 0x38 <= 0x4000A000
               and int.from_bytes(self._ordinary(last_zero_frame + 4, 4), 'little') == 0x40003213,
               'held SHARE initializer requires the actual next native caller frame')
        self._runtime_zero_last_sp = last_zero_frame
        self.runtime_share_writes = self.runtime_share_calls = 0
        self._runtime_share_index = 0
        self._runtime_share_sp = self._runtime_share_values = None

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
               'source is not bounded ordinary RAM/ROM')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _source_unchanged(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native helper, caller or source table changed')

    @staticmethod
    def _width(width):
        _guard(type(width) is int and width == 2, 'parameter access is not an exact halfword')

    def _completed_peer(self):
        state = self._peer_snapshot()
        expected = dict(firmware_sha256=UNLOCKED_SHA256, phase='complete', completed_control_exchange=True,
                        consumed_patch_records=44, post_ready_table_records=129, post_ready_table_applied=129,
                        post_ready_table_complete=True, post_ready_table_sha256=POST_TABLE_SHA256)
        _guard(isinstance(state, dict) and all(type(state.get(key)) is type(value) and state[key] == value
                                              for key, value in expected.items()),
               'completed validated boot peer and post-ready table are required')

    def write_override(self, address, width, value, *, pc, r1=None, sp=None):
        if self.parent_index == len(PARENT_STORES) and pc in RUNTIME_SHARE_PCS:
            return self._runtime_share_write(address, width, value, pc, sp)
        if address == AUDIO_INTERRUPT_REGISTER and pc in AUDIO_INTERRUPT_WRITES:
            return self._audio_interrupt_write(address, width, value, pc, sp)
        if address in self._parent_addresses:
            # This distinct earlier stage remains owned by the boot peer.
            if pc == 0x0819757E and self.parent_index == 0:
                return False
            if pc in self._parent_pcs or self.index == len(WRITE_CONTRACT):
                return self._parent_write(address, width, value, pc, sp)
            return False
        if type(address) is not int or address not in self._addresses:
            return False
        self._width(width)
        _guard(type(value) is int and 0 <= value <= 0xFFFF and self.index < len(WRITE_CONTRACT),
               'invalid or repeated initialization write')
        expected_pc, destination, source = WRITE_CONTRACT[self.index]
        _guard(pc == expected_pc and address == destination and value == self._expected[self.index],
               'ordered external-image parameter write mismatch')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 8 <= 0x4000A000,
               'helper stack is outside verified SRAM')
        if self.index == 0:
            _guard(type(r1) is int and r1 == 0, 'nonzero/indexed parameter initialization is unsupported')
            self._completed_peer()
            self._source_unchanged(0x08197868, 0x74)
            self._source_unchanged(0x08197588, 6)
            _guard(int.from_bytes(self._ordinary(sp + 4, 4), 'little') == 0x0819758F,
                   'parameter initialization belongs to an unsupported caller')
        else:
            _guard(sp == self._frame_sp, 'native helper frame changed')
        self._source_unchanged(source, 2)
        self._source_unchanged(pc, 2)
        self._frame_sp = sp
        self.registers[address] = value
        self.index += 1
        return True

    def read_override(self, address, width, *, pc=None, sp=None):
        if address in RUNTIME_SHARE_ADDRESSES and getattr(self, 'runtime_share_writes', 0):
            raise Trap('Unsupported OT208 native DSP configuration: runtime SHARE request readback is UNKNOWN')
        if address == AUDIO_INTERRUPT_REGISTER and pc in AUDIO_INTERRUPT_READS:
            self._width(width)
            index = AUDIO_INTERRUPT_READS.index(pc)
            _guard(index == getattr(self, 'audio_interrupt_writes', 0),
                   'audio interrupt enable read is out of order')
            self._audio_interrupt_guard(sp)
            _guard(self.registers.get(address) == (0x40 if index == 0 else 0x50),
                   'audio interrupt control has no expected prior MCU-authored value')
            self.audio_interrupt_reads += 1
            return self.registers[address]
        for read_pc, source, index in PARENT_READS:
            if address == source and pc == read_pc:
                self._width(width)
                _guard(self.parent_index == index, 'native RMW read is outside the ordered parent stage')
                self._parent_frame(sp, copied=pc == 0x40002B6C)
                if index < 14:
                    self._source_unchanged(pc, 2)
                _guard(source in self._post_values, 'RMW source has no validated prior MCU-authored value')
                if index == 14:
                    _guard(self._ordinary(0xBB42A, 1) == b'\x00', 'nonzero DSP mode setter is unsupported')
                    self._captured['mode'] = 0
                self._parent_reads.add(index)
                return self.registers.get(source, self._post_values[source])
        if address in self._parent_addresses:
            if address not in self.registers:
                return None  # A prior table readback remains owned by the peer.
            self._width(width)
            return self.registers[address]
        if type(address) is not int or address not in self._addresses:
            return None
        self._width(width)
        _guard(address in self.registers, 'parameter has no prior MCU-authored value')
        return self.registers[address]

    @staticmethod
    def _state_matches(state, expected):
        return isinstance(state, dict) and all(type(state.get(key)) is type(value) and state[key] == value
                                               for key, value in expected.items())

    def _audio_interrupt_guard(self, sp):
        _guard(self.index == 12 and self.parent_index == 18, 'audio enables precede native bootstrap configuration')
        _guard(callable(getattr(self, '_audio_snapshot', None))
               and callable(getattr(self, '_bridge_snapshot', None)), 'later audio-enable proof callbacks are not configured')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 24 <= 0x4000A000,
               'audio-enable frame is outside bounded SRAM')
        previous_sp = getattr(self, '_audio_interrupt_frame', None)
        _guard(previous_sp is None or previous_sp == sp, 'native audio-enable frame changed')
        self._source_unchanged(*AUDIO_HELPER)
        self._source_unchanged(*AUDIO_CALLER)
        _guard(int.from_bytes(self._ordinary(sp + 20, 4), 'little') == AUDIO_RETURN,
               'audio interrupt enables belong to an unsupported caller')
        audio, bridge = self._audio_snapshot(), self._bridge_snapshot()
        audio_hash = hashlib.sha256(struct.pack('<H', 2) + self._image[0x2370D4:0x2370F6]).hexdigest()
        _guard(self._state_matches(audio, dict(firmware_sha256=UNLOCKED_SHA256, writes=18, expected_writes=18,
            complete=True, native_index=0, parameter_sha256=audio_hash)), 'complete native audio request is required')
        offset = BRIDGE_SOURCE - 0x08000000
        _guard(self._state_matches(bridge, dict(firmware_sha256=UNLOCKED_SHA256, writes=31, expected_writes=31,
            complete=True, source=BRIDGE_SOURCE, destination=BRIDGE_DESTINATION,
            captured_sha256_le16=hashlib.sha256(self._image[offset:offset + 2 * BRIDGE_WORDS]).hexdigest(),
            ram_copies_complete=True, rom_copies_complete=True, total_writes=280)),
               'all 280 authenticated bridge stores are required')
        ram, rom = bridge.get('ram_copies'), bridge.get('rom_copies')
        _guard(isinstance(ram, list) and len(ram) == 2 and isinstance(rom, list) and len(rom) == 2,
               'native bridge copy metadata is incomplete')
        for state, (name, source, destination, _) in zip(ram, RAM_COPIES):
            _guard(self._state_matches(state, dict(name=name, source=source, destination=destination,
                writes=45, expected_writes=45, complete=True,
                captured_sha256_le16=hashlib.sha256(self._ordinary(source, 90)).hexdigest())),
                   'native RAM bridge source provenance changed')
        for state, (name, source, destination, count, _) in zip(rom, ROM_COPIES):
            offset = source - 0x08000000
            self._source_unchanged(source, 2 * count)
            _guard(self._state_matches(state, dict(name=name, source=source, destination=destination,
                writes=count, expected_writes=count, complete=True,
                captured_sha256_le16=hashlib.sha256(self._image[offset:offset + 2 * count]).hexdigest())),
                   'native ROM bridge source provenance changed')
        self._audio_interrupt_frame = sp

    def _audio_interrupt_write(self, address, width, value, pc, sp):
        self._width(width)
        index = getattr(self, 'audio_interrupt_writes', 0)
        _guard(index < 2 and pc == AUDIO_INTERRUPT_WRITES[index], 'audio interrupt enable write is repeated/out of order')
        self._audio_interrupt_guard(sp)
        previous = 0x40 if index == 0 else 0x50
        _guard(type(self.registers.get(address)) is int and self.registers[address] == previous,
               'audio interrupt control prior value is not the native authored configuration')
        expected = previous | (0x10 if index == 0 else 0x20)
        _guard(type(value) is int and value == expected, 'audio interrupt enable changes unsupported control bits')
        self.registers[address] = value
        self.audio_interrupt_writes += 1
        return True  # Configuration only: no DSP request, status, IRQ or result is generated.

    def _runtime_zero_guard(self, sp):
        _guard(self.index == len(WRITE_CONTRACT) and self.parent_index == len(PARENT_STORES),
               'runtime zero mode precedes completed native bootstrap configuration')
        _guard(callable(getattr(self, '_runtime_known_word', None)),
               'runtime zero-mode proof callback is not configured')
        self._completed_peer()
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x38 <= 0x4000A000,
               'runtime zero-mode frame is outside bounded SRAM')
        for destination, source, size in ((MODE_HELPER, MODE_SOURCE, MODE_SIZE),
                (FRAME_HELPER, FRAME_SOURCE, FRAME_SIZE),
                (FRAME_CALLER, FRAME_CALLER_SOURCE, FRAME_CALLER_SIZE)):
            self._source_unchanged(source, size)
            offset = source - 0x08000000
            _guard(self._ordinary(destination, size) == self._image[offset:offset + size],
                   'copied runtime zero-mode helper or frame caller changed')
        _guard(all(int.from_bytes(self._ordinary(sp + offset, 4), 'little') == expected
                   for offset, expected in ((4, 0x4000320F), (0x1C, 0x400017FB), (0x34, 0x0819A267))),
               'runtime zero-mode request belongs to an unsupported caller/frame')
        _guard(self._ordinary(0xBB42A, 1) == b'\0', 'nonzero runtime DSP mode is unsupported')
        _guard(int.from_bytes(self._ordinary(0xBB544, 2), 'little') & 2,
               'native frame caller did not select the mode setter')

    def runtime_zero_mode_preflight(self, address, width, value, *, pc, sp):
        """Validate a repeated native call before the authoritative SHERIF owner.

        True owns only the reserved A2/AA request. False after a validated
        ordinary store delegates its actual mutation to SHERIF. Bootstrap and
        unconfigured calls are unaffected and retain the older routing.
        """
        if self.parent_index < len(PARENT_STORES) or not callable(getattr(self, '_runtime_known_word', None)):
            return False
        self._width(width)
        index = self._runtime_zero_index
        _guard(type(pc) is int and type(address) is int and (pc, address) == RUNTIME_ZERO_STORES[index],
               'runtime zero-mode write is out of order')
        _guard(type(value) is int and 0 <= value <= 0xFFFF, 'runtime zero-mode value is not a halfword')
        self._runtime_zero_guard(sp)
        if index:
            _guard(sp == self._runtime_zero_sp, 'runtime zero-mode frame changed during the call')
            prior = self._runtime_zero_prior
        else:
            prior = self._runtime_known_word(0x58000040)
            _guard(type(prior) is int and 0 <= prior <= 0xFFFF,
                   'runtime mode source lacks an authoritative fully known MCU value')
        expected = (0, prior & 0xFFFC, 0, 13)[index]
        _guard(value == expected,
               'runtime zero-mode value does not match native mode/source data')
        if index == 0:
            self._runtime_zero_prior, self._runtime_zero_sp = prior, sp
        # Ordinary shared words remain owned by SHERIF. The reserved A2/AA
        # ports retain only these exact MCU requests, never a DSP response.
        owned = address not in RUNTIME_ZERO_SHARED
        if owned:
            self.registers[address] = value
        self.runtime_zero_writes += 1
        self._runtime_zero_index = (index + 1) % len(RUNTIME_ZERO_STORES)
        if index == len(RUNTIME_ZERO_STORES) - 1:
            self.runtime_zero_calls += 1
            self._runtime_zero_last_sp = sp
            self._runtime_zero_sp = self._runtime_zero_prior = None
        return owned

    def _runtime_share_guard(self, sp):
        _guard(self.index == len(WRITE_CONTRACT) and self.parent_index == len(PARENT_STORES),
               'runtime SHARE request precedes native bootstrap configuration')
        _guard(self._runtime_zero_index == 0 and self.runtime_zero_calls == self.runtime_share_calls + 1,
               'runtime SHARE request lacks its immediately preceding completed zero-mode call')
        _guard(type(sp) is int and sp == self._runtime_zero_last_sp and not sp & 3
               and 0x40000000 <= sp and sp + 0x38 <= 0x4000A000,
               'runtime SHARE request frame changed or is outside bounded SRAM')
        self._completed_peer()
        for destination, source, size in ((SHARE_HELPER, SHARE_SOURCE, SHARE_SIZE),
                (FRAME_HELPER, FRAME_SOURCE, FRAME_SIZE),
                (FRAME_CALLER, FRAME_CALLER_SOURCE, FRAME_CALLER_SIZE)):
            self._source_unchanged(source, size)
            offset = source - 0x08000000
            _guard(self._ordinary(destination, size) == self._image[offset:offset + size],
                   'copied runtime SHARE helper or frame caller changed')
        _guard(all(int.from_bytes(self._ordinary(sp + offset, 4), 'little') == expected
                   for offset, expected in ((4, 0x40003213), (0x1C, 0x400017FB), (0x34, 0x0819A267))),
               'runtime SHARE request belongs to an unsupported caller/frame')
        _guard(self._ordinary(0xBB42A, 1) == b'\0'
               and int.from_bytes(self._ordinary(0xBB544, 2), 'little') & 2,
               'runtime SHARE caller mode/branch changed')

    def _runtime_share_write(self, address, width, value, pc, sp):
        self._width(width)
        index = self._runtime_share_index
        _guard(type(pc) is int and type(address) is int and (pc, address) == RUNTIME_SHARE_STORES[index],
               'runtime SHARE request is out of order')
        self._runtime_share_guard(sp)
        if index:
            _guard(sp == self._runtime_share_sp, 'runtime SHARE request frame changed during the call')
            values = self._runtime_share_values
        else:
            source = self._ordinary(0xB9E32, 4)
            fields = (7, int.from_bytes(source[:2], 'little'),
                      *(byte if byte < 0x80 else byte | 0xFF00 for byte in source[2:]))
            values = fields * 2
        _guard(type(value) is int and value == values[index],
               'runtime SHARE request does not match captured native RAM/source data')
        if index == 0:
            self._runtime_share_sp, self._runtime_share_values = sp, values
        self.registers[address] = value  # MCU bus request only; physical readback is not established.
        self.runtime_share_writes += 1
        self._runtime_share_index = (index + 1) % len(RUNTIME_SHARE_STORES)
        if index == len(RUNTIME_SHARE_STORES) - 1:
            self.runtime_share_calls += 1
            self._runtime_share_sp = None
        return True

    def _parent_frame(self, sp, *, copied=False):
        _guard(self.index == len(WRITE_CONTRACT) and self._parent_sp is not None,
               'parent configuration precedes its native parameter helper')
        expected = self._parent_sp - 8 if copied else self._parent_sp
        _guard(type(sp) is int and sp == expected, 'parent configuration stack changed')
        if copied:
            _guard(int.from_bytes(self._ordinary(sp + 4, 4), 'little') == 0x081976A5,
                   'copied mode setter belongs to an unsupported caller')
            self._source_unchanged(0x08183C3C, 12)
            _guard(self._ordinary(0x40002B68, 0x40) == self._image[0x27F0F8:0x27F138],
                   'copied native mode setter changed')

    def _parent_value(self, index):
        if index == 0:
            self._source_unchanged(0x0826DE30, 4)
            return int.from_bytes(self._ordinary(0x0826DE30, 4), 'little') & 0xFFFF
        if index == 1:
            self._source_unchanged(0x0826EA64, 2)
            return int.from_bytes(self._ordinary(0x0826EA64, 2), 'little')
        if index in (2, 3):
            _guard(index in self._parent_reads, 'native interrupt-control RMW lacks its read')
            return self._post_values[PARENT_STORES[index][1]] | 0x40
        if index == 4:
            word = int.from_bytes(self._ordinary(0x7324, 4), 'little')
            _guard(not word & 1 or word == 0xFFFFFFFF, 'native configuration assertion condition is not satisfied')
            self._captured['7324'] = word
        if index in (4, 5):
            return (self._captured['7324'] >> (16 if index == 5 else 0)) & 0xFFFF
        if index in (6, 10):
            return 7
        if index == 7:
            self._captured['1c'] = int.from_bytes(self._ordinary(0xB9E32, 2), 'little')
        if index in (7, 11):
            return self._captured['1c']
        if index in (8, 9):
            value = self._ordinary(0xB9E34 + index - 8, 1)[0]
            self._captured[index] = value if value < 0x80 else value | 0xFF00
        if index in (8, 9, 12, 13):
            return self._captured[index if index < 10 else index - 4]
        _guard(14 in self._parent_reads and self._captured.get('mode') == 0,
               'native mode stores lack the bounded prior read/zero mode')
        if index == 14:
            return 0
        if index == 15:
            return self._post_values[0x58000040] & 0xFFFC
        return 0 if index == 16 else 13

    def _parent_write(self, address, width, value, pc, sp):
        self._width(width)
        _guard(self.index == len(WRITE_CONTRACT) and self.parent_index < len(PARENT_STORES),
               'parent initialization is early or repeated')
        _guard((pc, address) == PARENT_STORES[self.parent_index], 'ordered parent configuration write mismatch')
        if self.parent_index == 0:
            _guard(type(sp) is int and sp == self._frame_sp + 8 and sp + 0x28 <= 0x4000A000,
                   'native parent return frame changed')
            self._completed_peer()
            self._source_unchanged(0x08197550, 0x19C)
            _guard(int.from_bytes(self._ordinary(sp + 0x24, 4), 'little') == 0x0819800F,
                   'parent configuration belongs to an unsupported caller')
            self._parent_sp = sp
        self._parent_frame(sp, copied=self.parent_index >= 14)
        if self.parent_index < 14:
            self._source_unchanged(pc, 2)
        expected = self._parent_value(self.parent_index)
        _guard(type(value) is int and value == expected, 'parent value does not match its native ROM/RAM source')
        self.registers[address] = value
        self.parent_index += 1
        return True

    def readiness_snapshot(self):
        """Current handoff fields without parameter-value encoding or hashing."""
        return dict(firmware_sha256=UNLOCKED_SHA256, writes=self.index,
                    expected_writes=len(WRITE_CONTRACT), complete=self.index == len(WRITE_CONTRACT),
                    parent_writes=self.parent_index, parent_expected_writes=len(PARENT_STORES),
                    parent_rmw_reads=len(self._parent_reads),
                    parent_configuration_complete=self.parent_index == len(PARENT_STORES))

    def snapshot(self):
        values = b''.join(struct.pack('<H', self.registers[address])
                          for _, address, _ in WRITE_CONTRACT[:self.index])
        return dict(policy='EMULATOR POLICY: exact MCU-authored DSP parameter retention',
                    firmware_sha256=UNLOCKED_SHA256, writes=self.index, expected_writes=len(WRITE_CONTRACT),
                    complete=self.index == len(WRITE_CONTRACT), native_index=0 if self.index else None,
                    parent_writes=self.parent_index, parent_expected_writes=len(PARENT_STORES),
                    parent_rmw_reads=len(self._parent_reads),
                    parent_configuration_complete=self.parent_index == len(PARENT_STORES),
                    audio_interrupt_enable_writes=getattr(self, 'audio_interrupt_writes', 0),
                    audio_interrupt_enable_reads=getattr(self, 'audio_interrupt_reads', 0),
                    audio_interrupt_enables_complete=getattr(self, 'audio_interrupt_writes', 0) == 2,
                    runtime_zero_mode_validated_requests=getattr(self, 'runtime_zero_writes', 0),
                    runtime_zero_mode_calls=getattr(self, 'runtime_zero_calls', 0),
                    runtime_zero_mode_pending_index=getattr(self, '_runtime_zero_index', 0),
                    runtime_zero_mode_configured=callable(getattr(self, '_runtime_known_word', None)),
                    runtime_share_validated_requests=getattr(self, 'runtime_share_writes', 0),
                    runtime_share_calls=getattr(self, 'runtime_share_calls', 0),
                    runtime_share_pending_index=getattr(self, '_runtime_share_index', 0),
                    runtime_share_request_readback='UNKNOWN; unsupported after the first runtime request',
                    runtime_share_physical_effects='UNKNOWN; no DSP response or interrupt generated',
                    parameter_sha256=hashlib.sha256(values).hexdigest(),
                    dsp_execution='not implemented', parameter_algorithm_meaning='UNKNOWN',
                    acknowledgements_and_algorithm_outputs='unsupported')

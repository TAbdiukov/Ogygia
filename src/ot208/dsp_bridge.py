"""Bounded native MCU-to-DSP bridge copies; no DSP execution/read response."""
import hashlib
import struct
from collections import deque

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


SOURCE = 0x08237398
DESTINATION = 0x68107FA2
WORD_COUNT = 31
STORE_PC = 0x08185118
HELPER = (0x081850E4, 0x140)
CALLER = (0x080E95EE, 0x12)
SAVED_RETURN = 0x080E95FD
RAM_COPIES = (
    ('ram_parameters_a', 0x0000EDAE, 0x68107E94, 0x081854FC),
    ('ram_parameters_b', 0x0000EFCA, 0x68107EEE, 0x08185512),
)
RAM_WORD_COUNT = 45
NESTED_HELPER = (0x081854DC, 0x68)
NESTED_RETURN = 0x08185163
ROM_COPIES = (
    ('rom_parameters_114', 0x0823724A, 0x68216A80, 114, 0x0818517E),
    ('rom_parameters_45', 0x0823732E, 0x68107F48, 45, 0x0818519A),
)
LATE_RAM_COPIES = (
    ('late_ram_12', 0x0000EC96, 0x68217F2C, 12, 0x081A9C68),
    ('late_ram_8', 0x0000ECAE, 0x68217F44, 8, 0x081A9C80),
)
LATE_HELPER = (0x081A9C2C, 0x64)
LATE_CALLER = (0x080F11DC, 0x58)
RUNTIME_SOURCE, RUNTIME_DESTINATION, RUNTIME_WORD_COUNT = 0x00045C14, 0x68217F2C, 12
RUNTIME_CALLERS = ((0x080F123C, 0x24), (0x081B6FE8, 0x58), (0x0813CE5E, 0x1C))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 native DSP bridge copy: ' + detail)


class DSPBridgeWrites:
    def __init__(self, firmware_data, *, memory_read, audio_snapshot):
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('DSP bridge capture requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('DSP bridge capture unlocked image identity mismatch')
        if not callable(memory_read) or not callable(audio_snapshot):
            raise ValueError('DSP bridge capture requires ordinary memory and audio-state callbacks')
        self._read, self._audio_snapshot = memory_read, audio_snapshot
        self._values = struct.unpack_from(f'<{WORD_COUNT}H', self._image, SOURCE - 0x08000000)
        self._frame_sp = None
        self.index = 0
        self.registers = {}
        self._ram_indices = [0, 0]
        self._ram_sources = [None, None]
        self._rom_indices = [0, 0]
        self._rom_values = [struct.unpack_from(f'<{count}H', self._image, source - 0x08000000)
                            for _, source, _, count, _ in ROM_COPIES]
        self._late_indices = [0, 0]
        self._late_sources = [None, None]
        self._initialize_runtime_parameters()

    def _initialize_runtime_parameters(self):
        if hasattr(self, '_runtime_parameters_enabled'):
            return
        self._runtime_parameters_enabled = False
        self._runtime_index = self._runtime_calls = self._runtime_writes = 0
        self._runtime_source = self._runtime_frame_sp = None
        self._runtime_history = deque(maxlen=16)

    def configure_runtime_parameters(self, *, enabled=False):
        """Arm the distinct RAM45C14/null-secondary-source copy, never replay it.

        A held pre-extension object receives only empty model metadata. Initial
        copy counters, captured payloads and guest state are never reset/seeded.
        """
        if type(enabled) is not bool:
            raise ValueError('Runtime DSP parameter-copy enable must be boolean')
        self._initialize_runtime_parameters()
        _guard(self._runtime_index in (0, RUNTIME_WORD_COUNT),
               'runtime parameter policy cannot change during an incomplete native copy')
        self._runtime_parameters_enabled = enabled

    @staticmethod
    def _known(address):
        return type(address) is int and (DESTINATION <= address < DESTINATION + 2 * WORD_COUNT
            or any(destination <= address < destination + 2 * RAM_WORD_COUNT
                   for _, _, destination, _ in RAM_COPIES)
            or any(destination <= address < destination + 2 * count
                   for _, _, destination, count, _ in ROM_COPIES + LATE_RAM_COPIES))

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
               'source is not bounded ordinary RAM/ROM')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary memory capture is incomplete')
        return bytes(data)

    def _unchanged(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native helper, caller or source table changed')

    def write_override(self, address, width, value, *, pc, sp=None, r0=None, r1=None, r2=None, r3=None):
        if not self._known(address):
            return False
        _guard(type(width) is int and width == 2 and not address & 1,
               'bridge store is not an aligned halfword')
        for stage, (_, _, destination, count, _) in enumerate(LATE_RAM_COPIES):
            if destination <= address < destination + 2 * count:
                return self._late_write(stage, address, value, pc, sp, r0, r1, r2, r3)
        for stage, (_, _, destination, count, _) in enumerate(ROM_COPIES):
            if destination <= address < destination + 2 * count:
                return self._rom_write(stage, address, value, pc, sp, r0, r1, r2)
        for stage, (_, _, destination, _) in enumerate(RAM_COPIES):
            if destination <= address < destination + 2 * RAM_WORD_COUNT:
                return self._ram_write(stage, address, value, pc, sp, r0, r1, r2)
        _guard(self.index < WORD_COUNT, 'repeated bridge copy is unsupported')
        _guard(type(pc) is int and pc == STORE_PC
               and address == DESTINATION + 2 * self.index
               and type(value) is int and value == self._values[self.index],
               'ordered external-image bridge write mismatch')
        _guard(type(r0) is int and r0 == WORD_COUNT - 1 - self.index
               and type(r1) is int and r1 == SOURCE + 2 * (self.index + 1)
               and type(r2) is int and r2 == address,
               'native bridge count or source/destination pointer changed')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp
               and sp + 24 <= 0x4000A000, 'native copy stack is outside bounded SRAM')
        if self.index == 0:
            state = self._audio_snapshot()
            expected = dict(firmware_sha256=UNLOCKED_SHA256, complete=True, writes=18,
                            expected_writes=18, native_index=0)
            _guard(isinstance(state, dict) and all(type(state.get(key)) is type(v) and state[key] == v
                                                  for key, v in expected.items()),
                   'completed native audio request is required')
            self._unchanged(*HELPER)
            self._unchanged(*CALLER)
            self._unchanged(SOURCE, WORD_COUNT * 2)
        else:
            _guard(sp == self._frame_sp, 'native bridge frame changed')
        _guard(int.from_bytes(self._ordinary(sp + 20, 4), 'little') == SAVED_RETURN,
               'bridge copy belongs to an unsupported caller')
        self._unchanged(STORE_PC, 2)
        self._unchanged(SOURCE + 2 * self.index, 2)
        self._frame_sp = sp
        self.registers[address] = value
        self.index += 1
        return True

    def _ram_write(self, stage, address, value, pc, sp, r0, r1, r2):
        _, source, destination, store_pc = RAM_COPIES[stage]
        index = self._ram_indices[stage]
        _guard(self.index == WORD_COUNT and all(count == RAM_WORD_COUNT for count in self._ram_indices[:stage]),
               'RAM copy precedes the completed earlier native copies')
        _guard(index < RAM_WORD_COUNT, 'repeated native RAM copy is unsupported')
        _guard(type(pc) is int and pc == store_pc and address == destination + 2 * index
               and type(value) is int and 0 <= value <= 0xFFFF,
               'ordered native RAM bridge write mismatch')
        expected = ((source + 2 * (index + 1), RAM_COPIES[1][1], index) if stage == 0
                    else (index, source + 2 * (index + 1), address))
        _guard(all(type(actual) is int and actual == target for actual, target in zip((r0, r1, r2), expected)),
               'native RAM copy count or source/destination pointer changed')
        _guard(type(sp) is int and sp == self._frame_sp - 16
               and 0x40000000 <= sp and sp + 40 <= 0x4000A000,
               'nested copy frame differs from the native parent frame')
        _guard(int.from_bytes(self._ordinary(sp + 12, 4), 'little') == NESTED_RETURN
               and int.from_bytes(self._ordinary(sp + 36, 4), 'little') == SAVED_RETURN,
               'nested copy belongs to an unsupported caller')
        _guard(self._ordinary(0x45BA8, 1) == b'\x01' and self._ordinary(0x45C00, 1) == b'\x00',
               'native RAM-copy admission flags changed')
        self._unchanged(*NESTED_HELPER)
        self._unchanged(0x08185150, 0x12)
        if stage == 0 and index == 0:
            captured = [self._ordinary(src, RAM_WORD_COUNT * 2) for _, src, _, _ in RAM_COPIES]
        else:
            captured = self._ram_sources
        _guard(captured[stage] is not None and self._ordinary(source + 2 * index, 2)
               == captured[stage][2 * index:2 * index + 2]
               and value == int.from_bytes(captured[stage][2 * index:2 * index + 2], 'little'),
               'native RAM source changed or store differs from its MCU-authored word')
        self._ram_sources = captured
        self.registers[address] = value
        self._ram_indices[stage] += 1
        return True

    def _rom_write(self, stage, address, value, pc, sp, r0, r1, r2):
        _, source, destination, count, store_pc = ROM_COPIES[stage]
        index = self._rom_indices[stage]
        _guard(self.index == WORD_COUNT and all(n == RAM_WORD_COUNT for n in self._ram_indices)
               and all(n == entry[3] for n, entry in zip(self._rom_indices[:stage], ROM_COPIES[:stage])),
               'ROM copy precedes the completed earlier native copies')
        _guard(index < count, 'repeated native ROM copy is unsupported')
        _guard(type(pc) is int and pc == store_pc and address == destination + 2 * index
               and type(value) is int and value == self._rom_values[stage][index],
               'ordered external-image ROM bridge write mismatch')
        _guard(type(r0) is int and r0 == address
               and type(r1) is int and r1 == count - 1 - index
               and type(r2) is int and r2 == source + 2 * (index + 1),
               'native ROM copy count or source/destination pointer changed')
        _guard(type(sp) is int and sp == self._frame_sp,
               'ROM copy frame differs from the native parent frame')
        _guard(int.from_bytes(self._ordinary(sp + 20, 4), 'little') == SAVED_RETURN,
               'ROM copy belongs to an unsupported caller')
        if index == 0:
            self._unchanged(*HELPER)
            self._unchanged(*CALLER)
            self._unchanged(source, 2 * count)
        self._unchanged(store_pc, 2)
        self._unchanged(source + 2 * index, 2)
        self.registers[address] = value
        self._rom_indices[stage] += 1
        return True

    def _late_write(self, stage, address, value, pc, sp, r0, r1, r2, r3):
        if stage == 0 and r1 == 0:
            return self._runtime_write(address, value, pc, sp, r0, r1, r2, r3)
        _, source, destination, count, store_pc = LATE_RAM_COPIES[stage]
        index = self._late_indices[stage]
        _guard(self.index == WORD_COUNT and all(n == RAM_WORD_COUNT for n in self._ram_indices)
               and all(n == entry[3] for n, entry in zip(self._rom_indices, ROM_COPIES))
               and all(n == entry[3] for n, entry in zip(self._late_indices[:stage], LATE_RAM_COPIES[:stage])),
               'late RAM copy precedes the completed earlier native copies')
        _guard(index < count, 'repeated late native RAM copy is unsupported')
        _guard(type(pc) is int and pc == store_pc and address == destination + 2 * index
               and type(value) is int and 0 <= value <= 0xFFFF,
               'ordered late native RAM write mismatch')
        expected = ((source + 2 * (index + 1), LATE_RAM_COPIES[1][1], address, count - 1 - index)
                    if stage == 0 else (address, source + 2 * (index + 1), count - 1 - index, value))
        _guard(all(type(actual) is int and actual == target for actual, target in zip((r0, r1, r2, r3), expected)),
               'late native RAM count or source/destination pointer changed')
        _guard(type(sp) is int and sp == self._frame_sp - 4
               and 0x40000000 <= sp and sp + 28 <= 0x4000A000,
               'late copy frame differs from its native call chain')
        _guard(all(int.from_bytes(self._ordinary(sp + offset, 4), 'little') == saved
                   for offset, saved in ((4, 0x081A9C43), (8, 0x080F1219), (24, 0x080E9605))),
               'late copy belongs to an unsupported caller chain')
        self._unchanged(*LATE_HELPER)
        self._unchanged(*LATE_CALLER)
        self._unchanged(0x080E95FC, 0x0C)
        if stage == 0 and index == 0:
            captured = [self._ordinary(src, words * 2) for _, src, _, words, _ in LATE_RAM_COPIES]
        else:
            captured = self._late_sources
        _guard(captured[stage] is not None and self._ordinary(source + 2 * index, 2)
               == captured[stage][2 * index:2 * index + 2]
               and value == int.from_bytes(captured[stage][2 * index:2 * index + 2], 'little'),
               'late native RAM source changed or store differs from its MCU-authored word')
        self._late_sources = captured
        self.registers[address] = value
        self._late_indices[stage] += 1
        return True

    def _runtime_write(self, address, value, pc, sp, r0, r1, r2, r3):
        self._initialize_runtime_parameters()
        _guard(self._runtime_parameters_enabled, 'runtime parameter-copy policy is disabled')
        _guard(self.index == WORD_COUNT and all(n == RAM_WORD_COUNT for n in self._ram_indices)
               and all(n == entry[3] for n, entry in zip(self._rom_indices, ROM_COPIES))
               and all(n == entry[3] for n, entry in zip(self._late_indices, LATE_RAM_COPIES)),
               'runtime parameter copy requires all300 initial bridge stores')
        index = self._runtime_index if self._runtime_index < RUNTIME_WORD_COUNT else 0
        _guard(type(pc) is int and pc == LATE_RAM_COPIES[0][4]
               and address == RUNTIME_DESTINATION + 2 * index
               and type(value) is int and 0 <= value <= 0xFFFF,
               'ordered runtime parameter halfword write mismatch')
        expected = (RUNTIME_SOURCE + 2 * (index + 1), 0, address, RUNTIME_WORD_COUNT - 1 - index)
        _guard(all(type(actual) is int and actual == target for actual, target in zip((r0, r1, r2, r3), expected)),
               'runtime parameter source/null-secondary/count/destination changed')
        _guard(type(sp) is int and not sp & 3 and any(start <= sp < sp + 0x18 <= end for start, end in (
            (0, 0x100000), (0x40000000, 0x4000A000))),
            'runtime parameter caller frame is not bounded ordinary writable memory')
        _guard(index == 0 or sp == self._runtime_frame_sp, 'runtime parameter frame changed during its copy')
        for offset, saved in ((0, RUNTIME_SOURCE), (4, 0x080F125B), (0xC, 0x081B6FFB), (0x14, 0x0813CE6D)):
            _guard(int.from_bytes(self._ordinary(sp + offset, 4), 'little') == saved,
                   'runtime parameter copy belongs to an unsupported native caller chain')
        self._unchanged(*LATE_HELPER)
        for caller in RUNTIME_CALLERS:
            self._unchanged(*caller)
        captured = self._ordinary(RUNTIME_SOURCE, RUNTIME_WORD_COUNT * 2) if index == 0 else self._runtime_source
        _guard(captured is not None and self._ordinary(RUNTIME_SOURCE + 2 * index, 2)
               == captured[2 * index:2 * index + 2]
               and value == int.from_bytes(captured[2 * index:2 * index + 2], 'little'),
               'runtime RAM source changed or MCU store differs from its captured halfword')
        self._runtime_source, self._runtime_frame_sp = captured, sp
        self.registers[address] = value
        self._runtime_index = index + 1
        self._runtime_writes += 1
        if self._runtime_index == RUNTIME_WORD_COUNT:
            self._runtime_calls += 1
            self._runtime_history.append(dict(sequence=self._runtime_calls, source=RUNTIME_SOURCE,
                destination=RUNTIME_DESTINATION, writes=RUNTIME_WORD_COUNT, frame_sp=sp,
                captured_sha256_le16=hashlib.sha256(captured).hexdigest()))
        return True

    def read_override(self, address, width):
        if not self._known(address):
            return None
        raise Trap('Unsupported OT208 native DSP bridge read: '
                   f'address={address!r}, width={width!r}; DSP read outputs are UNKNOWN')

    def snapshot(self):
        self._initialize_runtime_parameters()
        stored = b''.join(struct.pack('<H', self.registers[DESTINATION + 2 * index])
                           for index in range(self.index))
        ram_copies = []
        for (name, source, destination, _), count, data in zip(RAM_COPIES, self._ram_indices, self._ram_sources):
            ram_copies.append(dict(name=name, source=source, destination=destination, writes=count,
                expected_writes=RAM_WORD_COUNT, complete=count == RAM_WORD_COUNT,
                captured_sha256_le16=hashlib.sha256(data[:count * 2] if data is not None else b'').hexdigest()))
        rom_copies = []
        for (name, source, destination, expected_count, _), count, values in zip(
                ROM_COPIES, self._rom_indices, self._rom_values):
            captured = struct.pack(f'<{count}H', *values[:count])
            rom_copies.append(dict(name=name, source=source, destination=destination, writes=count,
                expected_writes=expected_count, complete=count == expected_count,
                mapping=('STRONG INFERENCE: family IDMA2_DM1 bank' if destination == 0x68216A80
                         else 'STRONG INFERENCE: family IDMA2_PM0 bank'),
                captured_sha256_le16=hashlib.sha256(captured).hexdigest()))
        late_copies = []
        for (name, source, destination, expected_count, _), count, data in zip(
                LATE_RAM_COPIES, self._late_indices, self._late_sources):
            late_copies.append(dict(name=name, source=source, destination=destination, writes=count,
                expected_writes=expected_count, complete=count == expected_count,
                captured_sha256_le16=hashlib.sha256(data[:count * 2] if data is not None else b'').hexdigest()))
        # The original first-copy proof keys remain stable for the separate
        # guarded DP_DEBUG_ASSERT_CTRL RMW, even after later native copies.
        return dict(policy='EMULATOR POLICY: ordered MCU-authored DSP bridge copy capture',
                    firmware_sha256=UNLOCKED_SHA256, source=SOURCE, destination=DESTINATION,
                    writes=self.index, expected_writes=WORD_COUNT, complete=self.index == WORD_COUNT,
                    captured_sha256_le16=hashlib.sha256(stored).hexdigest(),
                    ram_copies=ram_copies, ram_copies_complete=all(n == RAM_WORD_COUNT for n in self._ram_indices),
                    rom_copies=rom_copies, rom_copies_complete=all(n == entry[3] for n, entry
                                                              in zip(self._rom_indices, ROM_COPIES)),
                    late_ram_copies=late_copies, late_ram_copies_complete=all(n == entry[3] for n, entry
                                                                         in zip(self._late_indices, LATE_RAM_COPIES)),
                    total_writes=self.index + sum(self._ram_indices) + sum(self._rom_indices) + sum(self._late_indices),
                    runtime_parameter_writes=self._runtime_writes,
                    all_captured_writes=(self.index + sum(self._ram_indices) + sum(self._rom_indices)
                                         + sum(self._late_indices) + self._runtime_writes),
                    runtime_parameters=dict(enabled=self._runtime_parameters_enabled, source=RUNTIME_SOURCE,
                        destination=RUNTIME_DESTINATION, writes=self._runtime_index, expected_writes=RUNTIME_WORD_COUNT,
                        complete=self._runtime_index == RUNTIME_WORD_COUNT, completed_copies=self._runtime_calls,
                        frame_sp=self._runtime_frame_sp,
                        captured_sha256_le16=hashlib.sha256(self._runtime_source[:self._runtime_index * 2]
                            if self._runtime_source is not None else b'').hexdigest(),
                        recent_copies=[dict(copy) for copy in self._runtime_history]),
                    mapping='STRONG INFERENCE: family IDMA2_PM0 bank',
                    mapping_scope='initial31-word copy; later ROM copy mappings are per stage',
                    physical_dsp_execution='UNKNOWN; not implemented',
                    reads_acknowledgements_and_results='unsupported')

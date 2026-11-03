"""The observed MCU-authored audio parameter request; no audio/DSP response."""
import hashlib
import struct

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


DESTINATION = 0x580002A4
HEADER_PC, DATA_PC = 0x080D9FC0, 0x080D9FCC
LENGTH_TABLE, PARAMETER_TABLE = 0x082370C8, 0x082370D4


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 native DSP audio configuration: ' + detail)


class DSPAudioConfiguration:
    def __init__(self, firmware_data, *, memory_read, bootstrap_snapshot):
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('DSP audio configuration requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('DSP audio configuration unlocked image identity mismatch')
        if not callable(memory_read) or not callable(bootstrap_snapshot):
            raise ValueError('DSP audio configuration requires ordinary memory and bootstrap callbacks')
        self._read, self._bootstrap_snapshot = memory_read, bootstrap_snapshot
        self.length = self._image[LENGTH_TABLE - 0x08000000]
        if self.length != 17:
            raise ValueError('DSP audio configuration external index0 layout mismatch')
        self._values = (2, *struct.unpack_from('<17H', self._image, PARAMETER_TABLE - 0x08000000))
        self._end = DESTINATION + 2 * len(self._values)
        self._frame_sp = None
        self.index = 0
        self.registers = {}

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0x08000000, 0x08400000), (0x40000000, 0x4000A000))), 'source is not bounded ordinary ROM/SRAM')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary memory capture is incomplete')
        return bytes(data)

    def _unchanged(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native helper, caller or source parameters changed')

    def _known(self, address):
        return type(address) is int and DESTINATION <= address < self._end

    @staticmethod
    def _width(address, width):
        _guard(type(width) is int and width == 2 and not address & 1,
               'audio parameter access is not an aligned halfword')

    def write_override(self, address, width, value, *, pc, sp=None, r2=None, r3=None):
        if not self._known(address):
            return False
        self._width(address, width)
        _guard(self.index < len(self._values), 'repeated parameter request is unsupported')
        expected_pc = HEADER_PC if self.index == 0 else DATA_PC
        _guard(pc == expected_pc and address == DESTINATION + 2 * self.index
               and type(value) is int and value == self._values[self.index],
               'ordered external audio parameter write mismatch')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 8 <= 0x4000A000,
               'native helper stack is outside bounded SRAM')
        _guard(type(r2) is int and r2 == self.length and type(r3) is int
               and r3 == PARAMETER_TABLE + 2 * self.index,
               'native index0 length or source pointer changed')
        if self.index == 0:
            state = self._bootstrap_snapshot()
            expected = dict(firmware_sha256=UNLOCKED_SHA256, complete=True, writes=12,
                            parent_configuration_complete=True, parent_writes=18, parent_rmw_reads=3)
            _guard(isinstance(state, dict) and all(type(state.get(key)) is type(v) and state[key] == v
                                                  for key, v in expected.items()),
                   'completed native DSP bootstrap configuration is required')
            self._unchanged(0x080D9FA8, 0x34)
            self._unchanged(0x081850E4, 0x1C)
            _guard(int.from_bytes(self._ordinary(sp + 4, 4), 'little') == 0x08185101,
                   'audio helper belongs to an unsupported caller')
            self._unchanged(LENGTH_TABLE, 1)
            self._unchanged(PARAMETER_TABLE, 34)
        else:
            _guard(sp == self._frame_sp, 'native parameter frame changed')
            self._unchanged(PARAMETER_TABLE + 2 * (self.index - 1), 2)
        self._unchanged(pc, 2)
        self._frame_sp = sp
        self.registers[address] = value
        self.index += 1
        return True

    def read_override(self, address, width):
        if not self._known(address):
            return None
        self._width(address, width)
        _guard(address in self.registers, 'audio parameter has no prior MCU-authored value')
        return self.registers[address]

    def readiness_snapshot(self):
        """Fresh request counts used by the handoff, without parameter hashing."""
        return dict(firmware_sha256=UNLOCKED_SHA256, writes=self.index,
                    expected_writes=len(self._values), complete=self.index == len(self._values),
                    native_index=0 if self.index else None)

    def snapshot(self):
        stored = b''.join(struct.pack('<H', self.registers[DESTINATION + 2 * index])
                           for index in range(self.index))
        return dict(policy='EMULATOR POLICY: exact MCU-authored DSP audio parameter request retention',
                    firmware_sha256=UNLOCKED_SHA256, writes=self.index, expected_writes=len(self._values),
                    complete=self.index == len(self._values), native_index=0 if self.index else None,
                    parameter_sha256=hashlib.sha256(stored).hexdigest(),
                    physical_audio_and_dsp_execution='UNKNOWN; not implemented',
                    acknowledgements_and_audio_results='unsupported')

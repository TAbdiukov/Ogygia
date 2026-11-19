"""Capture the observed MED caller's two MCU-authored audio coefficient blocks.

This is a digital output contract. No DSP execution, readback, status, result,
acknowledgement or physical audio response is modeled.
"""
import hashlib
import struct
from collections import deque
from collections.abc import Mapping

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


WORD_COUNT = 45
SOURCES = (0x0006248E, 0x000626AA)
DESTINATIONS = (0x68107E94, 0x68107EEE)
STORE_PCS = (0x081854FC, 0x08185512)
CODE_WINDOWS = ((0x081854DC, 0x68), (0x0819CD18, 8), (0x0810BCD8, 0x48),
                (0x081B6E44, 0x3C), (0x0810B918, 0x58))
SAVED_RETURNS = ((0x0C, 0x0819CD1F), (0x14, 0x0810BD09),
                 (0x24, 0x081B6E7B), (0x2C, 0x0810B965), (0x4C, 0x0813CE6D))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 runtime DSP audio copy: ' + detail)


class DSPRuntimeAudioCopy:
    def __init__(self, firmware_data, *, memory_read, bridge_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Runtime DSP audio-copy enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Runtime DSP audio copy requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Runtime DSP audio-copy unlocked image identity mismatch')
        if not callable(memory_read) or not callable(bridge_snapshot):
            raise ValueError('Runtime DSP audio copy requires ordinary memory and bridge-state callbacks')
        self.enabled, self._read, self._bridge = enabled, memory_read, bridge_snapshot
        self._current_writes = self.total_writes = self.completed_copies = 0
        self._sources = self._sp = self._frame = self._bridge_proof = None
        self._history = deque(maxlen=16)
        self.registers = {}
        self._profile_copy = None
        self._profile_copies = None

    @staticmethod
    def _stage(address):
        if type(address) is int:
            for stage, destination in enumerate(DESTINATIONS):
                if destination <= address < destination + WORD_COUNT * 2:
                    return stage
        return None

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is not bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary memory capture is incomplete')
        return bytes(data)

    def _unchanged(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native helper, caller or literal pool changed')

    def _prior_bridge(self):
        state = self._bridge()
        expected = dict(firmware_sha256=UNLOCKED_SHA256, complete=True, writes=31,
            expected_writes=31, total_writes=300, ram_copies_complete=True,
            rom_copies_complete=True, late_ram_copies_complete=True)
        _guard(isinstance(state, Mapping) and all(type(state.get(key)) is type(value) and state[key] == value
            for key, value in expected.items()), 'all300 guarded initial bridge stores are required')
        runtime = state.get('runtime_parameters')
        _guard(isinstance(runtime, Mapping) and all(type(runtime.get(key)) is type(value) and runtime[key] == value
            for key, value in dict(enabled=True, complete=True, writes=12, expected_writes=12,
                source=0x45C14, destination=0x68217F2C).items()),
            'the separate native runtime12 output copy must already be complete')
        count = runtime.get('completed_copies')
        _guard(type(count) is int and count > 0
            and type(state.get('runtime_parameter_writes')) is int and state['runtime_parameter_writes'] == 12 * count,
            'runtime12 completion metadata is inconsistent')
        return dict(initial_total=300, runtime12_copies=count, runtime12_writes=12 * count)

    def read_override(self, address, width):
        if not self.enabled or self._stage(address) is None:
            return None
        raise Trap(f'Unsupported OT208 runtime DSP audio bridge read: address={address!r}, '
                   f'width={width!r}; DSP read outputs are UNKNOWN')

    def write_override(self, address, width, value, *, pc, sp=None, r0=None, r1=None, r2=None, r3=None):
        stage = self._stage(address)
        if not self.enabled or stage is None:
            return False
        # Preserve the original bootstrap owner. It still validates every
        # initial source word, count, frame and saved caller before accepting.
        if type(pc) is int and pc == STORE_PCS[stage] and type(r1) is int:
            if ((stage == 0 and r1 == 0xEFCA)
                    or (stage == 1 and 0xEFCC <= r1 <= 0xF024 and not r1 & 1)):
                return False
        from . import dsp_audio_profile_copy as profile
        if profile.candidate(self, stage, r0, r1):
            return profile.write(self, address, width, value, pc=pc, sp=sp,
                                 r0=r0, r1=r1, r2=r2, r3=r3)
        _guard(type(width) is int and width == 2 and not address & 1,
               'only aligned native halfword stores are supported')
        current = self._current_writes if self._current_writes < 2 * WORD_COUNT else 0
        index = current % WORD_COUNT
        _guard(stage == current // WORD_COUNT and type(pc) is int and pc == STORE_PCS[stage]
            and address == DESTINATIONS[stage] + 2 * index
            and type(value) is int and 0 <= value <= 0xFFFF,
            'ordered two-stage native store mismatch')
        expected = ((SOURCES[0] + 2 * (index + 1), SOURCES[1], index, address) if stage == 0 else
                    (index, SOURCES[1] + 2 * (index + 1), address, value))
        _guard(all(type(actual) is int and actual == target for actual, target in zip((r0, r1, r2, r3), expected)),
               'native source/count/destination register changed')
        _guard(type(sp) is int and not sp & 3 and any(start <= sp < sp + 0x50 <= end for start, end in (
            (0, 0x100000), (0x40000000, 0x4000A000))), 'native caller frame is outside bounded RAM')
        frame = self._ordinary(sp, 0x50)
        _guard(all(int.from_bytes(frame[offset:offset + 4], 'little') == saved for offset, saved in SAVED_RETURNS),
               'unsupported native MED caller chain')
        _guard(frame[0:12] == bytes(12) and int.from_bytes(frame[0x10:0x14], 'little') == 0x8330,
               'only the observed input/output index0 caller context is supported')
        _guard(self._ordinary(0x8330, 4) == struct.pack('<I', 0x62374)
            and self._ordinary(0x45BA8, 1) == b'\1' and self._ordinary(0x45C00, 1) == b'\0',
            'native coefficient source base or helper admission flags changed')
        for window in CODE_WINDOWS:
            self._unchanged(*window)
        bridge_proof = self._prior_bridge()
        if current == 0:
            sources = tuple(self._ordinary(source, WORD_COUNT * 2) for source in SOURCES)
        else:
            _guard(sp == self._sp and frame == self._frame and bridge_proof == self._bridge_proof,
                   'native caller frame or earlier output proof changed during the pair')
            sources = self._sources
        _guard(sources is not None and self._ordinary(SOURCES[stage] + 2 * index, 2)
            == sources[stage][2 * index:2 * index + 2]
            and value == int.from_bytes(sources[stage][2 * index:2 * index + 2], 'little'),
            'captured MCU source changed or actual bus value differs')
        self._sources, self._sp, self._frame, self._bridge_proof = sources, sp, frame, bridge_proof
        self.registers[address] = value
        self._current_writes, self.total_writes = current + 1, self.total_writes + 1
        if self._current_writes == 2 * WORD_COUNT:
            self.completed_copies += 1
            self._history.append(dict(sequence=self.completed_copies, frame_sp=sp,
                source_sha256_le16=[hashlib.sha256(data).hexdigest() for data in sources]))
        return True

    def retained_profile_snapshot(self):
        """Explicit historical bootstrap/first-profile source for retained VLB."""
        result = dict(policy='EMULATOR POLICY: ordered native MED MCU-authored audio coefficient output capture',
            enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256, sources=list(SOURCES),
            destinations=list(DESTINATIONS), words_per_stage=WORD_COUNT,
            writes=self._current_writes, expected_writes=2 * WORD_COUNT,
            complete=self._current_writes == 2 * WORD_COUNT, completed_copies=self.completed_copies,
            total_writes=self.total_writes, frame_sp=self._sp,
            captured_sha256_le16=None if self._sources is None else [hashlib.sha256(data).hexdigest() for data in self._sources],
            recent_copies=[dict(record, source_sha256_le16=list(record['source_sha256_le16'])) for record in self._history],
            source_scope='CONFIRMED native index0 sources; values always captured from current ordinary RAM',
            mapping='STRONG INFERENCE: related-family IDMA2_PM0 bank',
            physical_dsp_execution='UNKNOWN; not implemented',
            reads_acknowledgements_and_results='unsupported',
            initial_bridge_proof='retained by its separate owner; never reset or overwritten here')
        if self._profile_copy is not None:
            from .dsp_audio_profile_copy import snapshot
            result.update(profile_copy=snapshot(self), current_total_writes=self.total_writes+len(self._profile_copy['stores']))
            selection = result['profile_copy']['native_selection']
            result['source_scope'] = f'retained initial index0 copy; current observed index{selection} stores overlay authored words'
        return result

    def snapshot(self):
        result = self.retained_profile_snapshot()
        if self._profile_copies is not None:
            from copy import deepcopy
            from .dsp_audio_copy_ledger import snapshots
            records = snapshots(self)
            result['subsequent_profile_copies'] = records
            result['current_profile_copy'] = deepcopy(records[-1])
            result['current_total_writes'] += sum(len(record['stores']) for record in self._profile_copies)
            selection = records[-1]['native_selection']
            result['source_scope'] = (f'retained bootstrap and first profile; current observed profile{selection} '
                'stores overlay the complete append-only native output ledger')
        return result

    def authored_word(self, address):
        """Current observed MCU output only; never a physical DSP readback."""
        return self.registers.get(address) if type(address) is int else None

    def authored_words(self):
        return dict(self.registers)

    def validate_profile_copy(self):
        from .dsp_audio_profile_copy import validate
        validate(self)

"""Approved virtual encoding for native-created unlocked NVRAM records.

This is an emulator-owned storage format, never the physical Security Engine
algorithm. Exact native caller provenance and every input word are checked.
The firmware still performs output stores, record checksums and file I/O.
"""
from phoneemu.errors import Trap

from .security import SecurityEngine
from .provisioning import ProvidedClearSecurityEngine, UNLOCKED_SHA256
from .nvram_codec import VirtualNvramCodec


class VirtualNvramSecurityEngine(ProvidedClearSecurityEngine):
    def __init__(self, firmware_data):
        super().__init__(firmware_data)
        self.nvram_codec = VirtualNvramCodec(firmware_sha256=UNLOCKED_SHA256)
        self.nvram_operation = None
        self.nvram_phase = 'idle'
        self.nvram_output_words = 0
        self.nvram_trailing_writes = 0
        self.nvram_expected_trailer = 0
        self.nvram_seed = None
        self.nvram_direction = None

    def begin_native_call(self, fields, *, source_bytes=None, provenance=None):
        if self._phase == 'unarmed':
            return super().begin_native_call(fields)
        self._guard(self._phase == 'complete' and self.nvram_operation is None
                    and self.pending_source is None, 'NVRAM operation overlaps an incomplete call')
        operation = self.nvram_codec.begin_native_call(fields, source_bytes,
                                                       provenance=provenance)
        self.nvram_operation = operation
        self.nvram_phase = 'control'
        self.nvram_output_words = self.nvram_trailing_writes = 0
        self.nvram_expected_trailer = fields['trailing_source_only_zeros']
        self.nvram_seed = fields['seed']
        self.nvram_direction = fields['direction_selector']

    def _nvram_guard(self, condition, detail):
        if not condition:
            raise Trap('Unsupported OT208 virtual NVRAM transport: ' + detail)

    def write(self, address, width, value):
        if self.nvram_operation is None:
            return super().write(address, width, value)
        offset = self._access(address, width, 'write', value)
        if offset == 0xC0:
            self._nvram_guard(self.nvram_phase == 'control' and value == 0xC0E,
                              'expected native mode14 control')
            SecurityEngine.write(self, address, width, value)
            self.nvram_phase = 'seed'
        elif offset == 0xC8:
            self._nvram_guard(self.nvram_phase == 'seed' and value == self.nvram_seed,
                              'expected declared seed exactly once')
            SecurityEngine.write(self, address, width, value)
            self.nvram_phase = 'pairs'
        elif offset == 0xC4:
            if self.nvram_phase == 'trailer':
                self._nvram_guard(value == 0 and self.pending_source is None
                                  and self.nvram_trailing_writes < self.nvram_expected_trailer,
                                  'expected only the native source-zero trailer')
                self.source_writes += 1
                self.nvram_trailing_writes += 1
                if self.nvram_trailing_writes == self.nvram_expected_trailer:
                    self._complete_nvram()
                return
            start = self.nvram_output_words * 4
            self._nvram_guard(self.nvram_phase == 'pairs'
                              and start < len(self.nvram_operation.input_bytes),
                              'source outside declared record')
            expected = int.from_bytes(self.nvram_operation.input_bytes[start:start + 4], 'little')
            self._nvram_guard(value == expected, 'ordered native record source mismatch')
            SecurityEngine.write(self, address, width, value)
        else:
            self._nvram_guard(False, 'write outside supported control/seed/source ports')

    def read(self, address, width):
        if self.nvram_operation is None:
            return super().read(address, width)
        offset = self._access(address, width, 'read')
        if offset == 0xC0:
            return SecurityEngine.read(self, address, width)
        expected_port = 0xCC if self.nvram_direction == 1 else 0xD0
        self._nvram_guard(offset == expected_port and self.nvram_phase == 'pairs'
                          and self.pending_source is not None,
                          'expected one matching output per source word')
        self._nvram_guard(self.control == 0xC0E and self.seed == self.nvram_seed,
                          'declared virtual record state changed')
        start = self.nvram_output_words * 4
        value = int.from_bytes(self.nvram_operation.output_bytes[start:start + 4], 'little')
        self.pending_source = None
        self.output_reads += 1
        self.nvram_output_words += 1
        if self.nvram_output_words * 4 == len(self.nvram_operation.output_bytes):
            if self.nvram_expected_trailer:
                self.nvram_phase = 'trailer'
            else:
                self._complete_nvram()
        return value

    def _complete_nvram(self):
        self.nvram_codec.complete(self.nvram_operation,
                                  output_words=self.nvram_output_words,
                                  trailing_source_writes=self.nvram_trailing_writes)
        self.nvram_operation = None
        self.nvram_phase = 'idle'
        self.replay_seed_armed = False

    def snapshot(self):
        result = super().snapshot()
        result.update(policy='EMULATOR POLICY: exact clear SECRO plus virtual native-created NVRAM encoding; hardware cipher UNKNOWN',
                      virtual_nvram=dict(phase=self.nvram_phase,
                                         output_words=self.nvram_output_words,
                                         trailing_source_writes=self.nvram_trailing_writes,
                                         active_operation=(self.nvram_operation.summary()
                                                           if self.nvram_operation is not None else None),
                                         codec=self.nvram_codec.snapshot()))
        return result

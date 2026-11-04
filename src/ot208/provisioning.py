"""Explicit virtual provisioning of the unlocked package's external SECRO.

This supplies known provisioning bytes, not calculated cipher responses. The
native wrapper and its guest stores execute unchanged. A single exact native
operation can consume this policy; all other enabled cipher outputs stay strict.
"""
import hashlib

from phoneemu.errors import Trap
from .hle_access import require_hle_access
from .security import SecurityEngine
from .variant import UNLOCKED_VARIANT


UNLOCKED_SHA256 = '4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb'
SECRO_SHA256 = '68d4728015be70a0c9266cf45a8c3f48edab0210778ee570c3d74b78171340b0'
SECRO_OFFSET = 0x3FA000
SECRO_LENGTH = 0x808
SECRO_SEED = 0xFEDCBA98
SECRO_SOURCE = 0x083FA000
SECRO_DESTINATION = 0x1E5A8
NATIVE_PC = 0x080D685C


def create_security_engine(profile, firmware_data):
    """Keep strict/replay behavior unless provisioning is explicitly selected."""
    if profile.secro_policy == 'provided-clear':
        if (profile.variant != UNLOCKED_VARIANT or profile.mode != 'ui-first'
                or not profile.security_engine or profile.security_replay is not None):
            raise ValueError('provided-clear SECRO requires the explicit unlocked ui-first profile without replay')
        if profile.nvram_policy == 'virtual':
            from .nvram_security import VirtualNvramSecurityEngine
            return VirtualNvramSecurityEngine(firmware_data)
        return ProvidedClearSecurityEngine(firmware_data)
    if profile.secro_policy != 'strict':
        raise ValueError('Unknown SECRO provisioning policy')
    return SecurityEngine(mode=profile.mode, firmware_data=firmware_data,
                          replay_manifest=profile.security_replay)


class ProvidedClearSecurityEngine(SecurityEngine):
    """One native read of the known external provisioning file, explicitly HLE."""
    def __init__(self, firmware_data):
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('provided-clear SECRO requires the verified external image buffer')
        firmware_data = bytes(firmware_data)
        if len(firmware_data) != 0x400000 or hashlib.sha256(firmware_data).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('provided-clear SECRO unlocked image identity mismatch')
        payload = firmware_data[SECRO_OFFSET:SECRO_OFFSET + SECRO_LENGTH]
        if len(payload) != SECRO_LENGTH or hashlib.sha256(payload).hexdigest() != SECRO_SHA256:
            raise ValueError('provided-clear SECRO provisioning input identity mismatch')
        super().__init__(mode='ui-first')
        self._provisioned_bytes = payload  # Copied only from this runtime input.
        self._phase = 'unarmed'
        self.provisioned_words = 0
        self.completed_provisioning = 0

    def _guard(self, condition, detail):
        if not condition:
            raise Trap('Unsupported OT208 provided-clear SECRO: ' + detail)

    def begin_native_call(self, fields):
        """Arm from the fingerprint-checked pre-prologue observer metadata.

        The observer validates ordinary-memory extents and the actual wrapper
        fingerprint before this method is called. This method validates the
        declared operation; every subsequent BSRC word is independently checked.
        """
        self._guard(self._phase == 'unarmed' and self.pending_source is None
                    and not self.completed_provisioning, 'operation is already armed or consumed')
        self._guard(isinstance(fields, dict), 'native metadata is missing')
        require_hle_access('provided-clear-secro', fields.get('lr'))
        expected = dict(pc=NATIVE_PC, direction_selector=0,
                        operation='decrypt', source=SECRO_SOURCE, length=SECRO_LENGTH,
                        destination=SECRO_DESTINATION, seed=SECRO_SEED,
                        mode_word=14, mode=14, control_before=0xC00, predicted_control=0xC0E,
                        source_file_offset=SECRO_OFFSET, expected_output_words=SECRO_LENGTH // 4,
                        trailing_source_only_zeros=0, live_source_sha256=SECRO_SHA256,
                        image_source_sha256=SECRO_SHA256, status='attempted')
        for key, value in expected.items():
            self._guard(type(fields.get(key)) is type(value) and fields[key] == value,
                        'native metadata mismatch: ' + key)
        self._guard(fields.get('errors') == [] and fields.get('word_aligned') is True
                    and fields.get('source_destination_overlap') is False,
                    'native ordinary-memory validation failed')
        for key in ('seed_pointer', 'sp'):
            value = fields.get(key)
            self._guard(type(value) is int and 0 <= value <= 0xFFFFFFFC and not value & 3,
                        'native pointer mismatch: ' + key)
        arguments = fields.get('arguments')
        self._guard(type(arguments) is list and all(type(value) is int for value in arguments)
                    and arguments == [0, SECRO_SOURCE, SECRO_LENGTH, fields['seed_pointer']],
                    'native argument register mismatch')
        counts = dict(seed_writes=self.seed_writes, source_writes=self.source_writes,
                      output_reads=self.output_reads)
        recorded_counts = fields.get('engine_counts_at_entry')
        self._guard(type(recorded_counts) is dict
                    and all(type(value) is int for value in recorded_counts.values())
                    and counts == dict(seed_writes=0, source_writes=0, output_reads=0)
                    and recorded_counts == counts and self.control == 0xC00,
                    'engine state disagrees with first native provisioning call')
        self._phase = 'control'

    def write(self, address, width, value):
        offset = self._access(address, width, 'write', value)
        if self._phase in ('unarmed', 'complete'):
            return super().write(address, width, value)
        if offset == 0xC0:
            self._guard(self._phase == 'control' and value == 0xC0E,
                        'expected the native enabled mode14 control store')
            super().write(address, width, value)
            self._phase = 'seed'
        elif offset == 0xC8:
            self._guard(self._phase == 'seed' and value == SECRO_SEED,
                        'expected the native provisioning seed once')
            super().write(address, width, value)
            self._phase = 'pairs'
        elif offset == 0xC4:
            self._guard(self._phase == 'pairs' and self.provisioned_words < SECRO_LENGTH // 4,
                        'source outside the one declared operation')
            start = self.provisioned_words * 4
            expected = int.from_bytes(self._provisioned_bytes[start:start + 4], 'little')
            self._guard(value == expected, 'ordered provisioning source mismatch')
            super().write(address, width, value)
        else:
            super().write(address, width, value)

    def read(self, address, width):
        offset = self._access(address, width, 'read')
        if offset == 0xC0 or self._phase in ('unarmed', 'complete'):
            return super().read(address, width)
        self._guard(offset == 0xD0 and self._phase == 'pairs' and self.pending_source is not None,
                    'expected one decrypt read per ordered source word')
        self._guard(self.control == 0xC0E and self.seed == SECRO_SEED,
                    'enabled mode14 state changed during provisioning')
        start = self.provisioned_words * 4
        value = int.from_bytes(self._provisioned_bytes[start:start + 4], 'little')
        self.pending_source = None
        self.output_reads += 1
        self.provisioned_words += 1
        if self.provisioned_words == SECRO_LENGTH // 4:
            self._phase = 'complete'
            self.completed_provisioning = 1
            self.replay_seed_armed = False
        return value

    def snapshot(self):
        result = super().snapshot()
        result.update(policy='EMULATOR POLICY: supplied unlocked clear-SECRO provisioning; cipher UNKNOWN',
                      compatibility_not_authenticity=True,
                      provisioning=dict(policy='provided-clear', firmware_sha256=UNLOCKED_SHA256,
                                        input_sha256=SECRO_SHA256, output_sha256=SECRO_SHA256,
                                        source=SECRO_SOURCE, destination=SECRO_DESTINATION,
                                        length=SECRO_LENGTH, seed=SECRO_SEED, mode=14,
                                        phase=self._phase, words=self.provisioned_words,
                                        completed=self.completed_provisioning,
                                        native_cipher_output_authenticity='UNKNOWN'))
        return result

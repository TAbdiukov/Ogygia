"""Known MCU-authored SHERIF words after the guarded unlocked boot handoff.

STRONG INFERENCE: these conservative observed slices are software-defined
dual-port data RAM. Their full physical capacity and DSP behavior are UNKNOWN.
No reset data, DSP writes, acknowledgement, algorithm result or IRQ is supplied.
"""
from collections import deque
from collections.abc import Mapping
import hashlib
import struct
from types import MethodType

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .dsp_configuration import POST_TABLE_SHA256


# Half-open byte extents; final supported H16 starts are +28C and +502.
DATA_SLICES = ((0x50000010, 0x5000028E), (0x58000010, 0x58000504))
# Keep the current peer's command and largest staging/trailer extent separate.
RESERVED_SLICES = ((0x5000008A, 0x500000FE),)
DEBUG_ASSERT_WORD, DEBUG_ASSERT_STORE_PC = 0x580004F8, 0x0818514E
AUDIO_PAR_WORD, AUDIO_PAR_STORE_PC = 0x5800021E, 0x08185526
BIT0_CONTROL_WORD, BIT0_CONTROL_STORE_PC = 0x5800037A, 0x080ED03C
AUDIO_CTRL2_WORD, AUDIO_CTRL2_CLEAR_PC = 0x5800037E, 0x080D985C
VOICE_LIMITER_WORD, VOICE_LIMITER_STORE_PC = 0x580003B6, 0x080D91AA
PARTIAL_ECHO_STORES = {
    DEBUG_ASSERT_WORD: (DEBUG_ASSERT_STORE_PC, 4, 'debug-control'),
    AUDIO_PAR_WORD: (AUDIO_PAR_STORE_PC, 3, 'audio-parameter'),
    BIT0_CONTROL_WORD: (BIT0_CONTROL_STORE_PC, 1, 'native-bit0-control'),
    VOICE_LIMITER_WORD: (VOICE_LIMITER_STORE_PC, 1, 'native-voice-limiter-control'),
}


# The native frame-table writer at 080EA978 clears and repopulates these
# paired eight-halfword tables independently of MED playback programming.
FRAME_TABLE_WORDS = frozenset((*range(0x50000210, 0x50000220, 2), *range(0x580000B2, 0x580000C2, 2)))


def audio_map_digest(words):
    data = b''.join(struct.pack('<IH', a, v) for a, v in sorted(words.items()) if a not in FRAME_TABLE_WORDS)
    return hashlib.sha256(data).hexdigest()


class KnownMCUSherif:
    def __init__(self, firmware_data, *, enabled=False, peer_snapshot,
                 configuration_snapshot, audio_snapshot, opaque_snapshot,
                 peer_words, configuration_words, audio_words):
        if type(enabled) is not bool:
            raise ValueError('Known MCU SHERIF enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Known MCU SHERIF requires the external unlocked image')
        image = bytes(firmware_data)
        if len(image) != 0x400000 or hashlib.sha256(image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Known MCU SHERIF unlocked image identity mismatch')
        callbacks = (peer_snapshot, configuration_snapshot, audio_snapshot, opaque_snapshot,
                     peer_words, configuration_words, audio_words)
        if any(not callable(callback) for callback in callbacks):
            raise ValueError('Known MCU SHERIF requires ordinary metadata and authored-word callbacks')
        self.enabled, self.active = enabled, False
        self._state_callbacks = (peer_snapshot, configuration_snapshot, audio_snapshot, opaque_snapshot)
        self._word_callbacks = (('peer', peer_words), ('configuration', configuration_words), ('audio', audio_words))
        self._words = {}
        self.seed_sources = {}
        self.counts = dict(activation_attempts=0, readiness_checks=0, not_ready=0,
                           activations=0, reads=0, writes=0, rejected=0, uninitialized_reads=0)
        self.last_readiness = None
        self.recent = deque(maxlen=64)
        self.initialize_known_masks()

    def initialize_known_masks(self):
        """Upgrade the earlier full-word-only component without reseeding it."""
        if hasattr(self, '_known_masks'):
            raise ValueError('SHERIF known masks are already initialized')
        self._known_masks = {address: 0xFFFF for address in self._words}
        for name in ('partial_updates', 'partial_read_rejections', 'partial_overwrites'):
            self.counts[name] = 0

    @staticmethod
    def owns(address):
        return (type(address) is int
                and any(start <= address < end for start, end in DATA_SLICES)
                and not any(start <= address < end for start, end in RESERVED_SLICES))

    @property
    def known_words(self):
        """A copy for diagnostics; it cannot mutate the authoritative storage."""
        return {address: value for address, value in self._words.items()
                if self._known_masks.get(address) == 0xFFFF}

    def word_known_mask(self, address):
        """Report known bits without activating, consulting a source or reading data."""
        return self._known_masks.get(address, 0) if self.active and self.owns(address) else 0

    @staticmethod
    def _matches(state, expected):
        return isinstance(state, Mapping) and all(
            type(state.get(key)) is type(value) and state[key] == value
            for key, value in expected.items())

    def _ready(self):
        self.counts['readiness_checks'] += 1
        peer, configuration, audio, opaque = (callback() for callback in self._state_callbacks)
        peer_expected = dict(firmware_sha256=UNLOCKED_IMAGE_SHA256, phase='complete',
            completed_control_exchange=True, consumed_patch_records=44, chunk_ack_reads=3,
            post_ready_table_records=129, post_ready_table_applied=129,
            post_ready_table_complete=True, post_ready_table_sha256=POST_TABLE_SHA256)
        configuration_expected = dict(firmware_sha256=UNLOCKED_IMAGE_SHA256,
            writes=12, expected_writes=12, complete=True, parent_writes=18,
            parent_expected_writes=18, parent_rmw_reads=3, parent_configuration_complete=True)
        audio_expected = dict(firmware_sha256=UNLOCKED_IMAGE_SHA256,
            writes=18, expected_writes=18, complete=True, native_index=0)
        opaque_expected = dict(enabled=True, issued=True, sequence_pending=False,
                               discarded_register_verified=True)
        for label, state, expected in (('boot_peer', peer, peer_expected),
                ('native_configuration', configuration, configuration_expected),
                ('native_audio_request', audio, audio_expected),
                ('opaque_return_discard', opaque, opaque_expected)):
            if not self._matches(state, expected):
                self.last_readiness = label
                return False
        if (type(opaque.get('unknown_byte_mask')) is not int
                or not 0 <= opaque['unknown_byte_mask'] <= 3
                or opaque.get('unknown_range') != [0xBB428, 0xBB42A]):
            self.last_readiness = 'opaque_unknown_range_guard'
            return False
        self.last_readiness = 'verified_native_handoff'
        return True

    def _reject(self, detail, *, address=None, width=None):
        self.counts['rejected'] += 1
        self.recent.append(dict(operation='rejected', detail=detail, address=address, width=width))
        raise Trap('Unsupported OT208 known MCU SHERIF data: ' + detail)

    def try_activate(self):
        """Atomically seed the latest actual MCU stores exactly once."""
        if not self.enabled:
            return False
        if not self.active:
            self.counts['activation_attempts'] += 1
        if not self._ready():
            if self.active:
                self._reject('native handoff proof changed after activation: ' + self.last_readiness)
            self.counts['not_ready'] += 1
            return False
        if self.active:
            return True
        words, sources = {}, {}
        for name, callback in self._word_callbacks:
            source = callback()
            if not isinstance(source, Mapping):
                self._reject(name + ' MCU-authored seed is not a word mapping')
            accepted = excluded = overrides = 0
            for address, value in source.items():
                if (type(address) is not int or not 0 <= address <= 0xFFFFFFFE or address & 1
                        or type(value) is not int or not 0 <= value <= 0xFFFF):
                    self._reject(name + ' MCU-authored seed has an invalid aligned halfword')
                if not self.owns(address):
                    excluded += 1
                    continue
                overrides += address in words
                words[address] = value
                accepted += 1
            sources[name] = dict(accepted=accepted, excluded=excluded, overrides=overrides)
        # Later configuration/audio stores take precedence over the boot table.
        # No callback is consulted for word values again after this handoff.
        self._words, self.seed_sources = words, sources
        self._known_masks = {address: 0xFFFF for address in words}
        self.active = True
        self.counts['activations'] += 1
        self.recent.append(dict(operation='activated', known_words=len(words)))
        return True

    def _access(self, address, width):
        if type(width) is not int or width != 2 or address & 1:
            self._reject('data access is not an aligned exact halfword', address=address, width=width)

    def read_override(self, address, width):
        if not self.owns(address) or not self.try_activate():
            return None
        self._access(address, width)
        if address not in self._words:
            self.counts['uninitialized_reads'] += 1
            self._reject(f'data read has no prior MCU-authored value at {address:#010x}',
                         address=address, width=width)
        if self.word_known_mask(address) != 0xFFFF:
            self.counts['partial_read_rejections'] += 1
            self._reject(f'data read would consume unknown bits at {address:#010x}; '
                         f'known_mask={self.word_known_mask(address):#06x}', address=address, width=width)
        self.counts['reads'] += 1
        self.recent.append(dict(operation='read', address=address, width=width))
        return self._words[address]

    def write_override(self, address, width, value, *, pc=None):
        if not self.owns(address) or not self.try_activate():
            return False
        self._access(address, width)
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            self._reject('MCU store is not an unsigned halfword', address=address, width=width)
        if (address in PARTIAL_ECHO_STORES and pc == PARTIAL_ECHO_STORES[address][0]
                and self.word_known_mask(address) != 0xFFFF):
            self._reject('initial ' + PARTIAL_ECHO_STORES[address][2]
                         + ' echo requires the bounded partial-known policy',
                         address=address, width=width)
        if (address == AUDIO_CTRL2_WORD and pc == AUDIO_CTRL2_CLEAR_PC
                and self.word_known_mask(address) != 0xFFFF):
            self._reject('initial audio-control2 clear requires the bounded partial-known policy',
                         address=address, width=width)
        if 0 < self.word_known_mask(address) < 0xFFFF:
            self.counts['partial_overwrites'] += 1
        self._words[address] = value
        self._known_masks[address] = 0xFFFF
        self.counts['writes'] += 1
        self.recent.append(dict(operation='write', address=address, width=width, pc=pc))
        return True

    def record_debug_assert_update(self, value=4, *, pc=DEBUG_ASSERT_STORE_PC):
        """Record only the bit proved known by the separate exact native RMW guard.

        The supplied4 is an opaque representative of the other15 bits, not
        known data. Generic reads and seed-map access cannot consume it.
        """
        return self._record_partial_echo(DEBUG_ASSERT_WORD, value, pc, 'partial_debug_assert_update')

    def record_audio_par_update(self, value=3, *, pc=AUDIO_PAR_STORE_PC):
        """Record only OR3's known bits, after the separate native audio guard."""
        return self._record_partial_echo(AUDIO_PAR_WORD, value, pc, 'partial_audio_par_update')

    def record_bit0_control_update(self, value=1, *, pc=BIT0_CONTROL_STORE_PC):
        """Record only the native OR1 bit; the echoed high15 remain unknown."""
        return self._record_partial_echo(BIT0_CONTROL_WORD, value, pc, 'partial_bit0_control_update')

    def record_voice_limiter_bit0_set(self, value=1, *, pc=VOICE_LIMITER_STORE_PC,
                                    voice_request_sha256):
        """Publish only native OR1's known bit after the separate confinement proof."""
        if (type(voice_request_sha256) is not str or len(voice_request_sha256) != 64
                or any(c not in '0123456789abcdef' for c in voice_request_sha256)):
            self._reject('voice limiter update requires its native voice request identity')
        self._record_partial_echo(VOICE_LIMITER_WORD, value, pc, 'partial_voice_limiter_bit0_set')
        self.recent[-1]['voice_request_sha256'] = voice_request_sha256
        return True

    def record_bit0_control_clear(self, value=0, *, pc=BIT0_CONTROL_STORE_PC):
        """Retain native mode2's one cleared bit, never a fully known zero."""
        if (not self.active or not self.enabled or type(value)is not int or value!=0
                or type(pc)is not int or pc!=BIT0_CONTROL_STORE_PC):
            self._reject('bit0 clear requires the active exact native same-word store')
        self.try_activate()
        if BIT0_CONTROL_WORD in self._words or self.word_known_mask(BIT0_CONTROL_WORD):
            self._reject('bit0 clear requires its currently uninitialized source word')
        self._words[BIT0_CONTROL_WORD]=0
        self._known_masks[BIT0_CONTROL_WORD]=1
        self.counts['partial_updates']+=1
        self.recent.append(dict(operation='partial_bit0_control_clear',address=BIT0_CONTROL_WORD,
            width=2,pc=pc,known_mask=1,unknown_mask=0xFFFE))
        return True

    def record_audio_ctrl2_clear(self, value=0, *, pc=AUDIO_CTRL2_CLEAR_PC):
        """Retain only the two cleared bits; the echoed upper14 remain unknown.

        The separate exact native RMW owner proves register/flag disposal. Zero
        here is its stored representative, never a fully known DSP/reset word.
        """
        if (not self.active or not self.enabled or type(value) is not int or value != 0
                or type(pc) is not int or pc != AUDIO_CTRL2_CLEAR_PC):
            self._reject('audio-control2 partial clear requires the active exact native store')
        self.try_activate()
        if AUDIO_CTRL2_WORD in self._words or self.word_known_mask(AUDIO_CTRL2_WORD):
            self._reject('audio-control2 partial clear requires a currently uninitialized word')
        self._words[AUDIO_CTRL2_WORD] = 0
        self._known_masks[AUDIO_CTRL2_WORD] = 3
        self.counts['partial_updates'] += 1
        self.recent.append(dict(operation='partial_audio_ctrl2_clear', address=AUDIO_CTRL2_WORD,
                                width=2, pc=pc, known_mask=3, unknown_mask=0xFFFC))
        return True

    def record_second_audio_ctrl2_clear(self, value=0, *, pc=AUDIO_CTRL2_CLEAR_PC):
        """Append the separately guarded second clear without learning upper14.

        The first partial word and its earlier history are retained. The second
        owner's actual queue/caller/token proof is separate from this storage
        publication; generic reads and same-site stores remain diagnostic.
        """
        if (not self.active or not self.enabled or type(value) is not int or value != 0
                or type(pc) is not int or pc != AUDIO_CTRL2_CLEAR_PC):
            self._reject('second audio-control2 clear requires the active exact native store')
        self.try_activate()
        prior = self.counts.get('second_audio_ctrl2_clears', 0)
        if (type(prior) is not int or prior != 0
                or type(self._words.get(AUDIO_CTRL2_WORD)) is not int
                or self._words[AUDIO_CTRL2_WORD] != 0
                or self.word_known_mask(AUDIO_CTRL2_WORD) != 3):
            self._reject('second audio-control2 clear requires the intact first partial word and no replay')
        self.counts['partial_updates'] += 1
        self.counts['second_audio_ctrl2_clears'] = 1
        self.recent.append(dict(operation='second_partial_audio_ctrl2_clear', address=AUDIO_CTRL2_WORD,
                                width=2, pc=pc, known_mask=3, unknown_mask=0xFFFC))
        return True

    def record_audio_ctrl2_cycle_clear(self, value=0, *, pc=AUDIO_CTRL2_CLEAR_PC,
                                      cycle_serial, request_sha256):
        """Publish one proved subsequent same-word clear, preserving upper14.

        The native sequence owner proves the fresh request and confinement.
        This ledger only accepts its next serial; it never widens a read mask.
        """
        if (not self.active or not self.enabled or type(value) is not int or value != 0
                or type(pc) is not int or pc != AUDIO_CTRL2_CLEAR_PC
                or type(cycle_serial) is not int or cycle_serial < 4
                or type(request_sha256) is not str or len(request_sha256) != 64
                or any(c not in '0123456789abcdef' for c in request_sha256)):
            self._reject('audio-control2 cycle clear requires the exact native store and request identity')
        self.try_activate()
        previous = self.counts.get('audio_ctrl2_cycle_clears', 0)
        if (type(previous) is not int or previous != cycle_serial-4
                or type(self.counts.get('second_audio_ctrl2_clears')) is not int
                or self.counts['second_audio_ctrl2_clears'] != 1
                or type(self.counts.get('third_audio_ctrl2_clears')) is not int
                or self.counts['third_audio_ctrl2_clears'] != 1
                or type(self._words.get(AUDIO_CTRL2_WORD)) is not int
                or self._words[AUDIO_CTRL2_WORD] != 0
                or self.word_known_mask(AUDIO_CTRL2_WORD) != 3):
            self._reject('audio-control2 cycle requires intact earlier clears and an unused next serial')
        self.counts['partial_updates'] += 1
        self.counts['audio_ctrl2_cycle_clears'] = previous+1
        self.recent.append(dict(operation='cycle_partial_audio_ctrl2_clear',
            cycle_serial=cycle_serial, request_sha256=request_sha256,
            address=AUDIO_CTRL2_WORD, width=2, pc=pc, known_mask=3, unknown_mask=0xFFFC))
        return True

    def record_third_audio_ctrl2_clear(self, value=0, *, pc=AUDIO_CTRL2_CLEAR_PC):
        """Record only the third proved native clear; upper14 remain unknown."""
        if (not self.active or not self.enabled or type(value) is not int or value != 0
                or type(pc) is not int or pc != AUDIO_CTRL2_CLEAR_PC):
            self._reject('third audio-control2 clear requires the active exact native store')
        self.try_activate()
        if (type(self.counts.get('second_audio_ctrl2_clears')) is not int
                or self.counts['second_audio_ctrl2_clears'] != 1
                or type(self.counts.get('third_audio_ctrl2_clears', 0)) is not int
                or self.counts.get('third_audio_ctrl2_clears', 0) != 0
                or type(self._words.get(AUDIO_CTRL2_WORD)) is not int
                or self._words[AUDIO_CTRL2_WORD] != 0
                or self.word_known_mask(AUDIO_CTRL2_WORD) != 3):
            self._reject('third audio-control2 clear requires both old clears and no replay')
        self.counts['partial_updates'] += 1
        self.counts['third_audio_ctrl2_clears'] = 1
        self.recent.append(dict(operation='third_partial_audio_ctrl2_clear', address=AUDIO_CTRL2_WORD,
                                width=2, pc=pc, known_mask=3, unknown_mask=0xFFFC))
        return True

    def _record_partial_echo(self, address, value, pc, operation):
        expected_pc, mask, label = PARTIAL_ECHO_STORES[address]
        if (not self.active or not self.enabled or type(value) is not int or value != mask
                or type(pc) is not int or pc != expected_pc):
            self._reject(label + ' partial update requires the active exact native store')
        self.try_activate()  # Revalidate metadata; an active object is never reseeded.
        if address in self._words or self.word_known_mask(address):
            self._reject(label + ' partial update requires a currently uninitialized word')
        self._words[address] = mask
        self._known_masks[address] = mask
        self.counts['partial_updates'] += 1
        self.recent.append(dict(operation=operation, address=address,
                                width=2, pc=pc, known_mask=mask, unknown_mask=0xFFFF ^ mask))
        return True

    def snapshot(self, *, audio_scope=False):
        fully_known = self.known_words
        encoded = b''.join(struct.pack('<IH', address, value) for address, value in sorted(fully_known.items()))
        full_hash = hashlib.sha256(encoded).hexdigest()
        partial = {address: dict(representative=value, known_mask=self._known_masks[address],
                                unknown_mask=0xFFFF ^ self._known_masks[address])
                   for address, value in self._words.items() if self._known_masks[address] != 0xFFFF}
        state = dict(enabled=self.enabled, active=self.active, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='STRONG INFERENCE: bounded software-defined SHERIF data memory',
            physical_capacity='UNKNOWN; observed slices are not a physical capacity claim',
            data_slices=[list(extent) for extent in DATA_SLICES],
            reserved_slices=[list(extent) for extent in RESERVED_SLICES],
            counts=dict(self.counts), seed_sources={name: dict(value) for name, value in self.seed_sources.items()},
            known_word_count=len(fully_known), known_words_sha256=full_hash,
            full_known_words_sha256=full_hash, stored_word_count=len(self._words),
            partial_word_count=len(partial), partial_words=partial,
            last_readiness=self.last_readiness, recent=[dict(record) for record in self.recent],
            reset_values='not supplied; uninitialized reads are diagnostic',
            dsp_writes_acknowledgements_algorithm_results_and_irqs='not implemented',
            handoff='latest actual peer, configuration, audio stores; one authoritative map, no reseeding')
        if audio_scope:
            state['audio_map_sha256'] = audio_map_digest(fully_known)
        return state


_SHERIF_SNAPSHOT = KnownMCUSherif.snapshot


def live_write_authority(snapshot):
    """Read the current write cursor without building the full SHERIF map."""
    if (type(snapshot) is MethodType and snapshot.__func__ is _SHERIF_SNAPSHOT
            and type(snapshot.__self__) is KnownMCUSherif):
        owner = snapshot.__self__
        return dict(enabled=owner.enabled, active=owner.active, firmware_sha256=UNLOCKED_IMAGE_SHA256,
                    counts={'writes': owner.counts.get('writes')})
    return snapshot()

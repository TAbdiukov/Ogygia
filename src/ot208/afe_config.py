"""Exact passive AFE/MIXED startup configuration, never an audio engine.

Native unlocked D8D1A..D8D9A corroborates these halfword accesses. MT6223
Rev2.10 sections6.2 and9.2.6–7 document configuration/enable distinctions.
Operation, interface, analog-power and AGC starts remain diagnostic. EQ taps
are write-only. The analog revision register80500004 is deliberately unowned.
Optional exact VLB bit3 request retention supplies no physical readback.
"""
from phoneemu.errors import Trap
import hashlib

from .provisioning import UNLOCKED_SHA256


COEFFICIENTS = frozenset(range(0x80400040, 0x804000F4, 4))
WRITES = {
    0x80400000: (0,),                 # Voice operation/8kHz IRQs disabled.
    0x8040000C: (0x80, 0x81),         # Native redundant-digit/dither setup.
    0x80400014: (0,),                 # DAI/PCM/EDI interfaces disabled.
    0x80400018: (0,),                 # Native read/clear loopback modes.
    0x80400020: (0,),                 # Audio operation/IRQs disabled.
    0x80400024: (0, 0x100, 0x900, 0x93C),  # Dither/BYPASS10 plus native tone mute/ramp.
    0x80500100: (0x777, 0x1677),      # Native authored voice gain-control settings.
    0x80500104: (0x40, 0x4F, 0x8C0),  # Native bias setup and headset microphone routing.
    0x80500108: (0x84, 0xC4),         # Native voice configuration / resistor-string routing.
    0x8050010C: (0,),                 # Analog voice power-up disabled.
    0x80500110: (0,),                 # AGC operation disabled.
    0x80500200: (0x77, 0x44),         # Startup gains and native mode4 gain update.
    0x80500204: (0x1120, 0x1240),     # Latched stereo-audio / voice DAC buffer routing.
    0x80500208: (0,),                 # Analog audio power-up disabled.
    **{address: (0x7FFF,) if address == 0x80400040 else (0,) for address in COEFFICIENTS},
}
# MIXED+108 has a documented nonzero VIBOOT reset bit, whose precise reset
# halfword is not inferred here. Its native write84 precedes this model's reads.
# Reserved-zero readback and VLB's struck-out bit3 are passive emulator policy,
# not a claim that each complete physical reset word is documented as zero.
ZERO_RESETS = frozenset(WRITES) - COEFFICIENTS - {0x80500108}


class AFEConfiguration:
    def __init__(self, backing_dict, *, retain_iir_request=False):
        if not isinstance(backing_dict, dict):
            raise ValueError('AFE configuration requires a shared backing dictionary')
        if type(retain_iir_request) is not bool:
            raise ValueError('AFE IIR request retention enable must be boolean')
        self.backing = backing_dict
        self.retain_iir_request = retain_iir_request
        self.iir_request_count = 0
        self.iir_request_clears = 0
        self._voice_audio_off_clear = None
        self._game_exit_clear = None
        for address in ZERO_RESETS:
            self.backing.setdefault(address, 0)
        self.initialize_vlb_knowledge()

    def initialize_vlb_knowledge(self):
        """Upgrade an existing request latch without inventing its unknown bit."""
        if not hasattr(self, 'vlb_masked_sets'):
            self.vlb_masked_sets = 0
        if hasattr(self, '_vlb_unknown_mask'):
            return
        value = self.backing.get(0x80400018)
        self._vlb_unknown_mask = 8 if self.retain_iir_request and type(value) is int and value == 8 else 0
        self.vlb_masked_clears = 0
        self._vlb_partial_recorded = False

    def word_known_mask(self, address):
        """Knowledge metadata for VLB only; never a hardware register read."""
        return 0xFFFF ^ self._vlb_unknown_mask if type(address) is int and address == 0x80400018 else 0

    def record_vlb_masked_clear(self, *, value=0, pc=0x080D8D4E):
        """Record once after the bounded opaque echo, preserving unknown bit3."""
        if (not self.retain_iir_request or type(value) is not int or value != 0
                or type(pc) is not int or pc != 0x080D8D4E or self._vlb_partial_recorded
                or self._vlb_unknown_mask != 8 or type(self.backing.get(0x80400018)) is not int
                or self.backing.get(0x80400018) != 8):
            raise Trap('Unsupported OT208 AFE VLB partial echo provenance/value')
        self.backing[0x80400018] = 0  # Representative only; physical bit3 stays unknown.
        self._vlb_partial_recorded = True
        self.vlb_masked_clears += 1

    def record_vlb_masked_set(self, *, value=8, pc=0x08185530):
        """Capture the proved native OR8 request; physical bit3 stays unknown."""
        self.initialize_vlb_knowledge()
        if (not self.retain_iir_request or type(value) is not int or value != 8
                or type(pc) is not int or pc != 0x08185530 or self.vlb_masked_sets != 0
                or self._vlb_unknown_mask != 8 or not self._vlb_partial_recorded
                or self.vlb_masked_clears != 1 or self.iir_request_count != 1
                or self.iir_request_clears != 0 or type(self.backing.get(0x80400018)) is not int
                or self.backing.get(0x80400018) != 0):
            raise Trap('Unsupported OT208 AFE VLB masked-set provenance/value')
        self.backing[0x80400018] = 8  # Actual native bus request, not physical readback.
        self.iir_request_count += 1
        self._vlb_partial_recorded = False
        self.vlb_masked_sets += 1

    def record_vlb_profile_set(self, *, value=8, pc=0x08185530):
        """Count the separately proved profile OR8; physical bit3 stays unknown."""
        self.initialize_vlb_knowledge()
        if (self.retain_iir_request is not True or type(value) is not int or value != 8
                or type(pc) is not int or pc != 0x08185530 or self.vlb_masked_sets != 1
                or any(type(v) is not int for v in (self.vlb_masked_sets,self._vlb_unknown_mask,
                    self.vlb_masked_clears,self.iir_request_count,self.iir_request_clears))
                or self._vlb_unknown_mask != 8 or self._vlb_partial_recorded is not False
                or self.vlb_masked_clears != 1 or self.iir_request_count != 2
                or self.iir_request_clears != 0 or type(self.backing.get(0x80400018)) is not int
                or self.backing[0x80400018] != 8):
            raise Trap('Unsupported OT208 AFE profile VLB-set provenance/value')
        self.iir_request_count += 1
        self.vlb_masked_sets += 1

    def record_vlb_followup_set(self, *, value=8, pc=0x08185530, prior_requests, prior_sets):
        """Count one freshly proved later OR8; no physical bit is learned."""
        self.initialize_vlb_knowledge()
        if (self.retain_iir_request is not True or type(value) is not int or value != 8
                or type(pc) is not int or pc != 0x08185530
                or type(prior_requests) is not int or type(prior_sets) is not int
                or prior_sets < 2 or prior_requests != prior_sets+1
                or any(type(v) is not int for v in (self.vlb_masked_sets,self._vlb_unknown_mask,
                    self.vlb_masked_clears,self.iir_request_count,self.iir_request_clears))
                or self._vlb_unknown_mask != 8 or self._vlb_partial_recorded is not False
                or self.vlb_masked_clears != 1 or self.vlb_masked_sets != prior_sets
                or self.iir_request_count != prior_requests or self.iir_request_clears != 0
                or type(self.backing.get(0x80400018)) is not int or self.backing[0x80400018] != 8):
            raise Trap('Unsupported OT208 AFE followup VLB-set provenance/value')
        self.iir_request_count += 1
        self.vlb_masked_sets += 1

    def record_voice_audio_off_clear(self, *, request):
        """Publish the actual CPU bit0 clear; upper15 remain unknown."""
        from .opaque_voice_afe_off_clear import checked_clear_publication
        if self._voice_audio_off_clear is not None:
            raise Trap('Unsupported OT208 repeated voice AFE-off publication')
        record = checked_clear_publication(self.backing.get(0x80400020), request)
        self._voice_audio_off_clear = record
        self.backing[0x80400020] = 0
        return True

    def record_game_exit_clear(self, *, request):
        from .opaque_voice_afe_off_clear import checked_clear_publication

        if self._voice_audio_off_clear is None or self._game_exit_clear is not None:
            raise Trap('Unsupported OT208 F1 exit AFE-off publication')
        self._game_exit_clear = checked_clear_publication(self.backing.get(0x80400020), request)
        self.backing[0x80400020] = 0
        return True

    @staticmethod
    def _known(address):
        return type(address) is int and address in WRITES

    @staticmethod
    def _width(address, width):
        if type(width) is not int or width != 2:
            raise Trap(f'Unsupported OT208 AFE configuration width: {address:#010x}, width={width!r}')

    def read_override(self, address, width):
        if not self._known(address):
            return None
        self._width(address, width)
        if address in COEFFICIENTS:
            raise Trap(f'OT208 AFE coefficient is write-only: {address:#010x}')
        if address == 0x80400020 and self._voice_audio_off_clear is not None:
            raise Trap('OT208 AFE operation upper15 readback remains UNKNOWN after native bit0 clear')
        if address not in self.backing:
            raise Trap(f'OT208 AFE configuration has no established reset/native value: {address:#010x}')
        value = self.backing[address]
        if address == 0x80400018 and self._vlb_unknown_mask:
            raise Trap('OT208 AFE VLB bit3 readback remains UNKNOWN after the retained MCU request')
        allowed = WRITES[address] + ((0,) if address in ZERO_RESETS else ())
        if type(value) is not int or value not in allowed and (address, value) != (0x80500200, 0x99):
            raise Trap(f'Unsupported retained OT208 AFE configuration: {address:#010x}, value={value!r}')
        return value

    def write_override(self, address, width, value):
        if not self._known(address):
            return False
        self._width(address, width)
        if address == 0x80400020 and self._voice_audio_off_clear is not None:
            raise Trap('Unsupported OT208 later AFE operation after native bit0 clear')
        if address == 0x80400020 and self.backing.get(address) == 1:
            # The separate bounded owner captured an MCU start request. This
            # does not establish a quiescent engine or permit a passive stop.
            raise Trap('Unsupported OT208 AFE pending audio start: future operation overwrite remains diagnostic')
        if address == 0x80500208 and type(self.backing.get(address)) is int and self.backing[address] in (0xFF, 0x1C):
            raise Trap('Unsupported OT208 pending analog audio power request: future overwrite remains diagnostic')
        if address == 0x80400018 and self.retain_iir_request and type(value) is int and value == 8:
            if any(type(self.backing.get(operation)) is not int or self.backing[operation] != 0
                   for operation in (0x80400000, 0x80400020)):
                raise Trap('Unsupported OT208 AFE operation: bit3 request requires both known operation controls off')
            # Rev2.10 strikes this bit's name, R/W and reset description out.
            # Preserve only the MCU-authored bus request, never a hardware reply.
            self.backing[address] = value
            self.iir_request_count += 1
            self._vlb_unknown_mask = 8
            self._vlb_partial_recorded = False
            return True
        if type(value) is not int or value not in WRITES[address]:
            raise Trap(f'Unsupported OT208 AFE operation/configuration: {address:#010x}, value={value!r}')
        if address == 0x80400024 and value == 0x900:
            if any(type(self.backing.get(operation)) is not int or self.backing[operation] != 0
                   for operation in (0x80400000, 0x80400020)):
                raise Trap('Unsupported OT208 AFE audio-path configuration: requires both known operation controls off')
        if address == 0x80400018:
            if self._vlb_unknown_mask:
                self.iir_request_clears += 1
            self._vlb_unknown_mask = 0
            self._vlb_partial_recorded = False
        self.backing[address] = value
        return True

    def snapshot(self):
        result = dict(policy='passive exact halfword configuration; optional write-only request retention; active AFE unsupported',
                    registers={f'{address:08x}': self.backing[address]
                               for address in sorted(WRITES) if address in self.backing},
                    coefficient_registers=45, coefficient_readback='write-only; diagnostic',
                    iir_request=dict(enabled=self.retain_iir_request, requests=self.iir_request_count,
                        native_zero_overwrites=self.iir_request_clears,
                        retained_bus_word=8 if self.backing.get(0x80400018) == 8 else None,
                        current_bus_word=self.backing.get(0x80400018),
                        known_mask=self.word_known_mask(0x80400018), unknown_mask=self._vlb_unknown_mask,
                        opaque_masked_clears=self.vlb_masked_clears,
                        opaque_masked_sets=getattr(self, 'vlb_masked_sets', 0),
                        physical_bit3='UNKNOWN; struck out in MT6223 Rev2.10',
                        readback='diagnostic after request8 until native zero overwrite',
                        effects='no audio/filter execution, samples, completion or IRQ'),
                    initial_readback_policy='documented field resets plus reserved-zero/passive retention; not complete physical reset words',
                    analog_revision='UNKNOWN; 80500004 unowned',
                    audio_path_configuration=dict(address=0x80400024,
                        retained_word=self.backing.get(0x80400024),
                        accepted_words=list(WRITES[0x80400024]),
                        observed_0900='ADITHON1 plus BYPASS10; known operation controls off',
                        effects='retained R/W configuration only; no DAC operation, samples, status or IRQ'),
                    audio_output_and_interrupt_generation='unsupported')
        if self._voice_audio_off_clear is not None:
            from copy import deepcopy
            result['voice_audio_off_clear'] = dict(count=1,
                captured_request=deepcopy(self._voice_audio_off_clear),
                representative=0, known_mask=1, unknown_mask=0xFFFE,
                effects='CPU bit0 clear only; no engine completion, samples or IRQ')
        return result


EQ_READ_PC = 0x080DA5D6
EQ_RESET_HELPER = (0x080DA5A0, 0x4C)
EQ_CALLER = (0x081851E4, 0x10)
EQ_SAVED_RETURN = 0x081851F3


class OpaqueAFECoefficientRead:
    """Discarded native workaround reads; never physical coefficient readback.

    Each opaque R1 is guarded until a known native instruction overwrites it.
    Any intervening instruction divergence or write remains diagnostic.
    """
    def __init__(self, firmware_data, *, memory_read, afe_snapshot, registers, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque AFE coefficient enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque AFE coefficient guard requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque AFE coefficient unlocked image identity mismatch')
        if not callable(memory_read) or not callable(afe_snapshot) or not callable(registers):
            raise ValueError('Opaque AFE coefficient guard requires memory and native configuration callbacks')
        self.enabled, self._read, self._afe_snapshot = enabled, memory_read, afe_snapshot
        self._registers = registers
        self.reads = self.discarded_reads = 0
        self._steps = ()
        self._next_step = None
        self._frame_sp = self._index = None

    @staticmethod
    def _guard(condition, detail):
        if not condition:
            raise Trap('Unsupported OT208 discarded AFE coefficient read: ' + detail)

    @property
    def sequence_pending(self):
        return self._next_step is not None

    def _ordinary(self, address, size):
        self._guard(any(start <= address < address + size <= end for start, end in (
            (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ROM/SRAM')
        data = self._read(address, size)
        self._guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
                    'ordinary-memory capture is incomplete')
        return bytes(data)

    def _unchanged(self, address, size):
        offset = address - 0x08000000
        self._guard(self._ordinary(address, size) == self._image[offset:offset + size],
                    'native reset helper, caller or discard code changed')

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address not in COEFFICIENTS or self.discarded_reads == 45:
            return None
        self._guard(not self.sequence_pending, 'a previous opaque register is still live')
        self._guard(type(width) is int and width == 2 and pc == EQ_READ_PC,
                    'only the exact native halfword workaround read is nonessential')
        index = self.discarded_reads
        r0, r5 = self._registers(0), self._registers(5)
        self._guard(type(r0) is int and r0 == index and type(r5) is int and r5 == 0x80400040
                    and type(address) is int and address == r5 + 4 * index,
                    'coefficient index/base/order differs from the native reset loop')
        self._guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 16 <= 0x4000A000,
                    'native reset frame is outside bounded SRAM')
        state = self._afe_snapshot()
        registers = state.get('registers') if isinstance(state, dict) else None
        self._guard(isinstance(registers, dict) and all(
            type(registers.get(f'{a:08x}')) is int and registers[f'{a:08x}'] == WRITES[a][0]
            for a in COEFFICIENTS), 'all45 prior native coefficient bus requests must be known')
        self._unchanged(*EQ_RESET_HELPER)
        self._unchanged(*EQ_CALLER)
        self._unchanged(0x080D9054, 0x10)
        self._guard(int.from_bytes(self._ordinary(sp + 12, 4), 'little') == EQ_SAVED_RETURN,
                    'native reset belongs to an unsupported caller')
        self._steps = ((0x080DA5D8, 0x080DA5DA, 0x080DA5DC, 0x080DA5D2, 0x080DA5D4)
            if index < 44 else
            (0x080DA5D8, 0x080DA5DA, 0x080DA5DC, 0x080DA5DE,
             0x080D9054, 0x080D9056, 0x080D9058))
        self._frame_sp, self._index, self._next_step = sp, index, 0
        self.reads += 1
        return 0  # Opaque representative; no coefficient or result becomes known.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        self._guard(pc == self._steps[self._next_step] and sp == self._frame_sp,
                    'native loop diverged before the opaque register was discarded')
        self._unchanged(pc, 2)
        if self._next_step == len(self._steps) - 1:
            expected = ((self._index + 1, 4 * (self._index + 1), 0) if self._index < 44
                        else (1, 0x80000300, 0x20000000))
            self._guard(type(r0) is int and type(r1) is int and type(cpsr) is int
                        and (r0, r1, cpsr & 0xF0000000) == expected,
                        'native clobber did not discard the opaque register/flags')
            self._next_step = None
            self.discarded_reads += 1
        else:
            self._next_step += 1

    def write_override(self, address, width, value, *, pc, sp=None):
        return False  # There is no legitimate store before the R1 clobber.

    def observe_guest_write(self, address, size, value, *, pc):
        if self.sequence_pending:
            self._guard(False, 'guest write before the opaque register was discarded')

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: bounded discarded EQCOEF workaround reads',
                    enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256,
                    reads=self.reads, discarded_reads=self.discarded_reads,
                    expected_reads=45, sequence_pending=self.sequence_pending,
                    coefficient_index=self._index,
                    discarded_register_and_flags_verified=bool(self.reads) and self.reads == self.discarded_reads,
                    physical_coefficient_readback='UNKNOWN; primary register is WO',
                    representative=0 if self.reads else None,
                    effects='no coefficient readback, filter execution, audio, result or IRQ')

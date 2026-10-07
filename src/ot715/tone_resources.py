"""Narrow absent IAL factory fields, consumed by unchanged native ARM code."""
import struct
from types import MappingProxyType

from phoneemu.errors import Trap

# Original DSP table03FEA72A supplies established C4..B4 tuning in Q16 kHz.
# The absent1707 table previously assumed C8..B8 and was one octave below
# matched Bip bip/Ring2 output. A shared factor32 (rather than16) also fits
# held-out Ring3 notes. This is a model_fit of the factory octave convention,
# not extracted1707 ROM bytes or a measurement of electrical/CPU/DSP clocks.
# See docs/devices/alcatel-ot715/ot715-ringtone-field-evidence.md.
PITCH_SOURCE = 0x03FEA72A
TUNING_MULTIPLIER = 32
TUNING_POLICY = 'ot715-ial1707-field-octave-v1'
TUNING_EVIDENCE = 'ot715-ringtones-field-001'
TONE_FIELDS = MappingProxyType({7: struct.pack('<12H',
    8372, 8870, 9397, 9956, 10548, 11175, 11840, 12544, 13290, 14080, 14917, 15804)})


class ToneResources:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        record = next(row for row in fallback.records if row['tag'] == 0x17)
        offset = int.from_bytes(self.machine.read(record['index_table']+14, 2), 'little')
        self.pointer = record['node']+4+offset
        self.loads = self.rows = self.applications = 0
        self.mode_candidate = None
        self.hooks = [self.machine._code_hook(self.pitch_load, 0x03C26002),
                      self.machine._code_hook(self.mode_return, 0x03C02F1C)]

    def validate(self):
        m = self.machine
        if self.pointer & 1 or m.read(self.pointer, 24) != TONE_FIELDS[7]:
            raise Trap('OT715 IAL1707 provisional tuning changed')
        for start, end in ((0x03C25D7A, 0x03C25DA8), (0x03C25F9E, 0x03C260AE),
                           (0x03C02ED4, 0x03C02FA0), (0x03C03164, 0x03C0318E),
                           (0x03C03034, 0x03C03044), (0x03C46605, 0x03C46625),
                           (PITCH_SOURCE, PITCH_SOURCE+24)):
            if m.read(start, end-start) != self.fallback._original(start, end-start):
                raise Trap(f'OT715 IAL factory native code changed at {start:#010x}')
        from .sequence import decode_pitch_table
        derived = tuple(round(f*TUNING_MULTIPLIER)
                        for f in decode_pitch_table(m.read(PITCH_SOURCE, 24)))
        if struct.pack('<12H', *derived) != TONE_FIELDS[7]:
            raise Trap('OT715 IAL1707 differs from its explicit original-tuning derivation')
        counts = self.loads, self.rows, self.applications
        if any(type(value) is not int or value < 0 for value in counts):
            raise Trap('OT715 IAL factory state requires nonnegative access counters')
        candidate = self.mode_candidate
        if candidate is not None:
            if (type(candidate) is not dict or set(candidate) != {'stack', 'read'}
                    or type(candidate['stack']) is not int or candidate['stack'] & 3
                    or type(candidate['read']) is not bool
                    or not any('w' in region.permissions and region.base <= candidate['stack']
                               and candidate['stack']+32 <= region.base+region.size
                               for region in m.memory.descriptors)):
                raise Trap('OT715 IAL factory state contains an invalid native row candidate')
            self._tone().producer()
        if self.rows != self.applications + int(candidate is not None and candidate['read']):
            raise Trap('OT715 IAL factory state contains inconsistent native row access counters')

    def _tone(self):
        tone = getattr(self.machine, 'ial_tone', None)
        if tone is None or tone.pending_descriptor is None and not tone.active:
            raise Trap('OT715 IAL factory data requires an admitted original IAL request')
        tone.validate()
        return tone

    def field(self, index, *, length):
        self.validate()
        if index != 7:
            raise Trap('OT715 IAL supports only the explicit1707 frequency field')
        if length:
            return
        m, cpu = self.machine, self.machine.cpu
        self._tone()
        if (cpu.cpsr & 0x3F != 0x33 or cpu.reg(14) != 0x03C2188F
                or cpu.reg(2) != cpu.reg(13) or m.u32(cpu.reg(13)+4) != 0x03C26001
                or cpu.reg(6) != 0x03085094 or cpu.reg(5) > 8 or cpu.reg(7) > 11):
            raise Trap('OT715 IAL1707 requires its exact original pitch/octave caller')

    def pitch_load(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        if cpu.reg(0) != self.pointer:
            return
        self.validate()
        self._tone()
        if (cpu.cpsr & 0x3F != 0x33 or cpu.reg(1) != 2*cpu.reg(7)
                or cpu.reg(7) > 11 or cpu.reg(5) > 8 or cpu.reg(6) != 0x03085094):
            raise Trap('OT715 IAL1707 references an unsupported pitch-table element')
        self.loads += 1

    def mode_field(self):
        m, cpu = self.machine, self.machine.cpu
        tone = self._tone()
        tone.producer()
        self.validate()
        sp = cpu.reg(13)
        # C03C5A→C03164→C02ED4, format0 preview, primary6+1=7.
        if (self.mode_candidate is not None or cpu.cpsr & 0x3F != 0x33
                or (cpu.reg(3), cpu.reg(4), cpu.reg(5)) != (4, 25, 7)
                or m.u32(sp+4) != 0x03C02EED or m.u32(sp+36) != 0x03C0318D
                or m.read(0x0307EBA4, 1) != b'\0'):
            raise Trap('OT715 IAL1700 requires its exact native mode25 non-ramping preview caller')
        self.mode_candidate = dict(stack=sp+8, read=False)

    def row_index(self, uc, address, size, data):
        self._mode_context()
        cpu = self.machine.cpu
        pointer = self.fallback.sound_resources.fields[0][0]
        if (cpu.reg(0), cpu.reg(1), cpu.reg(4), cpu.reg(5)) != (pointer, 275, 25, 7):
            raise Trap('OT715 IAL1700 row pointer or native volume changed')

    def row_load(self, uc, address, size, data):
        candidate = self._mode_context()
        cpu = self.machine.cpu
        pointer = self.fallback.sound_resources.fields[0][0]+275
        if address != 0x03C02EF2 or (cpu.reg(1), cpu.reg(5)) != (pointer, 7) or candidate['read']:
            raise Trap('OT715 IAL1700 permits only the original mode25 volume7 signed-byte read')
        if self.machine.read(pointer+7, 1) != b'\x3f':
            raise Trap('OT715 IAL1700 provisional native gain bound changed')
        candidate['read'] = True
        self.rows += 1
        self.machine.trace('hle', 'ial_factory_gain', resource=0x1700, sound_mode=25,
                           index=7, value=63, confidence='PROVISIONAL maximum of original six-bit gain clamp',
                           **self.machine.context())

    def _mode_context(self):
        self.validate()
        self._tone()
        if (self.mode_candidate is None or self.machine.cpu.cpsr & 0x3F != 0x33
                or self.machine.cpu.reg(13) != self.mode_candidate['stack']):
            raise Trap('OT715 IAL1700 lacks its original native row continuation')
        return self.mode_candidate

    def mode_return(self, uc, address, size, data):
        if (self.mode_candidate is None
                or self.machine.cpu.reg(13) != self.mode_candidate['stack']):
            return
        candidate = self._mode_context()
        if not candidate['read'] or self.machine.u32(self.machine.cpu.reg(13)+28) != 0x03C0318D:
            raise Trap('OT715 IAL1700 lacks original gain application')
        self.mode_candidate = None
        self.applications += 1

    def snapshot(self):
        return dict(resource=0x1707, pitch_loads=self.loads, mode25_reads=self.rows,
                    mode25_applications=self.applications,
                    tuning='model_fit integer octave table derived from original DSP tuning',
                    tuning_multiplier=TUNING_MULTIPLIER, tuning_policy=TUNING_POLICY,
                    tuning_source_id=TUNING_EVIDENCE,
                    gain='PROVISIONAL volume7 uses the native maximum63; other columns unknown')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()

"""Provisional sound parameters for guarded native modes and native IAL/VOX.

The original factory calibration is absent. Zero retains the original table
selection path; it is not an audio completion or a recovered hardware value.
"""
from types import MappingProxyType
from unicorn import UC_HOOK_MEM_READ

from phoneemu.errors import Trap

# Only rows0/2/10/11, guarded VOX mode12, and IAL mode25 volume7 are supplied in1700. Other
# storage is inaccessible through the guarded original consumer, not a model
# of any other mode's calibration. Only bits0/2/10/11/12 of1702 are consumed here.
VOICE_MODES = (0, 2)
SOUND_MODES = (*VOICE_MODES, 10, 11)
_MODE_ROWS = bytearray(288)  # Two inaccessible trailing bytes align native1702 word loads.
_MODE_ROWS[25*11+7] = 63  # PROVISIONAL original six-bit gain maximum, not factory data.
#170C is a PROVISIONAL zero SEQ option nibble, not recovered calibration.
# Only an admitted original SEQ whose header requests the factory fallback
# may read it. Bit3 stays clear, selecting the native maximum column10.
# Exact original VOX callers normalize the two-bit result to zero. Every
# possible factory byte gives a VOX result0..3; both original option consumers
# test bit3 only and therefore always select column10. This is a virtual-board
# equivalence policy, not recovered factory calibration or a codec selector.
SOUND_FIELDS = MappingProxyType({0x00: bytes(_MODE_ROWS), 0x02: bytes(4),
                                # PROVISIONAL offline voice calibration. Native
                                # mode0 reads1704[0]/1705[0]; original hands-free
                                # mode2 skips1704 and reads1705[1]. Reuse1704's
                                # former inaccessible alignment byte for1705[1].
                                # Total size and later aligned pointers stay fixed.
                                0x03: bytes(2), 0x04: bytes(1), 0x05: bytes(2),
                                0x06: b'\0', 0x0C: b'\0'})
LOAD_PC, CALL_RETURN = 0x03C04782, 0x03C04781
UPDATE_RETURN, UPDATE_CALLER = 0x03C02EED, 0x03C045C7
VOLUME_CALLER = 0x03C04DF7
# Event1918's native generated-tone refresh shares the existing mode11 row.
# Keep these derived from the external image on every validation: an older
# compatible save state may retain the previous, narrower code-cache list.
UPDATE_RANGES = ((0x03C02ED4, 0x03C02FA0), (0x03C03034, 0x03C03044),
                 (0x03C04D42, 0x03C04E08), (0x03C04F7C, 0x03C04F80),
                 (0x03C46574, 0x03C4657D), (0x03C46610, 0x03C46611))
SEQ_FLAGS_RANGES = ((0x03C03F70, 0x03C04290), (0x03C21880, 0x03C21892),
                    (0x03C04440, 0x03C04470))
VOX_MODE_RANGES = ((0x03C03B42, 0x03C03EC6), (0x03C03492, 0x03C034F4),
                   (0x03C465B2, 0x03C465BE))


class SoundResourceGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        record = next(row for row in fallback.records if row['tag'] == 0x17)
        self.fields = {}
        for index, value in SOUND_FIELDS.items():
            offset = int.from_bytes(self.machine.read(record['index_table'] + 2 * index, 2), 'little')
            self.fields[index] = (record['node'] + 4 + offset, len(value))
        self.pointer = self.fields[6][0]
        if self.fields[2][0] % 4:
            raise Trap('OT715 sound resource1702 requires aligned native word access')
        self.active = set()
        self.loads = 0
        self.mask_loads = self.row_loads = 0
        self.voice_calibration_loads = 0
        self.signed_requests = 0
        self.signed_candidate = None
        self.signed_queue = []
        self.signed_enqueued = 0
        self.update_candidate = None
        self.update_reads = self.updates = 0
        self.update_tokens = {}
        self.update_completions = 0
        self.code = [(pc, fallback._original(pc, length)) for pc, length in (
            (0x03C0447C, 0x418), (0x03C21880, 0x12), (0x03C218EC, 4),
            (0x03C05188, 0x308), (0x03C465D2, 0x50),
            (0x03C465BE, 0x14),  # Original mode0 calibration-index tables.
            (0x03C029E2, 0x20), (0x03C02B64, 4),
            (0x03C02CE0, 0x46),
        )]
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.load, LOAD_PC), (self.mask_load, 0x03C05224),
            (self.row_index, 0x03C05250), (self.row_load, 0x03C0525A),
            (self.row_load, 0x03C05284), (self.row_load, 0x03C052C4),
            (self.signed_parameter, 0x03C029E2),
            (self.parameter_copied, 0x57C6), (self.parameter_returned, 0x03C052CC),
            (self.update_row_index, 0x03C02EF0), (self.update_row_load, 0x03C02EF2),
            (self.update_row_load, 0x03C02F72), (self.parameter_returned, 0x03C02F9E),
            (self.update_row_load, 0x03C02F6C),
            (self.update_returned, 0x03C02F1C),
            (self.key_cancel, 0x03CD86AA), (self.key_cancel, 0x03CD85E4),
            (self.key_cancel, 0x03CD86DE))]
        self.hooks.append(self.machine._code_hook(self.file_cancel_precontrol, 0x03CD86E0))
        self.hooks.extend(self.machine._code_hook(callback, pc) for callback, pc in (
            (self.seq_flags_load, 0x03C040D0), (self.seq_flags_cached, 0x03C040DC)))
        self.hooks.extend(self.machine._code_hook(callback, pc) for callback, pc in (
            (self.vox_flags_load, 0x03C0419A), (self.vox_flags_cached, 0x03C041A4)))
        self.hooks.extend(self.machine._code_hook(self.key_setup_publication,pc)
                          for pc in (0x03C034EE,0x03C034F2))
        self.hooks.append(self.machine.uc.hook_add(UC_HOOK_MEM_READ, self.vox_option_read,
                                                  begin=0x0307EBA0, end=0x0307EBA8))
        self.hooks.extend(self.machine._code_hook(self.voice_calibration_load, pc)
                          for pc in (0x03C051D4, 0x03C051F4, 0x03C0520A))

    def validate(self):
        for index, (pointer, length) in self.fields.items():
            if self.machine.read(pointer, length) != SOUND_FIELDS[index]:
                raise Trap(f'OT715 sound resource{0x1700 + index:04x} supports only its provisional zero data')
        address, expected = self.fallback._board_record_guard
        if self.machine.read(address, len(expected)) != expected:
            raise Trap('OT715 sound resource1706 record changed')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 sound resource1706 native code changed at {address:#010x}')
        for start, end in UPDATE_RANGES + SEQ_FLAGS_RANGES:
            if self.machine.read(start, end - start) != self.fallback._original(start, end - start):
                raise Trap(f'OT715 sound resource1700 native update code changed at {start:#010x}')

    def field(self, index, *, length):
        self.validate()
        if length:
            return
        if index == 0x0C:
            if self.machine.u32(self.machine.cpu.reg(13) + 4) == 0x03C0419B:
                self._vox_flags_context(wrapped=True)
            else:
                self._seq_flags_context(wrapped=True)
            self.active.add(index)
            return
        if index in (3, 4, 5):
            cpu = self.machine.cpu
            returns = {3: 0x03C0520B, 4: 0x03C051D5, 5: 0x03C051EF}
            sp = cpu.reg(13)
            if (cpu.cpsr & 0x3F != 0x33 or cpu.reg(14) != 0x03C2188F
                    or cpu.reg(2) != sp or self.machine.u32(sp + 4) != returns[index]):
                raise Trap('OT715 voice calibration requires its exact native getter caller')
            self._voice_context(sp + 8)
            if index == 4 and cpu.reg(4) != 0:
                raise Trap('OT715 hands-free mode2 skips original1704 calibration')
            self.active.add(index)
            return
        cpu = self.machine.cpu
        callers = {0: 0x03C0524D, 2: 0x03C05225, 6: CALL_RETURN}
        wrapper = (cpu.cpsr & 0x3F == 0x33 and cpu.reg(14) == 0x03C2188F
                   and cpu.reg(2) == cpu.reg(13))
        caller = self.machine.u32(cpu.reg(13) + 4)
        if wrapper and index == 0 and caller == UPDATE_RETURN:
            if cpu.reg(4) == 25:
                self.fallback.tone_resources.mode_field()
            else:
                self._update_field()
        elif (not wrapper or caller != callers[index]
              or (index in (0, 2) and cpu.reg(4) not in SOUND_MODES + (12,))):
            raise Trap(f'OT715 sound resource{0x1700 + index:04x} requires its exact native sound caller')
        elif index in (0, 2) and cpu.reg(4) in VOICE_MODES:
            self._voice_context(cpu.reg(13) + 8)
        elif index in (0, 2) and cpu.reg(4) == 12:
            self._vox_mode_context()
        self.active.add(index)

    def _voice_context(self, stack):
        """Original event1921 voice modes0/2, not arbitrary zero-table use."""
        m, cpu = self.machine, self.machine.cpu
        mode = cpu.reg(4)
        if (cpu.cpsr & 0x3F != 0x33 or stack & 3 or mode not in VOICE_MODES
                or not any('w' in region.permissions and region.base <= stack
                           and stack + 40 <= region.base + region.size
                           for region in m.memory.descriptors)
                or not any(region.base <= 0x25D4 and 0x25D8 <= region.base + region.size
                           for region in m.memory.descriptors)
                or m.u32(0x25D4) != 0x19A0
                or cpu.reg(5) != 0x0307EBE4 or m.read(0x0307EB98, 1) != bytes((mode,))
                or m.u32(stack + 16) != 0x0307EB9C
                or m.u32(stack + 32) != 0x1921 or m.u32(stack + 36) != 0x9983):
            raise Trap('OT715 voice calibration requires its exact native1921 mode-zero or hands-free mode-two context')
        # Bind the additional route to the unchanged original event dispatch.
        # The tables, widths and packing consumers are covered by validate().
        for start, length in ((0x03C46B30, 4), (0x03C46930, 4)):
            if m.read(start, length) != self.fallback._original(start, length):
                raise Trap('OT715 voice calibration original1921 dispatch changed')

    def voice_calibration_load(self, uc, address, size, data):
        index, offset_register = {0x03C051D4: (4, 6), 0x03C051F4: (5, 1),
                                  0x03C0520A: (3, None)}[address]
        if index not in self.active:
            return
        self.fallback._context_guard(address)
        self.validate()
        cpu = self.machine.cpu
        self._voice_context(cpu.reg(13))
        mode = cpu.reg(4)
        element = 1 if index == 5 and mode == 2 else 0
        if (cpu.reg(0) != self.fields[index][0] or index == 4 and mode != 0
                or offset_register is not None and cpu.reg(offset_register) != element):
            raise Trap('OT715 voice calibration references an unsupplied pointer or table element')
        self.voice_calibration_loads += 1
        self.machine.trace('hle', 'voice_calibration_load', resource=0x1700 + index,
                           width=2 if index == 3 else 1, index=element, sound_mode=mode, value=0,
                           confidence='PROVISIONAL offline voice calibration; physical values unknown',
                           **self.machine.context())

    def _seq_flags_context(self, *, wrapped=False):
        """Bind170C to the original header requesting a SEQ factory nibble.

        The descriptor-copy observer has already admitted the exact original
        resource. The unchanged parser read its24-byte header into this stack;
        only(maskF4)!=80 reaches the factory getter. No VOX parser is admitted.
        """
        m, cpu = self.machine, self.machine.cpu
        sp = cpu.reg(13)
        if (cpu.cpsr & 0x3F != 0x33 or sp & 3
                or not any('w' in region.permissions and region.base <= sp
                           and sp + 120 <= region.base + region.size
                           for region in m.memory.descriptors)):
            raise Trap('OT715 sound resource170C requires its exact native SEQ header caller')
        if wrapped:
            if (cpu.reg(14) != 0x03C2188F or cpu.reg(2) != sp
                    or m.u32(sp + 4) != 0x03C040D1):
                raise Trap('OT715 sound resource170C requires its exact native SEQ header caller')
            sp += 8
        stream = getattr(getattr(getattr(m, 'dsp_mailbox', None), 'guard', None),
                         'melody_stream', None)
        descriptor = getattr(stream, 'pending_descriptor', None)
        if descriptor is None or descriptor != m.read(0x0307EBDC, 12):
            raise Trap('OT715 sound resource170C requires its exact native admitted SEQ descriptor')
        plan = stream.plan(descriptor)
        header = plan.resource_data[:24]
        if (plan.source_kind != 1 or plan.format_id != 1 or len(header) != 24
                or header[21] & 0xF4 == 0x80
                or m.read(plan.resource_address, len(plan.resource_data)) != plan.resource_data
                or m.read(sp + 0x20, 24) != header
                or tuple(m.u32(sp + offset) for offset in (0x3C, 0x40, 0x44, 0x48,
                                                          0x5C, 0x6C))
                   != (1, 1, plan.source, 0x0307EBA4, 0x03C041C7, 0x03C0425D)
                or tuple(cpu.reg(i) for i in (4, 6, 7))
                   != (0x0307EB84, 0x0307EBD4, 0x0307EB84)):
            raise Trap('OT715 sound resource170C requires its exact native SEQ factory-header continuation')
        return plan

    def seq_flags_load(self, uc, address, size, data):
        self.validate()
        self._seq_flags_context()
        if self.machine.cpu.reg(0) != self.fields[0x0C][0] or 0x0C not in self.active:
            raise Trap('OT715 sound resource170C lost its guarded native SEQ pointer')

    def seq_flags_cached(self, uc, address, size, data):
        # Inline SEQ flags also reach this instruction. Only the zero factory
        # fallback is observed here; header bytes determine which path ran.
        stream = getattr(getattr(getattr(self.machine, 'dsp_mailbox', None), 'guard', None),
                         'melody_stream', None)
        descriptor = getattr(stream, 'pending_descriptor', None)
        if descriptor is None:
            return
        plan = stream.plan(descriptor)
        if plan.resource_data[21] & 0xF4 == 0x80:
            return
        self.validate()
        self._seq_flags_context()
        if (self.machine.cpu.reg(0) != 0 or self.machine.cpu.reg(1) != 0x0307EBA4
                or self.machine.read(0x0307EBA5, 1) != b'\0' or 0x0C not in self.active):
            raise Trap('OT715 sound resource170C changed its original SEQ nibble extraction/cache')
        self.machine.trace('hle', 'seq_factory_flags', resource=0x170C, flags=0,
                           source=plan.source, filename=plan.filename, maximum_column=10,
                           confidence='PROVISIONAL zero SEQ option nibble; calibration unknown',
                           **self.machine.context())

    def _vox_plan(self, *, pending=False, consumed=False):
        m = self.machine
        stream = getattr(getattr(getattr(m, 'dsp_mailbox', None), 'guard', None), 'vox_stream', None)
        descriptor = getattr(stream, 'pending_descriptor', None)
        if not pending and descriptor is None:
            descriptor = getattr(stream, 'descriptor', None)
        current = m.read(0x0307EBDC, 12)
        # The original producer decrements the copied repeat byte at C03E4E/
        # C03E50 after consuming the source body. Retain the admitted initial
        # plan; only live mode getters may see its original remaining count.
        # A3 previews may request two passes; Games admission remains one.
        same = descriptor is not None and (descriptor == current or consumed
                and descriptor[7] in (1, 2) and current[7] < descriptor[7]
                and descriptor[:7] == current[:7] and descriptor[8:] == current[8:])
        if not same:
            raise Trap('OT715 VOX calibration requires its exact native admitted descriptor')
        plan = stream.plan(descriptor)
        if (plan.source_kind != 1 or plan.format_id != 2 or plan.mode != 12
                or plan.stream_id != 1 or plan.resource_data[:4] != b'.VOX'
                or m.read(plan.resource_address, len(plan.resource_data)) != plan.resource_data):
            raise Trap('OT715 VOX calibration source differs from its original admitted resource')
        for start, end in VOX_MODE_RANGES:
            if m.read(start, end - start) != self.fallback._original(start, end - start):
                raise Trap('OT715 VOX native mode/parameter code changed')
        return plan

    def _vox_flags_context(self, *, wrapped=False):
        m, cpu = self.machine, self.machine.cpu
        sp = cpu.reg(13)
        if (cpu.cpsr & 0x3F != 0x33 or sp & 3
                or not any('w' in region.permissions and region.base <= sp
                           and sp + 120 <= region.base + region.size
                           for region in m.memory.descriptors)):
            raise Trap('OT715 sound resource170C requires its exact native VOX header caller')
        if wrapped:
            if (cpu.reg(14) != 0x03C2188F or cpu.reg(2) != sp
                    or m.u32(sp + 4) != 0x03C0419B):
                raise Trap('OT715 sound resource170C requires its exact native VOX header caller')
            sp += 8
        plan = self._vox_plan(pending=True)
        if (m.u32(0x25D4) != 0x19A0 or m.read(sp + 0x20, 4) != b'.VOX'
                or tuple(m.u32(sp + offset) for offset in (0x3C, 0x40, 0x44, 0x48,
                                                          0x5C, 0x6C))
                   != (2, 1, plan.source, 0x0307EBA4, 0x03C041C7, 0x03C0425D)
                or tuple(cpu.reg(i) for i in (4, 5, 6, 7))
                   != (0, 4, 0x0307EBD4, 0x0307EB84)
                or m.u32(0x0307EBBC) != 4
                or m.u32(0x0307EBC8) != len(plan.source_body)):
            raise Trap('OT715 sound resource170C requires its exact native VOX factory-header continuation')
        return plan

    def vox_flags_load(self, uc, address, size, data):
        self.validate()
        self._vox_flags_context()
        if self.machine.cpu.reg(0) != self.fields[0x0C][0] or 0x0C not in self.active:
            raise Trap('OT715 sound resource170C lost its guarded native VOX pointer')

    def vox_flags_cached(self, uc, address, size, data):
        # C041A4 is also the shared parser result for the other formats.
        if self.machine.read(0x0307EBE1, 1) != b'\2':
            return
        self.validate()
        plan = self._vox_flags_context()
        if (self.machine.cpu.reg(0) != 0 or self.machine.cpu.reg(1) != 0x0307EBA4
                or self.machine.read(0x0307EBA5, 1) != b'\0' or 0x0C not in self.active):
            raise Trap('OT715 sound resource170C changed its normalized original VOX extraction/cache')
        self.machine.trace('hle', 'vox_factory_flags', resource=0x170C, flags=0,
                           source=plan.source, filename=plan.filename, maximum_column=10,
                           confidence='Virtual-board normalization; all two-bit VOX values select column10',
                           **self.machine.context())

    def vox_option_read(self, uc, access, address, size, value, data):
        # Bits0/1 have no admitted consumer. A new byte/word reader cannot
        # inherit an unproved meaning from the normalized factory option.
        if address > 0x0307EBA5 or address + size <= 0x0307EBA5:
            return
        m = self.machine
        stream = getattr(getattr(getattr(m, 'dsp_mailbox', None), 'guard', None), 'vox_stream', None)
        if (getattr(stream, 'pending_descriptor', None) is None
                and getattr(stream, 'descriptor', None) is None
                or m.read(0x0307EBE1, 1) != b'\2'):
            return
        if (address != 0x0307EBA5 or size != 1 or m.cpu.reg(15) not in (0x03C05272, 0x03C02F64)
                or m.read(address, 1) != b'\0'):
            raise Trap('OT715 normalized VOX option permits only its original bit3 consumers')

    def _vox_mode_context(self, address=None):
        m, cpu = self.machine, self.machine.cpu
        self._vox_plan(consumed=True)
        # C05294 restores the globals base after the packet-template getters;
        # its subsequent signed-row load and producer retain EB84/EB94.
        signed = address in (0x03C052C4, 0x03C029E2)
        if (m.u32(0x25D4) != 0x19A0 or cpu.reg(4) != 12
                or cpu.reg(5) != (0x0307EB84 if signed else 0x0307EBE4)
                or signed and cpu.reg(7) != 0x0307EB94
                or m.read(0x0307EB98, 1) != b'\x0c'
                or m.read(0x0307EBA5, 1) != b'\0' or 0x0C not in self.active):
            raise Trap('OT715 VOX parameters require their exact native mode12 normalized-option context')

    def validate_state(self):
        """Validate resumable authorization before replacing the host mixer.

        A producer can be suspended while another task owns the CPU, so this
        checks its retained shape/ownership rather than the current PC/stack.
        Actual continuation still requires the original instruction observers.
        """
        self.validate()
        def fail():
            raise ValueError('Saved OT715 sound resource authorization is malformed')
        def ram(value, length, alignment):
            return (type(value) is int and value % alignment == 0
                    and 0x03000000 <= value <= 0x03200000 - length)
        def generation(value):
            if value is None:
                return True
            if type(value) is not tuple:
                return False
            if len(value) == 3:
                if value[0] not in ('started_configuration', 'prestart_configuration'):
                    return False
                value = value[1:]
            return (len(value) == 2 and type(value[0]) is int and value[0] > 0
                    and type(value[1]) is int and 0 <= value[1] <= 255)
        for name in ('loads', 'mask_loads', 'row_loads', 'signed_requests', 'signed_enqueued',
                     'update_reads', 'updates', 'update_completions', 'voice_calibration_loads'):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                fail()
        if type(self.active) is not set or any(type(i) is not int or i not in SOUND_FIELDS for i in self.active):
            fail()
        if (type(self.signed_queue) is not list
                or any(not ram(p, 4, 2) for p in self.signed_queue)
                or len(set(self.signed_queue)) != len(self.signed_queue)):
            fail()
        if self.signed_candidate is not None:
            value = self.signed_candidate
            if (type(value) is not tuple or len(value) != 2
                    or type(value[0]) is not int or not ram(value[0] - 40, 72, 4)
                    or type(value[1]) is not bool):
                fail()
        if type(self.update_tokens) is not dict:
            fail()
        for pointer, value in self.update_tokens.items():
            if (not ram(pointer, 4, 2) or type(value) is not dict
                    or set(value) != {'generation', 'returned', 'completed'}
                    or not generation(value['generation'])
                    or type(value['returned']) is not bool or type(value['completed']) is not bool
                    or value['returned'] and value['completed']):
                fail()
        value = self.update_candidate
        if value is None:
            return
        keys = {'stack', 'packet', 'reads', 'signed', 'generation', 'token'}
        if type(value) is not dict or set(value) not in (keys, keys | {'kind', 'index', 'second'}):
            fail()
        if 'kind' in value and (value['kind'] != 'volume' or type(value['index']) is not int
                               or value['index'] != 7 or type(value['second']) is not int
                               or value['second'] not in (8, 10) or value['generation'] is not None):
            fail()
        columns = self._update_columns(value)
        if (not ram(value['stack'], 32, 4) or not ram(value['packet'], 19, 4)
                or type(value['reads']) is not list
                or any(type(i) is not int for i in value['reads'])
                or value['reads'] not in ([], columns[:1], columns)
                or type(value['signed']) is not bool or not generation(value['generation'])
                or value['signed'] and value['reads'] != columns):
            fail()
        pointer = value['token']
        if pointer is not None:
            if not ram(pointer, 4, 2) or not value['signed'] or pointer not in self.update_tokens:
                fail()
            token = self.update_tokens[pointer]
            if token['generation'] != value['generation'] or token['returned']:
                fail()

    def _update_field(self):
        m, cpu = self.machine, self.machine.cpu
        sp = cpu.reg(13)
        if m.u32(sp + 36) == VOLUME_CALLER:
            self._volume_update_field(sp)
            return
        packet = m.u32(sp + 0x38)
        if (self.update_candidate is not None or m.u32(0x25D4) != 0x19A0
                or (cpu.reg(3), cpu.reg(4), cpu.reg(5), cpu.reg(6), cpu.reg(7)) != (3, 11, 0, 0, 1)
                or tuple(m.u32(sp + offset) for offset in (8, 16, 20, 24, 28, 32, 36))
                   != (0, 3, 0x0307EB94, 0x0307EB84, 0, 1, UPDATE_CALLER)
                or packet & 3 or not 0x03000000 <= packet <= 0x031FFFE0
                or m.read(packet + 12, 2) != b'\x18\x19'
                or m.read(0x0307EB98, 1) != b'\x0b'
                or m.read(0x0307EB9B, 1) != b'\x08'
                or m.read(0x0307EBA1, 2) != b'\x03\0'
                or m.read(0x0307EBE1, 1) != b'\x03'):
            raise Trap('OT715 sound resource1700 update requires its exact native1918 mode11 index-zero caller')
        stream = self._key_stream()
        generation = (stream.update_generation() if stream is not None
                      and (stream.starts or stream.prestart_cancel is not None
                           or stream.prestart_released is not None
                           or stream.inflight is not None and stream.is_start(stream.inflight)) else None)
        self.update_candidate = dict(stack=sp + 8, packet=packet, reads=[], signed=False,
                                     generation=generation, token=None)

    def _volume_update_field(self, sp):
        """Native190F property application, distinct from1918 cancellation.

        C04D42 has already cached (0,6,3). Its non-ramping state3/format1
        branch computes primary+1, hence column7. The packet and parent
        stack layout differ from1918; no key-tone generation belongs here.
        This update can precede the next1905 descriptor, so requiring an
        active melody would incorrectly serialize the original firmware.
        """
        m, cpu = self.machine, self.machine.cpu
        packet = m.u32(sp + 48)
        handle = m.read(0x0307EC1C, 1)[0]
        count = m.read(0x03C458E4, 1)[0]
        entity = m.u32(0x030E2240 + 4 * handle) if handle < count else 0
        control = (m.u32(entity + 8) if entity % 4 == 0
                   and 0x03A00000 <= entity <= 0x03FFFFF4 else 0)
        owned = (control % 4 == 0 and 0x03000000 <= control <= 0x031FFFE0
                 and m.u32(control + 8) == packet and m.read(control + 4, 1) == b'\3')
        if (self.update_candidate is not None or m.u32(0x25D4) != 0x19A0
                or tuple(cpu.reg(i) for i in (3, 4, 5, 6, 7)) != (3, 11, 7, 7, 0x0307EB84)
                or tuple(m.u32(sp + offset) for offset in (8, 16, 20, 24, 28, 32, 36))
                   != (7, 3, 0x0307EB94, 0x0307EB84, 7, 0x0307EB84, VOLUME_CALLER)
                or m.u32(sp + 44) != 3 or m.u32(sp + 56) != entity or not owned
                or packet % 4 or not 0x03000000 <= packet <= 0x031FFFE0
                or m.read(packet + 12, 2) != b'\x0f\x19'
                or m.read(packet + 16, 3) != b'\0\6\3'
                or m.read(0x0307EB89, 3) != b'\0\0\3'
                or m.read(0x0307EB98, 1) != b'\x0b'
                or m.read(0x0307EB9B, 1) != b'\x08'
                or m.read(0x0307EB9E, 2) != b'\xff\xff'
                or m.read(0x0307EBA1, 2) != b'\3\7'
                or m.read(0x0307EBE1, 1) != b'\1'
                or m.read(0x0307EC04, 2) != b'\6\3'):
            raise Trap('OT715 sound resource1700 volume update requires its exact native190F mode11 column-seven caller')
        second = 8 if m.read(0x0307EBA5, 1)[0] & 8 else 10
        self.update_candidate = dict(stack=sp + 8, packet=packet, reads=[], signed=False,
                                     generation=None, token=None, kind='volume', index=7, second=second)

    @staticmethod
    def _update_columns(candidate):
        # Complete archives predating volume support retain the six-key1918
        # candidate. Its native zero/ten contract remains unchanged.
        return [candidate.get('index', 0), candidate.get('second', 10)]

    def _key_stream(self):
        mailbox = getattr(self.machine, 'dsp_mailbox', None)
        guard = getattr(mailbox, 'guard', None)
        return getattr(guard, 'key_sound_stream', None)

    def key_cancel(self, uc, address, size, data):
        guard = getattr(getattr(self.machine, 'dsp_mailbox', None), 'guard', None)
        from . import file_sound_prestart
        if address == 0x03CD85E4:
            stream = self._key_stream()
            from . import key_sound_prestart
            if stream is not None and key_sound_prestart.owns_setup_message(stream, address):
                # A replacement file can already own the descriptor while
                # this earlier generated setup still owns the queued body.
                # Its existing key guard proves source/ring/task/RF ownership.
                stream.cancel_armed(uc, address, size, data)
                return
        melody = getattr(guard, 'melody_stream', None)
        if melody is not None:
            file_sound_prestart.observe(melody, address)
        if melody is not None and address == 0x03CD86AA:
            melody.cancel_started(uc, address, size, data)
        vox = getattr(guard, 'vox_stream', None)
        if vox is not None:
            file_sound_prestart.observe(vox, address)
        if vox is not None and address == 0x03CD86AA:
            vox.cancel_started(uc, address, size, data)
        stream = self._key_stream()
        if stream is not None:
            observer = {0x03CD86AA: stream.cancel_started,
                        0x03CD85E4: stream.cancel_armed,
                        0x03CD86DE: stream.cancel_returned}[address]
            observer(uc, address, size, data)

    def file_cancel_precontrol(self, uc, address, size, data):
        from . import file_sound_precontrol
        guard = getattr(getattr(self.machine, 'dsp_mailbox', None), 'guard', None)
        for stream in (getattr(guard, 'vox_stream', None), getattr(guard, 'melody_stream', None)):
            if stream is not None:
                file_sound_precontrol.observe(stream, address)

    def key_setup_publication(self,uc,address,size,data):
        stream=self._key_stream()
        if stream is not None:
            from . import key_sound_prestart
            key_sound_prestart.publication(stream,address)

    def _update_context(self, address):
        self.fallback._context_guard(address)
        self.validate()
        candidate = self.update_candidate
        cpu = self.machine.cpu
        if candidate is None or cpu.cpsr & 0x3F != 0x33 or cpu.reg(13) != candidate['stack']:
            raise Trap('OT715 sound resource1700 update lacks its native caller continuation')
        return candidate

    def update_row_index(self, uc, address, size, data):
        tone = getattr(self.fallback, 'tone_resources', None)
        if (tone is not None and tone.mode_candidate is not None
                and self.machine.cpu.reg(13) == tone.mode_candidate['stack']):
            tone.row_index(uc, address, size, data)
            return
        if self.update_candidate is None:
            return
        candidate = self._update_context(address)
        cpu = self.machine.cpu
        if ((cpu.reg(0), cpu.reg(1), cpu.reg(4), cpu.reg(5))
                != (self.fields[0][0], 121, 11, self._update_columns(candidate)[0])):
            raise Trap('OT715 sound resource1700 update references an unsupplied row or column')

    def update_row_load(self, uc, address, size, data):
        tone = getattr(self.fallback, 'tone_resources', None)
        if (tone is not None and tone.mode_candidate is not None
                and self.machine.cpu.reg(13) == tone.mode_candidate['stack']):
            tone.row_load(uc, address, size, data)
            return
        if self.update_candidate is None:
            return
        candidate = self._update_context(address)
        cpu = self.machine.cpu
        index = cpu.reg(5) if address == 0x03C02EF2 else cpu.reg(3)
        columns = self._update_columns(candidate)
        prior = [] if address == 0x03C02EF2 else columns[:1]
        expected_pc = 0x03C02F6C if columns[1] == 8 else 0x03C02F72
        if (cpu.reg(1) != self.fields[0][0] + 121 or candidate['reads'] != prior
                or index != columns[len(prior)]
                or prior and address != expected_pc):
            raise Trap('OT715 sound resource1700 update references an unsupplied row or column')
        candidate['reads'].append(index)
        self.update_reads += 1
        self.machine.trace('hle', 'sound_mode_update_parameter', resource=0x1700,
                           sound_mode=11, index=index, value=0,
                           caller=candidate.get('kind', 'key'),
                           confidence='PROVISIONAL existing zero row, CONFIRMED native consumer',
                           **self.machine.context())

    def update_returned(self, uc, address, size, data):
        if self.update_candidate is None:
            return
        candidate = self._update_context(address)
        if (candidate['reads'] != self._update_columns(candidate) or not candidate['signed']
                or self.signed_candidate is not None):
            raise Trap('OT715 sound resource1700 update lacks its original signed-parameter enqueue result')
        pointer = candidate['token']
        if pointer is not None:
            self.update_tokens[pointer]['returned'] = True
            self._finish_update(pointer)
        elif candidate['generation'] is not None:
            stream = self._key_stream()
            if stream is None:
                raise Trap('OT715 failed sound update lost its native key-tone generation')
            stream.update_failed(candidate['generation'])
        self.update_candidate = None
        self.updates += 1

    def parameter_completed(self, pointer):
        # Initialization uses the same native packet but supplies no1918 token.
        token = self.update_tokens.get(pointer)
        if token is None:
            return
        if token['completed']:
            raise Trap('OT715 sound update parameter completion was replayed')
        self.validate()
        token['completed'] = True
        self._finish_update(pointer)

    def _finish_update(self, pointer):
        token = self.update_tokens[pointer]
        if not token['returned'] or not token['completed']:
            return
        if token['generation'] is not None:
            stream = self._key_stream()
            if stream is None:
                raise Trap('OT715 sound update lost its native key-tone generation')
            stream.update_completed(token['generation'])
        del self.update_tokens[pointer]
        self.update_completions += 1

    def load(self, uc, address, size, data):
        if 6 not in self.active:
            return
        self.fallback._context_guard(address)
        self.validate()
        cpu = self.machine.cpu
        if cpu.cpsr & 31 != 0x13 or cpu.reg(0) != self.pointer or cpu.reg(1) != 0:
            raise Trap('OT715 sound resource1706 has an unsupported pointer or channel index')
        self.loads += 1
        self.machine.trace('hle', 'sound_routing_byte', resource=0x1706, index=0,
                           value=0, confidence='PROVISIONAL native table-selection path',
                           **self.machine.context())

    def signed_parameter(self, uc, address, size, data):
        # Only this original caller authorizes the bounded DSP0243 write.
        # Other producers are left to the strict mailbox boundary.
        cpu = self.machine.cpu
        if cpu.reg(14) == 0x03C02F9F and self.update_candidate is not None:
            candidate = self._update_context(address)
            if (candidate['reads'] != self._update_columns(candidate) or candidate['signed']
                    or tuple(cpu.reg(index) for index in (0, 1, 4, 5, 6, 7)) != (1, 0, 1, 0xF8, 0, 1)):
                raise Trap('OT715 sound update signed parameter requires its original zero-row continuation')
            candidate['signed'] = True
        elif cpu.reg(14) == 0x03C052CD:
            self._mode_context(address)
            if (not {0, 2}.issubset(self.active) or cpu.reg(4) not in (11, 12)
                    or cpu.reg(0) != 1 or cpu.reg(1) != 0
                    or cpu.reg(6) != self.fields[0][0] + 11 * cpu.reg(4)):
                raise Trap('OT715 signed sound parameter requires its original mode-eleven zero row or admitted VOX mode-twelve zero row')
        else:
            return
        self.signed_requests += 1
        if self.signed_candidate is not None:
            raise Trap('OT715 signed sound producer overlaps an unfinished enqueue')
        self.signed_candidate = (cpu.reg(13), False)

    def parameter_copied(self, uc, address, size, data):
        if self.signed_candidate is None:
            return
        cpu = self.machine.cpu
        stack, copied = self.signed_candidate
        if cpu.reg(13) != stack - 40:
            return  # A different task can enqueue while this caller is suspended.
        self.fallback._context_guard(address)
        if (copied or self.machine.u32(cpu.reg(13) + 4) != stack - 8
                or self.machine.u32(cpu.reg(13) + 8) != 2
                or self.machine.u32(cpu.reg(13) + 28) != 0x03C02A01
                or self.machine.read(cpu.reg(4), 4) != bytes.fromhex('430200e1')):
            raise Trap('OT715 signed sound parameter native enqueue changed')
        self.signed_queue.append(cpu.reg(4))
        self.signed_enqueued += 1
        if (self.update_candidate is not None and self.update_candidate['signed']
                and self.update_candidate['stack'] == stack):
            pointer = cpu.reg(4)
            if self.update_candidate['token'] is not None or pointer in self.update_tokens:
                raise Trap('OT715 sound update overlaps an unfinished copied parameter slot')
            self.update_candidate['token'] = pointer
            self.update_tokens[pointer] = dict(generation=self.update_candidate['generation'],
                                               returned=False, completed=False)
        self.signed_candidate = (stack, True)

    def parameter_returned(self, uc, address, size, data):
        if self.signed_candidate is None:
            return
        stack, copied = self.signed_candidate
        cpu = self.machine.cpu
        self.fallback._context_guard(address)
        if cpu.reg(13) != stack or (cpu.reg(0) == 0) != copied:
            raise Trap('OT715 signed sound parameter native enqueue result changed')
        # A full queue returns nonzero without reaching the copy observer.
        # Such a failed producer grants no permission to a later transaction.
        self.signed_candidate = None

    def _mode_context(self, address):
        self.fallback._context_guard(address)
        self.validate()
        if self.machine.cpu.cpsr & 31 != 0x13 or self.machine.cpu.reg(4) not in SOUND_MODES + (12,):
            raise Trap('OT715 sound parameters support only the observed modes zero, two, ten and eleven')
        if self.machine.cpu.reg(4) in VOICE_MODES:
            self._voice_context(self.machine.cpu.reg(13))
        elif self.machine.cpu.reg(4) == 12:
            self._vox_mode_context(address)

    def mask_load(self, uc, address, size, data):
        if 2 not in self.active:
            return
        self._mode_context(address)
        if self.machine.cpu.reg(0) != self.fields[2][0]:
            raise Trap('OT715 sound mask1702 pointer changed')
        self.mask_loads += 1

    def row_index(self, uc, address, size, data):
        if 0 not in self.active:
            return
        self._mode_context(address)
        cpu = self.machine.cpu
        if cpu.reg(0) != self.fields[0][0] or cpu.reg(1) != 11 * cpu.reg(4):
            raise Trap('OT715 sound table1700 references an unsupplied row')

    def row_load(self, uc, address, size, data):
        if 0 not in self.active:
            return
        self._mode_context(address)
        cpu = self.machine.cpu
        index = 9 if address == 0x03C0525A else cpu.reg(0)
        if cpu.reg(6) != self.fields[0][0] + 11 * cpu.reg(4) or not 0 <= index < 11:
            raise Trap('OT715 sound table1700 references an unsupplied byte')
        self.row_loads += 1
        self.machine.trace('hle', 'sound_mode_parameter', resource=0x1700, sound_mode=cpu.reg(4),
                           index=index, value=0, confidence='PROVISIONAL zero parameter row',
                           **self.machine.context())

    def snapshot(self):
        return dict(resource=0x1706, bytes=1, value=0, active=sorted(self.active), loads=self.loads,
                    voice_calibration_loads=self.voice_calibration_loads,
                    mask_loads=self.mask_loads, row_loads=self.row_loads,
                    signed_requests=self.signed_requests,
                    signed_enqueued=self.signed_enqueued, signed_queue=list(self.signed_queue),
                    update_reads=self.update_reads, updates=self.updates,
                    update_completions=self.update_completions,
                    seq_factory_flags=dict(resource=0x170C, value=0, maximum_column=10,
                                           policy='PROVISIONAL; admitted original SEQ header fallback only'),
                    vox_factory_flags=dict(resource=0x170C, normalized_value=0, maximum_column=10,
                                           policy='Exact VOX two-bit equivalence; other bit consumers rejected'),
                    vox_mode_calibration=dict(mode=12, row_value=0, mask_bit=0,
                                              policy='Existing provisional virtual-board calibration; physical values unknown'),
                    limitation='provisional channel-zero routing, exact1921 voice mode0 and hands-free mode2 calibration/masks/rows, mode10/11 and guarded VOX12 mask/rows, exact1918 column0 and native190F column7 mode11 updates, exact SEQ170C nibble fallback and VOX two-bit normalization; other consumers unknown')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()

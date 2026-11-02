"""Finite nonessential DSP debug reads, with persistent unknown cache bytes.

The representative is not a DSP result. Both cache bytes stay unknown even
when the representative takes the equality path and executes no cache store.
"""
import hashlib
from dataclasses import dataclass

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC = 0x500000A4, 0x080ED3F6
CACHE, CACHE_END, NEXT_CACHE = 0xB9F6E, 0xB9F70, 0xB9F70
MERGE_PC, CLOBBER_PC = 0x080ED412, 0x080ED41A
FOLLOWING_PCS = (0x080ED3F8, 0x080ED3FA, 0x080ED3FC, MERGE_PC,
                 0x080ED414, 0x080ED416, 0x080ED418, CLOBBER_PC)
HELPER, HELPER_SIZE = 0x080ED304, 0x364
CALLER, CALLER_SOURCE, CALLER_SIZE = 0x400017F0, 0x0827DD80, 0x40
VENEER, VENEER_SOURCE, VENEER_SIZE = 0x40004864, 0x08280DF4, 12
COMMAND_ADDRESS, COMMAND_READ_PC, COMMAND_CACHE = 0x5000008A, 0x080ED48A, 0xB9F76
COMMAND_FOLLOWING_PCS = (0x080ED48C, 0x080ED48E, 0x080ED490, 0x080ED4A6,
                         0x080ED4A8, 0x080ED4AA, 0x080ED4AC)
A4_R1_FOLLOWING_PCS = FOLLOWING_PCS + (0x080ED430, 0x080ED432, 0x080ED434)
COMMAND_R1_FOLLOWING_PCS = COMMAND_FOLLOWING_PCS + (
    0x080ED4C2, 0x080ED4C4, 0x080ED4C6, 0x080ED4C8, 0x080ED4EE,
    0x080ED4F0, 0x080ED4F2, 0x080ED4F4, 0x080ED4F6)
COMMAND_FLAG_WORD, COMMAND_R1_CACHE = 0xBB544, 0xB9F7A


@dataclass(frozen=True)
class _DebugRead:
    name: str
    address: int
    read_pc: int
    cache: int
    next_cache: int
    merge_pc: int
    known_read_pc: int
    final_compare_pc: int
    following_pcs: tuple
    entry_r7: int
    entry_r0: int | None = None

    @property
    def mask(self):
        return 3 << (self.cache - CACHE)


A4_READ = _DebugRead('a4', ADDRESS, READ_PC, CACHE, NEXT_CACHE, MERGE_PC,
    0x080ED414, 0x080ED418, FOLLOWING_PCS, 0x500000A0)
COMMAND_READ = _DebugRead('command', COMMAND_ADDRESS, COMMAND_READ_PC, COMMAND_CACHE,
    0xB9F78, 0x080ED4A6, 0x080ED4A6, 0x080ED4AA, COMMAND_FOLLOWING_PCS,
    0x58000020, 0x50000080)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque DSP debug cache: ' + detail)


class OpaqueDSPDebugCache:
    def __init__(self, firmware_data, *, memory_read, registers, known_apb_value,
                 known_slave_argument=None, known_word32=None, known_tdma_enable1=None, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque DSP debug-cache enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque DSP debug cache requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque DSP debug-cache unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, known_apb_value)):
            raise ValueError('Opaque DSP debug cache requires diagnostic memory, registers and known APB callbacks')
        if known_slave_argument is not None and not callable(known_slave_argument):
            raise ValueError('Opaque DSP command observer requires an authoritative known slave-argument callback')
        if known_word32 is not None and not callable(known_word32):
            raise ValueError('Opaque DSP debug cache requires an authoritative known word32 callback')
        if known_tdma_enable1 is not None and not callable(known_tdma_enable1):
            raise ValueError('Opaque DSP debug cache requires an authoritative known TDMA EVTENA1 callback')
        self.enabled, self._read, self._regs, self._known_apb = enabled, memory_read, registers, known_apb_value
        self._known_slave = known_slave_argument
        self._known_word32 = known_word32
        self._known_tdma_enable1 = known_tdma_enable1
        self._sites = (A4_READ,) if known_slave_argument is None else (A4_READ, COMMAND_READ)
        self._records = {site.name: dict(issued=False, merged=False, discarded=False, known_value=None)
                         for site in self._sites}
        self._active_site = None
        self._issued = self._merged = self._discarded = False
        self._next_step = self._sp = self._apb = None
        self._entry = None
        self._unknown = 0
        self.known_overwrite_bytes = 0
        self.configure_repeated_reads()

    def configure_repeated_reads(self, enabled=False, *, known_word32=None, known_tdma_enable1=None):
        """Opt in explicitly while idle; never change existing cache knowledge.

        Default first-use behavior is retained. Held objects can add counters
        from their already recorded first-use proof, without replaying reads.
        """
        if type(enabled) is not bool:
            raise ValueError('Repeated debug-cache reads require an explicit boolean')
        if self.sequence_pending:
            raise ValueError('Repeated debug-cache reads can only be configured while idle')
        if known_word32 is not None and not callable(known_word32):
            raise ValueError('Repeated debug-cache word32 source must be an authoritative callback')
        if known_tdma_enable1 is not None and not callable(known_tdma_enable1):
            raise ValueError('Repeated debug-cache TDMA EVTENA1 source must be an authoritative callback')
        # A paused object may outlive a Python module reload. Dataclass
        # equality cannot identify a descriptor from the previous class.
        canonical = (A4_READ,) if len(self._sites) == 1 else (A4_READ, COMMAND_READ)
        _guard(len(self._sites) == len(canonical)
               and all(vars(old) == vars(new) for old, new in zip(self._sites, canonical))
               and set(self._records) == {site.name for site in canonical},
               'held debug-cache descriptors or records changed')
        self._sites = canonical
        if known_word32 is not None:
            self._known_word32 = known_word32
        if known_tdma_enable1 is not None:
            self._known_tdma_enable1 = known_tdma_enable1
        for record in self._records.values():
            for name, proof in (('issued_count', 'issued'), ('merged_count', 'merged'),
                                ('discarded_count', 'discarded')):
                record.setdefault(name, int(record[proof]))
            record.setdefault('repeated_count', 0)
            record.setdefault('cached_read_count', 0)
            record.setdefault('last_known_value', record['known_value'])
            record.setdefault('last_next_cache_value', 0 if record['issued'] else None)
            record.setdefault('extended_r1_count', 0)
            record.setdefault('last_discard_pc', None)
            record.setdefault('last_native_equal_instructions_to_clobber', None)
            record.setdefault('last_native_unequal_instructions_to_clobber', None)
            record.setdefault('last_extended_r1_kind', None)
            record.setdefault('last_command_flag_word', None)
            record.setdefault('last_tdma_enable1', None)
        self._allow_repeated = enabled
        self._repeating = False
        self._next_cache_value = None
        self._merge_current = False
        self._cache_read_permit = self._cache_read_seen = False
        self._extended_r1 = False
        self._following_pcs = None
        self._command_tail_proof = None

    def _known_word32_zero(self):
        callback = getattr(self, '_known_word32', None)
        _guard(callable(callback), 'extended R1 discard requires the authoritative known word32 source')
        value = callback()
        _guard(type(value) is int and value == 0,
               'only the actually authored zero word32 is proved for the extended R1 discard')
        return value

    def _known_command_tail(self):
        callback = getattr(self, '_known_tdma_enable1', None)
        _guard(callable(callback), 'extended command R1 discard requires authoritative TDMA EVTENA1')
        tdma = callback()
        _guard(type(tdma) is int and tdma == 0,
               'extended command R1 discard requires the actually disabled TDMA EVTENA1')
        flag_word = int.from_bytes(self._ordinary(COMMAND_FLAG_WORD, 2), 'little')
        next_cache = int.from_bytes(self._ordinary(COMMAND_R1_CACHE, 2), 'little')
        _guard(not flag_word & 0x2000 and next_cache == 0
               and not self._unknown & self._overlap(COMMAND_R1_CACHE, 2),
               'extended command R1 discard requires the known clear bit13 branch and next cache zero')
        return flag_word, tdma, next_cache

    @staticmethod
    def _command_shift_flags(flag_word):
        shifted = (flag_word << 18) & 0xFFFFFFFF
        return ((shifted & 0x80000000) | (0x40000000 if shifted == 0 else 0)
                | (0x20000000 if flag_word & 0x4000 else 0))

    @property
    def sequence_pending(self):
        return self._next_step is not None

    @property
    def unknown_range(self):
        return CACHE, self._sites[-1].cache + 2

    @property
    def unknown_byte_mask(self):
        return self._unknown

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
               'guard source is outside bounded ordinary RAM/ROM')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _unchanged(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native helper or required literal changed')

    def _copied(self, address, source, size):
        offset = source - 0x08000000
        self._unchanged(source, size)
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'copied native caller or veneer changed')

    def _known(self, site):
        value = self._known_apb() if site == A4_READ else self._known_slave()
        _guard(type(value) is int and 0 <= value <= 0xFFFF,
               'authoritative MCU APB configuration is unavailable/invalid')
        if site == COMMAND_READ:
            _guard(value == 0, 'only the actually authored zero slave argument is proved for command observation')
        return value

    def read_override(self, address, width, *, pc, sp, r2=None):
        site = next((site for site in self._sites if address == site.address and pc == site.read_pc), None)
        if not self.enabled or site is None:
            return None
        record = self._records[site.name]
        repeating = record['issued']
        _guard(type(address) is int and type(pc) is int
               and (not repeating or getattr(self, '_allow_repeated', False))
               and not self.sequence_pending and type(width) is int and width == 2,
               'only the first exact native debug-cache read is supported')
        if repeating:
            _guard(record['issued_count'] == record['merged_count'] == record['discarded_count']
                   and self._unknown & site.mask == site.mask,
                   'repeated read requires a completed proof and both cache bytes still unknown')
        if site == A4_READ and COMMAND_READ in self._sites and repeating:
            _guard(self._records[COMMAND_READ.name]['discarded_count'] == record['issued_count'],
                   'repeated A4 observation requires completion of the preceding command observation')
        if site == COMMAND_READ:
            _guard(self._records[A4_READ.name]['discarded'] and sp == self._sp,
                   'command observation requires the earlier A4 discard in the same native frame')
            _guard(self._records[A4_READ.name]['discarded_count'] == record['issued_count'] + 1,
                   'command observation requires a new A4 discard for this pass')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x38 <= 0x4000A000,
               'native debug frame is outside bounded SRAM')
        entry = tuple(self._regs(n) for n in range(15))
        extended_r1 = repeating and entry[1] != 0
        _guard(all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in entry)
               and (entry[1] == 0 or extended_r1) and entry[4] == 0x5FAA and entry[6] == 0xB9F68
               and entry[7] == site.entry_r7 and entry[12] == 0x080ED305
               and (site.entry_r0 is None or entry[0] == site.entry_r0)
               and entry[13] == sp and entry[14] == 0x4000182B,
               'native debug-cache source or entry registers changed')
        self._unchanged(HELPER, HELPER_SIZE)
        self._copied(CALLER, CALLER_SOURCE, CALLER_SIZE)
        self._copied(VENEER, VENEER_SOURCE, VENEER_SIZE)
        _guard(int.from_bytes(self._ordinary(sp + 0x1C, 4), 'little') == 0x4000182B
               and int.from_bytes(self._ordinary(sp + 0x34, 4), 'little') == 0x0819A267,
               'debug-cache read belongs to an unsupported caller/frame')
        next_cache = int.from_bytes(self._ordinary(site.next_cache, 2), 'little')
        _guard(self._ordinary(site.cache, 2) == b'\0\0' and self._ordinary(0x5FAA, 2) == b'\0\0'
               and not self._unknown & self._overlap(site.next_cache, 2)
               and next_cache == (record['last_known_value'] if repeating else 0),
               'initial debug-off/cache state does not prove the bounded first use')
        apb = self._known(site)
        if extended_r1:
            _guard(apb == next_cache,
                   'extended R1 discard requires equal genuinely known APB and next cache')
            if site == A4_READ:
                self._known_word32_zero()
            else:
                command_tail_proof = self._known_command_tail()
        self._entry, self._apb, self._sp = entry, apb, sp
        self._next_cache_value, self._repeating = next_cache, repeating
        self._extended_r1 = extended_r1
        self._following_pcs = ((A4_R1_FOLLOWING_PCS if site == A4_READ else COMMAND_R1_FOLLOWING_PCS)
                               if extended_r1 else site.following_pcs)
        self._command_tail_proof = command_tail_proof if extended_r1 and site == COMMAND_READ else None
        self._merge_current = False
        self._cache_read_permit = self._cache_read_seen = False
        self._issued, self._next_step, self._discarded, self._active_site = True, 0, False, site
        if not repeating:
            record['known_value'] = apb  # Preserve the original proof source.
        record.update(issued=True, last_known_value=apb, last_next_cache_value=next_cache)
        record['last_native_equal_instructions_to_clobber'] = len(self._following_pcs)
        record['last_native_unequal_instructions_to_clobber'] = len(self._following_pcs) + 4
        record['issued_count'] += 1
        record['repeated_count'] += int(repeating)
        record['extended_r1_count'] += int(extended_r1)
        record['last_extended_r1_kind'] = site.name if extended_r1 else None
        if extended_r1 and site == COMMAND_READ:
            record['last_command_flag_word'], record['last_tdma_enable1'], _ = command_tail_proof
        return 0  # Equality-path representative; physical words and their producers remain UNKNOWN.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        site = self._active_site
        record = self._records[site.name]
        command_extended = self._extended_r1 and site == COMMAND_READ
        a4_extended = self._extended_r1 and site == A4_READ
        _guard(type(pc) is int and pc == self._following_pcs[self._next_step] and sp == self._sp,
               'native equality tail diverged/was interrupted before opaque data was discarded')
        if self._repeating:
            if self._next_step == 0:
                _guard(not self._cache_read_seen and not self._cache_read_permit,
                       'repeated cached load was already admitted')
            else:
                _guard(self._cache_read_seen and not self._cache_read_permit,
                       'repeated cached load was not corroborated by the exact guest read')
        self._unchanged(pc, 2)
        _guard(type(cpsr) is int, 'native flags are unavailable')
        for index in (1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13, 14):
            current = self._regs(index)
            expected = self._entry[index]
            if a4_extended:
                if index == 1 and pc == 0x080ED434:
                    expected = 0
                if index == 7 and pc >= 0x080ED432:
                    expected = 0x58000020
            if command_extended:
                if index == 1 and pc >= 0x080ED4F4:
                    expected = 0
                if index == 7 and pc >= 0x080ED4F2:
                    expected = 0
            _guard(type(current) is int and current == expected, 'native debug-cache context registers changed')
        expected_r1 = (0 if a4_extended and pc == 0x080ED434
                        or command_extended and pc >= 0x080ED4F4 else self._entry[1])
        _guard(type(r1) is int and r1 == expected_r1 and type(r2) is int and r2 == self._entry[2],
               'native known context registers changed')
        if pc <= site.known_read_pc:
            _guard(self._regs(5) == 0, 'representative R5 changed before its known APB clobber')
        if pc in site.following_pcs[1:4]:
            _guard(type(r0) is int and r0 == 0, 'initial known cache read/equality path changed')
        if site.following_pcs[2] <= pc <= site.final_compare_pc:
            _guard(cpsr & 0xF0000000 == 0x60000000, 'native equality flags changed')
        if pc == site.merge_pc:
            # Logical cache equals the unknown word on BOTH native paths. Zero
            # representative skipped STRH, but it must not create known RAM0.
            _guard(not self._merge_current and self._ordinary(site.cache, 2) == b'\0\0',
                   'initial physical cache changed before its logical unknown merge')
            self._unknown |= site.mask
            self._merge_current = True
            self._merged, record['merged'] = True, True
            record['merged_count'] += 1
        if site == A4_READ and pc == site.known_read_pc:
            _guard(type(r0) is int and r0 == 0x80300000, 'native known APB literal changed')
        if pc > site.known_read_pc:
            expected_r5 = COMMAND_FLAG_WORD if command_extended and pc >= 0x080ED4C4 else self._apb
            _guard(self._regs(5) == expected_r5, 'known APB load did not discard opaque R5')
        if pc >= site.final_compare_pc:
            expected_r0 = self._next_cache_value
            if command_extended:
                if pc == 0x080ED4C6:
                    expected_r0 = self._command_tail_proof[0]
                elif pc in (0x080ED4C8, 0x080ED4EE):
                    expected_r0 = (self._command_tail_proof[0] << 18) & 0xFFFFFFFF
                elif pc >= 0x080ED4F0:
                    expected_r0 = 0x80200140
            _guard(type(r0) is int and r0 == expected_r0, 'known next cache or command-tail load did not discard R0')
        if a4_extended and pc >= CLOBBER_PC:
            _guard(cpsr & 0xF0000000 == 0x60000000,
                   'known equal APB comparison changed before the extended R1 discard')
        if command_extended and pc >= 0x080ED4AC:
            expected_flags = (self._command_shift_flags(self._command_tail_proof[0])
                              if 0x080ED4C8 <= pc <= 0x080ED4F4 else 0x60000000)
            _guard(cpsr & 0xF0000000 == expected_flags,
                   'known command-tail branch/flags changed before the extended R1 discard')
        if pc == self._following_pcs[-1]:
            flags = (0x60000000 if self._next_cache_value == self._apb else
                     0x20000000 if self._next_cache_value > self._apb else 0x80000000)
            _guard(cpsr & 0xF0000000 == flags and self._known(site) == self._apb
                   and int.from_bytes(self._ordinary(site.next_cache, 2), 'little') == self._next_cache_value
                   and self._ordinary(0x5FAA, 2) == b'\0\0' and self._unknown & site.mask == site.mask,
                   'known APB/cache comparison did not discard opaque register flags')
            if a4_extended:
                self._known_word32_zero()
            if command_extended:
                _guard(self._known_command_tail() == self._command_tail_proof,
                       'authoritative command-tail source changed before discard')
            self._next_step, self._discarded, self._active_site = None, True, None
            record['discarded'] = True
            record['discarded_count'] += 1
            record['last_discard_pc'] = pc
        else:
            if self._repeating and self._next_step == 0:
                # UC_HOOK_CODE precedes this ordinary-memory load. Only its
                # subsequent exact data hook can consume the permit.
                self._cache_read_permit = True
            self._next_step += 1

    def write_override(self, address, width, value, *, pc, sp=None):
        _guard(not self.sequence_pending, 'unexpected Board write during the store-free equality tail')
        return False

    def observe_guest_write(self, address, size, value, *, pc):
        _guard(not self.sequence_pending, 'unexpected guest write during the store-free equality tail')

    @staticmethod
    def _extent(address, size):
        _guard(type(address) is int and type(size) is int and address >= 0 and size >= 0
               and address + size <= 0x100000000, 'invalid memory access extent')

    def _overlap(self, address, size):
        self._extent(address, size)
        return sum(1 << index for index in range(self.unknown_range[1] - CACHE)
                   if address <= CACHE + index < address + size)

    def _check_consumption(self, address, size, kind):
        if self._unknown:
            _guard(not self._overlap(address, size) & self._unknown,
                   kind + ' would consume unknown DSP debug-cache bytes')

    def check_guest_read(self, address, size):
        if (getattr(self, '_repeating', False) and self.sequence_pending
                and self._active_site is not None
                and self._overlap(address, size) & self._unknown):
            site = self._active_site
            _guard(type(size) is int and size == 2 and address == site.cache
                   and self._cache_read_permit and not self._cache_read_seen and self._next_step == 1
                   and self._regs(15) == site.following_pcs[0] and self._regs(13) == self._sp
                   and self._unknown & site.mask == site.mask
                   and self._ordinary(site.cache, 2) == b'\0\0',
                   'only the exact pending cached halfword load may reuse its opaque representative')
            self._cache_read_permit, self._cache_read_seen = False, True
            self._records[site.name]['cached_read_count'] += 1
            return
        self._check_consumption(address, size, 'guest RAM read')

    def check_functional_read(self, address, size):
        self._check_consumption(address, size, 'functional device/model read')

    def check_code_fetch(self, address, size):
        self._check_consumption(address, size, 'instruction fetch')

    def observe_persistent_write(self, address, size, value, *, pc):
        if not self._unknown:
            return
        overlap = self._overlap(address, size) & self._unknown
        if not overlap:
            return
        _guard(not self.sequence_pending, 'unexpected overwrite before opaque debug data was discarded')
        _guard(type(value) is int and value >= 0 and value.bit_length() <= 8 * size,
               'invalid known overwrite value')
        self._unknown &= ~overlap
        self.known_overwrite_bytes += overlap.bit_count()

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: bounded nonessential DSP debug reads with persistent unknown cache',
                    enabled=self.enabled, issued=self._issued, sequence_pending=self.sequence_pending,
                    logical_cache_merge_verified=self._merged, discarded_register_and_flags_verified=self._discarded,
                    unknown_range=list(self.unknown_range), unknown_byte_mask=self._unknown,
                    known_overwrite_bytes=self.known_overwrite_bytes,
                    repeated_reads_enabled=getattr(self, '_allow_repeated', False),
                    known_apb_value=self._records[A4_READ.name]['known_value'], representative=0 if self._issued else None,
                    known_slave_argument=(self._records[COMMAND_READ.name]['known_value']
                                          if COMMAND_READ.name in self._records else None),
                    sites=[dict(name=site.name, address=site.address, read_pc=site.read_pc, cache=site.cache,
                                unknown_byte_mask=(self._unknown >> (site.cache - CACHE)) & 3,
                                native_equal_instructions_to_clobber=len(site.following_pcs),
                                native_unequal_instructions_to_clobber=len(site.following_pcs) + 4,
                                **self._records[site.name]) for site in self._sites],
                    physical_dsp_word_and_producer='UNKNOWN', initial_cache_store='skipped by equality path',
                    logical_cache='equals unknown DSP word on both native paths',
                    native_equal_instructions_to_clobber=8, native_unequal_instructions_to_clobber=12,
                    timing='unequal debug-off path admits four additional instructions; timing equivalence is not claimed',
                    repeated_reads_and_dsp_results=(
                        'exact repeated debug tails only; persistent unknown RAM; DSP results unsupported'
                        if getattr(self, '_allow_repeated', False) else 'unsupported'))

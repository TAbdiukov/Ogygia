"""Exact discarded IDLE EMI-drain read, never a reserved-memory alias.

Family IdleTask calls this a nonexistent-address dummy read which drains EMI
before dynamic clock switching. Current coherent memory and bounded immediate
NOR policy have no deferred operation to finish; physical data/timing is UNKNOWN.
"""
import hashlib
from collections.abc import Mapping

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, PAGE_END = 0x24000000, 0x24001000
READ_PC, STORE_PC, MOV_PC, CLOBBER_PC = 0x40000ED0, 0x40000ED2, 0x40000ED4, 0x40000ED6
HELPER, HELPER_SOURCE, HELPER_SIZE = 0x40000E74, 0x0827D404, 0xE0
VENEER, VENEER_SOURCE, VENEER_SIZE = 0x40004758, 0x08280CE8, 12
KNOWN_STORE, SAVED_RETURN = 0x40006130, 0x08101AE3
FOLLOWING_PCS = (STORE_PC, MOV_PC, CLOBBER_PC)
FLASH_POLICIES = frozenset((
    'configured-identification-only',
    'configured-identification-and-bounded-immediate-program',
    'configured-identification-and-bounded-immediate-program-and-sector-erase',
))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque IDLE EMI fence: ' + detail)


class OpaqueIdleEMIFenceRead:
    def __init__(self, firmware_data, *, memory_read, registers, bus_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque IDLE EMI fence enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque IDLE EMI fence requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque IDLE EMI fence unlocked image identity mismatch')
        if any(not callable(callback) for callback in (memory_read, registers, bus_snapshot)):
            raise ValueError('Opaque IDLE EMI fence requires ordinary memory, registers and bus metadata callbacks')
        self.enabled, self._read, self._regs, self._bus = enabled, memory_read, registers, bus_snapshot
        self._next_step = self._last_pc = self._entry = self._sp = self._flags = self._bus_proof = None
        self._store_seen = False
        self.admitted_reads = self.completed_discards = self.native_known_stores = 0
        self._last_dma_reads = 0
        self._first_sp = None

    @property
    def sequence_pending(self):
        return self._next_step is not None

    @staticmethod
    def _matches(state, expected):
        return isinstance(state, Mapping) and all(type(state.get(key)) is type(value) and state[key] == value
                                                  for key, value in expected.items())

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _copied(self, address, source, size):
        expected = self._image[source - 0x08000000:source - 0x08000000 + size]
        _guard(self._ordinary(source, size) == expected and self._ordinary(address, size) == expected,
               'external IDLE helper, literal pool or copied clock veneer changed')

    def _metadata(self):
        state = self._bus()
        _guard(self._matches(state, dict(coherent_memory=True, pending_flash_restores=0)),
               'synchronous coherent memory with no pending mapped NOR restorations is required')
        dma, flash = state.get('dma'), state.get('flash')
        _guard(self._matches(dma, dict(global_status_address=0x80030000,
            global_status_access_width=4, global_status=0, accepted_dma_starts=0)),
            'documented DMA idle owner with no accepted transfer starts is required')
        reads = dma.get('global_status_reads')
        _guard(type(reads) is int and reads > 0, 'a real native global DMA-status read is required')
        _guard(isinstance(flash, Mapping) and flash.get('state') == 'ARRAY'
               and type(flash.get('policy')) is str and flash['policy'] in FLASH_POLICIES,
               'NOR must be in normal array mode under its bounded synchronous completion policy')
        counts = {key: flash.get(key) for key in (
            'program_requests', 'programmed_halfwords', 'erase_requests', 'erased_sectors')}
        _guard(all(type(value) is int and value >= 0 for value in counts.values())
               and counts['program_requests'] == counts['programmed_halfwords']
               and counts['erase_requests'] == counts['erased_sectors'],
               'all accepted bounded NOR operations must already be committed')
        return dict(dma_reads=reads, flash_policy=flash['policy'], **counts)

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or type(address) is int and not ADDRESS <= address < PAGE_END:
            return None
        _guard(type(address) is int and address == ADDRESS and type(width) is int and width == 2
               and type(pc) is int and pc == READ_PC and not self.sequence_pending,
               'only the exact native discarded halfword fence read is supported on this page')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x28 <= 0x4000A000,
               'native IDLE frame is outside bounded SRAM')
        entry = tuple(self._regs(index) for index in range(15))
        # Only the one-time prologue seeds R3=0x34; later loops carry a native
        # elapsed-qbit count. Preserve its actual value throughout the tail.
        _guard(all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in entry)
               and entry[0] == ADDRESS and entry[1] == 0x303 and entry[2] == 0x80000300
               and entry[4] <= 4999 and entry[6] == 1
               and entry[7] == 0x4000612C and entry[13] == sp and entry[14] == 0x40000E93
               and type(self._regs(15)) is int and self._regs(15) == READ_PC
               and (r2 is None or type(r2) is int and r2 == entry[2]),
               'native IDLE fence source/context registers changed')
        self._copied(HELPER, HELPER_SOURCE, HELPER_SIZE)
        self._copied(VENEER, VENEER_SOURCE, VENEER_SIZE)
        _guard(int.from_bytes(self._ordinary(sp + 0x24, 4), 'little') == SAVED_RETURN
               and self._ordinary(0x40006138, 4) == b'\0\0\0\0',
               'native IDLE caller or zero DCM-disable guard changed')
        proof = self._metadata()
        _guard(proof['dma_reads'] > self._last_dma_reads,
               'a repeated IDLE fence requires a new native global DMA-status observation')
        self._entry, self._sp, self._bus_proof = entry, sp, proof
        self._next_step, self._last_pc, self._flags = 0, None, None
        self._store_seen = False
        self.admitted_reads += 1
        if self._first_sp is None:
            self._first_sp = sp
        return 0  # Opaque nonessential representative, not physical bus data or an acknowledgement.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(type(pc) is int and pc == FOLLOWING_PCS[self._next_step] and sp == self._sp,
               'native IDLE fence tail diverged before the unknown scalar was discarded')
        self._copied(pc, HELPER_SOURCE + pc - HELPER, 2)
        _guard(type(cpsr) is int and 0 <= cpsr <= 0xFFFFFFFF and type(r0) is int and r0 == 0
               and type(self._regs(0)) is int and self._regs(0) == r0
               and type(r1) is int and r1 == self._entry[1]
               and type(r2) is int and r2 == self._entry[2],
               'representative scalar or native context arguments changed')
        _guard(all(type(self._regs(index)) is int and self._regs(index) == self._entry[index]
                   for index in range(1, 15)), 'native IDLE context registers changed')
        if pc == STORE_PC:
            _guard(cpsr & 0xF00000FF == 0xF3, 'native masked IDLE entry flags changed')
            self._flags = cpsr
        else:
            expected = self._flags if pc == MOV_PC else self._flags & ~0xF0000000 | 0x40000000
            _guard(self._store_seen and cpsr == expected
                   and self._ordinary(KNOWN_STORE, 4) == b'\1\0\0\0',
                   'native known state1 store or scalar/flags clobber was not observed')
        self._last_pc = pc
        if pc == CLOBBER_PC:
            _guard(self._metadata() == self._bus_proof,
                   'synchronous bus proof changed during the native fence tail')
            self._last_dma_reads = self._bus_proof['dma_reads']
            self._next_step = None
            self.completed_discards += 1
        else:
            self._next_step += 1

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        _guard(not self._store_seen and self._last_pc == STORE_PC and type(pc) is int and pc == STORE_PC
               and type(address) is int and address == KNOWN_STORE and type(size) is int and size == 4
               and type(value) is int and value == 1 and self._regs(13) == self._sp,
               'only the real native unrelated full state1 store may occur during the fence tail')
        self._store_seen = True
        self.native_known_stores += 1

    def write_override(self, address, width, value, *, pc, sp=None):
        _guard(not self.sequence_pending, 'unexpected device write during the native fence tail')
        _guard(not self.enabled or type(address) is int and not ADDRESS <= address < PAGE_END,
               'the nonexistent-address fence page has no writable storage')
        return False

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: exact IDLE synchronous EMI-drain fence with discarded opaque read',
            enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256, address=ADDRESS, read_pc=READ_PC,
            bus_fence_kind='nonexistent-address cache-bypass dummy read before dynamic clock switching',
            source='family l1/l1c/idle_task.c:364-370; actual copied native IDLE sequence',
            sequence_pending=self.sequence_pending, admitted_reads=self.admitted_reads,
            completed_discards=self.completed_discards, native_known_stores=self.native_known_stores,
            first_frame_sp=self._first_sp, last_frame_sp=self._sp, last_completed_dma_read_count=self._last_dma_reads,
            last_bus_proof=None if self._bus_proof is None else dict(self._bus_proof),
            representative=0 if self.admitted_reads else None, native_instructions_to_clobber=3,
            persistent_unknown_ram='none; unknown read is never stored',
            physical_read_data_cache_alias_and_bus_latency='UNKNOWN',
            physical_acknowledgement='not supplied; current synchronous model has no deferred operation',
            generic_page_reads_writes_and_memory_aliases='unsupported')

"""Discarded IRQ-side EMI drain before native fast-clock recovery.

This does not alias reserved memory or supply a bus acknowledgement. It uses
the same synchronous coherent bus/NOR and no-DMA-start proof as the IDLE fence.
"""
from .opaque_idle_emi_fence import OpaqueIdleEMIFenceRead, ADDRESS, VENEER, VENEER_SOURCE, VENEER_SIZE
from .provisioning import UNLOCKED_SHA256
from phoneemu.errors import Trap


READ_PC, MOV_PC, CLOBBER_PC = 0x40000F7E, 0x40000F80, 0x40000F82
HELPER, HELPER_SOURCE, HELPER_SIZE = 0x40000F48, 0x0827D4D8, 0x50
CALLER, CALLER_SOURCE, CALLER_SIZE = 0x40000D78, 0x0827D308, 0x50
FOLLOWING_PCS = (MOV_PC, CLOBBER_PC)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque IRQ EMI recovery fence: ' + detail)


class OpaqueIdleEMIRecoveryRead(OpaqueIdleEMIFenceRead):
    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or pc != READ_PC:
            return None  # The distinct first IDLE fence retains its own exact page/PC contract.
        _guard(type(address) is int and type(pc) is int and type(width) is int and width == 2
               and not self.sequence_pending and self.admitted_reads == self.completed_discards,
               'only the exact native IRQ halfword drain after its prior discard is supported')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x28 <= 0x4000A000,
               'native IRQ recovery frame is outside bounded SRAM')
        entry = tuple(self._regs(index) for index in range(15))
        expected = {0: ADDRESS, 1: 0x13, 2: 0, 3: 0x40000E40, 4: 0x4000612C,
                    5: 1, 6: 0, 7: 0x4000612C, 12: 0x080D6B31, 13: sp, 14: 0x40000DAC}
        _guard(all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in entry)
               and all(entry[index] == value for index, value in expected.items())
               and type(self._regs(15)) is int and self._regs(15) == READ_PC
               and (r2 is None or type(r2) is int and r2 == entry[2]),
               'native post-sleep IRQ source/context registers changed')
        for region in ((HELPER, HELPER_SOURCE, HELPER_SIZE), (CALLER, CALLER_SOURCE, CALLER_SIZE),
                       (VENEER, VENEER_SOURCE, VENEER_SIZE)):
            self._copied(*region)
        self._frame = self._ordinary(sp, 0x28)
        for offset, return_address in ((0x1C, 0x40000DAC), (0x20, 0x40000E44), (0x24, 0x080D6B31)):
            _guard(int.from_bytes(self._frame[offset:offset + 4], 'little') == return_address,
                   'native IRQ recovery caller, interrupted return or saved clock wrapper changed')
        _guard(self._ordinary(0x40006130, 4) == b'\3\0\0\0',
               'native recovery must already have authored DCM state3')
        self._bus_proof = self._metadata()  # No fresh DMA read occurs on this IRQ-side path.
        self._entry, self._sp, self._next_step, self._flags = entry, sp, 0, None
        self.admitted_reads += 1
        return 0  # Purely nonessential; physical EMI data and drain latency remain UNKNOWN.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(type(pc) is int and pc == FOLLOWING_PCS[self._next_step] and sp == self._sp,
               'IRQ recovery fence diverged before the known scalar/flags clobber')
        _guard(type(self._regs(15)) is int and self._regs(15) == pc,
               'native instruction observer does not match the current recovery PC')
        self._copied(pc, HELPER_SOURCE + pc - HELPER, 2)
        expected_r0 = 0 if pc == MOV_PC else 3
        _guard(type(r0) is int and r0 == expected_r0 and type(self._regs(0)) is int and self._regs(0) == r0
               and type(r1) is int and r1 == self._entry[1] and type(r2) is int and r2 == self._entry[2]
               and all(type(self._regs(index)) is int and self._regs(index) == self._entry[index]
                       for index in range(1, 15)),
               'opaque scalar or preserved native IRQ context changed')
        _guard(type(cpsr) is int and 0 <= cpsr <= 0xFFFFFFFF and cpsr & 0xF00000FF == 0xB2,
               'native masked Thumb-IRQ context or known NZCV flags changed')
        _guard(self._ordinary(self._sp, 0x28) == self._frame
               and self._ordinary(0x40006130, 4) == b'\3\0\0\0',
               'native IRQ frame or preexisting state3 changed during the store-free tail')
        if pc == MOV_PC:
            self._flags = cpsr
            self._next_step = 1
        else:
            _guard(cpsr == self._flags and self._metadata() == self._bus_proof,
                   'known MOVS3 clobber or synchronous bus provenance changed')
            self._next_step = None
            self.completed_discards += 1

    def observe_guest_write(self, address, size, value, *, pc):
        _guard(not self.sequence_pending, 'unexpected guest write during the store-free IRQ recovery tail')

    def write_override(self, address, width, value, *, pc, sp=None):
        _guard(not self.sequence_pending, 'unexpected Board write during the store-free IRQ recovery tail')
        return False  # The original fence/page owner keeps reserved-page writes diagnostic.

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: exact IRQ synchronous EMI-drain with discarded opaque read',
            enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256,
            address=ADDRESS, read_pc=READ_PC, sequence_pending=self.sequence_pending,
            admitted_reads=self.admitted_reads, completed_discards=self.completed_discards,
            discarded_register_and_flags_verified=bool(self.admitted_reads) and not self.sequence_pending,
            last_frame_sp=self._sp, representative=0 if self.admitted_reads else None,
            native_instructions_to_clobber=1, persistent_unknown_ram='none; no stores',
            last_bus_proof=None if self._bus_proof is None else dict(self._bus_proof),
            dma_scope='known owner with no accepted starts; no fresh DMA status read is invented in IRQ recovery',
            physical_read_data_cache_alias_and_bus_latency='UNKNOWN',
            physical_acknowledgement='not supplied; current synchronous model has no deferred operation',
            generic_page_reads_writes_and_memory_aliases='unsupported')

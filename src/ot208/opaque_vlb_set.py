"""Exact native OR8 convergence, without learning physical VLB bit3."""
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC, STORE_PC = 0x80400018, 0x0818552A, 0x08185530
FOLLOWING_PCS = (0x0818552C, 0x0818552E, STORE_PC, 0x08185532)
KNOWN_MASK, UNKNOWN_MASK = 0xFFF7, 8
SOURCES, DESTINATIONS = (0x6248E, 0x626AA), (0x68107E94, 0x68107EEE)
CODE_WINDOWS = ((0x081854DC, 0x68), (0x0819CD18, 8), (0x0810BCD8, 0x48),
                (0x081B6E44, 0x3C), (0x0810B918, 0x58))
SAVED_RETURNS = ((0x0C, 0x0819CD1F), (0x14, 0x0810BD09),
                 (0x24, 0x081B6E7B), (0x2C, 0x0810B965), (0x4C, 0x0813CE6D))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 bounded VLB OR8 request: ' + detail)


class OpaqueAFEVLBSet:
    """A disabled-by-default, single verified MED request observation.

    The only legal unknown lane is bit3. Both permitted read values0/8 become
    the same MCU-authored8 before the store. Board owns the partial update;
    this guard never writes guest memory, learns bit3 or supplies audio output.
    """
    def __init__(self, firmware_data, *, memory_read, afe_snapshot, runtime_copy_snapshot,
                 record_partial, word_known_mask, registers, enabled=False, record_profile=None,
                 runtime_current_copy_snapshot=None, record_followup=None):
        if type(enabled) is not bool:
            raise ValueError('Opaque VLB OR8 enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque VLB OR8 requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque VLB OR8 unlocked image identity mismatch')
        if any(not callable(callback) for callback in (memory_read, afe_snapshot, runtime_copy_snapshot,
                record_partial, word_known_mask, registers)):
            raise ValueError('Opaque VLB OR8 requires ordinary memory, state and partial-word callbacks')
        if record_profile is not None and not callable(record_profile):
            raise ValueError('Opaque profile VLB OR8 requires an optional native request publisher')
        if any(value is not None and not callable(value)
               for value in (runtime_current_copy_snapshot, record_followup)):
            raise ValueError('Opaque followup VLB OR8 requires optional copy/publisher callbacks')
        self.enabled, self._read = enabled, memory_read
        self._afe, self._copies = afe_snapshot, runtime_copy_snapshot
        self._record, self._known, self._registers = record_partial, word_known_mask, registers
        self._issued = False
        self._step = self._sp = self._last_pc = None
        self._board_store = self._global_store = False
        self._other_registers = self._initial_r1 = None
        self._record_profile, self._profile_set = record_profile, None
        self._current_copies, self._record_followup = runtime_current_copy_snapshot, record_followup
        self._profile_sets = None

    @property
    def sequence_pending(self):
        return (self._step is not None or self._profile_set is not None and self._profile_set['step'] is not None
            or bool(self._profile_sets) and self._profile_sets[-1]['step'] is not None)

    @staticmethod
    def _matches(state, expected):
        return isinstance(state, dict) and all(type(state.get(key)) is type(value) and state[key] == value
                                               for key, value in expected.items())

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0
            and any(start <= address < address + size <= end for start, end in (
                (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary memory capture is incomplete')
        return bytes(data)

    def _word(self, address):
        return int.from_bytes(self._ordinary(address, 4), 'little')

    def _unchanged(self, address, size):
        _guard(self._ordinary(address, size) == self._image[address - 0x08000000:address - 0x08000000 + size],
               'native helper, caller or literal pool changed')

    def _context(self, sp):
        _guard(type(sp) is int and not sp & 3 and 0 <= sp < sp + 0x50 <= 0x100000,
               'only the observed ordinary-RAM MED frame is supported')
        frame = self._ordinary(sp, 0x50)
        _guard(all(int.from_bytes(frame[offset:offset + 4], 'little') == saved
                   for offset, saved in SAVED_RETURNS), 'native MED caller chain changed')
        _guard(frame[:12] == bytes(12) and int.from_bytes(frame[0x10:0x14], 'little') == 0x8330
            and self._word(0x8330) == 0x62374, 'native index0 source context changed')
        _guard(self._ordinary(0x45BA8, 1) == b'\1' and self._ordinary(0x45C00, 1) == b'\0',
               'native coefficient helper admission flags changed')
        tcb = self._word(0x40006594)
        data = self._ordinary(tcb, 0x60)
        word = lambda offset: int.from_bytes(data[offset:offset + 4], 'little')
        _guard(word(0xC) == 0x5441534B and data[0x10:0x14] == b'MED\0'
            and word(0x5C) == 0x081ED355 and word(0x24) == 0x274B0
            and word(0x30) == 0xBF8 and word(0x24) <= sp < sp + 0x50 <= word(0x24) + word(0x30),
            'current native TASK is not the observed MED stack/entry')
        for window in CODE_WINDOWS:
            self._unchanged(*window)

    def _ready(self, sp):
        afe = self._afe()
        request = afe.get('iir_request') if isinstance(afe, dict) else None
        _guard(self._matches(request, dict(enabled=True, requests=1, native_zero_overwrites=0,
            known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK, current_bus_word=0,
            opaque_masked_clears=1)), 'the earlier native request/partial-clear knowledge is required')
        registers = afe.get('registers') if isinstance(afe, dict) else None
        _guard(isinstance(registers, dict) and all(type(registers.get(f'{address:08x}')) is int
            and registers[f'{address:08x}'] == 0 for address in (0x80400000, ADDRESS, 0x80400020)),
            'known VLB representative or disabled AFE operation controls changed')
        copies = self._copies()
        _guard(self._matches(copies, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            writes=90, expected_writes=90, complete=True, completed_copies=1, total_writes=90,
            frame_sp=sp, words_per_stage=45)), 'the first genuine completed runtime FIR pair is required')
        _guard(copies.get('sources') == list(SOURCES) and copies.get('destinations') == list(DESTINATIONS)
            and copies.get('captured_sha256_le16') == [hashlib.sha256(self._ordinary(source, 90)).hexdigest()
                                                     for source in SOURCES],
            'completed runtime FIR source/destination/hash proof changed')

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS:
            return None
        if self._issued:
            if self._profile_set is not None:
                from .vlb_profile_followup import read
                return read(self,address,width,pc=pc,sp=sp,r2=r2)
            from .vlb_profile_set import read
            return read(self,address,width,pc=pc,sp=sp,r2=r2)
        mask = self._known(ADDRESS)
        if type(mask) is int and mask == 0xFFFF:
            return None
        _guard(type(mask) is int and mask == KNOWN_MASK, 'only unknown bit3 is nonessential here')
        _guard(type(width) is int and width == 2 and type(pc) is int and pc == READ_PC
            and type(r2) is int and r2 == ADDRESS and self._registers(2) == ADDRESS,
            'only the exact native halfword OR8 read is supported')
        self._context(sp)
        self._ready(sp)
        others = {index: self._registers(index) for index in (*range(3, 13), 14)}
        _guard(all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in others.values())
            and self._registers(13) == sp and type(self._registers(1)) is int,
            'native register capture is invalid')
        self._initial_r1, self._other_registers = self._registers(1), others
        self._issued, self._step, self._sp = True, 0, sp
        return 0  # Representative only: the exact OR8 kills the sole unknown lane.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if self._profile_sets and self._profile_sets[-1]['step'] is not None:
            from .vlb_profile_followup import observe_instruction
            return observe_instruction(self,pc,r0=r0,r1=r1,r2=r2,cpsr=cpsr,sp=sp)
        if self._profile_set is not None and self._profile_set['step'] is not None:
            from .vlb_profile_set import observe_instruction
            return observe_instruction(self,pc,r0=r0,r1=r1,r2=r2,cpsr=cpsr,sp=sp)
        if not self.sequence_pending:
            return
        _guard(pc == FOLLOWING_PCS[self._step] and sp == self._sp,
               'native OR8 instruction/frame diverged')
        self._unchanged(pc, 2)
        _guard(type(r2) is int and r2 == ADDRESS
            and all(self._registers(index) == value for index, value in self._other_registers.items()),
            'native OR8 changed unrelated registers')
        if pc == 0x0818552C:
            _guard(type(r0) is int and r0 == 0 and r1 == self._initial_r1,
                   'read representative escaped before the native mask load')
        elif pc == 0x0818552E:
            _guard(type(r0) is int and r0 == 0 and type(r1) is int and r1 == 8,
                   'native OR8 mask load changed')
        else:
            _guard(type(r0) is int and r0 == 8 and type(r1) is int and r1 == 8
                and type(cpsr) is int and cpsr & 0xF0000000 == 0x20000000,
                'native OR8 did not converge to the known MCU request and flags')
        if pc == 0x08185532:
            _guard(self._board_store and self._global_store,
                   'native request lacks Board mutation or independent global observation')
            _guard(self._known(ADDRESS) == KNOWN_MASK, 'native request incorrectly learned physical bit3')
            self._step = None
        else:
            self._step += 1
        self._last_pc = pc

    def _store(self, address, width, value, pc):
        _guard(self.sequence_pending and self._last_pc == STORE_PC and pc == STORE_PC
            and address == ADDRESS and type(width) is int and width == 2
            and type(value) is int and value == 8,
            'store is not the single verified native OR8 request')

    def write_override(self, address, width, value, *, pc, sp=None):
        if self._profile_sets and self._profile_sets[-1]['step'] is not None:
            from .vlb_profile_followup import write
            return write(self,address,width,value,pc=pc,sp=sp)
        if self._profile_set is not None and self._profile_set['step'] is not None:
            from .vlb_profile_set import write
            return write(self,address,width,value,pc=pc,sp=sp)
        if not self.sequence_pending:
            return False
        _guard(address == ADDRESS, 'unrelated write before the native request completed')
        self._store(address, width, value, pc)
        _guard(not self._board_store and sp == self._sp, 'duplicate Board store or changed native frame')
        self._record(value=8, pc=STORE_PC)
        state = self._afe()
        request = state.get('iir_request') if isinstance(state, dict) else None
        _guard(self._matches(request, dict(requests=2, native_zero_overwrites=0,
            known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK, current_bus_word=8,
            opaque_masked_clears=1, opaque_masked_sets=1)),
            'AFE did not record exactly one request while preserving physical unknown bit3')
        self._board_store = True
        return True

    def observe_guest_write(self, address, size, value, *, pc):
        if self._profile_sets and self._profile_sets[-1]['step'] is not None:
            from .vlb_profile_followup import global_write
            return global_write(self,address,size,value,pc=pc)
        if self._profile_set is not None and self._profile_set['step'] is not None:
            from .vlb_profile_set import global_write
            return global_write(self,address,size,value,pc=pc)
        if not self.sequence_pending:
            return
        self._store(address, size, value, pc)
        _guard(not self._global_store, 'duplicate global write observation')
        self._global_store = True

    def snapshot(self):
        result = dict(policy='EMULATOR POLICY: bounded VLB OR8 convergence and native request observation',
            enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256, issued=self._issued,
            sequence_pending=self.sequence_pending, completed=self._issued and self._step is None,
            board_store_mutated=self._board_store, global_store_observed=self._global_store,
            frame_sp=self._sp, representative=0 if self._issued else None,
            known_mask=self._known(ADDRESS) if self._issued else None,
            physical_bit3_readback='UNKNOWN; generic reads remain diagnostic',
            effects='no physical readback, audio/filter execution, result, completion or IRQ')
        if self._profile_set is not None:
            from .vlb_profile_set import snapshot
            result['profile_set']=snapshot(self)
        if self._profile_sets is not None:
            from .vlb_profile_followup import snapshots
            result['profile_sets']=snapshots(self)
        return result

    def validate_profile_set(self):
        from .vlb_profile_set import validate
        validate(self)

    def validate_profile_sets(self):
        self.validate_profile_set()

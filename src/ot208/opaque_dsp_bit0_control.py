"""A native OR1 echo which leaves fifteen SHERIF bits unknown.

Only the MCU-authored bit becomes known. The representative never becomes a
generic DSP value, and exact native code discards its register before release.
"""
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC, STORE_PC, GATE_PC = 0x5800037A, 0x080ED02E, 0x080ED03C, 0x08196AFC
MODE_ADDRESS, CLOBBER_VALUE = 0x44378, 0x6B244
KNOWN_MASK, UNKNOWN_MASK = 1, 0xFFFE
PATH = (0x080ED030, 0x080ED032, 0x080ED034, STORE_PC, 0x080ED03E,
        0x080EFBB2, 0x080EFBB4, 0x08196AF8, 0x08196AFA, GATE_PC)
WINDOWS = ((0x080ED01C, 0x28), (0x080EFBA8, 0x1C), (0x08196AF8, 0x14),
           (0x0819A61C, 0x24))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque DSP bit0 control: ' + detail)


class OpaqueDSPBit0ControlEcho:
    def __init__(self, firmware_data, *, memory_read, registers, sherif_snapshot,
                 word_known_mask, record_partial, enabled=False, cancelled_receive_context=None):
        if type(enabled) is not bool:
            raise ValueError('Opaque DSP bit0 enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque DSP bit0 control requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque DSP bit0 control unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, sherif_snapshot,
                                          word_known_mask, record_partial)):
            raise ValueError('Opaque DSP bit0 control requires explicit ordinary-memory and metadata callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._sherif, self._mask, self._record = sherif_snapshot, word_known_mask, record_partial
        self._issued, self._completed = False, False
        self._step = self._entry = self._sp = self._frame = self._known_hash = None
        self._last_pc = None
        self._board_store = self._global_store = False
        self.configure_cancelled_receive_context(cancelled_receive_context)

    def configure_cancelled_receive_context(self, callback=None):
        if callback is not None and not callable(callback):
            raise ValueError('Cancelled receive context must be callable or None')
        self._cancelled_receive_context = callback

    def _cancelled_entry(self, entry, sp):
        """Same OR1/clobber, after the proved native cancel and old output tail."""
        if self._cancelled_receive_context is None:return False
        source=self._cancelled_receive_context()
        _guard(isinstance(source,dict), 'the native cancellation sources are missing')
        runtime,receive=source.get('requests'),source.get('receive')
        _guard(isinstance(runtime,dict) and isinstance(receive,dict), 'the native old-job histories are missing')
        from .native_receive_job_cancellation import validated_cancellation, validate_live_drain, digest
        records=runtime.get('requests');pre=validated_cancellation(source.get('cancellation'),records)
        _guard(pre is not None and pre['effective_target']==pre['source_request_count']+4
            and runtime.get('request_count')==runtime.get('pending_request_count')==pre['effective_target']
            and receive.get('next_logical_serial')==pre['source_request_count'] and receive.get('next_word_index')==0
            and receive.get('issued_test_words')==3*(pre['source_request_count']-5)
            and receive.get('native_job_state',{}).get('native_cancellation_sha256')==digest(source['cancellation'])
            and all(record.get('native_job',{}).get('native_cancellation_sha256')==digest(source['cancellation'])
                    for record in records[pre['source_request_count']:]),
            'mode1 is limited to the actual cancelled-job output tail and completed old triplets')
        validate_live_drain(self._read,pre)
        _guard(self._word(0x458AC)==pre['source_request_count']-1
            and self._word(0x45868)==pre['native_job_words'][6]
            and self._word(0xFB34+0x60)==1,
            'the original result FIFO and exact native callback invocation changed')
        expected={0:0x58000360,1:1,4:MODE_ADDRESS,5:0xFB34,6:0,10:0x400054B0,
                  12:0x08196C11,13:sp,14:0x080EFBB3}
        task=self._word(0x40006594)
        _guard(all(type(value) is int and 0<=value<=0xFFFFFFFF for value in entry)
            and all(entry[n]==value for n,value in expected.items()) and not task&3
            and 0<task<task+0x30<=0x100000 and entry[11]==task-4
            and self._word(task+0x0C)==0x5441534B and self._ordinary(task+0x10,4)==b'MMI\0'
            and self._word(task+0x28)==entry[11],
            'the actual native mode1 operand, interrupt stack and interrupted MMI frame changed')
        # R2/R3/R7/R8/R9 are inherited values unused by this native leaf/caller.
        # The ordinary observer seals and preserves all of them until clobber.
        return True

    @property
    def sequence_pending(self):
        return self._step is not None

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'proof source is not bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
            'ordinary-memory proof is incomplete')
        return bytes(data)

    def _word(self, address):
        return int.from_bytes(self._ordinary(address, 4), 'little')

    def _code(self):
        for address, size in WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                'native echo, caller or clobber code/literal changed')

    def _metadata(self, expected_mask):
        state = self._sherif()
        _guard(isinstance(state, dict) and state.get('enabled') is True and state.get('active') is True
            and state.get('firmware_sha256') == UNLOCKED_SHA256,
            'the active authoritative MCU SHERIF handoff is required')
        mask = self._mask(ADDRESS)
        _guard(type(mask) is int and mask == expected_mask,
            'the source word has unexpected known bits or a stale partial update')
        full_hash = state.get('full_known_words_sha256')
        _guard(isinstance(full_hash, str) and len(full_hash) == 64,
            'full-known data provenance is unavailable')
        if self._known_hash is not None:
            _guard(full_hash == self._known_hash, 'unrelated fully known SHERIF data changed')
        if expected_mask:
            _guard(state.get('partial_words', {}).get(ADDRESS) ==
                dict(representative=1, known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK),
                'the echo must retain all fifteen unknown bits in the same word')
        return full_hash

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or self._issued:
            return None
        _guard(all(type(v) is int for v in (address, width, pc, sp)) and width == 2 and pc == READ_PC
            and not self.sequence_pending, 'only the first exact native OR1 halfword echo is supported')
        _guard(not sp & 3 and 0x400054B0 <= sp < sp + 0x50 <= 0x40005CB0,
            'the native interrupt frame is outside its observed SRAM stack')
        entry = tuple(self._regs(n) for n in range(15))
        expected = (0x58000360, 1, 0x80230000, 1, MODE_ADDRESS, 0xFB34, 0, 0x24830,
                    0, 0, 0x400054B0, 0x2485C, 0x08196C11, sp, 0x080EFBB3)
        _guard(all(type(v) is int for v in entry) and (entry == expected or self._cancelled_entry(entry,sp))
            and self._regs(15) == READ_PC
            and (r2 is None or type(r2) is int and r2 == entry[2]),
            'native mode1 caller or register context changed')
        _guard(self._ordinary(MODE_ADDRESS, 1) == b'\1'
            and all(self._word(sp + offset) == value for offset, value in
                ((4, 0x0819A63B), (0x1C, 0x080EF065), (0x34, 0x0819A26B),
                 (0x3C, 0x40000E63), (0x44, 0x08127069))),
            'native mode byte or saved caller chain changed')
        self._code()
        known_hash = self._metadata(0)
        self._entry, self._sp, self._frame, self._known_hash = entry, sp, self._ordinary(sp, 0x50), known_hash
        self._issued, self._step = True, 0
        return 0  # Opaque representative only; no initial bit is learned.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        step = self._step
        expected = list(self._entry)
        expected[0] = 0x58000360 if step < 6 else 1
        expected[1] = 0 if step < 2 else 1 if step < 8 else CLOBBER_VALUE
        expected[2] = self._entry[2] if step == 0 else 1
        expected[14] = 0x080EFBB3 if step < 7 else 0x080EFBB9
        flags = 0x60000033 if step == 0 else 0x80000033 if pc == GATE_PC else 0x20000033
        _guard(all(type(v) is int for v in (pc, r0, r1, r2, cpsr, sp)) and pc == PATH[step]
            and self._regs(15) == pc and sp == self._sp
            and tuple(self._regs(n) for n in range(15)) == tuple(expected)
            and (r0, r1, r2) == tuple(expected[:3]) and cpsr == flags,
            'native scalar, flags or preserved register context escaped before the clobber')
        self._code()
        _guard(self._ordinary(self._sp, 0x50) == self._frame and self._ordinary(MODE_ADDRESS, 1) == b'\1',
            'the native frame or known mode source changed')
        if step >= 4:
            _guard(self._board_store and self._global_store,
                'the native echo requires both Board and global store observations')
        self._metadata(1 if self._global_store else 0)
        self._last_pc = pc
        if pc == GATE_PC:
            self._completed, self._step = True, None
        else:
            self._step += 1

    def _store(self, address, width, value, pc, sp):
        _guard(self.sequence_pending and self._last_pc == STORE_PC
            and all(type(v) is int for v in (address, width, value, pc, sp))
            and (address, width, value, pc, sp) == (ADDRESS, 2, 1, STORE_PC, self._sp),
            'only the actual native same-word OR1 echo is allowed before the clobber')

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.sequence_pending:
            return False
        self._store(address, width, value, pc, sp)
        _guard(not self._board_store, 'duplicate Board store observation')
        self._board_store = True
        return True

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        self._store(address, size, value, pc, self._regs(13))
        _guard(not self._global_store, 'duplicate global store observation')
        self._record(value=1, pc=STORE_PC)
        self._global_store = True
        self._metadata(1)

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256,
            policy='EMULATOR POLICY: exact native same-word OR1 echo with persistent unknown high15',
            address=ADDRESS, read_pc=READ_PC, store_pc=STORE_PC, clobber_gate=GATE_PC,
            issued=self._issued, sequence_pending=self.sequence_pending, completed=self._completed,
            board_store_validated=self._board_store, global_store_observed=self._global_store,
            known_mask=1 if self._global_store else 0, unknown_mask=UNKNOWN_MASK if self._global_store else 0xFFFF,
            representative=0 if self._issued else None, known_mode=1,
            physical_initial_word_and_dsp_producer='UNKNOWN',
            effects='same-word echo only; no DSP result, reset value, acknowledgement or ordinary RAM taint')

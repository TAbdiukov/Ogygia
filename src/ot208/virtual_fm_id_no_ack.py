"""Default-off address NACK for the final native startup FM ID probe.

Only GPIO46's sampled bit is an explicit virtual input. The native mask kills
the other fifteen DIN3 lanes; no tuner byte, GPIO latch or guest RAM is authored.
"""
from copy import deepcopy
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC, GATE_PC = 0x80120120, 0x080E35FC, 0x080E3610
BIT_MASK, STACK, STACK_SIZE, TASK_ENTRY = 0x4000, 0x28490, 0x1000, 0x08031D99
CALLER, MUTEX_STATE = 0x081AAB3B, 0xAC5C4
PATH = (0x080E35FE, 0x080E3600, 0x080E360A, 0x080E360C, 0x080E360E, GATE_PC)
WINDOWS = ((0x080E3490, 0xD0), (0x080E3560, 0xE4), (0x0818F85C, 0xC0),
    (0x08100D58, 0x70), (0x081AAAE4, 0x60), (0x081907BC, 0xCC),
    (0x08122E00, 0x34), (0x08122FA4, 0x34), (0x081A54F4, 0x30),
    (0x08231B78, 2))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual FM ID address NACK: ' + detail)


def _matches(state, fields):
    return isinstance(state, dict) and all(type(state.get(key)) is type(value)
        and state[key] == value for key, value in fields.items())


def _address_tail():
    result = []
    for index, bit in enumerate((0, 0, 1, 0, 0, 0, 0, 0)):
        result.append((0x801200E8, 2, 0x2000, 0x0818F8FE))
        if index == 0:
            result.append((0x80120024, 2, 0x4000, 0x080E3536))
        result.extend(((0x801200E4 if bit else 0x801200E8, 2, 0x4000,
                        0x0818F8F2 if bit else 0x0818F8FE),
                       (0x801200E4, 2, 0x2000, 0x0818F8F2)))
    result.extend(((0x801200E8, 2, 0x2000, 0x0818F8FE),
        (0x80120028, 2, 0x4000, 0x080E3542),
        (0x801200E4, 2, 0x2000, 0x0818F8F2)))
    return tuple(result)


ADDRESS_WRITE_TAIL = _address_tail()


class VirtualFMIDNoAck:
    def __init__(self, firmware_data, *, memory_read, registers, gpio_snapshot,
                 mmio_history, legacy_snapshot, enabled=False):
        if type(enabled) is not bool or any(not callable(fn) for fn in
                (memory_read, registers, gpio_snapshot, mmio_history, legacy_snapshot)):
            raise ValueError('FM ID NACK requires a boolean and explicit native proof callbacks')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('FM ID NACK requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('FM ID NACK external unlocked image identity mismatch')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._gpio, self._history, self._legacy = gpio_snapshot, mmio_history, legacy_snapshot
        self._reads = self._completed = 0
        self._step = self._sp = self._entry = self._frame = self._proof = None
        self._last_write_epoch = self._legacy_proof = None
        self._records = []

    @property
    def sequence_pending(self):
        return self._step is not None

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'proof source is not bounded ordinary memory')
        value = self._read(address, size)
        _guard(isinstance(value, (bytes, bytearray, memoryview)) and len(value) == size,
            'ordinary-memory proof is incomplete')
        return bytes(value)

    def _word(self, address):
        return int.from_bytes(self._ordinary(address, 4), 'little')

    def _code(self):
        for address, size in WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                'native GPIO, serial, ID caller code or pin literals changed')
        _guard(self._ordinary(0x08231B78, 2) == b'\xAD\xAE',
            'the generic startup clock/data pin pair changed')

    def _legacy_now(self):
        state = self._legacy()
        fields = dict(enabled=True, firmware_sha256=UNLOCKED_SHA256, sequence_pending=False,
            admitted_reads=2625, completed_masks=2625, fully_sampled_commands=375,
            native_command_limit=375, startup_rmw_probes_enabled=True,
            remaining_startup_probes_enabled=True, physical_known_mask=0)
        _guard(_matches(state, fields), 'the complete 375-command native legacy startup is required')
        return {key: state[key] for key in fields}

    def _request(self, sp):
        _guard(self._reads == self._completed and self._reads < 6,
            'only six ordered final ID address attempts are prepared')
        _guard(type(sp) is int and not sp & 3 and STACK <= sp < sp + 0x100 <= STACK + STACK_SIZE,
            'the ID GPIO sampling frame is outside the native MMI stack')
        entry = tuple(self._regs(n) for n in range(15))
        required = {0: ADDRESS, 4: 46, 5: 0, 7: 0x40644, 10: STACK,
                    11: STACK + STACK_SIZE - 4, 13: sp, 14: CALLER}
        _guard(all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in entry)
            and all(entry[n] == value for n, value in required.items())
            and type(self._regs(15)) is int and self._regs(15) == READ_PC,
            'the exact generic FM ID GPIO reader/register context changed')
        _guard(self._word(0x40006594) == 0x29490, 'the current native task is not MMI')
        task = self._ordinary(0x29490, 0x60)
        _guard(task[0x10:0x14] == b'MMI\0' and all(
            int.from_bytes(task[off:off + 4], 'little') == value for off, value in
            ((0xC, 0x5441534B), (0x24, STACK), (0x30, STACK_SIZE), (0x5C, TASK_ENTRY))),
            'native MMI registration changed')
        fields = {0x14: 0xFFFFFFFF, 0x18: 0x08231B78, 0x1C: 0x08231B79,
            0x20: 0x20, 0x24: CALLER, 0x2C: self._reads, 0x30: sp + 0x6C,
            0x34: 0x20, 0x38: 0x21, 0x3C: 0x08190809, 0x40: 1,
            0x44: 0x20, 0x48: sp + 0x68, 0x4C: sp + 0x6C, 0x50: 1,
            0x54: sp + 0x78, 0x64: 0x08122E1B, 0x74: 0x08122FBD,
            0x7C: 0xFF, 0x84: 0x081A5505, 0x94: 0x08079A57, 0x9C: 0x08079A13}
        _guard(all(self._word(sp + off) == value for off, value in fields.items())
            and self._ordinary(sp + 0x68, 1) == b'\6'
            and self._ordinary(sp + 0x6C, 1) == b'\0'
            and self._ordinary(sp + 0x88, 1) == b'\xFA'
            and self._ordinary(MUTEX_STATE, 1) == b'\1',
            'the ordered final register06/one-byte request or native caller chain changed')
        mutex = self._word(MUTEX_STATE + 4)
        _guard(not mutex & 3 and any(start <= mutex < mutex + 4 <= end
            for start, end in ((0x1000, 0x100000), (0x40000000, 0x4000A000))),
            'native serialized generic-ID ownership is not established')
        self._code()
        legacy, proof = self._legacy_now(), self._gpio()
        if self._legacy_proof is not None:
            _guard(legacy == self._legacy_proof, 'legacy completion evidence changed')
        regs = proof.get('registers') if isinstance(proof, dict) else None
        _guard(isinstance(regs, dict) and all(type(regs.get(a)) is int for a in
                (0x80120020, 0x801200E0, 0x801200A0, 0x801201A0))
            and regs[0x80120020] & 0x6000 == 0x2000
            and regs[0x801200E0] & 0x6000 == 0x2000
            and regs[0x801200A0] & 0x6000 == 0
            and regs[0x801201A0] & 0x3C00 == 0
            and ADDRESS not in proof.get('inputs', {})
            and proof.get('write_counter_origin') in ('from-construction', 'observer-installation-baseline')
            and type(proof.get('accepted_writes')) is int and proof['accepted_writes'] >= 0,
            'released data/clock/mux state or strict unknown DIN3 changed')
        epoch = proof['accepted_writes']
        _guard(self._last_write_epoch is None or epoch >= self._last_write_epoch + len(ADDRESS_WRITE_TAIL),
            'each generic-ID sample requires a fresh complete address20 waveform')
        history = self._history()
        _guard(isinstance(history, (list, tuple)), 'native GPIO history is unavailable')
        writes = [row for row in history if isinstance(row, dict) and row.get('direction') == 'write'
            and type(row.get('address')) is int and 0x80120000 <= row['address'] < 0x80121000]
        _guard(len(writes) >= len(ADDRESS_WRITE_TAIL) and all(
            _matches(row, dict(address=a, width=w, value=v, pc=pc)) for row, (a, w, v, pc) in
            zip(writes[-len(ADDRESS_WRITE_TAIL):], ADDRESS_WRITE_TAIL)),
            'all eight generic address20 bits and release/clock stores are required')
        return entry, deepcopy(proof), epoch, legacy

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or pc != READ_PC or self._regs(14) != CALLER:
            return None  # Earlier legacy probes retain their own owner.
        _guard(not self.sequence_pending and all(type(v) is int for v in (address, width, pc)) and width == 2,
            'only the exact fresh native generic-ID halfword read is prepared')
        entry, proof, epoch, legacy = self._request(sp)
        self._entry, self._proof, self._sp = entry, proof, sp
        self._frame, self._last_write_epoch = self._ordinary(sp, 0x100), epoch
        self._legacy_proof = legacy
        self._reads, self._step = self._reads + 1, 0
        return BIT_MASK

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        step = self._step
        expected = list(self._entry)
        expected[0] = (BIT_MASK, BIT_MASK, BIT_MASK, 1, 0x80000000, 1)[step]
        expected[4] = 46 if step == 0 else 14
        flags = (0x80000033, 0x20000033, 0x20000033, 0x33, 0x80000033, 0x33)[step]
        current = tuple(self._regs(n) for n in range(15))
        _guard(all(type(v) is int for v in (pc, r0, r1, r2, cpsr, sp))
            and pc == PATH[step] and self._regs(15) == pc and sp == self._sp
            and current == tuple(expected) and r0 == current[0] and r1 == current[1] and r2 == current[2]
            and cpsr == flags and self._ordinary(sp, 0x100) == self._frame
            and self._gpio() == self._proof and self._legacy_now() == self._legacy_proof,
            'unknown DIN3 lanes escaped the exact generic-ID extraction')
        self._code()
        if pc == GATE_PC:
            self._completed += 1
            self._records.append(dict(attempt=self._completed, frame_sp=sp,
                actual_gpio_write_epoch=self._last_write_epoch,
                gpio_write_counter_origin=self._proof['write_counter_origin'],
                native_retry_counter=self._completed - 1, virtual_pin46=1,
                modeled_known_mask=BIT_MASK, native_extracted_value=1, completed_gate=GATE_PC))
            self._step = None
        else:
            self._step += 1

    def observe_guest_write(self, address, size, value, *, pc):
        _guard(not self.sequence_pending, 'no guest write is allowed before native bit extraction')

    def write_override(self, address, width, value, *, pc, sp=None):
        _guard(not self.sequence_pending, 'no device write is allowed before native bit extraction')
        return False

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256,
            policy='EMULATOR POLICY: final six generic startup FM ID address NACKs; explicit selection required',
            address=ADDRESS, read_pc=READ_PC, clobber_gate=GATE_PC, access_width=2,
            sequence_pending=self.sequence_pending, admitted_reads=self._reads,
            completed_masks=self._completed, native_attempt_limit=6,
            records=deepcopy(self._records), frame_sp=self._sp,
            modeled_known_mask=BIT_MASK, modeled_unknown_mask=0xFFFF ^ BIT_MASK,
            virtual_pin46=1, physical_known_mask=0,
            physical_pin_level_and_tuner_presence='UNKNOWN',
            effects='no tuner bytes, successful address response, GPIO latch, guest RAM, native call or assertion patch')

    def trace_snapshot(self):
        result = self.snapshot()
        records = result.pop('records')
        result.update(record_count=len(records), latest_record=records[-1] if records else None)
        return result

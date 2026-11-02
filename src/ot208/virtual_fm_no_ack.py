"""Default-off virtual NACK for finite native startup serial writes.

The physical GPIO46 level and attached peripheral remain unknown. Only bit14
of DIN3 is supplied as a deliberate virtual unacknowledged input; the other
fifteen lanes are opaque until the verified native bit extraction discards
them. No GPIO input latch, peripheral byte, register or guest RAM is written.
"""
from copy import deepcopy
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC, GATE_PC = 0x80120120, 0x080E35FC, 0x080E3610
BIT_MASK, STACK, STACK_SIZE, TASK_ENTRY = 0x4000, 0x28490, 0x1000, 0x08031D99
PATH = (0x080E35FE, 0x080E3600, 0x080E360A, 0x080E360C, 0x080E360E, GATE_PC)
WINDOWS = ((0x080E3490, 0xD0), (0x080E3560, 0xE4), (0x080DB9CC, 0x3C),
    (0x08190888, 0x4C), (0x081A6518, 0x3C), (0x08103BC0, 0x1C),
    (0x081ADDB8, 0x60), (0x081AB3F8, 0x32), (0x081AB458, 0x28),
    (0x0818F85C, 0xC0), (0x08101084, 0x18), (0x080FBDA0, 0xEE),
    (0x081A6630, 8), (0x080E45C0, 0x60), (0x080FB6F0, 0x30),
    (0x080FBA6C, 8), (0x081A6688, 0x20), (0x080FB698, 0x58),
    (0x080FB720, 0x48), (0x080FBCB8, 0xD8), (0x081A65AC, 0xDC),
    (0x081CDC5C, 0x30), (0x080C7730, 0x160))
# Raw FBDA0 startup stores, in their actual order. The native caller ignores
# each seven-attempt failure and proceeds; no register/data byte reaches a peer.
STARTUP_WRITES = ((0x00, 0x81, 0x080FBDAB), (0x18, 0x40, 0x080FBDB9),
    (0x2B, 0xE5, 0x080FBDC1), (0x2F, 0x91, 0x080FBDC9),
    (0x40, 0x01, 0x080FBDD1), (0x45, 0x39, 0x080FBDD9),
    (0x46, 0x05, 0x080FBDE1), (0x47, 0xD0, 0x080FBDE9),
    (0x48, 0x2A, 0x080FBDF1), (0x4A, 0x08, 0x080FBDF9),
    (0x00, 0x51, 0x080FBE01), (0x00, 0x01, 0x080FBE09))


def _startup_requests():
    rows = [('direct-write', reg, value, caller, None) for reg, value, caller in STARTUP_WRITES]
    later = ((0x2B, 0x30, 0, 0x080FBE19), (0x33, 0xC0, 0, 0x080FBE23),
        (0x34, 0x60, 0, 0x080FBE2D), (0x20, 8, 8, 0x080FBE37),
        (0x2E, 0x30, 0x20, 0x080FBE41), (0x3A, None, 0xFF, 0x080FBE49),
        (0x3E, None, 0x12, 0x080FBE51), (0x28, 0x80, 0x80, 0x080FBE5B),
        (0x35, 0xF, 0xF, 0x080FBE65), (0x2F, 0x38, 0x18, 0x080FBE6F),
        (0x2B, 0xC0, 0xC0, 0x080FBE79), (0x2B, 0xC0, 0xC0, 0x080FBE83),
        (0x2F, 0x38, 0x18, 0x080FBE8D))
    for reg, mask, value, caller in later:
        if mask is None:
            rows.append(('direct-write', reg, value, caller, None))
        else:
            rows.extend((('read-before-write', reg, value, caller, mask),
                         ('write-after-read', reg, value, caller, mask)))
    return tuple(rows)


STARTUP_REQUESTS = _startup_requests()


def _remaining_startup_requests():
    """Finite raw FB720 measurement schedule under native read-failure returns0."""
    rows = []
    top = ((0x081CDC73, 8), (0x08122FB7, 16), (0x081A5505, 0))
    def emit(kind, reg, value, mask, chain, *, frequency=None, sample_return=None):
        rows.append(dict(kind=kind, register=reg, value=value, mask=mask, chain=tuple(chain),
            frequency=frequency, sample_return=sample_return))
    def rmw(reg, mask, value, parent, **proof):
        emit('read-before-write', reg, value, mask, ((0x081A6695, 16),) + parent, **proof)
        emit('write-after-read', reg, value, mask, ((0x081A66A7, 16),) + parent, **proof)
    def direct(reg, value, caller):
        emit('direct-write', reg, value, None, ((caller, 8),) + top)
    for reg, value, caller in ((0x14, 0x87, 0x080FB72F), (0x3A, 0xFF, 0x080FB737),
                              (0x3E, 0x12, 0x080FB73F)):
        direct(reg, value, caller)
    for group in range(4):
        samples = ([(7600 + 800 * group + 10 * col, 0x080FBCE1) for col in range(4)]
                 + [(8400 + 800 * group - 10 * col, 0x080FBD0F) for col in range(4)])
        for frequency, sample_return in samples:
            outer = ((sample_return, 40), (0x080FB743, 8)) + top
            proof = dict(frequency=frequency, sample_return=sample_return)
            rmw(0x48, 0x80, 0x80, ((0x081A6619, 16), (0x080FB6C9, 8)) + outer, **proof)
            rmw(0, 0x30, 0x10, ((0x081A6627, 16), (0x080FB6C9, 8)) + outer, **proof)
            quotient = (frequency - 6175) // 5
            for kind, reg, value, caller in (
                ('direct-write', 7, quotient & 0xFF, 0x081A6669),
                ('read', 0x0A, None, 0x081A666F),
                ('direct-write', 0x0A, (quotient >> 8) & 3, 0x081A667F)):
                emit(kind, reg, value, None, ((caller, 8), (0x080FB6CF, 8)) + outer, **proof)
            rmw(0, 2, 1, ((0x080FB6D9, 8),) + outer, **proof)
            emit('read', 3, None, None, ((0x080FB6E5, 8),) + outer, **proof)
    for reg, mask, value, caller in ((0x3B, 0x3F, 0x1F, 0x080FBD59),
        (0x3C, 0x7F, 0x32, 0x080FBD71), (0x3D, 0xBF, 0x93, 0x080FBD8D)):
        rmw(reg, mask, value, ((caller, 40), (0x080FB743, 8)) + top)
    for reg, value, caller in ((0x14, 0x46, 0x080FB74B), (0, 1, 0x080FB753), (0, 0x11, 0x080FB75F)):
        direct(reg, value, caller)
    audio = ((0x08122FB7, 16), (0x081A5505, 0))
    rmw(0x48, 0x80, 0x80, ((0x081A6619, 16), (0x081CDC7B, 8)) + audio)
    rmw(0, 0x30, 0x10, ((0x081A6627, 16), (0x081CDC7B, 8)) + audio)
    quotient = (8750 - 6175) // 5
    for kind, reg, value, caller in (('direct-write', 7, quotient & 0xFF, 0x081A6669),
        ('read', 0x0A, None, 0x081A666F), ('direct-write', 0x0A, (quotient >> 8) & 3, 0x081A667F)):
        emit(kind, reg, value, None, ((caller, 8), (0x081CDC87, 8)) + audio)
    return tuple(rows)


REMAINING_STARTUP_REQUESTS = _remaining_startup_requests()
ALL_STARTUP_REQUESTS = STARTUP_REQUESTS + tuple((row['kind'], row['register'], row['value'],
    row['chain'][0][0], row['mask']) for row in REMAINING_STARTUP_REQUESTS)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual FM serial NACK: ' + detail)


def _matches(state, fields):
    return isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
        for k, v in fields.items())


def _address_write_tail():
    """Actual native MSB-first byte20 plus release/data sampling clock."""
    rows = []
    for bit in (0, 0, 1, 0, 0, 0, 0, 0):
        rows.append((0x80120028 if bit else 0x80120024, 2, 0x4000,
            0x080E3542 if bit else 0x080E3536))
        if not bit:
            rows.append((0x801200E8, 2, 0x4000, 0x0818F8FE))
        rows.extend(((0x801200E4, 2, 0x2000, 0x0818F8F2),
                     (0x801200E8, 2, 0x2000, 0x0818F8FE)))
    rows.extend(((0x80120028, 2, 0x4000, 0x080E3542),
                 (0x801200E4, 2, 0x2000, 0x0818F8F2)))
    return tuple(rows)


ADDRESS_WRITE_TAIL = _address_write_tail()


class VirtualFMNoAck:
    def __init__(self, firmware_data, *, memory_read, registers, gpio_snapshot, mmio_history, enabled=False):
        if type(enabled) is not bool or any(not callable(fn) for fn in
                (memory_read, registers, gpio_snapshot, mmio_history)):
            raise ValueError('Virtual FM NACK requires an explicit boolean and native memory/GPIO/history callbacks')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Virtual FM NACK requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Virtual FM NACK external unlocked image identity mismatch')
        self._enabled, self._read, self._regs = enabled, memory_read, registers
        self._gpio, self._history = gpio_snapshot, mmio_history
        self._reads, self._completed, self._step = 0, 0, None
        self._entry = self._sp = self._frame = self._proof = self._last_write_epoch = None
        self._records = []
        self._rmw_enabled = False
        self._remaining_enabled = False

    def configure_startup_rmw_probes(self, *, enabled=False):
        """Prepared later probes remain diagnostic until explicitly selected."""
        if type(enabled) is not bool:
            raise ValueError('FM startup RMW-probe selection must be boolean')
        _guard(not self.sequence_pending and self._reads == self._completed and self._reads in (0, 84)
            and (enabled or not getattr(self, '_remaining_enabled', False)),
            'startup RMW probes can be selected only before startup or after the twelve complete direct commands')
        self._rmw_enabled = enabled

    def _requests(self):
        if getattr(self, '_remaining_enabled', False):
            return ALL_STARTUP_REQUESTS
        return STARTUP_REQUESTS if getattr(self, '_rmw_enabled', False) else STARTUP_REQUESTS[:12]

    def configure_remaining_startup_probes(self, *, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('FM remaining startup-probe selection must be boolean')
        _guard(not self.sequence_pending and self._reads == self._completed and self._reads in (0, 252)
            and (not enabled or getattr(self, '_rmw_enabled', False)),
            'remaining startup probes require the explicit earlier phase and a complete0/252 boundary')
        self._remaining_enabled = enabled

    def _remaining_frame(self, plan, attempt):
        kind, reg, value, mask = (plan[k] for k in ('kind', 'register', 'value', 'mask'))
        if kind in ('read', 'read-before-write'):
            fields = {0x24: 0x080DB9E9, 0x2C: 0x080E45DD, 0x34: 7 - attempt,
                0x38: reg, 0x3C: 0xB7AA8, 0x44: 0x080FB709, 0x54: 0x080FBA73}
            if kind == 'read-before-write':
                fields.update({0x48: reg, 0x4C: mask, 0x50: value})
        else:
            fields = {0x24: 0x080DB9E9, 0x2C: 0x0819089F, 0x30: 7 - attempt,
                0x34: reg, 0x38: value, 0x3C: 0x081A6533, 0x54: 0x081A6637}
        offset = 0x5C
        for caller, frame_size in plan['chain']:
            fields[offset] = caller
            if caller == plan['sample_return']:
                fields[offset + (0x10 if caller == 0x080FBCE1 else 8)] = plan['frequency']
            offset += frame_size
        if plan['frequency'] is not None:
            _guard(self._ordinary(0xACDA0, 1) == b'\0',
                'the actual native measurement oscillator branch changed')
        return fields

    @property
    def enabled(self):
        return self._enabled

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
                'native serial, GPIO extraction or caller code changed')

    def _request(self, sp):
        requests = self._requests()
        _guard(self._completed == self._reads and self._reads < 7 * len(requests),
            'only the finite verified startup commands and seven ordered address attempts per command are prepared')
        command, attempt = self._reads // 7, self._reads % 7
        kind, register, value, caller, mask = requests[command]
        _guard(type(sp) is int and not sp & 3 and STACK <= sp < sp + 0x98 <= STACK + STACK_SIZE,
            'native MMI sampling frame is outside its registered stack')
        entry = tuple(self._regs(n) for n in range(15))
        required = {0: ADDRESS, 4: 46, 5: 0, 7: 0x40644, 10: STACK,
                    11: STACK + STACK_SIZE - 4, 13: sp, 14: 0x080DB9E9}
        _guard(all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in entry)
            and all(entry[n] == value for n, value in required.items())
            and type(self._regs(15)) is int and self._regs(15) == READ_PC,
            'native GPIO46 reader/register context changed')
        _guard(self._word(0x40006594) == 0x29490, 'the current task is not the verified MMI owner')
        task = self._ordinary(0x29490, 0x60)
        _guard(_matches(dict(magic=int.from_bytes(task[0xC:0x10], 'little'),
            stack=int.from_bytes(task[0x24:0x28], 'little'),
            size=int.from_bytes(task[0x30:0x34], 'little'),
            entry=int.from_bytes(task[0x5C:0x60], 'little')),
            dict(magic=0x5441534B, stack=STACK, size=STACK_SIZE, entry=TASK_ENTRY))
            and task[0x10:0x14] == b'MMI\0', 'native MMI registration changed')
        if command >= len(STARTUP_REQUESTS):
            expected_frame = self._remaining_frame(REMAINING_STARTUP_REQUESTS[command - len(STARTUP_REQUESTS)], attempt)
        elif kind == 'read-before-write':
            expected_frame = {0x24: 0x080DB9E9, 0x2C: 0x080E45DD, 0x34: 7 - attempt,
                0x38: register, 0x3C: 0xB7AA8, 0x44: 0x080FB709,
                0x48: register, 0x4C: mask, 0x50: value,
                0x54: 0x080FBA73, 0x5C: 0x081A6695, 0x6C: caller,
                0x74: 0x080FB727, 0x7C: 0x081CDC73, 0x84: 0x08122FB7, 0x94: 0x081A5505}
        else:
            expected_frame = {0x24: 0x080DB9E9, 0x2C: 0x0819089F, 0x30: 7 - attempt,
                0x34: register, 0x38: value, 0x3C: 0x081A6533, 0x54: 0x081A6637}
            if kind == 'write-after-read':
                expected_frame.update({0x5C: 0x081A66A7, 0x6C: caller, 0x74: 0x080FB727,
                    0x7C: 0x081CDC73, 0x84: 0x08122FB7, 0x94: 0x081A5505})
            else:
                expected_frame.update({0x5C: caller, 0x64: 0x080FB727, 0x6C: 0x081CDC73,
                    0x74: 0x08122FB7, 0x84: 0x081A5505})
        _guard(sp + max(expected_frame) + 4 <= STACK + STACK_SIZE,
            'native saved-return proof extends beyond the registered MMI stack')
        _guard(all(self._word(sp + off) == value for off, value in expected_frame.items())
            and self._ordinary(0xB7AA8, 1) == b'\1'
            and (not self._reads or self._ordinary(0xB7AA9, 1) == b'\1'),
            'the exact ordered native startup command/retry chain or previous native NACK store changed')
        self._code()
        proof = self._gpio()
        regs = proof.get('registers') if isinstance(proof, dict) else None
        _guard(isinstance(regs, dict) and all(type(regs.get(address)) is int for address in
            (0x80120020, 0x801200E0, 0x801200A0, 0x801201A0))
            and regs[0x80120020] & 0x6000 == 0x2000  # Data input, clock output.
            and regs[0x801200E0] & 0x6000 == 0x2000  # Clock high; data output latch remains low.
            and regs[0x801200A0] & 0x6000 == 0
            and regs[0x801201A0] & 0x3C00 == 0
            and ADDRESS not in proof.get('inputs', {})
            and proof.get('write_counter_origin') in ('from-construction', 'observer-installation-baseline')
            and type(proof.get('accepted_writes')) is int and proof['accepted_writes'] >= 0,
            'actual released data/high clock/native mux state or strict unknown DIN3 changed')
        epoch = proof['accepted_writes']
        _guard(self._last_write_epoch is None or epoch >= self._last_write_epoch + len(ADDRESS_WRITE_TAIL),
            'a fresh actual byte20 waveform is required for each input')
        history = self._history()
        _guard(isinstance(history, (list, tuple)), 'native MMIO history is unavailable')
        writes = [row for row in history if isinstance(row, dict) and row.get('direction') == 'write'
            and type(row.get('address')) is int and 0x80120000 <= row['address'] < 0x80121000]
        _guard(len(writes) >= len(ADDRESS_WRITE_TAIL) and all(
            _matches(row, dict(address=a, width=w, value=v, pc=pc))
            for row, (a, w, v, pc) in zip(writes[-len(ADDRESS_WRITE_TAIL):], ADDRESS_WRITE_TAIL)),
            'all eight real address20 bit stores and the native input-release/clock-high stores are required')
        return entry, deepcopy(proof), epoch

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or pc != READ_PC:
            return None
        _guard(not self.sequence_pending and all(type(v) is int for v in (address, width, pc)) and width == 2,
            'only the exact fresh native DIN3 halfword read is prepared')
        entry, proof, epoch = self._request(sp)
        self._entry, self._proof, self._sp = entry, proof, sp
        self._frame = self._ordinary(sp, min(0x100, STACK + STACK_SIZE - sp))
        self._last_write_epoch = epoch
        self._reads += 1
        self._step = 0
        return BIT_MASK  # Bit14 is virtual NACK1; all other lanes remain unlearned.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        step = self._step
        expected_r0 = (BIT_MASK, BIT_MASK, BIT_MASK, 1, 0x80000000, 1)[step]
        expected_flags = (0x80000033, 0x20000033, 0x20000033, 0x33, 0x80000033, 0x33)[step]
        current = tuple(self._regs(n) for n in range(15))
        expected = list(self._entry)
        expected[0], expected[4] = expected_r0, 46 if step == 0 else 14
        _guard(all(type(v) is int for v in (pc, r0, r1, r2, cpsr, sp))
            and pc == PATH[step] and self._regs(15) == pc and sp == self._sp
            and current == tuple(expected) and r0 == expected_r0 and r1 == current[1] and r2 == current[2]
            and cpsr == expected_flags and self._ordinary(sp, len(self._frame)) == self._frame
            and self._gpio() == self._proof,
            'the opaque DIN3 lanes or unrelated native context escaped its exact bit extraction')
        self._code()
        if pc == GATE_PC:
            self._completed += 1
            command, attempt = (self._completed - 1) // 7, (self._completed - 1) % 7
            kind, register, value, caller, mask = self._requests()[command]
            self._records.append(dict(attempt=self._completed, frame_sp=sp,
                command_id=command + 1, command_attempt=attempt + 1,
                request_kind=kind, requested_mask=mask,
                requested_register=register, requested_data=value, native_caller_return=caller,
                actual_gpio_write_epoch=self._last_write_epoch, virtual_pin46=1,
                gpio_write_counter_origin=self._proof['write_counter_origin'],
                modeled_known_mask=BIT_MASK, native_extracted_value=1, completed_gate=GATE_PC))
            self._step = None
        else:
            self._step += 1

    def observe_guest_write(self, address, size, value, *, pc):
        _guard(not self.sequence_pending, 'no guest write is allowed before complete native bit extraction')

    def write_override(self, address, width, value, *, pc, sp=None):
        _guard(not self.sequence_pending, 'no device write is allowed before complete native bit extraction')
        return False

    def snapshot(self, *, include_records=True):
        if type(include_records) is not bool:
            raise ValueError('FM NACK snapshot record selection must be boolean')
        result = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256,
            policy='EMULATOR POLICY: unacknowledged address20 only for finite verified startup writes; explicit selection required',
            read_pc=READ_PC, address=ADDRESS, access_width=2, frame_sp=self._sp,
            sequence_pending=self.sequence_pending, admitted_reads=self._reads, completed_masks=self._completed,
            native_attempt_limit=7, native_command_limit=len(self._requests()),
            startup_rmw_probes_enabled=getattr(self, '_rmw_enabled', False),
            remaining_startup_probes_enabled=getattr(self, '_remaining_enabled', False),
            fully_sampled_commands=self._completed // 7, virtual_pin46=1,
            modeled_known_mask=BIT_MASK, modeled_unknown_mask=0xFFFF ^ BIT_MASK,
            physical_known_mask=0, physical_pin_level_and_peripheral_presence='UNKNOWN',
            effects='no ACK0, peripheral/data response, GPIO input latch, guest-memory write, RTOS call or success bypass')
        if include_records:
            result['records'] = deepcopy(self._records)
        else:
            result.update(record_count=len(self._records),
                latest_record=deepcopy(self._records[-1]) if self._records else None)
        return result

    def trace_snapshot(self):
        """Constant-sized event metadata; full immutable diagnostics stay available."""
        return self.snapshot(include_records=False)

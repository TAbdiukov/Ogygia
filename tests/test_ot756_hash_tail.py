"""Owned hash-finalizer zero tail; synthetic guards are not native boot evidence."""
from collections import deque
from copy import deepcopy
import json

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import hash_tail
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_rom_library import (architectural_state, controlled_library,
    enter, seed_table_pool)  # noqa: F401
from test_ot756_rom_library import assert_success_preserves_call_state
from test_ot756_machine import firmware  # noqa: F401


STACK, OWNER, COPY, TRANSFORM = 0x39EA0, 0x03007B70, 0x03007BBC, 0x03007C08
CALLER, DIGEST = 0x03CEEA9A, 0x033BAC98
ROWS = ((0xCDBF07, 0x033FE000, 0x02FF8000, 0x502),
        (0xCDBF4F, 0x033FE502, 0x02FF8502, 0x734),
        (0xCDBF97, 0x033FF128, 0x02FF9128, 0x44),
        (0xCDBFDF, 0x033FF170, 0x02FF9170, 0x490))


def completed(caller, destination, source, size):
    return dict(operation='copy8', destination=destination, source=source,
                count=size, size=size, caller=caller,
                return_address=caller+4, status=0)


def enter_tail(machine, row=0, sp=STACK):
    """Explicit native-boundary frame/pool metadata, not executed allocation/hash."""
    assert hash_tail.CALLER == CALLER
    raw, destination, source, count = ROWS[row]
    site = enter(machine, 'copy8', destination=sp+0x9C, source=sp+0x20, count=0)
    machine.cpu.set_reg(13, sp)
    machine.cpu.set_reg(14, CALLER+5)
    for register, value in ((4, 8), (5, sp+0x80), (6, 8), (7, sp+0x18)):
        machine.cpu.set_reg(register, value)
    machine.write(sp, bytes(0x160))
    words = {0x04: sp+0x80, 0x08: 3, 0x0C: DIGEST, 0x10: 0x35,
             0x14: 0x03CEEAF3, 0x20: sp+0x128, 0x24: sp+0x13C,
             0x28: DIGEST, 0x2C: 0x03CD755B, 0x7C: 0x03CDC027,
             0xDC: TRANSFORM+0x14,
             0xE0: 0x14, 0xE4: 0x03CDBD00, 0xE8: 0x35,
             0xF0: 0x033BAC94, 0xFC: 0x03CD7615,
             0x100: sp+0x128, 0x104: sp+0x13C, 0x10C: raw+0x03000018,
             0x110: 0x03B83F1C, 0x114: TRANSFORM, 0x118: COPY,
             0x120: TRANSFORM+0x14, 0x124: destination,
             0x134: count, 0x138: 0x14, 0x15C: 0x03B48633}
    for offset, value in words.items(): machine.w32(sp+offset, value)
    # Distinct, deliberately synthetic digest/buffer bytes ensure no recovered
    # digest or precomputed transformation is installed by this guard fixture.
    machine.write(sp+0x80, b'D'*0x14)
    machine.write(sp+0x9C, b'B'*0x40)
    original_bits = 0x7488
    machine.write(sp+0x18, original_bits.to_bytes(8, 'big'))
    machine.w32(sp+0x94, 0x7600)
    machine.w32(sp+0x98, 0)
    machine.write(sp+0xD4, original_bits.to_bytes(8, 'big'))
    allocations = [seed_table_pool(machine, pointer) for pointer in (OWNER, COPY, TRANSFORM)]
    assert all(a['capacity'] == 0x48 and a['index'] == 6 for a in allocations)
    descriptor = allocations[0]['descriptor']
    machine.write(descriptor+1, b'\x03\x03')
    for pointer in (OWNER, COPY, TRANSFORM): machine.write(pointer, bytes(0x48))
    machine.write(OWNER, (0x600).to_bytes(2, 'little'))
    machine.w32(OWNER+4, 0x033FE000); machine.w32(OWNER+8, 0x033FE000)
    machine.w32(OWNER+0xC, 0x1608)
    machine.write(COPY, (0x700).to_bytes(2, 'little'))
    machine.w32(COPY+8, 0x02FF8000); machine.w32(COPY+0xC, 0x1608)
    machine.write(TRANSFORM, (0x60).to_bytes(2, 'little'))
    for offset, value in ((4, destination), (8, source), (0xC, count), (0x10, 0x14)):
        machine.w32(TRANSFORM+offset, value)
    machine.write(TRANSFORM+0x14, machine.firmware.data[raw+0x1C:raw+0x30])
    machine.w32(0x033BAC94, OWNER)
    library = machine.rom_library
    library.calls, library.bytes_written = 2, 72
    library.history = deque((completed(0x03CEEA6A, sp+0xD4, sp+0x18, 8),
        completed(0x03CEE992, sp-0x60, sp+0x9C, 64)), maxlen=32)
    return site, allocations


def protected(machine, sp=STACK):
    return (architectural_state(machine), machine.read(sp, 0x160),
            machine.read(OWNER-4, 3*0x4C+4), machine.read(DIGEST, 0x14),
            deepcopy(machine.rom_library.summary()), machine.flash.snapshot(),
            machine.device_transaction)


@pytest.mark.parametrize('row,sp', ((0, STACK), (1, STACK), (2, STACK),
                                  (3, STACK), (0, 0x0314E190)))
def test_exact_four_native_records_and_relocated_frame_return_zero_without_payload_or_cache_work(
        controlled_library, monkeypatch, row, sp):
    machine = controlled_library
    site, unused = enter_tail(machine, row, sp)
    before = protected(machine, sp)
    reads = []
    original_read = machine.read
    def ownership_read(address, size):
        assert size > 0, 'zero import must not issue a zero-length payload read'
        # Full frame and explicit metadata ownership reads can include these
        # addresses. A one-byte zero-payload read has no ownership role.
        assert (address, size) not in ((sp+0x9C, 1), (sp+0x20, 1))
        reads.append((address, size))
        return original_read(address, size)
    def forbidden(*args, **kwargs): pytest.fail('zero-tail performed payload/cache/NOR work')
    with monkeypatch.context() as patch:
        patch.setattr(machine, 'read', ownership_read)
        patch.setattr(machine.memory, 'write', forbidden)
        patch.setattr(machine.memory, 'write_code', forbidden)
        patch.setattr(machine.uc, 'ctl_remove_cache', forbidden)
        patch.setattr(machine.flash, 'read', forbidden)
        patch.setattr(machine.flash, 'write', forbidden)
        prepared = machine.rom_library.prepare(site, 2)
        assert prepared['caller'] == CALLER and prepared['size'] == 0
        assert architectural_state(machine) == before[0]
        machine.rom_library.apply(prepared)
    expected = deepcopy(before[0]); expected['shared'][0] = 0; expected['pc'] = CALLER+4
    assert architectural_state(machine) == expected
    assert machine.read(sp, 0x160) == before[1]
    assert machine.read(OWNER-4, 3*0x4C+4) == before[2]
    assert machine.read(DIGEST, 0x14) == before[3] and machine.flash.snapshot() == before[5]
    assert machine.rom_library.calls == 3 and machine.rom_library.bytes_written == 72
    assert machine.rom_library.history[-1] == completed(CALLER, sp+0x9C, sp+0x20, 0)
    assert reads
    machine.rom_library.validate_state()


@pytest.mark.parametrize('changed', ('source', 'source-zero', 'destination', 'r4', 'r5', 'r6', 'r7',
    'update-return', 'finalizer-return', 'loader-return', 'worker-return',
    'digest', 'material', 'material-length', 'seed', 'seed-length', 'output-pointer',
    'profile', 'record-alias', 'metadata-cursor', 'transform-length', 'transform-source',
    'transform-key', 'owner-tag', 'owner-destination', 'owner-pointer', 'copy-tag', 'copy-source',
    'freed', 'header', 'descriptor', 'pool-owner', 'original-length', 'padded-length',
    'unaligned-bit-length', 'history-missing', 'history-copy8', 'history-compressor',
    'history-type', 'history-calls', 'history-bytes',
    'update-code', 'hash-code', 'finalizer-code', 'material-code',
    'loader-code', 'literal', 'copied-code', 'wrong-mode', 'frame-bound', 'foreign-transaction'))
def test_zero_hash_tail_uses_general_abi_and_retains_own_state_and_transaction_guards(controlled_library, changed):
    machine = controlled_library
    site, allocations = enter_tail(machine)
    register_changes = {'source': (1, STACK+0x21), 'source-zero': (1, 0),
        'destination': (0, STACK+0xA0),
        'r4': (4, 7), 'r5': (5, STACK+0x84), 'r6': (6, 9), 'r7': (7, STACK+0x1C)}
    if changed in register_changes: machine.cpu.set_reg(*register_changes[changed])
    elif changed in ('update-return', 'finalizer-return', 'loader-return', 'worker-return'):
        offset = {'update-return': 0x14, 'finalizer-return': 0x2C,
            'loader-return': 0xFC, 'worker-return': 0x15C}[changed]
        machine.w32(STACK+offset, machine.u32(STACK+offset)+2)
    elif changed in ('digest', 'material', 'material-length', 'seed', 'seed-length',
            'output-pointer', 'profile', 'record-alias', 'metadata-cursor'):
        offset = {'digest': 0x0C, 'material': 0xDC, 'material-length': 0xE0,
            'seed': 0xE4, 'seed-length': 0xE8, 'output-pointer': 0x100,
            'profile': 0x110, 'record-alias': 0x118, 'metadata-cursor': 0x10C}[changed]
        machine.w32(STACK+offset, TRANSFORM if changed == 'record-alias' else machine.u32(STACK+offset)+4)
    elif changed.startswith('transform-'):
        offset = {'transform-length': 0xC, 'transform-source': 8, 'transform-key': 0x14}[changed]
        machine.write(TRANSFORM+offset, bytes([machine.read(TRANSFORM+offset, 1)[0] ^ 1]))
    elif changed in ('owner-tag', 'owner-destination', 'copy-tag', 'copy-source'):
        pointer = COPY if changed.startswith('copy') else OWNER
        offset = 0 if changed.endswith('tag') else 8 if changed == 'copy-source' else 4
        machine.write(pointer+offset, bytes([machine.read(pointer+offset, 1)[0] ^ 1]))
    elif changed == 'owner-pointer': machine.w32(0x033BAC94, COPY)
    elif changed == 'freed': machine.write(TRANSFORM-4, b'\xAC\x3B')
    elif changed == 'header': machine.write(TRANSFORM-4, bytes(4))
    elif changed == 'descriptor': machine.w32(allocations[0]['descriptor']+8, 0x44)
    elif changed == 'pool-owner': machine.w32(0x03169DA0+6*4, allocations[0]['descriptor']+20)
    elif changed == 'original-length': machine.write(STACK+0x18, (0x7490).to_bytes(8, 'big'))
    elif changed == 'unaligned-bit-length': machine.write(STACK+0x18, (0x7489).to_bytes(8, 'big'))
    elif changed == 'padded-length': machine.w32(STACK+0x94, 0x7608)
    elif changed == 'history-missing': machine.rom_library.history.clear()
    elif changed.startswith('history-'):
        if changed == 'history-copy8': machine.rom_library.history[-2]['source'] += 4
        elif changed == 'history-compressor': machine.rom_library.history[-1]['destination'] += 4
        elif changed == 'history-calls': machine.rom_library.calls = 1
        elif changed == 'history-bytes': machine.rom_library.bytes_written = 71
        else: machine.rom_library.history[-1]['count'] = 64.0
    elif changed == 'frame-bound':
        sp = 0x5FF00
        for register, value in ((13, sp), (0, sp+0x9C), (1, sp+0x20),
                                (5, sp+0x80), (7, sp+0x18)):
            machine.cpu.set_reg(register, value)
    elif changed == 'wrong-mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x30)
    elif changed == 'foreign-transaction':
        machine.device_transaction = (machine.board.timers, 0x06009000, 0x06009002)
    else:
        address = {'update-code': 0x03CEEA32, 'hash-code': 0x03CEE7B2,
            'finalizer-code': 0x03CEEAA0, 'material-code': 0x03CD74FC,
            'loader-code': 0x03CD7570, 'literal': 0x03CD7750,
            'copied-code': 0x10E8C}[changed]
        machine.memory.write_code(address, bytes([machine.read(address, 1)[0] ^ 1]))
    if changed=='wrong-mode':
        machine.cpu.set_reg(13,STACK);machine.cpu.set_reg(14,CALLER+5)
    before=protected(machine)
    if changed in ('copied-code','foreign-transaction'):
        with pytest.raises(Trap):machine.rom_library.prepare(site,2)
        assert protected(machine)==before
    elif changed in ('history-missing','history-type','history-calls','history-bytes'):
        # Malformed service accounting still fails the service's state validator.
        with pytest.raises(ValueError):machine.rom_library.validate_state()
        assert protected(machine)==before
    else:
        assert_success_preserves_call_state(machine,site)
        after=protected(machine)
        assert after[1:4]==before[1:4] and after[5:]==before[5:]


def test_unconsumed_record_padding_and_saved_caller_scratch_are_not_import_abi(controlled_library):
    machine = controlled_library
    site, unused = enter_tail(machine, row=1)
    for pointer in (OWNER, COPY, TRANSFORM):
        machine.write(pointer+2, b'\xFE\xFC')
        machine.write(pointer+0x28, b'P'*0x20)
    machine.w32(COPY+4, 0xFFFFFFFF)
    machine.w32(STACK+0x11C, 0xDEADBEEF)
    machine.w32(STACK+0xEC, 0xDEADBEEF)
    # CD7570 reuses r5 as a byte cursor after its first transformation. Its
    # saved value in CD74FC's PUSH is not the actual global owner pointer.
    machine.w32(STACK+0xF0, 0xDEADBEEF)
    machine.rom_library.apply(machine.rom_library.prepare(site, 2))
    assert machine.rom_library.history[-1]['size'] == 0
    assert machine.read(TRANSFORM+0x28, 0x20) == b'P'*0x20
    assert machine.u32(0x033BAC94) == OWNER


def test_exact_causal_suffix_composes_with_aged_bounded_import_history(controlled_library):
    machine = controlled_library
    site, unused = enter_tail(machine)
    suffix = list(machine.rom_library.history)
    prior = completed(0x03B296D6, 0x50000, 0x50100, 4)
    machine.rom_library.history = deque([deepcopy(prior) for _ in range(30)]+suffix, maxlen=32)
    machine.rom_library.calls, machine.rom_library.bytes_written = 99, 1216
    machine.rom_library.apply(machine.rom_library.prepare(site, 2))
    assert machine.rom_library.calls == 100 and machine.rom_library.bytes_written == 1216
    assert len(machine.rom_library.history) == 32
    assert machine.rom_library.history[-1] == completed(CALLER, STACK+0x9C, STACK+0x20, 0)
    machine.rom_library.validate_state()


@pytest.mark.parametrize('changed', ('frame', 'allocation', 'history', 'context', 'code'))
def test_zero_completion_does_not_reopen_finalizer_or_causal_history_metadata(controlled_library, changed):
    machine = controlled_library
    site, unused = enter_tail(machine)
    prepared = machine.rom_library.prepare(site, 2)
    if changed == 'frame': machine.w32(STACK+0x14, 0)
    elif changed == 'allocation': machine.write(COPY-4, bytes(4))
    elif changed == 'history': machine.rom_library.history[-1]['caller'] += 2
    elif changed == 'context': machine.w32(STACK+0x94, 0)
    else: machine.memory.write_code(0x03CEEAA0, b'\0\0')
    before = protected(machine)
    if changed=='history':
        with pytest.raises(ValueError):machine.rom_library.validate_state()
        assert protected(machine)==before
    else:
        machine.rom_library.apply(prepared)
        after=protected(machine)
        assert after[1:4]==before[1:4] and after[5:]==before[5:]
        assert machine.rom_library.bytes_written==72


def test_zero_tail_history_restores_before_and_after_return_without_owning_reused_frames(controlled_library, tmp_path):
    machine = controlled_library
    site, unused = enter_tail(machine)
    before = protected(machine)
    pending = tmp_path/'before-hash-zero.ppst'; save_state(machine, pending)
    restored = load_state(machine, pending)
    assert protected(restored) == before
    restored.rom_library.apply(restored.rom_library.prepare(site, 2))
    # Explicit synthetic reuse after retirement. Historical proof must never
    # read old frame/context/metadata as an active lease during restoration.
    restored.write(STACK, b'R'*0x160)
    restored.write(OWNER-4, b'Q'*(3*0x4C+4))
    restored.w32(0x033BAC94, 0)
    after = tmp_path/'retired-hash-zero.ppst'; save_state(restored, after)
    final = load_state(restored, after)
    assert final.rom_library.summary() == restored.rom_library.summary()
    assert final.read(STACK, 0x160) == b'R'*0x160
    assert final.rom_library.history[-1] == completed(CALLER, STACK+0x9C, STACK+0x20, 0)
    final.rom_library.validate_state()
    json.dumps(final.summary())


@pytest.mark.parametrize('field,value', (('source', 0), ('destination', 0),
    ('count', False), ('caller', CALLER+2), ('operation', 'move16')))
def test_retired_zero_history_accepts_generic_pointers_and_rejects_malformed_scalars(controlled_library, monkeypatch, field, value):
    machine = controlled_library
    site, unused = enter_tail(machine)
    machine.rom_library.apply(machine.rom_library.prepare(site, 2))
    machine.rom_library.history[-1][field] = value
    def forbidden(*args, **kwargs): pytest.fail('historical record reread expired guest memory')
    monkeypatch.setattr(machine, 'read', forbidden)
    if field in ('source','destination','operation'):
        machine.rom_library.validate_state()
    else:
        with pytest.raises(ValueError):machine.rom_library.validate_state()


def test_previous_memory_policy_is_rejected_before_constructing_replacement(controlled_library, tmp_path, monkeypatch):
    import ot756.rom_library as library_module
    import ot756.state as adapter
    machine = controlled_library
    path = tmp_path/'v6.ppst'; save_state(machine, path)
    before = protected(machine)
    def forbidden(*args, **kwargs): pytest.fail('foreign memory policy constructed a replacement')
    monkeypatch.setattr(adapter, 'construct', forbidden)
    monkeypatch.setattr(library_module, 'POLICY', 'ot756-memory-imports-thumb-status-nor-array-pairtable-v5')
    with pytest.raises(ValueError, match='configuration'): load_state(machine, path)
    current = protected(machine)
    assert current[:4] == before[:4] and current[5] == before[5]
